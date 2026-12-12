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


def burst(clients, requests, label):
    from django.db import connection
    from django.test.utils import CaptureQueriesContext

    barrier = threading.Barrier(len(clients))

    def request(item):
        client, (params, expected) = item
        try:
            barrier.wait(timeout=30)
            start = time.perf_counter()
            with CaptureQueriesContext(connection) as queries:
                response = client.get('/workspace/sync/', params, headers=expected)
            return response.status_code, len(queries), len(response.content), (time.perf_counter() - start) * 1000
        finally:
            connection.close()

    start = time.perf_counter()
    with ThreadPoolExecutor(max_workers=len(clients)) as workers:
        rows = list(workers.map(request, zip(clients, requests, strict=True)))
    elapsed = time.perf_counter() - start
    status, queries, size, timings = zip(*rows, strict=True)
    if any(code not in (200, 304) for code in status):
        raise RuntimeError(f'Unexpected status codes: {set(status)}')
    p95 = sorted(timings)[(len(timings) * 95 + 99) // 100 - 1]
    return {
        'workload': label, 'concurrent_clients': len(clients), 'elapsed_ms': round(elapsed * 1000, 1),
        'median_request_ms': round(statistics.median(timings), 1), 'p95_request_ms': round(p95, 1),
        'requests': len(status), 'conditional_304': status.count(304), 'total_queries': sum(queries),
        'response_bytes': sum(size),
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
        peers = [users[(idx + 1) % 150] for idx in range(150)]
        initial = Message.objects.bulk_create([Message(sender=peer, recipient=user, body='Earlier fixture message')
                                               for user, peer in zip(users, peers, strict=True)])
        latest = Message.objects.bulk_create([Message(sender=peer, recipient=user, body='Latest fixture message')
                                              for user, peer in zip(users, peers, strict=True)])
        clients = [Client() for _ in users]
        for client, user in zip(clients, users, strict=True):
            client.force_login(user)
        headers = {'X-Orionex-Request': 'workspace'}
        summary = [({'topic': 'summary'}, headers)] * len(clients)
        notifications = [({'topic': 'notifications'}, headers)] * len(clients)
        active = [({'topic': 'conversation', 'id': peer.pk, 'cursor': message.pk, 'count': 1}, headers)
                  for peer, message in zip(peers, initial, strict=True)]
        quiet = []
        for client, peer, message in zip(clients, peers, latest, strict=True):
            params = {'topic': 'conversation', 'id': peer.pk, 'cursor': message.pk, 'count': 2}
            warmup = client.get('/workspace/sync/', params, headers=headers)
            quiet.append((params, {**headers, 'If-None-Match': warmup['ETag']}))
        mixed = [(summary, quiet, active, notifications, summary)[index % 5][index] for index in range(len(clients))]
        workloads = {'badge': summary, 'quiet': quiet, 'active': active, 'mixed': mixed}
        results = [burst(clients[:size], requests[:size], label)
                   for size in (10, 50, 100, 150) for label, requests in workloads.items()]
        connection.close()
        print(json.dumps({'environment': 'Concurrent Django Test Client calls on local SQLite', 'bursts': results}, indent=2))


if __name__ == '__main__':
    main()
