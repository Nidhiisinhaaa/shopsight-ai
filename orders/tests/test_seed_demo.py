from io import StringIO

from django.core.management import call_command
from django.test import TestCase

from catalog.models import Product, Seller
from orders.models import Order, OrderItem, Payment, Review


def _pearson(xs, ys):
    n = len(xs)
    mx, my = sum(xs) / n, sum(ys) / n
    num = sum((x - mx) * (y - my) for x, y in zip(xs, ys))
    dx = sum((x - mx) ** 2 for x in xs) ** 0.5
    dy = sum((y - my) ** 2 for y in ys) ** 0.5
    return num / (dx * dy) if dx and dy else 0.0


class SeedDemoTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("seed_demo", "--orders", "500", "--seed", "42", stdout=StringIO())

    def test_generates_full_fk_graph(self):
        self.assertEqual(Order.objects.count(), 500)
        self.assertGreater(Product.objects.count(), 0)
        self.assertGreater(Seller.objects.count(), 0)

        product_ids = set(Product.objects.values_list("pk", flat=True))
        seller_ids = set(Seller.objects.values_list("pk", flat=True))
        order_ids = set(Order.objects.values_list("pk", flat=True))

        for item in OrderItem.objects.all():
            self.assertIn(item.product_id, product_ids)
            self.assertIn(item.seller_id, seller_ids)
            self.assertIn(item.order_id, order_ids)
        self.assertEqual(
            Payment.objects.exclude(order_id__in=order_ids).count(), 0
        )
        self.assertEqual(
            Review.objects.exclude(order_id__in=order_ids).count(), 0
        )
        # every order has at least one item and one payment
        self.assertFalse(Order.objects.filter(items__isnull=True).exists())
        self.assertFalse(Order.objects.filter(payments__isnull=True).exists())

    def test_reviews_only_on_delivered_orders(self):
        non_delivered = Review.objects.exclude(order__status="delivered").count()
        self.assertEqual(non_delivered, 0)

    def test_delay_and_review_score_are_negatively_correlated(self):
        pairs = [
            (order.delay_days, review.score)
            for order in Order.objects.delivered().prefetch_related("reviews")
            for review in order.reviews.all()
            if order.delay_days is not None
        ]
        self.assertGreater(len(pairs), 50)
        r = _pearson([p[0] for p in pairs], [p[1] for p in pairs])
        self.assertLess(r, -0.15)

    def test_status_mix_has_canceled_and_unavailable(self):
        total = Order.objects.count()
        canceled = Order.objects.filter(status="canceled").count()
        unavailable = Order.objects.filter(status="unavailable").count()
        self.assertGreater(canceled, 0)
        self.assertGreater(unavailable, 0)
        self.assertLess(canceled / total, 0.15)

    def test_seed_is_deterministic(self):
        first = list(
            Order.objects.order_by("order_id").values_list("order_id", flat=True)
        )
        call_command(
            "seed_demo", "--orders", "500", "--seed", "42", stdout=StringIO()
        )
        second = list(
            Order.objects.order_by("order_id").values_list("order_id", flat=True)
        )
        self.assertEqual(first, second)
