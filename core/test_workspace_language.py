from django.contrib.auth.models import User
from django.test import TestCase
from django.utils import timezone

from .models import Event, Member


class WorkspaceLanguageTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user('language-fixture', first_name='Settings')
        Member.objects.create(user=self.user)

    def test_server_preference_seeds_the_workspace_and_sign_in(self):
        self.client.cookies['orionex-language'] = 'fr'
        self.assertContains(self.client.get('/login/'), 'data-workspace-language="fr"')
        self.client.force_login(self.user)
        workspace = self.client.get('/settings/', headers={'X-Orionex-Request': 'workspace'})
        self.assertContains(workspace, 'data-workspace-language="fr"')
        self.assertIn('no-store', workspace['Cache-Control'])
        self.assertNotContains(self.client.get('/about/'), 'data-workspace-language')

    def test_english_and_french_validation_preserve_accessible_error_ids(self):
        self.client.force_login(self.user)
        response = self.client.post('/settings/', {'first_name': 'Keep me', 'phone': '1' * 31})
        self.assertContains(response, 'aria-describedby="phone_error"')
        self.assertContains(response, 'id="phone_error"')
        self.assertContains(response, 'data-i18n-fr=')
        self.assertContains(response, 'Ensure this value has at most 30 characters')
        self.assertContains(response, 'value="Keep me"')

    def test_event_copy_is_excluded_from_workspace_translation(self):
        event = Event.objects.create(title='Settings', description='Cancel', date=timezone.now())
        self.client.force_login(self.user)
        response = self.client.get(f'/events/{event.pk}/')
        self.assertContains(response, '<title translate="no">Settings · Orionex</title>')
        self.assertContains(response, '<span translate="no">Cancel</span>')
        self.assertContains(response, f'data-workspace-shared="event-{event.pk}"')

    def test_sign_in_validation_is_bilingual_and_password_is_not_rendered(self):
        response = self.client.post('/login/', {'username': self.user.username, 'password': 'wrong-test-password'})
        self.assertContains(response, 'data-i18n-fr=')
        self.assertContains(response, 'id="sign-in-error"')
        self.assertNotContains(response, 'wrong-test-password')
