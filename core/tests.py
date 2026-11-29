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
from .forms import EventForm, MemberPermissionsForm, ProjectForm, ResponsibilityForm, TaskForm
from .models import Attendance, Event, EventRegistration, Guest, JoinApplication, Member, Notification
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


@override_settings(EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend", SITE_URL="https://orionex.example")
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
        self.assertIsNotNone(self.application.member_id)
        linked_member = Member.objects.get(pk=self.application.member_id)
        self.assertTrue(linked_member.user.is_active)
        self.assertEqual(linked_member.user.username, "amine@example.com")
        self.assertEqual(linked_member.user.email, "amine@example.com")
        self.assertEqual(linked_member.user.first_name, "Amine")
        self.assertEqual(len(mail.outbox), 1)
        message = mail.outbox[0]
        self.assertEqual(message.subject, "Welcome to Orionex!")
        self.assertEqual(message.to, ["amine@example.com"])
        self.assertIn("Hello Amine", message.body)
        self.assertIn("set up your member account", message.body)
        self.assertIn("https://orionex.example", message.body)
        self.assertNotIn("/password/reset/", message.body)
        self.assertNotIn("/password/reset/", message.alternatives[0][0])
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

    def test_accepting_twice_creates_only_one_user_member_and_email(self):
        self.update_status("accepted")
        self.update_status("accepted")

        self.application.refresh_from_db()
        self.assertEqual(User.objects.filter(username="amine@example.com").count(), 1)
        self.assertEqual(Member.objects.filter(user__username="amine@example.com").count(), 1)
        self.assertIsNotNone(self.application.member_id)
        self.assertEqual(len(mail.outbox), 1)

    def test_existing_user_and_member_are_reused(self):
        existing_user = User.objects.create_user(
            "amine@example.com", email="amine@example.com", password="a-long-test-password"
        )
        existing_member = Member.objects.create(user=existing_user, phone="Keep this phone")

        self.update_status("accepted")

        self.application.refresh_from_db()
        self.assertEqual(self.application.member_id, existing_member.pk)
        self.assertEqual(User.objects.filter(username="amine@example.com").count(), 1)
        self.assertEqual(existing_member.phone, "Keep this phone")

    def test_member_stays_on_roster_after_application_is_rejected_or_pending(self):
        self.update_status("accepted")
        self.application.refresh_from_db()
        member_id = self.application.member_id

        rejected = self.update_status("rejected", follow=True)
        self.assertTrue(Member.objects.filter(pk=member_id, user__is_active=True).exists())
        self.assertTrue(any("remains on the roster" in str(message) for message in rejected.context["messages"]))
        self.update_status("pending")
        self.assertTrue(Member.objects.filter(pk=member_id, user__is_active=True).exists())

    @patch("core.views.EmailMultiAlternatives.send", side_effect=OSError("SMTP unavailable"))
    def test_email_failure_keeps_status_and_shows_admin_message(self, _send):
        response = self.update_status("accepted", follow=True)

        self.application.refresh_from_db()
        self.assertEqual(self.application.status, "accepted")
        self.assertTrue(Member.objects.filter(user__username="amine@example.com", user__is_active=True).exists())
        self.assertTrue(any(
            str(message) == "The member was added to the roster, but the acceptance email could not be sent."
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
        target_member.refresh_from_db()
        self.assertIsNotNone(target_member.password_email_sent_at)
        self.assertContains(self.client.get("/members/"), "Send password setup email")
        self.client.post(f"/members/{target_member.pk}/resend-welcome/")

        self.assertRedirects(response, "/members/")
        self.assertEqual(len(mail.outbox), 2)
        self.assertEqual(mail.outbox[0].to, ["target@example.com"])
        self.assertIn("target@example.com", mail.outbox[0].body)
        self.assertIn("/login/", mail.outbox[0].body)
        self.assertIn("/password/reset/", mail.outbox[0].body)
        self.assertEqual(mail.outbox[0].alternatives[0][1], "text/html")

    @patch("core.views.EmailMultiAlternatives.send", side_effect=OSError("SMTP unavailable"))
    def test_failed_roster_setup_email_keeps_a_copyable_link(self, _send):
        target_user = User.objects.create_user("target@example.com", password="a-long-test-password")
        target_member = Member.objects.create(user=target_user)

        response = self.client.post(f"/members/{target_member.pk}/resend-welcome/", follow=True)

        target_member.refresh_from_db()
        self.assertIsNone(target_member.password_email_sent_at)
        self.assertContains(response, "Copy link")
        self.assertContains(response, "/password/reset/")


@override_settings(
    EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend",
    SITE_URL="https://orionex.example",
)
class AssignedApplicationReviewTests(TestCase):
    def setUp(self):
        self.admin = User.objects.create_user("application-manager@example.com", password="a-long-test-password")
        Member.objects.create(user=self.admin, can_manage_applications=True)
        self.client.force_login(self.admin)
        self.application = JoinApplication.objects.create(
            first_name="Meryem", last_name="Applicant", email="meryem@example.com",
            phone="0612345678", department="Design", motivation="I want to help.",
        )

    def reviewer(self, username, *, active=True, can_review=True):
        user = User.objects.create_user(username, password="a-long-test-password", is_active=active)
        member = Member.objects.create(user=user, can_review_assigned_applications=can_review)
        return user, member

    def test_assignment_dropdown_is_limited_to_active_reviewers_and_notifies_assignee(self):
        reviewer_user, reviewer_member = self.reviewer("reviewer@example.com")
        self.reviewer("inactive-reviewer@example.com", active=False)
        self.reviewer("unqualified@example.com", can_review=False)

        page = self.client.get("/applications/")
        self.assertNotContains(page, "application-assignment-form")
        self.assertNotContains(page, "reviewer@example.com")
        self.assertNotContains(page, "inactive-reviewer@example.com")
        self.assertNotContains(page, "unqualified@example.com")
        self.assertIn("can_review_assigned_applications", MemberPermissionsForm().fields)

        response = self.client.post("/applications/", {
            "action": "assign", "application_id": self.application.pk,
            "assigned_to": reviewer_member.pk,
        })

        self.assertRedirects(response, "/applications/")
        self.application.refresh_from_db()
        self.assertEqual(self.application.assigned_to_id, reviewer_member.pk)
        notification = Notification.objects.get(recipient=reviewer_user)
        self.assertEqual(notification.url, "/applications/")
        self.assertEqual(len(mail.outbox), 0)

    def test_reviewer_only_sees_assigned_applications_and_gets_403_for_restricted_actions(self):
        reviewer_user, reviewer_member = self.reviewer("assigned-reviewer@example.com")
        _, other_member = self.reviewer("another-reviewer@example.com")
        self.application.assigned_to = reviewer_member
        self.application.save(update_fields=["assigned_to"])
        other_application = JoinApplication.objects.create(
            first_name="Hidden", last_name="Person", email="hidden@example.com",
            motivation="Assigned elsewhere.", assigned_to=other_member,
        )
        unassigned = JoinApplication.objects.create(
            first_name="Unassigned", email="unassigned@example.com", motivation="Not assigned.",
        )
        self.client.force_login(reviewer_user)

        page = self.client.get("/applications/")
        self.assertContains(page, "Meryem")
        self.assertNotContains(page, "Hidden")
        self.assertNotContains(page, "unassigned@example.com")
        self.assertNotContains(page, "Download applicants")
        self.assertNotContains(page, "Remove application")
        manage_page = self.client.get("/manage/")
        self.assertContains(manage_page, "1 pending")
        self.assertContains(manage_page, "Join applications")

        other_status = self.client.post("/applications/", {
            "application_id": other_application.pk, "action": "status", "status": "accepted",
        })
        assign = self.client.post("/applications/", {
            "application_id": self.application.pk, "action": "assign", "assigned_to": "",
        })
        delete = self.client.post("/applications/", {
            "application_id": self.application.pk, "action": "delete",
        })
        export = self.client.get("/applications/export.xlsx")
        unassigned_status = self.client.post("/applications/", {
            "application_id": unassigned.pk, "action": "status", "status": "rejected",
        })

        self.assertEqual(other_status.status_code, 403)
        self.assertEqual(assign.status_code, 403)
        self.assertEqual(delete.status_code, 403)
        self.assertEqual(export.status_code, 403)
        self.assertEqual(unassigned_status.status_code, 403)

    def test_reviewer_can_accept_or_reject_assigned_applications(self):
        reviewer_user, reviewer_member = self.reviewer("reviewer@example.com")
        self.application.assigned_to = reviewer_member
        self.application.save(update_fields=["assigned_to"])
        self.client.force_login(reviewer_user)

        accepted = self.client.post("/applications/", {
            "application_id": self.application.pk, "action": "status", "status": "accepted",
        })
        self.application.refresh_from_db()
        self.assertRedirects(accepted, "/applications/")
        self.assertEqual(self.application.status, "accepted")
        self.assertIsNotNone(self.application.member_id)
        self.assertEqual(len(mail.outbox), 1)

        rejected_application = JoinApplication.objects.create(
            first_name="Another", email="another@example.com", motivation="Another request.", assigned_to=reviewer_member,
        )
        rejected = self.client.post("/applications/", {
            "application_id": rejected_application.pk, "action": "status", "status": "rejected",
        })
        rejected_application.refresh_from_db()
        self.assertRedirects(rejected, "/applications/")
        self.assertEqual(rejected_application.status, "rejected")

    def test_manager_can_export_applications(self):
        response = self.client.get("/applications/export.xlsx")
        self.assertEqual(response.status_code, 200)
        self.assertIn("spreadsheetml", response["Content-Type"])


@override_settings(EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend")
class MemberAccessToggleTests(TestCase):
    def setUp(self):
        self.admin = User.objects.create_user("manager@example.com", password="a-long-test-password")
        Member.objects.create(
            user=self.admin,
            can_manage_members=True,
            can_scan=True,
            can_access_directory=True,
        )
        self.target_user = User.objects.create_user(
            "target-member@example.com", email="target-member@example.com", password="a-long-test-password",
            first_name="Target",
        )
        self.target = Member.objects.create(user=self.target_user, public_team_visible=True, directory_visible=True)
        self.client.force_login(self.admin)

    def toggle(self, member=None):
        return self.client.post(f"/members/{(member or self.target).pk}/toggle-access/")

    def test_toggle_requires_capability_and_post(self):
        self.assertEqual(self.client.get(f"/members/{self.target.pk}/toggle-access/").status_code, 405)
        self.assertTrue(self.target_user.is_active)

        limited_user = User.objects.create_user("limited-access@example.com", password="a-long-test-password")
        Member.objects.create(user=limited_user)
        self.client.force_login(limited_user)
        self.assertEqual(self.toggle().status_code, 403)
        self.target_user.refresh_from_db()
        self.assertTrue(self.target_user.is_active)

    def test_admin_cannot_disable_their_own_account(self):
        response = self.toggle(Member.objects.get(user=self.admin))
        self.admin.refresh_from_db()
        self.assertTrue(self.admin.is_active)
        self.assertTrue(any("cannot disable your own account" in str(message).lower() for message in response.wsgi_request._messages))

    def test_manager_can_disable_member_and_roster_filters_with_counts(self):
        response = self.toggle()
        self.assertEqual(response.status_code, 302)
        self.target_user.refresh_from_db()
        self.assertFalse(self.target_user.is_active)

        roster = self.client.get("/members/?status=disabled")
        self.assertContains(roster, "Disabled")
        self.assertContains(roster, "2 total")
        self.assertContains(roster, "1 active")
        self.assertContains(roster, "1 disabled")
        self.assertContains(roster, "target-member@example.com")

    def test_disabled_members_are_not_assignable(self):
        self.target_user.is_active = False
        self.target_user.save(update_fields=["is_active"])

        self.assertFalse(ProjectForm().fields["leader"].queryset.filter(pk=self.target.pk).exists())
        self.assertFalse(ProjectForm().fields["members"].queryset.filter(pk=self.target.pk).exists())
        self.assertFalse(TaskForm().fields["assignees"].queryset.filter(pk=self.target.pk).exists())
        self.assertFalse(ResponsibilityForm().fields["members"].queryset.filter(pk=self.target.pk).exists())

    def test_superuser_protection_and_last_active_superuser(self):
        superuser = User.objects.create_superuser("root@example.com", "root@example.com", "a-long-test-password")
        superuser_member = Member.objects.create(user=superuser)

        blocked = self.toggle(superuser_member)
        self.assertTrue(any("only a superuser" in str(message).lower() for message in blocked.wsgi_request._messages))
        root_admin = User.objects.create_superuser("root2@example.com", "root2@example.com", "a-long-test-password")
        root_member = Member.objects.create(user=root_admin)
        self.client.force_login(root_admin)
        last_superuser = self.toggle(superuser_member)
        superuser.refresh_from_db()
        root_admin.refresh_from_db()
        self.assertFalse(superuser.is_active)
        self.assertTrue(root_admin.is_active)
        self.assertTrue(any("access disabled" in str(message).lower() for message in last_superuser.wsgi_request._messages))
        self_superuser = self.toggle(root_member)
        root_admin.refresh_from_db()
        self.assertTrue(root_admin.is_active)
        self.assertTrue(any("cannot disable your own account" in str(message).lower() for message in self_superuser.wsgi_request._messages))

    def test_disabled_user_login_message_only_follows_correct_password(self):
        self.client.logout()
        self.target_user.is_active = False
        self.target_user.save(update_fields=["is_active"])

        correct = self.client.post("/login/", {"username": self.target_user.username, "password": "a-long-test-password"})
        self.assertContains(correct, "Your account is disabled. Please contact the Orionex team.")
        self.assertNotIn("_auth_user_id", self.client.session)

        self.client.cookies["orionex-language"] = "fr"
        french = self.client.post("/login/", {"username": self.target_user.username, "password": "wrong-password"})
        self.assertNotContains(french, "Votre compte est désactivé. Veuillez contacter l'équipe Orionex.")
        self.assertNotContains(french, "Your account is disabled. Please contact the Orionex team.")

        french_correct = self.client.post("/login/", {"username": self.target_user.username, "password": "a-long-test-password"})
        self.assertIn(
            "Votre compte est désactivé. Veuillez contacter l'équipe Orionex.",
            str(french_correct.context["form"].non_field_errors()[0]),
        )

    def test_existing_session_is_logged_out_after_account_is_disabled(self):
        self.client.force_login(self.target_user)
        User.objects.filter(pk=self.target_user.pk).update(is_active=False)

        response = self.client.get("/profile/")

        self.assertEqual(response.status_code, 302)
        self.assertIn("/login/", response.url)
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_disabled_members_are_hidden_from_team_and_directory(self):
        self.target_user.is_active = False
        self.target_user.save(update_fields=["is_active"])
        active = User.objects.create_user("active-public@example.com", password="a-long-test-password", first_name="Visible")
        Member.objects.create(user=active, public_team_visible=True, directory_visible=True)

        team_response = self.client.get("/team/")
        directory_response = self.client.get("/directory/")

        self.assertNotContains(team_response, "Target")
        self.assertContains(team_response, "Visible")
        self.assertNotContains(directory_response, "Target")
        self.assertContains(directory_response, "Visible")

    def test_disabled_member_qr_is_refused_without_attendance(self):
        self.target_user.is_active = False
        self.target_user.save(update_fields=["is_active"])
        event = Event.objects.create(title="Check-in", date=timezone.now() + timedelta(days=1))

        response = self.client.post(
            "/scan/mark/",
            data=json.dumps({"token": str(self.target.qr_token), "event": event.pk}),
            content_type="application/json",
        )

        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json()["message"], "This member account is disabled")
        self.assertFalse(Attendance.objects.filter(member=self.target, event=event).exists())

    def test_reenable_restores_login_and_disabled_password_reset_is_silent(self):
        self.target_user.is_active = False
        self.target_user.save(update_fields=["is_active"])
        response = self.toggle()
        self.target_user.refresh_from_db()
        self.assertTrue(self.target_user.is_active)
        self.client.logout()
        login_response = self.client.post("/login/", {"username": self.target_user.username, "password": "a-long-test-password"})
        self.assertEqual(login_response.status_code, 302)

        self.client.logout()
        self.target_user.is_active = False
        self.target_user.save(update_fields=["is_active"])
        reset_response = self.client.post("/password/reset/", {"email": self.target_user.email})
        self.assertEqual(reset_response.status_code, 302)
        self.assertEqual(len(mail.outbox), 0)
