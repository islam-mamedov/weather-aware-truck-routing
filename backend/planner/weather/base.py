"""What the rest of the app needs from a weather provider."""

from collections.abc import Sequence
from datetime import datetime
from typing import Protocol

from planner.domain.forecast import HourlyForecast
from planner.domain.geo import LatLon


class WeatherUnavailable(Exception):
    """The forecast could not be fetched. The message is safe to show to the user."""


class WeatherProvider(Protocol):
    def hourly(
        self, points: Sequence[LatLon], first_hour: datetime, hours: int
    ) -> list[HourlyForecast]:
        """One forecast per point, in the same order.

        Each forecast has ``hours`` entries, the first labelled ``first_hour``
        (a whole hour in UTC). Raises `WeatherUnavailable`.
        """
        ...
