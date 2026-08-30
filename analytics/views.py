"""Dashboard page views. These render shells only — all chart data is fetched
client-side from /api/v1/. The one exception is the server-rendered manifest
strip on the overview page."""

from django.shortcuts import render

from analytics import services
from analytics.serializers import filter_repr, resolve_filters_safe


def _shell(request):
    filters = resolve_filters_safe(request.GET)
    options = services.filter_options()
    return filters, {
        "filters": filter_repr(filters),
        "state_options": options["states"],
        "category_options": options["categories"],
    }


def overview(request):
    filters, ctx = _shell(request)
    ctx["manifest_data"] = services.manifest_strip(**filters, days=30)
    return render(request, "analytics/overview.html", ctx)


def delivery(request):
    _, ctx = _shell(request)
    return render(request, "analytics/delivery.html", ctx)


def customers(request):
    _, ctx = _shell(request)
    return render(request, "analytics/customers.html", ctx)


def sellers(request):
    _, ctx = _shell(request)
    return render(request, "analytics/sellers.html", ctx)


def reviews(request):
    _, ctx = _shell(request)
    return render(request, "analytics/reviews.html", ctx)
