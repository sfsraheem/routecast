"""Postgres-backed ``TripRepository``: maps the trip aggregate to and from rows.

Route geometry is stored as an encoded polyline (1e-5 degree precision) with
whole-second ETAs per vertex; everything else round-trips exactly.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any
from uuid import UUID

from django.db import transaction

from routecast import polyline
from routecast.domain.assessment import AssessedCheckpoint
from routecast.domain.models import Checkpoint, LatLng, Place, RoutePath, WeatherSample
from routecast.domain.risk import Hazard, RiskAssessment, RiskLevel
from routecast.domain.sampling import SampleInterval
from routecast.domain.scoring import RouteMetrics
from routecast.domain.trip import Heatmap, HeatmapPoint, PlannedRoute, TripPlan, TripRequest
from routecast.models import Trip, TripHeatmap, TripRoute

Json = dict[str, Any]


class DjangoTripRepository:
    @transaction.atomic
    def save(self, plan: TripPlan) -> None:
        request = plan.request
        trip = Trip.objects.create(
            id=plan.id,
            created_at=plan.created_at,
            origin_label=request.origin.label,
            origin_lat=request.origin.position.lat,
            origin_lng=request.origin.position.lng,
            destination_label=request.destination.label,
            destination_lat=request.destination.position.lat,
            destination_lng=request.destination.position.lng,
            departure_at=request.departure,
            load_weight_lb=request.load_weight_lb,
            requested_interval_mi=request.sample_interval,
            interval_mi=plan.interval_mi,
            warnings=list(plan.warnings),
        )
        TripRoute.objects.bulk_create(_route_row(trip, route) for route in plan.routes)

    def get(self, trip_id: UUID) -> TripPlan | None:
        trip = Trip.objects.prefetch_related("routes").filter(id=trip_id).first()
        if trip is None:
            return None
        request = TripRequest(
            origin=Place(trip.origin_label, LatLng(trip.origin_lat, trip.origin_lng)),
            destination=Place(
                trip.destination_label, LatLng(trip.destination_lat, trip.destination_lng)
            ),
            departure=trip.departure_at,
            load_weight_lb=trip.load_weight_lb,
            sample_interval=(
                SampleInterval(trip.requested_interval_mi) if trip.requested_interval_mi else None
            ),
        )
        return TripPlan(
            id=trip.id,
            created_at=trip.created_at,
            request=request,
            interval_mi=trip.interval_mi,
            routes=tuple(_route_from_row(row) for row in trip.routes.all()),
            warnings=tuple(trip.warnings),
        )

    def save_heatmap(self, trip_id: UUID, heatmap: Heatmap) -> None:
        TripHeatmap.objects.update_or_create(
            trip_id=trip_id,
            defaults={
                "start_at": heatmap.start,
                "hours": heatmap.hours,
                "spacing_deg": heatmap.spacing_deg,
                "points": [[p.lat, p.lng, p.levels] for p in heatmap.points],
            },
        )

    def get_heatmap(self, trip_id: UUID) -> Heatmap | None:
        row = TripHeatmap.objects.filter(trip_id=trip_id).first()
        if row is None:
            return None
        return Heatmap(
            start=row.start_at,
            hours=row.hours,
            spacing_deg=row.spacing_deg,
            points=tuple(HeatmapPoint(lat, lng, levels) for lat, lng, levels in row.points),
        )


# ---------------------------------------------------------------- routes


def _route_row(trip: Trip, route: PlannedRoute) -> TripRoute:
    m = route.metrics
    return TripRoute(
        trip=trip,
        route_id=route.route_id,
        label=route.label,
        summary=route.path.summary,
        rank=route.rank,
        reason=route.reason,
        distance_mi=m.distance_mi,
        duration_s=m.duration_s,
        no_travel_mi=m.no_travel_mi,
        severe_mi=m.severe_mi,
        high_mi=m.high_mi,
        unknown_mi=m.unknown_mi,
        avg_risk=m.avg_risk,
        max_level=m.max_level,
        geometry=polyline.encode(route.path.points),
        elapsed_s=[round(t) for t in route.path.elapsed_s],
        checkpoints=[_checkpoint_to_json(cp) for cp in route.checkpoints],
    )


def _route_from_row(row: TripRoute) -> PlannedRoute:
    metrics = RouteMetrics(
        distance_mi=row.distance_mi,
        duration_s=row.duration_s,
        no_travel_mi=row.no_travel_mi,
        severe_mi=row.severe_mi,
        high_mi=row.high_mi,
        unknown_mi=row.unknown_mi,
        avg_risk=row.avg_risk,
        max_level=RiskLevel(row.max_level) if row.max_level is not None else None,
    )
    path = RoutePath(
        points=tuple(polyline.decode(row.geometry)),
        elapsed_s=tuple(float(t) for t in row.elapsed_s),
        summary=row.summary,
    )
    return PlannedRoute(
        route_id=row.route_id,
        label=row.label,
        rank=row.rank,
        reason=row.reason,
        metrics=metrics,
        path=path,
        checkpoints=tuple(_checkpoint_from_json(cp) for cp in row.checkpoints),
    )


# ---------------------------------------------------------------- checkpoints


def _checkpoint_to_json(assessed: AssessedCheckpoint) -> Json:
    cp, weather, risk = assessed.checkpoint, assessed.weather, assessed.risk
    return {
        "index": cp.index,
        "mile": cp.mile,
        "lat": cp.position.lat,
        "lng": cp.position.lng,
        "eta": cp.eta.isoformat(),
        "covers": [cp.covers_from_mi, cp.covers_to_mi],
        "weather": None
        if weather is None
        else {
            "wind_mph": weather.wind_mph,
            "gust_mph": weather.gust_mph,
            "rain_in_hr": weather.rain_in_hr,
            "snow_in_hr": weather.snow_in_hr,
        },
        "risk": None
        if risk is None
        else {
            "level": int(risk.level),
            "wind": int(risk.wind),
            "rain": int(risk.rain),
            "snow": int(risk.snow),
            "drivers": [h.value for h in risk.drivers],
            "load_rule_id": risk.load_rule_id,
        },
    }


def _checkpoint_from_json(data: Json) -> AssessedCheckpoint:
    weather, risk = data["weather"], data["risk"]
    return AssessedCheckpoint(
        checkpoint=Checkpoint(
            index=data["index"],
            mile=data["mile"],
            position=LatLng(data["lat"], data["lng"]),
            eta=datetime.fromisoformat(data["eta"]),
            covers_from_mi=data["covers"][0],
            covers_to_mi=data["covers"][1],
        ),
        weather=None if weather is None else WeatherSample(**weather),
        risk=None
        if risk is None
        else RiskAssessment(
            level=RiskLevel(risk["level"]),
            wind=RiskLevel(risk["wind"]),
            rain=RiskLevel(risk["rain"]),
            snow=RiskLevel(risk["snow"]),
            drivers=tuple(Hazard(h) for h in risk["drivers"]),
            load_rule_id=risk["load_rule_id"],
        ),
    )
