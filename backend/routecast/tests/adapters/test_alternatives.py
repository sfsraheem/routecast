from datetime import UTC, datetime

import pytest

from routecast.adapters.alternatives import AlternativeFillingRouter, via_points
from routecast.domain.geo import haversine_mi
from routecast.domain.models import LatLng, RoutePath, TruckProfile
from routecast.ports import NoRouteFoundError
from routecast.tests.fakes import FakeRouter

ORIGIN = LatLng(30.0, -95.0)
DESTINATION = LatLng(31.0, -95.0)  # due north, ~69 mi
DEPART = datetime(2026, 12, 8, 12, tzinfo=UTC)
TRUCK = TruckProfile(gross_weight_lb=70_000)


def route_via(lng: float, steps: int = 100) -> RoutePath:
    """North-bound route bulging to ``lng`` in the middle (dense, so overlap is meaningful)."""
    pts = []
    for i in range(steps + 1):
        f = i / steps
        bulge = 1 - abs(2 * f - 1)
        pts.append(LatLng(30.0 + f, -95.0 + (lng + 95.0) * bulge))
    return RoutePath(points=tuple(pts), elapsed_s=tuple(float(i) for i in range(steps + 1)))


MAIN = route_via(-95.0)
EAST = route_via(-94.6)
WEST = route_via(-95.4)


def plan(router: FakeRouter, max_routes: int = 3) -> list[RoutePath]:
    return AlternativeFillingRouter(router).routes(
        ORIGIN, DESTINATION, DEPART, TRUCK, max_routes=max_routes
    )


def test_enough_routes_pass_straight_through():
    router = FakeRouter(primary=[MAIN, EAST, WEST])
    assert plan(router) == [MAIN, EAST, WEST]
    assert len(router.calls) == 1


def test_missing_alternatives_are_filled_via_side_points():
    router = FakeRouter(primary=[MAIN], via_results=[EAST, WEST])
    assert plan(router) == [MAIN, EAST, WEST]
    via_calls = router.calls[1:]
    assert [c.max_routes for c in via_calls] == [1, 1]
    assert via_calls[0].via[0].lng > ORIGIN.lng  # first offset is to the east (right)
    assert via_calls[1].via[0].lng < ORIGIN.lng


def test_near_duplicates_and_dead_ends_are_skipped():
    router = FakeRouter(
        primary=[MAIN],
        via_results=[route_via(-95.001), NoRouteFoundError("x"), EAST, WEST],
    )
    assert plan(router) == [MAIN, EAST, WEST]
    assert len(router.calls) == 5


def test_returns_fewer_routes_when_no_distinct_alternative_exists():
    router = FakeRouter(primary=[MAIN], via_results=[MAIN, MAIN, MAIN, MAIN])
    assert plan(router) == [MAIN]


def test_via_requests_and_empty_results_are_not_filled():
    router = FakeRouter(primary=[MAIN], via_results=[EAST])
    filler = AlternativeFillingRouter(router)
    assert filler.routes(ORIGIN, DESTINATION, DEPART, TRUCK, via=[LatLng(30.5, -94.5)]) == [EAST]
    assert len(router.calls) == 1  # caller-supplied via: no extra alternatives generated
    assert plan(FakeRouter(primary=[])) == []


def test_never_returns_more_than_requested():
    router = FakeRouter(primary=[MAIN, EAST, WEST])
    assert plan(router, max_routes=2) == [MAIN, EAST]


def test_via_points_sit_perpendicular_to_the_trip_at_the_route_midpoint():
    east, west = via_points(MAIN, ORIGIN, DESTINATION, (0.15, -0.15))
    span = haversine_mi(ORIGIN, DESTINATION)
    for p in (east, west):
        assert p.lat == pytest.approx(30.5, abs=0.01)
        assert haversine_mi(p, LatLng(30.5, -95.0)) == pytest.approx(0.15 * span, rel=0.01)
    assert east.lng > -95.0 > west.lng
