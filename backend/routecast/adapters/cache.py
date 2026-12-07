"""Caching decorators for the forecaster and geocoder ports (PLAN §4.5).

The decorators are storage-agnostic: they talk to small ``*Store`` protocols,
implemented with the Django ORM in ``django_stores`` and in memory in tests.
"""

from __future__ import annotations

from collections.abc import Callable, Collection, Mapping, Sequence
from datetime import UTC, datetime, timedelta
from typing import Protocol

from routecast.domain.forecast import HourlyForecast
from routecast.domain.geo import GridCell
from routecast.domain.models import Place
from routecast.ports import Geocoder, WeatherForecaster

_HOUR = timedelta(hours=1)


def _utcnow() -> datetime:
    return datetime.now(UTC)


class ForecastStore(Protocol):
    def load(self, keys: Collection[str], fresh_since: datetime) -> dict[str, HourlyForecast]: ...

    def save(self, forecasts: Mapping[str, HourlyForecast], fetched_at: datetime) -> None: ...


class GeocodeStore(Protocol):
    def load(self, query_key: str, fresh_since: datetime) -> list[Place] | None: ...

    def save(self, query_key: str, places: Sequence[Place], fetched_at: datetime) -> None: ...


class CachedForecaster:
    """Serves fresh cached forecasts and fetches only the cells that are missing."""

    def __init__(
        self,
        inner: WeatherForecaster,
        store: ForecastStore,
        ttl: timedelta,
        clock: Callable[[], datetime] = _utcnow,
    ) -> None:
        self._inner = inner
        self._store = store
        self._ttl = ttl
        self._clock = clock

    def hourly(
        self, cells: Sequence[GridCell], start: datetime, hours: int
    ) -> dict[GridCell, HourlyForecast]:
        now = self._clock()
        unique = list(dict.fromkeys(cells))
        cached = self._store.load([c.key for c in unique], fresh_since=now - self._ttl)
        end = start + (hours - 1) * _HOUR

        result: dict[GridCell, HourlyForecast] = {}
        missing: list[GridCell] = []
        for cell in unique:
            forecast = cached.get(cell.key)
            if forecast is not None and forecast.start <= start and forecast.end >= end:
                result[cell] = forecast
            else:
                missing.append(cell)

        if missing:
            fetched = self._inner.hourly(missing, start, hours)
            if fetched:
                self._store.save({c.key: f for c, f in fetched.items()}, fetched_at=now)
            result.update(fetched)
        return result


class CachedGeocoder:
    def __init__(
        self,
        inner: Geocoder,
        store: GeocodeStore,
        ttl: timedelta,
        clock: Callable[[], datetime] = _utcnow,
    ) -> None:
        self._inner = inner
        self._store = store
        self._ttl = ttl
        self._clock = clock

    def search(self, query: str, limit: int = 5) -> list[Place]:
        key = f"{' '.join(query.lower().split())}|{limit}"
        now = self._clock()
        cached = self._store.load(key, fresh_since=now - self._ttl)
        if cached is not None:
            return cached
        places = self._inner.search(query, limit)
        self._store.save(key, places, fetched_at=now)
        return places
