"""Request the dedicated LinguaLoop import job using GitHub's Google identity."""
import google.auth
from google.auth.transport.requests import AuthorizedSession
from requests import RequestException

JOB = (
    'https://run.googleapis.com/v2/projects/lingualoop-kr-2026'
    '/locations/asia-east1/jobs/lingualoop-daily-japanese-sync:run'
)


def main():
    try:
        credentials, _ = google.auth.default(scopes=['https://www.googleapis.com/auth/cloud-platform'])
        with AuthorizedSession(credentials) as session:
            response = session.post(JOB, json={}, timeout=45)
            response.raise_for_status()
            operation = response.json()['name']
    except (RequestException, google.auth.exceptions.GoogleAuthError, ValueError, KeyError) as error:
        raise SystemExit(f'Could not start Japanese PostgreSQL sync ({type(error).__name__}).') from None
    print(f'Japanese PostgreSQL sync requested: {operation}', flush=True)


if __name__ == '__main__':
    main()
