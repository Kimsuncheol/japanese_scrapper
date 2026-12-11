"""Run in LinguaLoop's Cloud Run job with its existing catalog modules."""
from urllib.parse import urlsplit

import requests

from app import create_app
from app.services.japanese_lessons import normalize
from app.services.lesson_import import store_lesson
from app.services.postgres import connect
from scraper.quality import complete_lesson, has_text

ARCHIVE_URL = (
    'https://raw.githubusercontent.com/Kimsuncheol/japanese_scrapper/refs/heads/master/data/articles.json'
)


def path(url):
    parts = urlsplit(url or '')
    if parts.scheme != 'https' or parts.hostname != 'www.chosun.com' or not parts.path:
        raise ValueError('Unexpected Japanese article URL')
    return parts.path.rstrip('/')


def catalog_complete(item):
    expressions = item.get('expressions') or []
    vocabulary = item.get('vocabulary') or []
    return (
        bool(expressions) and bool(vocabulary) and not item.get('partial')
        and any(entry.get('examples') for entry in expressions)
        and all(has_text(entry.get('meaning')) for entry in expressions + vocabulary)
        and all(
            has_text(example.get('text')) and has_text(example.get('meaning'))
            for entry in expressions for example in entry.get('examples') or []
        )
    )


def sync():
    response = requests.get(ARCHIVE_URL, timeout=(10, 90))
    response.raise_for_status()
    archive = response.json()['articles']
    if not archive:
        raise ValueError('Japanese source archive is empty')
    eligible = [
        article for article in archive
        if article.get('status') == 'ready' and complete_lesson(article.get('lesson') or {})
    ]
    updated = 0
    with create_app().app_context(), connect() as connection:
        connection.execute('SELECT pg_advisory_lock(hashtext(%s))', ('lesson-import:ja',))
        rows = connection.execute(
            "SELECT external_id, source_url, list_payload FROM lesson_sources WHERE source = 'ja'"
        ).fetchall()
        connection.commit()
        by_id = {article_id: (url, payload) for article_id, url, payload in rows}
        by_url = {path(url): article_id for article_id, url, _ in rows if url}
        for article in eligible:
            article_id = article['id']
            article_path = path(article['url'])
            url, current = by_id.get(article_id, (None, None))
            if (url and path(url) != article_path) or by_url.get(article_path, article_id) != article_id:
                raise ValueError('Japanese article identity conflict')
            if current and catalog_complete(current):
                continue
            item = normalize(article)
            if not catalog_complete(item):
                raise ValueError('Normalized Japanese lesson is incomplete')
            with connection.transaction():
                store_lesson(connection, 'ja', {**(current or {}), **item})
            updated += 1
    print(f'Japanese PostgreSQL sync: {len(eligible)} complete source lessons, {updated} inserted or repaired.', flush=True)


if __name__ == '__main__':
    try:
        sync()
    except Exception as error:
        raise SystemExit(f'Japanese PostgreSQL sync failed ({type(error).__name__}).') from None
