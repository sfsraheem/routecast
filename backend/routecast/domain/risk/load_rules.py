"""Load-weight rules that escalate the wind level (PLAN §3.3)."""

from __future__ import annotations

from dataclasses import dataclass

from routecast.domain.risk.levels import RiskLevel


@dataclass(frozen=True, slots=True)
class LoadRule:
    rule_id: str
    description: str
    wind_min_mph: float  # inclusive
    wind_max_mph: float | None  # exclusive; None = no upper bound
    load_over_lb: float | None  # strictly greater than; None = any load
    result: RiskLevel

    def applies(self, wind_mph: float, load_lb: float) -> bool:
        in_wind_band = wind_mph >= self.wind_min_mph and (
            self.wind_max_mph is None or wind_mph < self.wind_max_mph
        )
        heavy_enough = self.load_over_lb is None or load_lb > self.load_over_lb
        return in_wind_band and heavy_enough


DEFAULT_LOAD_RULES: tuple[LoadRule, ...] = (
    LoadRule(
        rule_id="wind_55_any_load",
        description="Wind 55 mph or more: No Travel for any load",
        wind_min_mph=55,
        wind_max_mph=None,
        load_over_lb=None,
        result=RiskLevel.NO_TRAVEL,
    ),
    LoadRule(
        rule_id="wind_45_54_over_30k",
        description="Wind 45-54 mph with load over 30,000 lb: No Travel",
        wind_min_mph=45,
        wind_max_mph=55,
        load_over_lb=30_000,
        result=RiskLevel.NO_TRAVEL,
    ),
    LoadRule(
        rule_id="wind_35_44_over_40k",
        description="Wind 35-44 mph with load over 40,000 lb: Severe",
        wind_min_mph=35,
        wind_max_mph=45,
        load_over_lb=40_000,
        result=RiskLevel.SEVERE,
    ),
)

LOAD_RULES_BY_ID: dict[str, LoadRule] = {rule.rule_id: rule for rule in DEFAULT_LOAD_RULES}
