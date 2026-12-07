from datetime import timedelta

import pytest

from routecast.domain.assessment import assess_checkpoints, cell_for
from routecast.domain.forecast import HourlyForecast
from routecast.domain.risk import RiskClassifier, RiskLevel
from routecast.domain.sampling import sample_checkpoints
from routecast.domain.scoring import score_route
from routecast.tests.factories import DEPARTURE, assessed, straight_route

L, M, H, S, N = (
    RiskLevel.LOW,
    RiskLevel.MODERATE,
    RiskLevel.HIGH,
    RiskLevel.SEVERE,
    RiskLevel.NO_TRAVEL,
)


def flat_forecast(wind: float, hours: int = 6) -> HourlyForecast:
    return HourlyForecast(
        start=DEPARTURE,
        wind_mph=[wind] * hours,
        gust_mph=[wind + 10] * hours,
        rain_in=[0.0] * hours,
        snow_in=[0.0] * hours,
    )


def test_assess_checkpoints_joins_forecasts_by_grid_cell():
    route = straight_route(30, mph=60)
    cps = sample_checkpoints(route, 10, DEPARTURE)  # 0, 10, 20, 30 mi
    windy = flat_forecast(wind=50)
    forecasts = {cell_for(cps[0]): windy, cell_for(cps[1]): windy}  # others missing

    result = assess_checkpoints(cps, forecasts, RiskClassifier(), load_lb=35_000)

    assert [r.level for r in result[:2]] == [N, N]  # 50 mph + 35k lb -> No Travel
    assert result[0].risk is not None
    assert result[0].risk.load_rule_id == "wind_45_54_over_30k"
    assert result[0].weather is not None
    assert result[0].weather.gust_mph == 60
    assert result[2].level is None
    assert result[2].weather is None


def test_assess_checkpoint_beyond_forecast_horizon_is_unknown():
    route = straight_route(600, mph=60)  # 10 h trip, forecast covers 6 h
    cps = sample_checkpoints(route, 50, DEPARTURE)
    forecasts = {cell_for(cp): flat_forecast(wind=5) for cp in cps}
    result = assess_checkpoints(cps, forecasts, RiskClassifier(), load_lb=0)
    known = [r for r in result if r.level is not None]
    assert all(r.checkpoint.eta <= DEPARTURE + timedelta(hours=5) for r in known)
    assert result[-1].level is None


def test_score_route_attributes_miles_by_coverage():
    cps = [
        assessed(L, (0, 50)),
        assessed(H, (50, 100)),
        assessed(S, (100, 130)),
        assessed(N, (130, 150)),
        assessed(None, (150, 200)),
    ]
    m = score_route(cps, distance_mi=200, duration_s=4 * 3600)

    assert m.no_travel_mi == pytest.approx(20)
    assert m.severe_mi == pytest.approx(50)  # Severe *or worse*
    assert m.high_mi == pytest.approx(50)
    assert m.unknown_mi == pytest.approx(50)
    # (0*50 + 2*50 + 3*30 + 4*20) / 150 known miles
    assert m.avg_risk == pytest.approx(270 / 150)
    assert m.max_level == N
    assert (m.distance_mi, m.duration_s) == (200, 4 * 3600)


def test_score_route_with_nothing_known():
    m = score_route([assessed(None, (0, 10))], distance_mi=10, duration_s=600)
    assert m.avg_risk is None
    assert m.max_level is None
    assert m.unknown_mi == 10
