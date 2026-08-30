"""Artifact persistence + the not-trained contract shared by every ML module."""

from pathlib import Path

import joblib
from django.conf import settings

NOT_TRAINED_MSG = "Models not trained. Run: python manage.py train_models"

# Orders that never take part in training.
EXCLUDED_STATUSES = ("canceled", "unavailable")


class ModelsNotTrained(Exception):
    """Raised by predict_* when an artifact is missing. API layer maps to 503."""


def artifacts_dir():
    return Path(
        getattr(
            settings,
            "ML_ARTIFACTS_DIR",
            Path(settings.BASE_DIR) / "ml" / "artifacts",
        )
    )


def artifact_path(name):
    return artifacts_dir() / f"{name}.joblib"


def save_artifact(name, obj):
    path = artifact_path(name)
    path.parent.mkdir(parents=True, exist_ok=True)
    joblib.dump(obj, path)
    return path


def load_artifact(name):
    path = artifact_path(name)
    if not path.exists():
        raise ModelsNotTrained(NOT_TRAINED_MSG)
    return joblib.load(path)


def latest_run(name):
    from ml.models import PredictionRun

    return PredictionRun.objects.filter(model_name=name).order_by("-trained_at").first()
