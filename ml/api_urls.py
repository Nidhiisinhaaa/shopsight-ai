from django.urls import path

from . import api

app_name = "ml-api"

urlpatterns = [
    path("forecast/", api.ml_forecast, name="forecast"),
    path("segments/", api.ml_segments, name="segments"),
    path("delay/predict/", api.ml_delay_predict, name="delay-predict"),
]
