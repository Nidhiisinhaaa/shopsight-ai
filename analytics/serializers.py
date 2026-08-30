"""Query-param validation for the API. Shared by every endpoint."""

from datetime import date, timedelta

from django.db.models import Max
from rest_framework import serializers
from rest_framework.exceptions import ValidationError

from orders.models import Order

DEFAULT_WINDOW_DAYS = 90


class FilterParamsSerializer(serializers.Serializer):
    start = serializers.DateField(required=False)
    end = serializers.DateField(required=False)
    state = serializers.CharField(required=False, allow_blank=True)
    category = serializers.CharField(required=False, allow_blank=True)

    def validate_state(self, value):
        value = (value or "").strip().upper()
        if value and len(value) != 2:
            raise serializers.ValidationError("state must be a 2-letter code.")
        return value

    def validate_category(self, value):
        return (value or "").strip()


class SellerQuerySerializer(FilterParamsSerializer):
    SORTS = [
        "revenue",
        "orders",
        "avg_review_score",
        "on_time_rate",
        "avg_delivery_days",
        "seller_id",
    ]
    sort = serializers.ChoiceField(choices=SORTS, required=False, default="revenue")
    descending = serializers.BooleanField(required=False, default=True)
    page = serializers.IntegerField(required=False, min_value=1, default=1)
    page_size = serializers.IntegerField(
        required=False, min_value=1, max_value=200, default=25
    )


def _data_bounds():
    hi = Order.objects.aggregate(hi=Max("purchased_at"))["hi"]
    if hi is None:
        today = date.today()
        return today - timedelta(days=DEFAULT_WINDOW_DAYS - 1), today
    hi = hi.date()
    return hi - timedelta(days=DEFAULT_WINDOW_DAYS - 1), hi


def _build(validated):
    start = validated.get("start")
    end = validated.get("end")
    if start is None and end is None:
        start, end = _data_bounds()
    elif start is None:
        start = end - timedelta(days=DEFAULT_WINDOW_DAYS - 1)
    elif end is None:
        end = start + timedelta(days=DEFAULT_WINDOW_DAYS - 1)
    if start > end:
        raise ValidationError({"start": "start must be on or before end."})
    return {
        "start": start,
        "end": end,
        "state": validated.get("state") or None,
        "category": validated.get("category") or None,
    }


def resolve_filters(query_params):
    ser = FilterParamsSerializer(data=query_params)
    ser.is_valid(raise_exception=True)
    return _build(ser.validated_data)


def resolve_filters_safe(query_params):
    """Lenient variant for HTML views: bad params fall back to the default range."""
    try:
        return resolve_filters(query_params)
    except ValidationError:
        return _build({})


def resolve_seller_params(query_params):
    ser = SellerQuerySerializer(data=query_params)
    ser.is_valid(raise_exception=True)
    v = ser.validated_data
    return _build(v), {
        "sort": v.get("sort", "revenue"),
        "descending": v.get("descending", True),
        "page": v.get("page", 1),
        "page_size": v.get("page_size", 25),
    }


def filter_repr(filters):
    return {
        "start": filters["start"].isoformat(),
        "end": filters["end"].isoformat(),
        "state": filters["state"],
        "category": filters["category"],
    }
