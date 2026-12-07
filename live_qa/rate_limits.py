from datetime import datetime, timezone
from math import ceil
from time import time

from django.conf import settings
from django.db.models import Case, F, PositiveIntegerField, Q, Value, When
from django.utils.crypto import salted_hmac

from core.models import RateLimitBucket
from core.rate_limits import client_network

from .tokens import read_browser_token


BROWSER_COOKIE = "orionex-qa-browser"
WINDOW_SECONDS = 60
BROWSER_LIMIT = 6
SESSION_LIMIT = 600


def _take_slot(key, limit, expires_at, now):
    bucket = RateLimitBucket.objects.filter(key=key)
    available = bucket.filter(expires_at__lte=expires_at).filter(
        Q(expires_at__lt=expires_at) | Q(count__lt=limit),
    )
    counter = Case(
        When(expires_at__lt=expires_at, then=Value(1)), default=F("count") + 1,
        output_field=PositiveIntegerField(),
    )
    # Acquire the write lock before reading. A SQLite read transaction cannot reliably upgrade
    # to a writer while other requests are submitting at the same time.
    if available.update(expires_at=expires_at, count=counter):
        return 0
    current = bucket.values_list("expires_at", flat=True).first()
    if current is None:
        record, created = RateLimitBucket.objects.get_or_create(key=key, defaults={"expires_at": expires_at, "count": 1})
        if created or available.update(expires_at=expires_at, count=counter):
            return 0
        current = record.expires_at
    return max(1, ceil(current.timestamp() - now))


def submission_retry_after(request, public_id):
    browser = read_browser_token(request.COOKIES.get(BROWSER_COOKIE), public_id)
    network = client_network(request)
    scopes = [
        ("network", network, settings.ORIONEX_LIVE_NETWORK_LIMIT_PER_MINUTE), ("session", "", SESSION_LIMIT),
    ]
    if browser is not None:
        scopes.insert(0, ("browser", browser, BROWSER_LIMIT))
    now = time()
    ends_at = (int(now) // WINDOW_SECONDS + 1) * WINDOW_SECONDS
    expires_at = datetime.fromtimestamp(ends_at, tz=timezone.utc)
    for scope, identity, limit in scopes:
        key = salted_hmac(
            "orionex.live.rate-limit", f"{public_id}:{scope}:{identity}", algorithm="sha256",
        ).hexdigest()
        retry_after = _take_slot(key, limit, expires_at, now)
        if retry_after:
            return retry_after
    return 0
