from django.contrib.auth.models import User
from django.test import Client, TestCase
from django.utils import timezone

from .models import Attendance, Event, Member


class OnlineCheckInTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.member = Member.objects.create(user=User.objects.create_user("online-pass-member"))
        cls.operator = User.objects.create_superuser("online-pass-operator")
        cls.event = Event.objects.create(title="Check-in fixture", date=timezone.now())

    def test_pass_uuid_alone_cannot_open_pass_or_record_attendance(self):
        pass_url = f"/qr/{self.member.qr_token}/"
        payload = {"token": str(self.member.qr_token), "event": self.event.pk}
        self.assertEqual(self.client.get(pass_url).status_code, 404)
        self.assertEqual(self.client.get("/profile/").status_code, 302)
        self.assertEqual(self.client.post("/scan/mark/", payload, content_type="application/json").status_code, 302)
        self.client.force_login(self.member.user)
        image = self.client.get(pass_url)
        self.assertEqual(image["Content-Type"], "image/png")
        self.assertIn("no-store", image["Cache-Control"])
        self.assertEqual(self.client.post("/scan/mark/", payload, content_type="application/json").status_code, 403)
        self.assertFalse(Attendance.objects.exists())

    def test_checkin_requires_csrf_and_rejects_invalid_or_inactive_members(self):
        client = Client(enforce_csrf_checks=True)
        client.force_login(self.operator)
        payload = {"token": str(self.member.qr_token), "event": self.event.pk}
        def post(data, **options):
            return client.post("/scan/mark/", data, content_type="application/json", **options)

        self.assertEqual(post(payload).status_code, 403)
        client.get("/scan/")
        csrf = {"X-CSRFToken": client.cookies["csrftoken"].value}
        self.assertEqual(post({**payload, "token": "invalid"}, headers=csrf).status_code, 404)
        User.objects.filter(pk=self.member.user_id).update(is_active=False)
        self.assertEqual(post(payload, headers=csrf).status_code, 400)
        self.assertFalse(Attendance.objects.exists())
        User.objects.filter(pk=self.member.user_id).update(is_active=True)
        self.assertEqual(post(payload, headers=csrf).json()["status"], "ok")
        self.assertEqual(post(payload, headers=csrf).json()["status"], "already")
        self.assertEqual(Attendance.objects.count(), 1)
