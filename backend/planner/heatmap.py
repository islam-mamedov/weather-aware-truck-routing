"""The weather risk around the routes, hour by hour, for the map's heatmap."""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime

from planner.domain.corridor import corridor_grid
from planner.domain.forecast import HOUR, hour_ending, hour_starting
from planner.domain.geo import LatLon
from planner.domain.risk import Weather
from planner.domain.risk_score import risk_score
from planner.domain.route import Route
from planner.weather.base import WeatherProvider

# The slider runs from the departure time to this many hours after it.
FORECAST_HOURS = 48


@dataclass(frozen=True)
class HeatCell:
    location: LatLon
    # One risk score per whole hour after departure, from 0 to FORECAST_HOURS.
    # None when there is no forecast for that hour.
    scores: tuple[float | None, ...]


@dataclass(frozen=True)
class Heatmap:
    departure: datetime
    load_lb: float
    cell_degrees: float
    cells: tuple[HeatCell, ...]


def build_heatmap(
    routes: Sequence[Route],
    weather: WeatherProvider,
    *,
    departure: datetime,
    load_lb: float,
) -> Heatmap:
    """Rate the weather on a grid around the routes for each hour after departure.

    Hour 0 is the departure time itself, and each hour is rated by the same
    rules, and for the same load, as a checkpoint reached at that moment. So
    where the truck is at a given hour, the heatmap and the route agree.
    Raises `WeatherUnavailable` when the forecast cannot be fetched.
    """
    grid = corridor_grid(routes)
    moments = [departure + HOUR * hour for hour in range(FORECAST_HOURS + 1)]
    first_hour = hour_starting(departure)
    last_hour = hour_ending(moments[-1])
    forecasts = weather.hourly(
        grid.points, first_hour, hours=round((last_hour - first_hour) / HOUR) + 1
    )
    return Heatmap(
        departure=departure,
        load_lb=load_lb,
        cell_degrees=grid.cell_degrees,
        cells=tuple(
            HeatCell(point, tuple(_score(forecast.at(moment), load_lb) for moment in moments))
            for point, forecast in zip(grid.points, forecasts, strict=True)
        ),
    )


def _score(weather: Weather | None, load_lb: float) -> float | None:
    return None if weather is None else risk_score(weather, load_lb)
