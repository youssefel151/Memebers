import io
import json
import logging
from urllib.parse import parse_qsl, quote, urlencode
from uuid import UUID
import secrets
import csv
from zoneinfo import ZoneInfo

from django.contrib.auth.decorators import login_required
from django.contrib.auth.models import User
from django.contrib.auth.password_validation import validate_password
from django.contrib import messages
from django.core.exceptions import ValidationError, PermissionDenied
from django.core.validators import validate_email
from django.core.mail import EmailMultiAlternatives, send_mail
from django.conf import settings
from django.db import connection, transaction, IntegrityError
from django.db.models import Q, Sum, Prefetch, Count, Exists, F, OuterRef
from django.core.paginator import Paginator
from django.http import HttpResponse, Http404, JsonResponse, FileResponse
from django.shortcuts import render, redirect, get_object_or_404
from django.template.loader import render_to_string
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_POST, require_safe
from django.views.decorators.cache import never_cache
from django.views.decorators.debug import sensitive_post_parameters
from live_qa.access import can_open_dashboard as can_open_live_dashboard
from .models import Member, Event, Attendance, Announcement, Message, Guest, EventRegistration, Responsibility, Project, Task, EventFeedback, LearningResource, JoinApplication, Notification, Partner, BudgetEntry
from .workspace_data import counts_for, grants_for, inbox_rows, thread_for
from .forms import EventForm, AnnouncementForm, MemberPermissionsForm, ResponsibilityForm, ProjectForm, TaskForm, EventFeedbackForm, LearningResourceForm, JoinApplicationForm, BudgetEntryForm, ProfileSettingsForm, SubmissionAgreementForm
from .privacy import submission_acceptance
from .permissions import capability_required, has_capability
from .emailing import email_site_url, request_language
from .application_access import application_access_level, applications_visible_to, pending_applications_count
from .storage import VercelBlobStorageError
from .qr import qr_png

logger = logging.getLogger(__name__)
security_logger = logging.getLogger("core.security")


def _parse_id(value):
    if not isinstance(value, (str, int)) or isinstance(value, bool):
        return None
    value = str(value)
    if len(value) > 19 or not value.isascii() or not value.isdecimal():
        return None
    number = int(value)
    return number if 0 < number <= 2**63 - 1 else None


def _qr_png(text):
    return HttpResponse(qr_png(text), content_type="image/png")


def _email_link(request, path):
    return f"{email_site_url(request)}{path}"


def _member_setup_url(request, user):
    from django.contrib.auth.tokens import default_token_generator
    from django.utils.encoding import force_bytes
    from django.utils.http import urlsafe_base64_encode

    uid = urlsafe_base64_encode(force_bytes(user.pk))
    token = default_token_generator.make_token(user)
    return _email_link(request, f"/password/reset/{uid}/{token}/")


def _send_member_welcome_email(request, user, *, initial_password_set=False):
    setup_url = _member_setup_url(request, user)
    language = request_language(request)
    context = {
        "first_name": user.first_name or user.get_username(),
        "login_email": user.email or user.get_username(),
        "signin_url": _email_link(request, "/login/"),
        "setup_url": setup_url,
        "site_url": email_site_url(request),
        "language": language,
        "initial_password_set": initial_password_set,
    }
    subject = "Your Orionex member account is ready" if language == "en" else "Votre compte membre Orionex est prêt"
    text_body = render_to_string("core/emails/member_setup.txt", context)
    html_body = render_to_string("core/emails/member_setup.html", context)
    message = EmailMultiAlternatives(subject, text_body, None, [context["login_email"]])
    message.attach_alternative(html_body, "text/html")
    try:
        sent = message.send() == 1
    except Exception:
        logger.error("Member welcome email delivery failed (user_id=%s).", user.pk)
        return setup_url, False
    if not sent:
        logger.warning("Member welcome email was not accepted by the email backend (user_id=%s).", user.pk)
    else:
        Member.objects.filter(user=user).update(password_email_sent_at=timezone.now())
    return setup_url, sent


def _create_or_link_application_member(application):
    email = application.email.strip().lower()
    existing_user = User.objects.filter(
        Q(username__iexact=email) | Q(email__iexact=email)
    ).order_by("pk").first()
    user = existing_user
    if user is None:
        try:
            with transaction.atomic():
                user = User.objects.create_user(
                    username=email,
                    email=email,
                    first_name=application.first_name,
                    last_name=application.last_name,
                    password=secrets.token_urlsafe(32),
                    is_active=True,
                )
        except IntegrityError:
            user = User.objects.filter(
                Q(username__iexact=email) | Q(email__iexact=email)
            ).order_by("pk").first()
            if user is None:
                raise

    member = Member.objects.filter(user=user).first()
    if member is not None:
        return member
    try:
        with transaction.atomic():
            return Member.objects.create(user=user, phone=application.phone)
    except IntegrityError:
        # A concurrent request may have created the member after the lookup above.
        # If this was another integrity problem (for example, a database constraint),
        # preserve the original error instead of masking it with DoesNotExist.
        member = Member.objects.filter(user=user).first()
        if member is None:
            raise
        return member


def _event_is_full(event, exclude_guest_id=None):
    if not event.capacity:
        return False
    approved_guests = event.guests.filter(status="approved")
    if exclude_guest_id:
        approved_guests = approved_guests.exclude(pk=exclude_guest_id)
    occupied = event.member_registrations.count() + approved_guests.count()
    return occupied >= event.capacity


def _safe_csv_cell(value):
    if isinstance(value, str) and value.lstrip().startswith(("=", "+", "-", "@", "\t", "\r")):
        return "'" + value
    return value


def _can_manage_projects(user):
    return has_capability(user, "can_manage_members") or has_capability(user, "can_manage_events")


def landing(request):
    if request.user.is_authenticated:
        return redirect("/home/")
    now = timezone.now()
    upcoming = Event.objects.filter(registration_open=True, date__gte=now).order_by("date")[:3]
    return render(request, "core/landing.html", {"upcoming": upcoming, "member_count": Member.objects.count(), "upcoming_count": Event.objects.filter(date__gte=now).count(), "open_registration_count": Event.objects.filter(date__gte=now, registration_open=True).count()})


@never_cache
@require_safe
def member_qr(request, token):
    if not request.user.is_authenticated:
        raise Http404
    passes = Member.objects.filter(qr_token=token, user__is_active=True)
    if not has_capability(request.user, "can_manage_members"):
        passes = passes.filter(user=request.user)
    if not passes.exists():
        raise Http404
    return _qr_png(token)


@never_cache
@require_safe
def guest_qr(request, token):
    if not Guest.objects.filter(qr_token=token, status="approved").exists():
        raise Http404
    return _qr_png(token)


@never_cache
@require_safe
def invite(request, token):
    guest = get_object_or_404(Guest.objects.select_related("event"), qr_token=token)
    return render(request, "core/invite.html", {"guest": guest})


def register(request):
    agreement = SubmissionAgreementForm(request.POST if request.method == "POST" else None)
    events = Event.objects.filter(
        registration_open=True, date__gte=timezone.now()
    ).order_by("date")
    error = ""
    done = request.GET.get("done") == "1"
    selected_event = request.GET.get("event", "")
    if not events.filter(id=_parse_id(selected_event)).exists():
        selected_event = ""
    if not selected_event and events.count() == 1:
        selected_event = str(events.first().id)
    values = {"name": "", "email": "", "phone": "", "event": selected_event}

    if request.method == "POST":
        if request.POST.get("website"):
            return redirect("/register/?done=1")

        name = request.POST.get("name", "").strip()[:200]
        email = request.POST.get("email", "").strip().lower()
        phone = request.POST.get("phone", "").strip()[:30]
        values = {
            "name": name,
            "email": email,
            "phone": phone,
            "event": request.POST.get("event", ""),
        }

        try:
            event = events.get(id=_parse_id(request.POST.get("event")))
        except (Event.DoesNotExist, ValueError, TypeError):
            event = None

        try:
            validate_email(email)
            email_ok = len(email) <= Guest._meta.get_field("email").max_length
        except ValidationError:
            email_ok = False

        if not name:
            error = "Please enter your name."
        elif any("\x00" in value for value in (name, phone)):
            error = "Remove unsupported characters and try again."
        elif not email_ok:
            error = "Please enter a valid email address."
        elif event is None:
            error = "Please choose an event that is open for registration."
        elif agreement.is_valid():
            with transaction.atomic():
                event = Event.objects.select_for_update().filter(
                    pk=event.pk, registration_open=True, date__gte=timezone.now()
                ).first()
                if event is None:
                    error = "Please choose an event that is open for registration."
                elif _event_is_full(event):
                    error = "This event has reached capacity."
                elif not Guest.objects.filter(event=event, email__iexact=email).exists():
                    Guest.objects.create(
                        event=event, name=name, email=email, phone=phone, status="pending",
                        **submission_acceptance(),
                    )
            if not error:
                return redirect("/register/?done=1")

    return render(
        request,
        "core/register.html",
        {
            "events": events,
            "error": error,
            "values": values,
            "done": done,
            "agreement": agreement,
            "selected_event": events.filter(id=_parse_id(values["event"])).first(),
            "event_picker": not events.filter(id=_parse_id(values["event"])).exists() and events.count() > 1,
        },
    )


@capability_required("can_manage_members")
def members_list(request):
    if request.method == "POST":
        if request.POST.get("action") == "team_visibility":
            member = get_object_or_404(Member.objects.select_related("user"), pk=_parse_id(request.POST.get("member_id")))
            if member.user.is_superuser:
                messages.error(request, "Public team visibility cannot be changed for a superuser here.")
            else:
                member.public_team_visible = "public_team_visible" in request.POST
                member.save(update_fields=["public_team_visible"])
                status = member.public_team_status
                if status == Member.PublicTeamStatus.AWAITING_OPT_IN:
                    messages.info(request, "Visibility saved. The member can opt in from Settings.")
                elif status == Member.PublicTeamStatus.DISABLED:
                    messages.info(request, "Visibility saved. Disabled accounts stay hidden.")
                else:
                    messages.success(request, f"Public team visibility updated for {member}.")
            return redirect("members")
        if not has_capability(request.user, "can_manage_permissions"):
            raise PermissionDenied
        member = get_object_or_404(Member.objects.select_related("user"), pk=_parse_id(request.POST.get("member_id")))
        if member.user.is_superuser or member.user_id == request.user.id:
            messages.error(request, "You cannot change your own app permissions or a superuser's access here.")
        else:
            form = MemberPermissionsForm(request.POST, instance=member)
            if form.is_valid():
                member = form.save(commit=False)
                member.save(update_fields=form.fields)
                security_logger.info("Member permissions changed actor=%s target=%s", request.user.pk, member.pk)
                messages.success(request, f"App permissions updated for {member}.")
            else:
                messages.error(request, "Please review the permission settings and try again.")
        return redirect("members")
    all_members = Member.objects.select_related("user").prefetch_related("responsibilities")
    counts = all_members.aggregate(
        total=Count("pk"),
        active=Count("pk", filter=Q(user__is_active=True)),
        disabled=Count("pk", filter=Q(user__is_active=False)),
    )
    status_filter = request.GET.get("status", "all")
    if status_filter not in {"all", "active", "disabled"}:
        status_filter = "all"
    members = all_members.order_by("user__first_name", "user__last_name")
    if status_filter == "active":
        members = members.filter(user__is_active=True)
    elif status_filter == "disabled":
        members = members.filter(user__is_active=False)
    query = request.GET.get("q", "").strip()
    if query:
        members = members.filter(Q(user__first_name__icontains=query) | Q(user__last_name__icontains=query) | Q(user__email__icontains=query))
    page = Paginator(members, 25).get_page(request.GET.get("page"))
    application_member_ids = set(JoinApplication.objects.filter(
        member_id__in=[member.pk for member in page], member__isnull=False
    ).values_list("member_id", flat=True))
    for member in page:
        member.permissions_form = MemberPermissionsForm(instance=member, auto_id=f"member-{member.pk}-%s")
        member.new_from_application = member.pk in application_member_ids
    setup_link = request.session.pop("member_password_setup_link", None)
    if settings.PRODUCTION and not request.user.is_superuser:
        setup_link = None
    return render(request, "core/members.html", {
        "members": page,
        "query": query,
        "status_filter": status_filter,
        "member_counts": counts,
        "setup_link": setup_link,
    })


@capability_required("can_manage_members")
@require_POST
def toggle_member_access(request, member_id):
    with transaction.atomic():
        member = get_object_or_404(Member.objects.select_related("user"), pk=member_id)
        active_superuser_ids = []
        if member.user.is_superuser and request.user.is_superuser:
            active_superuser_ids = list(
                User.objects.select_for_update()
                .filter(is_superuser=True, is_active=True)
                .order_by("pk")
                .values_list("pk", flat=True)
            )
        user = User.objects.select_for_update().get(pk=member.user_id)
        if user.is_active and user.pk == request.user.pk:
            messages.error(request, "You cannot disable your own account.")
        elif user.is_superuser and not request.user.is_superuser:
            messages.error(request, "Only a superuser can change access for a superuser account.")
        elif user.is_active and user.is_superuser:
            if len(active_superuser_ids) <= 1:
                messages.error(request, "The last active superuser account cannot be disabled.")
            else:
                user.is_active = False
                user.save(update_fields=["is_active"])
                Member.objects.filter(pk=member.pk).update(session_version=F("session_version") + 1)
                security_logger.info("Member access disabled actor=%s target=%s", request.user.pk, member.pk)
                messages.success(request, f"Access disabled for {member}.")
        else:
            user.is_active = not user.is_active
            user.save(update_fields=["is_active"])
            if not user.is_active:
                Member.objects.filter(pk=member.pk).update(session_version=F("session_version") + 1)
            security_logger.info("Member access changed actor=%s target=%s active=%s", request.user.pk, member.pk, user.is_active)
            state = "enabled" if user.is_active else "disabled"
            messages.success(request, f"Access {state} for {member}.")
    return redirect("members")


@capability_required("can_manage_permissions")
def responsibilities_list(request):
    create_form = ResponsibilityForm(prefix="new")
    bound_edit = None
    bound_edit_id = None

    if request.method == "POST":
        action = request.POST.get("action")
        if action == "create":
            create_form = ResponsibilityForm(request.POST, prefix="new")
            if create_form.is_valid():
                responsibility = create_form.save()
                messages.success(request, f"Responsibility '{responsibility.name}' was added.")
                return redirect("responsibilities")
            messages.error(request, "Please correct the responsibility details below.")
        elif action == "update":
            responsibility = get_object_or_404(Responsibility, pk=_parse_id(request.POST.get("responsibility_id")))
            bound_edit = ResponsibilityForm(
                request.POST, instance=responsibility, prefix=f"r{responsibility.pk}"
            )
            bound_edit_id = responsibility.pk
            if bound_edit.is_valid():
                bound_edit.save()
                messages.success(request, f"Responsibility '{responsibility.name}' was updated.")
                return redirect("responsibilities")
            messages.error(request, "Please correct the responsibility details below.")

    rows = []
    for responsibility in Responsibility.objects.prefetch_related("members__user"):
        form = bound_edit if responsibility.pk == bound_edit_id else ResponsibilityForm(
            instance=responsibility, prefix=f"r{responsibility.pk}"
        )
        rows.append({"responsibility": responsibility, "form": form})
    return render(request, "core/responsibilities.html", {
        "create_form": create_form,
        "responsibility_rows": rows,
    })


@capability_required("can_manage_permissions")
def responsibility_delete(request, responsibility_id):
    responsibility = get_object_or_404(Responsibility, pk=responsibility_id)
    if request.method == "POST":
        name = responsibility.name
        responsibility.delete()
        messages.success(request, f"Responsibility '{name}' was deleted.")
        return redirect("responsibilities")
    return render(request, "core/confirm_delete.html", {
        "title": "Delete responsibility",
        "object_name": responsibility.name,
        "warning": "This removes this responsibility and its assignments from all members.",
        "cancel_url": "/responsibilities/",
    })


@capability_required("can_manage_members")
def member_remove(request, member_id):
    member = get_object_or_404(Member.objects.select_related("user"), pk=member_id)
    if member.user.is_superuser or member.user_id == request.user.id:
        messages.error(request, "You cannot remove your own account or a superuser here.")
        return redirect("members")
    if request.method == "POST":
        name = str(member)
        member.user.delete()
        security_logger.info("Member removed actor=%s target=%s", request.user.pk, member_id)
        messages.success(request, f"{name} and their sign-in account were removed.")
        return redirect("members")
    return render(request, "core/confirm_delete.html", {
        "title": "Remove member",
        "object_name": str(member),
        "warning": "This permanently removes the member account, messages, RSVPs, and attendance records.",
        "cancel_url": "/members/",
    })


@capability_required("can_manage_guests")
def guests_list(request):
    if request.method == "POST":
        action = request.POST.get("action")
        if action == "delete":
            with transaction.atomic():
                guest = get_object_or_404(
                    Guest.objects.select_for_update(), pk=_parse_id(request.POST.get("guest_id"))
                )
                if guest.checked_in_at:
                    messages.error(
                        request,
                        f"{guest.name} has already checked in. The guest cannot be removed because this would erase attendance history.",
                    )
                else:
                    guest.delete()
                    messages.success(request, "Guest removed.")
            return _guest_list_redirect(request)

        guest = get_object_or_404(Guest, id=_parse_id(request.POST.get("guest_id")))
        if action == "approve":
            with transaction.atomic():
                event = Event.objects.select_for_update().get(pk=guest.event_id)
                guest = Guest.objects.select_for_update().get(pk=guest.pk)
                if _event_is_full(event, exclude_guest_id=guest.pk):
                    messages.error(request, f"{event.title} is at capacity; {guest.name} was not approved.")
                    return _guest_list_redirect(request)
                guest.status = "approved"
                guest.save(update_fields=["status"])
            sent = False
            email_failed = False
            if guest.email:
                invitation_url = _email_link(request, f"/invite/{guest.qr_token}/")
                event_time = timezone.localtime(guest.event.date, ZoneInfo("Africa/Casablanca"))
                language = request_language(request)
                context = {
                    "guest_name": guest.name,
                    "event_title": guest.event.title,
                    "event_time": event_time,
                    "invitation_url": invitation_url,
                    "site_url": email_site_url(request),
                    "language": language,
                }
                subject = ("Your invitation: " if language == "en" else "Votre invitation : ") + guest.event.title
                text_body = render_to_string("core/emails/guest_approval.txt", context)
                html_body = render_to_string("core/emails/guest_approval.html", context)
                email = EmailMultiAlternatives(subject, text_body, None, [guest.email])
                email.attach_alternative(html_body, "text/html")
                try:
                    sent = email.send() == 1
                    email_failed = not sent
                except Exception:
                    email_failed = True
                    logger.error("Guest approval email delivery failed (guest_id=%s).", guest.pk)
            messages.success(request, f"{guest.name} is approved." + (
                " Invitation email was written to the application console; configure SMTP to deliver it."
                if sent and "console.EmailBackend" in settings.EMAIL_BACKEND else
                " Invitation email sent." if sent else ""
            ))
            if email_failed:
                messages.error(request, "Guest approved, but the invitation email could not be sent. Use the invitation link shown below.")
        elif action == "reject":
            guest.status = "rejected"
            guest.save(update_fields=["status"])
            messages.success(request, f"{guest.name} was declined.")
        else:
            messages.error(request, "Choose approve or decline to update this guest.")
        return _guest_list_redirect(request)

    guests = Guest.objects.select_related("event").order_by("-event__date", "status", "name")
    status_filter = request.GET.get("status", "")
    event_filter = request.GET.get("event", "")
    query = request.GET.get("q", "").strip()
    if event_filter.isdigit():
        guests = guests.filter(event_id=int(event_filter))
    if query:
        guests = guests.filter(Q(name__icontains=query) | Q(email__icontains=query) | Q(phone__icontains=query))
    # Keep every tab count scoped to the same search and event, before pagination.
    counts = guests.aggregate(
        total=Count("pk"),
        pending=Count("pk", filter=Q(status="pending")),
        approved=Count("pk", filter=Q(status="approved")),
        rejected=Count("pk", filter=Q(status="rejected")),
        checked=Count("pk", filter=Q(checked_in_at__isnull=False)),
    )
    tabs = [
        ("", "All", counts["total"]), ("pending", "Pending", counts["pending"]),
        ("approved", "Approved", counts["approved"]), ("rejected", "Declined", counts["rejected"]),
        ("checked", "Checked in", counts["checked"]),
    ]
    if status_filter == "checked":
        guests = guests.filter(checked_in_at__isnull=False)
    elif status_filter in {"pending", "approved", "rejected"}:
        guests = guests.filter(status=status_filter)
    else:
        status_filter = ""
    event_groups = []
    matching_events = Event.objects.filter(guests__in=guests).distinct().order_by("date")
    for event in matching_events:
        event_guests = guests.filter(event=event).order_by("name", "pk")
        page = Paginator(event_guests, 25).get_page(request.GET.get(f"page_{event.id}"))
        rows = []
        for guest in page:
            link = _email_link(request, f"/invite/{guest.qr_token}/") if guest.status == "approved" else ""
            mailto = ""
            if link and guest.email:
                subject = f"Your invitation: {guest.event.title}"
                body = (
                    f"Hello {guest.name},\n\nYour registration for {guest.event.title} on "
                    f"{timezone.localtime(guest.event.date):%d/%m/%Y %H:%M} has been approved.\n\n"
                    f"Your personal invitation and QR code are here:\n{link}\n\n"
                    "Please show the QR code at the entrance.\n"
                )
                mailto = f"mailto:{guest.email}?subject={quote(subject)}&body={quote(body)}"
            rows.append({"guest": guest, "link": link, "mailto": mailto})
        event_groups.append({
            "event": event,
            "rows": rows,
            "page": page,
            "total": page.paginator.count,
        })
    return render(request, "core/guests.html", {"tabs": tabs, "event_groups": event_groups, "status_filter": status_filter, "event_filter": event_filter, "query": query, "events": Event.objects.order_by("date")})


def _guest_list_redirect(request):
    """Return to the list state that submitted an action, without accepting a path."""
    allowed_query_keys = {"q", "status", "event"}
    query = [
        (key, value)
        for key, value in parse_qsl(request.POST.get("return_query", ""), keep_blank_values=True)
        if key in allowed_query_keys or (key.startswith("page_") and key[5:].isdigit())
    ]
    url = "/guests/"
    if query:
        url = f"{url}?{urlencode(query)}"
    return redirect(url)


@capability_required("can_manage_events")
def event_management(request):
    if request.method == "POST":
        event = get_object_or_404(Event, id=_parse_id(request.POST.get("event_id")))
        if request.POST.get("action") == "toggle_registration":
            event.registration_open = not event.registration_open
            event.save(update_fields=["registration_open"])
            state = "open" if event.registration_open else "paused"
            _notify_members(f"Registration {state}: {event.title}", f"Registration has been {state} for this event.", f"/events/{event.pk}/")
            messages.success(request, f"Public registration is {state} for {event.title}.")
        return redirect("events")

    events = Event.objects.order_by("date")
    event_rows = [
        {
            "event": event,
            "share_url": request.build_absolute_uri(f"/register/?event={event.id}"),
        }
        for event in events
    ]
    return render(request, "core/events.html", {"event_rows": event_rows})


@capability_required("can_manage_events")
def event_edit(request, event_id=None):
    saved = None
    if request.method == "POST":
        with transaction.atomic():
            event = get_object_or_404(Event.objects.select_for_update(), id=event_id) if event_id else None
            form = EventForm(request.POST, instance=event)
            if form.is_valid():
                saved = form.save()
    else:
        event = get_object_or_404(Event, id=event_id) if event_id else None
        form = EventForm(instance=event)
    if saved is not None:
        if event is None:
            _notify_members(f"New event: {saved.title}", "A new club event is on the calendar.", f"/events/{saved.pk}/")
        elif form.has_changed():
            _notify_members(f"Event updated: {saved.title}", "Event details have changed. Check the latest information.", f"/events/{saved.pk}/")
        messages.success(request, f"{saved.title} has been saved.")
        return redirect("events")
    return render(request, "core/event_form.html", {"form": form, "event": event})


@capability_required("can_manage_events")
def event_delete(request, event_id):
    event = get_object_or_404(Event, pk=event_id)
    if request.method == "POST":
        title = event.title
        event.delete()
        messages.success(request, f"Event '{title}' and its registrations were deleted.")
        return redirect("events")
    return render(request, "core/confirm_delete.html", {
        "title": "Delete event",
        "object_name": event.title,
        "warning": "This permanently removes guest requests, member RSVPs, attendance records, and event check-in data.",
        "cancel_url": "/events/",
    })


def event_detail(request, event_id):
    if request.user.is_authenticated and not has_capability(request.user, "can_access_events"):
        raise PermissionDenied
    return render(request, "core/event_detail.html", event_snapshot(request.user, event_id))


def event_snapshot(user, event_id):
    event = get_object_or_404(Event, id=event_id)
    member = getattr(user, "member", None) if user.is_authenticated else None
    registered = bool(member and EventRegistration.objects.filter(member=member, event=event).exists())
    full = bool(event.capacity and _event_is_full(event))
    can_feedback = bool(member and timezone.localtime(event.date).date() <= timezone.localdate()
                        and Attendance.objects.filter(event=event, member=member).exists())
    has_feedback = bool(can_feedback and EventFeedback.objects.filter(event=event, member=member).exists())
    return {"event": event, "member": member, "registered": registered,
            "is_open": event.registration_open and event.date >= timezone.now(), "full": full,
            "can_feedback": can_feedback, "has_feedback": has_feedback}


@capability_required("can_access_events")
@require_POST
def event_rsvp(request, event_id):
    member = get_object_or_404(Member, user=request.user)
    with transaction.atomic():
        event = get_object_or_404(Event.objects.select_for_update(), id=event_id)
        existing = EventRegistration.objects.filter(member=member, event=event)
        if existing.exists():
            existing.delete()
            messages.success(request, f"Your RSVP for {event.title} was cancelled.")
        elif event.date < timezone.now() or not event.registration_open:
            messages.error(request, "Registration is closed for this event.")
        elif _event_is_full(event):
            messages.error(request, "This event has reached capacity.")
        else:
            EventRegistration.objects.create(member=member, event=event)
            Notification.objects.create(recipient=request.user, title=f"RSVP confirmed: {event.title}", message=f"You are registered for {event.title}.", url=f"/events/{event.pk}/")
            messages.success(request, f"You are registered for {event.title}.")
    return redirect("event_detail", event_id=event.id)


@capability_required("can_manage_events", "can_scan")
def event_report(request, event_id):
    event = get_object_or_404(Event, id=event_id)
    if request.GET.get("format") == "csv":
        response = HttpResponse(content_type="text/csv; charset=utf-8")
        response["Content-Disposition"] = f'attachment; filename="event-{event.id}-attendees.csv"'
        writer = csv.writer(response)
        writer.writerow(["Name", "Email", "Type", "Registration", "Checked in at"])
        member_ids = set(event.member_registrations.values_list("member_id", flat=True)) | set(Attendance.objects.filter(event=event).values_list("member_id", flat=True))
        for member in Member.objects.filter(id__in=member_ids).select_related("user"):
            attendance = Attendance.objects.filter(member=member, event=event).first()
            registered = EventRegistration.objects.filter(member=member, event=event).exists()
            writer.writerow([_safe_csv_cell(member.user.get_full_name()), _safe_csv_cell(member.user.email), "Member", "RSVP" if registered else "Walk-in", attendance.scanned_at.isoformat() if attendance else ""])
        for guest in event.guests.all():
            writer.writerow([_safe_csv_cell(guest.name), _safe_csv_cell(guest.email), "Guest", guest.get_status_display(), guest.checked_in_at.isoformat() if guest.checked_in_at else ""])
        return response
    member_ids = set(event.member_registrations.values_list("member_id", flat=True)) | set(Attendance.objects.filter(event=event).values_list("member_id", flat=True))
    members = Member.objects.filter(id__in=member_ids).select_related("user").order_by("user__last_name", "user__first_name")
    attendance_ids = set(Attendance.objects.filter(event=event).values_list("member_id", flat=True))
    registered_ids = set(event.member_registrations.values_list("member_id", flat=True))
    return render(request, "core/event_report.html", {"event": event, "members": members, "attendance_ids": attendance_ids, "registered_ids": registered_ids, "guests": event.guests.all(), "checked_in": Attendance.objects.filter(event=event).count() + event.guests.filter(checked_in_at__isnull=False).count()})


@capability_required("can_manage_announcements")
def announcement_list(request):
    announcements = Announcement.objects.select_related("event").order_by("-created_at")
    return render(request, "core/announcements.html", {"announcements": announcements})


@capability_required("can_manage_announcements")
def announcement_edit(request, announcement_id=None):
    announcement = get_object_or_404(Announcement, id=announcement_id) if announcement_id else None
    form = AnnouncementForm(request.POST or None, instance=announcement)
    if request.method == "POST" and form.is_valid():
        is_new = announcement is None
        changed = bool(form.changed_data)
        saved = form.save()
        if is_new and saved.published:
            _notify_members(f"New announcement: {saved.title}", saved.message[:250], "/home/")
        elif changed and saved.published:
            _notify_members(f"Announcement updated: {saved.title}", saved.message[:250], "/home/")
        messages.success(request, f"Announcement '{saved.title}' saved.")
        return redirect("announcements")
    return render(request, "core/announcement_form.html", {"form": form, "announcement": announcement})


@capability_required("can_manage_announcements")
def announcement_delete(request, announcement_id):
    announcement = get_object_or_404(Announcement, pk=announcement_id)
    if request.method == "POST":
        title = announcement.title
        announcement.delete()
        messages.success(request, f"Announcement '{title}' was deleted.")
        return redirect("announcements")
    return render(request, "core/confirm_delete.html", {
        "title": "Delete announcement",
        "object_name": announcement.title,
        "warning": "This permanently removes the announcement from member home pages.",
        "cancel_url": "/announcements/",
    })


@capability_required("can_scan")
def scan_page(request):
    events = Event.objects.filter(date__gte=timezone.now()).order_by("date")
    return render(request, "core/scan.html", {"events": events})


@capability_required("can_scan")
@require_POST
def mark_attendance(request):
    try:
        data = json.loads(request.body)
        token = UUID(data["token"])
        event = Event.objects.get(id=_parse_id(data["event"]))
        member = Member.objects.select_related("user").filter(qr_token=token).first()
        guest = None if member else Guest.objects.filter(qr_token=token).first()
    except (AttributeError, ValueError, TypeError, KeyError, ValidationError, Event.DoesNotExist):
        return JsonResponse(
            {"status": "error", "message": "Unknown QR code or event"}, status=404
        )

    if member:
        name = member.user.get_full_name() or member.user.username
        if not member.user.is_active:
            return JsonResponse(
                {"status": "error", "message": "This member account is disabled"},
                status=400,
            )
        _, created = Attendance.objects.get_or_create(member=member, event=event)
        registered = EventRegistration.objects.filter(member=member, event=event).exists()
        return JsonResponse({"status": "ok" if created else "already", "name": name, "entry_type": "rsvp" if registered else "walkin"})

    if guest:
        name = f"{guest.name} (guest)"
        if guest.status != "approved":
            return JsonResponse(
                {"status": "error", "message": f"{guest.name} is not approved"},
                status=400,
            )
        if guest.event_id != event.id:
            return JsonResponse(
                {"status": "error", "message": f"{guest.name} is invited to another event"},
                status=400,
            )
        if guest.checked_in_at:
            return JsonResponse({"status": "already", "name": name})
        checked_in = Guest.objects.filter(pk=guest.pk, status="approved", checked_in_at__isnull=True).update(checked_in_at=timezone.now())
        if checked_in:
            return JsonResponse({"status": "ok", "name": name})
        guest.refresh_from_db(fields=["status", "checked_in_at"])
        if guest.status != "approved":
            return JsonResponse({"status": "error", "message": f"{guest.name} is not approved"}, status=400)
        return JsonResponse({"status": "already", "name": name})

    return JsonResponse(
        {"status": "error", "message": "Unknown QR code or event"}, status=404
    )


@login_required
def profile(request):
    member = Member.objects.filter(user=request.user).first()

    attendances = []
    if member:
        attendances = (
            Attendance.objects.filter(member=member)
            .select_related("event")
            .order_by("-event__date")
        )
    registrations = EventRegistration.objects.filter(member=member, event__date__gte=timezone.now()).select_related("event") if member else []
    responsibilities = member.responsibilities.all() if member else []
    return render(request, "core/profile.html", {"member": member, "attendances": attendances, "registrations": registrations, "responsibilities": responsibilities})


@login_required
def profile_settings(request):
    member = getattr(request.user, "member", None)
    form = ProfileSettingsForm(
        request.POST if request.method == "POST" else None,
        auto_id="%s",
        initial={"first_name": request.user.first_name, "last_name": request.user.last_name,
                 "phone": member.phone if member else "", "directory_visible": bool(member and member.directory_visible),
                 "public_profile": bool(member and member.public_profile_consent_at)},
    )
    if request.method == "POST" and member:
        if form.is_valid():
            values = form.cleaned_data
            with transaction.atomic():
                User.objects.filter(pk=request.user.pk).update(first_name=values["first_name"], last_name=values["last_name"])
                Member.objects.filter(pk=member.pk).update(phone=values["phone"], directory_visible=values["directory_visible"])
                if values["public_profile"]:
                    Member.objects.filter(pk=member.pk, public_profile_consent_at__isnull=True).update(
                        public_profile_consent_at=timezone.now()
                    )
                else:
                    Member.objects.filter(pk=member.pk).update(public_profile_consent_at=None)
            messages.success(request, "Settings saved.")
            return redirect("/settings/")
    return render(request, "core/profile_settings.html", {"member": member, "form": form})


MANAGEMENT_CAPABILITIES = (
    "can_manage_members", "can_manage_applications", "can_review_assigned_applications",
    "can_manage_events", "can_manage_guests", "can_scan", "can_manage_permissions",
    "can_manage_announcements",
)


@login_required
def home(request):
    future_events = Event.objects.filter(date__gte=timezone.now()).order_by("date", "pk")
    can_access_events = has_capability(request.user, "can_access_events")
    upcoming = list(future_events[:4]) if can_access_events else []
    next_event = upcoming[0] if upcoming else None
    other_events = upcoming[1:]
    announcements = Announcement.objects.filter(published=True)[:3]
    member = getattr(request.user, "member", None)
    tasks = Task.objects.none()
    projects = Project.objects.none()
    can_manage_projects = _can_manage_projects(request.user)
    if member and has_capability(request.user, "can_access_projects"):
        tasks = Task.objects.filter(assignees=member, status__in=["todo", "active"])
        projects = Project.objects.filter(Q(members=member) | Q(leader=member)).distinct()
    upcoming_event_count = future_events.count() if can_access_events else 0
    admin_summary = {}
    if has_capability(request.user, "can_manage_events"):
        admin_summary["upcoming_events"] = upcoming_event_count if can_access_events else future_events.count()
    if has_capability(request.user, "can_manage_guests"):
        admin_summary["pending_guests"] = Guest.objects.filter(status="pending").count()
    if has_capability(request.user, "can_manage_applications") or has_capability(request.user, "can_review_assigned_applications"):
        admin_summary["pending_applications"] = counts_for(request, grants_for(request.user))["applications"]
    return render(
        request,
        "core/home.html",
        {
            "next_event": next_event,
            "other_events": other_events,
            "announcements": announcements,
            "my_tasks": tasks.select_related("project").annotate(
                can_open_project=Exists(projects.filter(pk=OuterRef("project_id"))),
            ).order_by("due_date", "priority", "pk")[:5],
            "my_projects": projects.annotate(task_total=Count("tasks", distinct=True)).order_by("status", "due_date", "pk")[:4],
            "can_manage_projects": can_manage_projects,
            "open_task_count": tasks.count(),
            "active_project_count": projects.filter(status="active").count(),
            "upcoming_event_count": upcoming_event_count,
            "dashboard_admin": any(has_capability(request.user, capability) for capability in MANAGEMENT_CAPABILITIES),
            "admin_summary": admin_summary,
            "can_open_live_dashboard": can_open_live_dashboard(request.user),
        },
    )


@login_required
def manage_home(request):
    allowed = any(has_capability(request.user, capability) for capability in MANAGEMENT_CAPABILITIES)
    if not allowed:
        raise PermissionDenied
    return render(request, "core/manage.html", {
        "can_open_live_dashboard": can_open_live_dashboard(request.user),
        "upcoming_event_count": Event.objects.filter(date__gte=timezone.now()).count() if has_capability(request.user, "can_manage_events") else 0,
        "pending_guest_count": Guest.objects.filter(status="pending").count() if has_capability(request.user, "can_manage_guests") else 0,
        "pending_application_count": counts_for(request, grants_for(request.user))["applications"],
        "member_count": Member.objects.count() if has_capability(request.user, "can_manage_members") else 0,
    })


@capability_required("can_access_directory")
def directory(request):
    members = (
        Member.objects.select_related("user").prefetch_related("responsibilities")
        .exclude(user=request.user)
        .filter(directory_visible=True, user__is_active=True)
        .order_by("user__first_name", "user__last_name")
    )
    query = request.GET.get("q", "").strip()
    if query:
        members = members.filter(Q(user__first_name__icontains=query) | Q(user__last_name__icontains=query) | Q(location__icontains=query) | Q(responsibilities__name__icontains=query)).distinct()
    return render(request, "core/directory.html", {"members": Paginator(members, 25).get_page(request.GET.get("page")), "query": query})


@capability_required("can_access_messages")
def inbox(request):
    active_members = (
        Member.objects.filter(user__is_active=True)
        .exclude(user=request.user)
        .select_related("user")
        .order_by("user__first_name", "user__last_name", "user__username")
    )
    compose_open = False
    compose_body = ""
    selected_recipient_id = ""

    if request.method == "POST":
        if request.POST.get("action") == "delete_conversation":
            recipient_id = _parse_id(request.POST.get("recipient_id"))
            other = get_object_or_404(
                User.objects.filter(member__isnull=False).exclude(pk=request.user.pk),
                pk=recipient_id,
            )
            thread = Message.objects.filter(
                Q(sender=request.user, recipient=other)
                | Q(sender=other, recipient=request.user)
            )
            if not thread.exists():
                raise Http404
            thread.delete()
            messages.success(request, "Conversation removed for both participants.")
            return redirect("/messages/")
        if request.POST.get("action") != "compose":
            return redirect("/messages/")
        compose_open = True
        compose_body = request.POST.get("body", "")
        selected_recipient_id = request.POST.get("recipient_id", "")
        body = compose_body.strip()
        recipient = None
        recipient_id = _parse_id(selected_recipient_id)
        if recipient_id is not None:
            recipient = (
                User.objects.filter(
                    pk=recipient_id, is_active=True, member__isnull=False
                )
                .exclude(pk=request.user.pk)
                .first()
            )

        if not body:
            messages.error(request, "Write a message before sending it.")
        elif "\x00" in body:
            messages.error(request, "Remove unsupported characters and try again.")
        elif recipient is None:
            messages.error(request, "Choose an active member other than yourself.")
        else:
            Message.objects.create(
                sender=request.user,
                recipient=recipient,
                body=body[:2000],
            )
            return redirect(f"/messages/{recipient.pk}/")

    return render(request, "core/inbox.html", {
        "conversations": inbox_rows(request.user),
        "available_members": active_members,
        "compose_open": compose_open,
        "compose_body": compose_body,
        "selected_recipient_id": selected_recipient_id,
    })


@capability_required("can_access_messages")
def conversation(request, user_id):
    other = get_object_or_404(User, id=user_id, member__isnull=False)
    if other == request.user:
        return redirect("/messages/")

    body, error = "", ""
    if request.method == "POST":
        if request.POST.get("action") == "mark_read":
            unread = Message.objects.filter(sender=other, recipient=request.user, is_read=False)
            if "through" in request.POST:
                unread = unread.filter(pk__lte=_parse_id(request.POST.get("through")) or 0)
            unread.update(is_read=True)
            return HttpResponse(status=204)
        if not other.is_active:
            messages.error(request, "You cannot send a message to a disabled member.")
            return redirect("/messages/")
        body = request.POST.get("body", "").strip()
        if "\x00" in body:
            error = "Remove unsupported characters and try again."
            body = body.replace("\x00", "")
        elif not body:
            error = "Write a message before sending it."
        else:
            Message.objects.create(sender=request.user, recipient=other, body=body[:2000])
            messages.success(request, "Message sent.")
            return redirect(f"/messages/{other.id}/")

    thread = list(thread_for(request.user, other).order_by("created_at", "pk"))
    thread_unread = any(item.recipient_id == request.user.pk and not item.is_read for item in thread)
    return render(request, "core/conversation.html", {
        "other": other, "thread": thread, "thread_unread": thread_unread, "body": body, "error": error,
    })


@capability_required("can_manage_members")
@sensitive_post_parameters("initial_password", "password_confirmation")
def add_member(request):
    error = ""
    created = None
    values = {"first_name": "", "last_name": "", "email": "", "phone": ""}

    if request.method == "POST":
        first = request.POST.get("first_name", "").strip()[:150]
        last = request.POST.get("last_name", "").strip()[:150]
        email = request.POST.get("email", "").strip().lower()
        phone = request.POST.get("phone", "").strip()[:30]
        initial_password = request.POST.get("initial_password", "")
        password_confirmation = request.POST.get("password_confirmation", "")
        values = {"first_name": first, "last_name": last, "email": email, "phone": phone}

        try:
            validate_email(email)
            email_ok = len(email) <= User._meta.get_field("username").max_length
        except ValidationError:
            email_ok = False

        if not first:
            error = "Please enter a first name."
        elif any("\x00" in value for value in (first, last, phone, initial_password)):
            error = "Remove unsupported characters and try again."
        elif not email_ok:
            error = "Please enter a valid email address."
        elif User.objects.filter(username__iexact=email).exists():
            error = "A member with this email already exists."
        elif bool(initial_password) != bool(password_confirmation):
            error = "Enter and confirm the initial password, or leave both password fields blank."
        elif initial_password and initial_password != password_confirmation:
            error = "The passwords do not match."
        else:
            try:
                if initial_password:
                    validate_password(initial_password, User(username=email, email=email, first_name=first, last_name=last))
            except ValidationError as exc:
                error = " ".join(exc.messages)
            if not error:
                try:
                    with transaction.atomic():
                        user = User.objects.create_user(
                            username=email, email=email, password=initial_password or secrets.token_urlsafe(32),
                            first_name=first, last_name=last, is_active=True,
                        )
                        Member.objects.create(user=user, phone=phone)
                except IntegrityError:
                    if not User.objects.filter(username__iexact=email).exists():
                        raise
                    error = "A member with this email already exists."
            if not error:
                setup_url, sent = _send_member_welcome_email(
                    request, user, initial_password_set=bool(initial_password)
                )
                email_failed = not sent
                if email_failed:
                    messages.error(request, "Member account created, but the welcome email could not be sent. Copy the setup link shown below and share it with the member.")
                created = {
                    "name": f"{first} {last}".strip(),
                    "email": email,
                    "sent": sent,
                    "email_failed": email_failed,
                    "setup_url": setup_url,
                    "password_set": bool(initial_password),
                    "console_email": "console.EmailBackend" in settings.EMAIL_BACKEND,
                }
                values = {"first_name": "", "last_name": "", "email": "", "phone": ""}

    return render(
        request,
        "core/add_member.html",
        {"error": error, "created": created, "values": values},
    )


@capability_required("can_manage_members")
@require_POST
def resend_member_welcome_email(request, member_id):
    member = get_object_or_404(Member.objects.select_related("user"), pk=member_id)
    if member.user.is_superuser and not request.user.is_superuser:
        raise PermissionDenied
    setup_url, sent = _send_member_welcome_email(request, member.user)
    security_logger.info("Password setup email requested actor=%s target=%s delivered=%s", request.user.pk, member.pk, sent)
    if sent:
        if "console.EmailBackend" in settings.EMAIL_BACKEND:
            request.session["member_password_setup_link"] = {"member_id": member.pk, "url": setup_url}
            messages.warning(request, f"The local console backend did not deliver a password setup email to {member.user.email or member.user.username}. Copy the link below and share it manually.")
        else:
            messages.success(request, f"Password setup email sent to {member.user.email or member.user.username}.")
    elif request.user.is_superuser or not settings.PRODUCTION:
        request.session["member_password_setup_link"] = {"member_id": member.pk, "url": setup_url}
        messages.error(request, f"Password setup email could not be sent to {member.user.email or member.user.username}. Copy the link below and share it manually.")
    else:
        messages.error(request, "Password setup email could not be sent. Retry or contact a site administrator.")
    return redirect("members")


def _notify_members(title, message, url):
    Notification.objects.bulk_create([
        Notification(recipient_id=user_id, title=title, message=message, url=url)
        for user_id in User.objects.filter(is_active=True, member__isnull=False).values_list("id", flat=True)
    ])


def about(request):
    return render(request, "core/about.html")


def _public_team_members():
    return Member.objects.filter(
        public_team_visible=True, public_profile_consent_at__isnull=False, user__is_active=True,
    ).select_related("user")


@never_cache
def team(request):
    team_members = _public_team_members().prefetch_related("responsibilities").order_by("user__first_name", "user__last_name")
    return render(request, "core/team_public.html", {"team_members": team_members})


def partner_list(request):
    return render(request, "core/partners.html", {"partners": Partner.objects.filter(active=True)})


@never_cache
def public_projects(request):
    visible_members = _public_team_members()
    projects = Project.objects.filter(public=True, status="completed").prefetch_related(Prefetch("members", queryset=visible_members, to_attr="public_members"), "tasks")
    return render(request, "core/public_projects.html", {"projects": projects})


def activity_list(request):
    if request.user.is_authenticated and not has_capability(request.user, "can_access_events"):
        raise PermissionDenied
    events = Event.objects.order_by("-date")
    return render(request, "core/activities.html", {"events": Paginator(events, 12).get_page(request.GET.get("page")), "today": timezone.now()})


@capability_required("can_access_projects")
def project_list(request):
    project = None
    form = ProjectForm()
    if request.method == "POST":
        if not _can_manage_projects(request.user):
            raise PermissionDenied
        form = ProjectForm(request.POST)
        if form.is_valid():
            project = form.save()
            creator = Member.objects.filter(user=request.user).first()
            if creator:
                project.members.add(creator)
            if not project.members.filter(pk=project.leader_id).exists() and project.leader_id:
                project.members.add(project.leader)
            messages.success(request, f"Project '{project.title}' created.")
            return redirect("project_detail", project_id=project.pk)
    projects = Project.objects.prefetch_related("members__user", "tasks").order_by("status", "due_date")
    member = Member.objects.filter(user=request.user).first()
    if not _can_manage_projects(request.user):
        projects = projects.filter(Q(members=member) | Q(leader=member)).distinct() if member else projects.none()
    return render(request, "core/projects.html", {"projects": projects, "form": form, "can_manage": _can_manage_projects(request.user)})


@capability_required("can_access_projects")
def project_detail(request, project_id):
    project = get_object_or_404(
        Project.objects.select_related("leader__user").prefetch_related("members__user", "tasks__assignees__user"),
        pk=project_id,
    )
    member = Member.objects.filter(user=request.user).first()
    can_edit = _can_manage_projects(request.user) or bool(member and project.leader_id == member.pk)
    if not can_edit and not project.members.filter(pk=getattr(member, "pk", None)).exists():
        raise PermissionDenied
    task_form = TaskForm()
    if request.method == "POST":
        if request.POST.get("action") == "status":
            task = get_object_or_404(Task, pk=_parse_id(request.POST.get("task_id")), project=project)
            if not can_edit and not task.assignees.filter(pk=getattr(member, "pk", None)).exists():
                raise PermissionDenied
            if request.POST.get("status") not in dict(Task.STATUS_CHOICES):
                raise Http404
            task.status = request.POST["status"]
            task.save(update_fields=["status"])
            messages.success(request, "Task status updated.")
            return redirect("project_detail", project_id=project.pk)
        if not can_edit:
            raise PermissionDenied
        task_form = TaskForm(request.POST)
        if task_form.is_valid():
            task = task_form.save(commit=False)
            task.project = project
            task.save()
            task_form.save_m2m()
            project.members.add(*task.assignees.all())
            for assignee in task.assignees.select_related("user"):
                Notification.objects.create(recipient=assignee.user, title=f"New task: {task.title}", message=f"Assigned in {project.title}", url=f"/projects/{project.pk}/")
            messages.success(request, f"Task '{task.title}' added.")
            return redirect("project_detail", project_id=project.pk)
    tasks = list(project.tasks.all())
    return render(request, "core/project_detail.html", {
        "project": project,
        "tasks": tasks,
        "completed_tasks": sum(task.status == "done" for task in tasks),
        "member": member,
        "task_form": task_form,
        "can_edit": can_edit,
    })


@capability_required("can_access_projects")
def project_edit(request, project_id):
    project = get_object_or_404(Project, pk=project_id)
    member = Member.objects.filter(user=request.user).first()
    if not (_can_manage_projects(request.user) or (member and project.leader_id == member.pk)):
        raise PermissionDenied
    form = ProjectForm(request.POST or None, instance=project)
    if request.method == "POST" and form.is_valid():
        saved = form.save()
        if saved.leader_id:
            saved.members.add(saved.leader)
        messages.success(request, "Project updated.")
        return redirect("project_detail", project_id=saved.pk)
    return render(request, "core/simple_form.html", {"form": form, "title": "Edit project", "cancel_url": f"/projects/{project.pk}/"})


@capability_required("can_access_projects")
def task_list(request):
    member = Member.objects.filter(user=request.user).first()
    tasks = Task.objects.select_related("project").prefetch_related("assignees__user")
    if not _can_manage_projects(request.user):
        tasks = tasks.filter(assignees=member) if member else tasks.none()
    return render(request, "core/tasks.html", {"tasks": tasks.order_by("status", "due_date"), "today": timezone.localdate()})


@capability_required("can_access_calendar")
def calendar(request):
    view = request.GET.get("view", "month")
    today = timezone.localdate()
    month = today.replace(day=1)
    week_date = today
    try:
        month = month.replace(year=int(request.GET.get("year", month.year)), month=int(request.GET.get("month", month.month)))
    except (ValueError, TypeError):
        pass
    if not 2 <= month.year <= 9998:
        month = today.replace(day=1)
    if view == "week":
        try:
            week_date = timezone.datetime.strptime(request.GET.get("date", today.isoformat()), "%Y-%m-%d").date()
        except (ValueError, TypeError):
            week_date = today
        if not 2 <= week_date.year <= 9998:
            week_date = today
        start_date = week_date - timezone.timedelta(days=week_date.weekday())
        end_date = start_date + timezone.timedelta(days=7)
        previous = start_date - timezone.timedelta(days=7)
        next_period = start_date + timezone.timedelta(days=7)
    else:
        next_period = (month.replace(day=28) + timezone.timedelta(days=4)).replace(day=1)
        previous = (month - timezone.timedelta(days=1)).replace(day=1)
        start_date, end_date = month, next_period
    start = timezone.make_aware(timezone.datetime.combine(start_date, timezone.datetime.min.time()))
    end = timezone.make_aware(timezone.datetime.combine(end_date, timezone.datetime.min.time()))
    entries = []
    for event in Event.objects.filter(date__gte=start, date__lt=end).order_by("date"):
        entries.append({"date": timezone.localtime(event.date).date(), "time": timezone.localtime(event.date).strftime("%H:%M"), "title": event.title, "kind": "Event", "url": f"/events/{event.pk}/", "place": event.place})
    member = Member.objects.filter(user=request.user).first()
    projects = Project.objects.filter(due_date__gte=start_date, due_date__lt=end_date).order_by("due_date")
    if not _can_manage_projects(request.user):
        projects = projects.filter(Q(members=member) | Q(leader=member)).distinct() if member else projects.none()
    entries.extend({"date": p.due_date, "time": "", "title": f"{p.title} deadline", "kind": "Project", "url": f"/projects/{p.pk}/", "place": ""} for p in projects)
    entries.sort(key=lambda item: (item["date"], item["time"], item["title"]))
    return render(request, "core/calendar.html", {"month": month, "entries": entries, "previous": previous, "next": next_period, "view": view, "week_start": start_date, "week_end": end_date - timezone.timedelta(days=1)})


def _refresh_reminders(request):
    member = Member.objects.filter(user=request.user).first()
    if member is None:
        return False
    today = timezone.localdate()
    now = timezone.now()
    created = False
    with transaction.atomic():
        User.objects.select_for_update().get(pk=request.user.pk)
        upcoming = EventRegistration.objects.filter(member=member, event__date__gte=now, event__date__lte=now + timezone.timedelta(days=1)).select_related("event")
        for registration in upcoming:
            title = f"Event reminder: {registration.event.title}"
            url = f"/events/{registration.event_id}/"
            if not Notification.objects.filter(recipient=request.user, title=title, url=url, created_at__date=today).exists():
                Notification.objects.create(recipient=request.user, title=title, message="Your event is coming up within 24 hours.", url=url)
                created = True
        due_tasks = Task.objects.filter(assignees=member, status__in=["todo", "active"], due_date__gte=today, due_date__lte=today + timezone.timedelta(days=3)).select_related("project").distinct()
        for task in due_tasks:
            title = f"Task reminder: {task.title}"
            url = f"/projects/{task.project_id}/"
            if not Notification.objects.filter(recipient=request.user, title=title, url=url, created_at__date=today).exists():
                Notification.objects.create(recipient=request.user, title=title, message=f"Due {task.due_date:%d %b %Y} in {task.project.title}.", url=url)
                created = True
    return created


@capability_required("can_access_notifications")
def notifications(request):
    if request.method == "POST":
        action = request.POST.get("action")
        if action == "refresh_reminders":
            return HttpResponse(status=200 if _refresh_reminders(request) else 204)
        qs = Notification.objects.filter(recipient=request.user)
        if action == "read_all":
            updated = qs.filter(read_at__isnull=True).update(read_at=timezone.now())
        else:
            updated = qs.filter(pk=_parse_id(request.POST.get("notification_id")), read_at__isnull=True).update(read_at=timezone.now())
        if updated:
            messages.success(request, "Notifications marked as read.")
        return redirect("notifications")
    return render(request, "core/notifications.html", {"notifications": Notification.objects.filter(recipient=request.user).order_by("-created_at", "-pk")[:100]})


@capability_required("can_access_events")
def submit_feedback(request, event_id):
    event = get_object_or_404(Event, pk=event_id)
    member = get_object_or_404(Member, user=request.user)
    if event.date.date() > timezone.localdate() or not (Attendance.objects.filter(event=event, member=member).exists() or EventRegistration.objects.filter(event=event, member=member).exists()):
        raise PermissionDenied
    existing = EventFeedback.objects.filter(event=event, member=member).first()
    form = EventFeedbackForm(request.POST or None, instance=existing)
    if request.method == "POST" and form.is_valid():
        feedback = form.save(commit=False)
        feedback.event, feedback.member = event, member
        feedback.save()
        messages.success(request, "Thank you for sharing your feedback.")
        return redirect("event_detail", event_id=event.pk)
    return render(request, "core/simple_form.html", {"form": form, "title": f"Feedback: {event.title}", "cancel_url": f"/events/{event.pk}/"})


@capability_required("can_manage_events")
def feedback_report(request):
    events = Event.objects.filter(feedback__isnull=False).distinct().prefetch_related("feedback__member__user")
    if request.GET.get("format") == "csv":
        response = HttpResponse(content_type="text/csv; charset=utf-8")
        response["Content-Disposition"] = 'attachment; filename="orionex-event-feedback.csv"'
        writer = csv.writer(response)
        writer.writerow(["Event", "Member", "Rating", "Comments", "Submitted at"])
        for event in events:
            for item in event.feedback.all():
                writer.writerow([_safe_csv_cell(event.title), _safe_csv_cell(str(item.member)), item.rating, _safe_csv_cell(item.comments), item.created_at.isoformat()])
        return response
    return render(request, "core/feedback_report.html", {"events": events})


@capability_required("can_access_resources")
def resources(request):
    can_manage_resources = has_capability(request.user, "can_manage_members")
    if request.method != "GET":
        raise PermissionDenied
    items = LearningResource.objects.select_related("contributor__user").order_by("-created_at", "-pk")
    query = request.GET.get("q", "").strip()
    if query:
        items = items.filter(Q(title__icontains=query) | Q(description__icontains=query) | Q(topic__icontains=query))
    return render(request, "core/resources.html", {"items": items, "query": query, "can_manage_resources": can_manage_resources})


@capability_required("can_manage_members")
def resource_add(request):
    form = LearningResourceForm(request.POST or None, request.FILES or None)
    if request.method == "POST" and form.is_valid():
        resource = form.save(commit=False)
        resource.contributor = Member.objects.filter(user=request.user).first()
        try:
            resource.save()
        except VercelBlobStorageError:
            logger.error("Could not store uploaded library resource.")
            messages.error(request, "File storage is unavailable. Please try again.")
        except Exception:
            logger.error("Could not create library resource.")
            messages.error(request, "The resource could not be added. Please try again.")
        else:
            messages.success(request, "Resource added to the library.")
            return redirect("resources")
    return render(request, "core/resource_form.html", {"form": form, "title": "Add a library resource", "cancel_url": "/resources/"})


@capability_required("can_manage_members")
def resource_edit(request, resource_id):
    resource = get_object_or_404(LearningResource, pk=resource_id)
    previous_file = resource.file
    form = LearningResourceForm(request.POST or None, request.FILES or None, instance=resource)
    if request.method == "POST" and form.is_valid():
        try:
            saved = form.save()
        except VercelBlobStorageError:
            logger.error("Could not store updated library resource.")
            messages.error(request, "File storage is unavailable. Please try again.")
        except Exception:
            logger.error("Could not update library resource (resource_id=%s).", resource.pk)
            messages.error(request, "The resource could not be updated. Please try again.")
        else:
            if previous_file and previous_file.name != saved.file.name:
                try:
                    previous_file.delete(save=False)
                except VercelBlobStorageError:
                    logger.error("Could not remove replaced library file (resource_id=%s).", resource.pk)
                    messages.warning(request, "The resource was updated, but the previous file could not be removed.")
            messages.success(request, f"Resource '{saved.title}' updated.")
            return redirect("resources")
    return render(request, "core/resource_form.html", {"form": form, "title": "Edit library resource", "cancel_url": "/resources/", "resource": resource})


@capability_required("can_manage_members")
def resource_delete(request, resource_id):
    resource = get_object_or_404(LearningResource, pk=resource_id)
    if request.method == "POST":
        title = resource.title
        try:
            if resource.file:
                resource.file.delete(save=False)
        except VercelBlobStorageError:
            logger.error("Could not remove library file (resource_id=%s).", resource.pk)
            messages.error(request, "File storage is unavailable. Please try again.")
            return redirect("resources")
        resource.delete()
        messages.success(request, f"Resource '{title}' deleted.")
        return redirect("resources")
    return render(request, "core/confirm_delete.html", {
        "title": "Delete library resource",
        "object_name": resource.title,
        "warning": "This permanently removes the resource and its uploaded file from the library.",
        "cancel_url": "/resources/",
    })


@never_cache
@capability_required("can_access_resources")
def resource_file(request, resource_id):
    resource = get_object_or_404(LearningResource, pk=resource_id)
    if not resource.file:
        raise Http404
    try:
        file_handle = resource.file.open("rb")
    except (FileNotFoundError, VercelBlobStorageError):
        logger.error("Could not retrieve library file (resource_id=%s).", resource.pk)
        raise Http404 from None
    return FileResponse(file_handle, as_attachment=True, filename=resource.file.name.rsplit("/", 1)[-1], content_type="application/octet-stream")


def _notify_new_application(application_id, recipient, review_url):
    try:
        validate_email(recipient)
        sent = send_mail(
            f"New Orionex membership application #{application_id}",
            f"Orionex received membership application #{application_id}.\n\n"
            f"Sign in to review pending applications.\n{review_url}",
            settings.DEFAULT_FROM_EMAIL,
            [recipient],
        )
    except Exception:
        logger.error("Application alert delivery failed (application_id=%s).", application_id)
        return
    if not sent:
        logger.warning("Application alert was not accepted (application_id=%s).", application_id)


def apply_to_join(request):
    data = request.POST if request.method == "POST" else None
    form = JoinApplicationForm(data)
    agreement = SubmissionAgreementForm(data)
    if request.method == "POST" and all((form.is_valid(), agreement.is_valid())):
        application = form.save(commit=False)
        for field, value in submission_acceptance().items():
            setattr(application, field, value)
        with transaction.atomic():
            # Serialize simultaneous submissions even when no row exists yet.
            if connection.vendor == "postgresql":
                with connection.cursor() as cursor:
                    cursor.execute(
                        "SELECT pg_advisory_xact_lock(72104, hashtext(%s))",
                        [application.email],
                    )
            if JoinApplication.objects.filter(email__iexact=application.email).exists():
                return redirect(f"{request.path}?received=1")
            application.save()
        recipient = settings.ORIONEX_APPLICATION_ALERT_EMAIL
        if recipient:
            review_url = _email_link(request, reverse("applications") + "?filter=pending")
            transaction.on_commit(lambda: _notify_new_application(application.pk, recipient, review_url))
        return redirect(f"{request.path}?received=1")
    return render(request, "core/apply.html", {
        "form": form,
        "agreement": agreement,
        "submitted": request.method == "GET" and request.GET.get("received") == "1",
    })


@capability_required("can_manage_applications", "can_review_assigned_applications")
def applications(request):
    access_level = application_access_level(request.user)
    if access_level is None:
        raise PermissionDenied

    if request.method == "POST":
        action = request.POST.get("action", "status")
        if action in {"delete", "assign"} and access_level != "manager":
            raise PermissionDenied

        if action == "delete":
            item = get_object_or_404(JoinApplication, pk=_parse_id(request.POST.get("application_id")))
            application_id = item.pk
            item.delete()
            security_logger.info("Application removed actor=%s application=%s", request.user.pk, application_id)
            messages.success(request, "Join application removed.")
            return redirect(request.get_full_path())

        if action == "assign":
            item = get_object_or_404(JoinApplication, pk=_parse_id(request.POST.get("application_id")))
            assigned_id = request.POST.get("assigned_to", "").strip()
            assigned_member = None
            if assigned_id:
                assigned_member = Member.objects.filter(
                    pk=_parse_id(assigned_id),
                    user__is_active=True,
                    can_review_assigned_applications=True,
                ).select_related("user").first()
                if assigned_member is None:
                    messages.error(request, "Choose an active member who can review assigned applications.")
                    return redirect(request.get_full_path())
            previous_assignee_id = item.assigned_to_id
            item.assigned_to = assigned_member
            item.save(update_fields=["assigned_to"])
            if assigned_member and assigned_member.pk != previous_assignee_id:
                Notification.objects.create(
                    recipient=assigned_member.user,
                    title="Join application assigned",
                    message=f"Review the application from {item.first_name} {item.last_name}.",
                    url="/applications/",
                )
            messages.success(request, "Application assignment updated.")
            return redirect(request.get_full_path())

        new_status = request.POST.get("status")
        allowed_statuses = {"accepted", "rejected", "pending"} if access_level == "manager" else {"accepted", "rejected"}
        if new_status not in allowed_statuses:
            if access_level == "reviewer":
                raise PermissionDenied
            raise Http404

        with transaction.atomic():
            item = get_object_or_404(
                JoinApplication.objects.select_for_update(),
                pk=_parse_id(request.POST.get("application_id")),
            )
            if access_level == "reviewer" and item.assigned_to_id != getattr(getattr(request.user, "member", None), "pk", None):
                raise PermissionDenied
            old_status = item.status
            member_created_or_linked = False
            if old_status != new_status and new_status == "accepted":
                item.member = _create_or_link_application_member(item)
                member_created_or_linked = True
            if old_status != new_status:
                item.status = new_status
                item.reviewed_at = timezone.now()
                fields = ["status", "reviewed_at"]
                if member_created_or_linked:
                    fields.append("member")
                item.save(update_fields=fields)

        if old_status != new_status:
            security_logger.info(
                "Application status changed actor=%s application=%s status=%s", request.user.pk, item.pk, new_status
            )
        should_email = old_status != new_status and new_status in {"accepted", "rejected"}
        if should_email:
            language = request_language(request)
            email_templates = {
                "accepted": ("Welcome to Orionex!" if language == "en" else "Bienvenue chez Orionex !", "accepted"),
                "rejected": ("An update on your Orionex application" if language == "en" else "Votre candidature à Orionex", "rejected"),
            }
            subject, template_name = email_templates[new_status]
            context = {
                "first_name": item.first_name,
                "language": language,
                "site_url": email_site_url(request),
            }
            try:
                text_body = render_to_string(f"core/emails/application_{template_name}.txt", context)
                html_body = render_to_string(f"core/emails/application_{template_name}.html", context)
                email = EmailMultiAlternatives(subject, text_body, settings.DEFAULT_FROM_EMAIL, [item.email])
                email.attach_alternative(html_body, "text/html")
                if email.send() != 1:
                    raise RuntimeError("The email backend did not deliver the application status message.")
            except Exception:
                logger.error(
                    "Failed to email application status update (application_id=%s, status=%s)",
                    item.pk,
                    new_status,
                )
                if new_status == "accepted":
                    messages.error(request, "The member was added to the roster, but the acceptance email could not be sent.")
                elif item.member_id:
                    messages.error(request, "Application updated, but the email could not be sent. The member account remains on the roster.")
                else:
                    messages.error(request, "Application updated, but the email could not be sent.")
            else:
                if new_status == "accepted":
                    messages.success(request, "Application accepted and member added to the roster. Acceptance email sent.")
                else:
                    messages.success(request, "Application rejected. The member account remains on the roster." if item.member_id else "Application rejected and email sent.")
        elif old_status != new_status and new_status in {"pending", "rejected"} and item.member_id:
            messages.success(request, f"Application updated to {item.get_status_display().lower()}. The member account remains on the roster.")
        else:
            messages.success(request, f"Application updated to {item.get_status_display().lower()}.")
        return redirect(request.get_full_path())

    applications_qs = applications_visible_to(request.user).select_related("member__user", "assigned_to__user")
    query = request.GET.get("q", "").strip()[:150]
    for term in query.split()[:8]:
        applications_qs = applications_qs.filter(
            Q(first_name__icontains=term) | Q(last_name__icontains=term)
            | Q(email__icontains=term) | Q(department__icontains=term) | Q(phone__icontains=term)
        )
    counts = applications_qs.aggregate(
        total=Count("pk"),
        pending=Count("pk", filter=Q(status="pending")),
        accepted=Count("pk", filter=Q(status="accepted")),
        rejected=Count("pk", filter=Q(status="rejected")),
    )
    review_tabs = [
        ("all", "All", counts["total"]), ("pending", "Pending", counts["pending"]),
        ("accepted", "Accepted", counts["accepted"]), ("rejected", "Rejected", counts["rejected"]),
    ]
    application_filter = request.GET.get("filter", "all")
    if application_filter == "unassigned":
        applications_qs = applications_qs.filter(assigned_to__isnull=True)
    elif application_filter == "assigned_to_me":
        applications_qs = applications_qs.filter(assigned_to__user=request.user)
    elif application_filter in {"pending", "accepted", "rejected"}:
        applications_qs = applications_qs.filter(status=application_filter)
    else:
        application_filter = "all"
    assignable_members = Member.objects.filter(
        user__is_active=True,
        can_review_assigned_applications=True,
    ).select_related("user").order_by("user__first_name", "user__last_name", "user__username") if access_level == "manager" else []
    return render(request, "core/applications.html", {
        "applications": applications_qs,
        "review_tabs": review_tabs,
        "query": query,
        "access_level": access_level,
        "assignable_members": assignable_members,
        "application_filter": application_filter,
    })


@capability_required("can_manage_applications")
def applications_export(request):
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font, PatternFill

    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "Applications"
    headers = ["ID", "First name", "Last name", "Email", "Phone", "Department", "Motivation", "Status", "Applied at"]
    sheet.append(headers)
    for cell in sheet[1]:
        cell.fill = PatternFill(fill_type="solid", fgColor="18204A")
        cell.font = Font(color="FFFFFF", bold=True)
        cell.alignment = Alignment(vertical="center")

    for application in JoinApplication.objects.all().iterator():
        values = [
            application.pk,
            application.first_name,
            application.last_name,
            application.email,
            application.phone,
            application.department,
            application.motivation,
            application.get_status_display(),
            timezone.localtime(application.created_at).replace(tzinfo=None),
        ]
        row = sheet.max_row + 1
        sheet.append([_safe_csv_cell(value) for value in values])
        sheet.cell(row=row, column=9).number_format = "yyyy-mm-dd hh:mm"
        for cell in sheet[row]:
            cell.alignment = Alignment(vertical="top", wrap_text=True)

    sheet.freeze_panes = "A2"
    sheet.auto_filter.ref = sheet.dimensions
    for column, width in {"A": 10, "B": 18, "C": 18, "D": 30, "E": 18, "F": 24, "G": 56, "H": 16, "I": 22}.items():
        sheet.column_dimensions[column].width = width
    output = io.BytesIO()
    workbook.save(output)
    filename = f"orionex-applications-{timezone.localdate():%Y-%m-%d}.xlsx"
    response = HttpResponse(
        output.getvalue(),
        content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )
    response["Content-Disposition"] = f'attachment; filename="{filename}"'
    return response


@capability_required("can_manage_events")
def analytics(request):
    period = request.GET.get("period", "year")
    today = timezone.localdate()
    period_filters = {}
    if period == "month":
        month_start = today.replace(day=1)
        month_end = (month_start.replace(day=28) + timezone.timedelta(days=4)).replace(day=1)
        start = timezone.make_aware(timezone.datetime.combine(month_start, timezone.datetime.min.time()))
        end = timezone.make_aware(timezone.datetime.combine(month_end, timezone.datetime.min.time()))
        period_filters = {"event_start": start, "event_end": end, "start": start, "end": end}
    elif period == "year":
        year_start = today.replace(month=1, day=1)
        year_end = year_start.replace(year=year_start.year + 1)
        start = timezone.make_aware(timezone.datetime.combine(year_start, timezone.datetime.min.time()))
        end = timezone.make_aware(timezone.datetime.combine(year_end, timezone.datetime.min.time()))
        period_filters = {"event_start": start, "event_end": end, "start": start, "end": end}
    else:
        period = "all"
    events = Event.objects.all()
    registrations_qs = EventRegistration.objects.all()
    attendance_qs = Attendance.objects.all()
    guests_qs = Guest.objects.all()
    tasks_qs = Task.objects.all()
    projects_qs = Project.objects.all()
    feedback_qs = EventFeedback.objects.all()
    if period_filters:
        events = events.filter(date__gte=period_filters["event_start"], date__lt=period_filters["event_end"])
        registrations_qs = registrations_qs.filter(created_at__gte=period_filters["start"], created_at__lt=period_filters["end"])
        attendance_qs = attendance_qs.filter(scanned_at__gte=period_filters["start"], scanned_at__lt=period_filters["end"])
        guests_qs = guests_qs.filter(created_at__gte=period_filters["start"], created_at__lt=period_filters["end"])
        tasks_qs = tasks_qs.filter(created_at__gte=period_filters["start"], created_at__lt=period_filters["end"])
        projects_qs = projects_qs.filter(created_at__gte=period_filters["start"], created_at__lt=period_filters["end"])
        feedback_qs = feedback_qs.filter(created_at__gte=period_filters["start"], created_at__lt=period_filters["end"])
    total_events = events.count()
    attendance = attendance_qs.count() + guests_qs.filter(checked_in_at__isnull=False).count()
    registrations = registrations_qs.count() + guests_qs.filter(status="approved").count()
    task_count = tasks_qs.count()
    completed_tasks = tasks_qs.filter(status="done").count()
    project_count = projects_qs.count()
    completed_projects = projects_qs.filter(status="completed").count()
    active_member_ids = set(attendance_qs.values_list("member_id", flat=True)) | set(registrations_qs.values_list("member_id", flat=True)) | set(tasks_qs.filter(status="done").values_list("assignees__id", flat=True))
    active_member_ids.discard(None)
    return render(request, "core/analytics.html", {"period": period, "total_events": total_events, "attendance": attendance, "registrations": registrations, "attendance_rate": round(attendance * 100 / registrations) if registrations else 0, "members": Member.objects.count(), "active_members": len(active_member_ids), "active_projects": projects_qs.exclude(status__in=["completed", "on_hold"]).count(), "project_count": project_count, "completed_projects": completed_projects, "project_rate": round(completed_projects * 100 / project_count) if project_count else 0, "task_count": task_count, "completed_tasks": completed_tasks, "task_rate": round(completed_tasks * 100 / task_count) if task_count else 0, "feedback_count": feedback_qs.count()})


@capability_required("can_manage_events", "can_manage_members")
def budget_tracker(request):
    form = BudgetEntryForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        entry = form.save(commit=False)
        entry.created_by = request.user
        entry.save()
        messages.success(request, "Budget entry saved.")
        return redirect("budget_tracker")
    year = request.GET.get("year", str(timezone.localdate().year))
    entries = BudgetEntry.objects.all()
    if year != "all":
        try:
            year_number = int(year)
            entries = entries.filter(date__year=year_number)
        except ValueError:
            year = str(timezone.localdate().year)
            entries = entries.filter(date__year=timezone.localdate().year)
    totals = entries.aggregate(income=Sum("amount", filter=Q(entry_type="income")), expenses=Sum("amount", filter=Q(entry_type="expense")))
    income = totals["income"] or 0
    expenses = totals["expenses"] or 0
    return render(request, "core/budget.html", {"form": form, "entries": entries, "year": year, "income": income, "expenses": expenses, "net": income - expenses, "years": BudgetEntry.objects.dates("date", "year", order="DESC")})
