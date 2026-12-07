from datetime import UTC, datetime, timedelta
from uuid import UUID

import pytest

from routecast.application.build_heatmap import BuildHeatmap
from routecast.application.errors import TripNotFoundError
from routecast.application.get_trip import get_trip
from routecast.application.plan_trip import PlanTrip
from routecast.domain.forecast import HourlyForecast
from routecast.domain.geo import GridCell
from routecast.domain.models import LatLng, Place
from routecast.domain.trip import TripRequest
from routecast.tests.factories import bulged_route
from routecast.tests.fakes import (
    FakeForecaster,
    FakeRouter,
    InMemoryTripRepository,
    flat_forecast,
)

NOW = datetime(2026, 12, 7, 12, tzinfo=UTC)
DEPART = datetime(2026, 12, 7, 14, 20, tzinfo=UTC)
TRIP_ID = UUID("00000000-0000-0000-0000-0000000000b1")


def rising_wind(cell: GridCell, start: datetime, hours: int) -> HourlyForecast:
    """Wind ramps 10 mph per hour from calm: Low -> Moderate (h2) -> ... -> No Travel."""
    return HourlyForecast(
        start=start,
        wind_mph=tuple(min(10.0 * h, 80.0) for h in range(hours)),
        gust_mph=(None,) * hours,
        rain_in=(0.0,) * hours,
        snow_in=(0.0,) * hours,
    )


@pytest.fixture
def repository():
    repo = InMemoryTripRepository()
    plan_trip = PlanTrip(
        FakeRouter([bulged_route(-95.0), bulged_route(-94.6)]),
        FakeForecaster(make=lambda cell, start, hours: flat_forecast(start, hours)),
        repo,
        clock=lambda: NOW,
        new_id=lambda: TRIP_ID,
    )
    plan_trip(
        TripRequest(
            Place("O", LatLng(30, -95)), Place("D", LatLng(31, -95)), DEPART, load_weight_lb=20_000
        )
    )
    return repo


def test_builds_hourly_levels_for_the_corridor(repository):
    forecaster = FakeForecaster(make=rising_wind, unavailable={GridCell(30.5, -95.0)})
    heatmap = BuildHeatmap(forecaster, repository, max_points=400)(TRIP_ID)

    assert heatmap.start == datetime(2026, 12, 7, 14, tzinfo=UTC)
    assert heatmap.hours == 49
    assert 0 < len(heatmap.points) <= 400
    by_cell = {(p.lat, p.lng): p.levels for p in heatmap.points}
    assert by_cell[(30.5, -95.0)] == "-" * 49  # no forecast for this cell
    known = next(levels for levels in by_cell.values() if levels[0] != "-")
    # 0-20 mph Low, 30 Moderate, 40 High, 50 Severe, 60+ No Travel (20,000 lb: no load rule)
    assert known[:8] == "00012344"
    assert set(known[6:]) == {"4"}

    _, start, hours = forecaster.calls[0]
    assert (start, hours) == (heatmap.start, 49)


def test_heatmap_is_built_once_then_served_from_storage(repository):
    forecaster = FakeForecaster(make=rising_wind)
    build = BuildHeatmap(forecaster, repository)
    first = build(TRIP_ID)
    second = build(TRIP_ID)
    assert first is second
    assert len(forecaster.calls) == 1
    assert repository.get_heatmap(TRIP_ID) is first


def test_unknown_trip(repository):
    build = BuildHeatmap(FakeForecaster(make=rising_wind), repository)
    missing = UUID(int=1)
    with pytest.raises(TripNotFoundError):
        build(missing)
    with pytest.raises(TripNotFoundError):
        get_trip(repository, missing)
    assert get_trip(repository, TRIP_ID).id == TRIP_ID


def test_heatmap_hours_follow_departure_not_now(repository):
    forecaster = FakeForecaster(make=rising_wind)
    heatmap = BuildHeatmap(forecaster, repository, hours=5)(TRIP_ID)
    assert heatmap.start - NOW == timedelta(hours=2)
    assert {len(p.levels) for p in heatmap.points} == {5}
