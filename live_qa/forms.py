from django import forms
from django.conf import settings
from django.core.exceptions import ValidationError
from django.utils.text import normalize_newlines

from .models import AnswerStatus, ModerationStatus, QASession, SessionRole, SessionStatus
from .presentation import approved_partners
from .tokens import read_submission_token


class QuestionContentField(forms.CharField):
    def to_python(self, value):
        return normalize_newlines(super().to_python(value))

    def widget_attrs(self, widget):
        attrs = super().widget_attrs(widget)
        # HTML maxlength counts UTF-16 units. Count Unicode characters consistently in Python and JS.
        attrs.pop("maxlength", None)
        return attrs


class QuestionSubmissionForm(forms.Form):
    content = QuestionContentField()
    submission_token = forms.CharField(max_length=300, widget=forms.HiddenInput)

    def __init__(self, *args, public_id, language="en", **kwargs):
        super().__init__(*args, **kwargs)
        self.public_id = public_id
        self.language = language
        self.fields["content"] = QuestionContentField(
            max_length=settings.ORIONEX_LIVE_QUESTION_MAX_LENGTH,
            strip=False,
            widget=forms.Textarea(attrs={"rows": 5, "dir": "auto", "aria-describedby": "question-counter question-errors"}),
        )
        if language == "fr":
            content = self.fields["content"]
            content.label = "Votre question"
            content.error_messages["required"] = "Saisissez votre question."
            content.error_messages["max_length"] = "Votre question doit contenir au maximum %(limit_value)s caractères."
            self.fields["submission_token"].error_messages["required"] = "Actualisez le formulaire puis réessayez."
        else:
            self.fields["content"].label = "Your question"

    def clean_content(self):
        content = self.cleaned_data["content"].strip()
        if not content:
            raise ValidationError(self.fields["content"].error_messages["required"], code="required")
        return content

    def clean_submission_token(self):
        key = read_submission_token(self.cleaned_data["submission_token"], self.public_id)
        if key is None:
            message = (
                "Ce formulaire a expiré. Actualisez la page puis réessayez."
                if self.language == "fr" else "This form expired. Refresh the page and try again."
            )
            raise ValidationError(message, code="invalid_token")
        return key


class SessionForm(forms.ModelForm):
    event_name = forms.CharField(max_length=200, required=False)
    public_questions_visible = forms.TypedChoiceField(
        choices=[("true", "Yes"), ("false", "No")], coerce=lambda value: value == "true",
        required=False, empty_value=None,
    )
    requires_moderation = forms.TypedChoiceField(
        choices=[("true", "Yes"), ("false", "No")], coerce=lambda value: value == "true",
        required=False, empty_value=None,
    )

    class Meta:
        model = QASession
        fields = (
            "title", "organizer", "event", "event_name", "description", "opens_at", "closes_at",
            "public_questions_visible", "requires_moderation", "presentation_partner",
        )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["organizer"].required = False
        self.fields["presentation_partner"].queryset = approved_partners()

    def clean(self):
        cleaned = super().clean()
        event = cleaned.get("event")
        if not cleaned.get("event_name") and event:
            cleaned["event_name"] = event.title
        elif not cleaned.get("event_name"):
            self.add_error("event_name", "Provide an event name or select an existing event.")
        cleaned["organizer"] = cleaned.get("organizer") or self.instance.organizer
        if "presentation_partner" not in self.data:
            cleaned["presentation_partner"] = self.instance.presentation_partner
        for field in ("public_questions_visible", "requires_moderation"):
            if cleaned.get(field) is None and not self.has_error(field):
                cleaned[field] = getattr(self.instance, field)
        opens_at, closes_at = cleaned.get("opens_at"), cleaned.get("closes_at")
        if opens_at and closes_at and opens_at >= closes_at:
            self.add_error("closes_at", "Closing time must be after opening time.")
        return cleaned


class SessionStatusForm(forms.Form):
    expected_status = forms.ChoiceField(choices=SessionStatus.choices)
    status = forms.ChoiceField(choices=SessionStatus.choices)


class QuestionActionForm(forms.Form):
    action = forms.ChoiceField(choices=[(action, action) for action in (
        "publish", "reject", "select", "unselect", "answer", "archive", "restore",
    )])
    expected_moderation_status = forms.ChoiceField(choices=ModerationStatus.choices)
    expected_answer_status = forms.ChoiceField(choices=AnswerStatus.choices)
    expected_revision = forms.IntegerField(min_value=0, max_value=2**63 - 1, required=False)


class DashboardSessionForm(SessionForm):
    expected_revision = forms.IntegerField(min_value=0, max_value=2**63 - 1, widget=forms.HiddenInput, required=False)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if self.instance.pk:
            self.fields["expected_revision"].required = True
            self.initial["expected_revision"] = self.instance.settings_revision
        else:
            self.fields.pop("expected_revision")
        for name in ("opens_at", "closes_at"):
            self.fields[name].widget = forms.DateTimeInput(
                attrs={"type": "datetime-local"}, format="%Y-%m-%dT%H:%M",
            )
        self.fields["description"].widget.attrs["rows"] = 5
        for name in ("public_questions_visible", "requires_moderation"):
            self.initial[name] = "true" if getattr(self.instance, name) else "false"


class AssignmentForm(forms.Form):
    member_id = forms.IntegerField(min_value=1, max_value=2**63 - 1)
    role = forms.ChoiceField(choices=[*SessionRole.choices, ("revoke", "Revoke")])


class InboxFilterForm(forms.Form):
    q = forms.CharField(max_length=120, required=False)
    status = forms.ChoiceField(
        choices=[*ModerationStatus.choices, (AnswerStatus.SELECTED, "Selected"), (AnswerStatus.ANSWERED, "Answered")],
        required=False,
    )
    sort = forms.ChoiceField(choices=[("newest", "Newest first"), ("oldest", "Oldest first")], required=False)
