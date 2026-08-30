"""Dashboard page views. These render shells only — all chart data is fetched
client-side from /api/v1/. The exceptions are the server-rendered manifest
strip on the overview page and the PDF report."""

from django.contrib.auth.decorators import login_required
from django.http import HttpResponse
from django.shortcuts import render

from analytics import services
from analytics.report import build_overview_pdf
from analytics.serializers import filter_repr, resolve_filters_safe


def _shell(request):
    filters = resolve_filters_safe(request.GET)
    options = services.filter_options()
    return filters, {
        "filters": filter_repr(filters),
        "state_options": options["states"],
        "category_options": options["categories"],
    }


@login_required
def overview(request):
    filters, ctx = _shell(request)
    ctx["manifest_data"] = services.manifest_strip(**filters, days=30)
    return render(request, "analytics/overview.html", ctx)


@login_required
def delivery(request):
    _, ctx = _shell(request)
    return render(request, "analytics/delivery.html", ctx)


@login_required
def customers(request):
    _, ctx = _shell(request)
    return render(request, "analytics/customers.html", ctx)


@login_required
def sellers(request):
    _, ctx = _shell(request)
    return render(request, "analytics/sellers.html", ctx)


@login_required
def reviews(request):
    _, ctx = _shell(request)
    return render(request, "analytics/reviews.html", ctx)


@login_required
def report_pdf(request):
    filters = resolve_filters_safe(request.GET)
    pdf = build_overview_pdf(filters)
    response = HttpResponse(pdf, content_type="application/pdf")
    response["Content-Disposition"] = 'attachment; filename="shopsight-overview.pdf"'
    return response
