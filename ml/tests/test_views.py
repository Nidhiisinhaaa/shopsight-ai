from io import StringIO

from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.test import TestCase
from django.urls import reverse


class InsightsViewTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("seed_demo", "--orders", "300", "--seed", "42", stdout=StringIO())
        cls.user = get_user_model().objects.create_user("tester", password="x")

    def setUp(self):
        self.client.force_login(self.user)

    def test_page_renders_without_trained_models(self):
        r = self.client.get(reverse("ml:insights"))
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, "Revenue forecast")
        self.assertContains(r, "Customer segments")
        self.assertContains(r, "Delivery delay risk")
        self.assertContains(r, 'id="delay-form"')

    def test_insights_has_no_filter_bar(self):
        r = self.client.get(reverse("ml:insights"))
        self.assertNotContains(r, 'id="filter-bar"')

    def test_rail_marks_insights_active(self):
        r = self.client.get(reverse("ml:insights"))
        self.assertContains(r, 'href="/insights/" class="active"')
