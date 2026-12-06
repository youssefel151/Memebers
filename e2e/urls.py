"""Read-only fixture inspection routes available only on the test server."""
from pathlib import Path
import re

from django.core import mail
from django.contrib.auth import get_user_model
from django.contrib.auth.tokens import PasswordResetTokenGenerator
from django.conf import settings
from django.http import Http404, HttpResponse, JsonResponse
from django.urls import path
from django.utils.encoding import force_bytes
from django.utils.http import urlsafe_base64_encode
from django.views.decorators.http import require_GET
from datetime import timedelta

from config.urls import urlpatterns as public_patterns
from core.models import Event, Guest, JoinApplication, PrivacyRequest


@require_GET
def observations(request):
    email = request.GET.get("email", "").lower()
    if email and not email.endswith("@orionex.example.test"):
        raise Http404
    reset_mail = []
    for message in getattr(mail, "outbox", []):
        if email and email in message.to:
            links = re.findall(r"http://127\.0\.0\.1:\d+/password/reset/[^\s]+", message.body)
            reset_mail.append({"links": links, "html": len(message.alternatives), "french": "Bonjour" in message.body})
    return JsonResponse({
        "events": dict(Event.objects.values_list("title", "pk")),
        "guest": list(Guest.objects.filter(email=email).values("email", "status", "terms_version", "privacy_version")),
        "application": list(JoinApplication.objects.filter(email=email).values("email", "status", "terms_version", "privacy_version")),
        "privacy": list(PrivacyRequest.objects.filter(email=email).values("kind", "status", "privacy_version")),
        "mail": reset_mail,
    })


@require_GET
def video(request):
    if request.GET.get("failure") == "1":
        return HttpResponse("Synthetic media failure", status=503)
    source = Path(__file__).with_name("fixtures") / "orbit.webm"
    if not source.is_file():
        raise Http404
    content = source.read_bytes()
    size = len(content)
    range_header = request.headers.get("Range")
    if not range_header:
        return HttpResponse(content, content_type="video/webm", headers={"Accept-Ranges": "bytes", "Content-Length": str(size)})
    bounds = re.fullmatch(r"bytes=(\d*)-(\d*)", range_header)
    if not bounds or not any(bounds.groups()):
        return HttpResponse(status=416, headers={"Content-Range": f"bytes */{size}"})
    start_text, end_text = bounds.groups()
    start = int(start_text) if start_text else max(0, size - int(end_text))
    end = min(size - 1, int(end_text)) if start_text and end_text else size - 1
    if not 0 <= start <= end < size:
        return HttpResponse(status=416, headers={"Content-Range": f"bytes */{size}"})
    return HttpResponse(content[start:end + 1], status=206, content_type="video/webm", headers={
        "Accept-Ranges": "bytes", "Content-Range": f"bytes {start}-{end}/{size}",
        "Content-Length": str(end - start + 1),
    })


@require_GET
def expired_reset(request):
    email = request.GET.get("email", "")
    if not re.fullmatch(r"reset-(chromium|firefox|webkit)@orionex\.example\.test", email):
        raise Http404
    user = get_user_model().objects.get(username=email)

    class ExpiredToken(PasswordResetTokenGenerator):
        def _now(self):
            return super()._now() - timedelta(seconds=settings.PASSWORD_RESET_TIMEOUT + 60)

    return JsonResponse({"path": f"/password/reset/{urlsafe_base64_encode(force_bytes(user.pk))}/{ExpiredToken().make_token(user)}/"})


urlpatterns = [
    path("__e2e__/observations/", observations),
    path("__e2e__/video/", video),
    path("__e2e__/expired-reset/", expired_reset),
    *public_patterns,
]
