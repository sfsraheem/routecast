from datetime import UTC, datetime, timedelta

import httpx
import pytest
import respx

from routecast.adapters.cache import CachedForecaster, CachedGeocoder
from routecast.adapters.open_meteo.forecaster import OpenMeteoForecaster
from routecast.domain.geo import GridCell
from routecast.domain.models import LatLng, Place
from routecast.tests.adapters.test_open_meteo import echo_open_meteo
from routecast.tests.fakes import (
    FakeForecaster,
    FakeGeocoder,
    InMemoryForecastStore,
    InMemoryGeocodeStore,
    flat_forecast,
)

NOW = datetime(2026, 12, 7, 12, tzinfo=UTC)
START = datetime(2026, 12, 8, 12, tzinfo=UTC)
TTL = timedelta(minutes=60)
A, B, C = GridCell(30.0, -95.0), GridCell(30.1, -95.0), GridCell(30.2, -95.0)


class Clock:
    def __init__(self, now: datetime) -> None:
        self.now = now

    def __call__(self) -> datetime:
        return self.now


@pytest.fixture
def clock():
    return Clock(NOW)


@pytest.fixture
def inner():
    return FakeForecaster(make=lambda cell, start, hours: flat_forecast(start, hours))


@pytest.fixture
def cached(inner, clock):
    return CachedForecaster(inner, InMemoryForecastStore(), TTL, clock=clock)


# ---------------------------------------------------------------- forecaster cache


def test_second_request_is_served_from_cache(cached, inner):
    first = cached.hourly([A, B], START, 10)
    second = cached.hourly([A, B], START, 10)
    assert first == second
    assert len(inner.calls) == 1


def test_only_missing_cells_are_fetched(cached, inner):
    cached.hourly([A], START, 10)
    cached.hourly([A, B, B], START, 10)
    assert inner.calls[1][0] == (B,)


def test_stale_entries_are_refetched(cached, inner, clock):
    cached.hourly([A], START, 10)
    clock.now += TTL + timedelta(seconds=1)
    cached.hourly([A], START, 10)
    assert len(inner.calls) == 2


def test_entries_not_covering_the_window_are_refetched(cached, inner):
    cached.hourly([A], START, 10)
    cached.hourly([A], START + timedelta(hours=2), 5)  # inside the cached window: hit
    cached.hourly([A], START, 20)  # ends later: miss
    cached.hourly([A], START - timedelta(hours=1), 5)  # starts earlier: miss
    assert len(inner.calls) == 3


def test_unavailable_cells_are_not_cached(clock):
    inner = FakeForecaster(make=lambda c, s, h: flat_forecast(s, h), unavailable={A})
    store = InMemoryForecastStore()
    result = CachedForecaster(inner, store, TTL, clock=clock).hourly([A], START, 5)
    assert result == {}
    assert store.rows == {}


# ---------------------------------------------------------------- forecaster contract


@pytest.fixture(params=["fake", "cached", "open_meteo"])
def any_forecaster(request, http_client):
    make = FakeForecaster(make=lambda cell, start, hours: flat_forecast(start, hours))
    if request.param == "fake":
        yield make
    elif request.param == "cached":
        yield CachedForecaster(make, InMemoryForecastStore(), TTL, clock=lambda: NOW)
    else:
        with respx.mock:
            respx.get("https://api.open-meteo.com/v1/forecast").mock(side_effect=echo_open_meteo)
            yield OpenMeteoForecaster(http_client, clock=lambda: NOW)


def test_contract_returns_requested_cells_covering_the_window(any_forecaster):
    result = any_forecaster.hourly([A, B, C], START, 24)
    assert set(result) <= {A, B, C}
    assert result  # at least something for a healthy provider
    for forecast in result.values():
        assert forecast.start <= START
        assert forecast.end >= START + timedelta(hours=23)
        assert forecast.at(START + timedelta(hours=12, minutes=20)) is not None


# ---------------------------------------------------------------- geocoder cache


def test_geocoder_cache_normalises_queries_and_expires(clock):
    places = [Place("Chicago, IL", LatLng(41.88, -87.63))]
    inner = FakeGeocoder(places)
    store = InMemoryGeocodeStore()
    geocoder = CachedGeocoder(inner, store, timedelta(days=30), clock=clock)

    assert geocoder.search("Chicago") == places
    assert geocoder.search("  chicago ") == places
    assert len(inner.calls) == 1
    assert "chicago|5" in store.rows

    geocoder.search("chicago", limit=3)  # different limit: separate entry
    clock.now += timedelta(days=31)
    geocoder.search("chicago")
    assert len(inner.calls) == 3


def test_empty_results_are_cached_too(clock):
    inner = FakeGeocoder([])
    geocoder = CachedGeocoder(inner, InMemoryGeocodeStore(), timedelta(days=1), clock=clock)
    assert geocoder.search("nowhere") == []
    assert geocoder.search("nowhere") == []
    assert len(inner.calls) == 1


def test_http_errors_are_not_cached(clock, http_client, no_sleep):
    from routecast.adapters.tomtom.geocoder import TomTomGeocoder
    from routecast.ports import ProviderUnavailableError

    store = InMemoryGeocodeStore()
    geocoder = CachedGeocoder(
        TomTomGeocoder(http_client, api_key="k"), store, timedelta(days=1), clock=clock
    )
    with respx.mock:
        respx.get(url__startswith="https://api.tomtom.com/").mock(return_value=httpx.Response(503))
        with pytest.raises(ProviderUnavailableError):
            geocoder.search("chicago")
    assert store.rows == {}


def test_default_clock_is_utc_now():
    geocoder = CachedGeocoder(FakeGeocoder([]), InMemoryGeocodeStore(), timedelta(days=1))
    geocoder.search("chicago")
    geocoder.search("chicago")  # cached under the real clock
