from django.core.exceptions import PermissionDenied

from .models import JoinApplication
from .permissions import has_capability


def application_access_level(user):
    if has_capability(user, "can_manage_applications"):
        return "manager"
    if has_capability(user, "can_review_assigned_applications"):
        return "reviewer"
    return None


def applications_visible_to(user):
    level = application_access_level(user)
    if level == "manager":
        return JoinApplication.objects.all()
    if level == "reviewer":
        return JoinApplication.objects.filter(assigned_to__user=user)
    raise PermissionDenied


def pending_applications_count(user):
    level = application_access_level(user)
    if level is None:
        return 0
    return applications_visible_to(user).filter(status="pending").count()
