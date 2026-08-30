from datetime import timedelta

from django.db.models import (
    Avg,
    Count,
    DurationField,
    ExpressionWrapper,
    F,
    Q,
)
from django.db.models.functions import TruncDate

from ._cache import cached
from ._common import base_orders, to_days

DELIVERY_DAYS = ExpressionWrapper(
    F("delivered_at") - F("purchased_at"), output_field=DurationField()
)
DELAY_DAYS = ExpressionWrapper(
    F("delivered_at") - F("estimated_delivery_at"), output_field=DurationField()
)

# (label, low, high) in days; high is exclusive, None means open-ended.
DISTRIBUTION_BUCKETS = [
    ("0-2", 0, 3),
    ("3-5", 3, 6),
    ("6-8", 6, 9),
    ("9-12", 9, 13),
    ("13-16", 13, 17),
    ("17-21", 17, 22),
    ("22-30", 22, 31),
    ("31+", 31, None),
]

ACCURACY_BUCKETS = [
    ("early", None, 0),
    ("on-time", 0, 1),
    ("1-3 days late", 1, 4),
    ("4-7 days late", 4, 8),
    ("8+ days late", 8, None),
]


def _delivered(start, end, state, category):
    return base_orders(start, end, state, category).delivered()


@cached
def delivery_kpis(start, end, state=None, category=None):
    """Average delivery days, on-time rate, average delay among late orders,
    and the worst-performing state by on-time rate."""
    qs = _delivered(start, end, state, category)
    if not qs.exists():
        return {
            "avg_delivery_days": 0.0,
            "on_time_rate": 0.0,
            "avg_delay_days_late": 0.0,
            "worst_state": None,
        }
    avg_dd = to_days(qs.aggregate(v=Avg(DELIVERY_DAYS))["v"])
    with_est = qs.filter(estimated_delivery_at__isnull=False)
    est_n = with_est.count()
    on_time = with_est.filter(delivered_at__lte=F("estimated_delivery_at")).count()
    late = with_est.filter(delivered_at__gt=F("estimated_delivery_at"))
    return {
        "avg_delivery_days": round(avg_dd, 2),
        "on_time_rate": round(on_time / est_n, 4) if est_n else 0.0,
        "avg_delay_days_late": round(
            to_days(late.aggregate(v=Avg(DELAY_DAYS))["v"]), 2
        ),
        "worst_state": _worst_state(with_est),
    }


def _worst_state(with_est, min_orders=20):
    worst = None
    for r in (
        with_est.values("customer__state").annotate(
            n=Count("pk"),
            on_time=Count(
                "pk", filter=Q(delivered_at__lte=F("estimated_delivery_at"))
            ),
        )
    ):
        if r["n"] < min_orders:
            continue
        rate = r["on_time"] / r["n"]
        if worst is None or rate < worst["on_time_rate"]:
            worst = {
                "state": r["customer__state"] or "??",
                "on_time_rate": round(rate, 4),
                "orders": r["n"],
            }
    return worst


@cached
def delivery_state_breakdown(start, end, state=None, category=None, min_orders=1):
    """On-time rate, order count and average delivery days per customer state,
    sorted worst on-time rate first."""
    qs = (
        _delivered(start, end, state, category)
        .filter(estimated_delivery_at__isnull=False)
        .values("customer__state")
        .annotate(
            n=Count("pk"),
            on_time=Count(
                "pk", filter=Q(delivered_at__lte=F("estimated_delivery_at"))
            ),
            avg_dd=Avg(DELIVERY_DAYS),
        )
    )
    rows = [
        {
            "state": r["customer__state"] or "??",
            "orders": r["n"],
            "on_time_rate": round(r["on_time"] / r["n"], 4),
            "avg_delivery_days": round(to_days(r["avg_dd"]), 2),
        }
        for r in qs
        if r["n"] >= min_orders
    ]
    rows.sort(key=lambda x: x["on_time_rate"])
    return {"states": rows}


def _bucket_counts(qs, field, buckets):
    agg = {}
    keys = []
    for i, (label, lo, hi) in enumerate(buckets):
        key = f"b{i}"  # aggregate aliases can't contain spaces
        keys.append((key, label))
        cond = Q()
        if lo is not None:
            cond &= Q(**{f"{field}__gte": timedelta(days=lo)})
        if hi is not None:
            cond &= Q(**{f"{field}__lt": timedelta(days=hi)})
        agg[key] = Count("pk", filter=cond)
    row = qs.aggregate(**agg)
    total = sum(row.values())
    return [
        {
            "bucket": label,
            "count": row[key],
            "pct": round(row[key] / total * 100, 1) if total else 0.0,
        }
        for key, label in keys
    ], total


@cached
def delivery_distribution(start, end, state=None, category=None):
    """Histogram of delivery_days, bucketed."""
    qs = _delivered(start, end, state, category).annotate(dd=DELIVERY_DAYS)
    buckets, total = _bucket_counts(qs, "dd", DISTRIBUTION_BUCKETS)
    return {"buckets": buckets, "total": total}


@cached
def estimate_accuracy(start, end, state=None, category=None):
    """Actual vs estimated delivery, bucketed early / on-time / 1-3 / 4-7 / 8+."""
    qs = (
        _delivered(start, end, state, category)
        .filter(estimated_delivery_at__isnull=False)
        .annotate(delay=DELAY_DAYS)
    )
    buckets, total = _bucket_counts(qs, "delay", ACCURACY_BUCKETS)
    return {"buckets": buckets, "total": total}


@cached
def manifest_strip(start, end, state=None, category=None, days=30):
    """Per-day order volume and on-time rate for the last `days` days ending at
    `end` — the data behind the signature manifest-strip element."""
    window_start = end - timedelta(days=days - 1)
    orders = base_orders(window_start, end, state, category)

    volume = {
        r["d"]: r["n"]
        for r in orders.annotate(d=TruncDate("purchased_at"))
        .values("d")
        .annotate(n=Count("pk"))
    }
    delivered = {}
    for r in (
        orders.delivered()
        .filter(estimated_delivery_at__isnull=False)
        .annotate(d=TruncDate("purchased_at"))
        .values("d")
        .annotate(
            n=Count("pk"),
            on_time=Count(
                "pk", filter=Q(delivered_at__lte=F("estimated_delivery_at"))
            ),
        )
    ):
        delivered[r["d"]] = (r["n"], r["on_time"])

    total_n = sum(v[0] for v in delivered.values())
    total_ot = sum(v[1] for v in delivered.values())
    period_rate = total_ot / total_n if total_n else 0.0

    out = []
    day = window_start
    while day <= end:
        n, ot = delivered.get(day, (0, 0))
        rate = ot / n if n else None
        out.append(
            {
                "date": day.isoformat(),
                "volume": volume.get(day, 0),
                "on_time_rate": round(rate, 4) if rate is not None else None,
                "above_average": rate is not None and rate >= period_rate,
            }
        )
        day += timedelta(days=1)
    return {
        "days": out,
        "period_on_time_rate": round(period_rate, 4),
        "max_volume": max((d["volume"] for d in out), default=0),
    }
