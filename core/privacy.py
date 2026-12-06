from django.conf import settings
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_http_methods, require_safe

from .forms import PrivacyRequestForm


TERMS_VERSION = "2026-12-02"
PRIVACY_VERSION = "2026-12-02"


def submission_acceptance():
    return {
        "terms_version": TERMS_VERSION,
        "privacy_version": PRIVACY_VERSION,
        "accepted_at": timezone.now(),
    }


@require_safe
def privacy_policy(request):
    return render(request, "core/privacy.html", {
        "version": PRIVACY_VERSION,
        "operator": settings.ORIONEX_OPERATOR_NAME,
        "privacy_email": settings.ORIONEX_PRIVACY_EMAIL,
        "mail_provider": settings.ORIONEX_MAIL_PROVIDER,
        "cndp_reference": settings.ORIONEX_CNDP_REFERENCE,
        "retention": settings.ORIONEX_RETENTION,
    })


@require_safe
def terms_of_use(request):
    return render(request, "core/terms.html", {
        "version": TERMS_VERSION,
        "operator": settings.ORIONEX_OPERATOR_NAME,
    })


@never_cache
@require_http_methods(["GET", "HEAD", "POST"])
def privacy_request(request):
    form = PrivacyRequestForm(request.POST if request.method == "POST" else None)
    if request.method == "POST" and form.is_valid():
        entry = form.save(commit=False)
        entry.privacy_version = PRIVACY_VERSION
        entry.save()
        request.session["privacy_request_received"] = True
        return redirect(f"{reverse('privacy_request')}?received=1")
    received = (
        request.method == "GET"
        and request.GET.get("received") == "1"
        and request.session.pop("privacy_request_received", False)
    )
    return render(request, "core/privacy_request.html", {
        "form": form,
        "received": received,
        "privacy_email": settings.ORIONEX_PRIVACY_EMAIL,
    })
