import json
from datetime import UTC, datetime, timedelta
from typing import Any

import httpx
import pytest
import respx

from routecast.adapters.open_meteo.forecaster import OpenMeteoForecaster
from routecast.adapters.open_meteo.mappers import parse_location, parse_locations
from routecast.domain.geo import GridCell
from routecast.ports import ProviderError, ProviderUnavailableError

NOW = datetime(2026, 12, 7, 12, 30, tzinfo=UTC)
START = datetime(2026, 12, 8, 12, 0, tzinfo=UTC)
URL = "https://api.open-meteo.com/v1/forecast"


def location(
    start: datetime, hours: int, *, units: dict[str, str] | None = None, **series: Any
) -> dict[str, Any]:
    t0 = int(start.timestamp())
    hourly = {
        "time": [t0 + 3600 * i for i in range(hours)],
        "wind_speed_10m": [10.0] * hours,
        "wind_gusts_10m": [20.0] * hours,
        "rain": [0.0] * hours,
        "showers": [0.0] * hours,
        "snowfall": [0.0] * hours,
    }
    hourly.update(series)
    hourly_units = {
        "time": "unixtime",
        "wind_speed_10m": "mp/h",
        "wind_gusts_10m": "mp/h",
        "rain": "inch",
        "showers": "inch",
        "snowfall": "inch",
    }
    hourly_units.update(units or {})
    return {"hourly_units": hourly_units, "hourly": hourly}


def echo_open_meteo(request: httpx.Request) -> httpx.Response:
    """Fake Open-Meteo: one location per requested latitude, covering the requested window."""
    params = request.url.params
    lats = params["latitude"].split(",")
    start = datetime.strptime(params["start_hour"], "%Y-%m-%dT%H:%M").replace(tzinfo=UTC)
    end = datetime.strptime(params["end_hour"], "%Y-%m-%dT%H:%M").replace(tzinfo=UTC)
    hours = int((end - start) / timedelta(hours=1)) + 1
    body = [location(start, hours, wind_speed_10m=[float(lat)] * hours) for lat in lats]
    return httpx.Response(200, json=body[0] if len(body) == 1 else body)


def cells(n: int) -> list[GridCell]:
    return [GridCell(30 + i * 0.1, -95.0) for i in range(n)]


@pytest.fixture
def forecaster(http_client):
    return OpenMeteoForecaster(http_client, batch_size=50, clock=lambda: NOW)


# ---------------------------------------------------------------- mappers


def test_parses_recorded_multi_location_response(load_fixture):
    forecasts = parse_locations(load_fixture("open_meteo_two_locations.json"))
    assert len(forecasts) == 2
    for f in forecasts:
        assert f.start == START
        assert f.hours == 6
        assert all(isinstance(v, float) for v in f.wind_mph)


def test_rain_and_showers_are_combined():
    f = parse_location(location(START, 2, rain=[0.01, None], showers=[0.09, 0.2]))
    assert f.rain_in == (0.1, None)  # 0.01 + 0.09 rounded; missing rain stays unknown


@pytest.mark.parametrize(
    ("units", "series", "expected"),
    [
        ({"wind_speed_10m": "km/h"}, {"wind_speed_10m": [100.0]}, ("wind_mph", 62.1)),
        ({"wind_speed_10m": "m/s"}, {"wind_speed_10m": [10.0]}, ("wind_mph", 22.4)),
        ({"wind_speed_10m": "kn"}, {"wind_speed_10m": [10.0]}, ("wind_mph", 11.5)),
        ({"snowfall": "cm"}, {"snowfall": [2.54]}, ("snow_in", 1.0)),
        ({"rain": "mm", "showers": "mm"}, {"rain": [25.4], "showers": [0.0]}, ("rain_in", 1.0)),
    ],
)
def test_units_are_normalised_from_labels(units, series, expected):
    f = parse_location(location(START, 1, units=units, **series))
    field, value = expected
    assert getattr(f, field)[0] == pytest.approx(value)


@pytest.mark.parametrize(
    "bad",
    [
        location(START, 1, units={"snowfall": "furlongs"}),
        {**location(START, 2), "hourly": {**location(START, 2)["hourly"], "time": [0, 7200]}},
        location(START, 0),
        {"hourly": {}},
    ],
)
def test_malformed_payloads_are_provider_errors(bad):
    with pytest.raises(ProviderError, match="unexpected format"):
        parse_locations(bad)


# ---------------------------------------------------------------- forecaster


@respx.mock
def test_batches_requests_and_maps_results_back_to_cells(forecaster):
    route = respx.get(URL).mock(side_effect=echo_open_meteo)
    requested = cells(120)

    result = forecaster.hourly([*requested, requested[0]], START, hours=49)  # with a duplicate

    assert route.call_count == 3  # 50 + 50 + 20
    assert set(result) == set(requested)
    for cell, forecast in result.items():
        assert forecast.wind_mph[0] == pytest.approx(cell.lat)  # the right forecast per cell
        assert forecast.start == START
        assert forecast.hours == 49
    params = route.calls[0].request.url.params
    assert params["start_hour"] == "2026-12-08T12:00"
    assert params["end_hour"] == "2026-12-10T12:00"
    assert params["wind_speed_unit"] == "mph"
    assert params["precipitation_unit"] == "inch"


@respx.mock
def test_window_is_clamped_to_the_forecast_horizon(forecaster):
    route = respx.get(URL).mock(side_effect=echo_open_meteo)
    start = datetime(2026, 12, 20, 0, tzinfo=UTC)

    result = forecaster.hourly(cells(1), start, hours=200)

    assert route.calls.last.request.url.params["end_hour"] == "2026-12-21T12:00"  # now + 14 d
    assert next(iter(result.values())).hours == 37


@respx.mock
def test_window_entirely_beyond_horizon_makes_no_request(forecaster):
    route = respx.get(URL)
    assert forecaster.hourly(cells(3), datetime(2026, 12, 25, tzinfo=UTC), hours=5) == {}
    assert forecaster.hourly([], START, hours=5) == {}
    assert route.call_count == 0


@respx.mock
def test_partial_failure_returns_what_succeeded(forecaster, no_sleep):
    calls = {"n": 0}

    def flaky(request):
        calls["n"] += 1
        return httpx.Response(500) if calls["n"] == 1 else echo_open_meteo(request)

    respx.get(URL).mock(side_effect=flaky)
    small = OpenMeteoForecaster(forecaster._client, batch_size=2, max_workers=1, clock=lambda: NOW)
    result = small.hourly(cells(4), START, hours=3)
    # First batch fails once, is retried, and succeeds: nothing lost.
    assert len(result) == 4


@respx.mock
def test_batch_that_keeps_failing_is_omitted(http_client, no_sleep):
    def fail_first_batch(request):
        if request.url.params["latitude"].startswith("30.0000"):
            return httpx.Response(503)
        return echo_open_meteo(request)

    respx.get(URL).mock(side_effect=fail_first_batch)
    f = OpenMeteoForecaster(http_client, batch_size=2, clock=lambda: NOW)
    result = f.hourly(cells(4), START, hours=3)
    assert set(result) == set(cells(4)[2:])


@respx.mock
def test_total_outage_raises(forecaster, no_sleep):
    respx.get(URL).mock(return_value=httpx.Response(503))
    with pytest.raises(ProviderUnavailableError):
        forecaster.hourly(cells(3), START, hours=3)


@respx.mock
@pytest.mark.parametrize(
    "response",
    [
        httpx.Response(400, json={"error": True, "reason": "out of range"}),
        httpx.Response(200, json=[location(START, 3)]),  # 1 location for 3 cells
        httpx.Response(200, text=json.dumps({"hourly": {}})),
    ],
)
def test_bad_responses_raise_when_nothing_succeeds(forecaster, response):
    respx.get(URL).mock(return_value=response)
    with pytest.raises(ProviderError):
        forecaster.hourly(cells(3), START, hours=3)


def test_start_must_be_timezone_aware(forecaster):
    with pytest.raises(ValueError, match="timezone-aware"):
        forecaster.hourly(cells(1), datetime(2026, 12, 8, 12), hours=3)  # noqa: DTZ001
