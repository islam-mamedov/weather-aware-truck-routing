"""Helpers for building routes in tests."""

import math
from collections.abc import Callable, Sequence
from datetime import datetime, timedelta
from itertools import pairwise

from planner.domain.forecast import HourlyForecast
from planner.domain.geo import MILES_PER_DEGREE, LatLon, haversine_miles
from planner.domain.risk import Weather
from planner.domain.route import Anchor, Route, build_route

CALM = Weather(wind_gust_mph=5.0, rain_in_per_hr=0.0, snow_in_per_hr=0.0, wind_speed_mph=3.0)


def line(start: LatLon, end: LatLon, steps: int = 100) -> list[LatLon]:
    """Evenly spaced points from start to end, both included."""
    (lat_a, lon_a), (lat_b, lon_b) = start, end
    return [
        (lat_a + (lat_b - lat_a) * i / steps, lon_a + (lon_b - lon_a) * i / steps)
        for i in range(steps + 1)
    ]


def path_miles(points: Sequence[LatLon]) -> float:
    return sum(haversine_miles(a, b) for a, b in pairwise(points))


def make_route(points: Sequence[LatLon], mph: float = 60.0) -> Route:
    """A route through the points, driven at a steady speed."""
    total = path_miles(points)
    end = Anchor(len(points) - 1, total, total / mph * 3600)
    return build_route(points, [Anchor(0, 0.0, 0.0), end])


def northbound(miles: float = 100.0, lon: float = -100.0, mph: float = 60.0) -> Route:
    """A straight route heading north from latitude 40 along one meridian."""
    return make_route(line((40.0, lon), (40.0 + miles / MILES_PER_DEGREE, lon)), mph)


def miles_east(miles: float, lat: float = 40.0) -> float:
    """Degrees of longitude that cover ``miles`` at the given latitude."""
    return miles / (MILES_PER_DEGREE * math.cos(math.radians(lat)))


def encode_polyline(points: Sequence[LatLon], precision: int = 5) -> str:
    """The reverse of `planner.routing.polyline.decode_polyline`."""
    factor = 10**precision
    out: list[str] = []
    previous = (0, 0)
    for lat, lon in points:
        current = (round(lat * factor), round(lon * factor))
        for now, before in zip(current, previous, strict=True):
            delta = now - before
            value = ~(delta << 1) if delta < 0 else delta << 1
            while value >= 0x20:
                out.append(chr((0x20 | (value & 0x1F)) + 63))
                value >>= 5
            out.append(chr(value + 63))
        previous = current
    return "".join(out)


def windy(gust_mph: float) -> Weather:
    return Weather(wind_gust_mph=gust_mph, rain_in_per_hr=0.0, snow_in_per_hr=0.0)


class FakeWeather:
    """Weather from a rule: what it is like at a place in the hour that ends at a given time.

    Records every request, so tests can check what was asked for.
    """

    def __init__(self, rule: Callable[[LatLon, datetime], Weather | None] = lambda *_: CALM):
        self.rule = rule
        self.requests: list[tuple[list[LatLon], datetime, int]] = []

    def hourly(
        self, points: Sequence[LatLon], first_hour: datetime, hours: int
    ) -> list[HourlyForecast]:
        self.requests.append((list(points), first_hour, hours))
        labels = [first_hour + timedelta(hours=hour) for hour in range(hours)]
        return [
            HourlyForecast(first_hour, tuple(self.rule(point, label) for label in labels))
            for point in points
        ]
