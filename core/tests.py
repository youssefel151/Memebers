import json
from datetime import timedelta
from unittest.mock import patch
from urllib.parse import urlsplit

from django.contrib import admin
from django.core import mail
from django.contrib.auth.models import User
from django.test import TestCase, override_settings
from django.utils import timezone

from .admin import GuestAdmin
from .forms import EventForm
from .models import Attendance, Event, EventRegistration, Guest, JoinApplication, Member
from .views import _safe_csv_cell


class CapacityPolicyTests(TestCase):
    def setUp(self):
        self.event = Event.objects.create(
            title="Full event", date=timezone.now() + timedelta(days=2),
            registration_open=True, capacity=1,
        )
        self.staff = User.objects.create_user("staff@example.com", password="a-long-test-password", is_staff=True)
        Member.objects.create(
            user=self.staff,
            can_manage_members=True,
            can_manage_guests=True,
            can_manage_permissions=True,
            can_scan=True,
        )

    def test_member_rsvp_is_rejected_when_full(self):
        guest = Guest.objects.create(event=self.event, name="Approved", status="approved")
        self.assertIsNotNone(guest.pk)
        member_user = User.objects.create_user("member@example.com", password="a-long-test-password")
        member = Member.objects.create(user=member_user)
        self.client.force_login(member_user)

        response = self.client.post(f"/events/{self.event.pk}/rsvp/")

        self.assertRedirects(response, f"/events/{self.event.pk}/")
        self.assertFalse(EventRegistration.objects.filter(member=member, event=self.event).exists())

    def test_guest_approval_is_rejected_when_full(self):
        Guest.objects.create(event=self.event, name="Already approved", status="approved")
        pending = Guest.objects.create(event=self.event, name="Pending")
        self.client.force_login(self.staff)

        self.client.post("/guests/", {"guest_id": pending.pk, "action": "approve"})

        pending.refresh_from_db()
        self.assertEqual(pending.status, "pending")

    def test_admin_does_not_offer_capacity_bypassing_approval(self):
        model_admin = GuestAdmin(Guest, admin.site)
        self.assertNotIn("approve_guests", model_admin.actions)

    def test_event_form_cannot_lower_capacity_below_attendees(self):
        member_user = User.objects.create_user("rsvp@example.com", password="a-long-test-password")
        member = Member.objects.create(user=member_user)
        EventRegistration.objects.create(event=self.event, member=member)
        Guest.objects.create(event=self.event, name="Guest", status="approved")
        form = EventForm({
            "title": self.event.title,
            "date": self.event.date.strftime("%Y-%m-%dT%H:%M"),
            "place": "",
            "description": "",
            "capacity": "1",
            "registration_open": "on",
        }, instance=self.event)

        self.assertFalse(form.is_valid())
        self.assertIn("capacity", form.errors)


class CheckInAndExportTests(TestCase):
    def setUp(self):
        self.staff = User.objects.create_user("door@example.com", password="a-long-test-password", is_staff=True)
        Member.objects.create(user=self.staff, can_scan=True)
        self.client.force_login(self.staff)
        self.event = Event.objects.create(title="Door", date=timezone.now() + timedelta(days=1))

    def scan(self, token, event=None):
        return self.client.post(
            "/scan/mark/",
            data=json.dumps({"token": str(token), "event": event or self.event.pk}),
            content_type="application/json",
        )

    def test_member_walk_in_is_allowed_and_labeled(self):
        member_user = User.objects.create_user("walkin@example.com", password="a-long-test-password")
        member = Member.objects.create(user=member_user)

        response = self.scan(member.qr_token)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["entry_type"], "walkin")
        self.assertTrue(Attendance.objects.filter(member=member, event=self.event).exists())

    def test_guest_pass_only_checks_in_once(self):
        guest = Guest.objects.create(event=self.event, name="Guest", status="approved")

        first = self.scan(guest.qr_token)
        second = self.scan(guest.qr_token)

        self.assertEqual(first.json()["status"], "ok")
        self.assertEqual(second.json()["status"], "already")

    def test_csv_formula_values_are_neutralized(self):
        self.assertEqual(_safe_csv_cell("=1+1"), "'=1+1")
        self.assertEqual(_safe_csv_cell("  @SUM(A1:A2)"), "'  @SUM(A1:A2)")
        self.assertEqual(_safe_csv_cell("ordinary name"), "ordinary name")


@override_settings(EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend")
class JoinApplicationEmailTests(TestCase):
    def setUp(self):
        self.admin = User.objects.create_user("applications@example.com", password="a-long-test-password")
        Member.objects.create(user=self.admin, can_manage_applications=True)
        self.application = JoinApplication.objects.create(
            first_name="Amine",
            last_name="Example",
            email="amine@example.com",
            department="Engineering",
            motivation="I would like to join.",
        )
        self.client.force_login(self.admin)

    def update_status(self, status, **extra):
        return self.client.post(
            "/applications/",
            {"application_id": self.application.pk, "status": status},
            **extra,
        )

    def test_accept_sends_plain_text_and_html_email(self):
        response = self.update_status("accepted")

        self.assertRedirects(response, "/applications/")
        self.application.refresh_from_db()
        self.assertEqual(self.application.status, "accepted")
        self.assertEqual(len(mail.outbox), 1)
        message = mail.outbox[0]
        self.assertEqual(message.subject, "Welcome to Orionex!")
        self.assertEqual(message.to, ["amine@example.com"])
        self.assertIn("Hello Amine", message.body)
        self.assertIn("set up your member account", message.body)
        self.assertEqual(len(message.alternatives), 1)
        self.assertEqual(message.alternatives[0][1], "text/html")
        self.assertIn("Welcome to Orionex!", message.alternatives[0][0])

    def test_french_language_cookie_selects_french_email(self):
        self.client.cookies["orionex-language"] = "fr"

        self.update_status("accepted")

        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[0].subject, "Bienvenue chez Orionex !")
        self.assertIn("Bonjour Amine", mail.outbox[0].body)
        self.assertIn("Bienvenue chez Orionex", mail.outbox[0].alternatives[0][0])

    def test_unchanged_status_does_not_send_email(self):
        self.application.status = "accepted"
        self.application.save(update_fields=["status"])

        self.update_status("accepted")

        self.assertEqual(len(mail.outbox), 0)

    @patch("core.views.EmailMultiAlternatives.send", side_effect=OSError("SMTP unavailable"))
    def test_email_failure_keeps_status_and_shows_admin_message(self, _send):
        response = self.update_status("accepted", follow=True)

        self.application.refresh_from_db()
        self.assertEqual(self.application.status, "accepted")
        self.assertTrue(any(
            str(message) == "Application updated, but the email could not be sent."
            for message in response.context["messages"]
        ))


@override_settings(
    EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend",
    SITE_URL="https://orionex.example",
)
class AccountAndGuestEmailTests(TestCase):
    def setUp(self):
        self.admin = User.objects.create_user("email-admin@example.com", password="a-long-test-password", is_staff=True)
        Member.objects.create(user=self.admin, can_manage_guests=True, can_manage_members=True)
        self.client.force_login(self.admin)
        self.event = Event.objects.create(
            title="Orionex Open Day",
            date=timezone.now() + timedelta(days=3),
        )

    def test_password_reset_sends_text_and_html_for_existing_user(self):
        user = User.objects.create_user("reset@example.com", email="reset@example.com", password="a-long-test-password")

        response = self.client.post("/password/reset/", {"email": user.email})

        self.assertEqual(response.status_code, 302)
        self.assertEqual(len(mail.outbox), 1)
        message = mail.outbox[0]
        self.assertEqual(message.to, [user.email])
        self.assertIn("https://orionex.example/password/reset/", message.body)
        self.assertIn("ignore this email", message.body)
        self.assertEqual(message.alternatives[0][1], "text/html")
        self.assertIn("Choose a new password", message.alternatives[0][0])

    def test_password_reset_does_not_send_for_unknown_email(self):
        response = self.client.post("/password/reset/", {"email": "unknown@example.com"})

        self.assertEqual(response.status_code, 302)
        self.assertEqual(len(mail.outbox), 0)

    def test_guest_approval_sends_bilingual_capable_multipart_invitation(self):
        guest = Guest.objects.create(event=self.event, name="Leila Guest", email="leila@example.com")

        response = self.client.post("/guests/", {"guest_id": guest.pk, "action": "approve"})

        self.assertRedirects(response, "/guests/")
        guest.refresh_from_db()
        self.assertEqual(guest.status, "approved")
        self.assertEqual(len(mail.outbox), 1)
        message = mail.outbox[0]
        invite_url = f"https://orionex.example/invite/{guest.qr_token}/"
        self.assertIn(invite_url, message.body)
        self.assertIn("Orionex Open Day", message.body)
        self.assertIn("Please show the QR code at the entrance.", message.body)
        self.assertIn(invite_url, message.alternatives[0][0])
        self.assertEqual(message.alternatives[0][1], "text/html")

    @patch("core.views.EmailMultiAlternatives.send", side_effect=OSError("SMTP unavailable"))
    def test_guest_email_failure_keeps_approval_and_shows_message(self, _send):
        guest = Guest.objects.create(event=self.event, name="Leila Guest", email="leila@example.com")

        response = self.client.post("/guests/", {"guest_id": guest.pk, "action": "approve"}, follow=True)

        guest.refresh_from_db()
        self.assertEqual(guest.status, "approved")
        self.assertTrue(any("invitation email could not be sent" in str(message) for message in response.context["messages"]))
        self.assertContains(response, f"/invite/{guest.qr_token}/")

    def test_member_setup_sends_email_with_site_url(self):
        response = self.client.post("/members/add/", {
            "first_name": "Samira", "last_name": "Member", "email": "samira@example.com", "phone": "",
        })

        self.assertEqual(response.status_code, 200)
        User.objects.get(username="samira@example.com")
        self.assertEqual(len(mail.outbox), 1)
        message = mail.outbox[0]
        self.assertEqual(message.to, ["samira@example.com"])
        self.assertIn("https://orionex.example/password/reset/", message.body)
        self.assertIn("samira@example.com", message.body)
        self.assertIn("https://orionex.example/login/", message.body)
        self.assertIn("Set or reset my password", message.alternatives[0][0])
        self.assertTrue(response.context["created"]["setup_url"].startswith("https://orionex.example/"))
        reset_path = urlsplit(response.context["created"]["setup_url"]).path
        self.client.logout()
        reset_response = self.client.get(reset_path, follow=True)
        self.assertEqual(reset_response.status_code, 200)
        self.assertTrue(reset_response.redirect_chain)

    @patch("core.views.EmailMultiAlternatives.send", side_effect=OSError("SMTP unavailable"))
    def test_member_setup_email_failure_keeps_account_and_link(self, _send):
        response = self.client.post("/members/add/", {
            "first_name": "Samira", "last_name": "Member", "email": "samira@example.com", "phone": "",
        }, follow=True)

        member_user = User.objects.get(username="samira@example.com")
        self.assertTrue(Member.objects.filter(user=member_user).exists())
        self.assertTrue(member_user.is_active)
        self.assertTrue(response.context["created"]["setup_url"])
        self.assertTrue(any("welcome email could not be sent" in str(message) for message in response.context["messages"]))

    def test_initial_password_still_sends_email_without_disclosing_password(self):
        password = "Z7$qT4!pL9#v"
        response = self.client.post("/members/add/", {
            "first_name": "Nadia", "last_name": "Member", "email": "nadia@example.com", "phone": "",
            "initial_password": password, "password_confirmation": password,
        })

        user = User.objects.get(username="nadia@example.com")
        self.assertTrue(user.is_active)
        self.assertTrue(Member.objects.filter(user=user).exists())
        self.assertEqual(len(mail.outbox), 1)
        message = mail.outbox[0]
        self.assertIn("nadia@example.com", message.body)
        self.assertIn("password the admin shared with you", message.body)
        self.assertNotIn(password, message.body)
        self.assertNotIn(password, message.alternatives[0][0])
        self.assertIn("nadia@example.com", message.alternatives[0][0])
        self.assertTrue(response.context["created"]["setup_url"])

    def test_resend_welcome_email_requires_member_management_capability(self):
        target_user = User.objects.create_user("target@example.com", password="a-long-test-password")
        target_member = Member.objects.create(user=target_user)
        member_user = User.objects.create_user("limited@example.com", password="a-long-test-password")
        Member.objects.create(user=member_user)
        self.client.force_login(member_user)

        response = self.client.post(f"/members/{target_member.pk}/resend-welcome/")

        self.assertEqual(response.status_code, 403)
        self.assertEqual(len(mail.outbox), 0)

    def test_resend_welcome_email_sends_to_member(self):
        target_user = User.objects.create_user("target@example.com", password="a-long-test-password")
        target_member = Member.objects.create(user=target_user)

        response = self.client.post(f"/members/{target_member.pk}/resend-welcome/")

        self.assertRedirects(response, "/members/")
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[0].to, ["target@example.com"])
        self.assertIn("target@example.com", mail.outbox[0].body)
