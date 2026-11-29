from urllib.parse import urlsplit

from django.conf import settings
from django.utils.translation import get_language


def request_language(request):
    """Resolve the app's active language, including its client-side language cookie."""
    request_language_code = getattr(request, "LANGUAGE_CODE", None)
    cookie_language = request.COOKIES.get("orionex-language")
    language = request_language_code or get_language() or "en"
    if not str(language).lower().startswith("fr") and str(cookie_language or "").lower().startswith("fr"):
        language = cookie_language
    return "fr" if str(language or "en").lower().startswith("fr") else "en"


def email_site_url(request):
    configured = getattr(settings, "SITE_URL", "").rstrip("/")
    if configured:
        return configured
    return request.build_absolute_uri("/").rstrip("/")


def password_reset_site_context(request):
    """Return password reset form values consistent with SITE_URL, when set."""
    configured = getattr(settings, "SITE_URL", "").rstrip("/")
    if not configured:
        return {}
    parsed = urlsplit(configured)
    if not parsed.scheme or not parsed.netloc:
        return {}
    return {
        "domain_override": parsed.netloc,
        "use_https": parsed.scheme.lower() == "https",
        "site_url": configured,
    }
