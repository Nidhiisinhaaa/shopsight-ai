from django.db import models


class PredictionRun(models.Model):
    """One row per `train_models` execution of one model."""

    FORECAST = "forecast"
    SEGMENTATION = "segmentation"
    DELAY = "delay"

    model_name = models.CharField(max_length=40, db_index=True)
    trained_at = models.DateTimeField(auto_now_add=True)
    metrics = models.JSONField(default=dict)
    row_count = models.PositiveIntegerField(default=0)
    artifact_path = models.CharField(max_length=255)

    class Meta:
        ordering = ["-trained_at"]

    def __str__(self):
        return f"{self.model_name} @ {self.trained_at:%Y-%m-%d %H:%M}"
