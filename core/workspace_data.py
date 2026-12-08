from django.contrib.auth.models import User
from django.db.models import Case, Count, F, Q, Subquery, Sum, Value, When, Window
from django.db.models.functions import Coalesce, RowNumber

from .application_access import pending_applications_count
from .models import Message, Notification
from .permissions import CAPABILITIES, has_capability


def grants_for(user):
    return {key: has_capability(user, key) for key in CAPABILITIES}


def shell_for(user, grants):
    return f'{user.pk}:' + ''.join('1' if allowed else '0' for allowed in grants.values())


def counts_for(request, grants):
    if not hasattr(request, '_workspace_counts'):
        user = request.user
        counts = {'notifications': 0, 'messages': 0, 'applications': pending_applications_count(user)}
        sources = {}
        if grants['can_access_notifications']:
            sources['notifications'] = Notification.objects.filter(recipient=user, read_at__isnull=True)
        if grants['can_access_messages']:
            sources['messages'] = Message.objects.filter(recipient=user, is_read=False)
        if len(sources) == 2:
            totals = {f'sync_{key}': Coalesce(Subquery(query.order_by().values('recipient').annotate(total=Count('pk')).values('total')), 0)
                      for key, query in sources.items()}
            values = User.objects.filter(pk=user.pk).annotate(**totals).values(*totals).get()
            counts.update({key: values[f'sync_{key}'] for key in sources})
        else:
            counts.update({key: query.count() for key, query in sources.items()})
        request._workspace_counts = counts
    return request._workspace_counts


def thread_for(user, other):
    return Message.objects.filter(Q(sender=user, recipient=other) | Q(sender=other, recipient=user))


def inbox_rows(user):
    partner = Case(When(sender_id=user.pk, then=F('recipient_id')), default=F('sender_id'))
    unread = Case(When(recipient_id=user.pk, is_read=False, then=Value(1)), default=Value(0))
    latest = (Message.objects.filter(Q(sender=user) | Q(recipient=user))
              .select_related('sender', 'recipient').only('pk', 'body', 'created_at', 'sender', 'recipient',
                  'sender__first_name', 'sender__last_name', 'sender__username',
                  'recipient__first_name', 'recipient__last_name', 'recipient__username')
              .annotate(rank=Window(RowNumber(), partition_by=partner, order_by=[F('created_at').desc(), F('pk').desc()]),
                        unread_total=Window(Sum(unread), partition_by=partner))
              .filter(rank=1).order_by('-created_at', '-pk'))
    return [{'user': row.recipient if row.sender_id == user.pk else row.sender,
             'last': row, 'unread': row.unread_total} for row in latest]
