"""Pure translation from Open-Meteo JSON to ``HourlyForecast`` (no I/O)."""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from datetime import UTC, datetime
from itertools import pairwise
from typing import Any

from routecast.domain.forecast import HourlyForecast
from routecast.ports import ProviderError

Json = Mapping[str, Any]

HOURLY_VARIABLES = ("wind_speed_10m", "wind_gusts_10m", "rain", "showers", "snowfall")

# Converters to the domain's units (mph, inches). Open-Meteo labels units in
# `hourly_units`; we read the labels instead of trusting request parameters.
_TO_MPH: dict[str, Callable[[float], float]] = {
    "mp/h": lambda v: v,
    "mph": lambda v: v,
    "km/h": lambda v: v * 0.621371,
    "m/s": lambda v: v * 2.236936,
    "kn": lambda v: v * 1.150779,
}
_TO_INCHES: dict[str, Callable[[float], float]] = {
    "inch": lambda v: v,
    "mm": lambda v: v / 25.4,
    "cm": lambda v: v / 2.54,
}


def parse_locations(payload: Json | Sequence[Json]) -> list[HourlyForecast]:
    """Open-Meteo returns an object for one location and a list for several."""
    items = [payload] if isinstance(payload, Mapping) else list(payload)
    try:
        return [parse_location(item) for item in items]
    except (KeyError, TypeError, ValueError) as exc:
        raise ProviderError("Open-Meteo returned a forecast in an unexpected format") from exc


def parse_location(item: Json) -> HourlyForecast:
    units, hourly = item["hourly_units"], item["hourly"]
    times = hourly["time"]
    if not times:
        raise ValueError("empty forecast")
    if any(b - a != 3600 for a, b in pairwise(times)):
        raise ValueError("forecast hours are not contiguous")

    wind = _series(hourly["wind_speed_10m"], _TO_MPH, units["wind_speed_10m"], digits=1)
    gust = _series(hourly["wind_gusts_10m"], _TO_MPH, units["wind_gusts_10m"], digits=1)
    rain = _series(hourly["rain"], _TO_INCHES, units["rain"], digits=3)
    showers = _series(hourly["showers"], _TO_INCHES, units["showers"], digits=3)
    snow = _series(hourly["snowfall"], _TO_INCHES, units["snowfall"], digits=3)
    liquid = [
        None if r is None or s is None else round(r + s, 3)
        for r, s in zip(rain, showers, strict=True)
    ]
    return HourlyForecast(
        start=datetime.fromtimestamp(times[0], UTC),
        wind_mph=wind,
        gust_mph=gust,
        rain_in=tuple(liquid),
        snow_in=snow,
    )


def _series(
    values: Sequence[float | None],
    converters: Mapping[str, Callable[[float], float]],
    unit: str,
    digits: int,
) -> tuple[float | None, ...]:
    convert = converters.get(unit)
    if convert is None:
        raise ValueError(f"unsupported unit {unit!r}")
    return tuple(None if v is None else round(max(0.0, convert(v)), digits) for v in values)
