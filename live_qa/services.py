from django.conf import settings
from django.core.exceptions import PermissionDenied, ValidationError
from django.core.validators import ProhibitNullCharactersValidator
from django.db import transaction
from django.http import Http404
from django.shortcuts import get_object_or_404
from django.utils import timezone

from core.models import Member

from .access import can_create_session, require_session_lead, session_role, sessions_for
from .forms import SessionForm
from .models import (
    AnswerStatus, ModerationStatus, QAAuditEntry, QAQuestion, QASession,
    QASessionAssignment, SessionRole, SessionStatus,
)


SESSION_TRANSITIONS = {
    SessionStatus.DRAFT: {SessionStatus.OPEN},
    SessionStatus.OPEN: {SessionStatus.PAUSED, SessionStatus.CLOSED},
    SessionStatus.PAUSED: {SessionStatus.OPEN, SessionStatus.CLOSED},
    SessionStatus.CLOSED: set(),
}

PENDING = ModerationStatus.PENDING
PUBLISHED = ModerationStatus.PUBLISHED
ARCHIVED = ModerationStatus.ARCHIVED
UNANSWERED = AnswerStatus.UNANSWERED
SELECTED = AnswerStatus.SELECTED
ANSWERED = AnswerStatus.ANSWERED
QUESTION_TRANSITIONS = {
    (PENDING, UNANSWERED, "publish"): (PUBLISHED, UNANSWERED),
    (PENDING, UNANSWERED, "reject"): (ModerationStatus.REJECTED, UNANSWERED),
    (PENDING, UNANSWERED, "archive"): (ARCHIVED, UNANSWERED),
    (PUBLISHED, UNANSWERED, "select"): (PUBLISHED, SELECTED),
    (PUBLISHED, SELECTED, "unselect"): (PUBLISHED, UNANSWERED),
    (PUBLISHED, SELECTED, "answer"): (PUBLISHED, ANSWERED),
    (PUBLISHED, UNANSWERED, "archive"): (ARCHIVED, UNANSWERED),
    (PUBLISHED, SELECTED, "archive"): (ARCHIVED, SELECTED),
    (PUBLISHED, ANSWERED, "archive"): (ARCHIVED, ANSWERED),
}


class Conflict(Exception):
    pass


class SubmissionsClosed(Conflict):
    pass


class SelectionConflict(Conflict):
    pass


def _audit(session, actor, action, *, previous="", current="", question=None, target=None):
    QAAuditEntry.objects.create(
        session=session, actor=actor, action=action, previous_state=previous, new_state=current,
        question=question, target_member=target,
    )


def _locked_session(session_id, actor, *, lead=False):
    session = get_object_or_404(sessions_for(actor).select_for_update(of=("self",)), pk=session_id)
    if lead:
        require_session_lead(actor, session)
    else:
        session_role(actor, session)
    return session


def session_can_be_deleted(session):
    return session.status == SessionStatus.DRAFT or (
        session.status == SessionStatus.CLOSED and not session.public_questions_visible
    )


@transaction.atomic
def delete_session(session_id, actor):
    if not actor.is_superuser:
        raise PermissionDenied
    session = _locked_session(session_id, actor)
    if not session_can_be_deleted(session):
        raise Conflict("Close the session and turn off public question visibility before deleting it.")
    session.delete()


def _bump_revision(session):
    session.public_revision += 1
    _bump_inbox(session, "public_revision")


def _bump_inbox(session, *fields):
    session.inbox_revision += 1
    session.save(update_fields=["inbox_revision", *fields])


@transaction.atomic
def create_session(actor, data, *, form_class=SessionForm):
    if not can_create_session(actor):
        raise PermissionDenied
    form = form_class(data)
    if not form.is_valid():
        return None, form
    session = form.save(commit=False)
    session.created_by = actor
    session.save()
    member = Member.objects.filter(user=actor).first()
    if member:
        QASessionAssignment.objects.create(session=session, member=member, role=SessionRole.LEAD)
    _audit(session, actor, "session_created", current=session.status)
    return session, form


@transaction.atomic
def update_session(session_id, actor, data, *, form_class=SessionForm):
    session = _locked_session(session_id, actor, lead=True)
    form = form_class(data, instance=session)
    if not form.is_valid():
        return None, form
    expected = form.cleaned_data.get("expected_revision")
    if expected is not None and expected != session.settings_revision:
        raise Conflict("Another manager changed these settings. Reopen settings before saving.")
    session.public_revision += 1
    session.inbox_revision += 1
    session.settings_revision += 1
    form.save()
    _audit(session, actor, "session_updated")
    return session, form


@transaction.atomic
def change_session_status(session_id, actor, *, expected_status, status):
    session = _locked_session(session_id, actor, lead=True)
    if session.status != expected_status:
        raise Conflict("The session status changed. Refresh and try again.")
    if status not in SESSION_TRANSITIONS[session.status]:
        raise Conflict("This session status transition is unavailable.")
    session.status = status
    session.public_revision += 1
    _bump_inbox(session, "status", "public_revision")
    _audit(session, actor, "session_status", previous=expected_status, current=status)
    return session


@transaction.atomic
def change_assignment(session_id, actor, *, member_id, role):
    session = _locked_session(session_id, actor, lead=True)
    member = get_object_or_404(Member.objects.select_related("user"), pk=member_id)
    assignment = QASessionAssignment.objects.filter(session=session, member=member).first()
    previous = assignment.role if assignment else ""
    if not actor.is_superuser and (role == SessionRole.LEAD or previous == SessionRole.LEAD):
        raise PermissionDenied
    if role == "revoke":
        if assignment:
            assignment.delete()
            _bump_inbox(session)
            _audit(session, actor, "assignment_revoked", previous=previous, target=member)
        return
    if role not in SessionRole.values:
        raise ValidationError("Invalid session role.")
    if not member.user.is_active:
        raise Conflict("Only active members can be assigned.")
    if previous != role:
        QASessionAssignment.objects.update_or_create(session=session, member=member, defaults={"role": role})
        _bump_inbox(session)
        _audit(session, actor, "assignment_granted", previous=previous, current=role, target=member)


@transaction.atomic
def submit_question(public_id, *, submission_key, content):
    content = content.strip()
    ProhibitNullCharactersValidator()(content)
    if not content or len(content) > settings.ORIONEX_LIVE_QUESTION_MAX_LENGTH:
        raise ValidationError("Invalid question length.")
    session = get_object_or_404(QASession.objects.select_for_update(), public_id=public_id)
    if session.status == SessionStatus.DRAFT:
        raise Http404
    existing = session.questions.filter(submission_key=submission_key).first()
    if existing:
        if existing.content != content:
            raise Conflict("This form was already submitted. Refresh to send a new question.")
        return existing.published_at is None
    now = timezone.now()
    if not session.accepts_questions(now):
        raise SubmissionsClosed("This session is not accepting questions.")
    question = QAQuestion(session=session, submission_key=submission_key, content=content)
    if not session.requires_moderation:
        question.moderation_status = PUBLISHED
        question.published_at = now
    question.save()
    if question.moderation_status == PUBLISHED:
        _bump_revision(session)
    else:
        _bump_inbox(session)
    return question.moderation_status == PENDING


@transaction.atomic
def moderate_question(session_id, question_id, actor, *, action, expected_moderation_status, expected_answer_status,
                      expected_revision=None):
    session = _locked_session(session_id, actor)
    question = get_object_or_404(session.questions, pk=question_id)
    previous = (question.moderation_status, question.answer_status)
    if previous != (expected_moderation_status, expected_answer_status) or (
        expected_revision is not None and question.revision != expected_revision
    ):
        raise Conflict("The question changed. Refresh and try again.")
    next_state = available_question_actions(question).get(action)
    if next_state is None:
        raise Conflict("This question transition is unavailable.")
    now = timezone.now()
    question.moderation_status, question.answer_status = next_state
    if action == "publish":
        question.published_at = now
    elif action == "select":
        if session.questions.filter(moderation_status=PUBLISHED, answer_status=SELECTED).exists():
            raise SelectionConflict("A question is already selected. Answer it or undo its selection first.")
        question.selected_at = now
    elif action == "unselect":
        question.selected_at = None
    elif action == "answer":
        question.answered_at = now
    elif action == "restore" and question.answer_status == UNANSWERED:
        question.selected_at = None
    question.revision += 1
    question.save(update_fields=[
        "moderation_status", "answer_status", "published_at", "selected_at", "answered_at", "revision",
    ])
    if PUBLISHED in (previous[0], next_state[0]):
        _bump_revision(session)
    else:
        _bump_inbox(session)
    _audit(
        session, actor, action, question=question,
        previous="/".join(previous), current="/".join(next_state),
    )
    return question


def available_question_actions(question):
    previous = (question.moderation_status, question.answer_status)
    if question.moderation_status == ARCHIVED:
        if question.published_at is None:
            return {"restore": (PENDING, UNANSWERED)}
        answer_status = ANSWERED if question.answer_status == ANSWERED else UNANSWERED
        return {"restore": (PUBLISHED, answer_status)}
    return {
        action: target
        for (moderation, answer, action), target in QUESTION_TRANSITIONS.items()
        if (moderation, answer) == previous
    }
