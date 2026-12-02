import logging
from datetime import datetime, timezone
from ipaddress import ip_address, ip_network
from math import ceil
from time import time

from django.conf import settings
from django.db import OperationalError, transaction
from django.http import HttpResponse, JsonResponse
from django.utils.cache import add_never_cache_headers
from django.utils.crypto import salted_hmac

from .models import RateLimitBucket


logger = logging.getLogger("core.security")

# Limits apply before the view processes credentials, sends mail or writes data.
POST_LIMITS = {
    "login": (20, 300),
    "admin_login": (12, 300),
    "password_reset": (8, 900),
    "password_reset_confirm": (15, 300),
    "password_change": (15, 300),
    "register": (15, 600),
    "apply_to_join": (10, 600),
    "privacy_request": (10, 600),
    "add_member": (30, 600),
    "resend_member_welcome": (12, 600),
    "resource_add": (20, 300),
    "resource_edit": (20, 300),
    "mark_attendance": (120, 60),
    "inbox": (60, 60),
    "conversation": (120, 60),
    "applications": (60, 60),
    "notifications": (60, 60),
}
READ_LIMITS = {
    "applications_export": (10, 60),
    "event_report": (30, 60),
    "feedback_report": (30, 60),
    "resource_file": (60, 60),
    "analytics": (30, 60),
    "member_qr": (120, 60),
    "guest_qr": (120, 60),
}
IP_LIMITS = {
    "login", "admin_login", "password_reset", "password_reset_confirm",
    "register", "apply_to_join", "privacy_request", "guest_qr",
}
ADMIN_SCOPES = {
    "login": "admin_login",
    "core_learningresource_add": "resource_add",
    "core_learningresource_change": "resource_edit",
}


def client_network(request):
    header = settings.CLIENT_IP_HEADER
    address = request.META.get(header) if header else request.META.get("REMOTE_ADDR")
    try:
        ip = ip_address(address)
    except ValueError:
        return "unknown"
    if ip.version == 6 and ip.ipv4_mapped:
        return str(ip.ipv4_mapped)
    if ip.version == 6:
        return str(ip_network((ip, 64), strict=False))
    return str(ip)


def take_slot(key, limit, period):
    now = time()
    end = (int(now) // period + 1) * period
    expires_at = datetime.fromtimestamp(end, tz=timezone.utc)
    with transaction.atomic():
        bucket, created = RateLimitBucket.objects.select_for_update().get_or_create(
            key=key, defaults={"expires_at": expires_at, "count": 1}
        )
        if created:
            return 0
        if bucket.expires_at < expires_at:
            bucket.expires_at = expires_at
            bucket.count = 1
        else:
            if bucket.count >= limit:
                return max(1, ceil(bucket.expires_at.timestamp() - now))
            bucket.count += 1
        bucket.save(update_fields=["expires_at", "count"])
    return 0


class RateLimitMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        return self.get_response(request)

    def process_view(self, request, view, args, kwargs):
        match = request.resolver_match
        scope = match.url_name or view.__name__
        if match.namespace == "orionex_admin":
            scope = ADMIN_SCOPES.get(scope, scope)
        if request.method == "POST":
            policy = POST_LIMITS.get(scope)
        elif request.method in {"GET", "HEAD"}:
            policy = READ_LIMITS.get(scope)
        else:
            return None
        if policy is None:
            return None
        user = request.user
        if scope not in IP_LIMITS and not user.is_authenticated:
            return None
        identity = f"ip:{client_network(request)}" if scope in IP_LIMITS else f"user:{user.pk}"
        key = salted_hmac("orionex.rate-limit", f"{scope}:{identity}", algorithm="sha256").hexdigest()
        try:
            retry_after = take_slot(key, *policy)
        except OperationalError:
            logger.error("Rate limit storage unavailable scope=%s", scope)
            return self.rejection(scope, 503, "Please try again shortly.", 5)
        if retry_after:
            logger.warning("Rate limit reached scope=%s", scope)
            return self.rejection(scope, 429, "Too many requests. Please try again shortly.", retry_after)
        return None

    @staticmethod
    def rejection(scope, status, message, retry_after):
        if scope == "mark_attendance":
            response = JsonResponse({"status": "error", "message": message}, status=status)
        else:
            response = HttpResponse(message, content_type="text/plain; charset=utf-8", status=status)
        response["Retry-After"] = str(retry_after)
        add_never_cache_headers(response)
        return response
