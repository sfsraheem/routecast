"""Domain objects -> JSON-ready dicts (the shapes documented in ``serializers``)."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any
from uuid import UUID

from routecast import polyline
from routecast.domain.assessment import AssessedCheckpoint
from routecast.domain.models import Place
from routecast.domain.risk import RiskLevel
from routecast.domain.risk.load_rules import LOAD_RULES_BY_ID
from routecast.domain.trip import Heatmap, PlannedRoute, TripPlan

Json = dict[str, Any]


def iso(when: datetime) -> str:
    return when.astimezone(UTC).isoformat().replace("+00:00", "Z")


def present_place(place: Place) -> Json:
    return {
        "label": place.label,
        "lat": round(place.position.lat, 6),
        "lng": round(place.position.lng, 6),
    }


def present_trip(plan: TripPlan) -> Json:
    request = plan.request
    return {
        "id": str(plan.id),
        "created_at": iso(plan.created_at),
        "request": {
            "origin": present_place(request.origin),
            "destination": present_place(request.destination),
            "departure_at": iso(request.departure),
            "load_weight_lb": request.load_weight_lb,
            "sample_interval_mi": int(request.sample_interval) if request.sample_interval else None,
        },
        "interval_mi": plan.interval_mi,
        "recommended_route_id": plan.recommended.route_id,
        "warnings": list(plan.warnings),
        "routes": [_route(plan, route) for route in plan.routes],
    }


def _route(plan: TripPlan, route: PlannedRoute) -> Json:
    m = route.metrics
    return {
        "id": route.route_id,
        "label": route.label,
        "summary": route.path.summary,
        "rank": route.rank,
        "recommended": route.recommended,
        "reason": route.reason,
        "distance_mi": round(m.distance_mi, 1),
        "duration_s": round(m.duration_s),
        "departure_at": iso(plan.request.departure),
        "arrival_at": iso(plan.arrival(route)),
        "metrics": {
            "no_travel_mi": round(m.no_travel_mi, 1),
            "severe_mi": round(m.severe_mi, 1),
            "high_mi": round(m.high_mi, 1),
            "unknown_mi": round(m.unknown_mi, 1),
            "avg_risk": None if m.avg_risk is None else round(m.avg_risk, 2),
            "max_level": _level(m.max_level),
        },
        "geometry": polyline.encode(route.path.points),
        "elapsed_s": [round(t) for t in route.path.elapsed_s],
        "checkpoints": [_checkpoint(cp) for cp in route.checkpoints],
    }


def _checkpoint(assessed: AssessedCheckpoint) -> Json:
    cp, weather, risk = assessed.checkpoint, assessed.weather, assessed.risk
    rule = LOAD_RULES_BY_ID.get(risk.load_rule_id) if risk and risk.load_rule_id else None
    return {
        "index": cp.index,
        "mile": round(cp.mile, 1),
        "lat": round(cp.position.lat, 5),
        "lng": round(cp.position.lng, 5),
        "eta": iso(cp.eta),
        "covers_from_mi": round(cp.covers_from_mi, 1),
        "covers_to_mi": round(cp.covers_to_mi, 1),
        "level": _level(assessed.level),
        "weather": None
        if weather is None
        else {
            "wind_mph": weather.wind_mph,
            "gust_mph": weather.gust_mph,
            "rain_in_hr": weather.rain_in_hr,
            "snow_in_hr": weather.snow_in_hr,
        },
        "factors": None
        if risk is None
        else {"wind": risk.wind.name, "rain": risk.rain.name, "snow": risk.snow.name},
        "drivers": [] if risk is None else [h.value for h in risk.drivers],
        "load_rule": None
        if rule is None
        else {"id": rule.rule_id, "description": rule.description},
    }


def _level(level: RiskLevel | None) -> str:
    return "UNKNOWN" if level is None else level.name


def present_heatmap(trip_id: UUID, heatmap: Heatmap) -> Json:
    # Columnar arrays: compact on the wire and trivial to turn into GeoJSON.
    return {
        "trip_id": str(trip_id),
        "start_at": iso(heatmap.start),
        "hours": heatmap.hours,
        "spacing_deg": heatmap.spacing_deg,
        "points": {
            "lat": [p.lat for p in heatmap.points],
            "lng": [p.lng for p in heatmap.points],
            "levels": [p.levels for p in heatmap.points],
        },
    }
