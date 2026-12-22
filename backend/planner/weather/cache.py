"""Keeps recent forecasts so that repeating a request costs no weather calls."""

from collections.abc import Sequence
from datetime import datetime
from typing import Any, Protocol

from planner.domain.forecast import HourlyForecast
from planner.domain.geo import LatLon
from planner.weather.base import WeatherProvider

# Forecast models are refreshed about once an hour.
DEFAULT_TTL_SECONDS = 30 * 60
# Places are rounded to 0.01 degrees (about half a mile), which is finer than
# any forecast grid, so nearby requests share one stored forecast.
COORDINATE_DECIMALS = 2


class KeyValueCache(Protocol):
    """The part of Django's cache API that is used here."""

    def get_many(self, keys: Any) -> dict[str, Any]: ...
    def set_many(self, data: dict[str, Any], timeout: float | None = ...) -> Any: ...


class CachedWeather:
    """A `WeatherProvider` that asks another provider only for what is not stored."""

    def __init__(
        self,
        provider: WeatherProvider,
        cache: KeyValueCache,
        ttl_seconds: float = DEFAULT_TTL_SECONDS,
    ) -> None:
        self._provider = provider
        self._cache = cache
        self._ttl_seconds = ttl_seconds

    def hourly(
        self, points: Sequence[LatLon], first_hour: datetime, hours: int
    ) -> list[HourlyForecast]:
        rounded = [_rounded(point) for point in points]
        # A dict keeps the first-seen order and drops repeated places.
        keys = {point: _key(point, first_hour, hours) for point in rounded}

        stored = self._cache.get_many(list(keys.values()))
        forecasts = {point: stored[key] for point, key in keys.items() if key in stored}

        missing = [point for point in keys if point not in forecasts]
        if missing:
            fetched = self._provider.hourly(missing, first_hour, hours)
            fresh = dict(zip(missing, fetched, strict=True))
            self._cache.set_many(
                {keys[point]: forecast for point, forecast in fresh.items()},
                timeout=self._ttl_seconds,
            )
            forecasts.update(fresh)

        return [forecasts[point] for point in rounded]


def _rounded(point: LatLon) -> LatLon:
    lat, lon = point
    # Adding 0.0 turns -0.0 into 0.0 so both give the same cache key.
    return round(lat, COORDINATE_DECIMALS) + 0.0, round(lon, COORDINATE_DECIMALS) + 0.0


def _key(point: LatLon, first_hour: datetime, hours: int) -> str:
    lat, lon = point
    return f"weather:{lat:.2f}:{lon:.2f}:{int(first_hour.timestamp())}:{hours}"
