from math import ceil

from django.db.models import (
    Avg,
    Count,
    DurationField,
    ExpressionWrapper,
    F,
    Q,
    Sum,
)
from django.db.models.functions import TruncMonth

from ._cache import cached
from ._common import LINE_TOTAL, base_orders, money, to_days
from orders.models import OrderItem, Review

_DELIVERY_DAYS = ExpressionWrapper(
    F("order__delivered_at") - F("order__purchased_at"),
    output_field=DurationField(),
)
SORTABLE = {
    "revenue",
    "orders",
    "avg_review_score",
    "on_time_rate",
    "avg_delivery_days",
    "seller_id",
}


@cached
def seller_leaderboard(
    start,
    end,
    state=None,
    category=None,
    sort="revenue",
    descending=True,
    page=1,
    page_size=25,
):
    """Per-seller revenue, orders, avg review score, on-time rate and avg
    delivery days. Sortable and paginated."""
    base = base_orders(start, end, state, category)
    items = OrderItem.objects.filter(order__in=base)
    if category:
        items = items.filter(product__category_en=category)

    rows = {}
    for r in items.values("seller_id", "seller__state").annotate(
        revenue=Sum(LINE_TOTAL), orders=Count("order", distinct=True)
    ):
        rows[r["seller_id"]] = {
            "seller_id": r["seller_id"],
            "state": r["seller__state"],
            "revenue": money(r["revenue"]),
            "orders": r["orders"],
            "avg_review_score": None,
            "on_time_rate": None,
            "avg_delivery_days": None,
        }

    sort_key = sort if sort in SORTABLE else "revenue"
    if not rows:
        return {
            "results": [],
            "page": 1,
            "page_size": page_size,
            "total": 0,
            "num_pages": 1,
            "sort": sort_key,
            "descending": bool(descending),
        }

    for r in (
        Review.objects.filter(order__in=base)
        .values("order__items__seller_id")
        .annotate(avg=Avg("score"))
    ):
        sid = r["order__items__seller_id"]
        if sid in rows and r["avg"] is not None:
            rows[sid]["avg_review_score"] = round(r["avg"], 2)

    delivered = base.delivered().filter(estimated_delivery_at__isnull=False)
    for r in (
        OrderItem.objects.filter(order__in=delivered)
        .values("seller_id")
        .annotate(
            n=Count("order", distinct=True),
            on_time=Count(
                "order",
                distinct=True,
                filter=Q(
                    order__delivered_at__lte=F("order__estimated_delivery_at")
                ),
            ),
            avg_dd=Avg(_DELIVERY_DAYS),
        )
    ):
        sid = r["seller_id"]
        if sid in rows and r["n"]:
            rows[sid]["on_time_rate"] = round(r["on_time"] / r["n"], 4)
            rows[sid]["avg_delivery_days"] = round(to_days(r["avg_dd"]), 2)

    data = list(rows.values())
    present = [d for d in data if d[sort_key] is not None]
    missing = [d for d in data if d[sort_key] is None]
    present.sort(key=lambda d: d[sort_key], reverse=descending)
    ordered = present + missing

    total = len(ordered)
    page = max(1, int(page))
    page_size = max(1, min(int(page_size), 200))
    offset = (page - 1) * page_size
    return {
        "results": ordered[offset : offset + page_size],
        "page": page,
        "page_size": page_size,
        "total": total,
        "num_pages": max(1, ceil(total / page_size)),
        "sort": sort_key,
        "descending": bool(descending),
    }


@cached
def seller_detail(seller_id, start, end, state=None, category=None):
    """One seller's own monthly timeseries and category mix, plus a summary."""
    base = base_orders(start, end, state, category)
    items = OrderItem.objects.filter(order__in=base, seller_id=seller_id)
    if category:
        items = items.filter(product__category_en=category)

    agg = items.aggregate(revenue=Sum(LINE_TOTAL), orders=Count("order", distinct=True))
    orders = agg["orders"] or 0

    avg_score = (
        Review.objects.filter(
            order__in=base, order__items__seller_id=seller_id
        ).aggregate(v=Avg("score"))["v"]
    )
    delivered = (
        base.delivered()
        .filter(estimated_delivery_at__isnull=False, items__seller_id=seller_id)
        .distinct()
    )
    dn = delivered.count()
    on_time = delivered.filter(delivered_at__lte=F("estimated_delivery_at")).count()
    avg_dd = to_days(
        delivered.aggregate(
            v=Avg(
                ExpressionWrapper(
                    F("delivered_at") - F("purchased_at"),
                    output_field=DurationField(),
                )
            )
        )["v"]
    )

    monthly = [
        {
            "month": r["m"].strftime("%Y-%m"),
            "revenue": money(r["revenue"]),
            "orders": r["orders"],
        }
        for r in items.annotate(m=TruncMonth("order__purchased_at"))
        .values("m")
        .annotate(revenue=Sum(LINE_TOTAL), orders=Count("order", distinct=True))
        .order_by("m")
    ]
    categories = [
        {
            "category": r["product__category_en"] or "unknown",
            "revenue": money(r["revenue"]),
            "orders": r["orders"],
        }
        for r in items.values("product__category_en")
        .annotate(revenue=Sum(LINE_TOTAL), orders=Count("order", distinct=True))
        .order_by("-revenue")
    ]
    state_val = items.values_list("seller__state", flat=True).first()

    return {
        "seller_id": seller_id,
        "state": state_val,
        "exists": orders > 0,
        "summary": {
            "revenue": money(agg["revenue"]),
            "orders": orders,
            "avg_review_score": round(avg_score, 2) if avg_score is not None else None,
            "on_time_rate": round(on_time / dn, 4) if dn else None,
            "avg_delivery_days": round(avg_dd, 2) if dn else None,
        },
        "monthly": monthly,
        "categories": categories,
    }
