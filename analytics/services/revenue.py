from datetime import timedelta

from django.db.models import Count, Sum
from django.db.models.functions import TruncDate, TruncMonth

from ._cache import cached
from ._common import (
    LINE_TOTAL,
    base_orders,
    money,
    pct_delta,
    previous_period,
    scoped_items,
)

TOP_N_CATEGORIES = 8


def _totals(start, end, state, category):
    orders = base_orders(start, end, state, category)
    items = scoped_items(start, end, state, category)
    revenue = money(items.aggregate(v=Sum(LINE_TOTAL))["v"])
    order_count = orders.count()
    customers = (
        orders.values("customer__customer_unique_id").distinct().count()
    )
    aov = round(revenue / order_count, 2) if order_count else 0.0
    return {"revenue": revenue, "orders": order_count, "aov": aov, "customers": customers}


@cached
def kpi_summary(start, end, state=None, category=None):
    """Total revenue, orders, AOV and unique customers, each with a percent
    delta versus the previous equal-length period."""
    cur = _totals(start, end, state, category)
    prev = _totals(*previous_period(start, end), state, category)
    return {
        "revenue": {"value": cur["revenue"], "delta_pct": pct_delta(cur["revenue"], prev["revenue"])},
        "orders": {"value": cur["orders"], "delta_pct": pct_delta(cur["orders"], prev["orders"])},
        "aov": {"value": cur["aov"], "delta_pct": pct_delta(cur["aov"], prev["aov"])},
        "unique_customers": {
            "value": cur["customers"],
            "delta_pct": pct_delta(cur["customers"], prev["customers"]),
        },
    }


@cached
def revenue_timeseries(start, end, state=None, category=None):
    """Daily and monthly revenue/order series; daily carries a trailing
    7-day moving average of revenue."""
    items = scoped_items(start, end, state, category)

    by_day = {
        r["d"]: r
        for r in (
            items.annotate(d=TruncDate("order__purchased_at"))
            .values("d")
            .annotate(revenue=Sum(LINE_TOTAL), orders=Count("order", distinct=True))
        )
    }
    daily = []
    day = start
    while day <= end:
        r = by_day.get(day)
        daily.append(
            {
                "date": day.isoformat(),
                "revenue": money(r["revenue"]) if r else 0.0,
                "orders": r["orders"] if r else 0,
            }
        )
        day += timedelta(days=1)
    for i, row in enumerate(daily):
        window = daily[max(0, i - 6) : i + 1]
        row["revenue_ma7"] = round(sum(w["revenue"] for w in window) / len(window), 2)

    monthly = [
        {
            "month": r["m"].strftime("%Y-%m"),
            "revenue": money(r["revenue"]),
            "orders": r["orders"],
        }
        for r in (
            items.annotate(m=TruncMonth("order__purchased_at"))
            .values("m")
            .annotate(revenue=Sum(LINE_TOTAL), orders=Count("order", distinct=True))
            .order_by("m")
        )
    ]
    return {"daily": daily, "monthly": monthly}


@cached
def category_breakdown(start, end, state=None, category=None, limit=TOP_N_CATEGORIES):
    """Revenue and order count per category: the top `limit` plus an
    aggregated "Other" row. The `category` filter is intentionally ignored —
    this function *is* the category dimension."""
    rows = list(
        scoped_items(start, end, state, None)
        .values("product__category_en")
        .annotate(revenue=Sum(LINE_TOTAL), orders=Count("order", distinct=True))
        .order_by("-revenue")
    )
    out = [
        {
            "category": r["product__category_en"] or "unknown",
            "revenue": money(r["revenue"]),
            "orders": r["orders"],
        }
        for r in rows[:limit]
    ]
    rest = rows[limit:]
    if rest:
        out.append(
            {
                "category": "Other",
                "revenue": money(sum((r["revenue"] or 0) for r in rest)),
                "orders": sum(r["orders"] for r in rest),
            }
        )
    return {"categories": out}


@cached
def state_breakdown(start, end, state=None, category=None):
    """Revenue, orders and AOV per customer state, richest first. The `state`
    filter is intentionally ignored — this function *is* the state dimension."""
    rows = (
        scoped_items(start, end, None, category)
        .values("order__customer__state")
        .annotate(revenue=Sum(LINE_TOTAL), orders=Count("order", distinct=True))
        .order_by("-revenue")
    )
    out = []
    for r in rows:
        rev, n = money(r["revenue"]), r["orders"]
        out.append(
            {
                "state": r["order__customer__state"] or "??",
                "revenue": rev,
                "orders": n,
                "aov": round(rev / n, 2) if n else 0.0,
            }
        )
    return {"states": out}
