import datetime as dt
from io import StringIO

from django.core.cache import cache
from django.core.management import call_command
from django.db.models import F, Sum
from django.test import TestCase

from analytics import services
from analytics.services._common import EXCLUDED_STATUSES, LINE_TOTAL
from orders.models import Order, OrderItem, Review

EMPTY_START = dt.date(1990, 1, 1)
EMPTY_END = dt.date(1990, 3, 31)


class ServiceTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("seed_demo", "--orders", "1200", "--seed", "42", stdout=StringIO())
        cls.start = dt.date(2000, 1, 1)
        cls.end = dt.date.today()

    def setUp(self):
        cache.clear()

    # -- kpi_summary : exact values --------------------------------------

    def test_kpi_summary_matches_independent_aggregation(self):
        billable = Order.objects.in_period(self.start, self.end).exclude(
            status__in=EXCLUDED_STATUSES
        )
        exp_rev = OrderItem.objects.filter(order__in=billable).aggregate(
            v=Sum(LINE_TOTAL)
        )["v"]
        exp_orders = billable.count()
        exp_customers = (
            billable.values("customer__customer_unique_id").distinct().count()
        )

        out = services.kpi_summary(self.start, self.end)
        self.assertEqual(out["revenue"]["value"], round(float(exp_rev), 2))
        self.assertEqual(out["orders"]["value"], exp_orders)
        self.assertEqual(out["unique_customers"]["value"], exp_customers)
        self.assertEqual(
            out["aov"]["value"],
            round(out["revenue"]["value"] / exp_orders, 2),
        )

    def test_kpi_summary_has_deltas(self):
        out = services.kpi_summary(dt.date(2025, 7, 1), dt.date(2025, 9, 30))
        for block in out.values():
            self.assertIn("value", block)
            self.assertIn("delta_pct", block)

    # -- on-time rate : exact value ------------------------------------

    def test_on_time_rate_matches_independent_count(self):
        delivered = Order.objects.in_period(self.start, self.end).filter(
            status="delivered",
            delivered_at__isnull=False,
            estimated_delivery_at__isnull=False,
        )
        n = delivered.count()
        on_time = delivered.filter(
            delivered_at__lte=F("estimated_delivery_at")
        ).count()
        self.assertGreater(n, 0)
        out = services.delivery_kpis(self.start, self.end)
        self.assertEqual(out["on_time_rate"], round(on_time / n, 4))

    # -- revenue.py -------------------------------------------------------

    def test_revenue_timeseries_fills_every_day_with_ma7(self):
        out = services.revenue_timeseries(dt.date(2025, 6, 1), dt.date(2025, 6, 30))
        self.assertEqual(len(out["daily"]), 30)
        self.assertTrue(all("revenue_ma7" in d for d in out["daily"]))
        self.assertEqual(
            out["daily"][0]["revenue_ma7"], round(out["daily"][0]["revenue"], 2)
        )

    def test_category_breakdown_top_n_plus_other(self):
        out = services.category_breakdown(self.start, self.end, limit=5)
        self.assertLessEqual(len(out["categories"]), 6)
        self.assertEqual(out["categories"][-1]["category"], "Other")
        revs = [c["revenue"] for c in out["categories"][:-1]]
        self.assertEqual(revs, sorted(revs, reverse=True))

    def test_state_breakdown_sorted_and_has_aov(self):
        out = services.state_breakdown(self.start, self.end)
        self.assertGreater(len(out["states"]), 0)
        revs = [s["revenue"] for s in out["states"]]
        self.assertEqual(revs, sorted(revs, reverse=True))
        row = out["states"][0]
        self.assertAlmostEqual(row["aov"], round(row["revenue"] / row["orders"], 2), places=2)

    # -- delivery.py ----------------------------------------------------

    def test_delivery_distribution_counts_sum_to_total(self):
        out = services.delivery_distribution(self.start, self.end)
        delivered = Order.objects.filter(
            status="delivered", delivered_at__isnull=False
        ).count()
        self.assertEqual(out["total"], delivered)
        self.assertEqual(sum(b["count"] for b in out["buckets"]), delivered)

    def test_estimate_accuracy_buckets_cover_all_estimated(self):
        out = services.estimate_accuracy(self.start, self.end)
        labels = [b["bucket"] for b in out["buckets"]]
        self.assertEqual(
            labels, ["early", "on-time", "1-3 days late", "4-7 days late", "8+ days late"]
        )
        self.assertEqual(sum(b["count"] for b in out["buckets"]), out["total"])
        self.assertGreater(out["total"], 0)

    def test_delivery_state_breakdown_sorted_worst_first(self):
        out = services.delivery_state_breakdown(self.start, self.end)
        self.assertGreater(len(out["states"]), 0)
        rates = [s["on_time_rate"] for s in out["states"]]
        self.assertEqual(rates, sorted(rates))
        for s in out["states"]:
            self.assertTrue(0.0 <= s["on_time_rate"] <= 1.0)
            self.assertGreater(s["orders"], 0)

    def test_manifest_strip_shape(self):
        out = services.manifest_strip(self.start, self.end, days=30)
        self.assertEqual(len(out["days"]), 30)
        self.assertIn("period_on_time_rate", out)
        self.assertGreaterEqual(out["max_volume"], 1)
        for d in out["days"]:
            self.assertIn("above_average", d)

    # -- customers.py -------------------------------------------------

    def test_rfm_segments_partition_the_rfm_table(self):
        table = services.rfm_table(self.start, self.end)
        seg = services.rfm_segments(self.start, self.end)
        self.assertEqual(
            sum(s["customers"] for s in seg["segments"]),
            len(table["customers"]),
        )
        self.assertAlmostEqual(
            sum(s["revenue_share"] for s in seg["segments"]), 1.0, places=1
        )
        self.assertTrue(
            {s["segment"] for s in seg["segments"]}.issubset(set(services.customers.SEGMENT_ORDER))
        )

    def test_cohort_retention_first_offset_is_one(self):
        out = services.cohort_retention(self.start, self.end)
        self.assertGreater(len(out["cohorts"]), 0)
        for c in out["cohorts"]:
            self.assertEqual(c["retention"][0], 1.0)
            self.assertLessEqual(len(c["retention"]), out["max_offset"] + 1)

    # -- sellers.py -------------------------------------------------------

    def test_seller_leaderboard_pagination_and_sort(self):
        p1 = services.seller_leaderboard(
            self.start, self.end, page=1, page_size=10, sort="revenue"
        )
        self.assertEqual(len(p1["results"]), 10)
        revs = [r["revenue"] for r in p1["results"]]
        self.assertEqual(revs, sorted(revs, reverse=True))
        p2 = services.seller_leaderboard(
            self.start, self.end, page=2, page_size=10, sort="revenue"
        )
        self.assertNotEqual(
            p1["results"][0]["seller_id"], p2["results"][0]["seller_id"]
        )
        self.assertEqual(p1["total"], p2["total"])

    def test_seller_detail_matches_leaderboard_row(self):
        board = services.seller_leaderboard(self.start, self.end, page=1, page_size=1)
        row = board["results"][0]
        detail = services.seller_detail(row["seller_id"], self.start, self.end)
        self.assertTrue(detail["exists"])
        self.assertEqual(detail["summary"]["revenue"], row["revenue"])
        self.assertEqual(detail["summary"]["orders"], row["orders"])
        self.assertGreater(len(detail["monthly"]), 0)
        self.assertGreater(len(detail["categories"]), 0)

    # -- reviews.py ----------------------------------------------------

    def test_score_distribution_matches_review_count(self):
        out = services.score_distribution(self.start, self.end)
        self.assertEqual(out["total"], Review.objects.count())
        self.assertEqual(
            sum(s["count"] for s in out["scores"]), Review.objects.count()
        )
        self.assertTrue(1 <= out["avg"] <= 5)

    def test_score_trend_monthly(self):
        out = services.score_trend(self.start, self.end)
        self.assertGreater(len(out["monthly"]), 0)
        for row in out["monthly"]:
            self.assertTrue(1 <= row["avg_score"] <= 5)

    def test_delay_vs_score_is_the_headline_insight(self):
        out = services.delay_vs_score(self.start, self.end)
        self.assertLess(out["correlation"], 0)
        self.assertGreater(len(out["finding"]), 20)
        scored = {
            b["bucket"]: b["avg_score"]
            for b in out["buckets"]
            if b["avg_score"] is not None
        }
        self.assertLess(scored["8+ days late"], scored["5+ days early"])

    # -- empty-range safety : every public function --------------------

    def test_every_service_is_safe_on_an_empty_range(self):
        s, e = EMPTY_START, EMPTY_END
        results = {
            "kpi_summary": services.kpi_summary(s, e),
            "revenue_timeseries": services.revenue_timeseries(s, e),
            "category_breakdown": services.category_breakdown(s, e),
            "state_breakdown": services.state_breakdown(s, e),
            "delivery_kpis": services.delivery_kpis(s, e),
            "delivery_distribution": services.delivery_distribution(s, e),
            "delivery_state_breakdown": services.delivery_state_breakdown(s, e),
            "estimate_accuracy": services.estimate_accuracy(s, e),
            "manifest_strip": services.manifest_strip(s, e),
            "rfm_table": services.rfm_table(s, e),
            "rfm_segments": services.rfm_segments(s, e),
            "cohort_retention": services.cohort_retention(s, e),
            "seller_leaderboard": services.seller_leaderboard(s, e),
            "seller_detail": services.seller_detail("nope", s, e),
            "score_distribution": services.score_distribution(s, e),
            "score_trend": services.score_trend(s, e),
            "delay_vs_score": services.delay_vs_score(s, e),
        }
        for name, result in results.items():
            self.assertIsInstance(result, dict, name)

        self.assertEqual(results["kpi_summary"]["revenue"]["value"], 0.0)
        self.assertEqual(results["kpi_summary"]["orders"]["value"], 0)
        self.assertEqual(results["revenue_timeseries"]["monthly"], [])
        self.assertEqual(results["category_breakdown"]["categories"], [])
        self.assertEqual(results["state_breakdown"]["states"], [])
        self.assertEqual(results["delivery_kpis"]["on_time_rate"], 0.0)
        self.assertEqual(results["delivery_distribution"]["total"], 0)
        self.assertEqual(results["delivery_state_breakdown"]["states"], [])
        self.assertEqual(results["estimate_accuracy"]["total"], 0)
        self.assertEqual(results["rfm_table"]["customers"], [])
        self.assertEqual(results["rfm_segments"]["segments"], [])
        self.assertEqual(results["cohort_retention"]["cohorts"], [])
        self.assertEqual(results["seller_leaderboard"]["total"], 0)
        self.assertFalse(results["seller_detail"]["exists"])
        self.assertEqual(results["score_distribution"]["total"], 0)
        self.assertEqual(results["score_trend"]["monthly"], [])
        self.assertEqual(results["delay_vs_score"]["sample_size"], 0)

    def test_second_call_is_served_from_cache(self):
        first = services.kpi_summary(self.start, self.end)
        with self.assertNumQueries(0):
            second = services.kpi_summary(self.start, self.end)
        self.assertEqual(first, second)
