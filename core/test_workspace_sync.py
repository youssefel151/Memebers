from django.contrib.auth.models import User
from django.db import connection
from django.test import TestCase
from django.test.utils import CaptureQueriesContext
from django.utils import timezone

from .models import Event, Guest, Member, Message, Notification
from .workspace_data import inbox_rows


class WorkspaceSyncTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.user = User.objects.create_user('sync-member')
        cls.peer = User.objects.create_user('sync-peer')
        cls.third = User.objects.create_user('sync-other')
        cls.member = Member.objects.create(user=cls.user)
        Member.objects.create(user=cls.peer)
        Member.objects.create(user=cls.third)
        cls.event = Event.objects.create(title='Original title', date=timezone.now())

    def sync(self, topic, *, headers=None, **params):
        return self.client.get('/workspace/sync/', {'topic': topic, **params},
                               headers={'X-Orionex-Request': 'workspace', **(headers or {})})

    def test_private_notifications_are_versioned_without_being_cached(self):
        self.assertEqual(self.sync('notifications').status_code, 401)
        self.client.force_login(self.user)
        Notification.objects.create(recipient=self.peer, title='Private peer notice')
        note = Notification.objects.create(recipient=self.user, title='My update', message='<b>text only</b>', url='//example.test/')
        first = self.sync('notifications')
        self.assertEqual(first.status_code, 200)
        self.assertIn('no-store', first['Cache-Control'])
        html = first.json()['data']['html']
        self.assertIn('My update', html)
        self.assertIn('&lt;b&gt;text only&lt;/b&gt;', html)
        self.assertNotIn('Private peer notice', html)
        self.assertNotIn('example.test', html)
        cached = self.sync('notifications', headers={'If-None-Match': first['ETag']})
        self.assertEqual(cached.status_code, 304)
        self.assertIn('no-store', cached['Cache-Control'])
        note.read_at = timezone.now()
        note.save(update_fields=['read_at'])
        self.assertEqual(self.sync('notifications', headers={'If-None-Match': first['ETag']}).status_code, 200)
        self.assertEqual(self.sync('summary').json()['data']['counts']['notifications'], 0)

    def test_scope_permissions_and_fingerprint_are_checked_before_versions(self):
        self.client.force_login(self.user)
        Guest.objects.create(event=self.event, name='Private guest', status='pending')
        self.assertNotIn('guests', self.sync('dashboard').json()['data']['counts'])
        first = self.sync('inbox')
        self.member.can_access_messages = False
        self.member.save(update_fields=['can_access_messages'])
        self.assertEqual(self.sync('inbox', headers={'X-Orionex-Shell': first.json()['shell'], 'If-None-Match': first['ETag']}).status_code, 409)
        self.assertEqual(self.sync('inbox').status_code, 403)
        self.assertEqual(self.sync('conversation', id=self.peer.id).status_code, 403)

    def test_conversation_appends_and_repairs_deletions_without_other_threads(self):
        self.client.force_login(self.user)
        first = Message.objects.create(sender=self.peer, recipient=self.user, body='Earlier message')
        second = Message.objects.create(sender=self.user, recipient=self.peer, body='New reply')
        Message.objects.create(sender=self.third, recipient=self.peer, body='Other private thread')
        payload = self.sync('conversation', id=self.peer.pk, cursor=first.pk, count=1).json()['data']
        self.assertFalse(payload['reset'])
        self.assertIn('New reply', payload['html'])
        self.assertNotIn('Earlier message', payload['html'])
        self.assertNotIn('Other private thread', payload['html'])
        first.delete()
        payload = self.sync('conversation', id=self.peer.pk, cursor=second.pk, count=2).json()['data']
        self.assertTrue(payload['reset'])
        self.assertIn('New reply', payload['html'])

    def test_inbox_summarizes_both_directions_in_one_query(self):
        Message.objects.create(sender=self.peer, recipient=self.user, body='First')
        Message.objects.create(sender=self.user, recipient=self.peer, body='Reply')
        Message.objects.create(sender=self.third, recipient=self.user, body='Latest')
        with CaptureQueriesContext(connection) as queries:
            rows = inbox_rows(self.user)
        self.assertEqual(len(queries), 1)
        self.assertEqual([(row['last'].body, row['unread']) for row in rows], [('Latest', 1), ('Reply', 1)])

    def test_event_and_route_fragment_keep_scope_and_drop_shell_asset_markup(self):
        self.client.force_login(self.user)
        navigated = self.client.get('/profile/', headers={'X-Orionex-Request': 'workspace', 'X-Orionex-Fragment': '1'})
        self.assertContains(navigated, 'id="workspace-content"')
        self.assertContains(navigated, 'id="workspace-snapshot"')
        self.assertNotContains(navigated, 'id="workspace-sidebar"')
        self.assertIn('no-store', navigated['Cache-Control'])
        first = self.sync('event', id=self.event.pk)
        self.event.title = 'Changed title'
        self.event.save(update_fields=['title'])
        second = self.sync('event', id=self.event.pk, headers={'If-None-Match': first['ETag']})
        self.assertEqual(second.json()['data']['title'], 'Changed title')
