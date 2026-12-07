from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from threading import Barrier
from unittest.mock import patch
from uuid import uuid4

from django.contrib.auth import get_user_model
from django.db import OperationalError, close_old_connections, connections
from django.test import Client, TestCase, TransactionTestCase, override_settings, skipUnlessDBFeature
from django.urls import reverse
from django.utils import timezone

from core.models import Event, Member, RateLimitBucket

from .models import (
    AnswerStatus, MAX_QUESTION_LENGTH, ModerationStatus, QAAuditEntry, QAQuestion, QASession,
    QASessionAssignment, SessionRole, SessionStatus,
)
from .rate_limits import BROWSER_COOKIE
from .services import submit_question
from .tokens import issue_submission_token


@override_settings(ORIONEX_LIVE_ENABLED=True)
class LiveQATests(TestCase):
    @classmethod
    def setUpTestData(cls):
        users = get_user_model().objects
        cls.admin = users.create(username="live-admin", is_staff=True, is_superuser=True)
        cls.lead = users.create(username="live-lead")
        cls.moderator = users.create(username="live-moderator", is_staff=True)
        cls.outsider = users.create(username="live-outsider", is_staff=True)
        cls.lead_member = Member.objects.create(user=cls.lead, can_manage_events=True)
        cls.moderator_member = Member.objects.create(user=cls.moderator)
        cls.outsider_member = Member.objects.create(user=cls.outsider)
        cls.session = QASession.objects.create(
            title="First session", event_name="AGORA Forum", organizer="agora", status=SessionStatus.OPEN,
        )
        cls.other = QASession.objects.create(title="Second session", event_name="ORIONEX", status=SessionStatus.OPEN)
        QASessionAssignment.objects.create(session=cls.session, member=cls.lead_member, role=SessionRole.LEAD)
        QASessionAssignment.objects.create(session=cls.session, member=cls.moderator_member, role=SessionRole.MODERATOR)

    def ask_url(self, session=None):
        return reverse("live_qa:ask", args=[(session or self.session).public_id])

    def feed_url(self, session=None):
        return reverse("live_qa:feed_data", args=[(session or self.session).public_id])

    def submit(self, content="What happens next?", *, token=None, session=None, client=None):
        session = session or self.session
        return (client or self.client).post(self.ask_url(session), {
            "content": content,
            "submission_token": token if token is not None else issue_submission_token(session.public_id),
        })

    def action(self, question, action, *, session=None, expected=None):
        status, answer = expected or (question.moderation_status, question.answer_status)
        return self.client.post(
            reverse("live_qa:question_action", args=[(session or self.session).pk, question.pk]),
            {"action": action, "expected_moderation_status": status, "expected_answer_status": answer},
        )

    def test_feature_disabled_and_draft_sessions_are_private(self):
        draft = QASession.objects.create(title="Unannounced panel", event_name="Forum")
        self.assertEqual(self.client.get(self.ask_url(draft)).status_code, 404)
        self.assertEqual(self.client.get(self.feed_url(draft)).status_code, 404)
        self.assertEqual(self.submit(session=draft).status_code, 404)
        self.client.force_login(self.admin)
        with self.settings(ORIONEX_LIVE_ENABLED=False):
            self.assertEqual(self.client.get(self.feed_url()).status_code, 404)
            self.assertEqual(self.client.get(reverse("live_qa:index")).status_code, 404)

    def test_anonymous_submission_requires_csrf_and_stores_only_question_data(self):
        client = Client(enforce_csrf_checks=True)
        form_page = client.get(self.ask_url())
        self.assertContains(form_page, "csrfmiddlewaretoken")
        self.assertEqual(form_page.cookies[BROWSER_COOKIE]["path"], self.ask_url())
        self.assertTrue(form_page.cookies[BROWSER_COOKIE]["httponly"])
        self.assertEqual(self.submit(client=client).status_code, 403)
        response = client.post(self.ask_url(), {
            "content": "  How do we take part?  ",
            "submission_token": form_page.context["form"]["submission_token"].value(),
            "csrfmiddlewaretoken": client.cookies["csrftoken"].value,
            "email": "unused@example.invalid",
        })
        self.assertEqual(response.status_code, 303)
        self.assertNotIn("sessionid", client.cookies)
        self.assertContains(client.get(response["Location"]), "Your question has been submitted successfully.")
        question = self.session.questions.get()
        self.assertEqual(question.content, "How do we take part?")
        self.assertEqual(question.moderation_status, ModerationStatus.PENDING)
        self.assertEqual(question.answer_status, AnswerStatus.UNANSWERED)
        self.assertIsNone(question.published_at)
        self.assertEqual(self.client.get(self.feed_url()).json()["questions"], [])

    def test_signed_submission_token_is_idempotent_and_scoped_to_session(self):
        token = issue_submission_token(self.session.public_id)
        self.assertEqual(self.submit(token=token).status_code, 303)
        self.assertEqual(self.submit(token=token).status_code, 303)
        self.assertEqual(self.submit("Different question", token=token).status_code, 409)
        self.assertEqual(self.submit(token=token, session=self.other).status_code, 400)
        self.assertEqual(self.submit(token=token + "invalid").status_code, 400)
        self.assertEqual(QAQuestion.objects.count(), 1)

    def test_question_length_empty_and_nul_are_rejected_and_text_is_escaped(self):
        for content in ("    ", "a" * (MAX_QUESTION_LENGTH + 1), "a\x00b"):
            with self.subTest(content=content[:12]):
                self.assertEqual(self.submit(content).status_code, 400)
        response = self.submit("<script>alert(1)</script>" + "x" * MAX_QUESTION_LENGTH)
        self.assertContains(response, "&lt;script&gt;", status_code=400)
        self.assertNotContains(response, "<script>", status_code=400)
        self.assertEqual(QAQuestion.objects.count(), 0)
        self.assertEqual(self.submit("a" * MAX_QUESTION_LENGTH).status_code, 303)

    def test_french_validation_and_confirmation_use_existing_language_preference(self):
        self.client.cookies["orionex-language"] = "fr"
        self.assertContains(self.client.get(self.ask_url()), "Votre question")
        self.assertContains(self.submit("a" * 501), "500 caractères", status_code=400)
        self.assertContains(self.client.get(self.submit()["Location"]), "Votre question a été envoyée avec succès.")

    def test_non_open_and_out_of_window_sessions_reject_new_questions(self):
        now = timezone.now()
        for settings in (
            {"status": SessionStatus.PAUSED},
            {"status": SessionStatus.CLOSED},
            {"status": SessionStatus.OPEN, "opens_at": now + timedelta(hours=1)},
            {"status": SessionStatus.OPEN, "opens_at": None, "closes_at": now - timedelta(seconds=1)},
        ):
            with self.subTest(settings=settings):
                QASession.objects.filter(pk=self.session.pk).update(**settings)
                self.assertEqual(self.submit().status_code, 409)
                self.assertFalse(self.client.get(self.feed_url()).json()["session"]["accepting_questions"])
        self.assertFalse(QAQuestion.objects.exists())

    def test_rate_limit_uses_browser_and_session_scopes_and_fails_closed(self):
        self.client.get(self.ask_url())
        with patch("live_qa.rate_limits.BROWSER_LIMIT", 1), patch("live_qa.rate_limits.time", return_value=61):
            self.assertEqual(self.submit().status_code, 303)
            response = self.submit("Another question")
            self.assertEqual(response.status_code, 429)
            self.assertGreater(int(response["Retry-After"]), 0)
            self.assertEqual(self.submit(session=self.other).status_code, 303)
        self.assertTrue(all(len(key) == 64 for key in RateLimitBucket.objects.values_list("key", flat=True)))
        with patch("live_qa.views.submission_retry_after", side_effect=OperationalError):
            self.assertEqual(self.submit().status_code, 503)
        self.assertEqual(QAQuestion.objects.count(), 2)

    def test_shared_network_limit_works_without_browser_cookie(self):
        with self.settings(ORIONEX_LIVE_NETWORK_LIMIT_PER_MINUTE=1), patch("live_qa.rate_limits.time", return_value=61):
            self.assertEqual(self.submit(client=Client()).status_code, 303)
            self.assertEqual(self.submit(client=Client()).status_code, 429)
        self.assertEqual(QAQuestion.objects.count(), 1)

    def test_public_feed_revision_and_moderation_lifecycle(self):
        before = self.client.get(self.feed_url())
        self.assertIn("no-store", before["Cache-Control"])
        self.assertEqual(before["X-Robots-Tag"], "noindex")
        self.submit("<b>Plain text</b>")
        unchanged = self.client.get(self.feed_url(), headers={"If-None-Match": "W/" + before["ETag"]})
        self.assertEqual(unchanged.status_code, 304)
        question = self.session.questions.get()
        self.client.force_login(self.moderator)
        self.assertEqual(self.action(question, "answer").status_code, 409)
        self.assertEqual(self.action(question, "publish").status_code, 200)
        self.assertEqual(self.action(question, "reject").status_code, 409)
        after = Client().get(self.feed_url(), headers={"If-None-Match": before["ETag"]})
        self.assertEqual(after.status_code, 200)
        payload = after.json()["questions"][0]
        self.assertEqual(set(payload), {"id", "content", "answer_status", "published_at", "submitted_at"})
        self.assertEqual(payload["content"], "<b>Plain text</b>")
        question.refresh_from_db()
        self.assertIsNotNone(question.published_at)
        self.assertEqual(self.action(question, "select").status_code, 200)
        question.refresh_from_db()
        self.assertIsNotNone(question.selected_at)
        self.assertEqual(self.action(question, "answer").status_code, 200)
        question.refresh_from_db()
        self.assertGreaterEqual(question.answered_at, question.selected_at)
        self.assertEqual(Client().get(self.feed_url()).json()["questions"][0]["answer_status"], AnswerStatus.ANSWERED)
        self.assertEqual(self.action(question, "archive").status_code, 200)
        self.assertEqual(Client().get(self.feed_url()).json()["questions"], [])
        self.assertEqual(set(QAAuditEntry.objects.values_list("action", flat=True)), {"publish", "select", "answer", "archive"})

    def test_auto_publication_and_private_visibility_are_configurable(self):
        self.client.force_login(self.lead)
        edit = reverse("live_qa:session_edit", args=[self.session.pk])
        response = self.client.post(edit, {
            "title": self.session.title, "event_name": self.session.event_name, "organizer": "agora",
            "public_questions_visible": "false", "requires_moderation": "false",
        })
        self.assertEqual(response.status_code, 200)
        self.client.logout()
        hidden = self.client.get(self.feed_url())
        self.assertEqual(self.submit().status_code, 303)
        question = self.session.questions.get()
        self.assertEqual(question.moderation_status, ModerationStatus.PUBLISHED)
        self.assertEqual(self.client.get(self.feed_url()).json()["questions"], [])
        self.assertEqual(self.client.get(self.feed_url(), headers={"If-None-Match": hidden["ETag"]}).status_code, 304)
        self.client.force_login(self.lead)
        self.assertEqual(self.client.post(edit, {
            "title": self.session.title, "event_name": self.session.event_name, "public_questions_visible": "true",
        }).status_code, 200)
        self.assertEqual(len(Client().get(self.feed_url()).json()["questions"]), 1)

    def test_rejected_questions_stay_private_and_selection_can_be_cleared(self):
        self.submit("Reject this")
        self.submit("Keep this")
        rejected = self.session.questions.get(content="Reject this")
        published = self.session.questions.get(content="Keep this")
        self.client.force_login(self.moderator)
        self.assertEqual(self.action(rejected, "reject").status_code, 200)
        rejected.refresh_from_db()
        self.assertEqual(self.action(rejected, "publish").status_code, 409)
        self.assertEqual(self.action(published, "publish").status_code, 200)
        published.refresh_from_db()
        self.assertEqual(self.action(published, "select").status_code, 200)
        published.refresh_from_db()
        self.assertEqual(self.action(published, "unselect").status_code, 200)
        published.refresh_from_db()
        self.assertIsNone(published.selected_at)
        self.assertEqual(published.answer_status, AnswerStatus.UNANSWERED)
        self.assertEqual([question["content"] for question in Client().get(self.feed_url()).json()["questions"]], ["Keep this"])

    def test_staff_routes_require_assignment_and_scope_questions(self):
        self.submit(session=self.other)
        foreign_question = self.other.questions.get()
        index = reverse("live_qa:index")
        own_detail = reverse("live_qa:session_detail", args=[self.session.pk])
        foreign_detail = reverse("live_qa:session_detail", args=[self.other.pk])
        self.assertEqual(self.client.get(index).status_code, 401)
        self.assertEqual(self.client.get(own_detail).status_code, 401)
        self.client.force_login(self.outsider)
        self.assertEqual(self.client.get(index).status_code, 403)
        self.assertEqual(self.client.get(own_detail).status_code, 404)
        self.assertEqual(self.client.post(reverse("live_qa:session_create"), {}).status_code, 403)
        self.client.force_login(self.moderator)
        self.assertEqual([row["id"] for row in self.client.get(index).json()["sessions"]], [self.session.pk])
        self.assertEqual(self.client.get(foreign_detail).status_code, 404)
        self.assertEqual(self.action(foreign_question, "publish").status_code, 404)
        self.assertEqual(self.action(foreign_question, "publish", session=self.other).status_code, 404)
        self.assertEqual(self.client.post(reverse("live_qa:session_status", args=[self.session.pk]), {}).status_code, 403)

    def test_admin_grants_and_revokes_existing_member_access(self):
        route = reverse("live_qa:assignment_change", args=[self.other.pk])
        detail = reverse("live_qa:session_detail", args=[self.other.pk])
        self.client.force_login(self.admin)
        self.assertEqual(self.client.get(detail).status_code, 200)
        self.assertEqual(self.client.post(route, {"member_id": self.moderator_member.pk, "role": "lead"}).status_code, 204)
        moderator_client = Client()
        moderator_client.force_login(self.moderator)
        self.assertEqual(moderator_client.get(detail).json()["role"], "lead")
        self.assertEqual(self.client.post(route, {"member_id": self.moderator_member.pk, "role": "revoke"}).status_code, 204)
        self.assertEqual(moderator_client.get(detail).status_code, 404)
        self.assertEqual(QAAuditEntry.objects.filter(session=self.other, target_member=self.moderator_member).count(), 2)

    def test_lead_cannot_grant_lead_role_and_inactive_member_is_denied(self):
        route = reverse("live_qa:assignment_change", args=[self.session.pk])
        self.client.force_login(self.lead)
        self.assertEqual(self.client.post(route, {"member_id": self.outsider_member.pk, "role": "lead"}).status_code, 403)
        self.assertEqual(self.client.post(route, {"member_id": self.outsider_member.pk, "role": "moderator"}).status_code, 204)
        self.client.force_login(self.outsider)
        detail = reverse("live_qa:session_detail", args=[self.session.pk])
        self.assertEqual(self.client.get(detail).status_code, 200)
        get_user_model().objects.filter(pk=self.outsider.pk).update(is_active=False)
        self.assertEqual(self.client.get(detail).status_code, 401)

    def test_management_writes_require_csrf(self):
        client = Client(enforce_csrf_checks=True)
        client.force_login(self.lead)
        route = reverse("live_qa:session_status", args=[self.session.pk])
        payload = {"expected_status": "open", "status": "paused"}
        self.assertEqual(client.post(route, payload).status_code, 403)
        detail = client.get(reverse("live_qa:session_detail", args=[self.session.pk]))
        response = client.post(route, payload, headers={"X-CSRFToken": detail.json()["csrf_token"]})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["session"]["status"], SessionStatus.PAUSED)

    def test_create_linked_session_and_validate_settings_and_transitions(self):
        event = Event.objects.create(title="AGORA 2027", date=timezone.now())
        self.client.force_login(self.lead)
        create = reverse("live_qa:session_create")
        self.assertEqual(self.client.post(create, {"title": "Missing event"}).status_code, 400)
        self.assertEqual(self.client.post(create, {
            "title": "Bad dates", "event": event.pk, "opens_at": "2027-01-02T10:00", "closes_at": "2027-01-01T10:00",
        }).status_code, 400)
        response = self.client.post(create, {"title": "AGORA panel", "event": event.pk, "organizer": "agora"})
        self.assertEqual(response.status_code, 201)
        session = QASession.objects.get(pk=response.json()["session"]["id"])
        self.assertEqual(session.event_name, event.title)
        self.assertEqual(session.event, event)
        self.assertEqual(session.created_by, self.lead)
        self.assertTrue(session.requires_moderation)
        self.assertTrue(session.public_questions_visible)
        self.assertEqual(session.assignments.get().role, SessionRole.LEAD)
        event.delete()
        session.refresh_from_db()
        self.assertIsNone(session.event_id)
        self.assertEqual(session.event_name, "AGORA 2027")
        status = reverse("live_qa:session_status", args=[session.pk])
        for previous, next_state, expected_http in (
            ("draft", "paused", 409), ("draft", "open", 200), ("draft", "open", 409),
            ("open", "paused", 200), ("paused", "open", 200), ("open", "closed", 200), ("closed", "open", 409),
        ):
            with self.subTest(previous=previous, next_state=next_state):
                self.assertEqual(self.client.post(status, {
                    "expected_status": previous, "status": next_state,
                }).status_code, expected_http)

    def test_site_maintenance_still_blocks_live_routes(self):
        with self.settings(ORIONEX_MAINTENANCE_MODE=True):
            self.assertEqual(self.client.get(self.ask_url()).status_code, 503)
            self.assertEqual(self.client.get(self.feed_url()).status_code, 503)
            self.assertEqual(self.submit().status_code, 503)
        self.assertFalse(QAQuestion.objects.exists())


class ConcurrentSubmissionTests(TransactionTestCase):
    @skipUnlessDBFeature("has_select_for_update")
    def test_simultaneous_retries_create_one_question(self):
        session = QASession.objects.create(title="Live panel", event_name="AGORA", status=SessionStatus.OPEN)
        key = uuid4()
        start = Barrier(2, timeout=10)

        def submit():
            close_old_connections()
            try:
                start.wait()
                submit_question(session.public_id, submission_key=key, content="Question received twice")
            finally:
                connections.close_all()

        with ThreadPoolExecutor(max_workers=2) as workers:
            futures = [workers.submit(submit) for _ in range(2)]
            for future in futures:
                future.result(timeout=15)
        self.assertEqual(session.questions.count(), 1)
