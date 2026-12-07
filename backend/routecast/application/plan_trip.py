"""Use case: plan a trip and recommend the safest route (PLAN §4.4)."""

from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

from routecast.domain.assessment import AssessedCheckpoint, assess_checkpoints, cell_for
from routecast.domain.forecast import floor_to_hour, hours_spanned
from routecast.domain.geo import cumulative_miles
from routecast.domain.models import Checkpoint, TruckProfile
from routecast.domain.recommendation import RouteCandidate, recommend
from routecast.domain.risk import RiskClassifier
from routecast.domain.sampling import SampleInterval, sample_checkpoints
from routecast.domain.scoring import score_route
from routecast.domain.simplify import simplify_route
from routecast.domain.trip import InvalidTripError, PlannedRoute, TripPlan, TripRequest
from routecast.ports import NoRouteFoundError, Router, TripRepository, WeatherForecaster

# The heatmap slider spans T+0..T+48 h; fetching that window up front lets the
# heatmap reuse cached forecasts for the cells it shares with the checkpoints.
HEATMAP_HOURS = 49
DISPLAY_TOLERANCE_MI = 0.05
MAX_DEPARTURE_AHEAD = timedelta(days=7)
MAX_DEPARTURE_BEHIND = timedelta(hours=1)
ROUTE_IDS = "ABCDE"


class PlanTrip:
    def __init__(
        self,
        router: Router,
        forecaster: WeatherForecaster,
        repository: TripRepository,
        *,
        classifier: RiskClassifier | None = None,
        tare_weight_lb: int = 35_000,
        max_routes: int = 3,
        clock: Callable[[], datetime] = lambda: datetime.now(UTC),
        new_id: Callable[[], UUID] = uuid4,
    ) -> None:
        if not 1 <= max_routes <= len(ROUTE_IDS):
            raise ValueError(f"max_routes must be between 1 and {len(ROUTE_IDS)}")
        self._router = router
        self._forecaster = forecaster
        self._repository = repository
        self._classifier = classifier or RiskClassifier()
        self._tare_weight_lb = tare_weight_lb
        self._max_routes = max_routes
        self._clock = clock
        self._new_id = new_id

    def __call__(self, request: TripRequest) -> TripPlan:
        now = self._clock()
        self._check_departure(request.departure, now)

        truck = TruckProfile(gross_weight_lb=self._tare_weight_lb + request.load_weight_lb)
        paths = self._router.routes(
            request.origin.position,
            request.destination.position,
            request.departure,
            truck,
            self._max_routes,
        )[: self._max_routes]
        if not paths:
            raise NoRouteFoundError("No truck route connects these locations")
        route_ids = ROUTE_IDS[: len(paths)]  # "A" is the provider's preferred route

        # One interval for every route keeps their risk metrics comparable.
        distances = [cumulative_miles(p.points)[-1] for p in paths]
        interval = request.sample_interval or SampleInterval.auto(distances[0])
        checkpoints = [sample_checkpoints(p, interval, request.departure) for p in paths]
        assessed = dict(zip(route_ids, self._assess(checkpoints, request), strict=True))
        path_by_id = dict(zip(route_ids, paths, strict=True))

        recommendation = recommend(
            [
                RouteCandidate(
                    rid, f"Route {rid}", score_route(assessed[rid], dist, path.duration_s)
                )
                for rid, path, dist in zip(route_ids, paths, distances, strict=True)
            ]
        )
        routes = tuple(
            PlannedRoute(
                route_id=ranked.route_id,
                label=ranked.label,
                rank=ranked.rank,
                reason=ranked.reason,
                metrics=ranked.metrics,
                path=simplify_route(path_by_id[ranked.route_id], DISPLAY_TOLERANCE_MI),
                checkpoints=assessed[ranked.route_id],
            )
            for ranked in recommendation.routes
        )
        plan = TripPlan(
            id=self._new_id(),
            created_at=now,
            request=request,
            interval_mi=int(interval),
            routes=routes,
            warnings=recommendation.warnings,
        )
        self._repository.save(plan)
        return plan

    def _check_departure(self, departure: datetime, now: datetime) -> None:
        if departure < now - MAX_DEPARTURE_BEHIND:
            raise InvalidTripError({"departure_at": "must not be more than 1 hour in the past"})
        if departure > now + MAX_DEPARTURE_AHEAD:
            raise InvalidTripError({"departure_at": "must be within the next 7 days"})

    def _assess(
        self, checkpoints: list[tuple[Checkpoint, ...]], request: TripRequest
    ) -> list[tuple[AssessedCheckpoint, ...]]:
        """Fetch weather once for every route's checkpoints, then classify them."""
        start = floor_to_hour(request.departure)
        latest_eta = max(cp.eta for cps in checkpoints for cp in cps)
        hours = max(hours_spanned(start, latest_eta), HEATMAP_HOURS)
        cells = list(dict.fromkeys(cell_for(cp) for cps in checkpoints for cp in cps))
        forecasts = self._forecaster.hourly(cells, start, hours)
        return [
            assess_checkpoints(cps, forecasts, self._classifier, request.load_weight_lb)
            for cps in checkpoints
        ]
