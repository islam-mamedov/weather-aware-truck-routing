"""Hourly forecasts, and which hour applies when the truck arrives somewhere.

An hourly value is labelled with the time its hour ends: the value at 14:00
covers 13:00 to 14:00 (total rain and snow, strongest gust). A truck arriving
at 13:36 is therefore inside the hour labelled 14:00.
"""

import math
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from planner.domain.risk import Weather

HOUR = timedelta(hours=1)


def hour_starting(moment: datetime) -> datetime:
    """The start of the clock hour that ``moment`` falls in, in UTC."""
    _require_time_zone(moment)
    return moment.astimezone(UTC).replace(minute=0, second=0, microsecond=0)


def hour_ending(moment: datetime) -> datetime:
    """The first full hour at or after ``moment``, in UTC: the label of its forecast hour."""
    start = hour_starting(moment)
    return start if start == moment else start + HOUR


@dataclass(frozen=True)
class HourlyForecast:
    """Forecast for one place: one entry per hour, starting at ``first_hour``.

    An entry is None when the provider has no forecast for that hour.
    """

    first_hour: datetime
    hours: tuple[Weather | None, ...]

    def __post_init__(self) -> None:
        if hour_starting(self.first_hour) != self.first_hour:
            raise ValueError("first_hour must be a whole hour")

    def at(self, moment: datetime) -> Weather | None:
        """The weather for the hour containing ``moment``; None when there is no forecast."""
        index = math.ceil((moment - self.first_hour) / HOUR)
        if not 0 <= index < len(self.hours):
            return None
        return self.hours[index]


def _require_time_zone(moment: datetime) -> None:
    if moment.utcoffset() is None:
        raise ValueError("times must include a time zone")
