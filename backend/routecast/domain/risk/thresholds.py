"""Weather thresholds expressed as data (PLAN §3.2).

Each scale lists the lower bound at which a level begins. A value gets the
highest level whose bound it meets, so the bands are contiguous and every value
falls into exactly one of them.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

from routecast.domain.risk.levels import Hazard, RiskLevel


@dataclass(frozen=True, slots=True)
class Threshold:
    level: RiskLevel
    min_value: float
    inclusive: bool = True  # False -> the level starts strictly *above* min_value

    def admits(self, value: float) -> bool:
        return value >= self.min_value if self.inclusive else value > self.min_value


@dataclass(frozen=True, slots=True)
class HazardScale:
    hazard: Hazard
    unit: str
    thresholds: tuple[Threshold, ...]
    # Values are rounded to this many decimals before comparison, so that float
    # noise such as 0.07 + 0.03 == 0.09999999999999999 cannot drop a band.
    precision: int

    def __post_init__(self) -> None:
        levels = [t.level for t in self.thresholds]
        bounds = [t.min_value for t in self.thresholds]
        if levels != sorted(levels) or bounds != sorted(bounds):
            raise ValueError(f"{self.hazard} thresholds must be in ascending order")

    def classify(self, value: float) -> RiskLevel:
        if math.isnan(value) or value < 0:
            raise ValueError(f"{self.hazard} value must be a non-negative number, got {value}")
        value = round(value, self.precision)
        level = RiskLevel.LOW
        for threshold in self.thresholds:
            if threshold.admits(value):
                level = threshold.level
        return level


WIND_MPH = HazardScale(
    hazard=Hazard.WIND,
    unit="mph",
    precision=2,
    thresholds=(
        Threshold(RiskLevel.MODERATE, 25),  # 25-34 mph  -> [25, 35)
        Threshold(RiskLevel.HIGH, 35),  # 35-44 mph  -> [35, 45)
        Threshold(RiskLevel.SEVERE, 45),  # 45-54 mph  -> [45, 55)
        Threshold(RiskLevel.NO_TRAVEL, 55),  # 55 mph or more
    ),
)

RAIN_IN_HR = HazardScale(
    hazard=Hazard.RAIN,
    unit="in/hr",
    precision=3,
    thresholds=(
        Threshold(RiskLevel.MODERATE, 0.10),
        Threshold(RiskLevel.HIGH, 0.25),
        Threshold(RiskLevel.SEVERE, 0.50),
        Threshold(RiskLevel.NO_TRAVEL, 1.00, inclusive=False),  # "over 1.00"
    ),
)

SNOW_IN_HR = HazardScale(
    hazard=Hazard.SNOW,
    unit="in/hr",
    precision=3,
    thresholds=(
        Threshold(RiskLevel.MODERATE, 0.5),
        Threshold(RiskLevel.HIGH, 1.0),
        Threshold(RiskLevel.SEVERE, 2.0),
        Threshold(RiskLevel.NO_TRAVEL, 3.0, inclusive=False),  # "over 3.0"
    ),
)
