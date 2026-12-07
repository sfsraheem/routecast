"""The trip aggregate: what the driver asked for and the plan we produced."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime, timedelta
from uuid import UUID

from routecast.domain.assessment import AssessedCheckpoint
from routecast.domain.geo import haversine_mi
from routecast.domain.models import Place, RoutePath
from routecast.domain.sampling import SampleInterval
from routecast.domain.scoring import RouteMetrics

MAX_LOAD_LB = 80_000
MIN_TRIP_MI = 1.0


class InvalidTripError(ValueError):
    """The request breaks a business rule; ``errors`` maps field names to messages."""

    def __init__(self, errors: Mapping[str, str]) -> None:
        self.errors = dict(errors)
        super().__init__("; ".join(f"{field}: {msg}" for field, msg in self.errors.items()))


@dataclass(frozen=True, slots=True)
class TripRequest:
    origin: Place
    destination: Place
    departure: datetime
    load_weight_lb: int
    sample_interval: SampleInterval | None = None  # None -> chosen from trip length

    def __post_init__(self) -> None:
        errors: dict[str, str] = {}
        if self.departure.tzinfo is None:
            errors["departure_at"] = "must include a timezone offset"
        if not 0 < self.load_weight_lb <= MAX_LOAD_LB:
            errors["load_weight_lb"] = f"must be between 1 and {MAX_LOAD_LB:,} lb"
        if haversine_mi(self.origin.position, self.destination.position) < MIN_TRIP_MI:
            errors["destination"] = "must be at least 1 mile from the origin"
        if errors:
            raise InvalidTripError(errors)


@dataclass(frozen=True, slots=True)
class PlannedRoute:
    route_id: str  # "A", "B", "C" in the routing provider's order
    label: str
    rank: int  # 1 = recommended
    reason: str
    metrics: RouteMetrics
    path: RoutePath  # simplified for display; ETAs exact at every kept vertex
    checkpoints: tuple[AssessedCheckpoint, ...]

    @property
    def recommended(self) -> bool:
        return self.rank == 1


@dataclass(frozen=True, slots=True)
class TripPlan:
    id: UUID
    created_at: datetime
    request: TripRequest
    interval_mi: int
    routes: tuple[PlannedRoute, ...]  # best first
    warnings: tuple[str, ...]

    @property
    def recommended(self) -> PlannedRoute:
        return self.routes[0]

    def arrival(self, route: PlannedRoute) -> datetime:
        return self.request.departure + timedelta(seconds=route.metrics.duration_s)


@dataclass(frozen=True, slots=True)
class HeatmapPoint:
    lat: float
    lng: float
    # One character per hour from ``Heatmap.start``: "0".."4" = risk score, "-" = unknown.
    levels: str


@dataclass(frozen=True, slots=True)
class Heatmap:
    start: datetime
    hours: int
    spacing_deg: float
    points: tuple[HeatmapPoint, ...]
