import json
import sys

import pytest
import requests

from scraper import cli, storage, vision


def test_latest_transcription_never_processes_backlog(tmp_path, monkeypatch):
    from scraper import batch
    monkeypatch.setenv('DATA_PATH', str(tmp_path / 'archive.json'))
    old = {'id': 'old', 'url': 'https://www.chosun.com/old', 'date': '2026-11-13', 'status': 'error'}
    new = {'id': 'new', 'url': 'https://www.chosun.com/new', 'date': '2026-11-16', 'status': 'pending'}
    monkeypatch.setattr(cli, 'discover', lambda: iter([old, new]))
    calls = []
    monkeypatch.setattr(batch, 'process', lambda data, pending, **kwargs: calls.extend(pending) or {'failures': 0})
    monkeypatch.setattr(sys, 'argv', ['scraper', '--transcribe-latest'])
    cli.main()
    assert calls == [new]
    assert storage.read()['articles'][1] == old


def test_missing_model_key_never_downloads_images(monkeypatch):
    monkeypatch.delenv('OLLAMA_API_KEY', raising=False)
    monkeypatch.setattr(vision, 'image_bytes', lambda url: pytest.fail('No image fetch without credentials'))
    with pytest.raises(ValueError, match='required'):
        vision.extract(['image'])


@pytest.mark.parametrize('status', [401, 402, 403, 429])
def test_auth_or_billing_failure_is_not_retried(monkeypatch, status):
    monkeypatch.setenv('OLLAMA_API_KEY', 'fixture-secret')
    monkeypatch.setattr(vision, 'image_bytes', lambda url: (b'fixture', 'image/jpeg'))
    calls = []
    def post(url, **kwargs):
        calls.append(url)
        response = requests.Response()
        response.status_code = status
        return response
    monkeypatch.setattr(vision.requests, 'post', post)
    with pytest.raises(requests.HTTPError):
        vision.extract(['image'])
    assert len(calls) == 1


def test_invalid_schema_cannot_be_marked_ready(monkeypatch):
    monkeypatch.setenv('OLLAMA_API_KEY', 'fixture-secret')
    monkeypatch.setattr(vision, 'image_bytes', lambda url: (b'fixture', 'image/jpeg'))
    monkeypatch.setattr(vision.time, 'sleep', lambda _: None)
    def post(url, **kwargs):
        response = requests.Response()
        response.status_code = 200
        response._content = json.dumps({'message': {'content': '{"expressions": []}'}}).encode()
        return response
    monkeypatch.setattr(vision.requests, 'post', post)
    with pytest.raises(ValueError):
        vision.extract(['image'])


@pytest.mark.parametrize('missing', ['meaning', 'example', 'example_translation', 'vocabulary', 'uncertainty'])
def test_incomplete_lesson_cannot_be_published(monkeypatch, missing):
    monkeypatch.setenv('OLLAMA_API_KEY', 'fixture-secret')
    monkeypatch.setattr(vision, 'image_bytes', lambda url: (b'fixture', 'image/jpeg'))
    monkeypatch.setattr(vision.time, 'sleep', lambda _: None)
    expression = {
        'japanese': '読む', 'translation': '읽다',
        'examples': [{'japanese': '本を読む。', 'translation': '책을 읽다.'}],
    }
    lesson = {'expressions': [expression], 'vocabulary': [{'japanese': '本', 'translation': '책'}]}
    if missing == 'meaning':
        expression['translation'] = ' '
    elif missing == 'example':
        expression['examples'] = []
    elif missing == 'example_translation':
        expression['examples'][0]['translation'] = ''
    elif missing == 'vocabulary':
        lesson['vocabulary'] = []
    else:
        lesson['uncertain_text'] = ['illegible example']

    def post(url, **kwargs):
        response = requests.Response()
        response.status_code = 200
        response._content = json.dumps({'message': {'content': json.dumps(lesson)}}).encode()
        return response

    monkeypatch.setattr(vision.requests, 'post', post)
    with pytest.raises(ValueError, match='readable meanings, examples, and vocabulary'):
        vision.extract(['image'])
