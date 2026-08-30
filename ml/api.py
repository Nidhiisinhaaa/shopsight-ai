"""/api/v1/ml/ endpoints. Every one returns 503 with the not-trained message
when its artifact is missing — never a 500."""

from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import extend_schema
from rest_framework.decorators import api_view
from rest_framework.response import Response

from ml import delay, forecast, segmentation
from ml._artifacts import ModelsNotTrained, latest_run
from ml.serializers import DelayPredictSerializer


def _run_meta(name):
    run = latest_run(name)
    if run is None:
        return None
    return {
        "trained_at": run.trained_at.isoformat(),
        "row_count": run.row_count,
        "metrics": run.metrics,
    }


@extend_schema(responses=OpenApiTypes.OBJECT, operation_id="ml_forecast")
@api_view(["GET"])
def ml_forecast(request):
    """Daily revenue for the next 30 days plus the historical actuals the model
    was fitted on."""
    try:
        data = forecast.predict_forecast()
    except ModelsNotTrained as exc:
        return Response({"detail": str(exc)}, status=503)
    return Response({"model": _run_meta("forecast"), "data": data})


@extend_schema(responses=OpenApiTypes.OBJECT, operation_id="ml_segments")
@api_view(["GET"])
def ml_segments(request):
    """KMeans customer segments: the chosen k, its silhouette score, and a
    profile (size, average RFM, revenue share) per cluster."""
    try:
        data = segmentation.predict_segments()
    except ModelsNotTrained as exc:
        return Response({"detail": str(exc)}, status=503)
    return Response({"model": _run_meta("segmentation"), "data": data})


@extend_schema(
    request=DelayPredictSerializer,
    responses=OpenApiTypes.OBJECT,
    operation_id="ml_delay_predict",
)
@api_view(["POST"])
def ml_delay_predict(request):
    """Probability that one order is delivered late, from features known at
    purchase time. Missing features fall back to training medians."""
    serializer = DelayPredictSerializer(data=request.data)
    serializer.is_valid(raise_exception=True)
    try:
        data = delay.predict_delay(serializer.to_payload())
    except ModelsNotTrained as exc:
        return Response({"detail": str(exc)}, status=503)
    return Response({"model": _run_meta("delay"), "data": data})
