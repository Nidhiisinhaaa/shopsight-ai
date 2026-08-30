from io import StringIO

from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.test import TestCase
from django.urls import reverse


class AuthTests(TestCase):
    def test_login_page_renders_in_the_design_system(self):
        r = self.client.get(reverse("login"))
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, "Sign in")
        self.assertContains(r, "css/tokens.css")

    def test_dashboard_requires_login(self):
        r = self.client.get("/")
        self.assertEqual(r.status_code, 302)
        self.assertIn("/accounts/login/", r["Location"])

    def test_api_requires_login(self):
        r = self.client.get("/api/v1/kpis/")
        self.assertEqual(r.status_code, 403)

    def test_create_demo_user_command(self):
        out = StringIO()
        call_command("create_demo_user", stdout=out)
        self.assertIn("demo", out.getvalue())
        self.assertIn("demo1234", out.getvalue())
        user = get_user_model().objects.get(username="demo")
        self.assertTrue(user.check_password("demo1234"))
        self.assertTrue(user.is_active)

        # idempotent — a second run resets rather than errors
        call_command("create_demo_user", stdout=StringIO())
        self.assertEqual(get_user_model().objects.filter(username="demo").count(), 1)

    def test_demo_user_can_reach_the_dashboard(self):
        call_command("create_demo_user", stdout=StringIO())
        self.client.login(username="demo", password="demo1234")
        self.assertEqual(self.client.get("/").status_code, 200)
