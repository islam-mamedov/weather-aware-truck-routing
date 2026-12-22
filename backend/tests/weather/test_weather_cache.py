from collections.abc import Sequence
from datetime import UTC, datetime, timedelta

from django.core.cache import cache

from planner.domain.forecast import HourlyForecast
from planner.domain.geo import LatLon
from planner.domain.risk import Weather
from planner.weather.cache import DEFAULT_TTL_SECONDS, CachedWeather

FIRST_HOUR = datetime(2026, 12, 23, 13, tzinfo=UTC)
A, B, C = (41.14, -104.82), (40.76, -111.89), (39.74, -104.99)


class CountingProvider:
    """Answers with each place's latitude as its gust speed and records what was asked."""

    def __init__(self) -> None:
        self.asked: list[list[LatLon]] = []

    def hourly(
        self, points: Sequence[LatLon], first_hour: datetime, hours: int
    ) -> list[HourlyForecast]:
        self.asked.append(list(points))
        return [HourlyForecast(first_hour, (Weather(lat, 0, 0),) * hours) for lat, _ in points]


def gusts(forecasts: list[HourlyForecast]) -> list[float]:
    return [forecast.hours[0].wind_gust_mph for forecast in forecasts]


def test_the_first_request_goes_to_the_provider() -> None:
    provider = CountingProvider()

    forecasts = CachedWeather(provider, cache).hourly([A, B], FIRST_HOUR, hours=3)

    assert provider.asked == [[A, B]]
    assert gusts(forecasts) == [41.14, 40.76]


def test_a_repeated_request_costs_no_provider_call() -> None:
    provider = CountingProvider()
    weather = CachedWeather(provider, cache)

    first = weather.hourly([A, B], FIRST_HOUR, hours=3)
    again = weather.hourly([A, B], FIRST_HOUR, hours=3)

    assert provider.asked == [[A, B]]
    assert again == first


def test_only_places_not_stored_yet_are_asked_for() -> None:
    provider = CountingProvider()
    weather = CachedWeather(provider, cache)
    weather.hourly([A], FIRST_HOUR, hours=3)

    forecasts = weather.hourly([B, A, C], FIRST_HOUR, hours=3)

    assert provider.asked == [[A], [B, C]]
    assert gusts(forecasts) == [40.76, 41.14, 39.74]


def test_a_place_repeated_in_one_request_is_asked_for_once() -> None:
    provider = CountingProvider()

    forecasts = CachedWeather(provider, cache).hourly([A, B, A], FIRST_HOUR, hours=3)

    assert provider.asked == [[A, B]]
    assert gusts(forecasts) == [41.14, 40.76, 41.14]


def test_places_within_a_hundredth_of_a_degree_share_a_forecast() -> None:
    provider = CountingProvider()
    weather = CachedWeather(provider, cache)

    weather.hourly([(41.1412, -104.8233)], FIRST_HOUR, hours=3)
    weather.hourly([(41.1388, -104.8179)], FIRST_HOUR, hours=3)
    weather.hourly([(41.1512, -104.8233)], FIRST_HOUR, hours=3)

    assert provider.asked == [[(41.14, -104.82)], [(41.15, -104.82)]]


def test_a_different_first_hour_or_length_is_a_different_forecast() -> None:
    provider = CountingProvider()
    weather = CachedWeather(provider, cache)

    weather.hourly([A], FIRST_HOUR, hours=3)
    weather.hourly([A], FIRST_HOUR + timedelta(hours=1), hours=3)
    weather.hourly([A], FIRST_HOUR, hours=4)

    assert len(provider.asked) == 3


def test_forecasts_are_stored_for_half_an_hour_by_default() -> None:
    stored: dict[str, float | None] = {}

    class RecordingCache:
        def get_many(self, keys):
            return {}

        def set_many(self, data, timeout=None):
            stored.update(dict.fromkeys(data, timeout))

    CachedWeather(CountingProvider(), RecordingCache()).hourly([A], FIRST_HOUR, hours=3)

    assert list(stored.values()) == [DEFAULT_TTL_SECONDS]
    assert DEFAULT_TTL_SECONDS == 30 * 60


def test_no_places_means_no_provider_call() -> None:
    provider = CountingProvider()
    assert CachedWeather(provider, cache).hourly([], FIRST_HOUR, hours=3) == []
    assert provider.asked == []
