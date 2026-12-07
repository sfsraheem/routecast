"""In-memory test doubles for the ports and cache stores."""

from __future__ import annotations

from collections.abc import Callable, Collection, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import datetime
from uuid import UUID

from routecast.domain.forecast import HourlyForecast
from routecast.domain.geo import GridCell
from routecast.domain.models import LatLng, Place, RoutePath, TruckProfile
from routecast.domain.trip import Heatmap, TripPlan


@dataclass
class RouterCall:
    origin: LatLng
    destination: LatLng
    depart_at: datetime
    truck: TruckProfile
    max_routes: int
    via: tuple[LatLng, ...]


@dataclass
class FakeRouter:
    """Returns ``primary`` for direct requests and pops ``via_results`` for via requests."""

    primary: list[RoutePath]
    via_results: list[RoutePath | Exception] = field(default_factory=list)
    calls: list[RouterCall] = field(default_factory=list)

    def routes(
        self,
        origin: LatLng,
        destination: LatLng,
        depart_at: datetime,
        truck: TruckProfile,
        max_routes: int = 3,
        via: Sequence[LatLng] = (),
    ) -> list[RoutePath]:
        self.calls.append(RouterCall(origin, destination, depart_at, truck, max_routes, tuple(via)))
        if not via:
            return self.primary[:max_routes]
        result = self.via_results.pop(0)
        if isinstance(result, Exception):
            raise result
        return [result]


@dataclass
class FakeForecaster:
    """Serves ``make(cell, start, hours)`` for every cell not listed in ``unavailable``."""

    make: Callable[[GridCell, datetime, int], HourlyForecast]
    unavailable: set[GridCell] = field(default_factory=set)
    calls: list[tuple[tuple[GridCell, ...], datetime, int]] = field(default_factory=list)

    def hourly(
        self, cells: Sequence[GridCell], start: datetime, hours: int
    ) -> dict[GridCell, HourlyForecast]:
        self.calls.append((tuple(cells), start, hours))
        return {c: self.make(c, start, hours) for c in cells if c not in self.unavailable}


def flat_forecast(
    start: datetime, hours: int, wind: float = 5.0, rain: float = 0.0, snow: float = 0.0
) -> HourlyForecast:
    return HourlyForecast(
        start=start,
        wind_mph=(wind,) * hours,
        gust_mph=(wind + 10,) * hours,
        rain_in=(rain,) * hours,
        snow_in=(snow,) * hours,
    )


@dataclass
class FakeGeocoder:
    places: list[Place]
    calls: list[tuple[str, int]] = field(default_factory=list)

    def search(self, query: str, limit: int = 5) -> list[Place]:
        self.calls.append((query, limit))
        return self.places[:limit]


@dataclass
class InMemoryForecastStore:
    rows: dict[str, tuple[datetime, HourlyForecast]] = field(default_factory=dict)

    def load(self, keys: Collection[str], fresh_since: datetime) -> dict[str, HourlyForecast]:
        return {
            k: forecast
            for k in keys
            if k in self.rows
            for fetched_at, forecast in [self.rows[k]]
            if fetched_at >= fresh_since
        }

    def save(self, forecasts: Mapping[str, HourlyForecast], fetched_at: datetime) -> None:
        for key, forecast in forecasts.items():
            self.rows[key] = (fetched_at, forecast)


@dataclass
class InMemoryGeocodeStore:
    rows: dict[str, tuple[datetime, list[Place]]] = field(default_factory=dict)

    def load(self, query_key: str, fresh_since: datetime) -> list[Place] | None:
        row = self.rows.get(query_key)
        return list(row[1]) if row and row[0] >= fresh_since else None

    def save(self, query_key: str, places: Sequence[Place], fetched_at: datetime) -> None:
        self.rows[query_key] = (fetched_at, list(places))


@dataclass
class InMemoryTripRepository:
    plans: dict[UUID, TripPlan] = field(default_factory=dict)
    heatmaps: dict[UUID, Heatmap] = field(default_factory=dict)

    def save(self, plan: TripPlan) -> None:
        self.plans[plan.id] = plan

    def get(self, trip_id: UUID) -> TripPlan | None:
        return self.plans.get(trip_id)

    def save_heatmap(self, trip_id: UUID, heatmap: Heatmap) -> None:
        self.heatmaps[trip_id] = heatmap

    def get_heatmap(self, trip_id: UUID) -> Heatmap | None:
        return self.heatmaps.get(trip_id)
