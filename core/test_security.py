import io
from datetime import timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from zipfile import ZipFile

from django.contrib.auth.models import User
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.test import Client, TestCase, override_settings
from django.utils import timezone

from .forms import LearningResourceForm
from .models import Event, Guest, Member, Message, Notification, RateLimitBucket


@override_settings(PASSWORD_HASHERS=["django.contrib.auth.hashers.MD5PasswordHasher"])
class SecurityRegressionTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.first = User.objects.create_user("first@example.test")
        cls.second = User.objects.create_user("second@example.test")
        cls.staff = User.objects.create_user("manager@example.test", is_staff=True)
        cls.root = User.objects.create_superuser("root@example.test")
        cls.first_member = Member.objects.create(user=cls.first)
        cls.second_member = Member.objects.create(user=cls.second)
        cls.root_member = Member.objects.create(user=cls.root)
        Member.objects.create(user=cls.staff, can_manage_members=True)

    def test_anonymous_requests_cannot_read_private_pages_or_private_files(self):
        for path in ("/home/", "/profile/", "/messages/", "/settings/", "/resources/1/file/"):
            with self.subTest(path=path):
                response = self.client.get(path)
                self.assertEqual(response.status_code, 302)
                self.assertTrue(response.url.startswith("/login/"))
        for path in (f"/qr/{self.first_member.qr_token}/", "/.env", "/.git/config", "/db.sqlite3", "/config/settings.py", "/media/resources/private.pdf"):
            with self.subTest(path=path):
                self.assertEqual(self.client.get(path).status_code, 404)

    def test_normal_members_and_delegated_staff_cannot_use_django_admin(self):
        self.client.force_login(self.first)
        for path in ("/manage/", "/members/", "/scan/", "/applications/export.xlsx"):
            with self.subTest(path=path):
                self.assertEqual(self.client.get(path).status_code, 403)
        self.client.force_login(self.staff)
        self.assertTrue(self.client.get("/admin/auth/user/").url.startswith("/admin/login/"))
        self.client.force_login(self.root)
        self.assertEqual(self.client.get("/admin/auth/user/").status_code, 200)

    def test_an_authenticated_member_can_read_only_their_own_pass(self):
        self.client.force_login(self.first)
        response = self.client.get(f"/qr/{self.first_member.qr_token}/")
        self.assertEqual(response.status_code, 200)
        self.assertIn("no-store", response.headers["Cache-Control"])
        self.assertNotIn("X-Orionex-Offline-Pass", response.headers)
        self.assertEqual(self.client.get(f"/qr/{self.second_member.qr_token}/").status_code, 404)
        self.client.force_login(self.staff)
        response = self.client.get(f"/qr/{self.second_member.qr_token}/")
        self.assertEqual(response.status_code, 200)
        self.assertNotIn("X-Orionex-Offline-Pass", response.headers)

    @override_settings(PRODUCTION=True)
    @patch("core.views.EmailMultiAlternatives.send", return_value=0)
    def test_delegated_operator_cannot_obtain_existing_accounts_setup_link(self, send):
        self.client.force_login(self.staff)
        session = self.client.session
        session["member_password_setup_link"] = {"member_id": self.second_member.pk, "url": "/password/reset/fixture/"}
        session.save()
        self.assertNotContains(self.client.get("/members/"), "/password/reset/fixture/")
        response = self.client.post(f"/members/{self.root_member.pk}/resend-welcome/")
        self.assertEqual(response.status_code, 403)
        send.assert_not_called()
        response = self.client.post(f"/members/{self.second_member.pk}/resend-welcome/", follow=True)
        self.assertNotContains(response, "/password/reset/")
        self.assertNotIn("member_password_setup_link", self.client.session)
        send.assert_called_once()

    def test_session_cannot_revive_after_disable_and_reenable(self):
        member_client = Client()
        member_client.force_login(self.second)
        self.client.force_login(self.staff)
        url = f"/members/{self.second_member.pk}/toggle-access/"
        self.assertEqual(self.client.post(url).status_code, 302)
        self.assertEqual(self.client.post(url).status_code, 302)
        self.assertTrue(member_client.get("/profile/").url.startswith("/login/"))

    def test_inbox_cannot_read_or_delete_a_conversation_between_other_members(self):
        message = Message.objects.create(sender=self.second, recipient=self.staff, body="Private test message")
        self.client.force_login(self.first)
        self.assertNotContains(self.client.get(f"/messages/{self.second.pk}/"), message.body)
        response = self.client.post("/messages/", {"action": "delete_conversation", "recipient_id": self.second.pk})
        self.assertEqual(response.status_code, 404)
        self.assertTrue(Message.objects.filter(pk=message.pk).exists())

    def test_notification_changes_are_scoped_to_the_current_account(self):
        theirs = Notification.objects.create(recipient=self.second, title="Private test notification")
        mine = Notification.objects.create(recipient=self.first, title="My test notification")
        self.client.force_login(self.first)
        self.assertNotContains(self.client.get("/notifications/"), theirs.title)
        self.client.post("/notifications/", {"notification_id": theirs.pk})
        self.client.post("/notifications/", {"action": "read_all"})
        theirs.refresh_from_db()
        mine.refresh_from_db()
        self.assertIsNone(theirs.read_at)
        self.assertIsNotNone(mine.read_at)

    def test_conversation_read_state_requires_csrf_protected_post(self):
        client = Client(enforce_csrf_checks=True)
        client.force_login(self.first)
        note = "<b>Literal text</b>"
        message = Message.objects.create(sender=self.second, recipient=self.first, body=note)
        url = f"/messages/{self.second.pk}/"
        self.assertContains(client.get(url), "&lt;b&gt;Literal text&lt;/b&gt;")
        self.assertEqual(client.post(url, {"action": "mark_read"}).status_code, 403)
        message.refresh_from_db()
        self.assertFalse(message.is_read)
        token = client.cookies["csrftoken"].value
        self.assertEqual(client.post(url, {"action": "mark_read", "csrfmiddlewaretoken": token}).status_code, 204)
        message.refresh_from_db()
        self.assertTrue(message.is_read)

    def test_profile_rejects_overlong_fields_and_ignores_account_privilege_fields(self):
        self.client.force_login(self.first)
        self.assertContains(self.client.post("/settings/", {"phone": "x" * 31}), "Ensure this value has at most")
        self.assertEqual(self.client.post("/settings/", {"first_name": "Valid", "is_superuser": "on"}).status_code, 302)
        self.first.refresh_from_db()
        self.assertEqual(self.first.first_name, "Valid")
        self.assertFalse(self.first.is_superuser)

    def test_member_import_sets_independent_hashes_and_preserves_existing_users(self):
        from openpyxl import Workbook

        with TemporaryDirectory() as directory:
            path = Path(directory) / "members.xlsx"
            workbook = Workbook()
            sheet = workbook.active
            sheet.append(["First", "Last", "Email", "Phone"])
            for name in ("first", "imported-a", "imported-b"):
                sheet.append([name, "", f"{name}@example.test", ""])
            workbook.save(path)
            workbook.close()
            call_command("import_members", str(path), stdout=io.StringIO())
        self.first.refresh_from_db()
        self.assertFalse(self.first.has_usable_password())
        new_users = list(User.objects.filter(username__startswith="imported-"))
        self.assertEqual(len(new_users), 2)
        self.assertTrue(all(user.has_usable_password() for user in new_users))
        self.assertNotEqual(new_users[0].password, new_users[1].password)

    def test_public_registration_handles_malformed_ids_and_returns_same_duplicate_response(self):
        event = Event.objects.create(title="Open event", date=timezone.now() + timedelta(days=1), registration_open=True)
        self.assertEqual(self.client.get("/register/?event=invalid").status_code, 200)
        payload = {
            "name": "Guest", "email": "guest@example.test", "event": event.pk,
            "terms_accepted": "on", "processing_consent": "on",
        }
        first = self.client.post("/register/", payload)
        second = self.client.post("/register/", payload | {"email": " Guest@EXAMPLE.test "})
        self.assertEqual((first.status_code, first.url), (second.status_code, second.url))
        self.assertEqual(Guest.objects.filter(event=event).count(), 1)

    def test_upload_accepts_only_supported_size_and_structure(self):
        for filename, data in (("wrong.pdf", b"plain text"), ("wrong.pptx", b"PK\x03\x04")):
            with self.subTest(filename=filename):
                form = LearningResourceForm({"title": "Slides"}, {"file": SimpleUploadedFile(filename, data)})
                self.assertFalse(form.is_valid())
                self.assertIn("file", form.errors)
        slides = io.BytesIO()
        with ZipFile(slides, "w") as archive:
            archive.writestr("[Content_Types].xml", "<Types>application/vnd.openxmlformats-officedocument.presentationml.presentation.main+xml</Types>")
            archive.writestr("_rels/.rels", "<Relationships/>")
            archive.writestr("ppt/presentation.xml", "<presentation/>")
        form = LearningResourceForm({"title": "Slides"}, {"file": SimpleUploadedFile("slides.pptx", slides.getvalue())})
        self.assertTrue(form.is_valid(), form.errors)
        with self.settings(LIBRARY_MAX_UPLOAD_SIZE=8):
            form = LearningResourceForm({"title": "Large"}, {"file": SimpleUploadedFile("large.pdf", b"%PDF-1.7\n%%EOF")})
            self.assertFalse(form.is_valid())

    @override_settings(CLIENT_IP_HEADER=None)
    @patch.dict("core.rate_limits.POST_LIMITS", {"login": (2, 60), "admin_login": (2, 60)})
    @patch("core.rate_limits.time", return_value=120)
    def test_login_and_admin_limits_have_separate_counters_and_ignore_untrusted_headers(self, clock):
        for url in ("/login/", "/admin/login/"):
            for address in ("192.0.2.1", "192.0.2.2"):
                response = self.client.post(url, {"username": "missing", "password": "test fixture"}, HTTP_X_FORWARDED_FOR=address)
                self.assertEqual(response.status_code, 200)
            response = self.client.post(url, HTTP_X_FORWARDED_FOR="192.0.2.3")
            self.assertEqual(response.status_code, 429)
            self.assertEqual(response.headers["Retry-After"], "60")
        self.assertEqual(RateLimitBucket.objects.count(), 2)
        clock.return_value = 180
        self.assertEqual(self.client.post("/login/").status_code, 200)

    def test_security_headers_and_template_use_matching_nonce(self):
        first = self.client.get("/login/")
        second = self.client.get("/login/")
        policy = first.headers["Content-Security-Policy"]
        nonce = policy.split("'nonce-", 1)[1].split("'", 1)[0]
        self.assertContains(first, f'nonce="{nonce}"')
        self.assertNotEqual(policy, second.headers["Content-Security-Policy"])
        self.assertEqual(first.headers["X-Frame-Options"], "DENY")
        self.assertEqual(first.headers["X-Content-Type-Options"], "nosniff")
        self.assertIn("camera=(self)", first.headers["Permissions-Policy"])
        self.assertIn("'sha256-", self.client.get("/offline/").headers["Content-Security-Policy"])
