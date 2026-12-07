from datetime import timedelta
from io import StringIO
from unittest.mock import patch
from uuid import uuid4

from django.contrib.auth import get_user_model
from django.contrib.sessions.models import Session
from django.core.management import call_command
from django.core.management.base import CommandError
from django.db import connection
from django.test import Client, TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from core.models import Member

from .models import QAAuditEntry, QASession, QASessionAssignment
from .services import submit_question
from .tokens import RECEIPT_AGE, issue_receipt, issue_submission_token, read_receipt


@override_settings(ORIONEX_LIVE_ENABLED=True)
class AuditRegressionTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.session = QASession.objects.create(title="Local audit fixture", event_name="Fixture event", status="open")
        cls.admin = get_user_model().objects.create(username="qa-audit-admin", is_superuser=True)

    def test_renewed_browser_identity_still_respects_shared_network_quota(self):
        path = reverse("live_qa:ask", args=[self.session.public_id])
        with self.settings(CLIENT_IP_HEADER=None, ORIONEX_LIVE_NETWORK_LIMIT_PER_MINUTE=2), patch(
            "live_qa.rate_limits.time", return_value=61,
        ):
            for index, expected in enumerate((303, 303, 429)):
                client = Client()
                client.get(path)
                response = client.post(
                    path, {"content": f"Fixture attendee {index}", "submission_token": issue_submission_token(self.session.public_id)},
                    REMOTE_ADDR="192.0.2.20", headers={"X-Forwarded-For": f"198.51.100.{index + 1}"},
                )
                self.assertEqual(response.status_code, expected)
            self.assertEqual(self.session.questions.count(), 2)
        with self.settings(CLIENT_IP_HEADER=None, ORIONEX_LIVE_NETWORK_LIMIT_PER_MINUTE=2), patch(
            "live_qa.rate_limits.time", return_value=121,
        ):
            response = Client().post(path, {
                "content": "New window", "submission_token": issue_submission_token(self.session.public_id),
            }, REMOTE_ADDR="192.0.2.20")
            self.assertEqual(response.status_code, 303)
            self.assertEqual(self.session.questions.count(), 3)

    def test_expired_manager_session_gets_no_private_response_even_with_previous_etag(self):
        self.client.force_login(self.admin)
        path = reverse("live_qa:session_detail", args=[self.session.pk])
        active = self.client.get(path)
        self.assertEqual(active.status_code, 200)
        Session.objects.filter(session_key=self.client.cookies["sessionid"].value).update(expire_date=timezone.now())
        expired = self.client.get(path, headers={"If-None-Match": active["ETag"]})
        self.assertEqual(expired.status_code, 401)
        self.assertNotIn("questions", expired.json())

    def test_receipt_expiry_does_not_change_question_data(self):
        path = reverse("live_qa:ask", args=[self.session.public_id])
        response = self.client.post(path, {
            "content": "Test receipt", "submission_token": issue_submission_token(self.session.public_id),
        })
        self.assertEqual(response.status_code, 303)
        with patch("django.core.signing.time.time", return_value=1000):
            token = issue_receipt(self.session.public_id, True)
        with patch("django.core.signing.time.time", return_value=1000 + RECEIPT_AGE + 1):
            self.assertIsNone(read_receipt(token, self.session.public_id))
        self.assertEqual(self.session.questions.count(), 1)

    def test_search_binds_punctuation_as_data(self):
        submit_question(self.session.public_id, submission_key=uuid4(), content="O'Connor [100%] literal")
        submit_question(self.session.public_id, submission_key=uuid4(), content="Different question")
        self.client.force_login(self.admin)
        path = reverse("live_qa:session_detail", args=[self.session.pk])
        bindings = []

        def capture(execute, sql, params, many, context):
            if "LIKE" in sql.upper() and "LIVE_QA_QAQUESTION" in sql.upper():
                self.assertNotIn("O'Connor", sql)
                bindings.extend(params)
            return execute(sql, params, many, context)

        with connection.execute_wrapper(capture):
            response = self.client.get(path, {"q": "O'Connor [100%]"})
        self.assertEqual([row["content"] for row in response.json()["questions"]], ["O'Connor [100%] literal"])
        self.assertTrue(any("O'Connor" in str(value) for value in bindings))

    def test_retention_is_explicit_isolated_and_requires_closed_hidden_session(self):
        out = StringIO()
        with self.assertRaises(CommandError):
            call_command("purge_live_qa_session", self.session.pk, stdout=out)
        other = QASession.objects.create(title="Other", event_name="Other", status="closed", public_questions_visible=False)
        submit_question(self.session.public_id, submission_key=uuid4(), content="Fixture privacy sample")
        Member.objects.create(user=self.admin)
        QASessionAssignment.objects.create(session=self.session, member=self.admin.member, role="lead")
        QAAuditEntry.objects.create(session=self.session, actor=self.admin, action="fixture")
        QASession.objects.filter(pk=self.session.pk).update(status="closed", public_questions_visible=False)
        call_command("purge_live_qa_session", self.session.pk, stdout=out)
        self.assertEqual(self.session.questions.count(), 1)
        self.assertIn("Dry run", out.getvalue())
        self.assertNotIn("Fixture privacy sample", out.getvalue())
        call_command("purge_live_qa_session", self.session.pk, apply=True, stdout=out)
        self.assertFalse(QASession.objects.filter(pk=self.session.pk).exists())
        self.assertTrue(QASession.objects.filter(pk=other.pk).exists())
        self.assertFalse(self.session.questions.exists())
        self.assertFalse(self.session.audit_entries.exists())
        self.assertFalse(self.session.assignments.exists())
