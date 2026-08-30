from django.urls import path

from . import views

app_name = "dashboard"

urlpatterns = [
    path("", views.overview, name="overview"),
    path("delivery/", views.delivery, name="delivery"),
    path("customers/", views.customers, name="customers"),
    path("sellers/", views.sellers, name="sellers"),
    path("reviews/", views.reviews, name="reviews"),
    path("reports/overview.pdf", views.report_pdf, name="report-pdf"),
]
