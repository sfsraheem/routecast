"""Grid of points covering the trip corridor, for the weather heatmap (PLAN §5.4).

For each route we walk along it every S miles and drop points across it, out to
``buffer_mi`` on both sides, perpendicular to the direction of travel. Points are
snapped to an S-degree grid so overlapping routes share them. S grows until the
lattice fits within ``max_points`` (which bounds weather API usage).
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass

from routecast.domain.geo import (
    GridCell,
    cumulative_miles,
    destination_point,
    initial_bearing_deg,
    point_along,
    snap_to_grid,
)
from routecast.domain.models import LatLng

MILES_PER_DEG_LAT = 69.0
DEFAULT_SPACINGS_DEG = (0.1, 0.15, 0.2, 0.25, 0.3, 0.35, 0.4, 0.45, 0.5, 0.75, 1.0)


@dataclass(frozen=True, slots=True)
class Corridor:
    spacing_deg: float
    cells: tuple[GridCell, ...]


def corridor_lattice(
    routes: Sequence[Sequence[LatLng]],
    buffer_mi: float,
    max_points: int,
    spacings_deg: Sequence[float] = DEFAULT_SPACINGS_DEG,
) -> Corridor:
    if not spacings_deg:
        raise ValueError("At least one spacing is required")
    cells: set[GridCell] = set()
    for spacing in spacings_deg:
        cells = _lattice(routes, buffer_mi, spacing)
        if len(cells) <= max_points:
            break
    return Corridor(spacing, tuple(sorted(cells, key=lambda c: (c.lat, c.lng))))


def _lattice(
    routes: Sequence[Sequence[LatLng]], buffer_mi: float, spacing_deg: float
) -> set[GridCell]:
    step_mi = spacing_deg * MILES_PER_DEG_LAT
    reach = math.ceil(buffer_mi / step_mi)
    cells: set[GridCell] = set()
    for points in routes:
        if len(points) < 2:
            continue
        cum = cumulative_miles(points)
        total = cum[-1]
        stations = math.floor(total / step_mi) + 1
        for s in range(stations + 1):
            here = point_along(points, cum, min(s * step_mi, total))
            ahead = point_along(points, cum, min(s * step_mi + step_mi / 2, total))
            behind = point_along(points, cum, max(s * step_mi - step_mi / 2, 0))
            heading = initial_bearing_deg(behind, ahead) if behind != ahead else 0.0
            cells.add(snap_to_grid(here, spacing_deg))
            for k in range(1, reach + 1):
                for side in (90.0, -90.0):
                    offset = destination_point(here, (heading + side) % 360, k * step_mi)
                    cells.add(snap_to_grid(offset, spacing_deg))
    return cells
