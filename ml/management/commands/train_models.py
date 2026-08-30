from django.core.management.base import BaseCommand, CommandError

from ml import delay, forecast, segmentation
from ml.models import PredictionRun

TRAINERS = {
    "forecast": forecast.train,
    "segmentation": segmentation.train,
    "delay": delay.train,
}


class Command(BaseCommand):
    help = "Train the ML models and persist their artifacts to ml/artifacts/."

    def add_arguments(self, parser):
        parser.add_argument(
            "--only",
            action="append",
            choices=list(TRAINERS),
            help="Train just this model (repeatable). Default: all three.",
        )

    def handle(self, *args, **options):
        targets = options["only"] or list(TRAINERS)
        for name in targets:
            self.stdout.write(f"Training {name}...")
            try:
                result = TRAINERS[name]()
            except ValueError as exc:
                raise CommandError(f"{name}: {exc}")
            PredictionRun.objects.create(
                model_name=name,
                metrics=result["metrics"],
                row_count=result["row_count"],
                artifact_path=str(result["artifact"]),
            )
            self.stdout.write(
                self.style.SUCCESS(
                    f"  {name}: {result['row_count']} rows -> {result['artifact']}"
                )
            )
            self.stdout.write(f"  metrics: {result['metrics']}")
