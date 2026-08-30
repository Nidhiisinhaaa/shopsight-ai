from django.db.models import (
    Avg,
    Count,
    DurationField,
    ExpressionWrapper,
    F,
)
from django.db.models.functions import TruncMonth

from ._cache import cached
from ._common import base_orders, to_days
from orders.models import Review

_DELAY = ExpressionWrapper(
    F("order__delivered_at") - F("order__estimated_delivery_at"),
    output_field=DurationField(),
)

# (label, low, high) in days; half-open [low, high).
DELAY_BUCKETS = [
    ("5+ days early", float("-inf"), -5),
    ("1-4 days early", -5, -1),
    ("Around estimate", -1, 1),
    ("1-3 days late", 1, 4),
    ("4-7 days late", 4, 8),
    ("8+ days late", 8, float("inf")),
]


@cached
def score_distribution(start, end, state=None, category=None):
    qs = Review.objects.filter(order__in=base_orders(start, end, state, category))
    counts = {r["score"]: r["n"] for r in qs.values("score").annotate(n=Count("pk"))}
    total = sum(counts.values())
    avg = qs.aggregate(v=Avg("score"))["v"]
    return {
        "scores": [
            {
                "score": s,
                "count": counts.get(s, 0),
                "pct": round(counts.get(s, 0) / total * 100, 1) if total else 0.0,
            }
            for s in (1, 2, 3, 4, 5)
        ],
        "total": total,
        "avg": round(avg, 3) if avg is not None else 0.0,
    }


@cached
def score_trend(start, end, state=None, category=None):
    """Average review score per month."""
    rows = (
        Review.objects.filter(order__in=base_orders(start, end, state, category))
        .annotate(m=TruncMonth("created_at"))
        .values("m")
        .annotate(avg=Avg("score"), n=Count("pk"))
        .order_by("m")
    )
    return {
        "monthly": [
            {
                "month": r["m"].strftime("%Y-%m"),
                "avg_score": round(r["avg"], 3),
                "count": r["n"],
            }
            for r in rows
            if r["m"] is not None
        ]
    }


def _pearson(pairs):
    n = len(pairs)
    if n < 2:
        return 0.0
    xs = [p[0] for p in pairs]
    ys = [p[1] for p in pairs]
    mx, my = sum(xs) / n, sum(ys) / n
    num = sum((x - mx) * (y - my) for x, y in pairs)
    dx = sum((x - mx) ** 2 for x in xs) ** 0.5
    dy = sum((y - my) ** 2 for y in ys) ** 0.5
    return round(num / (dx * dy), 3) if dx and dy else 0.0


def _finding(buckets, corr, sample_size):
    if not sample_size:
        return "No delivered orders with reviews in this range."
    early = next(
        (b for b in buckets if b["bucket"] == "5+ days early" and b["avg_score"]),
        None,
    )
    late = next(
        (b for b in buckets if b["bucket"] == "8+ days late" and b["avg_score"]),
        None,
    )
    if early and late:
        drop = round(early["avg_score"] - late["avg_score"], 1)
        return (
            f"Orders delivered 8+ days late average {late['avg_score']} stars, "
            f"versus {early['avg_score']} stars when they arrive 5+ days early "
            f"— a {drop}-star drop as delays grow (r={corr})."
        )
    return f"Delivery delay and review score correlate at r={corr}."


@cached
def delay_vs_score(start, end, state=None, category=None):
    """Scatter data: delay bucket vs average score, with a plain-English
    finding string. This is the platform's headline insight."""
    pairs = [
        (to_days(delay), score)
        for delay, score in (
            Review.objects.filter(
                order__in=base_orders(start, end, state, category)
            )
            .filter(
                order__delivered_at__isnull=False,
                order__estimated_delivery_at__isnull=False,
            )
            .annotate(delay=_DELAY)
            .values_list("delay", "score")
        )
    ]
    buckets = []
    for label, lo, hi in DELAY_BUCKETS:
        scores = [s for d, s in pairs if lo <= d < hi]
        buckets.append(
            {
                "bucket": label,
                "avg_score": round(sum(scores) / len(scores), 2) if scores else None,
                "count": len(scores),
            }
        )
    corr = _pearson(pairs)
    return {
        "buckets": buckets,
        "correlation": corr,
        "finding": _finding(buckets, corr, len(pairs)),
        "sample_size": len(pairs),
    }
