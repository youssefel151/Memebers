import uuid

from django.conf import settings
from django.db import models
from django.db.models import F, Q


MAX_QUESTION_LENGTH = 500


class SessionStatus(models.TextChoices):
    DRAFT = "draft", "Draft"
    OPEN = "open", "Open"
    PAUSED = "paused", "Paused"
    CLOSED = "closed", "Closed"


class Organizer(models.TextChoices):
    ORIONEX = "orionex", "ORIONEX"
    AGORA = "agora", "AGORA"


class SessionRole(models.TextChoices):
    LEAD = "lead", "Lead"
    MODERATOR = "moderator", "Moderator"


class ModerationStatus(models.TextChoices):
    PENDING = "pending", "Pending moderation"
    PUBLISHED = "published", "Published"
    REJECTED = "rejected", "Rejected"
    ARCHIVED = "archived", "Archived"


class AnswerStatus(models.TextChoices):
    UNANSWERED = "unanswered", "Unanswered"
    SELECTED = "selected", "Selected for answering"
    ANSWERED = "answered", "Answered"


class QASession(models.Model):
    public_id = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    title = models.CharField(max_length=200)
    organizer = models.CharField(max_length=10, choices=Organizer.choices, default=Organizer.ORIONEX)
    event = models.ForeignKey("core.Event", null=True, blank=True, on_delete=models.SET_NULL)
    presentation_partner = models.ForeignKey("core.Partner", null=True, blank=True, on_delete=models.SET_NULL)
    event_name = models.CharField(max_length=200)
    description = models.TextField(max_length=2000, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    opens_at = models.DateTimeField(null=True, blank=True)
    closes_at = models.DateTimeField(null=True, blank=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL)
    status = models.CharField(max_length=8, choices=SessionStatus.choices, default=SessionStatus.DRAFT)
    public_questions_visible = models.BooleanField(default=True)
    requires_moderation = models.BooleanField(default=True)
    public_revision = models.PositiveBigIntegerField(default=0, editable=False)
    inbox_revision = models.PositiveBigIntegerField(default=0, editable=False)
    settings_revision = models.PositiveBigIntegerField(default=0, editable=False)

    class Meta:
        ordering = ["-created_at", "-pk"]
        constraints = [
            models.CheckConstraint(
                condition=Q(opens_at__isnull=True) | Q(closes_at__isnull=True) | Q(opens_at__lt=F("closes_at")),
                name="qa_session_valid_window",
            ),
            models.CheckConstraint(condition=~Q(event_name=""), name="qa_session_has_event_name"),
            models.CheckConstraint(condition=Q(status__in=SessionStatus.values), name="qa_session_valid_status"),
        ]

    def __str__(self):
        return self.title

    def accepts_questions(self, now):
        return self.availability(now) == "open"

    def availability(self, now):
        if self.status == SessionStatus.DRAFT:
            return "draft"
        if self.status == SessionStatus.CLOSED or (self.closes_at and now >= self.closes_at):
            return "closed"
        if self.status == SessionStatus.PAUSED:
            return "paused"
        if self.opens_at and now < self.opens_at:
            return "scheduled"
        return "open"


class QASessionAssignment(models.Model):
    session = models.ForeignKey(QASession, on_delete=models.CASCADE, related_name="assignments")
    member = models.ForeignKey("core.Member", on_delete=models.CASCADE, related_name="qa_assignments")
    role = models.CharField(max_length=10, choices=SessionRole.choices)
    assigned_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["session", "member"], name="qa_assignment_unique_member"),
            models.CheckConstraint(condition=Q(role__in=SessionRole.values), name="qa_assignment_valid_role"),
        ]


class QAQuestion(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    session = models.ForeignKey(QASession, on_delete=models.CASCADE, related_name="questions")
    submission_key = models.UUIDField(editable=False)
    content = models.CharField(max_length=MAX_QUESTION_LENGTH)
    submitted_at = models.DateTimeField(auto_now_add=True)
    moderation_status = models.CharField(
        max_length=10, choices=ModerationStatus.choices, default=ModerationStatus.PENDING,
    )
    answer_status = models.CharField(
        max_length=10, choices=AnswerStatus.choices, default=AnswerStatus.UNANSWERED,
    )
    published_at = models.DateTimeField(null=True, blank=True)
    selected_at = models.DateTimeField(null=True, blank=True)
    answered_at = models.DateTimeField(null=True, blank=True)
    revision = models.PositiveBigIntegerField(default=0, editable=False)

    class Meta:
        ordering = ["-submitted_at", "-pk"]
        indexes = [
            models.Index(fields=["session", "moderation_status", "-submitted_at", "-id"], name="qa_question_queue_idx"),
            models.Index(
                fields=["session", "-published_at", "-id"],
                condition=Q(moderation_status=ModerationStatus.PUBLISHED),
                name="qa_question_feed_idx",
            ),
        ]
        constraints = [
            models.UniqueConstraint(fields=["session", "submission_key"], name="qa_question_unique_submission"),
            models.UniqueConstraint(
                fields=["session"], condition=Q(moderation_status=ModerationStatus.PUBLISHED, answer_status=AnswerStatus.SELECTED),
                name="qa_one_selected_question",
            ),
            models.CheckConstraint(condition=~Q(content=""), name="qa_question_has_content"),
            models.CheckConstraint(
                condition=(
                    Q(moderation_status=ModerationStatus.PUBLISHED, published_at__isnull=False)
                    | Q(moderation_status=ModerationStatus.ARCHIVED)
                    | Q(moderation_status__in=[ModerationStatus.PENDING, ModerationStatus.REJECTED],
                        published_at__isnull=True)
                ),
                name="qa_question_valid_moderation",
            ),
            models.CheckConstraint(
                condition=(
                    Q(answer_status=AnswerStatus.UNANSWERED, selected_at__isnull=True, answered_at__isnull=True)
                    | Q(answer_status=AnswerStatus.SELECTED, published_at__isnull=False,
                        selected_at__isnull=False, answered_at__isnull=True)
                    | Q(answer_status=AnswerStatus.ANSWERED, published_at__isnull=False,
                        selected_at__isnull=False, answered_at__gte=F("selected_at"), answered_at__isnull=False)
                ),
                name="qa_question_valid_answer",
            ),
        ]


class QAAuditEntry(models.Model):
    session = models.ForeignKey(QASession, on_delete=models.CASCADE, related_name="audit_entries")
    question = models.ForeignKey(QAQuestion, null=True, blank=True, on_delete=models.SET_NULL)
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL)
    target_member = models.ForeignKey("core.Member", null=True, blank=True, on_delete=models.SET_NULL)
    action = models.CharField(max_length=32)
    previous_state = models.CharField(max_length=32, blank=True)
    new_state = models.CharField(max_length=32, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at", "-pk"]
