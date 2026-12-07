from base64 import b64encode

from django.http import HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, render
from django.utils import timezone
from django.views.decorators.http import require_safe
from django.views.decorators.vary import vary_on_headers

from core.qr import qr_png

from .access import sessions_for
from .presentation import approved_partners, attendee_url
from .views import staff_endpoint


AVAILABILITY_LABELS = {
    "open": "Questions ouvertes",
    "scheduled": "Ouverture prochaine",
    "paused": "Questions en pause",
    "closed": "Questions fermées",
    "draft": "Session en préparation",
    "unavailable": "Statut indisponible",
}


def _qr_filename(session):
    return f"orionex-live-{session.public_id}.png"


@staff_endpoint
@require_safe
@vary_on_headers("Accept")
def present(request, session_id):
    session = get_object_or_404(sessions_for(request.user), pk=session_id)
    availability = session.availability(timezone.now())
    if request.get_preferred_type(["text/html", "application/json"]) == "application/json":
        return JsonResponse({"availability": availability})

    target = attendee_url(session.public_id)
    qr_source = f"data:image/png;base64,{b64encode(qr_png(target, box_size=16)).decode('ascii')}" if target else None
    partner = None
    if session.presentation_partner_id:
        partner = approved_partners().filter(pk=session.presentation_partner_id).values("name", "logo_url").first()
    response = render(request, "live_qa/presentation.html", {
        "event_name": session.event_name,
        "session_title": session.title,
        "partner": partner,
        "availability": availability,
        "availability_label": AVAILABILITY_LABELS[availability],
        "availability_labels": AVAILABILITY_LABELS,
        "attendee_url": target,
        "qr_source": qr_source,
        "qr_filename": _qr_filename(session),
    }, status=200 if target else 503)
    response["Referrer-Policy"] = "no-referrer"
    return response


@staff_endpoint
@require_safe
def qr_download(request, session_id):
    session = get_object_or_404(sessions_for(request.user), pk=session_id)
    target = attendee_url(session.public_id)
    if target is None:
        return HttpResponse("Le lien public HTTPS est indisponible.", status=503, content_type="text/plain; charset=utf-8")
    response = HttpResponse(qr_png(target, box_size=16), content_type="image/png")
    response["Content-Disposition"] = f'attachment; filename="{_qr_filename(session)}"'
    return response
