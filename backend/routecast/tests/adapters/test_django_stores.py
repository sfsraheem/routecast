from datetime import UTC, datetime, timedelta

import pytest

from routecast.adapters.django_stores import DjangoForecastStore, DjangoGeocodeStore
from routecast.domain.forecast import HourlyForecast
from routecast.domain.models import LatLng, Place
from routecast.models import ForecastCacheEntry, GeocodeCacheEntry

pytestmark = pytest.mark.django_db

NOW = datetime(2026, 12, 7, 12, tzinfo=UTC)
FORECAST = HourlyForecast(
    start=datetime(2026, 12, 8, 12, tzinfo=UTC),
    wind_mph=(10.5, None, 30.0),
    gust_mph=(20.0, None, 45.5),
    rain_in=(0.0, 0.12, None),
    snow_in=(0.0, 0.0, 1.25),
)


def test_forecast_round_trip_preserves_values_and_gaps():
    store = DjangoForecastStore()
    store.save({"30.00,-95.00": FORECAST}, fetched_at=NOW)
    loaded = store.load(["30.00,-95.00", "missing"], fresh_since=NOW - timedelta(minutes=1))
    assert loaded == {"30.00,-95.00": FORECAST}


def test_forecast_freshness_and_upsert():
    store = DjangoForecastStore()
    store.save({"k": FORECAST}, fetched_at=NOW - timedelta(hours=2))
    assert store.load(["k"], fresh_since=NOW - timedelta(hours=1)) == {}

    newer = HourlyForecast(
        start=FORECAST.start, wind_mph=(1.0,), gust_mph=(2.0,), rain_in=(0.0,), snow_in=(0.0,)
    )
    store.save({"k": newer}, fetched_at=NOW)
    assert store.load(["k"], fresh_since=NOW - timedelta(hours=1)) == {"k": newer}
    assert ForecastCacheEntry.objects.count() == 1


def test_geocode_round_trip_and_overwrite():
    store = DjangoGeocodeStore()
    places = [Place("Chicago, IL", LatLng(41.883229, -87.632398))]
    store.save("chicago|5", places, fetched_at=NOW)
    assert store.load("chicago|5", fresh_since=NOW) == places
    assert store.load("chicago|5", fresh_since=NOW + timedelta(seconds=1)) is None
    assert store.load("other|5", fresh_since=NOW - timedelta(days=1)) is None

    store.save("chicago|5", [], fetched_at=NOW + timedelta(days=1))
    assert store.load("chicago|5", fresh_since=NOW) == []


def test_model_string_representations():
    DjangoForecastStore().save({"30.00,-95.00": FORECAST}, fetched_at=NOW)
    DjangoGeocodeStore().save("chicago|5", [], fetched_at=NOW)
    assert str(ForecastCacheEntry.objects.get()) == "30.00,-95.00 @ 2026-12-07 12:00"
    assert str(GeocodeCacheEntry.objects.get()) == "chicago|5"
