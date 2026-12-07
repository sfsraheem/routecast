"""Ranks routes and explains the choice (PLAN §3.8).

Routes are ordered lexicographically by:
  0. any No-Travel miles (routes without them always win)   [PLAN D9]
  1. fewest Severe-or-worse miles
  2. fewest High miles
  3. lowest distance-weighted average risk
  4. shortest travel time
Values are rounded first so floating-point noise never decides a ranking; full
ties keep the provider's order (Python's sort is stable).
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass
from enum import IntEnum

from routecast.domain.formatting import format_duration, format_miles
from routecast.domain.scoring import RouteMetrics

RankingKey = tuple[bool, float, float, float, int]


class Criterion(IntEnum):
    """Position of each criterion in the ranking key."""

    NO_TRAVEL = 0
    SEVERE = 1
    HIGH = 2
    AVG_RISK = 3
    DURATION = 4


# Smallest time difference worth mentioning in an explanation.
_NOTABLE_DELAY_S = 60


@dataclass(frozen=True, slots=True)
class RouteCandidate:
    route_id: str
    label: str
    metrics: RouteMetrics


@dataclass(frozen=True, slots=True)
class RankedRoute:
    route_id: str
    label: str
    rank: int  # 1 = recommended
    metrics: RouteMetrics
    reason: str

    @property
    def recommended(self) -> bool:
        return self.rank == 1


@dataclass(frozen=True, slots=True)
class Recommendation:
    routes: tuple[RankedRoute, ...]  # best first
    warnings: tuple[str, ...]

    @property
    def recommended(self) -> RankedRoute:
        return self.routes[0]


def ranking_key(m: RouteMetrics) -> RankingKey:
    return (
        round(m.no_travel_mi, 1) > 0,
        round(m.severe_mi, 1),
        round(m.high_mi, 1),
        round(m.avg_risk, 2) if m.avg_risk is not None else math.inf,
        round(m.duration_s),
    )


def recommend(candidates: Sequence[RouteCandidate]) -> Recommendation:
    if not candidates:
        raise ValueError("At least one route is required")

    ordered = sorted(candidates, key=lambda c: ranking_key(c.metrics))
    best = ordered[0]
    ranked = [RankedRoute(best.route_id, best.label, 1, best.metrics, _why_best(ordered))]
    ranked += [
        RankedRoute(c.route_id, c.label, rank, c.metrics, _why_not(c, best))
        for rank, c in enumerate(ordered[1:], start=2)
    ]
    return Recommendation(routes=tuple(ranked), warnings=_warnings(ordered))


def _first_difference(a: RouteMetrics, b: RouteMetrics) -> Criterion | None:
    for i, (x, y) in enumerate(zip(ranking_key(a), ranking_key(b), strict=True)):
        if x != y:
            return Criterion(i)
    return None


def _why_best(ordered: Sequence[RouteCandidate]) -> str:
    best = ordered[0]
    if len(ordered) == 1:
        return "Only route available."

    runner = ordered[1]
    b, r = best.metrics, runner.metrics
    match _first_difference(b, r):
        case Criterion.NO_TRAVEL:
            reason = "Only route without No-Travel conditions"
        case Criterion.SEVERE:
            reason = (
                f"Fewest severe miles: {format_miles(b.severe_mi)} "
                f"vs {format_miles(r.severe_mi)} on {runner.label}"
            )
        case Criterion.HIGH:
            reason = (
                f"Same severe miles; fewest high-risk miles: {format_miles(b.high_mi)} "
                f"vs {format_miles(r.high_mi)} on {runner.label}"
            )
        case Criterion.AVG_RISK:
            reason = (
                f"Same severe and high miles; lowest average risk: "
                f"{_fmt_avg(b.avg_risk)} vs {_fmt_avg(r.avg_risk)} on {runner.label}"
            )
        case Criterion.DURATION:
            reason = (
                f"Same weather risk as {runner.label} and "
                f"{format_duration(r.duration_s - b.duration_s)} faster"
            )
        case _:
            return f"Tied with {runner.label} on weather risk and travel time."

    # Always account for the fastest route: a driver will ask "why not the quick one?"
    fastest = min(ordered, key=lambda c: c.metrics.duration_s)
    delay = b.duration_s - fastest.metrics.duration_s
    if delay < _NOTABLE_DELAY_S:
        if _first_difference(b, r) is not Criterion.DURATION:
            reason += "; also the fastest route"
    elif fastest is runner:
        reason += f"; {fastest.label} is {format_duration(delay)} faster"
    else:
        reason += (
            f"; {fastest.label} is {format_duration(delay)} faster but "
            f"{_drawback(fastest.metrics, b)}"
        )
    return reason + "."


def _drawback(route: RouteMetrics, best: RouteMetrics) -> str:
    """Why ``route`` ranks below ``best`` on weather, as a lowercase phrase."""
    match _first_difference(route, best):
        case Criterion.NO_TRAVEL:
            return f"crosses {format_miles(route.no_travel_mi)} of No-Travel conditions"
        case Criterion.SEVERE:
            return f"has {format_miles(route.severe_mi)} of severe weather"
        case Criterion.HIGH:
            return f"has {format_miles(route.high_mi)} of high-risk weather"
        case _:
            return (
                f"has higher average risk ({_fmt_avg(route.avg_risk)} vs {_fmt_avg(best.avg_risk)})"
            )


def _why_not(route: RouteCandidate, best: RouteCandidate) -> str:
    m, b = route.metrics, best.metrics
    match _first_difference(m, b):
        case Criterion.NO_TRAVEL:
            return f"Crosses {format_miles(m.no_travel_mi)} of No-Travel conditions."
        case Criterion.SEVERE:
            return (
                f"{format_miles(m.severe_mi)} of severe weather "
                f"vs {format_miles(b.severe_mi)} on {best.label}."
            )
        case Criterion.HIGH:
            return (
                f"{format_miles(m.high_mi)} of high-risk weather "
                f"vs {format_miles(b.high_mi)} on {best.label}."
            )
        case Criterion.AVG_RISK:
            return (
                f"Higher average risk: {_fmt_avg(m.avg_risk)} "
                f"vs {_fmt_avg(b.avg_risk)} on {best.label}."
            )
        case Criterion.DURATION:
            slower = format_duration(m.duration_s - b.duration_s)
            return f"Same weather risk as {best.label} but {slower} slower."
        case _:
            return f"Tied with {best.label}."


def _warnings(ordered: Sequence[RouteCandidate]) -> tuple[str, ...]:
    warnings: list[str] = []
    best = ordered[0].metrics
    if ranking_key(best)[Criterion.NO_TRAVEL]:
        warnings.append(
            "Every route crosses No-Travel conditions at this departure time. "
            "Consider delaying departure."
        )
    elif round(best.severe_mi, 1) > 0:
        warnings.append(
            f"The recommended route still has {format_miles(best.severe_mi)} of severe weather."
        )
    for c in ordered:
        if round(c.metrics.unknown_mi, 1) > 0:
            warnings.append(
                f"No forecast for {format_miles(c.metrics.unknown_mi)} of {c.label}; "
                "those miles are excluded from its risk score."
            )
    return tuple(warnings)


def _fmt_avg(value: float | None) -> str:
    return "n/a" if value is None else f"{value:.2f}"
