from io import StringIO

from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.test import SimpleTestCase, TestCase
from django.urls import reverse

from analytics.templatetags.manifest import manifest_strip

PAGES = [
    "dashboard:overview",
    "dashboard:delivery",
    "dashboard:customers",
    "dashboard:sellers",
    "dashboard:reviews",
]


class DashboardViewTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("seed_demo", "--orders", "300", "--seed", "42", stdout=StringIO())
        cls.user = get_user_model().objects.create_user("tester", password="x")

    def setUp(self):
        self.client.force_login(self.user)

    def test_pages_redirect_to_login_when_anonymous(self):
        self.client.logout()
        r = self.client.get(reverse("dashboard:overview"))
        self.assertEqual(r.status_code, 302)
        self.assertIn("/accounts/login/", r["Location"])

    def test_every_page_renders_the_shell(self):
        for name in PAGES:
            r = self.client.get(reverse(name))
            self.assertEqual(r.status_code, 200, name)
            self.assertContains(r, 'id="filter-bar"')
            self.assertContains(r, "chart-defaults.js")
            self.assertContains(r, 'class="eyebrow"')

    def test_active_nav_item_is_marked(self):
        r = self.client.get(reverse("dashboard:delivery"))
        self.assertContains(r, 'href="/delivery/" class="active"')

    def test_overview_renders_the_manifest_strip_server_side(self):
        r = self.client.get(reverse("dashboard:overview"))
        self.assertContains(r, 'class="manifest-strip"')
        self.assertContains(r, "<rect")

    def test_filter_bar_prefills_from_querystring(self):
        r = self.client.get(reverse("dashboard:overview") + "?state=SP")
        self.assertContains(r, '<option value="SP" selected>SP</option>')

    def test_bad_filter_does_not_500(self):
        r = self.client.get(reverse("dashboard:overview") + "?start=nonsense")
        self.assertEqual(r.status_code, 200)


class ManifestStripTagTests(SimpleTestCase):
    def test_renders_one_rect_per_day_with_meaning_colours(self):
        data = {
            "days": [
                {"date": "2026-08-01", "volume": 10, "above_average": True},
                {"date": "2026-08-02", "volume": 4, "above_average": False},
            ]
        }
        svg = manifest_strip(data)
        self.assertIn("<svg", svg)
        self.assertEqual(svg.count("<rect"), 2)
        self.assertIn("var(--teal)", svg)
        self.assertIn("var(--signal)", svg)

    def test_empty_data_renders_an_empty_svg(self):
        svg = manifest_strip({"days": []})
        self.assertIn("<svg", svg)
        self.assertNotIn("<rect", svg)

    def test_none_data_is_safe(self):
        svg = manifest_strip(None)
        self.assertIn("<svg", svg)
