from datetime import UTC, datetime, timedelta

import pytest

from routecast.domain.forecast import floor_to_hour, hours_spanned
from routecast.domain.models import LatLng, Place
from routecast.domain.trip import InvalidTripError, TripRequest

CHICAGO = Place("Chicago, IL", LatLng(41.8781, -87.6298))
DENVER = Place("Denver, CO", LatLng(39.7392, -104.9903))
DEPART = datetime(2026, 12, 8, 14, 30, tzinfo=UTC)


def test_valid_request():
    request = TripRequest(CHICAGO, DENVER, DEPART, load_weight_lb=42_000)
    assert request.sample_interval is None


@pytest.mark.parametrize(
    ("kwargs", "field"),
    [
        ({"departure": datetime(2026, 12, 8, 14, 30)}, "departure_at"),  # noqa: DTZ001
        ({"load_weight_lb": 0}, "load_weight_lb"),
        ({"load_weight_lb": 80_001}, "load_weight_lb"),
        ({"destination": Place("Next door", LatLng(41.879, -87.630))}, "destination"),
    ],
)
def test_invalid_requests_name_the_field(kwargs, field):
    args = {"origin": CHICAGO, "destination": DENVER, "departure": DEPART, "load_weight_lb": 1000}
    with pytest.raises(InvalidTripError) as info:
        TripRequest(**{**args, **kwargs})
    assert field in info.value.errors
    assert field in str(info.value)


def test_all_problems_are_reported_together():
    with pytest.raises(InvalidTripError) as info:
        TripRequest(CHICAGO, CHICAGO, DEPART, load_weight_lb=-5)
    assert set(info.value.errors) == {"load_weight_lb", "destination"}


def test_hour_helpers():
    assert floor_to_hour(DEPART) == datetime(2026, 12, 8, 14, tzinfo=UTC)
    local = DEPART.astimezone(UTC).replace(tzinfo=None)
    assert floor_to_hour(local.replace(tzinfo=UTC)) == datetime(2026, 12, 8, 14, tzinfo=UTC)
    start = datetime(2026, 12, 8, 14, tzinfo=UTC)
    assert hours_spanned(start, start) == 1
    assert hours_spanned(start, start + timedelta(minutes=1)) == 2  # precip bucket ending 15:00
    assert hours_spanned(start, start + timedelta(hours=48)) == 49
    assert hours_spanned(start, start - timedelta(hours=1)) == 1
