"""Exercise synchronized reads concurrently on a disposable local SQLite fixture copy."""

import argparse
import json
import os
import shutil
import statistics
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.parse import quote


def burst(clients):
    from django.db import connection
    from django.test.utils import CaptureQueriesContext

    barrier = threading.Barrier(len(clients))

    def request(client):
        try:
            barrier.wait(timeout=30)
            start = time.perf_counter()
            with CaptureQueriesContext(connection) as queries:
                response = client.get('/workspace/sync/', {'topic': 'summary'}, headers={'X-Orionex-Request': 'workspace'})
            return response.status_code, len(queries), len(response.content), (time.perf_counter() - start) * 1000
        finally:
            connection.close()

    start = time.perf_counter()
    with ThreadPoolExecutor(max_workers=len(clients)) as workers:
        rows = list(workers.map(request, clients))
    elapsed = time.perf_counter() - start
    status, queries, size, timings = zip(*rows, strict=True)
    if any(code != 200 for code in status):
        raise RuntimeError(f'Unexpected status codes: {set(status)}')
    return {
        'concurrent_clients': len(clients), 'elapsed_ms': round(elapsed * 1000, 1),
        'median_request_ms': round(statistics.median(timings), 1), 'max_request_ms': round(max(timings), 1),
        'total_queries': sum(queries), 'response_bytes': sum(size),
        'estimated_summary_requests_per_second': round(len(clients) / 25, 2),
        'estimated_all_conversation_requests_per_second': round(len(clients) * (1 / 25 + 1 / 4.5), 2),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('fixture', type=Path, help='Migrated synthetic SQLite fixture. The script writes only to a temporary copy.')
    args = parser.parse_args()
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    with TemporaryDirectory(dir=args.fixture.resolve().parent, ignore_cleanup_errors=True) as directory:
        database = Path(directory) / 'workload.sqlite3'
        shutil.copyfile(args.fixture, database)
        os.environ.update(DJANGO_SETTINGS_MODULE='config.settings', DJANGO_ENV='development',
                          DJANGO_ALLOWED_HOSTS='testserver', DATABASE_URL='sqlite:///' + quote(database.as_posix(), safe='/:'))
        os.environ.pop('VERCEL', None)
        import django

        django.setup()
        from django.contrib.auth.models import User
        from django.db import connection
        from django.test import Client

        from core.models import Member, Message, Notification

        users = User.objects.bulk_create([User(username=f'workspace-load-fixture-{idx}', password='!') for idx in range(150)])
        Member.objects.bulk_create([Member(user=user) for user in users])
        Notification.objects.bulk_create([Notification(recipient=user, title='Fixture notification') for user in users])
        Message.objects.bulk_create([Message(sender=users[(idx + 1) % 150], recipient=user, body='Fixture message')
                                     for idx, user in enumerate(users)])
        clients = [Client() for _ in users]
        for client, user in zip(clients, users, strict=True):
            client.force_login(user)
        results = [burst(clients[:size]) for size in (10, 50, 100, 150)]
        connection.close()
        print(json.dumps({'environment': 'Concurrent Django Test Client calls on local SQLite', 'bursts': results}, indent=2))


if __name__ == '__main__':
    main()
