import csv
import io
from io import StringIO

from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.core.management import call_command
from django.test import TestCase

Q = "?start=2025-06-01&end=2025-08-31"


class CsvExportTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("seed_demo", "--orders", "600", "--seed", "42", stdout=StringIO())
        cls.user = get_user_model().objects.create_user("tester", password="x")

    def setUp(self):
        cache.clear()
        self.client.force_login(self.user)

    def test_timeseries_csv_has_the_daily_rows(self):
        r = self.client.get("/api/v1/revenue/timeseries/" + Q + "&format=csv")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r["Content-Type"], "text/csv; charset=utf-8")
        self.assertIn("attachment", r["Content-Disposition"])
        rows = list(csv.DictReader(io.StringIO(r.content.decode())))
        self.assertGreater(len(rows), 20)
        self.assertIn("revenue", rows[0])
        self.assertIn("revenue_ma7", rows[0])

    def test_categories_csv(self):
        r = self.client.get("/api/v1/revenue/categories/" + Q + "&format=csv")
        self.assertEqual(r.status_code, 200)
        rows = list(csv.DictReader(io.StringIO(r.content.decode())))
        self.assertTrue(any(row["category"] for row in rows))

    def test_kpis_csv_is_a_single_flattened_row(self):
        r = self.client.get("/api/v1/kpis/" + Q + "&format=csv")
        self.assertEqual(r.status_code, 200)
        rows = list(csv.DictReader(io.StringIO(r.content.decode())))
        self.assertEqual(len(rows), 1)
        self.assertIn("revenue.value", rows[0])

    def test_csv_export_still_requires_auth(self):
        self.client.logout()
        r = self.client.get("/api/v1/revenue/categories/" + Q + "&format=csv")
        self.assertEqual(r.status_code, 403)  # DRF: not authenticated


class PdfReportTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("seed_demo", "--orders", "600", "--seed", "42", stdout=StringIO())
        cls.user = get_user_model().objects.create_user("tester", password="x")

    def setUp(self):
        cache.clear()
        self.client.force_login(self.user)

    def test_overview_report_is_a_pdf(self):
        r = self.client.get("/reports/overview.pdf" + Q)
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r["Content-Type"], "application/pdf")
        self.assertIn("attachment", r["Content-Disposition"])
        self.assertTrue(r.content.startswith(b"%PDF-"))
        self.assertGreater(len(r.content), 2000)

    def test_report_requires_login(self):
        self.client.logout()
        r = self.client.get("/reports/overview.pdf")
        self.assertEqual(r.status_code, 302)
