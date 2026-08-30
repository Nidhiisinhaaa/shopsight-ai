from django.urls import path

from . import views

app_name = "ml"

urlpatterns = [
    path("insights/", views.insights, name="insights"),
]
