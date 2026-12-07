from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from uuid import uuid4

from django.contrib.auth import get_user_model
from django.db import close_old_connections, connections
from django.test import Client, TestCase, TransactionTestCase, override_settings, skipUnlessDBFeature
from django.urls import reverse
from django.utils import timezone

from core.models import Member

from .models import AnswerStatus, ModerationStatus, QAQuestion, QASession, QASessionAssignment, SessionRole, SessionStatus
from .services import SelectionConflict, moderate_question, submit_question


@override_settings(ORIONEX_LIVE_ENABLED=True)
class DashboardTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        users = get_user_model().objects
        cls.admin = users.create(username="qa-admin", is_superuser=True)
        cls.lead = users.create(username="qa-lead")
        cls.moderator = users.create(username="qa-moderator", first_name="Karim", last_name="Haddad")
        cls.outsider = users.create(username="unassigned", is_staff=True)
        cls.lead_member = Member.objects.create(user=cls.lead, can_manage_events=True)
        cls.moderator_member = Member.objects.create(user=cls.moderator)
        cls.outsider_member = Member.objects.create(user=cls.outsider)
        cls.session = QASession.objects.create(title="AGORA Panel", event_name="AGORA", status=SessionStatus.OPEN)
        cls.other = QASession.objects.create(title="Private second panel", event_name="ORIONEX", status=SessionStatus.OPEN)
        QASessionAssignment.objects.create(session=cls.session, member=cls.lead_member, role=SessionRole.LEAD)
        QASessionAssignment.objects.create(session=cls.session, member=cls.moderator_member, role=SessionRole.MODERATOR)

    def setUp(self):
        self.workspace = reverse("live_qa:workspace", args=[self.session.pk])
        self.inbox = reverse("live_qa:session_detail", args=[self.session.pk])
        self.feed = reverse("live_qa:feed_data", args=[self.session.public_id])

    def question(self, content, *, session=None):
        session = session or self.session
        key = uuid4()
        submit_question(session.public_id, submission_key=key, content=content)
        return session.questions.get(submission_key=key)

    def action(self, question, action, *, revision=None, session=None):
        session = session or self.session
        path = reverse("live_qa:question_action", args=[session.pk, question.pk])
        return self.client.post(path, {
            "action": action,
            "expected_moderation_status": question.moderation_status,
            "expected_answer_status": question.answer_status,
            "expected_revision": question.revision if revision is None else revision,
        })

    def transition(self, question, action):
        response = self.action(question, action)
        self.assertEqual(response.status_code, 200, response.content)
        question.refresh_from_db()
        return response

    def test_session_isolation_covers_workspace_staff_api_and_member_search(self):
        foreign = self.question("Question from another session", session=self.other)
        for url in (self.workspace, self.inbox, reverse("live_qa:member_search", args=[self.session.pk])):
            self.assertEqual(self.client.get(url).status_code, 401)
        self.client.force_login(self.outsider)
        self.assertEqual(self.client.get(self.workspace).status_code, 404)
        self.assertEqual(self.client.get(self.inbox).status_code, 404)
        self.client.force_login(self.moderator)
        workspace = self.client.get(self.workspace)
        self.assertContains(workspace, "Question inbox")
        self.assertNotContains(workspace, "data-member-search")
        self.assertNotContains(workspace, reverse("live_qa:dashboard_delete", args=[self.session.pk]))
        self.assertEqual(self.client.get(reverse("live_qa:workspace", args=[self.other.pk])).status_code, 404)
        self.assertEqual(self.action(foreign, "publish").status_code, 404)
        self.assertEqual(self.action(foreign, "publish", session=self.other).status_code, 404)
        self.assertEqual(self.client.get(reverse("live_qa:dashboard_edit", args=[self.session.pk])).status_code, 403)
        self.assertEqual(self.client.get(reverse("live_qa:member_search", args=[self.session.pk])).status_code, 403)
        self.assertEqual(self.client.get(reverse("live_qa:dashboard_create")).status_code, 403)

    def test_dashboard_creates_and_edits_settings_with_conflict_protection(self):
        self.client.force_login(self.lead)
        create = reverse("live_qa:dashboard_create")
        self.assertContains(self.client.get(create), "Create session")
        response = self.client.post(create, {"title": "New session", "event_name": "New event"})
        self.assertEqual(response.status_code, 303)
        session = QASession.objects.get(title="New session")
        self.assertEqual(response["Location"], reverse("live_qa:workspace", args=[session.pk]))
        self.assertTrue(session.requires_moderation)
        edit = reverse("live_qa:dashboard_edit", args=[session.pk])
        payload = {"title": "Updated", "event_name": "New event", "requires_moderation": "false", "expected_revision": 0}
        self.assertEqual(self.client.post(edit, payload).status_code, 303)
        self.assertContains(self.client.post(edit, payload), "Another manager changed", status_code=409)
        session.refresh_from_db()
        self.assertEqual(session.title, "Updated")
        self.assertFalse(session.requires_moderation)

    def test_session_publication_setting_controls_new_questions(self):
        self.client.force_login(self.admin)
        url = reverse("live_qa:dashboard_edit", args=[self.session.pk])
        settings_page = self.client.get(url)
        self.assertContains(settings_page, "Question publication")
        self.assertContains(settings_page, "Approve each question first")
        self.assertContains(settings_page, "Publish automatically")
        self.assertIn("requires_moderation", [field.name for field in settings_page.context["basic_fields"]])
        pending = self.question("Still waiting for approval")

        fields = {"title": self.session.title, "event_name": self.session.event_name}
        self.assertEqual(self.client.post(url, {
            **fields, "requires_moderation": "false", "expected_revision": 0,
        }).status_code, 303)
        immediate = self.question("Published immediately")
        self.assertEqual(immediate.moderation_status, ModerationStatus.PUBLISHED)
        pending.refresh_from_db()
        self.assertEqual(pending.moderation_status, ModerationStatus.PENDING)
        self.assertContains(self.client.get(self.feed), immediate.content)
        self.assertNotContains(self.client.get(self.feed), pending.content)

        self.assertEqual(self.client.post(url, {
            **fields, "requires_moderation": "true", "expected_revision": 1,
        }).status_code, 303)
        self.assertEqual(self.question("Needs review again").moderation_status, ModerationStatus.PENDING)

    def test_only_superuser_can_delete_sessions_and_post_requires_csrf(self):
        draft = QASession.objects.create(title="Test draft", event_name="AGORA")
        delete = reverse("live_qa:dashboard_delete", args=[draft.pk])
        self.assertEqual(self.client.post(delete).status_code, 401)
        for user in (self.outsider, self.lead, self.moderator):
            with self.subTest(user=user):
                self.client.force_login(user)
                self.assertEqual(self.client.get(delete).status_code, 403)
                self.assertEqual(self.client.post(delete).status_code, 403)

        csrf_client = Client(enforce_csrf_checks=True)
        csrf_client.force_login(self.admin)
        response = csrf_client.get(delete)
        self.assertContains(response, "permanently deletes")
        self.assertTrue(QASession.objects.filter(pk=draft.pk).exists())
        self.assertEqual(csrf_client.post(delete).status_code, 403)
        response = csrf_client.post(delete, headers={"X-CSRFToken": response.cookies["csrftoken"].value})
        self.assertRedirects(response, reverse("live_qa:dashboard"), status_code=303)
        self.assertFalse(QASession.objects.filter(pk=draft.pk).exists())

    def test_delete_requires_closed_hidden_session_and_removes_only_its_data(self):
        self.client.force_login(self.admin)
        question = self.question("Clean up this test question")
        other_question = self.question("Keep this question", session=self.other)
        self.transition(question, "publish")
        delete = reverse("live_qa:dashboard_delete", args=[self.session.pk])
        self.assertContains(self.client.get(self.workspace), delete)
        self.assertEqual(self.client.post(delete).status_code, 409)
        self.session.status = SessionStatus.CLOSED
        self.session.save(update_fields=["status"])
        self.assertEqual(self.client.post(delete).status_code, 409)
        self.assertTrue(self.session.audit_entries.exists())
        self.session.public_questions_visible = False
        self.session.save(update_fields=["public_questions_visible"])
        self.assertRedirects(self.client.post(delete), reverse("live_qa:dashboard"), status_code=303)
        self.assertFalse(QASession.objects.filter(pk=self.session.pk).exists())
        self.assertFalse(QAQuestion.objects.filter(pk=question.pk).exists())
        self.assertFalse(self.session.assignments.exists())
        self.assertFalse(self.session.audit_entries.exists())
        self.assertTrue(QAQuestion.objects.filter(pk=other_question.pk).exists())
        self.assertEqual(self.client.get(self.feed).status_code, 404)
        self.assertEqual(self.client.post(delete).status_code, 404)

    def test_member_search_and_revocation_do_not_disclose_contacts(self):
        self.client.force_login(self.lead)
        search = reverse("live_qa:member_search", args=[self.session.pk])
        self.assertEqual(self.client.get(search, {"q": "Karim Haddad"}).json()["members"], [
            {"id": self.moderator_member.pk, "name": "Karim Haddad"},
        ])
        route = reverse("live_qa:assignment_change", args=[self.session.pk])
        self.assertEqual(self.client.post(route, {"member_id": self.outsider_member.pk, "role": "lead"}).status_code, 403)
        self.assertEqual(self.client.post(route, {"member_id": self.outsider_member.pk, "role": "moderator"}).status_code, 204)
        attendee = Client()
        attendee.force_login(self.outsider)
        original = attendee.get(self.inbox)
        self.assertEqual(original.status_code, 200)
        self.assertEqual(self.client.post(route, {"member_id": self.outsider_member.pk, "role": "revoke"}).status_code, 204)
        self.assertEqual(attendee.get(self.inbox, headers={"If-None-Match": original["ETag"]}).status_code, 404)

    def test_counts_and_conditionals_keep_private_arrivals_off_public_feed(self):
        self.client.force_login(self.moderator)
        before = self.client.get(self.inbox)
        original_feed = Client().get(self.feed)
        first = self.question("Approximate launch date?")
        private = self.client.get(self.inbox, headers={"If-None-Match": before["ETag"]})
        self.assertEqual(private.json()["counts"], {
            "total": 1, "pending": 1, "published": 0, "selected": 0, "answered": 0, "archived": 0,
        })
        self.assertEqual(self.client.get(self.inbox, headers={"If-None-Match": private["ETag"]}).status_code, 304)
        self.assertEqual(Client().get(self.feed, headers={"If-None-Match": original_feed["ETag"]}).status_code, 304)
        self.transition(first, "publish")
        self.transition(first, "select")
        self.assertEqual(self.client.get(self.inbox, {"status": "pending"}).json()["selected_question"]["id"], str(first.pk))
        self.assertEqual(Client().get(self.feed).json()["questions"][0]["answer_status"], AnswerStatus.SELECTED)
        self.transition(first, "answer")
        self.assertEqual(Client().get(self.feed).json()["counts"]["answered"], 1)
        self.transition(first, "archive")
        self.assertEqual(Client().get(self.feed).json()["questions"], [])
        self.transition(first, "restore")
        self.assertEqual(Client().get(self.feed).json()["questions"][0]["answer_status"], AnswerStatus.ANSWERED)

    def test_search_filters_sort_and_archive_restore_preserve_moderation(self):
        first = self.question("When does AGORA begin?")
        second = self.question("Where is the entrance?")
        self.client.force_login(self.moderator)
        self.transition(first, "archive")
        self.assertEqual(self.client.get(self.inbox, {"status": "archived"}).json()["questions"][0]["id"], str(first.pk))
        self.transition(first, "restore")
        self.assertEqual(first.moderation_status, ModerationStatus.PENDING)
        self.assertEqual(Client().get(self.feed).json()["questions"], [])
        self.assertEqual([row["id"] for row in self.client.get(self.inbox, {"sort": "oldest"}).json()["questions"]],
                         [str(first.pk), str(second.pk)])
        response = self.client.get(self.inbox, headers={"X-Orionex-Inbox-Search": "AGORA"})
        self.assertEqual([row["id"] for row in response.json()["questions"]], [str(first.pk)])
        self.transition(second, "reject")
        self.assertEqual(self.action(second, "restore").status_code, 409)

    def test_single_selection_and_stale_revision_with_same_status_are_enforced(self):
        first = self.question("Question one")
        second = self.question("Question two")
        self.client.force_login(self.moderator)
        self.transition(first, "publish")
        self.transition(second, "publish")
        self.transition(first, "select")
        old_revision = first.revision
        denial = self.action(second, "select")
        self.assertEqual(denial.status_code, 409)
        self.assertEqual(denial.json()["code"], "selection_conflict")
        self.transition(first, "unselect")
        self.transition(first, "select")
        self.assertEqual(self.action(first, "answer", revision=old_revision).status_code, 409)
        self.transition(first, "archive")
        self.transition(second, "select")
        self.transition(first, "restore")
        self.assertEqual(first.answer_status, AnswerStatus.UNANSWERED)
        self.assertIsNone(first.selected_at)
        self.assertEqual(self.client.get(self.inbox).json()["selected_question"]["id"], str(second.pk))

    def test_dashboard_actions_require_csrf(self):
        question = self.question("Review this")
        client = Client(enforce_csrf_checks=True)
        client.force_login(self.moderator)
        route = reverse("live_qa:question_action", args=[self.session.pk, question.pk])
        payload = {"action": "publish", "expected_moderation_status": "pending",
                   "expected_answer_status": "unanswered", "expected_revision": 0}
        self.assertEqual(client.post(route, payload).status_code, 403)
        response = client.get(self.inbox)
        self.assertEqual(client.post(route, payload, headers={"X-CSRFToken": response.json()["csrf_token"]}).status_code, 200)


class ConcurrentModerationTests(TransactionTestCase):
    @skipUnlessDBFeature("has_select_for_update")
    def test_two_moderators_cannot_select_two_questions_at_the_same_time(self):
        users = get_user_model().objects
        event = QASession.objects.create(title="Forum", event_name="AGORA")
        ids = []
        for index in range(2):
            actor = users.create(username=f"moderator-{index}")
            QASessionAssignment.objects.create(session=event, member=Member.objects.create(user=actor), role="moderator")
            question = QAQuestion.objects.create(session=event, submission_key=uuid4(), content=f"Question {index}",
                                                 moderation_status=ModerationStatus.PUBLISHED, published_at=timezone.now())
            ids.append((actor.pk, question.pk))
        start = Barrier(2, timeout=10)

        def select(actor_id, question_id):
            close_old_connections()
            try:
                actor = get_user_model().objects.get(pk=actor_id)
                start.wait()
                moderate_question(event.pk, question_id, actor, action="select", expected_moderation_status="published",
                                  expected_answer_status="unanswered", expected_revision=0)
                return "selected"
            except SelectionConflict:
                return "conflict"
            finally:
                connections.close_all()

        with ThreadPoolExecutor(max_workers=2) as workers:
            results = [workers.submit(select, *args) for args in ids]
            self.assertCountEqual([result.result(timeout=15) for result in results], ["selected", "conflict"])
        self.assertEqual(event.questions.filter(moderation_status="published", answer_status="selected").count(), 1)
