"""Joins checkpoints with forecasts and classifies each one."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass

from routecast.domain.forecast import HourlyForecast
from routecast.domain.geo import GridCell, snap_to_grid
from routecast.domain.models import Checkpoint, WeatherSample
from routecast.domain.risk import RiskAssessment, RiskClassifier, RiskLevel

DEFAULT_GRID_STEP_DEG = 0.1


@dataclass(frozen=True, slots=True)
class AssessedCheckpoint:
    checkpoint: Checkpoint
    weather: WeatherSample | None
    risk: RiskAssessment | None

    @property
    def level(self) -> RiskLevel | None:
        """``None`` means unknown (no forecast for this place/time)."""
        return self.risk.level if self.risk else None


def cell_for(checkpoint: Checkpoint, step_deg: float = DEFAULT_GRID_STEP_DEG) -> GridCell:
    return snap_to_grid(checkpoint.position, step_deg)


def assess_checkpoints(
    checkpoints: Sequence[Checkpoint],
    forecasts: Mapping[GridCell, HourlyForecast],
    classifier: RiskClassifier,
    load_lb: float,
    step_deg: float = DEFAULT_GRID_STEP_DEG,
) -> tuple[AssessedCheckpoint, ...]:
    assessed = []
    for cp in checkpoints:
        forecast = forecasts.get(cell_for(cp, step_deg))
        weather = forecast.at(cp.eta) if forecast else None
        risk = classifier.assess(weather, load_lb) if weather else None
        assessed.append(AssessedCheckpoint(cp, weather, risk))
    return tuple(assessed)
