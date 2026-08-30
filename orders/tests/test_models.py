import datetime as dt
from decimal import Decimal

from django.test import TestCase
from django.utils import timezone

from catalog.models import Product, Seller
from orders.models import Customer, Order, OrderItem


def aware(year, month, day, hour=12):
    """Timezone-aware datetime at noon, safe from any DST/date-boundary shift."""
    return timezone.make_aware(dt.datetime(year, month, day, hour, 0, 0))


def make_customer(pk="cust1", state="SP"):
    return Customer.objects.create(
        customer_id=pk,
        customer_unique_id=f"u-{pk}",
        zip_prefix="01000",
        city="Sao Paulo",
        state=state,
    )


class ComputedPropertyTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.customer = make_customer()
        cls.product = Product.objects.create(
            product_id="prod1", category="cama_mesa_banho", category_en="bed_bath_table"
        )
        cls.seller = Seller.objects.create(seller_id="sell1", state="SP")
        cls.t0 = aware(2024, 3, 1)

    def _order(self, **kwargs):
        defaults = dict(
            order_id="o1",
            customer=self.customer,
            status=Order.Status.DELIVERED,
            purchased_at=self.t0,
        )
        defaults.update(kwargs)
        return Order.objects.create(**defaults)

    def test_delivery_days(self):
        o = self._order(delivered_at=self.t0 + dt.timedelta(days=3))
        self.assertEqual(o.delivery_days, 3.0)

    def test_delivery_days_fractional(self):
        o = self._order(delivered_at=self.t0 + dt.timedelta(days=2, hours=12))
        self.assertEqual(o.delivery_days, 2.5)

    def test_delivery_days_none_when_not_delivered(self):
        o = self._order(delivered_at=None)
        self.assertIsNone(o.delivery_days)

    def test_delay_days_positive_when_late(self):
        o = self._order(
            delivered_at=self.t0 + dt.timedelta(days=10),
            estimated_delivery_at=self.t0 + dt.timedelta(days=7),
        )
        self.assertEqual(o.delay_days, 3.0)

    def test_delay_days_negative_when_early(self):
        o = self._order(
            delivered_at=self.t0 + dt.timedelta(days=5),
            estimated_delivery_at=self.t0 + dt.timedelta(days=7),
        )
        self.assertEqual(o.delay_days, -2.0)

    def test_delay_days_none_without_estimate(self):
        o = self._order(
            delivered_at=self.t0 + dt.timedelta(days=5), estimated_delivery_at=None
        )
        self.assertIsNone(o.delay_days)

    def test_delay_days_none_without_delivery(self):
        o = self._order(
            delivered_at=None, estimated_delivery_at=self.t0 + dt.timedelta(days=7)
        )
        self.assertIsNone(o.delay_days)

    def test_is_late_true(self):
        o = self._order(
            delivered_at=self.t0 + dt.timedelta(days=8),
            estimated_delivery_at=self.t0 + dt.timedelta(days=7),
        )
        self.assertIs(o.is_late, True)

    def test_is_late_false_when_on_time(self):
        o = self._order(
            delivered_at=self.t0 + dt.timedelta(days=7),
            estimated_delivery_at=self.t0 + dt.timedelta(days=7),
        )
        self.assertIs(o.is_late, False)

    def test_is_late_none_when_undeterminable(self):
        o = self._order(delivered_at=None)
        self.assertIsNone(o.is_late)

    def test_total_value_sums_price_and_freight(self):
        o = self._order()
        OrderItem.objects.create(
            order=o, item_seq=1, product=self.product, seller=self.seller,
            price=Decimal("100.00"), freight_value=Decimal("15.50"),
        )
        OrderItem.objects.create(
            order=o, item_seq=2, product=self.product, seller=self.seller,
            price=Decimal("20.00"), freight_value=Decimal("4.50"),
        )
        self.assertEqual(o.total_value, Decimal("140.00"))

    def test_total_value_zero_without_items(self):
        o = self._order()
        self.assertEqual(o.total_value, Decimal("0.00"))


class OrderManagerTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        c = make_customer()
        cls.jan = aware(2024, 1, 15)
        cls.feb = aware(2024, 2, 15)
        Order.objects.create(
            order_id="d1", customer=c, status=Order.Status.DELIVERED,
            purchased_at=cls.jan, delivered_at=cls.jan + dt.timedelta(days=5),
        )
        Order.objects.create(
            order_id="d2", customer=c, status=Order.Status.DELIVERED,
            purchased_at=cls.feb, delivered_at=None,
        )
        Order.objects.create(
            order_id="s1", customer=c, status=Order.Status.SHIPPED,
            purchased_at=cls.feb,
        )

    def test_delivered_excludes_shipped_and_null_delivered_at(self):
        # scoped to this class's customer so a shared/seeded DB can't leak in
        ids = set(
            Order.objects.delivered()
            .filter(customer_id="cust1")
            .values_list("order_id", flat=True)
        )
        self.assertEqual(ids, {"d1"})

    def test_in_period_filters_by_purchase_date(self):
        ids = set(
            Order.objects.in_period(dt.date(2024, 1, 1), dt.date(2024, 1, 31))
            .values_list("order_id", flat=True)
        )
        self.assertEqual(ids, {"d1"})

    def test_in_period_bounds_are_inclusive(self):
        ids = set(
            Order.objects.in_period(dt.date(2024, 1, 15), dt.date(2024, 2, 15))
            .values_list("order_id", flat=True)
        )
        self.assertEqual(ids, {"d1", "d2", "s1"})

    def test_delivered_and_in_period_chain(self):
        ids = set(
            Order.objects.delivered()
            .in_period(dt.date(2024, 1, 1), dt.date(2024, 2, 28))
            .values_list("order_id", flat=True)
        )
        self.assertEqual(ids, {"d1"})
