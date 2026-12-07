from django.conf import settings
from django.contrib import messages
from django.core.exceptions import PermissionDenied
from django.core.paginator import Paginator
from django.db.models import Q
from django.http import HttpResponseRedirect, JsonResponse
from django.shortcuts import get_object_or_404, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.csrf import csrf_protect
from django.views.decorators.http import require_http_methods, require_safe

from core.emailing import request_language
from core.models import Member

from . import services
from .access import can_create_session, can_open_dashboard, require_session_lead, sessions_for
from .dashboard_copy import DASHBOARD_COPY
from .forms import DashboardSessionForm
from .inbox import PAGE_SIZE, read_inbox
from .models import QASession, SessionRole
from .views import _staff_session_data, staff_endpoint


def _render(request, template, *, status=200, **context):
    language = request_language(request)
    return render(request, f"live_qa/{template}.html", {
        "language": language,
        "labels": DASHBOARD_COPY[language],
        **context,
    }, status=status)


@staff_endpoint
@require_safe
def dashboard(request):
    if not can_open_dashboard(request.user):
        raise PermissionDenied
    page = Paginator(sessions_for(request.user), PAGE_SIZE).get_page(request.GET.get("page"))
    now = timezone.now()
    return _render(
        request, "dashboard", page=page, rows=[(session, session.availability(now)) for session in page],
        can_create=can_create_session(request.user),
    )


@staff_endpoint
@require_safe
def workspace(request, session_id):
    result = read_inbox(request.user, session_id, {"q": "", "status": "", "sort": ""}, None)
    if result is None:
        return _render(request, "workspace_unavailable", status=503)
    session, role, _, snapshot = result
    return _render(request, "workspace", session=session, role=role, is_lead=role == SessionRole.LEAD, snapshot={
        **snapshot, "session": _staff_session_data(session), "role": role,
    }, dashboard_copy=DASHBOARD_COPY, time_zone=settings.TIME_ZONE)


@staff_endpoint
@require_http_methods(["GET", "HEAD", "POST"])
@csrf_protect
def session_form(request, session_id=None):
    session = None
    if session_id is None:
        if not can_create_session(request.user):
            raise PermissionDenied
    else:
        session = get_object_or_404(sessions_for(request.user), pk=session_id)
        require_session_lead(request.user, session)
    status = 200
    if request.method == "POST":
        try:
            if session_id is None:
                saved, form = services.create_session(request.user, request.POST, form_class=DashboardSessionForm)
            else:
                saved, form = services.update_session(
                    session_id, request.user, request.POST, form_class=DashboardSessionForm,
                )
        except services.Conflict as error:
            form = DashboardSessionForm(request.POST, instance=session)
            form.add_error(None, str(error))
            status = 409
        else:
            if saved:
                return HttpResponseRedirect(reverse("live_qa:workspace", args=[saved.pk]), status=303)
            status = 400
    else:
        form = DashboardSessionForm(instance=session)
    labels = DASHBOARD_COPY[request_language(request)]
    publication = form.fields["requires_moderation"]
    publication.label = labels["question_publication"]
    publication.choices = [("true", labels["approve_first"]), ("false", labels["publish_automatically"])]
    publication.help_text = labels["question_publication_help"]
    basic_fields = (form["title"], form["event_name"], form["requires_moderation"])
    optional_fields = [field for field in form.visible_fields() if field not in basic_fields]
    return _render(
        request, "session_settings", status=status, form=form, session=session,
        basic_fields=basic_fields, optional_fields=optional_fields,
        open_options=any(field.errors for field in optional_fields),
    )


@staff_endpoint
@require_http_methods(["GET", "HEAD", "POST"])
@csrf_protect
def session_delete(request, session_id):
    if not request.user.is_superuser:
        raise PermissionDenied
    status = 200
    if request.method == "POST":
        try:
            services.delete_session(session_id, request.user)
        except services.Conflict:
            status = 409
        else:
            messages.success(request, DASHBOARD_COPY[request_language(request)]["session_deleted"])
            return HttpResponseRedirect(reverse("live_qa:dashboard"), status=303)
    session = get_object_or_404(QASession, pk=session_id)
    return _render(
        request, "session_delete", status=status, session=session,
        can_delete=services.session_can_be_deleted(session),
    )


@staff_endpoint
@require_safe
def members(request, session_id):
    session = get_object_or_404(sessions_for(request.user), pk=session_id)
    require_session_lead(request.user, session)
    members = Member.objects.filter(user__is_active=True, user__is_superuser=False).select_related("user")
    if not request.user.is_superuser:
        members = members.exclude(pk__in=session.assignments.filter(role=SessionRole.LEAD).values("member_id"))
    query = request.GET.get("q", "").strip()[:120]
    for part in query.split():
        match = Q(user__first_name__icontains=part) | Q(user__last_name__icontains=part)
        if part.isascii() and part.isdecimal() and len(part) < 19:
            match |= Q(pk=int(part))
        members = members.filter(match)
    members = members.order_by("user__last_name", "user__first_name", "pk")[:PAGE_SIZE]
    return JsonResponse({"members": [
        {"id": member.pk, "name": member.user.get_full_name() or f"#{member.pk}"} for member in members
    ]})
