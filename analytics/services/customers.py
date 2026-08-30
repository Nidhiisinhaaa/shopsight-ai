import pandas as pd
from django.db.models import Count, Max, Sum

from ._cache import cached
from ._common import ORDER_LINE_TOTAL, base_orders, money

SEGMENT_ORDER = [
    "Champions",
    "Loyal",
    "Potential Loyalist",
    "At Risk",
    "Hibernating",
    "Lost",
]


def _rfm_rows(start, end, state, category):
    """Recency / frequency / monetary per customer_unique_id, from the ORM."""
    rows = base_orders(start, end, state, category).values(
        "customer__customer_unique_id"
    ).annotate(
        last_order=Max("purchased_at"),
        frequency=Count("pk", distinct=True),
        monetary=Sum(ORDER_LINE_TOTAL),
    )
    out = []
    for r in rows:
        last = r["last_order"]
        recency = (end - last.date()).days if last else 0
        out.append(
            {
                "customer_unique_id": r["customer__customer_unique_id"],
                "recency_days": max(recency, 0),
                "frequency": r["frequency"],
                "monetary": money(r["monetary"]),
            }
        )
    return out


@cached
def rfm_table(start, end, state=None, category=None):
    return {"customers": _rfm_rows(start, end, state, category)}


def _segment(r, fm):
    if r >= 4 and fm >= 4:
        return "Champions"
    if r >= 3 and fm >= 3:
        return "Loyal"
    if r >= 3:
        return "Potential Loyalist"
    if fm >= 3:
        return "At Risk"
    if r >= 2:
        return "Hibernating"
    return "Lost"


@cached
def rfm_segments(start, end, state=None, category=None):
    """RFM quintile scores mapped to named segments (pandas for the scoring)."""
    rows = _rfm_rows(start, end, state, category)
    if not rows:
        return {"segments": [], "total_customers": 0, "total_revenue": 0.0}

    df = pd.DataFrame(rows)
    n = len(df)
    if n < 5:
        df["r_score"] = df["f_score"] = df["m_score"] = 3
    else:
        df["r_score"] = pd.qcut(
            df["recency_days"].rank(method="first"), 5, labels=[5, 4, 3, 2, 1]
        ).astype(int)
        df["f_score"] = pd.qcut(
            df["frequency"].rank(method="first"), 5, labels=[1, 2, 3, 4, 5]
        ).astype(int)
        df["m_score"] = pd.qcut(
            df["monetary"].rank(method="first"), 5, labels=[1, 2, 3, 4, 5]
        ).astype(int)
    df["fm"] = ((df["f_score"] + df["m_score"]) / 2).round().astype(int)
    df["segment"] = [_segment(r, fm) for r, fm in zip(df["r_score"], df["fm"])]

    total_rev = float(df["monetary"].sum())
    grouped = df.groupby("segment")
    segments = []
    for name in SEGMENT_ORDER:
        if name not in grouped.groups:
            continue
        g = grouped.get_group(name)
        seg_rev = float(g["monetary"].sum())
        segments.append(
            {
                "segment": name,
                "customers": int(len(g)),
                "revenue": round(seg_rev, 2),
                "revenue_share": round(seg_rev / total_rev, 4) if total_rev else 0.0,
                "avg_recency_days": round(float(g["recency_days"].mean()), 1),
                "avg_frequency": round(float(g["frequency"].mean()), 2),
                "avg_monetary": round(float(g["monetary"].mean()), 2),
            }
        )
    return {
        "segments": segments,
        "total_customers": int(n),
        "total_revenue": round(total_rev, 2),
    }


@cached
def cohort_retention(start, end, state=None, category=None, max_offset=12):
    """Monthly acquisition cohorts x months-since-first-order retention matrix
    (pandas for the pivot)."""
    rows = list(
        base_orders(start, end, state, category).values_list(
            "customer__customer_unique_id", "purchased_at"
        )
    )
    if not rows:
        return {"cohorts": [], "max_offset": 0}

    df = pd.DataFrame(rows, columns=["cid", "ts"])
    months = (
        pd.to_datetime(df["ts"], utc=True)
        .dt.tz_convert("America/Sao_Paulo")
        .dt.tz_localize(None)  # keep the local wall-clock, drop tz for to_period
        .dt.to_period("M")
    )
    df["order_month"] = months
    df = df.join(df.groupby("cid")["order_month"].min().rename("cohort"), on="cid")
    df["offset"] = (
        (df["order_month"].dt.year - df["cohort"].dt.year) * 12
        + (df["order_month"].dt.month - df["cohort"].dt.month)
    )
    sizes = df.groupby("cohort")["cid"].nunique()
    active = df.groupby(["cohort", "offset"])["cid"].nunique().unstack(fill_value=0)
    retention = active.div(sizes, axis=0)

    top = int(min(max_offset, int(retention.columns.max())))
    cohorts = [
        {
            "cohort": str(cohort),
            "size": int(sizes.loc[cohort]),
            "retention": [
                round(float(retention.loc[cohort].get(o, 0.0)), 4)
                for o in range(top + 1)
            ],
        }
        for cohort in sorted(retention.index)
    ]
    return {"cohorts": cohorts, "max_offset": top}
