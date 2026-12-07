"""Postgres-backed implementations of the cache store protocols."""

from __future__ import annotations

from collections.abc import Collection, Mapping, Sequence
from datetime import datetime

from routecast.domain.forecast import HourlyForecast
from routecast.domain.models import LatLng, Place
from routecast.models import ForecastCacheEntry, GeocodeCacheEntry

_SERIES = ("wind_mph", "gust_mph", "rain_in", "snow_in")


class DjangoForecastStore:
    def load(self, keys: Collection[str], fresh_since: datetime) -> dict[str, HourlyForecast]:
        rows = ForecastCacheEntry.objects.filter(
            cell_key__in=list(keys), fetched_at__gte=fresh_since
        )
        return {
            row.cell_key: HourlyForecast(
                start=row.start, **{name: tuple(row.series[name]) for name in _SERIES}
            )
            for row in rows
        }

    def save(self, forecasts: Mapping[str, HourlyForecast], fetched_at: datetime) -> None:
        ForecastCacheEntry.objects.bulk_create(
            [
                ForecastCacheEntry(
                    cell_key=key,
                    fetched_at=fetched_at,
                    start=forecast.start,
                    series={name: list(getattr(forecast, name)) for name in _SERIES},
                )
                for key, forecast in forecasts.items()
            ],
            update_conflicts=True,
            unique_fields=["cell_key"],
            update_fields=["fetched_at", "start", "series"],
        )


class DjangoGeocodeStore:
    def load(self, query_key: str, fresh_since: datetime) -> list[Place] | None:
        row = GeocodeCacheEntry.objects.filter(
            query_key=query_key, fetched_at__gte=fresh_since
        ).first()
        if row is None:
            return None
        return [Place(r["label"], LatLng(r["lat"], r["lng"])) for r in row.results]

    def save(self, query_key: str, places: Sequence[Place], fetched_at: datetime) -> None:
        GeocodeCacheEntry.objects.update_or_create(
            query_key=query_key,
            defaults={
                "fetched_at": fetched_at,
                "results": [
                    {"label": p.label, "lat": p.position.lat, "lng": p.position.lng} for p in places
                ],
            },
        )
