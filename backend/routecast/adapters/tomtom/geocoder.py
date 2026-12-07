"""TomTom Search API adapter. Implements ``ports.Geocoder``."""

from __future__ import annotations

from collections.abc import Sequence
from urllib.parse import quote

import httpx

from routecast.adapters.http import Scalar, get_with_retries, json_body
from routecast.adapters.tomtom.mappers import parse_places
from routecast.domain.models import Place
from routecast.ports import ProviderError

PROVIDER = "TomTom"
MIN_QUERY_LENGTH = 2


class TomTomGeocoder:
    def __init__(
        self,
        client: httpx.Client,
        api_key: str,
        base_url: str = "https://api.tomtom.com",
        countries: Sequence[str] = ("US", "CA"),
    ) -> None:
        if not api_key:
            raise ProviderError("TOMTOM_API_KEY is not configured")
        self._client = client
        self._api_key = api_key
        self._base_url = base_url.rstrip("/")
        self._countries = ",".join(countries)

    def search(self, query: str, limit: int = 5) -> list[Place]:
        query = " ".join(query.split())
        if len(query) < MIN_QUERY_LENGTH:
            return []
        url = f"{self._base_url}/search/2/search/{quote(query, safe='')}.json"
        params: dict[str, Scalar] = {
            "key": self._api_key,
            "typeahead": "true",
            "limit": limit,
            "countrySet": self._countries,
        }
        response = get_with_retries(self._client, url, params, provider=PROVIDER)
        if response.is_error:
            if response.status_code in (401, 403):
                raise ProviderError("TomTom rejected the API key")
            raise ProviderError(f"TomTom rejected the search (HTTP {response.status_code})")
        return parse_places(json_body(response, PROVIDER))
