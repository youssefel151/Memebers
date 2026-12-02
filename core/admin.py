from django.contrib import admin
from django.utils.html import format_html
from .forms import LearningResourceForm
from django.utils import timezone
from .models import Member, Event, Attendance, Announcement, Message, Guest, Responsibility, Project, Task, EventFeedback, LearningResource, JoinApplication, Notification, Partner, GalleryItem, BudgetEntry, PrivacyRequest
from .admin_site import admin_site


@admin.action(description="Reject selected guests")
def reject_guests(modeladmin, request, queryset):
    queryset.update(status="rejected")


@admin.register(Guest, site=admin_site)
class GuestAdmin(admin.ModelAdmin):
    list_display = ("name", "event", "email", "phone", "status", "checked_in_at", "created_at")
    list_filter = ("status", "event")
    search_fields = ("name", "email", "phone")
    readonly_fields = ("status", "checked_in_at", "terms_version", "privacy_version", "accepted_at")
    actions = [reject_guests]


admin_site.register(Member)
admin_site.register(Attendance)
admin_site.register(Announcement)
admin_site.register(Message)


@admin.register(Event, site=admin_site)
class EventAdmin(admin.ModelAdmin):
    list_display = ("title", "date", "place", "registration_open", "public_registration_link")
    list_editable = ("registration_open",)
    list_filter = ("registration_open", "date")
    search_fields = ("title", "place")

    @admin.display(description="Public registration link")
    def public_registration_link(self, obj):
        if not obj.registration_open:
            return "Open registration to share"
        return format_html(
            '<a href="/register/?event={}" >Open share link </a>',
            obj.pk,
        )


@admin.register(Responsibility, site=admin_site)
class ResponsibilityAdmin(admin.ModelAdmin):
    list_display = ("name",)
    search_fields = ("name", "description", "members__user__first_name", "members__user__last_name")
    filter_horizontal = ("members",)


class AdminLearningResourceForm(LearningResourceForm):
    class Meta(LearningResourceForm.Meta):
        fields = (*LearningResourceForm.Meta.fields, "contributor")


@admin.register(LearningResource, site=admin_site)
class LearningResourceAdmin(admin.ModelAdmin):
    form = AdminLearningResourceForm


@admin.register(JoinApplication, site=admin_site)
class JoinApplicationAdmin(admin.ModelAdmin):
    readonly_fields = ("terms_version", "privacy_version", "accepted_at", "reviewed_at")

    def save_model(self, request, obj, form, change):
        if "status" in form.changed_data:
            obj.reviewed_at = timezone.now()
        super().save_model(request, obj, form, change)


@admin.register(PrivacyRequest, site=admin_site)
class PrivacyRequestAdmin(admin.ModelAdmin):
    list_display = ("kind", "status", "created_at")
    list_filter = ("status", "kind")
    readonly_fields = ("kind", "email", "details", "privacy_version", "created_at")

    def has_add_permission(self, request):
        return False


@admin.register(Partner, site=admin_site)
class PartnerAdmin(admin.ModelAdmin):
    def save_model(self, request, obj, form, change):
        if change and "logo_url" in form.changed_data and "logo_permission" not in form.changed_data:
            obj.logo_permission = ""
        super().save_model(request, obj, form, change)


@admin.register(GalleryItem, site=admin_site)
class GalleryItemAdmin(admin.ModelAdmin):
    def save_model(self, request, obj, form, change):
        if change and "media_url" in form.changed_data and "publication_permission" not in form.changed_data:
            obj.publication_permission = ""
        super().save_model(request, obj, form, change)


for model in (Project, Task, EventFeedback, Notification, BudgetEntry):
    admin_site.register(model)
