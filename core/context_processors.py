from .permissions import CAPABILITIES, has_capability
from .models import Notification, Message
from .application_access import pending_applications_count
from .emailing import request_language


# Workspace GET pages. Public pages, downloads, POST-only actions, Live Q&A,
# and the separate Django control room use their own document navigation.
WORKSPACE_ROUTES = {
    'home/': 'home/', 'profile/': 'profile/', 'settings/': 'settings/',
    'password/': 'settings/', 'directory/': 'directory/',
    'messages/': 'messages/', 'messages/<int:user_id>/': 'messages/',
    'activities/': 'activities/', 'events/': 'events/',
    'events/new/': 'events/', 'events/<int:event_id>/edit/': 'events/',
    'events/<int:event_id>/delete/': 'events/', 'events/<int:event_id>/': 'activities/',
    'events/<int:event_id>/feedback/': 'activities/',
    'events/<int:event_id>/report/': 'events/', 'event-feedback/': 'event-feedback/',
    'members/': 'members/', 'members/add/': 'members/',
    'members/<int:member_id>/remove/': 'members/',
    'responsibilities/': 'responsibilities/',
    'responsibilities/<int:responsibility_id>/delete/': 'responsibilities/',
    'guests/': 'guests/', 'announcements/': 'announcements/',
    'announcements/new/': 'announcements/',
    'announcements/<int:announcement_id>/edit/': 'announcements/',
    'announcements/<int:announcement_id>/delete/': 'announcements/',
    'scan/': 'scan/', 'projects/': 'projects/', 'projects/<int:project_id>/': 'projects/',
    'projects/<int:project_id>/edit/': 'projects/', 'tasks/': 'tasks/',
    'calendar/': 'calendar/', 'notifications/': 'notifications/', 'resources/': 'resources/',
    'resources/new/': 'resources/', 'resources/<int:resource_id>/edit/': 'resources/',
    'resources/<int:resource_id>/delete/': 'resources/', 'applications/': 'applications/',
    'analytics/': 'analytics/', 'budget/': 'budget/', 'manage/': 'manage/',
}

WORKSPACE_ACTIONS = (
    'logout/', 'members/<int:member_id>/toggle-access/',
    'members/<int:member_id>/resend-welcome/', 'events/<int:event_id>/rsvp/', 'scan/mark/',
)


def member_capabilities(request):
    unread_notifications = Notification.objects.filter(
        recipient=request.user, read_at__isnull=True
    ).count() if request.user.is_authenticated else 0
    unread_messages = Message.objects.filter(recipient=request.user, is_read=False).count() if request.user.is_authenticated else 0
    capabilities = {
        capability: has_capability(request.user, capability)
        for capability in CAPABILITIES
    }
    context = {
        "capabilities": capabilities,
        "notification_unread": unread_notifications,
        "unread": unread_messages,
        "pending_application_count": pending_applications_count(request.user),
    }
    route = request.resolver_match and request.resolver_match.route
    if route == 'login/' or (request.user.is_authenticated and route in WORKSPACE_ROUTES):
        context['workspace_language'] = request_language(request)
    if request.user.is_authenticated and route in WORKSPACE_ROUTES:
        context['workspace_routes'] = WORKSPACE_ROUTES
        context['workspace_actions'] = WORKSPACE_ACTIONS
        grants = ''.join('1' if granted else '0' for granted in capabilities.values())
        context['workspace_shell'] = f'{request.user.pk}:{grants}'
    return context
