import csv
import datetime as dt
import shutil
import tempfile
from io import StringIO
from pathlib import Path

from django.core.management import call_command
from django.test import TestCase

from catalog.models import Product, Seller
from orders.models import Customer, Order, OrderItem, Payment, Review


def write_csv(path, header, rows):
    with open(path, "w", newline="", encoding="utf-8") as fh:
        writer = csv.writer(fh)
        writer.writerow(header)
        writer.writerows(rows)


class LoadOlistTests(TestCase):
    def setUp(self):
        # These tests assert absolute row counts, so start from an empty slate
        # regardless of any session-scoped seed.
        for model in (Review, Payment, OrderItem, Order, Customer, Product, Seller):
            model.objects.all().delete()
        self.dir = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.dir, ignore_errors=True)
        self._build_fixtures()

    def _build_fixtures(self):
        d = self.dir
        write_csv(
            d / "olist_sellers_dataset.csv",
            ["seller_id", "seller_zip_code_prefix", "seller_city", "seller_state"],
            [["s1", "01001", "sao paulo", "SP"], ["s2", "20040", "rio de janeiro", "RJ"]],
        )
        write_csv(
            d / "product_category_name_translation.csv",
            ["product_category_name", "product_category_name_english"],
            [["beleza_saude", "health_beauty"]],
        )
        write_csv(
            d / "olist_products_dataset.csv",
            [
                "product_id", "product_category_name", "product_name_lenght",
                "product_description_lenght", "product_photos_qty", "product_weight_g",
                "product_length_cm", "product_height_cm", "product_width_cm",
            ],
            [
                ["p1", "beleza_saude", "40", "300", "2", "500", "20", "10", "15"],
                ["p2", "categoria_sem_traducao", "", "", "", "", "", "", ""],
            ],
        )
        write_csv(
            d / "olist_customers_dataset.csv",
            [
                "customer_id", "customer_unique_id", "customer_zip_code_prefix",
                "customer_city", "customer_state",
            ],
            [
                ["c1", "u1", "01002", "sao paulo", "SP"],
                ["c2", "u2", "30140", "belo horizonte", "MG"],
            ],
        )
        write_csv(
            d / "olist_orders_dataset.csv",
            [
                "order_id", "customer_id", "order_status", "order_purchase_timestamp",
                "order_approved_at", "order_delivered_carrier_date",
                "order_delivered_customer_date", "order_estimated_delivery_date",
            ],
            [
                ["o1", "c1", "delivered", "2017-05-01 10:00:00", "2017-05-01 11:00:00",
                 "2017-05-03 08:00:00", "2017-05-08 16:00:00", "2017-05-15 00:00:00"],
                # anomaly: delivered before carrier handoff
                ["o2", "c2", "delivered", "2017-06-01 10:00:00", "2017-06-01 12:00:00",
                 "2017-06-10 08:00:00", "2017-06-05 16:00:00", "2017-06-20 00:00:00"],
                # FK miss: customer cX absent
                ["o3", "cX", "shipped", "2017-07-01 10:00:00", "", "", "",
                 "2017-07-20 00:00:00"],
            ],
        )
        write_csv(
            d / "olist_order_items_dataset.csv",
            [
                "order_id", "order_item_id", "product_id", "seller_id",
                "shipping_limit_date", "price", "freight_value",
            ],
            [
                ["o1", "1", "p1", "s1", "2017-05-02 10:00:00", "50.00", "10.00"],
                ["o1", "2", "p1", "s1", "2017-05-02 10:00:00", "50.00", "10.00"],
                ["o2", "1", "p2", "s2", "2017-06-02 10:00:00", "80.00", "20.00"],
                ["o1", "3", "pX", "s1", "2017-05-02 10:00:00", "1.00", "1.00"],  # bad product
                ["oZ", "1", "p1", "s1", "2017-05-02 10:00:00", "1.00", "1.00"],  # bad order
            ],
        )
        write_csv(
            d / "olist_order_payments_dataset.csv",
            [
                "order_id", "payment_sequential", "payment_type",
                "payment_installments", "payment_value",
            ],
            [
                ["o1", "1", "credit_card", "3", "120.00"],
                ["o2", "1", "boleto", "1", "100.00"],
                ["oZ", "1", "voucher", "1", "5.00"],  # bad order
            ],
        )
        write_csv(
            d / "olist_order_reviews_dataset.csv",
            [
                "review_id", "order_id", "review_score", "review_comment_title",
                "review_comment_message", "review_creation_date",
                "review_answer_timestamp",
            ],
            [
                ["r1", "o1", "5", "", "otimo", "2017-05-09 00:00:00",
                 "2017-05-10 10:00:00"],
                ["r1", "o2", "1", "", "atrasou", "2017-06-06 00:00:00", ""],  # dup id
                ["r2", "oZ", "3", "", "", "2017-05-09 00:00:00", ""],  # bad order
            ],
        )
        # geolocation is present but not modeled
        write_csv(
            d / "olist_geolocation_dataset.csv",
            ["geolocation_zip_code_prefix", "geolocation_lat", "geolocation_lng"],
            [["01001", "-23.5", "-46.6"]],
        )

    def _load(self, *extra):
        call_command("load_olist", "--path", str(self.dir), *extra, stdout=StringIO())

    def test_loads_expected_counts_and_skips_bad_fk(self):
        out = StringIO()
        call_command("load_olist", "--path", str(self.dir), stdout=out)
        self.assertEqual(Seller.objects.count(), 2)
        self.assertEqual(Product.objects.count(), 2)
        self.assertEqual(Customer.objects.count(), 2)
        self.assertEqual(Order.objects.count(), 2)      # o3 dropped (missing customer)
        self.assertEqual(OrderItem.objects.count(), 3)  # pX + oZ dropped
        self.assertEqual(Payment.objects.count(), 2)    # oZ dropped
        self.assertEqual(Review.objects.count(), 1)     # dup + bad order dropped
        text = out.getvalue()
        self.assertIn("Read", text)
        self.assertIn("missing FK", text)

    def test_reports_carrier_anomaly(self):
        out = StringIO()
        call_command("load_olist", "--path", str(self.dir), stdout=out)
        self.assertIn("delivered_at earlier than carrier_handed_at", out.getvalue())
        # anomalous order is kept
        self.assertTrue(Order.objects.filter(pk="o2").exists())

    def test_category_translation_with_fallback(self):
        self._load()
        self.assertEqual(Product.objects.get(pk="p1").category_en, "health_beauty")
        self.assertEqual(
            Product.objects.get(pk="p2").category_en, "categoria_sem_traducao"
        )

    def test_timestamps_localized_to_sao_paulo(self):
        self._load()
        o1 = Order.objects.get(pk="o1")
        self.assertIsNotNone(o1.purchased_at.tzinfo)
        # 2017-05-01 10:00 in America/Sao_Paulo (UTC-3, no DST) == 13:00 UTC
        self.assertEqual(o1.purchased_at.astimezone(dt.timezone.utc).hour, 13)

    def test_rerun_is_idempotent(self):
        self._load()
        self._load()
        self.assertEqual(Order.objects.count(), 2)
        self.assertEqual(OrderItem.objects.count(), 3)
        self.assertEqual(Review.objects.count(), 1)

    def test_flush_clears_first(self):
        self._load()
        Seller.objects.create(seller_id="ghost", state="SP")
        self._load("--flush")
        self.assertFalse(Seller.objects.filter(pk="ghost").exists())
        self.assertEqual(Seller.objects.count(), 2)
