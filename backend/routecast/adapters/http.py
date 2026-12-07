"""Shared HTTP plumbing for provider adapters: retries with backoff, error mapping.

Error messages never include request URLs, because provider API keys travel in
the query string.
"""

from __future__ import annotations

import random
import time
from collections.abc import Mapping
from typing import Any

import httpx

from routecast.ports import ProviderUnavailableError

Scalar = str | int | float | bool
# A tuple of pairs allows repeated keys (TomTom's extendedRouteRepresentation).
QueryParams = Mapping[str, Scalar] | tuple[tuple[str, Scalar], ...]

_RETRYABLE_STATUS = frozenset({429, 500, 502, 503, 504})


def get_with_retries(
    client: httpx.Client,
    url: str,
    params: QueryParams,
    *,
    provider: str,
    retries: int = 2,
    backoff_s: float = 0.5,
) -> httpx.Response:
    """GET with jittered exponential backoff on timeouts, 429 and 5xx.

    Returns the response for any non-retryable status (including 4xx) so the
    caller can interpret provider-specific errors. Raises
    ``ProviderUnavailableError`` once retries are exhausted.
    """
    failure = f"{provider} is unavailable"
    for attempt in range(retries + 1):
        try:
            response = client.get(url, params=params)
        except httpx.TimeoutException:
            failure = f"{provider} timed out"
        except httpx.TransportError:
            failure = f"Could not reach {provider}"
        else:
            if response.status_code not in _RETRYABLE_STATUS:
                return response
            failure = f"{provider} is unavailable (HTTP {response.status_code})"
        if attempt < retries:
            time.sleep(backoff_s * 2**attempt * random.uniform(0.8, 1.2))
    raise ProviderUnavailableError(failure)


def json_body(response: httpx.Response, provider: str) -> Any:
    try:
        return response.json()
    except ValueError as exc:
        raise ProviderUnavailableError(f"{provider} returned an unreadable response") from exc
