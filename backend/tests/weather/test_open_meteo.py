from collections.abc import Callable
from datetime import UTC, datetime, timedelta, timezone
from typing import Any

import httpx
import pytest

from planner.domain.risk import Weather
from planner.weather.base import WeatherUnavailable
from planner.weather.open_meteo import MAX_POINTS_PER_REQUEST, OpenMeteo

FIRST_HOUR = datetime(2026, 12, 23, 13, tzinfo=UTC)
FIRST_LABEL = int(FIRST_HOUR.timestamp())
CHEYENNE = (41.14, -104.82)
SALT_LAKE_CITY = (40.76, -111.89)
UNITS = {
    "time": "unixtime",
    "wind_gusts_10m": "mp/h",
    "wind_speed_10m": "mp/h",
    "rain": "inch",
    "showers": "inch",
    "snowfall": "inch",
}

Handler = Callable[[httpx.Request], httpx.Response]


def provider_answering(handler: Handler) -> OpenMeteo:
    return OpenMeteo(httpx.Client(transport=httpx.MockTransport(handler)))


def location(
    gusts: list[float | None],
    wind: list[float | None] | None = None,
    rain: list[float | None] | None = None,
    showers: list[float | None] | None = None,
    snow: list[float | None] | None = None,
    first_label: int = FIRST_LABEL,
    units: dict[str, str] | None = None,
) -> dict[str, Any]:
    """One place in an Open-Meteo answer; anything not given is calm and dry."""
    hours = len(gusts)
    calm: list[float | None] = [0.0] * hours
    return {
        "latitude": 41.1,
        "longitude": -104.8,
        "hourly_units": units or UNITS,
        "hourly": {
            "time": [first_label + 3600 * hour for hour in range(hours)],
            "wind_gusts_10m": gusts,
            "wind_speed_10m": wind or calm,
            "rain": rain or calm,
            "showers": showers or calm,
            "snowfall": snow or calm,
        },
    }


def answering(payload: Any, status: int = 200) -> Handler:
    return lambda request: httpx.Response(status, json=payload)


class Recorder:
    """Answers every request with calm weather and keeps the requests."""

    def __init__(self) -> None:
        self.requests: list[httpx.Request] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        places = request.url.params["latitude"].split(",")
        answer = [location([float(lat)] * 2) for lat in places]
        return httpx.Response(200, json=answer[0] if len(answer) == 1 else answer)


def test_asks_for_every_place_in_one_request_in_the_brief_units() -> None:
    sent = Recorder()

    provider_answering(sent).hourly([CHEYENNE, SALT_LAKE_CITY], FIRST_HOUR, hours=2)

    [request] = sent.requests
    params = request.url.params
    assert request.url.host == "api.open-meteo.com"
    assert params["latitude"] == "41.1400,40.7600"
    assert params["longitude"] == "-104.8200,-111.8900"
    assert params["hourly"] == "wind_gusts_10m,wind_speed_10m,rain,showers,snowfall"
    assert params["wind_speed_unit"] == "mph"
    assert params["precipitation_unit"] == "inch"
    assert params["timeformat"] == "unixtime"


def test_asks_for_exactly_the_hours_wanted_in_utc() -> None:
    sent = Recorder()
    one_pm_utc = datetime(2026, 12, 23, 6, tzinfo=timezone(timedelta(hours=-7)))

    provider_answering(sent).hourly([CHEYENNE], one_pm_utc, hours=8)

    params = sent.requests[0].url.params
    assert params["start_hour"] == "2026-12-23T13:00"
    assert params["end_hour"] == "2026-12-23T20:00"


def test_reads_one_place_which_comes_back_as_a_single_object() -> None:
    answer = location(gusts=[28.0, 46.5], wind=[15.0, 30.0], snow=[0.0, 1.2])

    [forecast] = provider_answering(answering(answer)).hourly([CHEYENNE], FIRST_HOUR, hours=2)

    assert forecast.first_hour == FIRST_HOUR
    assert forecast.hours == (
        Weather(wind_gust_mph=28.0, rain_in_per_hr=0, snow_in_per_hr=0, wind_speed_mph=15.0),
        Weather(wind_gust_mph=46.5, rain_in_per_hr=0, snow_in_per_hr=1.2, wind_speed_mph=30.0),
    )


def test_reads_several_places_in_the_order_asked() -> None:
    answer = [location(gusts=[10.0]), location(gusts=[50.0])]

    forecasts = provider_answering(answering(answer)).hourly(
        [CHEYENNE, SALT_LAKE_CITY], FIRST_HOUR, hours=1
    )

    assert [forecast.hours[0].wind_gust_mph for forecast in forecasts] == [10.0, 50.0]


def test_rain_is_steady_rain_plus_showers() -> None:
    answer = location(gusts=[5.0], rain=[0.2], showers=[0.35])

    [forecast] = provider_answering(answering(answer)).hourly([CHEYENNE], FIRST_HOUR, hours=1)

    assert forecast.hours[0].rain_in_per_hr == pytest.approx(0.55)


@pytest.mark.parametrize("missing", ["gusts", "rain", "snow"])
def test_an_hour_missing_a_value_the_rules_need_has_no_forecast(missing: str) -> None:
    values: dict[str, list[float | None]] = {
        "gusts": [5.0, 5.0],
        "rain": [0.0, 0.0],
        "snow": [0.0, 0.0],
    }
    values[missing] = [5.0, None]

    [forecast] = provider_answering(answering(location(**values))).hourly(
        [CHEYENNE], FIRST_HOUR, hours=2
    )

    assert forecast.hours[0] is not None
    assert forecast.hours[1] is None


def test_missing_sustained_wind_or_showers_does_not_lose_the_forecast() -> None:
    answer = location(gusts=[30.0], wind=[None], rain=[0.1], showers=[None])

    [forecast] = provider_answering(answering(answer)).hourly([CHEYENNE], FIRST_HOUR, hours=1)

    assert forecast.hours[0] == Weather(30.0, 0.1, 0.0, wind_speed_mph=None)


def test_hours_are_matched_by_their_label_not_their_position() -> None:
    # The answer starts an hour late and so is one hour short.
    answer = location(gusts=[20.0, 30.0], first_label=FIRST_LABEL + 3600)

    [forecast] = provider_answering(answering(answer)).hourly([CHEYENNE], FIRST_HOUR, hours=4)

    assert [hour and hour.wind_gust_mph for hour in forecast.hours] == [None, 20.0, 30.0, None]


def test_small_negative_values_from_the_model_are_treated_as_zero() -> None:
    answer = location(gusts=[-0.1], rain=[-0.001], snow=[-0.01])

    [forecast] = provider_answering(answering(answer)).hourly([CHEYENNE], FIRST_HOUR, hours=1)

    assert forecast.hours[0] == Weather(0.0, 0.0, 0.0, wind_speed_mph=0.0)


def test_many_places_are_split_over_several_requests_and_stay_in_order() -> None:
    sent = Recorder()
    # The fake answers with each place's latitude as its gust speed.
    places = [(30 + index / 10, -100.0) for index in range(MAX_POINTS_PER_REQUEST + 5)]

    forecasts = provider_answering(sent).hourly(places, FIRST_HOUR, hours=2)

    assert [len(r.url.params["latitude"].split(",")) for r in sent.requests] == [100, 5]
    assert [f.hours[0].wind_gust_mph for f in forecasts] == pytest.approx([p[0] for p in places])


def test_no_places_means_no_request() -> None:
    sent = Recorder()
    assert provider_answering(sent).hourly([], FIRST_HOUR, hours=2) == []
    assert sent.requests == []


@pytest.mark.parametrize(
    "units",
    [
        {**UNITS, "wind_gusts_10m": "km/h"},
        {**UNITS, "rain": "mm"},
        {**UNITS, "snowfall": "cm"},
        {**UNITS, "time": "iso8601"},
    ],
)
def test_an_answer_in_other_units_is_refused(units: dict[str, str]) -> None:
    answer = location(gusts=[40.0], units=units)
    with pytest.raises(WeatherUnavailable, match="unexpected units"):
        provider_answering(answering(answer)).hourly([CHEYENNE], FIRST_HOUR, hours=1)


def timing_out(request: httpx.Request) -> httpx.Response:
    raise httpx.ReadTimeout("timed out", request=request)


def refusing_connection(request: httpx.Request) -> httpx.Response:
    raise httpx.ConnectError("connection refused", request=request)


@pytest.mark.parametrize(
    ("handler", "message"),
    [
        (answering({"error": True, "reason": "limit"}, status=429), "too many requests"),
        (answering({"error": True, "reason": "bad"}, status=400), "HTTP 400"),
        (answering({}, status=502), "HTTP 502"),
        (timing_out, "took too long"),
        (refusing_connection, "could not be reached"),
        (lambda request: httpx.Response(200, text="<html>"), "could not be read"),
        (answering({"unexpected": True}), "could not be read"),
        (answering([location([1.0]), location([2.0])]), "could not be read"),  # one place too many
        (answering({**location([1.0]), "hourly": {"time": [FIRST_LABEL]}}), "could not be read"),
        (
            answering({**location([1.0, 2.0]), "hourly": location([1.0])["hourly"] | {"rain": []}}),
            "could not be read",
        ),
    ],
)
def test_provider_trouble_is_reported_as_unavailable(handler: Handler, message: str) -> None:
    with pytest.raises(WeatherUnavailable, match=message):
        provider_answering(handler).hourly([CHEYENNE], FIRST_HOUR, hours=1)


def test_the_hours_asked_for_must_make_sense() -> None:
    provider = provider_answering(Recorder())
    with pytest.raises(ValueError):
        provider.hourly([CHEYENNE], FIRST_HOUR, hours=0)
    with pytest.raises(ValueError, match="whole hour"):
        provider.hourly([CHEYENNE], FIRST_HOUR + timedelta(minutes=20), hours=1)
