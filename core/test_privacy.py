from datetime import timedelta
from io import StringIO

from django.contrib.auth.models import User
from django.core.management import call_command
from django.test import Client, TestCase, override_settings
from django.utils import timezone

from .models import Event, GalleryItem, Guest, JoinApplication, Member, Message, Partner, PrivacyRequest, Project
from .privacy import PRIVACY_VERSION, TERMS_VERSION


class PrivacyTests(TestCase):
    def test_application_requires_both_choices_and_records_current_versions(self):
        data = {"first_name": "Applicant", "email": "apply@example.test", "motivation": "Learn"}
        page = self.client.get("/apply/")
        self.assertContains(page, 'name="terms_accepted"')
        self.assertContains(page, 'name="processing_consent"')
        self.assertEqual(self.client.post("/apply/", data | {"terms_accepted": "on"}).status_code, 200)
        self.assertFalse(JoinApplication.objects.exists())
        response = self.client.post("/apply/", data | {
            "terms_accepted": "on", "processing_consent": "on", "terms_version": "example",
        })
        self.assertRedirects(response, "/apply/?received=1")
        application = JoinApplication.objects.get()
        self.assertEqual(application.terms_version, TERMS_VERSION)
        self.assertEqual(application.privacy_version, PRIVACY_VERSION)
        self.assertIsNotNone(application.accepted_at)
        self.assertEqual(application.phone, "")

    def test_guest_requires_and_records_agreements(self):
        event = Event.objects.create(title="Open Event", date=timezone.now() + timedelta(days=2), registration_open=True)
        data = {"name": "Guest", "email": "guest@example.test", "event": event.pk, "processing_consent": "on"}
        response = self.client.post("/register/", data)
        self.assertContains(response, "Accept the Terms of Use")
        self.assertFalse(Guest.objects.exists())
        self.assertRedirects(self.client.post("/register/", data | {"terms_accepted": "on"}), "/register/?done=1")
        guest = Guest.objects.get()
        self.assertEqual((guest.terms_version, guest.privacy_version), (TERMS_VERSION, PRIVACY_VERSION))
        self.assertIsNotNone(guest.accepted_at)

    def test_public_member_name_requires_opt_in_and_can_be_withdrawn(self):
        user = User.objects.create_user("private-address@example.test", first_name="Selected Person")
        member = Member.objects.create(user=user)
        project = Project.objects.create(title="Sample project", status="completed", public=True)
        project.members.add(member)
        visitor = Client()
        for path in ("/team/", "/projects/showcase/"):
            self.assertNotContains(visitor.get(path), "Selected Person")
        self.client.force_login(user)
        self.client.post("/settings/", {"first_name": "Selected Person", "public_profile": "on"})
        member.refresh_from_db()
        self.assertIsNotNone(member.public_profile_consent_at)
        for path in ("/team/", "/projects/showcase/"):
            self.assertContains(visitor.get(path), "Selected Person")
            self.assertNotContains(visitor.get(path), user.username)
        self.client.post("/settings/", {"first_name": "Selected Person"})
        for path in ("/team/", "/projects/showcase/"):
            self.assertNotContains(visitor.get(path), "Selected Person")

    def test_roster_distinguishes_admin_visibility_from_member_opt_in(self):
        manager = User.objects.create_user("roster-manager")
        Member.objects.create(user=manager, can_manage_members=True)
        user = User.objects.create_user("team-member", first_name="Team Member")
        member = Member.objects.create(user=user, public_team_visible=False)
        visitor = Client()
        self.client.force_login(manager)
        visibility = {"action": "team_visibility", "member_id": member.pk}

        self.assertContains(self.client.get("/members/"), "Hidden by an administrator")
        response = self.client.post("/members/", visibility | {"public_team_visible": "on"}, follow=True)
        self.assertContains(response, "Visibility saved. The member can opt in from Settings.")
        self.assertContains(response, "Awaiting member opt-in")
        self.assertNotContains(response, "Listed publicly")
        member.refresh_from_db()
        self.assertTrue(member.public_team_visible)
        self.assertIsNone(member.public_profile_consent_at)
        self.assertNotContains(visitor.get("/team/"), "Team Member")

        member_client = Client()
        member_client.force_login(user)
        self.assertRedirects(member_client.post("/settings/", {
            "first_name": "Team Member", "public_profile": "on",
        }), "/settings/")
        self.assertContains(self.client.get("/members/"), "Listed publicly")
        self.assertContains(visitor.get("/team/"), "Team Member")

        self.assertRedirects(self.client.post("/members/", visibility), "/members/")
        self.assertContains(self.client.get("/members/"), "Hidden by an administrator")
        self.assertNotContains(visitor.get("/team/"), "Team Member")
        member.refresh_from_db()
        self.assertIsNotNone(member.public_profile_consent_at)

    def test_public_partner_logo_requires_a_permission_record(self):
        partner = Partner.objects.create(name="Partner name", logo_url="https://example.test/logo.png")
        self.assertNotContains(self.client.get("/partners/"), partner.logo_url)
        Partner.objects.filter(pk=partner.pk).update(logo_permission="Permission record")
        self.assertContains(self.client.get("/partners/"), partner.logo_url)

    def test_published_gallery_records_are_no_longer_accessible_on_the_public_site(self):
        GalleryItem.objects.create(
            title="Photo",
            media_url="https://example.test/photo.jpg",
            published=True,
            publication_permission="Permission record",
        )
        self.assertNotContains(self.client.get("/"), 'href="/gallery/"')
        self.assertEqual(self.client.get("/gallery/").status_code, 404)

    def test_privacy_requests_use_the_private_admin_queue(self):
        data = {"kind": "access", "email": "request@example.test", "details": "My application data."}
        self.client.post("/privacy/request/", data)
        self.assertFalse(PrivacyRequest.objects.exists())
        response = self.client.post("/privacy/request/", data | {
            "processing_consent": "on", "status": "closed",
        })
        self.assertRedirects(response, "/privacy/request/?received=1")
        entry = PrivacyRequest.objects.get()
        self.assertEqual(entry.status, PrivacyRequest.Status.OPEN)
        self.assertEqual(entry.privacy_version, PRIVACY_VERSION)
        self.assertNotContains(self.client.get("/privacy/request/"), data["details"])
        self.assertEqual(self.client.get("/admin/core/privacyrequest/").status_code, 302)

    @override_settings(ORIONEX_RETENTION={"applications": "7", "messages": "7"})
    def test_retention_is_dry_run_by_default_and_excludes_unreviewed_applications(self):
        old = timezone.now() - timedelta(days=10)
        rejected = JoinApplication.objects.create(first_name="Test", status="rejected", reviewed_at=old)
        legacy = JoinApplication.objects.create(first_name="Legacy", status="rejected")
        current = JoinApplication.objects.create(first_name="Current", status="accepted", reviewed_at=old)
        sender = User.objects.create_user("sender@example.test")
        recipient = User.objects.create_user("receiver@example.test")
        message = Message.objects.create(sender=sender, recipient=recipient, body="Retained until explicit purge")
        Message.objects.filter(pk=message.pk).update(created_at=old)
        out = StringIO()
        call_command("purge_expired_records", stdout=out)
        self.assertIn("applications: 1 record(s) eligible", out.getvalue())
        self.assertTrue(Message.objects.filter(pk=message.pk).exists())
        call_command("purge_expired_records", apply=True, stdout=out)
        self.assertEqual(set(JoinApplication.objects.values_list("pk", flat=True)), {legacy.pk, current.pk})
        self.assertFalse(JoinApplication.objects.filter(pk=rejected.pk).exists())
        self.assertFalse(Message.objects.filter(pk=message.pk).exists())

    def test_policy_pages_and_footer_exclude_visitor_analytics(self):
        home = self.client.get("/")
        for path in ("/privacy/", "/terms/", "/privacy/request/"):
            self.assertContains(home, f'href="{path}"')
            self.assertEqual(self.client.get(path).status_code, 200)
        self.assertNotContains(home, "/_vercel/insights/")
