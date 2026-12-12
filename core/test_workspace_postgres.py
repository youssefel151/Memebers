from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

from django.contrib.auth.models import User
from django.db import connections
from django.test import Client, TransactionTestCase, skipUnlessDBFeature
from django.utils import timezone

from .models import Attendance, Event, Member, Message


class WorkspaceConcurrencyTests(TransactionTestCase):
    def setUp(self):
        self.member = Member.objects.create(user=User.objects.create_user("concurrent-member"))
        self.peer = Member.objects.create(user=User.objects.create_user("concurrent-peer"))
        self.event = Event.objects.create(title="Concurrency fixture", date=timezone.now())

    def together(self, calls):
        barrier = Barrier(len(calls))

        def run(call):
            try:
                barrier.wait(timeout=10)
                return call()
            finally:
                connections.close_all()

        with ThreadPoolExecutor(max_workers=len(calls)) as pool:
            return list(pool.map(run, calls))

    def signed_in(self, user):
        client = Client()
        client.force_login(user)
        return client

    @skipUnlessDBFeature("has_select_for_update")
    def test_two_authorized_scanners_record_one_attendance(self):
        operators = [
            self.signed_in(User.objects.create_superuser(f"concurrent-scanner-{index}"))
            for index in range(2)
        ]
        unauthorized = self.signed_in(self.peer.user)
        payload = {"token": str(self.member.qr_token), "event": self.event.pk}

        def mark(client):
            return client.post("/scan/mark/", payload, content_type="application/json")

        first, second, denied = self.together([
            lambda: mark(operators[0]), lambda: mark(operators[1]), lambda: mark(unauthorized),
        ])
        self.assertEqual(denied.status_code, 403)
        self.assertEqual([first.status_code, second.status_code], [200, 200])
        self.assertCountEqual([first.json()["status"], second.json()["status"]], ["ok", "already"])
        self.assertEqual(Attendance.objects.filter(member=self.member, event=self.event).count(), 1)

    @skipUnlessDBFeature("has_select_for_update")
    def test_simultaneous_messages_keep_both_directions(self):
        member = self.signed_in(self.member.user)
        peer = self.signed_in(self.peer.user)
        writes = self.together([
            lambda: member.post(f"/messages/{self.peer.user_id}/", {"body": "First direction"}),
            lambda: peer.post(f"/messages/{self.member.user_id}/", {"body": "Second direction"}),
        ])
        self.assertEqual([response.status_code for response in writes], [302, 302])
        messages = Message.objects.values_list("sender_id", "recipient_id", "body")
        self.assertCountEqual(messages, [
            (self.member.user_id, self.peer.user_id, "First direction"),
            (self.peer.user_id, self.member.user_id, "Second direction"),
        ])
