from rest_framework import serializers


class DelayPredictSerializer(serializers.Serializer):
    """A single order's pre-shipping features. All optional — anything omitted
    falls back to the training-set median / mode."""

    category = serializers.CharField(required=False, allow_blank=True)
    seller_state = serializers.CharField(required=False, allow_blank=True)
    customer_state = serializers.CharField(required=False, allow_blank=True)
    weight_g = serializers.FloatField(required=False)
    freight_value = serializers.FloatField(required=False)
    price = serializers.FloatField(required=False)
    length_cm = serializers.FloatField(required=False)
    height_cm = serializers.FloatField(required=False)
    width_cm = serializers.FloatField(required=False)
    estimated_days = serializers.FloatField(required=False)
    purchase_weekday = serializers.IntegerField(required=False, min_value=0, max_value=6)
    purchase_month = serializers.IntegerField(required=False, min_value=1, max_value=12)

    def to_payload(self):
        data = {k: v for k, v in self.validated_data.items() if v not in (None, "")}
        for key in ("seller_state", "customer_state", "category"):
            if key in data:
                data[key] = str(data[key]).strip()
        for key in ("seller_state", "customer_state"):
            if key in data:
                data[key] = data[key].upper()
        return data
