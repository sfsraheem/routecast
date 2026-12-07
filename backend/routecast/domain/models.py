"""Immutable value objects shared across the domain.

Units are imperial throughout (miles, mph, inches/hour, pounds); conversion from
provider units happens in the adapters, never here.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import datetime
from itertools import pairwise


@dataclass(frozen=True, slots=True)
class LatLng:
    lat: float
    lng: float

    def __post_init__(self) -> None:
        if not (-90.0 <= self.lat <= 90.0) or not (-180.0 <= self.lng <= 180.0):
            raise ValueError(f"Coordinates out of range: ({self.lat}, {self.lng})")


@dataclass(frozen=True, slots=True)
class Place:
    """A geocoded location the user can pick."""

    label: str
    position: LatLng


@dataclass(frozen=True, slots=True)
class TruckProfile:
    """What the routing provider needs to know about the truck."""

    gross_weight_lb: int
    commercial: bool = True


@dataclass(frozen=True, slots=True)
class RoutePath:
    """A drivable route from a routing provider.

    ``elapsed_s[i]`` is the travel time in seconds from the origin to ``points[i]``,
    which is what lets us compute an ETA anywhere along the route.
    """

    points: tuple[LatLng, ...]
    elapsed_s: tuple[float, ...]
    summary: str = ""

    def __post_init__(self) -> None:
        if len(self.points) < 2:
            raise ValueError("A route needs at least two points")
        if len(self.points) != len(self.elapsed_s):
            raise ValueError("points and elapsed_s must have the same length")
        if self.elapsed_s[0] != 0:
            raise ValueError("elapsed_s must start at 0")
        if any(b < a for a, b in pairwise(self.elapsed_s)):
            raise ValueError("elapsed_s must be non-decreasing")

    @property
    def duration_s(self) -> float:
        return self.elapsed_s[-1]


@dataclass(frozen=True, slots=True)
class Checkpoint:
    """A point where weather is sampled, with the truck's ETA there.

    Each checkpoint "owns" the stretch of road between the midpoints to its
    neighbours (``covers_from_mi`` .. ``covers_to_mi``); see PLAN §3.7.
    """

    index: int
    mile: float
    position: LatLng
    eta: datetime
    covers_from_mi: float
    covers_to_mi: float

    @property
    def covered_mi(self) -> float:
        return self.covers_to_mi - self.covers_from_mi


@dataclass(frozen=True, slots=True)
class WeatherSample:
    """Weather the truck is expected to meet at one place and time."""

    wind_mph: float
    rain_in_hr: float
    snow_in_hr: float
    gust_mph: float | None = None

    def __post_init__(self) -> None:
        for name in ("wind_mph", "rain_in_hr", "snow_in_hr"):
            value = getattr(self, name)
            if math.isnan(value) or value < 0:
                raise ValueError(f"{name} must be a non-negative number, got {value}")
