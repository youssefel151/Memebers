import logging

from django.contrib.auth import SESSION_KEY, get_user_model, logout
from django.contrib.auth.signals import user_logged_in, user_login_failed
from django.dispatch import receiver
from django.http import HttpResponseNotAllowed
from django.utils.cache import add_never_cache_headers


logger = logging.getLogger("core.security")


@receiver(user_login_failed)
def log_failed_login(sender, request, **kwargs):
    logger.warning("Authentication failed")


@receiver(user_logged_in)
def record_session_version(sender, request, user, **kwargs):
    request.session["member_session_version"] = getattr(getattr(user, "member", None), "session_version", 0)


class RejectInactiveUserMiddleware:
    """Flush sessions for accounts that were disabled after they signed in."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        user = request.user
        if user.is_authenticated:
            version = getattr(getattr(user, "member", None), "session_version", 0)
            if not user.is_active or request.session.get("member_session_version", 0) != version:
                logout(request)
        elif request.session.get(SESSION_KEY):
            # ModelBackend already returns AnonymousUser for inactive accounts.
            # Check the session key directly as well so it is flushed rather
            # than becoming valid again if the account is later re-enabled.
            user_model = get_user_model()
            if user_model._default_manager.filter(
                pk=request.session.get(SESSION_KEY), is_active=False
            ).exists():
                logout(request)
        return self.get_response(request)


class SecurityResponseMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)
        response.setdefault(
            "Permissions-Policy",
            "camera=(self), microphone=(), geolocation=(), accelerometer=(self), gyroscope=(self)",
        )
        if request.user.is_authenticated and not response.has_header("Service-Worker-Allowed"):
            if request.resolver_match and request.resolver_match.url_name not in {"pwa_offline", "pwa_manifest"}:
                add_never_cache_headers(response)
        if response.status_code == 403 and request.resolver_match:
            logger.warning("Request denied route=%s", request.resolver_match.route)
        return response

    def process_view(self, request, view, args, kwargs):
        if request.method not in {"GET", "HEAD", "POST", "OPTIONS"}:
            return HttpResponseNotAllowed(["GET", "HEAD", "POST", "OPTIONS"])
        return None
