"""Turns a weather sample + load weight into a risk assessment (PLAN §3.2-3.4)."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

from routecast.domain.models import WeatherSample
from routecast.domain.risk.levels import Hazard, RiskLevel
from routecast.domain.risk.load_rules import DEFAULT_LOAD_RULES, LoadRule
from routecast.domain.risk.thresholds import RAIN_IN_HR, SNOW_IN_HR, WIND_MPH, HazardScale


@dataclass(frozen=True, slots=True)
class RiskAssessment:
    level: RiskLevel
    wind: RiskLevel  # after load rules
    rain: RiskLevel
    snow: RiskLevel
    # Hazards responsible for the overall level (empty when the level is LOW).
    drivers: tuple[Hazard, ...]
    # Set only when a load rule actually raised the wind level.
    load_rule_id: str | None = None


class RiskClassifier:
    """Classifies weather using threshold scales and load rules.

    Scales and rules are injected as data, so new hazards or rules can be added
    without changing this class.
    """

    def __init__(
        self,
        wind: HazardScale = WIND_MPH,
        rain: HazardScale = RAIN_IN_HR,
        snow: HazardScale = SNOW_IN_HR,
        load_rules: Sequence[LoadRule] = DEFAULT_LOAD_RULES,
    ) -> None:
        self._wind = wind
        self._rain = rain
        self._snow = snow
        self._load_rules = tuple(load_rules)

    def assess(self, sample: WeatherSample, load_lb: float) -> RiskAssessment:
        if load_lb < 0:
            raise ValueError("load_lb must be non-negative")

        wind, load_rule_id = self._wind_level(sample.wind_mph, load_lb)
        by_hazard = {
            Hazard.WIND: wind,
            Hazard.RAIN: self._rain.classify(sample.rain_in_hr),
            Hazard.SNOW: self._snow.classify(sample.snow_in_hr),
        }
        level = max(by_hazard.values())
        drivers = (
            tuple(h for h, lvl in by_hazard.items() if lvl == level)
            if level > RiskLevel.LOW
            else ()
        )
        return RiskAssessment(
            level=level,
            wind=by_hazard[Hazard.WIND],
            rain=by_hazard[Hazard.RAIN],
            snow=by_hazard[Hazard.SNOW],
            drivers=drivers,
            load_rule_id=load_rule_id,
        )

    def _wind_level(self, wind_mph: float, load_lb: float) -> tuple[RiskLevel, str | None]:
        level = self._wind.classify(wind_mph)
        wind_mph = round(wind_mph, self._wind.precision)
        rule_id: str | None = None
        for rule in self._load_rules:
            if rule.applies(wind_mph, load_lb) and rule.result > level:
                level, rule_id = rule.result, rule.rule_id
        return level, rule_id
