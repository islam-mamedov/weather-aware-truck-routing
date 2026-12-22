from datetime import UTC, datetime, timedelta, timezone

import pytest

from planner.domain.forecast import HourlyForecast, hour_ending, hour_starting
from planner.domain.risk import Weather

MOUNTAIN_TIME = timezone(timedelta(hours=-7))


def at(hour: int, minute: int = 0, second: int = 0) -> datetime:
    return datetime(2026, 12, 23, hour, minute, second, tzinfo=UTC)


def gust(mph: float) -> Weather:
    return Weather(wind_gust_mph=mph, rain_in_per_hr=0, snow_in_per_hr=0)


# Entries labelled 13:00, 14:00 and 15:00.
FORECAST = HourlyForecast(at(13), (gust(10), gust(20), gust(30)))


@pytest.mark.parametrize(
    ("moment", "start", "end"),
    [
        (at(13, 36), at(13), at(14)),
        (at(13, 0, 1), at(13), at(14)),
        (at(13, 59, 59), at(13), at(14)),
        (at(13), at(13), at(13)),  # exactly on the hour
    ],
)
def test_the_hour_around_a_moment(moment: datetime, start: datetime, end: datetime) -> None:
    assert hour_starting(moment) == start
    assert hour_ending(moment) == end


def test_hours_are_worked_out_in_utc() -> None:
    evening_in_denver = datetime(2026, 12, 22, 23, 36, tzinfo=MOUNTAIN_TIME)

    assert hour_starting(evening_in_denver) == at(6)
    assert hour_ending(evening_in_denver) == at(7)
    assert hour_ending(evening_in_denver).tzinfo is UTC


@pytest.mark.parametrize("function", [hour_starting, hour_ending])
def test_a_time_without_a_time_zone_is_rejected(function) -> None:
    with pytest.raises(ValueError, match="time zone"):
        function(datetime(2026, 12, 23, 13, 36))


@pytest.mark.parametrize(
    ("arrival", "gust_mph"),
    [
        (at(13, 36), 20),  # inside 13:00-14:00, which is the entry labelled 14:00
        (at(13, 0, 1), 20),
        (at(14), 20),  # exactly on a label belongs to the hour that just ended
        (at(14, 0, 1), 30),
        (at(15), 30),
        (at(13), 10),
        (at(12, 30), 10),  # inside 12:00-13:00, the first entry
        (at(12, 0, 1), 10),
    ],
)
def test_an_arrival_uses_the_hour_that_contains_it(arrival: datetime, gust_mph: float) -> None:
    weather = FORECAST.at(arrival)
    assert weather is not None
    assert weather.wind_gust_mph == gust_mph


@pytest.mark.parametrize("arrival", [at(12), at(11, 30), at(15, 0, 1), at(20)])
def test_an_arrival_outside_the_forecast_has_no_weather(arrival: datetime) -> None:
    assert FORECAST.at(arrival) is None


def test_an_hour_the_provider_could_not_forecast_has_no_weather() -> None:
    patchy = HourlyForecast(at(13), (gust(10), None, gust(30)))

    assert patchy.at(at(13, 30)) is None
    assert patchy.at(at(14, 30)) == gust(30)


def test_an_arrival_in_another_time_zone_is_the_same_moment() -> None:
    assert FORECAST.at(datetime(2026, 12, 23, 6, 36, tzinfo=MOUNTAIN_TIME)) == gust(20)


def test_a_forecast_starts_on_a_whole_hour() -> None:
    with pytest.raises(ValueError, match="whole hour"):
        HourlyForecast(at(13, 30), (gust(10),))
