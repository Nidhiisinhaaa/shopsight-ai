import datetime as dt
from io import StringIO

from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.core.management import call_command
from django.db.models import Max
from rest_framework.test import APITestCase

from analytics import services
from orders.models import Order

Q = "?start=2025-06-01&end=2025-08-31"
FILTERS = {
    "start": dt.date(2025, 6, 1),
    "end": dt.date(2025, 8, 31),
    "state": None,
    "category": None,
}

# url -> callable(filters) -> the service result the endpoint must echo
SNAPSHOTS = {
    "/api/v1/kpis/": lambda f: services.kpi_summary(**f),
    "/api/v1/revenue/timeseries/": lambda f: services.revenue_timeseries(**f),
    "/api/v1/revenue/categories/": lambda f: services.category_breakdown(**f),
    "/api/v1/revenue/states/": lambda f: services.state_breakdown(**f),
    "/api/v1/delivery/kpis/": lambda f: services.delivery_kpis(**f),
    "/api/v1/delivery/distribution/": lambda f: services.delivery_distribution(**f),
    "/api/v1/delivery/states/": lambda f: services.delivery_state_breakdown(**f),
    "/api/v1/delivery/accuracy/": lambda f: services.estimate_accuracy(**f),
    "/api/v1/delivery/manifest-strip/": lambda f: services.manifest_strip(**f, days=30),
    "/api/v1/customers/rfm-segments/": lambda f: services.rfm_segments(**f),
    "/api/v1/customers/cohorts/": lambda f: services.cohort_retention(**f),
    "/api/v1/reviews/distribution/": lambda f: services.score_distribution(**f),
    "/api/v1/reviews/delay-impact/": lambda f: services.delay_vs_score(**f),
}


class ApiTests(APITestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("seed_demo", "--orders", "800", "--seed", "42", stdout=StringIO())
        cls.user = get_user_model().objects.create_user("tester", password="x")

    def setUp(self):
        cache.clear()  # resets service cache and the anon throttle bucket
        self.client.force_authenticate(user=self.user)

    def test_endpoints_require_authentication(self):
        self.client.force_authenticate(user=None)
        self.assertEqual(self.client.get("/api/v1/kpis/").status_code, 403)

    def test_every_endpoint_returns_200_with_the_envelope(self):
        for url in SNAPSHOTS:
            r = self.client.get(url + Q)
            self.assertEqual(r.status_code, 200, url)
            self.assertEqual(set(r.data), {"filters", "data"}, url)
            self.assertEqual(
                set(r.data["filters"]), {"start", "end", "state", "category"}, url
            )
            self.assertIsInstance(r.data["data"], dict, url)

    def test_each_endpoint_matches_its_service(self):
        for url, svc in SNAPSHOTS.items():
            r = self.client.get(url + Q)
            self.assertEqual(r.data["data"], svc(dict(FILTERS)), url)

    def test_default_range_is_last_90_days_present_in_the_data(self):
        r = self.client.get("/api/v1/kpis/")
        hi = Order.objects.aggregate(m=Max("purchased_at"))["m"].date()
        self.assertEqual(r.data["filters"]["end"], hi.isoformat())
        self.assertEqual(
            r.data["filters"]["start"], (hi - dt.timedelta(days=89)).isoformat()
        )

    def test_applied_filters_are_echoed_back(self):
        r = self.client.get("/api/v1/kpis/?start=2025-06-01&end=2025-06-30&state=sp")
        self.assertEqual(r.data["filters"]["start"], "2025-06-01")
        self.assertEqual(r.data["filters"]["end"], "2025-06-30")
        self.assertEqual(r.data["filters"]["state"], "SP")

    def test_invalid_date_returns_400_not_500(self):
        r = self.client.get("/api/v1/kpis/?start=not-a-date")
        self.assertEqual(r.status_code, 400)
        self.assertIn("start", r.data)

    def test_start_after_end_returns_400(self):
        r = self.client.get("/api/v1/kpis/?start=2026-01-01&end=2025-01-01")
        self.assertEqual(r.status_code, 400)

    def test_bad_state_returns_400(self):
        r = self.client.get("/api/v1/kpis/?state=XXX")
        self.assertEqual(r.status_code, 400)

    def test_sellers_list_is_paginated_sortable_and_snapshots(self):
        r = self.client.get(
            "/api/v1/sellers/" + Q + "&page=1&page_size=10&sort=revenue"
        )
        self.assertEqual(r.status_code, 200)
        data = r.data["data"]
        self.assertEqual(len(data["results"]), 10)
        revs = [row["revenue"] for row in data["results"]]
        self.assertEqual(revs, sorted(revs, reverse=True))
        self.assertEqual(
            data,
            services.seller_leaderboard(
                **dict(FILTERS),
                sort="revenue",
                descending=True,
                page=1,
                page_size=10,
            ),
        )

    def test_sellers_second_page_differs(self):
        p1 = self.client.get("/api/v1/sellers/" + Q + "&page=1&page_size=5").data["data"]
        p2 = self.client.get("/api/v1/sellers/" + Q + "&page=2&page_size=5").data["data"]
        self.assertNotEqual(
            p1["results"][0]["seller_id"], p2["results"][0]["seller_id"]
        )
        self.assertEqual(p1["total"], p2["total"])

    def test_seller_detail_snapshots(self):
        board = self.client.get("/api/v1/sellers/" + Q + "&page_size=1").data["data"]
        sid = board["results"][0]["seller_id"]
        r = self.client.get(f"/api/v1/sellers/{sid}/" + Q)
        self.assertEqual(r.status_code, 200)
        self.assertTrue(r.data["data"]["exists"])
        self.assertEqual(
            r.data["data"], services.seller_detail(sid, **dict(FILTERS))
        )

    def test_manifest_strip_days_param(self):
        r = self.client.get("/api/v1/delivery/manifest-strip/" + Q + "&days=14")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(len(r.data["data"]["days"]), 14)

    def test_schema_and_docs_are_served(self):
        self.assertEqual(self.client.get("/api/schema/").status_code, 200)
        self.assertEqual(self.client.get("/api/docs/").status_code, 200)
