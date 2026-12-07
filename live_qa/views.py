import json
import logging
from functools import wraps
from hashlib import sha256
from urllib.parse import unquote

from django.conf import settings
from django.core.exceptions import PermissionDenied
from django.core.paginator import Paginator
from django.db import OperationalError, transaction
from django.db.models import Count, Q
from django.http import Http404, HttpResponse, HttpResponseNotModified, HttpResponseRedirect, JsonResponse
from django.middleware.csrf import get_token
from django.shortcuts import get_object_or_404, render
from django.urls import reverse
from django.utils import timezone
from django.utils.cache import add_never_cache_headers
from django.utils.http import parse_etags, quote_etag
from django.utils.text import normalize_newlines
from django.views.decorators.csrf import csrf_protect
from django.views.decorators.debug import sensitive_post_parameters
from django.views.decorators.http import require_http_methods, require_POST, require_safe

from . import services
from .access import can_create_session, require_session_lead, sessions_for
from .attendee_copy import COPY, attendee_language
from .forms import AssignmentForm, InboxFilterForm, QuestionActionForm, QuestionSubmissionForm, SessionStatusForm
from .inbox import PAGE_SIZE, question_data, read_inbox
from .models import AnswerStatus, ModerationStatus, QASession, SessionStatus
from .rate_limits import BROWSER_COOKIE, submission_retry_after
from .tokens import (
    RECEIPT_AGE, TOKEN_AGE, issue_browser_token, issue_receipt, issue_submission_token, read_browser_token,
    read_receipt,
)


logger = logging.getLogger("core.security")
PUBLIC_FEED_LIMIT = 50
MANAGEMENT_PAGE_SIZE = PAGE_SIZE
RECEIPT_COOKIE = "orionex-qa-receipt"


def endpoint(view):
    @wraps(view)
    def wrapped(request, *args, **kwargs):
        if not settings.ORIONEX_LIVE_ENABLED:
            raise Http404
        response = view(request, *args, **kwargs)
        add_never_cache_headers(response)
        response["X-Robots-Tag"] = "noindex"
        return response
    return wrapped


def staff_endpoint(view):
    @endpoint
    @wraps(view)
    def wrapped(request, *args, **kwargs):
        if not request.user.is_authenticated:
            return JsonResponse({"error": "Authentication required."}, status=401)
        if not request.user.is_active:
            raise PermissionDenied
        try:
            return view(request, *args, **kwargs)
        except services.Conflict as error:
            code = "selection_conflict" if isinstance(error, services.SelectionConflict) else "conflict"
            return JsonResponse({"error": str(error), "code": code}, status=409)
    return wrapped


def _public_session(public_id):
    return get_object_or_404(QASession.objects.exclude(status=SessionStatus.DRAFT), public_id=public_id)


def _require_staff_session(user, session_id, *, lead=False):
    session = get_object_or_404(sessions_for(user), pk=session_id)
    if lead:
        require_session_lead(user, session)


def _public_session_data(session):
    availability = session.availability(timezone.now())
    return {
        "id": str(session.public_id),
        "title": session.title,
        "event_name": session.event_name,
        "organizer": session.organizer,
        "description": session.description,
        "status": session.status,
        "accepting_questions": availability == "open",
        "availability": availability,
        "public_questions_visible": session.public_questions_visible,
    }


def _staff_session_data(session):
    return {
        **_public_session_data(session),
        "id": session.pk,
        "public_id": session.public_id,
        "event_id": session.event_id,
        "created_at": session.created_at,
        "created_by_id": session.created_by_id,
        "opens_at": session.opens_at,
        "closes_at": session.closes_at,
        "requires_moderation": session.requires_moderation,
        "presentation_partner_id": session.presentation_partner_id,
        "ask_url": reverse("live_qa:ask", args=[session.public_id]),
        "feed_url": reverse("live_qa:feed_data", args=[session.public_id]),
        "public_feed_url": reverse("live_qa:feed", args=[session.public_id]),
        "presentation_url": reverse("live_qa:present", args=[session.pk]),
        "qr_download_url": reverse("live_qa:qr_download", args=[session.pk]),
        "workspace_url": reverse("live_qa:workspace", args=[session.pk]),
        "settings_revision": session.settings_revision,
    }


def _invalid(form):
    return JsonResponse({"errors": form.errors.get_json_data(escape_html=True)}, status=400)


def _retry_response(response, retry_after):
    response["Retry-After"] = str(retry_after)
    return response


@endpoint
@sensitive_post_parameters()
@require_http_methods(["GET", "HEAD", "POST"])
@csrf_protect
def ask(request, public_id):
    session = _public_session(public_id)
    language, explicit_language = attendee_language(request)
    ask_url = reverse("live_qa:ask", args=[public_id])
    if request.method != "POST":
        form = QuestionSubmissionForm(
            public_id=public_id, language=language, initial={"submission_token": issue_submission_token(public_id)},
        )
        receipt = None
        if request.GET.get("submitted") == "1":
            receipt = read_receipt(request.COOKIES.get(RECEIPT_COOKIE), public_id)
        response = _render_ask(request, session, form, language, receipt=receipt, explicit_language=explicit_language)
        if receipt is None and session.availability(timezone.now()) != "closed" and not read_browser_token(
            request.COOKIES.get(BROWSER_COOKIE), public_id,
        ):
            response.set_cookie(
                BROWSER_COOKIE, issue_browser_token(public_id), max_age=TOKEN_AGE,
                path=ask_url, httponly=True, samesite="Lax",
                secure=settings.CSRF_COOKIE_SECURE,
            )
        return response

    form = QuestionSubmissionForm(request.POST, public_id=public_id, language=language)
    valid = form.is_valid()
    conflict = None
    try:
        with transaction.atomic():
            retry_after = submission_retry_after(request, public_id)
            if not retry_after and valid:
                try:
                    awaits_moderation = services.submit_question(
                        public_id, content=form.cleaned_data["content"], submission_key=form.cleaned_data["submission_token"],
                    )
                except services.Conflict as error:
                    conflict = error
    except OperationalError:
        logger.error("Q&A submission storage temporarily unavailable")
        return _retry_response(_render_ask(request, session, form, language, status=503), 5)
    if retry_after:
        return _retry_response(_render_ask(request, session, form, language, status=429), retry_after)
    if not valid:
        return _render_ask(request, session, form, language, status=400)
    if isinstance(conflict, services.SubmissionsClosed):
        session.refresh_from_db()
        return _render_ask(request, session, form, language, status=409)
    if conflict:
        form.add_error(
            None,
            "Ce formulaire a déjà été envoyé. Actualisez la page." if language == "fr"
            else "This form was already submitted. Refresh the page to ask another question.",
        )
        return _render_ask(request, session, form, language, status=409)
    response = HttpResponseRedirect(f"{ask_url}?submitted=1", status=303)
    response.set_cookie(
        RECEIPT_COOKIE, issue_receipt(public_id, awaits_moderation), max_age=RECEIPT_AGE,
        path=ask_url, httponly=True, samesite="Lax", secure=settings.CSRF_COOKIE_SECURE,
    )
    return response


def _render_attendee(request, template, metadata, language, explicit_language, *, status=200, **context):
    response = render(request, template, {
        "session": metadata,
        "language": language,
        "explicit_language": explicit_language,
        "copy": COPY[language],
        **context,
    }, status=status)
    if explicit_language:
        response.set_cookie(
            "orionex-language", language, max_age=365 * 24 * 60 * 60,
            secure=settings.CSRF_COOKIE_SECURE, samesite="Lax",
        )
    return response


def _render_ask(request, session, form, language, *, status=200, receipt=None, explicit_language=False):
    return _render_attendee(
        request, "live_qa/ask.html", _public_session_data(session), language, explicit_language,
        status=status, form=form, submitted=receipt is not None, awaits_moderation=receipt,
        character_count=len(normalize_newlines(form["content"].value() or "")),
        question_limit=settings.ORIONEX_LIVE_QUESTION_MAX_LENGTH, response_status=status,
    )


@endpoint
@require_safe
def attendee_status(request, public_id):
    session = _public_session(public_id)
    return JsonResponse({"availability": session.availability(timezone.now())})


def _feed_snapshot(public_id, validators=()):
    """Return a revision and its public snapshot, or None if a concurrent write invalidates both reads."""
    for _ in range(2):
        session = _public_session(public_id)
        metadata = _public_session_data(session)
        revision = session.public_revision if session.public_questions_visible else None
        digest = sha256(json.dumps([2, metadata, revision], sort_keys=True).encode()).hexdigest()
        etag = quote_etag(digest)
        if etag in validators or "*" in validators:
            return etag, None
        questions = []
        counts = {"published": 0, "answered": 0}
        if revision is not None:
            published = session.questions.filter(moderation_status=ModerationStatus.PUBLISHED)
            counts = published.aggregate(
                published=Count("pk"),
                answered=Count("pk", filter=Q(answer_status=AnswerStatus.ANSWERED)),
            )
            questions = list(published.order_by("-published_at", "-pk").values(
                "id", "content", "answer_status", "published_at", "submitted_at",
            )[:PUBLIC_FEED_LIMIT])
            if not QASession.objects.filter(pk=session.pk, public_revision=revision).exists():
                continue
        return etag, {"session": metadata, "questions": questions, "counts": counts}
    return None


@endpoint
@require_safe
def feed(request, public_id):
    language, explicit_language = attendee_language(request)
    result = _feed_snapshot(public_id)
    if result is None:
        metadata = _public_session_data(_public_session(public_id))
        etag, snapshot = "", None
    else:
        etag, snapshot = result
        metadata = snapshot["session"]
    return _render_attendee(
        request, "live_qa/feed.html", metadata, language, explicit_language,
        snapshot=snapshot, feed_etag=etag, time_zone=settings.TIME_ZONE,
    )


@endpoint
@require_safe
def feed_data(request, public_id):
    validators = {tag.removeprefix("W/") for tag in parse_etags(request.headers.get("If-None-Match", ""))}
    result = _feed_snapshot(public_id, validators)
    if result is None:
        return _retry_response(JsonResponse({"error": "The feed is updating. Try again shortly."}, status=503), 1)
    etag, snapshot = result
    response = HttpResponseNotModified() if snapshot is None else JsonResponse(snapshot)
    response["ETag"] = etag
    return response


@staff_endpoint
@require_safe
def management_index(request):
    can_create = can_create_session(request.user)
    sessions = sessions_for(request.user)
    if not can_create and not sessions.exists():
        raise PermissionDenied
    page = Paginator(sessions, MANAGEMENT_PAGE_SIZE).get_page(request.GET.get("page"))
    return JsonResponse({
        "sessions": [_staff_session_data(session) for session in page],
        "page": page.number,
        "pages": page.paginator.num_pages,
        "can_create": can_create,
        "csrf_token": get_token(request),
    })


@staff_endpoint
@require_POST
@csrf_protect
def session_create(request):
    session, form = services.create_session(request.user, request.POST)
    if session is None:
        return _invalid(form)
    response = JsonResponse({"session": _staff_session_data(session)}, status=201)
    response["Location"] = reverse("live_qa:session_detail", args=[session.pk])
    return response


@staff_endpoint
@require_safe
def session_detail(request, session_id):
    filters = request.GET.copy()
    if "X-Orionex-Inbox-Search" in request.headers:
        filters["q"] = unquote(request.headers["X-Orionex-Inbox-Search"])
    if "status" not in filters and "moderation_status" in filters:
        filters["status"] = filters["moderation_status"]
    form = InboxFilterForm(filters)
    if not form.is_valid():
        _require_staff_session(request.user, session_id)
        return _invalid(form)
    validators = {tag.removeprefix("W/") for tag in parse_etags(request.headers.get("If-None-Match", ""))}
    result = read_inbox(request.user, session_id, form.cleaned_data, request.GET.get("page"), validators)
    if result is None:
        return _retry_response(JsonResponse({"error": "The inbox is updating. Try again shortly."}, status=503), 1)
    session, role, etag, snapshot = result
    response = HttpResponseNotModified() if snapshot is None else JsonResponse({
        **snapshot, "session": _staff_session_data(session), "role": role, "csrf_token": get_token(request),
    })
    response["ETag"] = etag
    return response


@staff_endpoint
@require_POST
@csrf_protect
def session_edit(request, session_id):
    session, form = services.update_session(session_id, request.user, request.POST)
    if session is None:
        return _invalid(form)
    return JsonResponse({"session": _staff_session_data(session)})


@staff_endpoint
@require_POST
@csrf_protect
def session_status(request, session_id):
    _require_staff_session(request.user, session_id, lead=True)
    form = SessionStatusForm(request.POST)
    if not form.is_valid():
        return _invalid(form)
    session = services.change_session_status(session_id, request.user, **form.cleaned_data)
    return JsonResponse({"session": _staff_session_data(session)})


@staff_endpoint
@require_POST
@csrf_protect
def question_action(request, session_id, question_id):
    _require_staff_session(request.user, session_id)
    form = QuestionActionForm(request.POST)
    if not form.is_valid():
        return _invalid(form)
    question = services.moderate_question(session_id, question_id, request.user, **form.cleaned_data)
    return JsonResponse({"question": question_data(question)})


@staff_endpoint
@require_POST
@csrf_protect
def assignment_change(request, session_id):
    _require_staff_session(request.user, session_id, lead=True)
    form = AssignmentForm(request.POST)
    if not form.is_valid():
        return _invalid(form)
    services.change_assignment(session_id, request.user, **form.cleaned_data)
    return HttpResponse(status=204)
