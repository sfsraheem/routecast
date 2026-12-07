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


def initial_bearing_deg(a: LatLng, b: LatLng) -> float:
    """Compass bearing from ``a`` towards ``b`` (0 = north, 90 = east)."""
    lat1, lat2 = math.radians(a.lat), math.radians(b.lat)
    dlng = math.radians(b.lng - a.lng)
    y = math.sin(dlng) * math.cos(lat2)
    x = math.cos(lat1) * math.sin(lat2) - math.sin(lat1) * math.cos(lat2) * math.cos(dlng)
    return math.degrees(math.atan2(y, x)) % 360


def destination_point(start: LatLng, bearing_deg: float, distance_mi: float) -> LatLng:
    """Point reached by travelling ``distance_mi`` from ``start`` on a great circle."""
    delta = distance_mi / EARTH_RADIUS_MI
    theta = math.radians(bearing_deg)
    lat1, lng1 = math.radians(start.lat), math.radians(start.lng)
    lat2 = math.asin(
        math.sin(lat1) * math.cos(delta) + math.cos(lat1) * math.sin(delta) * math.cos(theta)
    )
    lng2 = lng1 + math.atan2(
        math.sin(theta) * math.sin(delta) * math.cos(lat1),
        math.cos(delta) - math.sin(lat1) * math.sin(lat2),
    )
    return LatLng(math.degrees(lat2), (math.degrees(lng2) + 540) % 360 - 180)


def polyline_overlap(a: Sequence[LatLng], b: Sequence[LatLng], cell_deg: float = 0.01) -> float:
    """Share of the shorter polyline that runs through the same grid cells as the other.

    1.0 means one route lies entirely on the other; used to reject near-duplicate
    alternatives. Assumes dense polylines (vertices closer together than ``cell_deg``).
    """
    cells_a = {snap_to_grid(p, cell_deg) for p in a}
    cells_b = {snap_to_grid(p, cell_deg) for p in b}
    smaller = min(len(cells_a), len(cells_b))
    return len(cells_a & cells_b) / smaller if smaller else 0.0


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
