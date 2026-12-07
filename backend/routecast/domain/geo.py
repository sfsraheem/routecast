"""Small, dependency-free geometry helpers for walking along a route polyline."""

from __future__ import annotations

import math
from bisect import bisect_right
from collections.abc import Sequence
from dataclasses import dataclass
from itertools import pairwise

from routecast.domain.models import LatLng

EARTH_RADIUS_MI = 3958.7613


def haversine_mi(a: LatLng, b: LatLng) -> float:
    """Great-circle distance in miles."""
    lat1, lng1, lat2, lng2 = map(math.radians, (a.lat, a.lng, b.lat, b.lng))
    h = (
        math.sin((lat2 - lat1) / 2) ** 2
        + math.cos(lat1) * math.cos(lat2) * math.sin((lng2 - lng1) / 2) ** 2
    )
    return 2 * EARTH_RADIUS_MI * math.asin(min(1.0, math.sqrt(h)))


def cumulative_miles(points: Sequence[LatLng]) -> tuple[float, ...]:
    """Distance from the first point to each point, following the polyline."""
    total = 0.0
    out = [0.0]
    for a, b in pairwise(points):
        total += haversine_mi(a, b)
        out.append(total)
    return tuple(out)


def _locate(cum: Sequence[float], distance: float) -> tuple[int, float]:
    """Return (segment index, fraction along it) for a distance along the line."""
    if distance <= cum[0]:
        return 0, 0.0
    if distance >= cum[-1]:
        return len(cum) - 2, 1.0
    i = bisect_right(cum, distance) - 1
    span = cum[i + 1] - cum[i]
    return i, (distance - cum[i]) / span if span > 0 else 0.0


def point_along(points: Sequence[LatLng], cum: Sequence[float], distance: float) -> LatLng:
    """Interpolated position ``distance`` miles along the polyline (clamped to its ends).

    Linear interpolation in lat/lng is accurate here because provider polylines
    have short segments.
    """
    i, f = _locate(cum, distance)
    a, b = points[i], points[i + 1]
    return LatLng(a.lat + (b.lat - a.lat) * f, a.lng + (b.lng - a.lng) * f)


def value_along(cum: Sequence[float], values: Sequence[float], distance: float) -> float:
    """Linearly interpolate a per-vertex value (e.g. elapsed seconds) at a distance."""
    i, f = _locate(cum, distance)
    return values[i] + (values[i + 1] - values[i]) * f


@dataclass(frozen=True, slots=True)
class GridCell:
    """A point snapped to a regular lat/lng grid.

    Snapping lets nearby checkpoints (often on overlapping routes) share one
    forecast lookup and one cache entry.
    """

    lat: float
    lng: float

    @property
    def key(self) -> str:
        return f"{self.lat:.2f},{self.lng:.2f}"

    def as_latlng(self) -> LatLng:
        return LatLng(self.lat, self.lng)


def snap_to_grid(point: LatLng, step_deg: float = 0.1) -> GridCell:
    if step_deg <= 0:
        raise ValueError("step_deg must be positive")
    lat = round(round(point.lat / step_deg) * step_deg, 4)
    lng = round(round(point.lng / step_deg) * step_deg, 4)
    return GridCell(lat, lng)
