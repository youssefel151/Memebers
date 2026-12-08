from hashlib import sha256

from django.contrib.auth.models import User
from django.core.exceptions import PermissionDenied
from django.core.paginator import Paginator
from django.http import Http404, HttpResponseNotModified, JsonResponse
from django.shortcuts import get_object_or_404
from django.template.loader import render_to_string
from django.utils import timezone
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET

from . import views
from .models import Event, Guest, Member, Notification
from .workspace_data import counts_for, grants_for, inbox_rows, shell_for, thread_for


def number(request, key):
    value = request.GET.get(key, '')
    return int(value) if value.isascii() and value.isdecimal() and len(value) <= 18 else 0


def require(grants, key):
    if not grants[key]:
        raise PermissionDenied


def conversation_data(request):
    user = request.user
    other = get_object_or_404(User.objects.filter(member__isnull=False).exclude(pk=user.pk), pk=number(request, 'id'))
    thread = thread_for(user, other)
    cursor = number(request, 'cursor')
    reset = thread.filter(pk__lte=cursor).count() != number(request, 'count')
    items = list(thread.order_by('created_at', 'pk') if reset else thread.filter(pk__gt=cursor).order_by('pk')[:100])
    return {
        'reset': reset,
        'unread': max((item.pk for item in items if item.recipient_id == user.pk and not item.is_read), default=0),
        'html': render_to_string('core/sync_message_rows.html', {'items': items, 'viewer_id': user.pk}) if items or reset else '',
    }


def notification_data(request, menu):
    rows = list(Notification.objects.filter(recipient=request.user)
                .only('pk', 'title', 'message', 'url', 'read_at', 'created_at').order_by('-created_at', '-pk')[:8 if menu else 100])
    for row in rows:
        if not row.url.startswith('/') or not url_has_allowed_host_and_scheme(row.url, allowed_hosts=set()):
            row.url = ''
    template = 'core/sync_notification_menu.html' if menu else 'core/sync_notification_rows.html'
    return {'html': render_to_string(template, {'notifications': rows})}


def dashboard_data(grants):
    counts = {}
    if grants['can_access_events'] or grants['can_manage_events']:
        counts['upcoming'] = Event.objects.filter(date__gte=timezone.now()).count()
    if grants['can_manage_guests']:
        counts['guests'] = Guest.objects.filter(status='pending').count()
    if grants['can_manage_members']:
        counts['members'] = Member.objects.count()
    return {'counts': counts}


def activity_data(request):
    events = Event.objects.order_by('-date', '-pk')
    page = Paginator(events, 12).get_page(number(request, 'page') or 1)
    return {'html': render_to_string('core/sync_activities.html', {
        'events': page, 'today': timezone.now(), 'workspace_shell': True,
    })}


@never_cache
@require_GET
def workspace_sync(request):
    user = request.user
    if not user.is_authenticated:
        return JsonResponse({'code': 'session_expired'}, status=401)
    grants = grants_for(user)
    shell = shell_for(user, grants)
    expected = request.headers.get('X-Orionex-Shell')
    if expected and expected != shell:
        return JsonResponse({'code': 'workspace_changed'}, status=409)

    topic = request.GET.get('topic')
    if topic == 'summary':
        data = {'counts': counts_for(request, grants)}
    elif topic in {'notifications', 'notification-menu'}:
        require(grants, 'can_access_notifications')
        data = notification_data(request, menu=topic == 'notification-menu')
    elif topic == 'inbox':
        require(grants, 'can_access_messages')
        data = {'html': render_to_string('core/sync_inbox_rows.html', {'conversations': inbox_rows(user)})}
    elif topic == 'conversation':
        require(grants, 'can_access_messages')
        data = conversation_data(request)
    elif topic == 'event':
        require(grants, 'can_access_events')
        try:
            context = views.event_snapshot(user, number(request, 'id'))
        except Http404:
            data = {'gone': True}
        else:
            context.update(user=user, capabilities=grants, workspace_shell=True)
            data = {'html': render_to_string('core/sync_event.html', context), 'title': context['event'].title}
    elif topic == 'activities':
        require(grants, 'can_access_events')
        data = activity_data(request)
    elif topic == 'dashboard':
        data = dashboard_data(grants)
    else:
        return JsonResponse({'code': 'unknown_topic'}, status=400)

    response = JsonResponse({'shell': shell, 'topic': topic, 'data': data}, json_dumps_params={'ensure_ascii': False, 'separators': (',', ':')})
    tag = f'"{sha256(response.content).hexdigest()}"'
    if request.headers.get('If-None-Match') == tag:
        response = HttpResponseNotModified()
    response['ETag'] = tag
    return response
