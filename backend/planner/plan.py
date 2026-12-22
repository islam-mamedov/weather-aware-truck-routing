"""A trip plan: route options, the weather at each checkpoint, and the recommendation."""

from dataclasses import dataclass
from datetime import datetime

from planner.domain.checkpoints import (
    INTERVAL_CHOICES_MILES,
    Checkpoint,
    checkpoint_miles,
    default_interval_miles,
    sample_checkpoints,
)
from planner.domain.forecast import HOUR, hour_ending, hour_starting
from planner.domain.recommendation import Ranking, rank_routes
from planner.domain.risk import Assessment, Weather, assess
from planner.domain.route import Route
from planner.domain.route_risk import CheckpointRisk, RouteRisk, segment_bounds, summarize_route
from planner.routing.options import RouteOptions
from planner.weather.base import WeatherProvider

# Each checkpoint costs one weather call, and the weather provider allows 600
# calls a minute (see the README). This leaves room for the heatmap's 120.
MAX_CHECKPOINTS = 400


@dataclass(frozen=True)
class AssessedCheckpoint:
    checkpoint: Checkpoint
    # Both are None when there is no forecast for the arrival time.
    weather: Weather | None
    assessment: Assessment | None
    # The stretch of road this checkpoint stands for.
    from_mile: float
    to_mile: float


@dataclass(frozen=True)
class PlannedRoute:
    route: Route
    generated: bool
    checkpoints: tuple[AssessedCheckpoint, ...]
    risk: RouteRisk


@dataclass(frozen=True)
class Plan:
    departure: datetime
    load_lb: float
    interval_miles: float
    # The interval that was asked for, when the trip was too long to sample at
    # it and a wider one was used. None when the plan uses the interval asked for.
    interval_widened_from: float | None
    # In the routing provider's order, generated routes last.
    routes: tuple[PlannedRoute, ...]
    ranking: Ranking


def build_plan(
    options: RouteOptions,
    weather: WeatherProvider,
    *,
    departure: datetime,
    load_lb: float,
    interval_miles: float | None = None,
) -> Plan:
    """Sample the weather along every route option and rank the options.

    All routes use one sampling interval so they are compared like for like.
    Without a chosen interval, the default for the shortest route is used, so
    no option is sampled more coarsely than a trip of that length deserves.
    An interval that would need more than `MAX_CHECKPOINTS` is widened.
    Raises `WeatherUnavailable` when the forecast cannot be fetched.
    """
    if interval_miles is None:
        interval_miles = default_interval_miles(min(r.total_miles for r in options.routes))
    wanted = interval_miles
    interval_miles = _interval_within_budget(options.routes, wanted)
    sampled = [sample_checkpoints(route, interval_miles, departure) for route in options.routes]

    # One weather request covers every checkpoint of every route.
    checkpoints = [checkpoint for route_checkpoints in sampled for checkpoint in route_checkpoints]
    first_hour = hour_starting(departure)
    last_hour = hour_ending(max(checkpoint.eta for checkpoint in checkpoints))
    forecasts = weather.hourly(
        [checkpoint.location for checkpoint in checkpoints],
        first_hour,
        hours=round((last_hour - first_hour) / HOUR) + 1,
    )
    conditions = [
        forecast.at(checkpoint.eta)
        for checkpoint, forecast in zip(checkpoints, forecasts, strict=True)
    ]

    first_generated = len(options.routes) - options.generated
    routes = []
    taken = 0
    for index, (route, route_checkpoints) in enumerate(zip(options.routes, sampled, strict=True)):
        route_conditions = conditions[taken : taken + len(route_checkpoints)]
        taken += len(route_checkpoints)
        assessed = _assess(route, route_checkpoints, route_conditions, load_lb)
        risk = summarize_route(
            [
                CheckpointRisk(a.checkpoint.mile, a.assessment.level if a.assessment else None)
                for a in assessed
            ],
            route.total_miles,
            route.travel_seconds,
        )
        routes.append(PlannedRoute(route, index >= first_generated, assessed, risk))

    return Plan(
        departure=departure,
        load_lb=load_lb,
        interval_miles=interval_miles,
        interval_widened_from=wanted if interval_miles != wanted else None,
        routes=tuple(routes),
        ranking=rank_routes([route.risk for route in routes]),
    )


def _interval_within_budget(routes: tuple[Route, ...], wanted: float) -> float:
    """``wanted``, or the next wider choice that keeps the checkpoints within the budget.

    The widest choice is used however many checkpoints it needs.
    """
    wider = [choice for choice in INTERVAL_CHOICES_MILES if choice > wanted]
    for interval in (wanted, *wider):
        needed = sum(len(checkpoint_miles(route.total_miles, interval)) for route in routes)
        if needed <= MAX_CHECKPOINTS:
            return interval
    return wider[-1] if wider else wanted


def _assess(
    route: Route,
    checkpoints: list[Checkpoint],
    conditions: list[Weather | None],
    load_lb: float,
) -> tuple[AssessedCheckpoint, ...]:
    bounds = segment_bounds([checkpoint.mile for checkpoint in checkpoints], route.total_miles)
    return tuple(
        AssessedCheckpoint(
            checkpoint=checkpoint,
            weather=weather,
            assessment=assess(weather, load_lb) if weather is not None else None,
            from_mile=from_mile,
            to_mile=to_mile,
        )
        for checkpoint, weather, (from_mile, to_mile) in zip(
            checkpoints, conditions, bounds, strict=True
        )
    )
