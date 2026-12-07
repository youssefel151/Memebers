from datetime import timedelta

from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from .models import Announcement, Event, Member, Message, Notification, Project, Task


class MissionControlTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user("mission-member", first_name="Amal")
        self.member = Member.objects.create(user=self.user)
        self.other_user = User.objects.create_user("mission-neighbor")
        self.client.force_login(self.user)

    def test_dashboard_requires_login(self):
        self.client.logout()
        self.assertRedirects(self.client.get("/home/"), "/login/?next=/home/")

    def test_dashboard_uses_member_totals_and_published_updates(self):
        now = timezone.now()
        Event.objects.create(title="Past mission", date=now - timedelta(days=1))
        event = Event.objects.create(title="Launch briefing", date=now + timedelta(days=1))
        Event.objects.create(title="Orbital workshop", date=now + timedelta(days=2))
        project = Project.objects.create(title="Telemetry project", leader=self.member, status="active")
        project.members.add(self.member)
        task = Task.objects.create(title="Prepare the antenna", project=project)
        task.assignees.add(self.member)
        done = Task.objects.create(title="Archive the checklist", project=project, status="done")
        done.assignees.add(self.member)
        Message.objects.create(sender=self.other_user, recipient=self.user, body="Private message")
        Message.objects.create(sender=self.user, recipient=self.other_user, body="Another mailbox")
        Notification.objects.create(recipient=self.user, title="My notification")
        Notification.objects.create(recipient=self.other_user, title="Another member's notification")
        Announcement.objects.create(title="Community bulletin", message="Workshop materials are ready.")
        Announcement.objects.create(title="Unpublished bulletin", message="Pending review.", published=False)

        response = self.client.get("/home/")
        self.assertContains(response, "Welcome back, Amal.")
        self.assertContains(response, f'data-mc-deadline="{timezone.localtime(event.date).isoformat()}"')
        self.assertEqual(response.context["next_event"], event)
        self.assertEqual(list(response.context["other_events"])[0].title, "Orbital workshop")
        self.assertEqual(response.context["upcoming_event_count"], 2)
        self.assertEqual(response.context["open_task_count"], 1)
        self.assertEqual(response.context["active_project_count"], 1)
        self.assertEqual(response.context["my_projects"][0].task_total, 2)
        self.assertEqual(response.context["unread"], 1)
        self.assertEqual(response.context["notification_unread"], 1)
        self.assertContains(response, "Community bulletin")
        for private_content in ("Unpublished bulletin", "Private message", "Another mailbox", "Another member's notification"):
            self.assertNotContains(response, private_content)
        for href in (
            reverse("event_detail", args=[event.pk]),
            reverse("project_detail", args=[project.pk]),
            reverse("tasks"), reverse("projects"), reverse("activity_list"), reverse("calendar"),
            reverse("resources"), reverse("notifications"), reverse("privacy_policy"),
            reverse("terms_of_use"), reverse("privacy_request"), "/messages/", "/profile/", "/directory/",
        ):
            self.assertContains(response, f'href="{href}"')
            self.assertEqual(self.client.get(href).status_code, 200)

    def test_empty_states_and_limited_management_role(self):
        response = self.client.get("/home/")
        for empty_text in (
            "No upcoming events just yet.", "No open tasks assigned to you.",
            "You’re not on a project yet.", "No announcements yet. Check back soon.",
        ):
            self.assertContains(response, empty_text)
        self.assertNotContains(response, "data-mc-deadline")
        self.assertNotContains(response, 'href="/scan/"')
        self.assertEqual(self.client.get("/manage/").status_code, 403)

        self.member.can_scan = True
        self.member.save(update_fields=["can_scan"])
        response = self.client.get("/home/")
        self.assertContains(response, "Manage Orionex")
        self.assertContains(response, 'href="/scan/"')
        self.assertNotContains(response, 'href="/budget/"')
        self.assertEqual(self.client.get("/scan/").status_code, 200)
        self.assertEqual(self.client.get("/manage/").status_code, 200)

    def test_administrator_dashboard_shortcuts_are_reachable(self):
        self.user.is_superuser = True
        self.user.save(update_fields=["is_superuser"])
        response = self.client.get("/home/")
        for name in (
            "manage_home", "events", "analytics", "budget_tracker", "feedback_report",
            "guests", "announcements", "members", "applications", "responsibilities",
        ):
            href = reverse(name)
            self.assertContains(response, f'href="{href}"')
            self.assertEqual(self.client.get(href).status_code, 200)

    def test_restricted_sections_and_assignment_without_project_membership(self):
        project = Project.objects.create(title="Separate project")
        task = Task.objects.create(title="Assignment only", project=project)
        task.assignees.add(self.member)
        project_url = reverse("project_detail", args=[project.pk])
        response = self.client.get("/home/")
        self.assertContains(response, "Assignment only")
        self.assertNotContains(response, f'href="{project_url}"')
        self.assertEqual(self.client.get(project_url).status_code, 403)

        Event.objects.create(title="Restricted activity", date=timezone.now() + timedelta(days=1))
        disabled = ("can_access_events", "can_access_projects", "can_access_messages", "can_access_directory",
                    "can_access_calendar", "can_access_resources", "can_access_notifications")
        for capability in disabled:
            setattr(self.member, capability, False)
        self.member.save(update_fields=disabled)
        response = self.client.get("/home/")
        self.assertContains(response, "View my profile")
        self.assertNotContains(response, "Assignment only")
        self.assertNotContains(response, "Restricted activity")
        for href in ("/activities/", "/projects/", "/tasks/", "/messages/", "/directory/",
                     "/calendar/", "/resources/", "/notifications/", "/manage/"):
            self.assertNotContains(response, f'href="{href}"')
            self.assertEqual(self.client.get(href).status_code, 403)

