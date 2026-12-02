from django.contrib.admin import AdminSite
from django.contrib.auth.admin import GroupAdmin, UserAdmin
from django.contrib.auth.models import Group, User
from django.contrib.admin.forms import AdminAuthenticationForm
from django.db.models import F

from .models import Member


class OrionexAdminAuthenticationForm(AdminAuthenticationForm):
    def confirm_login_allowed(self, user):
        super().confirm_login_allowed(user)
        if not user.is_superuser:
            raise self.get_invalid_login_error()


class OrionexUserAdmin(UserAdmin):
    def save_model(self, request, obj, form, change):
        was_active = change and User.objects.select_for_update().get(pk=obj.pk).is_active
        super().save_model(request, obj, form, change)
        if was_active and not obj.is_active:
            Member.objects.filter(user=obj).update(session_version=F("session_version") + 1)


class OrionexAdminSite(AdminSite):
    site_header = "Orionex control room"
    site_title = "Orionex control room"
    index_title = "Manage your club"
    login_form = OrionexAdminAuthenticationForm

    def has_permission(self, request):
        # App capabilities are managed in the member roster. Django Admin is
        # reserved for superusers so is_staff cannot bypass those capabilities.
        return request.user.is_active and request.user.is_staff and request.user.is_superuser


admin_site = OrionexAdminSite(name="orionex_admin")
admin_site.register(User, OrionexUserAdmin)
admin_site.register(Group, GroupAdmin)
