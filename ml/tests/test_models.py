import shutil
import tempfile
from io import StringIO

from django.core.cache import cache
from django.core.management import call_command
from django.test import TestCase, override_settings

from ml import delay, forecast, segmentation


class MLTrainingBase(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("seed_demo", "--orders", "3500", "--seed", "42", stdout=StringIO())

    def setUp(self):
        tmp = tempfile.mkdtemp()
        ov = override_settings(ML_ARTIFACTS_DIR=tmp)
        ov.enable()
        self.addCleanup(ov.disable)
        self.addCleanup(shutil.rmtree, tmp, ignore_errors=True)
        cache.clear()


class ForecastTests(MLTrainingBase):
    def test_beats_last_value_carry_forward(self):
        result = forecast.train()
        m = result["metrics"]
        self.assertLess(m["mae"], m["naive_mae"])
        self.assertEqual(m["holdout_days"], 60)
        self.assertGreater(result["row_count"], 300)

    def test_predict_returns_thirty_future_days(self):
        forecast.train()
        out = forecast.predict_forecast()
        self.assertEqual(len(out["forecast"]), 30)
        self.assertGreater(len(out["history"]), 300)
        self.assertTrue(all(p["revenue"] >= 0 for p in out["forecast"]))
        # forecast dates follow the history contiguously
        self.assertGreater(out["forecast"][0]["date"], out["history"][-1]["date"])


class SegmentationTests(MLTrainingBase):
    def test_chooses_k_by_silhouette_and_names_clusters(self):
        result = segmentation.train()
        self.assertTrue(3 <= result["metrics"]["k"] <= 8)
        self.assertGreater(result["metrics"]["silhouette"], 0)

        out = segmentation.predict_segments()
        self.assertEqual(len(out["clusters"]), result["metrics"]["k"])
        self.assertEqual(
            sum(c["size"] for c in out["clusters"]), out["total_customers"]
        )
        for c in out["clusters"]:
            self.assertIsInstance(c["segment"], str)
            self.assertGreater(len(c["segment"]), 0)


class DelayClassifierTests(MLTrainingBase):
    def test_beats_majority_class_on_f1(self):
        result = delay.train()
        m = result["metrics"]
        self.assertGreater(m["f1"], m["majority_f1"])
        self.assertGreater(m["roc_auc"], 0.55)
        self.assertEqual(len(m["top_importances"]), 12)

    def test_predict_returns_probability_in_range(self):
        delay.train()
        out = delay.predict_delay(
            {
                "category": "electronics",
                "seller_state": "SP",
                "customer_state": "AM",
                "weight_g": 2500,
                "freight_value": 55,
            }
        )
        self.assertTrue(0.0 <= out["probability"] <= 1.0)
        self.assertIn(
            out["risk_label"],
            ["low risk", "moderate risk", "elevated risk", "high risk"],
        )

    def test_missing_features_fall_back_to_defaults(self):
        delay.train()
        out = delay.predict_delay({"category": "toys"})
        self.assertTrue(0.0 <= out["probability"] <= 1.0)
