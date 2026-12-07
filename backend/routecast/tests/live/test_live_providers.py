"""Smoke tests against the real providers. Excluded by default; run with ``pytest -m live``."""

from datetime import UTC, datetime, timedelta

import pytest
from django.conf import settings

from routecast.adapters.open_meteo.forecaster import OpenMeteoForecaster
from routecast.adapters.tomtom.geocoder import TomTomGeocoder
from routecast.adapters.tomtom.router import TomTomRouter
from routecast.domain.geo import GridCell
from routecast.domain.models import LatLng, TruckProfile

pytestmark = pytest.mark.live

needs_tomtom = pytest.mark.skipif(not settings.TOMTOM_API_KEY, reason="TOMTOM_API_KEY not set")


def _next_hour() -> datetime:
    return datetime.now(UTC).replace(minute=0, second=0, microsecond=0) + timedelta(hours=1)


@needs_tomtom
def test_tomtom_truck_routes(http_client):
    router = TomTomRouter(http_client, settings.TOMTOM_API_KEY)
    routes = router.routes(
        LatLng(41.8781, -87.6298), LatLng(41.5250, -88.0817), _next_hour(), TruckProfile(70_000)
    )
    assert routes
    assert all(r.duration_s > 0 for r in routes)


@needs_tomtom
def test_tomtom_search(http_client):
    places = TomTomGeocoder(http_client, settings.TOMTOM_API_KEY).search("Denver")
    assert any("Denver" in p.label for p in places)


def test_open_meteo_forecast(http_client):
    cell = GridCell(41.9, -87.6)
    result = OpenMeteoForecaster(http_client).hourly([cell], _next_hour(), hours=6)
    assert result[cell].hours == 6
