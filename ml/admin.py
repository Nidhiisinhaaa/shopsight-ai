from django.contrib import admin

from .models import PredictionRun


@admin.register(PredictionRun)
class PredictionRunAdmin(admin.ModelAdmin):
    list_display = ("model_name", "trained_at", "row_count", "artifact_path")
    list_filter = ("model_name", "trained_at")
    readonly_fields = ("model_name", "trained_at", "metrics", "row_count", "artifact_path")

    def has_add_permission(self, request):
        return False
