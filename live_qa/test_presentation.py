from base64 import b64decode
from datetime import timedelta
from io import BytesIO
from uuid import uuid4

import qrcode
from PIL import Image
from django.contrib.auth import get_user_model
from django.test import Client, TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from core.models import Member, Partner

from .models import QAQuestion, QASession, QASessionAssignment, SessionRole, SessionStatus


@override_settings(ORIONEX_LIVE_ENABLED=True, SITE_URL="https://members.orionex.example.org")
class ProjectionTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        users = get_user_model().objects
        cls.lead = users.create(username="projection-lead")
        cls.moderator = users.create(username="projection-moderator")
        cls.outsider = users.create(username="projection-outsider")
        cls.admin = users.create(username="projection-admin", is_staff=True, is_superuser=True)
        cls.lead_member = Member.objects.create(user=cls.lead, can_manage_events=True)
        Member.objects.create(user=cls.outsider)
        cls.session = QASession.objects.create(title="Questions au panel", event_name="AGORA Forum", status=SessionStatus.OPEN)
        cls.other = QASession.objects.create(title="Other session", event_name="ORIONEX Event", status=SessionStatus.OPEN)
        QASessionAssignment.objects.create(session=cls.session, member=cls.lead_member, role=SessionRole.LEAD)
        QASessionAssignment.objects.create(
            session=cls.session, member=Member.objects.create(user=cls.moderator), role=SessionRole.MODERATOR,
        )

    def setUp(self):
        self.present = reverse("live_qa:present", args=[self.session.pk])
        self.download = reverse("live_qa:qr_download", args=[self.session.pk])

    def test_qr_contains_only_canonical_public_ask_url_and_is_stable(self):
        self.client.force_login(self.moderator)
        QAQuestion.objects.create(session=self.session, submission_key=uuid4(), content="Private attendee question")
        page = self.client.get(self.present)
        ask_path = reverse("live_qa:ask", args=[self.session.public_id])
        expected_url = f"https://members.orionex.example.org{ask_path}"
        self.assertContains(page, f'href="{expected_url}"')
        for text in (
            "Votre parole compte.", "Scannez le QR code pour poser votre question.",
            "Participez à la discussion en direct.", "Questions ouvertes", "width=device-width",
        ):
            self.assertContains(page, text)
        for text in ("/manage/", "testserver", "localhost", "Private attendee question", "csrfmiddlewaretoken"):
            self.assertNotContains(page, text)
        self.assertNotContains(page, "Télécharger le QR code")
        self.assertContains(page, "Plein écran")
        self.assertEqual(page["Referrer-Policy"], "no-referrer")
        self.assertIn("no-store", page["Cache-Control"])
        self.assertEqual(Client().get(ask_path).status_code, 200)
        initial_png = b64decode(page.context["qr_source"].split(",", 1)[1])
        downloaded = self.client.get(self.download)
        self.assertEqual(downloaded["Content-Type"], "image/png")
        self.assertIn("attachment", downloaded["Content-Disposition"])
        self.assertEqual(downloaded.content, initial_png)

        # Compare the sampled modules with a QR generated for the known public URL.
        # Confirm all four border modules stay white in the rendered download.
        image = Image.open(BytesIO(initial_png)).convert("1")
        expected = qrcode.QRCode(border=4)
        expected.add_data(expected_url)
        expected.make(fit=True)
        matrix = expected.get_matrix()
        self.assertEqual(image.size, (16 * len(matrix), 16 * len(matrix)))
        for y, row in enumerate(matrix):
            self.assertEqual(
                [not bool(image.getpixel((16 * x + 8, 16 * y + 8))) for x in range(len(row))],
                row,
            )
        self.assertTrue(all(image.crop((0, 0, image.width, 64)).getdata()))
        self.assertTrue(all(image.crop((0, image.height - 64, image.width, image.height)).getdata()))
        self.assertTrue(all(image.crop((0, 0, 64, image.height)).getdata()))
        self.assertTrue(all(image.crop((image.width - 64, 0, image.width, image.height)).getdata()))

        self.session.status = SessionStatus.PAUSED
        self.session.save(update_fields=["status"])
        self.assertContains(self.client.get(self.present), "Questions en pause")
        self.assertEqual(self.client.get(self.download).content, initial_png)
        self.client.force_login(self.admin)
        other = self.client.get(reverse("live_qa:qr_download", args=[self.other.pk]))
        self.assertNotEqual(other.content, initial_png)

    def test_dashboard_and_all_projection_endpoints_are_session_scoped(self):
        dashboard = reverse("live_qa:dashboard")
        for path in (dashboard, self.present, self.download):
            self.assertEqual(self.client.get(path).status_code, 401)
        self.client.force_login(self.outsider)
        self.assertEqual(self.client.get(dashboard).status_code, 403)
        self.assertEqual(self.client.get(self.present).status_code, 404)
        self.client.force_login(self.moderator)
        self.assertContains(self.client.get("/home/"), dashboard)
        response = self.client.get(dashboard)
        self.assertContains(response, self.present)
        self.assertContains(response, self.download)
        self.assertNotContains(response, self.other.title)
        self.assertEqual(self.client.get(reverse("live_qa:present", args=[self.other.pk])).status_code, 404)
        self.assertEqual(self.client.get(reverse("live_qa:qr_download", args=[self.other.pk])).status_code, 404)
        response = self.client.get(reverse("live_qa:session_detail", args=[self.session.pk])).json()
        self.assertEqual(response["session"]["presentation_url"], self.present)
        self.assertEqual(response["session"]["qr_download_url"], self.download)
        self.client.force_login(self.lead)
        self.assertContains(self.client.get(reverse("manage_home")), dashboard)

    def test_availability_updates_expose_only_status_and_respect_schedule(self):
        self.client.force_login(self.moderator)
        now = timezone.now()
        for fields, expected in (
            ({"status": SessionStatus.DRAFT}, "draft"),
            ({"status": SessionStatus.OPEN, "opens_at": now + timedelta(hours=1)}, "scheduled"),
            ({"opens_at": None}, "open"),
            ({"status": SessionStatus.PAUSED}, "paused"),
            ({"closes_at": now - timedelta(hours=1)}, "closed"),
        ):
            with self.subTest(availability=expected):
                QASession.objects.filter(pk=self.session.pk).update(**fields)
                response = self.client.get(self.present, headers={"Accept": "application/json"})
                self.assertEqual(response.json(), {"availability": expected})
                self.assertIn("Accept", response["Vary"])
        with self.settings(ORIONEX_LIVE_ENABLED=False):
            self.assertEqual(self.client.get(self.present).status_code, 404)

    def test_missing_local_and_insecure_origins_do_not_generate_a_qr(self):
        self.client.force_login(self.lead)
        for origin in (
            "", "http://members.orionex.example.org", "https://localhost", "https://localhost.",
            "https://192.168.1.5", "https://[::1]", "https://members.test",
            "https://members.orionex.example.org/path", "https://user@members.orionex.example.org",
            "https://members.orionex.example.org?", "https://members.orionex.example.org#",
        ):
            with self.subTest(origin=origin), self.settings(SITE_URL=origin):
                response = self.client.get(self.present)
                self.assertContains(response, "Le lien public HTTPS est indisponible.", status_code=503)
                self.assertNotContains(response, "data:image/png", status_code=503)
                self.assertEqual(self.client.get(self.download).status_code, 503)

    def test_partner_branding_only_uses_currently_approved_assets(self):
        partner = Partner.objects.create(
            name="Forum Partner", logo_url="https://partners.example.org/logo.png", logo_permission="Internal evidence",
        )
        self.client.force_login(self.lead)
        edit = reverse("live_qa:session_edit", args=[self.session.pk])
        data = {"title": self.session.title, "event_name": self.session.event_name, "presentation_partner": partner.pk}
        self.assertEqual(self.client.post(edit, data).status_code, 200)
        page = self.client.get(self.present)
        self.assertContains(page, partner.logo_url)
        self.assertNotContains(page, partner.logo_permission)
        partner.logo_permission = "  "
        partner.save(update_fields=["logo_permission"])
        self.assertNotContains(self.client.get(self.present), partner.logo_url)
        self.assertEqual(self.client.post(edit, data).status_code, 400)
