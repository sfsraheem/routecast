from datetime import UTC, datetime, timedelta, timezone
from uuid import UUID

import pytest

from routecast.adapters.django_repository import DjangoTripRepository
from routecast.application.plan_trip import PlanTrip
from routecast.domain.models import LatLng, Place
from routecast.domain.sampling import SampleInterval
from routecast.domain.trip import Heatmap, HeatmapPoint, TripRequest
from routecast.models import Trip, TripHeatmap, TripRoute
from routecast.tests.application.test_plan_trip import (
    EAST_WINDY,
    FAST_SNOWY,
    WEST_CALM,
    weather_by_region,
)
from routecast.tests.fakes import FakeForecaster, FakeRouter

pytestmark = pytest.mark.django_db

NOW = datetime(2026, 12, 7, 12, tzinfo=UTC)
CENTRAL = timezone(timedelta(hours=-6))
TRIP_ID = UUID("00000000-0000-0000-0000-0000000000c1")


@pytest.fixture
def repository():
    return DjangoTripRepository()


@pytest.fixture
def plan(repository):
    """A realistic plan with all three risk outcomes, saved through the real repository."""
    plan_trip = PlanTrip(
        FakeRouter([FAST_SNOWY, EAST_WINDY, WEST_CALM]),
        FakeForecaster(make=weather_by_region, unavailable=set()),
        repository,
        clock=lambda: NOW,
        new_id=lambda: TRIP_ID,
    )
    return plan_trip(
        TripRequest(
            Place("Origin, TX", LatLng(30.0, -95.0)),
            Place("Destination, TX", LatLng(31.0, -95.0)),
            datetime(2026, 12, 7, 8, 20, tzinfo=CENTRAL),  # 14:20 UTC, given in local time
            load_weight_lb=35_000,
            sample_interval=SampleInterval.TEN,
        )
    )


def test_round_trip_preserves_the_whole_aggregate(repository, plan):
    loaded = repository.get(TRIP_ID)
    assert loaded is not None

    assert loaded.id == plan.id
    assert loaded.created_at == plan.created_at
    assert loaded.request == plan.request  # same instant, even though stored in UTC
    assert loaded.interval_mi == plan.interval_mi
    assert loaded.warnings == plan.warnings
    for saved, original in zip(loaded.routes, plan.routes, strict=True):
        assert saved.route_id == original.route_id
        assert saved.rank == original.rank
        assert saved.reason == original.reason
        assert saved.metrics == original.metrics
        assert saved.checkpoints == original.checkpoints  # weather, risk, drivers, load rule
        assert saved.path.summary == original.path.summary
        assert len(saved.path.points) == len(original.path.points)
        for a, b in zip(saved.path.points, original.path.points, strict=True):
            assert a.lat == pytest.approx(b.lat, abs=1e-5)
            assert a.lng == pytest.approx(b.lng, abs=1e-5)
        assert saved.path.elapsed_s == tuple(float(round(t)) for t in original.path.elapsed_s)


def test_routes_are_stored_as_queryable_rows(plan):
    rows = list(TripRoute.objects.filter(trip_id=TRIP_ID))
    assert [r.route_id for r in rows] == ["C", "A", "B"]  # ordered by rank
    assert rows[0].severe_mi == 0
    assert rows[2].no_travel_mi > 0
    assert str(rows[0]) == "Route C (rank 1)"
    assert str(Trip.objects.get()) == "Origin, TX → Destination, TX (2026-12-07 14:20)"


def test_unknown_trip_returns_none(repository):
    assert repository.get(UUID(int=7)) is None
    assert repository.get_heatmap(UUID(int=7)) is None


def test_heatmap_round_trip_and_overwrite(repository, plan):
    heatmap = Heatmap(
        start=datetime(2026, 12, 7, 14, tzinfo=UTC),
        hours=3,
        spacing_deg=0.25,
        points=(HeatmapPoint(30.0, -95.0, "01-"), HeatmapPoint(30.25, -95.0, "444")),
    )
    repository.save_heatmap(TRIP_ID, heatmap)
    assert repository.get_heatmap(TRIP_ID) == heatmap

    replacement = Heatmap(heatmap.start, 1, 0.5, (HeatmapPoint(30.0, -95.0, "2"),))
    repository.save_heatmap(TRIP_ID, replacement)
    assert repository.get_heatmap(TRIP_ID) == replacement
    assert TripHeatmap.objects.count() == 1
    assert str(TripHeatmap.objects.get()) == f"Heatmap for {TRIP_ID}"
