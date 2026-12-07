"""Hourly forecast series and the rule for reading it at an ETA (PLAN §3.6)."""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from routecast.domain.models import WeatherSample

_HOUR = timedelta(hours=1)


def floor_to_hour(when: datetime) -> datetime:
    """The UTC hour containing ``when`` (forecasts are indexed by UTC hour)."""
    return when.astimezone(UTC).replace(minute=0, second=0, microsecond=0)


def hours_spanned(start: datetime, end: datetime) -> int:
    """Hourly values needed from ``start`` so that ``HourlyForecast.at(end)`` is answerable."""
    return max(0, math.ceil((end - start) / _HOUR)) + 1


@dataclass(frozen=True, slots=True)
class HourlyForecast:
    """Contiguous hourly forecast for one location.

    ``start`` is the UTC timestamp of index 0, on the hour. Wind values are
    instantaneous at each hour; rain and snow are totals for the hour *ending*
    at that timestamp (Open-Meteo semantics), i.e. an in/hr rate. ``None``
    marks a value the provider could not supply.
    """

    start: datetime
    wind_mph: Sequence[float | None]
    gust_mph: Sequence[float | None]
    rain_in: Sequence[float | None]
    snow_in: Sequence[float | None]

    def __post_init__(self) -> None:
        if self.start.tzinfo is None:
            raise ValueError("start must be timezone-aware")
        if self.start.minute or self.start.second or self.start.microsecond:
            raise ValueError("start must be on the hour")
        lengths = {len(self.wind_mph), len(self.gust_mph), len(self.rain_in), len(self.snow_in)}
        if len(lengths) != 1:
            raise ValueError("all hourly series must have the same length")

    @property
    def hours(self) -> int:
        return len(self.wind_mph)

    @property
    def end(self) -> datetime:
        """Timestamp of the last hourly value."""
        return self.start + (self.hours - 1) * _HOUR

    def at(self, when: datetime) -> WeatherSample | None:
        """Weather the truck meets at ``when``, or ``None`` if not forecast.

        Precipitation comes from the hour bucket that *contains* ``when``
        (ceil to the hour); wind from the *nearest* hour.
        """
        offset_h = (when - self.start) / _HOUR
        precip_i = math.ceil(offset_h)
        wind_i = math.floor(offset_h + 0.5)
        if min(precip_i, wind_i) < 0 or max(precip_i, wind_i) >= self.hours:
            return None

        wind = self.wind_mph[wind_i]
        rain = self.rain_in[precip_i]
        snow = self.snow_in[precip_i]
        if wind is None or rain is None or snow is None:
            return None
        return WeatherSample(
            wind_mph=wind,
            rain_in_hr=rain,
            snow_in_hr=snow,
            gust_mph=self.gust_mph[wind_i],
        )

    def hour_index(self, when: datetime) -> int:
        """Index of the hourly value at exactly ``when`` (must be on the grid)."""
        offset = when - self.start
        if offset % _HOUR:
            raise ValueError("when must be on the hour")
        return offset // _HOUR
