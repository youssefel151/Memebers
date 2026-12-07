from datetime import timedelta
from uuid import uuid4

from django.test import Client, TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from .models import AnswerStatus, ModerationStatus, QAQuestion, QASession, SessionStatus
from .tokens import issue_submission_token


@override_settings(ORIONEX_LIVE_ENABLED=True)
class AttendeeTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.session = QASession.objects.create(
            title="Open discussions", event_name="AGORA Forum", status=SessionStatus.OPEN,
        )
        cls.other = QASession.objects.create(
            title="Other discussions", event_name="ORIONEX", status=SessionStatus.OPEN,
        )

    def setUp(self):
        self.ask = reverse("live_qa:ask", args=[self.session.public_id])
        self.feed = reverse("live_qa:feed", args=[self.session.public_id])
        self.data = reverse("live_qa:feed_data", args=[self.session.public_id])
        self.status = reverse("live_qa:attendee_status", args=[self.session.public_id])

    def test_confirmation_is_session_scoped_and_replay_is_safe(self):
        form_data = {"content": "How can students take part?", "submission_token": issue_submission_token(self.session.public_id)}
        self.assertNotContains(self.client.get(self.ask + "?submitted=1"), "data-confirmation")
        response = self.client.post(self.ask, form_data)
        self.assertEqual(response.status_code, 303)
        receipt = self.client.cookies["orionex-qa-receipt"]
        self.assertTrue(receipt["httponly"])
        self.assertEqual(receipt["path"], self.ask)
        confirmation = self.client.get(response["Location"])
        self.assertContains(confirmation, "Your question was submitted.")
        self.assertContains(confirmation, "after a moderator approves")
        self.assertContains(confirmation, f'data-feed-url="{self.feed}"')
        self.assertNotContains(confirmation, "How can students take part?")
        self.assertNotContains(self.client.get(self.feed), "How can students take part?")
        self.assertEqual(self.client.post(self.ask, form_data).status_code, 303)
        self.client.get(response["Location"])
        self.assertEqual(self.session.questions.count(), 1)
        other = reverse("live_qa:ask", args=[self.other.public_id])
        self.assertNotContains(self.client.get(other + "?submitted=1"), "data-confirmation")
        QASession.objects.filter(pk=self.other.pk).update(requires_moderation=False)
        response = self.client.post(other, {
            "content": "Will this appear right away?",
            "submission_token": issue_submission_token(self.other.public_id),
        })
        confirmation = self.client.get(response["Location"])
        self.assertContains(confirmation, "data-confirmation")
        self.assertIs(confirmation.context["awaits_moderation"], False)
        self.assertEqual(self.other.questions.get().moderation_status, ModerationStatus.PUBLISHED)

    def test_configuration_counts_unicode_and_normalizes_line_endings(self):
        with self.settings(ORIONEX_LIVE_QUESTION_MAX_LENGTH=3):
            self.assertContains(self.client.get(self.ask), 'data-limit="3"')
            form_data = {"content": "🪐\r\nβ", "submission_token": issue_submission_token(self.session.public_id)}
            self.assertEqual(self.client.post(self.ask, form_data).status_code, 303)
            self.assertEqual(self.session.questions.get().content, "🪐\nβ")
            form_data.update(content="🪐xyz", submission_token=issue_submission_token(self.session.public_id))
            self.assertContains(self.client.post(self.ask, form_data), "3 characters", status_code=400)

    def test_language_selection_persists_between_public_pages(self):
        page = self.client.get(self.ask + "?lang=fr")
        self.assertContains(page, '<html lang="fr"', html=False)
        self.assertContains(page, "Poser une question")
        self.assertEqual(page.cookies["orionex-language"].value, "fr")
        self.assertContains(self.client.get(self.feed), "Aucune question publique")
        self.assertContains(self.client.get(self.feed + "?lang=en"), "No public questions yet")

    def test_list_totals_count_only_public_records_and_html_escapes_text(self):
        now = timezone.now()
        QAQuestion.objects.bulk_create([
            QAQuestion(session=self.session, submission_key=uuid4(), content=f"Earlier public {n}",
                       moderation_status=ModerationStatus.PUBLISHED, published_at=now - timedelta(minutes=1))
            for n in range(51)
        ])
        public = QAQuestion.objects.create(
            session=self.session, submission_key=uuid4(), content="<b>Literal question</b>",
            moderation_status=ModerationStatus.PUBLISHED, answer_status=AnswerStatus.ANSWERED,
            published_at=now, selected_at=now, answered_at=now,
        )
        for state in (ModerationStatus.PENDING, ModerationStatus.REJECTED, ModerationStatus.ARCHIVED):
            QAQuestion.objects.create(
                session=self.session, submission_key=uuid4(), moderation_status=state, content=f"Private {state}",
            )
        QAQuestion.objects.create(
            session=self.other, submission_key=uuid4(), content="Foreign question",
            moderation_status=ModerationStatus.PUBLISHED, published_at=now,
        )
        response = self.client.get(self.data)
        snapshot = response.json()
        self.assertEqual(snapshot["counts"], {"published": 52, "answered": 1})
        self.assertEqual(len(snapshot["questions"]), 50)
        self.assertEqual(snapshot["questions"][0]["id"], str(public.pk))
        self.assertEqual(self.client.get(self.data, headers={"If-None-Match": response["ETag"]}).status_code, 304)
        for key in ("submission_key", "moderation_status", "created_by", "Private", "Foreign question"):
            self.assertNotContains(response, key)
        page = self.client.get(self.feed)
        self.assertContains(page, "&lt;b&gt;Literal question&lt;/b&gt;")
        self.assertNotContains(page, "<b>Literal question</b>")
        self.assertContains(page, "datetime=")
        self.assertIn("no-store", page["Cache-Control"])
        QASession.objects.filter(pk=self.session.pk).update(public_questions_visible=False)
        hidden = self.client.get(self.data, headers={"If-None-Match": response["ETag"]}).json()
        self.assertEqual(hidden["counts"], {"published": 0, "answered": 0})
        self.assertEqual(hidden["questions"], [])
        self.assertContains(self.client.get(self.feed), "The public feed is hidden")

    def test_schedule_controls_availability_without_revealing_private_session_fields(self):
        now = timezone.now()
        QASession.objects.filter(pk=self.session.pk).update(opens_at=now + timedelta(hours=1))
        initial = self.client.get(self.data)
        self.assertEqual(self.client.get(self.status).json(), {"availability": "scheduled"})
        QASession.objects.filter(pk=self.session.pk).update(opens_at=now - timedelta(hours=1))
        response = self.client.get(self.data, headers={"If-None-Match": initial["ETag"]})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["session"]["availability"], "open")
        QASession.objects.filter(pk=self.session.pk).update(status=SessionStatus.PAUSED)
        self.assertContains(self.client.get(self.feed), "Submissions are paused.")
        QASession.objects.filter(pk=self.session.pk).update(closes_at=now)
        self.assertEqual(self.client.get(self.status).json(), {"availability": "closed"})
        self.assertContains(self.client.get(self.ask), "This session has ended.")
        QASession.objects.filter(pk=self.session.pk).update(status=SessionStatus.DRAFT)
        self.assertEqual(Client().get(self.feed).status_code, 404)
        self.assertEqual(Client().get(self.status).status_code, 404)
