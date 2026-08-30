"""/api/v1/ endpoints. Thin function views that validate params and wrap the
service layer. No analytics logic lives here."""

from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework.decorators import api_view
from rest_framework.response import Response

from analytics import services
from analytics.serializers import (
    FilterParamsSerializer,
    SellerQuerySerializer,
    filter_repr,
    resolve_filters,
    resolve_seller_params,
)


def _envelope(filters, data):
    return Response({"filters": filter_repr(filters), "data": data})


def _filtered_get(fn):
    """@api_view GET + standard filter-param schema, docstring preserved.

    extend_schema must wrap the already-@api_view'd view (outermost), per
    drf-spectacular's decorator-order requirement for function views.
    """
    view = api_view(["GET"])(fn)
    return extend_schema(
        parameters=[FilterParamsSerializer],
        responses=OpenApiTypes.OBJECT,
        operation_id=fn.__name__,
    )(view)


@_filtered_get
def kpis(request):
    """Headline KPIs — total revenue, order count, AOV and unique customers —
    each with a percent change versus the previous equal-length period."""
    f = resolve_filters(request.query_params)
    return _envelope(f, services.kpi_summary(**f))


@_filtered_get
def revenue_timeseries(request):
    """Daily and monthly revenue and order series. The daily series carries a
    trailing 7-day moving average of revenue."""
    f = resolve_filters(request.query_params)
    return _envelope(f, services.revenue_timeseries(**f))


@_filtered_get
def revenue_categories(request):
    """Revenue and order count per product category: the top categories plus an
    aggregated "Other" row."""
    f = resolve_filters(request.query_params)
    return _envelope(f, services.category_breakdown(**f))


@_filtered_get
def revenue_states(request):
    """Revenue, order count and AOV per customer state, richest first."""
    f = resolve_filters(request.query_params)
    return _envelope(f, services.state_breakdown(**f))


@_filtered_get
def delivery_kpis(request):
    """Delivery performance: average delivery days, on-time rate, average delay
    among late orders, and the worst-performing state by on-time rate."""
    f = resolve_filters(request.query_params)
    return _envelope(f, services.delivery_kpis(**f))


@_filtered_get
def delivery_distribution(request):
    """Histogram of delivery times in days, bucketed."""
    f = resolve_filters(request.query_params)
    return _envelope(f, services.delivery_distribution(**f))


@_filtered_get
def delivery_states(request):
    """On-time rate, order count and average delivery days per customer state,
    worst on-time rate first."""
    f = resolve_filters(request.query_params)
    return _envelope(f, services.delivery_state_breakdown(**f))


@_filtered_get
def delivery_accuracy(request):
    """Actual versus estimated delivery, bucketed into early / on-time /
    1-3 days late / 4-7 days late / 8+ days late."""
    f = resolve_filters(request.query_params)
    return _envelope(f, services.estimate_accuracy(**f))


@extend_schema(
    parameters=[
        FilterParamsSerializer,
        OpenApiParameter(
            "days", OpenApiTypes.INT, description="Days to look back (1-90, default 30)."
        ),
    ],
    responses=OpenApiTypes.OBJECT,
    operation_id="delivery_manifest_strip",
)
@api_view(["GET"])
def manifest_strip(request):
    """Per-day order volume and on-time rate for the trailing window — the data
    behind the dashboard's signature manifest-strip element."""
    f = resolve_filters(request.query_params)
    try:
        days = int(request.query_params.get("days", 30))
    except (TypeError, ValueError):
        days = 30
    days = max(1, min(days, 90))
    return _envelope(f, services.manifest_strip(**f, days=days))


@_filtered_get
def rfm_segments(request):
    """Customers grouped into named RFM segments (Champions, Loyal, Potential
    Loyalist, At Risk, Hibernating, Lost) with revenue share per segment."""
    f = resolve_filters(request.query_params)
    return _envelope(f, services.rfm_segments(**f))


@_filtered_get
def cohorts(request):
    """Monthly acquisition cohorts by months-since-first-order: a retention
    matrix of the fraction of each cohort still ordering."""
    f = resolve_filters(request.query_params)
    return _envelope(f, services.cohort_retention(**f))


@extend_schema(
    parameters=[SellerQuerySerializer],
    responses=OpenApiTypes.OBJECT,
    operation_id="sellers_list",
)
@api_view(["GET"])
def seller_list(request):
    """Seller leaderboard: revenue, orders, average review score, on-time rate
    and average delivery days per seller. Sortable (`sort`, `descending`) and
    paginated (`page`, `page_size`)."""
    filters, extra = resolve_seller_params(request.query_params)
    return _envelope(filters, services.seller_leaderboard(**filters, **extra))


@_filtered_get
def seller_detail(request, seller_id):
    """One seller's own monthly revenue/order timeseries, category mix and
    summary metrics."""
    f = resolve_filters(request.query_params)
    return _envelope(f, services.seller_detail(seller_id, **f))


@_filtered_get
def review_distribution(request):
    """Count and share of reviews at each score from 1 to 5, plus the mean."""
    f = resolve_filters(request.query_params)
    return _envelope(f, services.score_distribution(**f))


@_filtered_get
def review_delay_impact(request):
    """The platform's headline insight: average review score by delivery-delay
    bucket, the Pearson correlation, and a plain-English finding string."""
    f = resolve_filters(request.query_params)
    return _envelope(f, services.delay_vs_score(**f))
