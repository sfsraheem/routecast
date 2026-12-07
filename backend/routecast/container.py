"""Composition root: the only place that knows which adapter implements which port.

Everything is built lazily, so a missing API key surfaces as a clear provider
error on first use instead of breaking app start-up (and tests can override
these factories).
"""

from __future__ import annotations

from datetime import timedelta
from functools import cache

import httpx
from django.conf import settings

from routecast.adapters.alternatives import AlternativeFillingRouter
from routecast.adapters.cache import CachedForecaster, CachedGeocoder
from routecast.adapters.django_stores import DjangoForecastStore, DjangoGeocodeStore
from routecast.adapters.open_meteo.forecaster import OpenMeteoForecaster
from routecast.adapters.tomtom.geocoder import TomTomGeocoder
from routecast.adapters.tomtom.router import TomTomRouter
from routecast.ports import Geocoder, Router, WeatherForecaster

GEOCODE_CACHE_TTL = timedelta(days=30)


@cache
def http_client() -> httpx.Client:
    # One pooled, thread-safe client shared by all adapters.
    return httpx.Client(
        timeout=settings.HTTP_TIMEOUT_SECONDS,
        headers={"User-Agent": "Routecast/0.1"},
        limits=httpx.Limits(max_connections=20, max_keepalive_connections=10),
    )


@cache
def router() -> Router:
    return AlternativeFillingRouter(
        TomTomRouter(http_client(), settings.TOMTOM_API_KEY, settings.TOMTOM_BASE_URL)
    )


@cache
def forecaster() -> WeatherForecaster:
    return CachedForecaster(
        OpenMeteoForecaster(http_client(), settings.OPEN_METEO_BASE_URL),
        DjangoForecastStore(),
        ttl=timedelta(minutes=settings.FORECAST_CACHE_TTL_MINUTES),
    )


@cache
def geocoder() -> Geocoder:
    return CachedGeocoder(
        TomTomGeocoder(http_client(), settings.TOMTOM_API_KEY, settings.TOMTOM_BASE_URL),
        DjangoGeocodeStore(),
        ttl=GEOCODE_CACHE_TTL,
    )
