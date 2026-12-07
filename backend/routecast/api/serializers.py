"""Request validation and the documented response shapes (OpenAPI via drf-spectacular).

Responses are produced by ``presenters``; these serializers describe them for the
schema, and the API tests check every response against them.
"""

from __future__ import annotations

from typing import Any

from rest_framework import serializers

from routecast.domain.models import LatLng, Place
from routecast.domain.risk import Hazard, RiskLevel
from routecast.domain.sampling import SampleInterval
from routecast.domain.trip import MAX_LOAD_LB, TripRequest

# Named in the OpenAPI schema via SPECTACULAR_SETTINGS["ENUM_NAME_OVERRIDES"].
LEVEL_CHOICES = [level.name for level in RiskLevel] + ["UNKNOWN"]
FACTOR_CHOICES = [level.name for level in RiskLevel]
HAZARD_CHOICES = [hazard.value for hazard in Hazard]

# ---------------------------------------------------------------- requests


class PlaceSerializer(serializers.Serializer[Place]):
    # DRF lifts declared fields off the class, so shadowing Field.label is safe.
    label = serializers.CharField(max_length=200)  # type: ignore[assignment]
    lat = serializers.FloatField(min_value=-90, max_value=90)
    lng = serializers.FloatField(min_value=-180, max_value=180)


class TripCreateSerializer(serializers.Serializer[TripRequest]):
    origin = PlaceSerializer()
    destination = PlaceSerializer()
    departure_at = serializers.DateTimeField(
        help_text="ISO 8601 with a UTC offset, e.g. 2026-12-08T08:00:00-06:00."
    )
    load_weight_lb = serializers.IntegerField(min_value=1, max_value=MAX_LOAD_LB)
    sample_interval_mi = serializers.ChoiceField(
        choices=[int(i) for i in SampleInterval],
        required=False,
        allow_null=True,
        help_text="Checkpoint spacing; omit or null to choose from trip length.",
    )

    def to_trip_request(self) -> TripRequest:
        data: dict[str, Any] = self.validated_data
        interval = data.get("sample_interval_mi")
        return TripRequest(
            origin=_place(data["origin"]),
            destination=_place(data["destination"]),
            departure=data["departure_at"],
            load_weight_lb=data["load_weight_lb"],
            sample_interval=SampleInterval(interval) if interval else None,
        )


def _place(data: dict[str, Any]) -> Place:
    return Place(label=data["label"], position=LatLng(data["lat"], data["lng"]))


class GeocodeQuerySerializer(serializers.Serializer[dict[str, Any]]):
    q = serializers.CharField(max_length=200, trim_whitespace=True)
    limit = serializers.IntegerField(min_value=1, max_value=10, default=5)


# ---------------------------------------------------------------- responses


class GeocodeResponseSerializer(serializers.Serializer[Any]):
    results = PlaceSerializer(many=True)


class WeatherSerializer(serializers.Serializer[Any]):
    wind_mph = serializers.FloatField()
    gust_mph = serializers.FloatField(allow_null=True)
    rain_in_hr = serializers.FloatField()
    snow_in_hr = serializers.FloatField()


class FactorsSerializer(serializers.Serializer[Any]):
    wind = serializers.ChoiceField(choices=FACTOR_CHOICES)
    rain = serializers.ChoiceField(choices=FACTOR_CHOICES)
    snow = serializers.ChoiceField(choices=FACTOR_CHOICES)


class LoadRuleSerializer(serializers.Serializer[Any]):
    id = serializers.CharField()
    description = serializers.CharField()


class CheckpointSerializer(serializers.Serializer[Any]):
    index = serializers.IntegerField()
    mile = serializers.FloatField()
    lat = serializers.FloatField()
    lng = serializers.FloatField()
    eta = serializers.DateTimeField()
    covers_from_mi = serializers.FloatField()
    covers_to_mi = serializers.FloatField()
    level = serializers.ChoiceField(choices=LEVEL_CHOICES)
    weather = WeatherSerializer(allow_null=True)
    factors = FactorsSerializer(allow_null=True, help_text="Level per hazard after load rules.")
    drivers = serializers.ListField(
        child=serializers.ChoiceField(choices=HAZARD_CHOICES),
        help_text="Hazards responsible for the overall level.",
    )
    load_rule = LoadRuleSerializer(allow_null=True)


class MetricsSerializer(serializers.Serializer[Any]):
    no_travel_mi = serializers.FloatField()
    severe_mi = serializers.FloatField(help_text="Miles at Severe or worse.")
    high_mi = serializers.FloatField()
    unknown_mi = serializers.FloatField()
    avg_risk = serializers.FloatField(allow_null=True, help_text="Distance-weighted, 0-4.")
    max_level = serializers.ChoiceField(choices=LEVEL_CHOICES)


class RouteSerializer(serializers.Serializer[Any]):
    id = serializers.CharField()
    label = serializers.CharField()  # type: ignore[assignment]
    summary = serializers.CharField(allow_blank=True)
    rank = serializers.IntegerField()
    recommended = serializers.BooleanField()
    reason = serializers.CharField()
    distance_mi = serializers.FloatField()
    duration_s = serializers.IntegerField()
    departure_at = serializers.DateTimeField()
    arrival_at = serializers.DateTimeField()
    metrics = MetricsSerializer()
    geometry = serializers.CharField(help_text="Google encoded polyline (precision 5).")
    elapsed_s = serializers.ListField(
        child=serializers.IntegerField(), help_text="Seconds from departure at each vertex."
    )
    checkpoints = CheckpointSerializer(many=True)


class TripRequestEchoSerializer(serializers.Serializer[Any]):
    origin = PlaceSerializer()
    destination = PlaceSerializer()
    departure_at = serializers.DateTimeField()
    load_weight_lb = serializers.IntegerField()
    sample_interval_mi = serializers.IntegerField(allow_null=True)


class TripSerializer(serializers.Serializer[Any]):
    id = serializers.UUIDField()
    created_at = serializers.DateTimeField()
    request = TripRequestEchoSerializer()
    interval_mi = serializers.IntegerField()
    recommended_route_id = serializers.CharField()
    warnings = serializers.ListField(child=serializers.CharField())
    routes = RouteSerializer(many=True, help_text="Best first.")


class HeatmapPointsSerializer(serializers.Serializer[Any]):
    lat = serializers.ListField(child=serializers.FloatField())
    lng = serializers.ListField(child=serializers.FloatField())
    levels = serializers.ListField(
        child=serializers.CharField(),
        help_text="Per point, one character per hour: '0'-'4' risk score, '-' unknown.",
    )


class HeatmapSerializer(serializers.Serializer[Any]):
    trip_id = serializers.UUIDField()
    start_at = serializers.DateTimeField(help_text="Hour 0 (departure, floored to the hour).")
    hours = serializers.IntegerField()
    spacing_deg = serializers.FloatField()
    points = HeatmapPointsSerializer()


class ProblemSerializer(serializers.Serializer[Any]):
    """RFC 7807 problem details."""

    type = serializers.CharField()
    title = serializers.CharField()
    status = serializers.IntegerField()
    detail = serializers.CharField(required=False)
    errors = serializers.DictField(  # type: ignore[assignment]
        required=False, help_text="Field -> list of messages."
    )
