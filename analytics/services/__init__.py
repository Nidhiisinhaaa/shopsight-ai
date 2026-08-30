"""Analytics service layer — pure functions returning JSON-ready dicts.

Views call these; they never touch a request object or DRF.
"""

from .customers import cohort_retention, rfm_segments, rfm_table
from .delivery import (
    delivery_distribution,
    delivery_kpis,
    delivery_state_breakdown,
    estimate_accuracy,
    manifest_strip,
)
from .reference import filter_options
from .reviews import delay_vs_score, score_distribution, score_trend
from .revenue import (
    category_breakdown,
    kpi_summary,
    revenue_timeseries,
    state_breakdown,
)
from .sellers import seller_detail, seller_leaderboard

__all__ = [
    "kpi_summary",
    "revenue_timeseries",
    "category_breakdown",
    "state_breakdown",
    "delivery_kpis",
    "delivery_distribution",
    "delivery_state_breakdown",
    "estimate_accuracy",
    "manifest_strip",
    "filter_options",
    "rfm_table",
    "rfm_segments",
    "cohort_retention",
    "seller_leaderboard",
    "seller_detail",
    "score_distribution",
    "score_trend",
    "delay_vs_score",
]
