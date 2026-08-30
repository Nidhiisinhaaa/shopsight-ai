from decimal import Decimal

from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models


class Customer(models.Model):
    customer_id = models.CharField(max_length=32, primary_key=True)
    customer_unique_id = models.CharField(max_length=32, db_index=True)
    zip_prefix = models.CharField(max_length=10, blank=True)
    city = models.CharField(max_length=128, blank=True)
    state = models.CharField(max_length=2, blank=True, db_index=True)

    class Meta:
        ordering = ["customer_id"]

    def __str__(self):
        return self.customer_id


class OrderQuerySet(models.QuerySet):
    def delivered(self):
        return self.filter(
            status=Order.Status.DELIVERED, delivered_at__isnull=False
        )

    def in_period(self, start, end):
        """Orders purchased between the `start` and `end` dates, both inclusive."""
        return self.filter(
            purchased_at__date__gte=start, purchased_at__date__lte=end
        )


class Order(models.Model):
    class Status(models.TextChoices):
        DELIVERED = "delivered", "Delivered"
        SHIPPED = "shipped", "Shipped"
        CANCELED = "canceled", "Canceled"
        UNAVAILABLE = "unavailable", "Unavailable"
        INVOICED = "invoiced", "Invoiced"
        PROCESSING = "processing", "Processing"
        CREATED = "created", "Created"
        APPROVED = "approved", "Approved"

    order_id = models.CharField(max_length=32, primary_key=True)
    customer = models.ForeignKey(
        Customer, on_delete=models.CASCADE, related_name="orders"
    )
    status = models.CharField(max_length=16, choices=Status.choices, db_index=True)
    purchased_at = models.DateTimeField(db_index=True)
    approved_at = models.DateTimeField(null=True, blank=True)
    carrier_handed_at = models.DateTimeField(null=True, blank=True)
    delivered_at = models.DateTimeField(null=True, blank=True)
    estimated_delivery_at = models.DateTimeField(null=True, blank=True)

    objects = OrderQuerySet.as_manager()

    class Meta:
        ordering = ["-purchased_at"]

    def __str__(self):
        return self.order_id

    @property
    def delivery_days(self):
        if self.delivered_at is None:
            return None
        return (self.delivered_at - self.purchased_at).total_seconds() / 86400

    @property
    def delay_days(self):
        if self.delivered_at is None or self.estimated_delivery_at is None:
            return None
        return (self.delivered_at - self.estimated_delivery_at).total_seconds() / 86400

    @property
    def is_late(self):
        # None when we cannot tell (not delivered, or no estimate on file).
        delay = self.delay_days
        if delay is None:
            return None
        return delay > 0

    @property
    def total_value(self):
        total = self.items.aggregate(
            total=models.Sum(models.F("price") + models.F("freight_value"))
        )["total"]
        return total if total is not None else Decimal("0.00")


class OrderItem(models.Model):
    order = models.ForeignKey(
        Order, on_delete=models.CASCADE, related_name="items"
    )
    item_seq = models.PositiveSmallIntegerField()
    product = models.ForeignKey(
        "catalog.Product", on_delete=models.PROTECT, related_name="order_items"
    )
    seller = models.ForeignKey(
        "catalog.Seller", on_delete=models.PROTECT, related_name="order_items"
    )
    shipping_limit_at = models.DateTimeField(null=True, blank=True)
    price = models.DecimalField(max_digits=10, decimal_places=2)
    freight_value = models.DecimalField(max_digits=10, decimal_places=2)

    class Meta:
        unique_together = ("order", "item_seq")
        ordering = ["order", "item_seq"]

    def __str__(self):
        return f"{self.order_id}#{self.item_seq}"


class Payment(models.Model):
    order = models.ForeignKey(
        Order, on_delete=models.CASCADE, related_name="payments"
    )
    seq = models.PositiveSmallIntegerField()
    payment_type = models.CharField(max_length=20)
    installments = models.PositiveSmallIntegerField(default=1)
    value = models.DecimalField(max_digits=10, decimal_places=2)

    class Meta:
        unique_together = ("order", "seq")
        ordering = ["order", "seq"]

    def __str__(self):
        return f"{self.order_id} pay {self.seq}"


class Review(models.Model):
    review_id = models.CharField(max_length=32, primary_key=True)
    order = models.ForeignKey(
        Order, on_delete=models.CASCADE, related_name="reviews"
    )
    score = models.PositiveSmallIntegerField(
        db_index=True, validators=[MinValueValidator(1), MaxValueValidator(5)]
    )
    title = models.CharField(max_length=255, blank=True)
    message = models.TextField(blank=True)
    created_at = models.DateTimeField(null=True, blank=True)
    answered_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.review_id} ({self.score}★)"
