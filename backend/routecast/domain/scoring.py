"""Route-level risk metrics from assessed checkpoints (PLAN §3.7)."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

from routecast.domain.assessment import AssessedCheckpoint
from routecast.domain.risk import RiskLevel


@dataclass(frozen=True, slots=True)
class RouteMetrics:
    distance_mi: float
    duration_s: float
    no_travel_mi: float
    severe_mi: float  # Severe *or worse* (PLAN D9)
    high_mi: float
    unknown_mi: float
    avg_risk: float | None  # distance-weighted over known miles; None if nothing known
    max_level: RiskLevel | None


def score_route(
    checkpoints: Sequence[AssessedCheckpoint], distance_mi: float, duration_s: float
) -> RouteMetrics:
    no_travel = severe = high = unknown = known = weighted = 0.0
    max_level: RiskLevel | None = None

    for cp in checkpoints:
        miles = cp.checkpoint.covered_mi
        level = cp.level
        if level is None:
            unknown += miles
            continue
        known += miles
        weighted += level.score * miles
        max_level = level if max_level is None else max(max_level, level)
        if level >= RiskLevel.SEVERE:
            severe += miles
        if level == RiskLevel.NO_TRAVEL:
            no_travel += miles
        elif level == RiskLevel.HIGH:
            high += miles

    return RouteMetrics(
        distance_mi=distance_mi,
        duration_s=duration_s,
        no_travel_mi=no_travel,
        severe_mi=severe,
        high_mi=high,
        unknown_mi=unknown,
        avg_risk=weighted / known if known > 0 else None,
        max_level=max_level,
    )
