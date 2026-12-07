"""Places weather checkpoints along a route and computes the truck's ETA at each (PLAN §3.5)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from enum import IntEnum

from routecast.domain.geo import cumulative_miles, point_along, value_along
from routecast.domain.models import Checkpoint, RoutePath

_EPSILON_MI = 1e-6


class SampleInterval(IntEnum):
    """Supported checkpoint spacings, in miles."""

    TEN = 10
    TWENTY_FIVE = 25
    FIFTY = 50

    @classmethod
    def auto(cls, distance_mi: float) -> SampleInterval:
        """Default spacing for a trip: denser sampling for shorter trips."""
        if distance_mi <= 300:
            return cls.TEN
        if distance_mi <= 1000:
            return cls.TWENTY_FIVE
        return cls.FIFTY


def checkpoint_miles(total_mi: float, interval_mi: float) -> tuple[float, ...]:
    """Mile markers 0, N, 2N, ... plus the destination (never duplicated)."""
    if interval_mi <= 0:
        raise ValueError("interval_mi must be positive")
    count = int(total_mi / interval_mi + _EPSILON_MI) + 1
    marks = [i * interval_mi for i in range(count)]
    if total_mi - marks[-1] > _EPSILON_MI:
        marks.append(total_mi)
    else:
        marks[-1] = total_mi
    return tuple(marks)


def sample_checkpoints(
    route: RoutePath, interval_mi: float, departure: datetime
) -> tuple[Checkpoint, ...]:
    """Checkpoints every ``interval_mi`` miles, each with its ETA and covered stretch."""
    if departure.tzinfo is None or departure.utcoffset() is None:
        raise ValueError("departure must be timezone-aware")
    departure_utc = departure.astimezone(UTC)

    cum = cumulative_miles(route.points)
    total = cum[-1]
    marks = checkpoint_miles(total, interval_mi)
    last = len(marks) - 1

    checkpoints = []
    for i, mile in enumerate(marks):
        covers_from = 0.0 if i == 0 else (marks[i - 1] + mile) / 2
        covers_to = total if i == last else (mile + marks[i + 1]) / 2
        elapsed = value_along(cum, route.elapsed_s, mile)
        checkpoints.append(
            Checkpoint(
                index=i,
                mile=mile,
                position=point_along(route.points, cum, mile),
                eta=departure_utc + timedelta(seconds=elapsed),
                covers_from_mi=covers_from,
                covers_to_mi=covers_to,
            )
        )
    return tuple(checkpoints)
