from django import forms
from django.contrib.auth import get_user_model
from django.contrib.auth.forms import AuthenticationForm
from django.core.exceptions import ValidationError
from django.conf import settings
from zipfile import BadZipFile, ZipFile

from .models import Event, Member, Responsibility, Project, Task, EventFeedback, LearningResource, JoinApplication, BudgetEntry, PrivacyRequest
from .emailing import request_language


class ProfileSettingsForm(forms.Form):
    first_name = forms.CharField(max_length=150, required=False,
                                 widget=forms.TextInput(attrs={'autocomplete': 'given-name'}))
    last_name = forms.CharField(max_length=150, required=False,
                                widget=forms.TextInput(attrs={'autocomplete': 'family-name'}))
    phone = forms.CharField(max_length=30, required=False,
                            widget=forms.TextInput(attrs={'autocomplete': 'tel'}))
    directory_visible = forms.BooleanField(required=False)
    public_profile = forms.BooleanField(required=False)


class SubmissionAgreementForm(forms.Form):
    terms_accepted = forms.BooleanField(error_messages={"required": "Accept the Terms of Use before submitting."})
    processing_consent = forms.BooleanField(error_messages={"required": "Confirm the stated use of your data before submitting."})


class PrivacyRequestForm(forms.ModelForm):
    processing_consent = forms.BooleanField(label="I consent to Orionex using this information to respond to my request.")

    class Meta:
        model = PrivacyRequest
        fields = ("kind", "email", "details")
        widgets = {"details": forms.Textarea(attrs={"rows": 5})}


class OrionexAuthenticationForm(AuthenticationForm):
    def clean(self):
        try:
            return super().clean()
        except ValidationError:
            if settings.PRODUCTION:
                raise
            username = self.cleaned_data.get("username")
            password = self.cleaned_data.get("password")
            if username and password:
                user_model = get_user_model()
                try:
                    user = user_model._default_manager.get_by_natural_key(username)
                except user_model.DoesNotExist:
                    user = None
                if user and not user.is_active and user.check_password(password):
                    message = (
                        "Votre compte est désactivé. Veuillez contacter l'équipe Orionex."
                        if request_language(self.request) == "fr"
                        else "Your account is disabled. Please contact the Orionex team."
                    )
                    raise ValidationError(message, code="inactive")
            raise


class EventForm(forms.ModelForm):
    capacity = forms.IntegerField(required=False, min_value=1)
    date = forms.DateTimeField(
        input_formats=["%Y-%m-%dT%H:%M"],
        widget=forms.DateTimeInput(
            format="%Y-%m-%dT%H:%M",
            attrs={"type": "datetime-local"},
        ),
    )

    class Meta:
        model = Event
        fields = ("title", "date", "place", "description", "capacity", "registration_open")


class AnnouncementForm(forms.ModelForm):
    class Meta:
        from .models import Announcement
        model = Announcement
        fields = ("title", "message", "event", "published")
        widgets = {"message": forms.Textarea(attrs={"rows": 5}), "event": forms.Select(attrs={"translate": "no"})}


class MemberPermissionsForm(forms.ModelForm):
    class Meta:
        model = Member
        fields = (
            "can_manage_members",
            "can_manage_applications",
            "can_review_assigned_applications",
            "can_manage_events",
            "can_manage_guests",
            "can_scan",
            "can_manage_announcements",
            "can_manage_permissions",
            "can_access_events",
            "can_access_projects",
            "can_access_calendar",
            "can_access_directory",
            "can_access_messages",
            "can_access_resources",
            "can_access_notifications",
        )
        labels = {
            "can_manage_members": "Manage members",
            "can_manage_applications": "Review and manage join applications",
            "can_review_assigned_applications": "Review assigned join applications",
            "can_manage_events": "Create and edit events and view reports",
            "can_manage_guests": "Review guest requests",
            "can_scan": "Use the check-in scanner",
            "can_manage_announcements": "Create, edit, and delete announcements",
            "can_manage_permissions": "Assign app permissions to members",
            "can_access_events": "View events and RSVP",
            "can_access_projects": "Use projects and tasks",
            "can_access_calendar": "View the calendar",
            "can_access_directory": "View the member directory",
            "can_access_messages": "Send and read messages",
            "can_access_resources": "Use the learning library",
            "can_access_notifications": "View notifications",
        }

class MemberChoices(forms.CheckboxSelectMultiple):
    template_name = 'core/forms/member_choices.html'


class ResponsibilityForm(forms.ModelForm):
    members = forms.ModelMultipleChoiceField(
        queryset=Member.objects.none(),
        required=False,
        label="Assigned members",
        widget=MemberChoices,
    )

    class Meta:
        model = Responsibility
        fields = ("name", "description", "members")
        widgets = {"description": forms.Textarea(attrs={"rows": 3})}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["members"].queryset = Member.objects.filter(user__is_active=True).select_related("user").order_by(
            "user__first_name", "user__last_name", "user__username"
        )


class ProjectForm(forms.ModelForm):
    class Meta:
        model = Project
        fields = ("title", "description", "objectives", "leader", "members", "status", "start_date", "due_date", "public")
        widgets = {
            "start_date": forms.DateInput(attrs={"type": "date"}), "due_date": forms.DateInput(attrs={"type": "date"}),
            "members": MemberChoices, "leader": forms.Select(attrs={"translate": "no"}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        members = Member.objects.filter(user__is_active=True).select_related("user").order_by("user__first_name", "user__last_name")
        self.fields["leader"].queryset = members
        self.fields["members"].queryset = members


class TaskForm(forms.ModelForm):
    class Meta:
        model = Task
        fields = ("title", "description", "assignees", "priority", "status", "due_date")
        widgets = {"due_date": forms.DateInput(attrs={"type": "date"}), "assignees": MemberChoices}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["assignees"].queryset = Member.objects.filter(user__is_active=True).select_related("user").order_by("user__first_name", "user__last_name")


class EventFeedbackForm(forms.ModelForm):
    class Meta:
        model = EventFeedback
        fields = ("rating", "comments")
        widgets = {"comments": forms.Textarea(attrs={"rows": 4})}


class LearningResourceForm(forms.ModelForm):
    class Meta:
        model = LearningResource
        fields = ("title", "description", "topic", "url", "file")
        labels = {"url": "Resource link", "file": "Upload a file"}
        help_texts = {
            "url": "Optional when you upload a file.",
            "file": "Optional when you add a link.",
        }
        widgets = {"description": forms.Textarea(attrs={"rows": 3})}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        max_mb = settings.LIBRARY_MAX_UPLOAD_SIZE // (1024 * 1024)
        self.fields["file"].help_text = (
            f"Optional when you add a link. PDF, PPT, or PPTX up to {max_mb} MB."
        )

    def clean_file(self):
        upload = self.cleaned_data.get("file")
        if not upload or upload is self.instance.file:
            return upload
        max_size = settings.LIBRARY_MAX_UPLOAD_SIZE
        if upload.size > max_size:
            max_mb = max_size // (1024 * 1024)
            raise forms.ValidationError(f"Files must be {max_mb} MB or smaller.")
        extension = upload.name.rsplit(".", 1)[-1].lower() if "." in upload.name else ""
        try:
            signature = upload.read(8)
            if extension == "pdf" and signature.startswith(b"%PDF-"):
                upload.seek(max(0, upload.size - 2048))
                valid = upload.read().rstrip().endswith(b"%%EOF")
            elif extension == "pptx" and signature.startswith(b"PK\x03\x04"):
                valid = self._valid_pptx(upload)
            else:
                valid = extension == "ppt" and upload.size >= 512 and signature == bytes.fromhex("D0CF11E0A1B11AE1")
        finally:
            upload.seek(0)
        if not valid:
            raise forms.ValidationError("Upload a valid PDF, PowerPoint presentation, or PPTX file.")
        return upload

    @staticmethod
    def _valid_pptx(upload):
        try:
            with ZipFile(upload) as archive:
                entries = archive.infolist()
                names = {entry.filename for entry in entries}
                if (
                    len(entries) > 5000
                    or len(entries) != len(names)
                    or sum(entry.file_size for entry in entries) > 100 * 1024 * 1024
                    or any(entry.flag_bits & 1 for entry in entries)
                    or not {"[Content_Types].xml", "_rels/.rels", "ppt/presentation.xml"} <= names
                    or any(name.lower().endswith("/vbaproject.bin") for name in names)
                ):
                    return False
                with archive.open("[Content_Types].xml") as content_types:
                    manifest = content_types.read(65536)
                return b"application/vnd.openxmlformats-officedocument.presentationml.presentation.main+xml" in manifest
        except (BadZipFile, NotImplementedError, OSError, RuntimeError, ValueError):
            return False

    def clean(self):
        cleaned = super().clean()
        url = cleaned.get("url")
        if url and not url.lower().startswith(("https://", "http://")):
            self.add_error("url", "Enter an HTTP or HTTPS link.")
        if not cleaned.get("url") and not cleaned.get("file"):
            raise forms.ValidationError("Add a web link or upload a PDF or slide deck.")
        return cleaned


class JoinApplicationForm(forms.ModelForm):
    def clean_email(self):
        email = self.cleaned_data["email"].strip().lower()
        if len(email) > 150:
            raise forms.ValidationError("Email addresses must be 150 characters or fewer.")
        return email

    class Meta:
        model = JoinApplication
        fields = ("first_name", "last_name", "email", "phone", "department", "motivation")
        widgets = {
            "first_name": forms.TextInput(attrs={"autocapitalize": "none", "autocorrect": "off"}),
            "last_name": forms.TextInput(attrs={"autocapitalize": "none", "autocorrect": "off"}),
            "email": forms.EmailInput(attrs={"autocapitalize": "none"}),
            "motivation": forms.Textarea(attrs={"rows": 5}),
        }


class BudgetEntryForm(forms.ModelForm):
    class Meta:
        model = BudgetEntry
        fields = ("entry_type", "category", "description", "amount", "date")
        widgets = {"date": forms.DateInput(attrs={"type": "date"})}

    def clean_amount(self):
        amount = self.cleaned_data["amount"]
        if amount <= 0:
            raise forms.ValidationError("Enter an amount greater than zero.")
        return amount
