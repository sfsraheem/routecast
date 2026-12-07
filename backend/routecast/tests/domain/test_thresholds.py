import math

import pytest

from routecast.domain.risk.levels import Hazard, RiskLevel
from routecast.domain.risk.thresholds import (
    RAIN_IN_HR,
    SNOW_IN_HR,
    WIND_MPH,
    HazardScale,
    Threshold,
)

L, M, H, S, N = (
    RiskLevel.LOW,
    RiskLevel.MODERATE,
    RiskLevel.HIGH,
    RiskLevel.SEVERE,
    RiskLevel.NO_TRAVEL,
)


@pytest.mark.parametrize(
    ("mph", "expected"),
    [
        (0, L),
        (24.99, L),
        (25, M),
        (34, M),
        (34.99, M),  # "25-34" read as [25, 35): no gap between 34 and 35
        (35, H),
        (44.99, H),
        (45, S),
        (54.99, S),
        (55, N),
        (80, N),
    ],
)
def test_wind_bands(mph, expected):
    assert WIND_MPH.classify(mph) == expected


@pytest.mark.parametrize(
    ("in_hr", "expected"),
    [
        (0, L),
        (0.099, L),
        (0.10, M),
        (0.249, M),
        (0.25, H),  # overlapping boundary goes to the higher band
        (0.499, H),
        (0.50, S),
        (1.00, S),  # "over 1.00" -> exactly 1.00 is still Severe
        (1.001, N),
        (2.5, N),
    ],
)
def test_rain_bands(in_hr, expected):
    assert RAIN_IN_HR.classify(in_hr) == expected


@pytest.mark.parametrize(
    ("in_hr", "expected"),
    [
        (0, L),
        (0.49, L),
        (0.5, M),
        (0.99, M),
        (1.0, H),
        (1.99, H),
        (2.0, S),
        (3.0, S),  # "over 3.0" -> exactly 3.0 is still Severe
        (3.001, N),
    ],
)
def test_snow_bands(in_hr, expected):
    assert SNOW_IN_HR.classify(in_hr) == expected


def test_float_noise_does_not_drop_a_band():
    rain_plus_showers = 0.01 + 0.09  # == 0.09999999999999999
    assert rain_plus_showers < 0.10
    assert RAIN_IN_HR.classify(rain_plus_showers) == M


@pytest.mark.parametrize("bad", [-0.1, math.nan])
@pytest.mark.parametrize("scale", [WIND_MPH, RAIN_IN_HR, SNOW_IN_HR])
def test_rejects_negative_and_nan(scale, bad):
    with pytest.raises(ValueError, match="non-negative"):
        scale.classify(bad)


def test_scale_rejects_out_of_order_thresholds():
    with pytest.raises(ValueError, match="ascending"):
        HazardScale(
            hazard=Hazard.WIND,
            unit="mph",
            precision=1,
            thresholds=(Threshold(H, 35), Threshold(M, 25)),
        )
