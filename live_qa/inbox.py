import json
from hashlib import sha256

from django.core.paginator import Paginator
from django.db.models import Count, Max, Q
from django.shortcuts import get_object_or_404
from django.utils import timezone

from .access import session_role, sessions_for
from .models import AnswerStatus, ModerationStatus, QASession
from .services import available_question_actions


PAGE_SIZE = 25
PUBLISHED = Q(moderation_status=ModerationStatus.PUBLISHED)
SELECTED = PUBLISHED & Q(answer_status=AnswerStatus.SELECTED)
ANSWERED = PUBLISHED & Q(answer_status=AnswerStatus.ANSWERED)


def question_data(question):
    return {
        "id": question.pk,
        "content": question.content,
        "submitted_at": question.submitted_at,
        "moderation_status": question.moderation_status,
        "answer_status": question.answer_status,
        "published_at": question.published_at,
        "selected_at": question.selected_at,
        "answered_at": question.answered_at,
        "revision": question.revision,
        "actions": list(available_question_actions(question)),
    }


def _filter(questions, filters):
    state = filters.get("status")
    if state == AnswerStatus.SELECTED:
        questions = questions.filter(SELECTED)
    elif state == AnswerStatus.ANSWERED:
        questions = questions.filter(ANSWERED)
    elif state:
        questions = questions.filter(moderation_status=state)
    if filters.get("q"):
        questions = questions.filter(content__icontains=filters["q"])
    order = ("submitted_at", "pk") if filters.get("sort") == "oldest" else ("-submitted_at", "-pk")
    return questions.order_by(*order)


def read_inbox(user, session_id, filters, page_number, validators=()):
    for _ in range(2):
        session = get_object_or_404(sessions_for(user), pk=session_id)
        role = session_role(user, session)
        availability = session.availability(timezone.now())
        # The masked CSRF token can change while the inbox representation stays equivalent.
        key = [1, session.pk, session.inbox_revision, availability, user.pk, role, filters, page_number]
        validator = '"' + sha256(json.dumps(key, sort_keys=True).encode()).hexdigest() + '"'
        etag = f"W/{validator}"
        if validator in validators or "*" in validators:
            return session, role, etag, None
        questions = session.questions.all()
        counts = questions.aggregate(
            total=Count("pk"),
            pending=Count("pk", filter=Q(moderation_status=ModerationStatus.PENDING)),
            published=Count("pk", filter=PUBLISHED),
            selected=Count("pk", filter=SELECTED),
            answered=Count("pk", filter=ANSWERED),
            archived=Count("pk", filter=Q(moderation_status=ModerationStatus.ARCHIVED)),
            latest_received=Max("submitted_at"),
        )
        latest_received = counts.pop("latest_received")
        active = questions.filter(SELECTED).first() if counts["selected"] else None
        page = Paginator(_filter(questions, filters), PAGE_SIZE).get_page(page_number)
        assignments = []
        for assignment in session.assignments.select_related("member__user").order_by("member_id"):
            member = assignment.member
            assignments.append({
                "member_id": member.pk,
                "name": member.user.get_full_name() or f"#{member.pk}",
                "role": assignment.role,
                "assigned_at": assignment.assigned_at,
            })
        snapshot = {
            "questions": [question_data(question) for question in page],
            "counts": counts,
            "latest_received": latest_received,
            "selected_question": question_data(active) if active else None,
            "assignments": assignments,
            "page": page.number,
            "pages": page.paginator.num_pages,
        }
        if QASession.objects.filter(pk=session.pk, inbox_revision=session.inbox_revision).exists():
            return session, role, etag, snapshot
    return None
