from django.urls import path

from . import api

app_name = "api"

urlpatterns = [
    path("kpis/", api.kpis, name="kpis"),
    path("revenue/timeseries/", api.revenue_timeseries, name="revenue-timeseries"),
    path("revenue/categories/", api.revenue_categories, name="revenue-categories"),
    path("revenue/states/", api.revenue_states, name="revenue-states"),
    path("delivery/kpis/", api.delivery_kpis, name="delivery-kpis"),
    path("delivery/distribution/", api.delivery_distribution, name="delivery-distribution"),
    path("delivery/states/", api.delivery_states, name="delivery-states"),
    path("delivery/accuracy/", api.delivery_accuracy, name="delivery-accuracy"),
    path("delivery/manifest-strip/", api.manifest_strip, name="delivery-manifest-strip"),
    path("customers/rfm-segments/", api.rfm_segments, name="customers-rfm-segments"),
    path("customers/cohorts/", api.cohorts, name="customers-cohorts"),
    path("sellers/", api.seller_list, name="sellers"),
    path("sellers/<str:seller_id>/", api.seller_detail, name="seller-detail"),
    path("reviews/distribution/", api.review_distribution, name="reviews-distribution"),
    path("reviews/delay-impact/", api.review_delay_impact, name="reviews-delay-impact"),
]
