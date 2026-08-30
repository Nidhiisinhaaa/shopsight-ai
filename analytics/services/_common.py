"""Shared query helpers for the service layer. No views, no request objects."""

from datetime import timedelta

from django.db.models import DecimalField, ExpressionWrapper, F

from orders.models import Order, OrderItem

# Orders that never contribute to revenue / analytics.
EXCLUDED_STATUSES = ("canceled", "unavailable")

# price + freight for a single order line (OrderItem queryset context).
LINE_TOTAL = ExpressionWrapper(
    F("price") + F("freight_value"),
    output_field=DecimalField(max_digits=14, decimal_places=2),
)

# Same, reached from an Order queryset via the reverse `items` relation.
ORDER_LINE_TOTAL = ExpressionWrapper(
    F("items__price") + F("items__freight_value"),
    output_field=DecimalField(max_digits=14, decimal_places=2),
)


def base_orders(start, end, state=None, category=None):
    """Orders in [start, end] (inclusive) after the shared filter bar.

    `category` restricts to orders that contain at least one line in that
    category; `state` filters on the customer's state.
    """
    qs = Order.objects.in_period(start, end).exclude(status__in=EXCLUDED_STATUSES)
    if state:
        qs = qs.filter(customer__state=state)
    if category:
        qs = qs.filter(items__product__category_en=category).distinct()
    return qs


def scoped_items(start, end, state=None, category=None):
    """OrderItem rows belonging to `base_orders`, category-filtered when asked."""
    items = OrderItem.objects.filter(
        order__in=base_orders(start, end, state, category)
    )
    if category:
        items = items.filter(product__category_en=category)
    return items


def previous_period(start, end):
    """The equal-length window ending the day before `start`."""
    span = (end - start).days
    prev_end = start - timedelta(days=1)
    return prev_end - timedelta(days=span), prev_end


def money(value):
    return round(float(value or 0), 2)


def pct_delta(current, previous):
    if not previous:
        return None
    return round((current - previous) / previous * 100, 1)


def to_days(value):
    """Normalize a DurationField aggregate (timedelta or raw microseconds) to days."""
    if value is None:
        return 0.0
    if hasattr(value, "total_seconds"):
        return value.total_seconds() / 86400
    return float(value) / 86_400_000_000
