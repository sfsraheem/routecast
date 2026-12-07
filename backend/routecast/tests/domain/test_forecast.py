from datetime import UTC, datetime, timedelta

import pytest

from routecast.domain.forecast import HourlyForecast
from routecast.domain.models import WeatherSample

START = datetime(2026, 12, 8, 12, 0, tzinfo=UTC)


def forecast(hours: int = 4, **overrides) -> HourlyForecast:
    # Hour i has wind 10*i, gust 10*i+5, rain 0.1*i, snow 0.2*i.
    series = {
        "wind_mph": [10.0 * i for i in range(hours)],
        "gust_mph": [10.0 * i + 5 for i in range(hours)],
        "rain_in": [round(0.1 * i, 3) for i in range(hours)],
        "snow_in": [round(0.2 * i, 3) for i in range(hours)],
    }
    series.update(overrides)
    return HourlyForecast(start=START, **series)


@pytest.mark.parametrize(
    ("minutes", "wind_hour", "precip_hour"),
    [
        (0, 0, 0),  # exactly on the hour
        (20, 0, 1),  # wind: nearest hour; precip: bucket ending 13:00 contains 12:20
        (30, 1, 1),  # half past rounds up for wind
        (59, 1, 1),
        (60, 1, 1),
        (61, 1, 2),
    ],
)
def test_reading_rules(minutes, wind_hour, precip_hour):
    sample = forecast().at(START + timedelta(minutes=minutes))
    assert sample == WeatherSample(
        wind_mph=10.0 * wind_hour,
        gust_mph=10.0 * wind_hour + 5,
        rain_in_hr=round(0.1 * precip_hour, 3),
        snow_in_hr=round(0.2 * precip_hour, 3),
    )


@pytest.mark.parametrize(
    "when",
    [
        START - timedelta(minutes=31),  # before the series
        START + timedelta(hours=3, minutes=1),  # precip bucket beyond the last hour
    ],
)
def test_outside_horizon_is_unknown(when):
    assert forecast().at(when) is None


def test_missing_values_are_unknown():
    f = forecast(rain_in=[0.0, None, 0.0, 0.0])
    assert f.at(START + timedelta(minutes=30)) is None
    assert f.at(START + timedelta(hours=2)) is not None


def test_end_and_hour_index():
    f = forecast(hours=49)
    assert f.hours == 49
    assert f.end == START + timedelta(hours=48)
    assert f.hour_index(START + timedelta(hours=7)) == 7
    with pytest.raises(ValueError, match="on the hour"):
        f.hour_index(START + timedelta(minutes=5))


@pytest.mark.parametrize(
    ("start", "message"),
    [
        (datetime(2026, 12, 8, 12, 0), "timezone-aware"),  # noqa: DTZ001
        (START + timedelta(minutes=5), "on the hour"),
    ],
)
def test_start_validation(start, message):
    with pytest.raises(ValueError, match=message):
        HourlyForecast(start=start, wind_mph=[1], gust_mph=[1], rain_in=[0], snow_in=[0])


def test_series_lengths_must_match():
    with pytest.raises(ValueError, match="same length"):
        HourlyForecast(start=START, wind_mph=[1, 2], gust_mph=[1], rain_in=[0], snow_in=[0])


def test_weather_sample_rejects_negative_values():
    with pytest.raises(ValueError, match="rain_in_hr"):
        WeatherSample(wind_mph=0, rain_in_hr=-0.1, snow_in_hr=0)
