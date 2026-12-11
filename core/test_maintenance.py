from django.test import Client, SimpleTestCase, override_settings


class MaintenanceTests(SimpleTestCase):
    @override_settings(ORIONEX_MAINTENANCE_MODE=True)
    def test_one_uncached_page_replaces_routes_before_sessions_and_submissions(self):
        client = Client(enforce_csrf_checks=True)
        client.cookies["sessionid"] = "existing-session"
        homepage = client.get("/")
        self.assertContains(homepage, "De retour bientôt", status_code=503)
        self.assertContains(homepage, "We’ll be back soon", status_code=503)
        self.assertIn("no-store", homepage.headers["Cache-Control"])
        self.assertEqual(homepage.headers["Retry-After"], "3600")
        self.assertFalse(homepage.cookies)

        for method, path in [
            (client.get, "/admin/"),
            (client.get, "/profile/"),
            (client.get, "/privacy/"),
            (client.get, "/resources/1/file/"),
            (client.get, "/static/core/site.css"),
            (client.get, "/missing/"),
            (client.post, "/apply/"),
            (client.post, "/register/"),
            (client.post, "/scan/mark/"),
        ]:
            with self.subTest(path=path):
                response = method(path)
                self.assertEqual(response.status_code, 503)
                self.assertEqual(response.content, homepage.content)

        worker = client.get("/sw.js")
        self.assertContains(worker, "caches.delete(key)")
        self.assertTrue(worker.headers["Content-Type"].startswith("application/javascript"))
        self.assertIn("no-store", worker.headers["Cache-Control"])

    @override_settings(ORIONEX_MAINTENANCE_MODE=False)
    def test_reopening_restores_normal_routes_and_worker(self):
        self.assertContains(self.client.get("/login/"), "Sign in")
        self.assertContains(self.client.get("/sw.js"), "orionex-v4-static")
