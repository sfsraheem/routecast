"""TomTom Routing API adapter (truck mode). Implements ``ports.Router``."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from datetime import UTC, datetime

import httpx

from routecast.adapters.http import Scalar, get_with_retries, json_body
from routecast.adapters.tomtom.mappers import parse_routes
from routecast.domain.models import LatLng, RoutePath, TruckProfile
from routecast.ports import NoRouteFoundError, ProviderError

PROVIDER = "TomTom"
KG_PER_LB = 0.45359237


class TomTomRouter:
    def __init__(
        self,
        client: httpx.Client,
        api_key: str,
        base_url: str = "https://api.tomtom.com",
        clock: Callable[[], datetime] = lambda: datetime.now(UTC),
    ) -> None:
        if not api_key:
            raise ProviderError("TOMTOM_API_KEY is not configured")
        self._client = client
        self._api_key = api_key
        self._base_url = base_url.rstrip("/")
        self._clock = clock

    def routes(
        self,
        origin: LatLng,
        destination: LatLng,
        depart_at: datetime,
        truck: TruckProfile,
        max_routes: int = 3,
        via: Sequence[LatLng] = (),
    ) -> list[RoutePath]:
        locations = ":".join(f"{p.lat:.6f},{p.lng:.6f}" for p in (origin, *via, destination))
        url = f"{self._base_url}/routing/1/calculateRoute/{locations}/json"
        response = get_with_retries(
            self._client, url, self._params(depart_at, truck, max_routes), provider=PROVIDER
        )
        if response.is_error:
            raise _error_for(response)
        return parse_routes(json_body(response, PROVIDER))[:max_routes]

    def _params(
        self, depart_at: datetime, truck: TruckProfile, max_routes: int
    ) -> tuple[tuple[str, Scalar], ...]:
        # TomTom rejects departure times in the past; "now" covers that case.
        depart = (
            depart_at.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
            if depart_at > self._clock()
            else "now"
        )
        return (
            ("key", self._api_key),
            ("travelMode", "truck"),
            ("vehicleWeight", round(truck.gross_weight_lb * KG_PER_LB)),
            ("vehicleCommercial", str(truck.commercial).lower()),
            ("maxAlternatives", max(0, max_routes - 1)),
            ("departAt", depart),
            ("traffic", "true"),
            ("routeRepresentation", "polyline"),
            ("extendedRouteRepresentation", "distance"),
            ("extendedRouteRepresentation", "travelTime"),
            ("instructionsType", "coded"),  # road numbers for route summaries
        )


def _error_for(response: httpx.Response) -> ProviderError:
    try:
        detail = response.json().get("detailedError", {})
    except ValueError:
        detail = {}
    code = str(detail.get("code", ""))
    if "NO_ROUTE_FOUND" in code or "NO_ROUTE_FOUND" in str(detail.get("message", "")):
        return NoRouteFoundError("No truck route connects these locations")
    if response.status_code in (401, 403):
        return ProviderError("TomTom rejected the API key")
    return ProviderError(f"TomTom rejected the route request (HTTP {response.status_code})")
