from tempfile import TemporaryDirectory
from unittest.mock import patch

from django.contrib.auth.models import User
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import Client, TestCase

from .models import LearningResource, Member
from .permissions import CAPABILITIES


class WorkspaceFormTests(TestCase):
    password = 'fixture-only.GoodPassword.92'
    fetch = {'X-Orionex-Request': 'workspace'}

    @classmethod
    def setUpTestData(cls):
        cls.member = User.objects.create_user('form-member', password=cls.password)
        Member.objects.create(user=cls.member)
        cls.admin = User.objects.create_superuser('form-admin', password=cls.password)

    def setUp(self):
        self.client = Client(enforce_csrf_checks=True)

    def post(self, path, data, *, csrf=True):
        headers = self.fetch.copy()
        if csrf:
            headers['X-CSRFToken'] = self.client.cookies['csrftoken'].value
        return self.client.post(path, data, headers=headers)

    def login(self, user, *, next_url=''):
        self.client.get('/login/')
        return self.post('/login/', {'username': user.username, 'password': self.password, 'next': next_url})

    def test_login_uses_django_session_and_existing_destinations(self):
        for user, next_url, destination in (
            (self.member, '//example.test/admin/', '/home/'),
            (self.admin, '/admin/', '/admin/'),
        ):
            with self.subTest(user=user):
                self.client = Client(enforce_csrf_checks=True)
                response = self.login(user, next_url=next_url)
                self.assertEqual(response.json(), {'location': destination})
                self.assertIn('no-store', response.headers['Cache-Control'])
                self.assertEqual(self.client.get('/home/').wsgi_request.user, user)

    @patch.dict('core.rate_limits.POST_LIMITS', {'login': (1, 60)})
    def test_credentials_and_rate_limit_keep_native_security(self):
        self.client.get('/login/')
        data = {'username': self.member.username, 'password': 'fixture-wrong-password'}
        self.assertEqual(self.post('/login/', data, csrf=False).status_code, 403)
        invalid = self.post('/login/', data)
        self.assertContains(invalid, 'id="sign-in-error"')
        self.assertNotContains(invalid, data['password'])
        limited = self.post('/login/', data)
        self.assertEqual(limited.status_code, 429)
        self.assertIn('Retry-After', limited.headers)
        self.assertNotIn('_auth_user_id', self.client.session)

    def test_logout_requires_csrf_and_revokes_session(self):
        self.login(self.member)
        session_cookie = self.client.cookies['sessionid'].value
        self.assertEqual(self.post('/logout/', {}, csrf=False).status_code, 403)
        self.assertEqual(self.post('/logout/', {}).json(), {'location': '/login/'})
        self.client.cookies['sessionid'] = session_cookie
        expired = self.client.get('/profile/', headers=self.fetch)
        self.assertEqual(expired.status_code, 401)
        self.assertEqual(expired.json(), {'code': 'session_expired'})
        self.assertIn('no-store', expired.headers['Cache-Control'])
        self.assertRedirects(self.client.get('/profile/'), '/login/?next=/profile/')

    def test_member_cannot_use_admin_fetch_actions(self):
        self.login(self.member)
        response = self.post('/members/', {'member_id': self.member.member.pk})
        self.assertEqual(response.status_code, 403)
        self.assertEqual(self.client.get('/manage/', headers=self.fetch).status_code, 403)
        public = Client().get('/activities/', headers=self.fetch)
        self.assertEqual(public.status_code, 401)
        self.assertNotContains(Client().get('/activities/'), 'workspace-content')

    def test_permission_edits_take_effect_in_an_existing_member_session(self):
        self.client.force_login(self.admin)
        self.client.get('/members/')
        member = self.member.member
        session = Client()
        session.force_login(self.member)
        data = {'member_id': member.pk, **dict.fromkeys(CAPABILITIES, 'on')}
        self.assertEqual(self.post('/members/', data).json(), {'location': '/members/'})
        self.assertEqual(session.get('/scan/').status_code, 200)

        # Older roster pages also send the full-access checkbox after a single revocation.
        del data['can_scan']
        data['grant_full_access'] = 'on'
        self.assertEqual(self.post('/members/', data).json(), {'location': '/members/'})
        member.refresh_from_db()
        self.assertFalse(member.can_scan)
        self.assertTrue(all(getattr(member, key) for key in CAPABILITIES if key != 'can_scan'))
        self.assertEqual(session.get('/scan/').status_code, 403)
        self.assertEqual(session.get('/messages/').status_code, 200)

        self.post('/members/', {'member_id': member.pk})
        member.refresh_from_db()
        self.assertFalse(any(getattr(member, key) for key in CAPABILITIES))
        self.assertEqual(session.get('/manage/').status_code, 403)
        self.assertEqual(session.get('/messages/').status_code, 403)
        self.assertEqual(session.get('/profile/').status_code, 200)

    def test_settings_error_preserves_fields_and_success_keeps_flash_message(self):
        self.login(self.member)
        response = self.post('/settings/', {'first_name': 'Updated', 'phone': '7' * 31})
        self.assertContains(response, 'aria-invalid="true"')
        self.assertContains(response, 'value="Updated"')
        self.member.refresh_from_db()
        self.assertEqual(self.member.first_name, '')
        result = self.post('/settings/', {'first_name': 'Updated', 'phone': '212123'})
        self.assertEqual(result.json(), {'location': '/settings/'})
        self.assertContains(self.client.get('/settings/', headers=self.fetch), 'Settings saved.')
        self.member.refresh_from_db()
        self.assertEqual(self.member.first_name, 'Updated')

    def test_password_change_preserves_current_session(self):
        self.login(self.member)
        changed = 'fixture-only.NewPassword.39'
        result = self.post('/password/', {'old_password': self.password, 'new_password1': changed, 'new_password2': changed})
        self.assertEqual(result.json(), {'location': '/profile/'})
        self.assertContains(self.client.get('/profile/', headers=self.fetch), 'Password changed.')
        self.member.refresh_from_db()
        self.assertTrue(self.member.check_password(changed))

    def test_resource_multipart_validation_and_confirmed_delete(self):
        self.login(self.admin)
        wrong = SimpleUploadedFile('invalid.pdf', b'not a PDF', content_type='application/pdf')
        response = self.post('/resources/new/', {'title': 'Fixture resource', 'file': wrong})
        self.assertContains(response, 'Upload a valid PDF')
        self.assertFalse(LearningResource.objects.exists())

        with TemporaryDirectory() as media, self.settings(MEDIA_ROOT=media):
            pdf = SimpleUploadedFile('valid.pdf', b'%PDF-1.7\n%%EOF', content_type='application/pdf')
            result = self.post('/resources/new/', {'title': 'Fixture resource', 'file': pdf})
            self.assertEqual(result.json(), {'location': '/resources/'})
            resource = LearningResource.objects.get(title='Fixture resource')
            delete = f'/resources/{resource.pk}/delete/'
            self.assertEqual(self.client.get(delete, headers=self.fetch).status_code, 200)
            self.assertTrue(LearningResource.objects.filter(pk=resource.pk).exists())
            self.assertEqual(self.post(delete, {}).json(), {'location': '/resources/'})
            self.assertFalse(LearningResource.objects.filter(pk=resource.pk).exists())
