from .emailing import request_language
from .workspace_data import counts_for, grants_for, shell_for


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
WORKSPACE_SYNC = 'workspace/sync/'


def member_capabilities(request):
    capabilities = grants_for(request.user)
    counts = counts_for(request, capabilities)
    context = {
        "capabilities": capabilities,
        "notification_unread": counts['notifications'],
        "unread": counts['messages'],
        "pending_application_count": counts['applications'],
    }
    route = request.resolver_match and request.resolver_match.route
    if route == 'login/' or (request.user.is_authenticated and route in WORKSPACE_ROUTES):
        context['workspace_language'] = request_language(request)
    if request.user.is_authenticated and route in WORKSPACE_ROUTES:
        context['workspace_routes'] = WORKSPACE_ROUTES
        context['workspace_actions'] = WORKSPACE_ACTIONS
        context['workspace_shell'] = shell_for(request.user, capabilities)
        context['workspace_fragment'] = request.method == 'GET' and request.headers.get('X-Orionex-Fragment') == '1'
        context['workspace_snapshot'] = {'counts': counts, 'name': request.user.first_name or request.user.username}
    return context
