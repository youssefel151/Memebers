from django.conf import settings
from django.core.exceptions import PermissionDenied
from django.http import Http404

from core.permissions import has_capability

from .models import QASession, QASessionAssignment, SessionRole


def can_create_session(user):
    return has_capability(user, "can_manage_events")


def sessions_for(user):
    if not user.is_authenticated or not user.is_active:
        return QASession.objects.none()
    if user.is_superuser:
        return QASession.objects.all()
    return QASession.objects.filter(assignments__member__user_id=user.pk)


def can_open_dashboard(user):
    return settings.ORIONEX_LIVE_ENABLED and (can_create_session(user) or sessions_for(user).exists())


def session_role(user, session):
    if not user.is_authenticated or not user.is_active:
        raise PermissionDenied
    if user.is_superuser:
        return SessionRole.LEAD
    role = QASessionAssignment.objects.filter(session=session, member__user_id=user.pk).values_list(
        "role", flat=True,
    ).first()
    if role is None:
        raise Http404
    return role


def require_session_lead(user, session):
    if session_role(user, session) != SessionRole.LEAD:
        raise PermissionDenied
