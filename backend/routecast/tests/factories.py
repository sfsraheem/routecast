"""Builders for domain objects used across tests."""

from __future__ import annotations

from datetime import UTC, datetime

from routecast.domain.assessment import AssessedCheckpoint
from routecast.domain.geo import EARTH_RADIUS_MI, cumulative_miles
from routecast.domain.models import Checkpoint, LatLng, RoutePath, WeatherSample
from routecast.domain.risk import RiskAssessment, RiskLevel
from routecast.domain.scoring import RouteMetrics

DEPARTURE = datetime(2026, 12, 8, 12, 0, tzinfo=UTC)
MILES_PER_DEGREE_LAT = EARTH_RADIUS_MI * 3.141592653589793 / 180


def straight_route(miles: float, mph: float = 60.0, step_mi: float = 1.0) -> RoutePath:
    """A due-north route from (30, -95) at constant speed; haversine is exact here."""
    n = max(1, round(miles / step_mi))
    pts, elapsed = [], []
    for i in range(n + 1):
        d = miles * i / n
        pts.append(LatLng(30.0 + d / MILES_PER_DEGREE_LAT, -95.0))
        elapsed.append(d / mph * 3600)
    return RoutePath(points=tuple(pts), elapsed_s=tuple(elapsed))


def weather(wind: float = 5.0, rain: float = 0.0, snow: float = 0.0) -> WeatherSample:
    return WeatherSample(wind_mph=wind, rain_in_hr=rain, snow_in_hr=snow)


def checkpoint(covers: tuple[float, float], index: int = 0) -> Checkpoint:
    return Checkpoint(
        index=index,
        mile=covers[0],
        position=LatLng(30.0, -95.0),
        eta=DEPARTURE,
        covers_from_mi=covers[0],
        covers_to_mi=covers[1],
    )


def assessed(level: RiskLevel | None, covers: tuple[float, float]) -> AssessedCheckpoint:
    risk = (
        None
        if level is None
        else RiskAssessment(
            level=level, wind=level, rain=RiskLevel.LOW, snow=RiskLevel.LOW, drivers=()
        )
    )
    return AssessedCheckpoint(checkpoint(covers), weather() if risk else None, risk)


def metrics(
    *,
    no_travel: float = 0.0,
    severe: float = 0.0,
    high: float = 0.0,
    avg: float | None = 0.0,
    hours: float = 10.0,
    unknown: float = 0.0,
    distance: float = 600.0,
) -> RouteMetrics:
    return RouteMetrics(
        distance_mi=distance,
        duration_s=hours * 3600,
        no_travel_mi=no_travel,
        severe_mi=severe,
        high_mi=high,
        unknown_mi=unknown,
        avg_risk=avg,
        max_level=None,
    )


BULGE_START = LatLng(30.0, -95.0)
BULGE_END = LatLng(31.0, -95.0)


def bulged_route(
    bulge_lng: float,
    mph: float = 60.0,
    start: LatLng = BULGE_START,
    end: LatLng = BULGE_END,
    steps: int = 200,
) -> RoutePath:
    """Route from ``start`` to ``end`` bowing out to ``bulge_lng`` halfway, at constant speed."""
    pts = []
    for i in range(steps + 1):
        f = i / steps
        bow = 1 - abs(2 * f - 1)
        lat = start.lat + (end.lat - start.lat) * f
        lng = start.lng + (end.lng - start.lng) * f + (bulge_lng - start.lng) * bow
        pts.append(LatLng(lat, lng))
    cum = cumulative_miles(pts)
    return RoutePath(points=tuple(pts), elapsed_s=tuple(d / mph * 3600 for d in cum))
