import shutil
import tempfile
from io import StringIO

from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.core.management import call_command
from django.test import override_settings
from rest_framework.test import APITestCase


class MLApiTests(APITestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("seed_demo", "--orders", "3500", "--seed", "42", stdout=StringIO())
        cls.user = get_user_model().objects.create_user("tester", password="x")

    def setUp(self):
        tmp = tempfile.mkdtemp()
        ov = override_settings(ML_ARTIFACTS_DIR=tmp)
        ov.enable()
        self.addCleanup(ov.disable)
        self.addCleanup(shutil.rmtree, tmp, ignore_errors=True)
        cache.clear()
        self.client.force_authenticate(user=self.user)

    def test_endpoints_return_503_before_training(self):
        for url in ("/api/v1/ml/forecast/", "/api/v1/ml/segments/"):
            r = self.client.get(url)
            self.assertEqual(r.status_code, 503, url)
            self.assertIn("python manage.py train_models", r.json()["detail"])
        r = self.client.post(
            "/api/v1/ml/delay/predict/", {"category": "toys"}, format="json"
        )
        self.assertEqual(r.status_code, 503)
        self.assertIn("train_models", r.json()["detail"])

    def test_endpoints_after_training(self):
        call_command("train_models", stdout=StringIO())

        fc = self.client.get("/api/v1/ml/forecast/")
        self.assertEqual(fc.status_code, 200)
        self.assertEqual(len(fc.json()["data"]["forecast"]), 30)
        self.assertIsNotNone(fc.json()["model"]["metrics"])

        seg = self.client.get("/api/v1/ml/segments/")
        self.assertEqual(seg.status_code, 200)
        self.assertGreaterEqual(len(seg.json()["data"]["clusters"]), 3)

        pred = self.client.post(
            "/api/v1/ml/delay/predict/",
            {
                "category": "toys",
                "seller_state": "SP",
                "customer_state": "BA",
                "weight_g": 900,
                "freight_value": 18,
            },
            format="json",
        )
        self.assertEqual(pred.status_code, 200)
        body = pred.json()["data"]
        self.assertTrue(0.0 <= body["probability"] <= 1.0)
        self.assertEqual(len(body["top_importances"]), 12)

    def test_delay_predict_validates_input(self):
        call_command("train_models", "--only", "delay", stdout=StringIO())
        r = self.client.post(
            "/api/v1/ml/delay/predict/", {"purchase_month": 99}, format="json"
        )
        self.assertEqual(r.status_code, 400)
