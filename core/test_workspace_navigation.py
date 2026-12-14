from django.contrib.auth.models import User
from django.test import TestCase

from .models import Member


class WorkspaceNavigationTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.member = User.objects.create_user('workspace-member')
        Member.objects.create(user=cls.member)
        cls.admin = User.objects.create_user('workspace-admin', is_staff=True, is_superuser=True)

    def shell(self, response):
        self.assertContains(response, 'id="workspace-content"')
        self.assertContains(response, 'id="workspace-routes"')
        self.assertIn('no-store', response.headers['Cache-Control'])
        return response.context['workspace_shell']

    def test_header_menu_is_only_for_signed_out_visitors(self):
        self.assertContains(self.client.get('/about/'), 'id="public-navigation"')
        for user in (self.member, self.admin):
            self.client.force_login(user)
            for path in ('/home/', '/about/'):
                with self.subTest(user=user.username, path=path):
                    response = self.client.get(path)
                    self.assertNotContains(response, 'id="public-navigation"')
                    self.assertContains(response, 'id="workspace-sidebar"')
                    self.assertContains(response, 'class="mobile-bottom-nav"')

    def test_workspace_shell_matches_across_routes_and_differs_by_account(self):
        self.client.force_login(self.member)
        member_shell = self.shell(self.client.get('/home/'))
        for path in ('/profile/', '/activities/', '/resources/'):
            with self.subTest(path=path):
                self.assertEqual(self.shell(self.client.get(path)), member_shell)

        self.client.force_login(self.admin)
        admin_shell = self.shell(self.client.get('/manage/'))
        self.assertNotEqual(admin_shell, member_shell)
        self.assertEqual(self.shell(self.client.get('/members/')), admin_shell)

    def test_workspace_respects_existing_boundaries(self):
        self.assertRedirects(self.client.get('/profile/'), '/login/?next=/profile/')
        self.assertNotContains(self.client.get('/activities/'), 'id="workspace-routes"')
        self.client.force_login(self.member)
        self.assertNotContains(self.client.get('/about/'), 'id="workspace-routes"')
        self.assertNotContains(self.client.get('/members/'), 'id="workspace-content"', status_code=403)
