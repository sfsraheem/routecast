import pytest

from routecast.domain.risk import Hazard, RiskClassifier, RiskLevel
from routecast.tests.factories import weather

L, M, H, S, N = (
    RiskLevel.LOW,
    RiskLevel.MODERATE,
    RiskLevel.HIGH,
    RiskLevel.SEVERE,
    RiskLevel.NO_TRAVEL,
)

classifier = RiskClassifier()


@pytest.mark.parametrize(
    ("wind", "load", "expected", "rule"),
    [
        # >= 55 mph: No Travel for any load
        (55, 0, N, None),  # already No Travel by threshold; rule doesn't "raise" it
        (55, 80_000, N, None),
        # 45-54 mph + > 30,000 lb -> No Travel
        (45, 30_000, S, None),  # exactly 30,000 is not "over"
        (45, 30_001, N, "wind_45_54_over_30k"),
        (54.99, 45_000, N, "wind_45_54_over_30k"),
        (44.99, 45_000, S, "wind_35_44_over_40k"),  # falls in the 35-44 rule instead
        # 35-44 mph + > 40,000 lb -> Severe
        (35, 40_000, H, None),  # exactly 40,000 is not "over"
        (35, 40_001, S, "wind_35_44_over_40k"),
        (44.99, 40_001, S, "wind_35_44_over_40k"),
        (34.99, 80_000, M, None),  # below every load-rule band
    ],
)
def test_load_rules_escalate_wind(wind, load, expected, rule):
    result = classifier.assess(weather(wind=wind), load_lb=load)
    assert result.wind == expected
    assert result.level == expected
    assert result.load_rule_id == rule


def test_overall_level_is_worst_hazard_and_lists_drivers():
    result = classifier.assess(weather(wind=30, rain=0.30, snow=0.2), load_lb=10_000)
    assert (result.wind, result.rain, result.snow) == (M, H, L)
    assert result.level == H
    assert result.drivers == (Hazard.RAIN,)


def test_ties_list_every_driver():
    result = classifier.assess(weather(wind=36, rain=0.30, snow=1.5), load_lb=10_000)
    assert result.level == H
    assert result.drivers == (Hazard.WIND, Hazard.RAIN, Hazard.SNOW)


def test_calm_weather_is_low_with_no_drivers():
    result = classifier.assess(weather(), load_lb=45_000)
    assert result.level == L
    assert result.drivers == ()


def test_load_rule_is_reported_even_when_another_hazard_dominates():
    result = classifier.assess(weather(wind=40, snow=3.5), load_lb=42_000)
    assert result.wind == S
    assert result.level == N
    assert result.drivers == (Hazard.SNOW,)
    assert result.load_rule_id == "wind_35_44_over_40k"


def test_load_rules_use_the_same_rounding_as_thresholds():
    # 44.999 rounds to 45.0 -> Severe by threshold, so the 45-54 rule must apply too.
    result = classifier.assess(weather(wind=44.999), load_lb=35_000)
    assert result.level == N
    assert result.load_rule_id == "wind_45_54_over_30k"


def test_negative_load_rejected():
    with pytest.raises(ValueError, match="load_lb"):
        classifier.assess(weather(), load_lb=-1)


def test_custom_rules_can_be_injected():
    strict = RiskClassifier(load_rules=())
    assert strict.assess(weather(wind=50), load_lb=79_000).level == S
