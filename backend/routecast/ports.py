"""Interfaces the application needs from the outside world (PLAN §4.2, §5.2).

Use cases depend on these Protocols only; concrete adapters (TomTom,
Open-Meteo, caches, test fakes) are wired in ``routecast.container``.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from datetime import datetime
from typing import Protocol
from uuid import UUID

from routecast.domain.forecast import HourlyForecast
from routecast.domain.geo import GridCell
from routecast.domain.models import LatLng, Place, RoutePath, TruckProfile
from routecast.domain.trip import Heatmap, TripPlan


class ProviderError(Exception):
    """A third-party service failed or returned something unusable."""


class ProviderUnavailableError(ProviderError):
    """The service is down, timing out, or rate-limiting us; retrying later may work."""


class NoRouteFoundError(ProviderError):
    """The router could not connect origin and destination."""


class Geocoder(Protocol):
    def search(self, query: str, limit: int = 5) -> list[Place]: ...


class Router(Protocol):
    def routes(
        self,
        origin: LatLng,
        destination: LatLng,
        depart_at: datetime,
        truck: TruckProfile,
        max_routes: int = 3,
        via: Sequence[LatLng] = (),
    ) -> list[RoutePath]:
        """Up to ``max_routes`` distinct routes, the provider's preferred one first.

        ``via`` forces the route through intermediate points (used to generate
        extra alternatives when the provider returns too few).
        Raises ``NoRouteFoundError`` when origin and destination cannot be connected.
        """
        ...


class WeatherForecaster(Protocol):
    def hourly(
        self, cells: Sequence[GridCell], start: datetime, hours: int
    ) -> Mapping[GridCell, HourlyForecast]:
        """Hourly forecasts beginning at ``start`` (UTC, on the hour).

        Cells the provider cannot serve are omitted from the result rather than
        raising, so one bad location never sinks a whole trip.
        """
        ...


class TripRepository(Protocol):
    """Stores trip plans and their (lazily built) heatmaps."""

    def save(self, plan: TripPlan) -> None: ...

    def get(self, trip_id: UUID) -> TripPlan | None: ...

    def save_heatmap(self, trip_id: UUID, heatmap: Heatmap) -> None: ...

    def get_heatmap(self, trip_id: UUID) -> Heatmap | None: ...
