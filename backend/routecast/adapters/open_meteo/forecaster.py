"""Open-Meteo forecast adapter. Implements ``ports.WeatherForecaster``."""

from __future__ import annotations

import logging
from collections.abc import Callable, Sequence
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta

import httpx

from routecast.adapters.http import get_with_retries, json_body
from routecast.adapters.open_meteo.mappers import HOURLY_VARIABLES, parse_locations
from routecast.domain.forecast import HourlyForecast
from routecast.domain.geo import GridCell
from routecast.ports import ProviderError, ProviderUnavailableError

logger = logging.getLogger(__name__)

PROVIDER = "Open-Meteo"
# Open-Meteo rejects windows ending more than ~15 days out; stay safely inside.
DEFAULT_HORIZON = timedelta(days=14)
_HOUR = timedelta(hours=1)


class OpenMeteoForecaster:
    def __init__(
        self,
        client: httpx.Client,
        base_url: str = "https://api.open-meteo.com",
        batch_size: int = 50,
        max_workers: int = 4,
        horizon: timedelta = DEFAULT_HORIZON,
        clock: Callable[[], datetime] = lambda: datetime.now(UTC),
    ) -> None:
        self._client = client
        self._url = f"{base_url.rstrip('/')}/v1/forecast"
        self._batch_size = batch_size
        self._max_workers = max_workers
        self._horizon = horizon
        self._clock = clock

    def hourly(
        self, cells: Sequence[GridCell], start: datetime, hours: int
    ) -> dict[GridCell, HourlyForecast]:
        if start.tzinfo is None:
            raise ValueError("start must be timezone-aware")
        start = start.astimezone(UTC)
        latest = self._clock().astimezone(UTC).replace(minute=0, second=0, microsecond=0)
        end = min(start + (hours - 1) * _HOUR, latest + self._horizon)
        unique = list(dict.fromkeys(cells))
        if hours < 1 or end < start or not unique:
            return {}

        batches = [
            unique[i : i + self._batch_size] for i in range(0, len(unique), self._batch_size)
        ]
        results: dict[GridCell, HourlyForecast] = {}
        failures: list[ProviderError] = []
        with ThreadPoolExecutor(max_workers=min(self._max_workers, len(batches))) as pool:
            for batch, outcome in zip(
                batches, pool.map(lambda b: self._fetch(b, start, end), batches), strict=True
            ):
                if isinstance(outcome, ProviderError):
                    failures.append(outcome)
                    logger.warning("Open-Meteo batch of %d cells failed: %s", len(batch), outcome)
                else:
                    results.update(zip(batch, outcome, strict=True))

        if failures and not results:
            # Nothing at all came back: the trip can't be assessed, so say so.
            raise failures[0]
        return results

    def _fetch(
        self, batch: Sequence[GridCell], start: datetime, end: datetime
    ) -> list[HourlyForecast] | ProviderError:
        params = {
            "latitude": ",".join(f"{c.lat:.4f}" for c in batch),
            "longitude": ",".join(f"{c.lng:.4f}" for c in batch),
            "hourly": ",".join(HOURLY_VARIABLES),
            "wind_speed_unit": "mph",
            "precipitation_unit": "inch",
            "timezone": "GMT",
            "timeformat": "unixtime",
            "start_hour": start.strftime("%Y-%m-%dT%H:%M"),
            "end_hour": end.strftime("%Y-%m-%dT%H:%M"),
        }
        try:
            response = get_with_retries(self._client, self._url, params, provider=PROVIDER)
            if response.is_error:
                return ProviderError(
                    f"Open-Meteo rejected the request (HTTP {response.status_code})"
                )
            forecasts = parse_locations(json_body(response, PROVIDER))
        except ProviderError as exc:  # includes ProviderUnavailableError
            return exc
        if len(forecasts) != len(batch):
            return ProviderUnavailableError("Open-Meteo returned the wrong number of locations")
        return forecasts
