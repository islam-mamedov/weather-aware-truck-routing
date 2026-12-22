"""Open-Meteo forecast API (https://open-meteo.com), which needs no key.

Every place in a request counts as one call against Open-Meteo's free limits
(600 a minute, 5,000 an hour, 10,000 a day when checked in December 2026), so
callers should ask through `planner.weather.cache.CachedWeather`.

Open-Meteo labels each hourly value with the end of its hour: rain, showers
and snowfall are totals for the hour before the label, and the gust is the
strongest in that hour. `planner.domain.forecast` relies on that.
"""

from collections.abc import Sequence
from datetime import UTC, datetime, timedelta
from typing import Any

import httpx

from planner.domain.forecast import HourlyForecast, hour_starting
from planner.domain.geo import LatLon
from planner.domain.risk import Weather
from planner.weather.base import WeatherUnavailable

URL = "https://api.open-meteo.com/v1/forecast"
TIMEOUT = httpx.Timeout(20.0, connect=5.0)
MAX_POINTS_PER_REQUEST = 100
SECONDS_PER_HOUR = 3600

# Requested with mph and inches; the answer is rejected if it says otherwise,
# because a silent change of units would corrupt every risk level.
_EXPECTED_UNITS = {
    "time": "unixtime",
    "wind_gusts_10m": "mp/h",
    "wind_speed_10m": "mp/h",
    "rain": "inch",
    "showers": "inch",
    "snowfall": "inch",
}
_VARIABLES = [name for name in _EXPECTED_UNITS if name != "time"]


class OpenMeteo:
    """Hourly forecasts from Open-Meteo, as `planner.weather.base.WeatherProvider`."""

    def __init__(self, client: httpx.Client | None = None) -> None:
        self._client = client or httpx.Client(timeout=TIMEOUT)

    def hourly(
        self, points: Sequence[LatLon], first_hour: datetime, hours: int
    ) -> list[HourlyForecast]:
        if hours < 1:
            raise ValueError("hours must be at least 1")
        if hour_starting(first_hour) != first_hour:
            raise ValueError("first_hour must be a whole hour")

        forecasts: list[HourlyForecast] = []
        for start in range(0, len(points), MAX_POINTS_PER_REQUEST):
            batch = points[start : start + MAX_POINTS_PER_REQUEST]
            locations = self._fetch(batch, first_hour, hours)
            try:
                forecasts.extend(_forecast(location, first_hour, hours) for location in locations)
            except (KeyError, IndexError, TypeError, ValueError):
                raise _unreadable() from None
        return forecasts

    def _fetch(
        self, points: Sequence[LatLon], first_hour: datetime, hours: int
    ) -> list[dict[str, Any]]:
        last_hour = first_hour + timedelta(hours=hours - 1)
        params = {
            "latitude": ",".join(f"{lat:.4f}" for lat, _ in points),
            "longitude": ",".join(f"{lon:.4f}" for _, lon in points),
            "hourly": ",".join(_VARIABLES),
            "wind_speed_unit": "mph",
            "precipitation_unit": "inch",
            "timeformat": "unixtime",
            "start_hour": _stamp(first_hour),
            "end_hour": _stamp(last_hour),
        }
        try:
            response = self._client.get(URL, params=params)
        except httpx.TimeoutException:
            raise WeatherUnavailable("The weather service took too long to answer.") from None
        except httpx.HTTPError:
            raise WeatherUnavailable("The weather service could not be reached.") from None

        if response.status_code == 429:
            raise WeatherUnavailable(
                "The weather service is receiving too many requests. Try again in a minute."
            )
        if response.status_code != 200:
            raise WeatherUnavailable(f"The weather service failed (HTTP {response.status_code}).")
        try:
            payload = response.json()
        except ValueError:
            raise _unreadable() from None

        # One place comes back as an object, several as a list.
        locations = payload if isinstance(payload, list) else [payload]
        if len(locations) != len(points):
            raise _unreadable()
        return locations


def _forecast(location: dict[str, Any], first_hour: datetime, hours: int) -> HourlyForecast:
    units = location["hourly_units"]
    if any(units.get(name) != unit for name, unit in _EXPECTED_UNITS.items()):
        raise WeatherUnavailable("The weather service answered in unexpected units.")

    hourly = location["hourly"]
    by_label = {
        label: _weather(gust, wind, rain, showers, snow)
        for label, gust, wind, rain, showers, snow in zip(
            hourly["time"], *(hourly[name] for name in _VARIABLES), strict=True
        )
    }
    first_label = int(first_hour.timestamp())
    return HourlyForecast(
        first_hour,
        tuple(by_label.get(first_label + hour * SECONDS_PER_HOUR) for hour in range(hours)),
    )


def _weather(
    gust: float | None,
    wind: float | None,
    rain: float | None,
    showers: float | None,
    snow: float | None,
) -> Weather | None:
    """One hour of weather, or None when a value the risk rules need is missing."""
    if gust is None or rain is None or snow is None:
        return None
    return Weather(
        wind_gust_mph=max(0.0, float(gust)),
        # Open-Meteo splits liquid rain by cause; the truck gets wet either way.
        rain_in_per_hr=max(0.0, float(rain)) + max(0.0, float(showers or 0.0)),
        snow_in_per_hr=max(0.0, float(snow)),
        wind_speed_mph=None if wind is None else max(0.0, float(wind)),
    )


def _stamp(moment: datetime) -> str:
    return moment.astimezone(UTC).strftime("%Y-%m-%dT%H:%M")


def _unreadable() -> WeatherUnavailable:
    return WeatherUnavailable("The weather service sent an answer that could not be read.")
