"""Douglas-Peucker simplification of a route for display and storage.

Sampling always runs on the provider's full-resolution geometry; the simplified
path only has to look right on a map and keep accurate ETAs at its vertices.
"""

from __future__ import annotations

import math

from routecast.domain.geo import EARTH_RADIUS_MI
from routecast.domain.models import LatLng, RoutePath

_MI_PER_DEG = EARTH_RADIUS_MI * math.pi / 180


def simplify_route(route: RoutePath, tolerance_mi: float) -> RoutePath:
    """Drop vertices closer than ``tolerance_mi`` to the simplified line.

    Kept vertices retain their original ``elapsed_s``, so ETAs stay exact there.
    """
    points = route.points
    if tolerance_mi <= 0 or len(points) <= 2:
        return route

    keep = [False] * len(points)
    keep[0] = keep[-1] = True
    stack = [(0, len(points) - 1)]
    while stack:  # iterative, so long routes cannot hit the recursion limit
        first, last = stack.pop()
        index, distance = _farthest(points, first, last)
        if distance > tolerance_mi:
            keep[index] = True
            stack.extend(((first, index), (index, last)))

    kept = [i for i, k in enumerate(keep) if k]
    return RoutePath(
        points=tuple(points[i] for i in kept),
        elapsed_s=tuple(route.elapsed_s[i] for i in kept),
        summary=route.summary,
    )


def _farthest(points: tuple[LatLng, ...], first: int, last: int) -> tuple[int, float]:
    """Vertex between ``first`` and ``last`` farthest from the chord joining them."""
    a, b = points[first], points[last]
    cos_lat = math.cos(math.radians((a.lat + b.lat) / 2))

    def xy(p: LatLng) -> tuple[float, float]:  # local equirectangular miles
        return ((p.lng - a.lng) * _MI_PER_DEG * cos_lat, (p.lat - a.lat) * _MI_PER_DEG)

    bx, by = xy(b)
    length_sq = bx * bx + by * by
    best_index, best_distance = first, 0.0
    for i in range(first + 1, last):
        px, py = xy(points[i])
        if length_sq == 0:
            distance = math.hypot(px, py)
        else:
            t = max(0.0, min(1.0, (px * bx + py * by) / length_sq))
            distance = math.hypot(px - t * bx, py - t * by)
        if distance > best_distance:
            best_index, best_distance = i, distance
    return best_index, best_distance
