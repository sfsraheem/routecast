from collections.abc import Callable, Collection, Sequence
from datetime import UTC, datetime, timedelta
from uuid import UUID

import pytest

from routecast.application.plan_trip import HEATMAP_HOURS, PlanTrip
from routecast.domain.forecast import HourlyForecast
from routecast.domain.geo import GridCell
from routecast.domain.models import LatLng, Place, RoutePath
from routecast.domain.risk import RiskLevel
from routecast.domain.sampling import SampleInterval
from routecast.domain.trip import InvalidTripError, TripRequest
from routecast.ports import NoRouteFoundError
from routecast.tests.factories import bulged_route
from routecast.tests.fakes import (
    FakeForecaster,
    FakeRouter,
    InMemoryTripRepository,
    flat_forecast,
)

NOW = datetime(2026, 12, 7, 12, 0, tzinfo=UTC)
DEPART = datetime(2026, 12, 7, 14, 20, tzinfo=UTC)
ORIGIN = Place("Origin", LatLng(30.0, -95.0))
DESTINATION = Place("Destination", LatLng(31.0, -95.0))
TRIP_ID = UUID("00000000-0000-0000-0000-00000000000a")

# Provider order: A is the fastest, C the slowest.
FAST_SNOWY = bulged_route(-95.0, mph=65)  # straight up the middle
EAST_WINDY = bulged_route(-94.4, mph=60)
WEST_CALM = bulged_route(-95.6, mph=55)


def weather_by_region(cell: GridCell, start: datetime, hours: int) -> HourlyForecast:
    """Mid-trip band (lat 30.3-30.7): 50 mph wind to the east, heavy snow in the middle."""
    if 30.3 <= cell.lat <= 30.7:
        if cell.lng >= -94.8:
            return flat_forecast(start, hours, wind=50)  # only the east route goes here
        if cell.lng == -95.0:
            return flat_forecast(start, hours, snow=2.5)  # only the direct route
    return flat_forecast(start, hours)


def windy_everywhere(cell: GridCell, start: datetime, hours: int) -> HourlyForecast:
    return flat_forecast(start, hours, wind=50)


def calm(cell: GridCell, start: datetime, hours: int) -> HourlyForecast:
    return flat_forecast(start, hours)


def request(**overrides) -> TripRequest:
    args = {
        "origin": ORIGIN,
        "destination": DESTINATION,
        "departure": DEPART,
        "load_weight_lb": 35_000,
    }
    return TripRequest(**{**args, **overrides})


def make_use_case(
    routes: Sequence[RoutePath] = (FAST_SNOWY, EAST_WINDY, WEST_CALM),
    make: Callable[[GridCell, datetime, int], HourlyForecast] = weather_by_region,
    unavailable: Collection[GridCell] = frozenset(),
) -> tuple[PlanTrip, FakeRouter, FakeForecaster, InMemoryTripRepository]:
    router = FakeRouter(primary=list(routes))
    forecaster = FakeForecaster(make=make, unavailable=set(unavailable))
    repository = InMemoryTripRepository()
    use_case = PlanTrip(router, forecaster, repository, clock=lambda: NOW, new_id=lambda: TRIP_ID)
    return use_case, router, forecaster, repository


def test_recommends_the_safest_route_and_explains_why():
    plan_trip, _, _, repository = make_use_case()

    plan = plan_trip(request())

    assert [r.route_id for r in plan.routes] == ["C", "A", "B"]  # ranked, best first
    best, snowy, windy = plan.routes
    assert best.recommended
    assert best.rank == 1
    assert best.metrics.severe_mi == 0
    assert snowy.metrics.severe_mi > 0
    assert snowy.metrics.no_travel_mi == 0
    assert windy.metrics.no_travel_mi > 0  # 50 mph wind + 35,000 lb load
    assert best.reason.startswith("Fewest severe miles: 0 mi vs")
    assert "Route A is" in best.reason  # the fastest route's trade-off is spelled out
    assert best.reason.endswith("faster.")
    assert windy.reason.startswith("Crosses")
    assert plan.warnings == ()
    assert repository.get(TRIP_ID) is plan
    assert plan.created_at == NOW


def test_checkpoints_carry_weather_risk_and_drivers():
    plan_trip, *_ = make_use_case()
    plan = plan_trip(request())
    windy = next(r for r in plan.routes if r.route_id == "B")
    worst = max(windy.checkpoints, key=lambda c: c.level or 0)
    assert worst.level == RiskLevel.NO_TRAVEL
    assert worst.risk is not None
    assert worst.risk.load_rule_id == "wind_45_54_over_30k"
    assert worst.weather is not None
    assert worst.weather.wind_mph == 50


def test_load_weight_changes_the_outcome():
    plan_trip, *_ = make_use_case(make=windy_everywhere)

    light = plan_trip(request(load_weight_lb=30_000))
    heavy = plan_trip(request(load_weight_lb=30_001))

    assert {r.metrics.max_level for r in light.routes} == {RiskLevel.SEVERE}
    assert {r.metrics.max_level for r in heavy.routes} == {RiskLevel.NO_TRAVEL}
    assert heavy.warnings[0].startswith("Every route crosses No-Travel conditions")
    assert light.recommended.route_id == "A"  # equal risk everywhere -> fastest


def test_forecasts_are_fetched_once_for_all_routes_covering_the_heatmap_window():
    plan_trip, _, forecaster, _ = make_use_case()
    plan_trip(request())

    assert len(forecaster.calls) == 1
    cells, start, hours = forecaster.calls[0]
    assert start == datetime(2026, 12, 7, 14, tzinfo=UTC)
    assert hours == HEATMAP_HOURS  # short trip: the heatmap window dominates
    assert len(cells) == len(set(cells))


def test_router_receives_gross_weight_and_departure():
    plan_trip, router, *_ = make_use_case()
    plan_trip(request(load_weight_lb=42_000))
    call = router.calls[0]
    assert call.truck.gross_weight_lb == 35_000 + 42_000
    assert call.depart_at == DEPART
    assert call.max_routes == 3
    assert (call.origin, call.destination) == (ORIGIN.position, DESTINATION.position)


@pytest.mark.parametrize(
    ("interval", "expected_interval"),
    [(None, SampleInterval.TEN), (SampleInterval.TWENTY_FIVE, 25), (SampleInterval.FIFTY, 50)],
)
def test_sampling_interval(interval, expected_interval):
    plan_trip, *_ = make_use_case()
    plan = plan_trip(request(sample_interval=interval))
    assert plan.interval_mi == expected_interval
    route_a = next(r for r in plan.routes if r.route_id == "A")
    miles = [cp.checkpoint.mile for cp in route_a.checkpoints]
    assert miles[1] == pytest.approx(expected_interval)


def test_display_geometry_is_simplified_but_keeps_endpoints_and_etas():
    plan_trip, *_ = make_use_case()
    plan = plan_trip(request())
    route_a = next(r for r in plan.routes if r.route_id == "A")
    assert len(route_a.path.points) < len(FAST_SNOWY.points)
    assert route_a.path.points[0] == FAST_SNOWY.points[0]
    assert route_a.path.elapsed_s[-1] == FAST_SNOWY.duration_s
    assert plan.arrival(route_a) == DEPART + timedelta(seconds=FAST_SNOWY.duration_s)


def test_missing_forecasts_become_unknown_with_a_warning():
    east_of_middle = {
        GridCell(round(30 + i / 10, 1), round(-94.7 + j / 10, 1))
        for i in range(11)
        for j in range(5)
    }
    plan_trip, *_ = make_use_case(make=calm, unavailable=east_of_middle)
    plan = plan_trip(request())
    route_b = next(r for r in plan.routes if r.route_id == "B")
    assert route_b.metrics.unknown_mi > 0
    assert any(w.startswith("No forecast for") and "Route B" in w for w in plan.warnings)


def test_fewer_routes_than_requested_are_fine_and_extras_are_trimmed():
    plan_trip, *_ = make_use_case(routes=[WEST_CALM])
    assert [r.route_id for r in plan_trip(request()).routes] == ["A"]

    plan_trip, *_ = make_use_case(routes=[FAST_SNOWY, EAST_WINDY, WEST_CALM, FAST_SNOWY])
    assert len(plan_trip(request()).routes) == 3


def test_no_route_raises_and_saves_nothing():
    plan_trip, _, _, repository = make_use_case(routes=[])
    with pytest.raises(NoRouteFoundError):
        plan_trip(request())
    assert repository.plans == {}


@pytest.mark.parametrize(
    ("departure", "ok"),
    [
        (NOW - timedelta(hours=1), True),
        (NOW - timedelta(hours=1, seconds=1), False),
        (NOW + timedelta(days=7), True),
        (NOW + timedelta(days=7, seconds=1), False),
    ],
)
def test_departure_window(departure, ok):
    plan_trip, router, *_ = make_use_case()
    if ok:
        plan_trip(request(departure=departure))
    else:
        with pytest.raises(InvalidTripError) as info:
            plan_trip(request(departure=departure))
        assert "departure_at" in info.value.errors
        assert router.calls == []  # rejected before spending a routing call


def test_max_routes_is_validated():
    with pytest.raises(ValueError, match="max_routes"):
        PlanTrip(FakeRouter([]), FakeForecaster(make=calm), InMemoryTripRepository(), max_routes=6)
