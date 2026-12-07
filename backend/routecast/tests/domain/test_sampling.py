from datetime import datetime, timedelta, timezone
from itertools import pairwise

import pytest
from hypothesis import given
from hypothesis import strategies as st

from routecast.domain.geo import cumulative_miles
from routecast.domain.models import LatLng, RoutePath
from routecast.domain.sampling import SampleInterval, checkpoint_miles, sample_checkpoints
from routecast.tests.factories import DEPARTURE, straight_route


def hours_after_departure(eta: datetime) -> float:
    return (eta - DEPARTURE).total_seconds() / 3600


@pytest.mark.parametrize(
    ("total", "interval", "expected"),
    [
        (100, 10, tuple(range(0, 101, 10))),  # exact multiple: destination not duplicated
        (105, 25, (0, 25, 50, 75, 100, 105)),
        (5, 10, (0, 5)),  # shorter than one interval: origin + destination
        (0, 10, (0,)),
    ],
)
def test_checkpoint_miles(total, interval, expected):
    assert checkpoint_miles(total, interval) == pytest.approx(expected)


def test_checkpoint_miles_tolerates_float_noise():
    assert checkpoint_miles(30.0000000001, 10) == pytest.approx((0, 10, 20, 30.0000000001))
    assert checkpoint_miles(29.9999999999, 10) == pytest.approx((0, 10, 20, 29.9999999999))


def test_checkpoint_miles_rejects_bad_interval():
    with pytest.raises(ValueError, match="positive"):
        checkpoint_miles(100, 0)


def test_checkpoints_have_positions_etas_and_coverage():
    route = straight_route(105, mph=50)
    cps = sample_checkpoints(route, 25, DEPARTURE)

    assert [round(c.mile, 6) for c in cps] == [0, 25, 50, 75, 100, 105]
    assert cps[0].position == route.points[0]
    assert cps[-1].position.lat == pytest.approx(route.points[-1].lat)
    # 50 mph -> 30 minutes per 25 miles
    assert hours_after_departure(cps[1].eta) == pytest.approx(0.5)
    assert hours_after_departure(cps[-1].eta) == pytest.approx(105 / 50)
    # Each checkpoint owns the miles halfway to its neighbours.
    assert (cps[0].covers_from_mi, cps[0].covers_to_mi) == pytest.approx((0, 12.5))
    assert (cps[1].covers_from_mi, cps[1].covers_to_mi) == pytest.approx((12.5, 37.5))
    assert (cps[-1].covers_from_mi, cps[-1].covers_to_mi) == pytest.approx((102.5, 105))
    assert [c.index for c in cps] == list(range(6))


@given(
    miles=st.floats(min_value=1, max_value=3000),
    interval=st.sampled_from(list(SampleInterval)),
)
def test_coverage_partitions_the_route(miles, interval):
    cps = sample_checkpoints(
        straight_route(miles, step_mi=max(1.0, miles / 200)), interval, DEPARTURE
    )
    assert sum(c.covered_mi for c in cps) == pytest.approx(miles, rel=1e-9)
    for a, b in pairwise(cps):
        assert a.covers_to_mi == pytest.approx(b.covers_from_mi)
        assert a.eta <= b.eta


def test_etas_follow_provider_travel_times_not_constant_speed():
    # Two equal-length segments: the first takes 1 h, the second 3 h (traffic).
    route = RoutePath(
        points=(LatLng(30, -95), LatLng(31, -95), LatLng(32, -95)),
        elapsed_s=(0, 3600, 4 * 3600),
    )
    total = cumulative_miles(route.points)[-1]
    cps = sample_checkpoints(route, total / 4, DEPARTURE)
    assert [hours_after_departure(c.eta) for c in cps] == pytest.approx([0, 0.5, 1, 2.5, 4])


def test_departure_must_be_timezone_aware():
    with pytest.raises(ValueError, match="timezone-aware"):
        sample_checkpoints(straight_route(50), 10, datetime(2026, 12, 8, 12, 0))  # noqa: DTZ001


def test_etas_are_normalised_to_utc():
    local = DEPARTURE.astimezone(timezone(timedelta(hours=-6)))
    cps = sample_checkpoints(straight_route(60, mph=60), 10, local)
    assert cps[0].eta.utcoffset() == timedelta(0)
    assert cps[0].eta == DEPARTURE
    assert hours_after_departure(cps[-1].eta) == pytest.approx(1)


@pytest.mark.parametrize(
    ("miles", "expected"),
    [(50, 10), (300, 10), (300.1, 25), (1000, 25), (1000.1, 50), (2800, 50)],
)
def test_auto_interval(miles, expected):
    assert SampleInterval.auto(miles) == expected


@pytest.mark.parametrize(
    ("points", "elapsed", "message"),
    [
        ((LatLng(0, 0),), (0,), "at least two"),
        ((LatLng(0, 0), LatLng(1, 0)), (0,), "same length"),
        ((LatLng(0, 0), LatLng(1, 0)), (5, 10), "start at 0"),
        ((LatLng(0, 0), LatLng(1, 0), LatLng(2, 0)), (0, 10, 5), "non-decreasing"),
    ],
)
def test_route_path_validation(points, elapsed, message):
    with pytest.raises(ValueError, match=message):
        RoutePath(points=points, elapsed_s=elapsed)


def test_route_duration():
    assert straight_route(120, mph=60).duration_s == pytest.approx(7200)
