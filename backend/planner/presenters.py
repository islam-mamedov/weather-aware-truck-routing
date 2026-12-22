"""The JSON the browser receives for a trip plan.

Numbers are rounded to what the app displays, which is also the precision the
routes are ranked at, so the page can never show a comparison that contradicts
the recommendation.
"""

import math
from datetime import UTC, datetime, timedelta
from typing import Any

from planner.domain.geo import LatLon, simplify
from planner.domain.recommendation import AVERAGE_RISK_DECIMALS, MILES_DECIMALS
from planner.domain.risk import RiskLevel
from planner.heatmap import FORECAST_HOURS, Heatmap
from planner.places import Place
from planner.plan import AssessedCheckpoint, Plan, PlannedRoute

# Route shapes are thinned for the map: no point moves by more than about 50 feet.
DISPLAY_TOLERANCE_MILES = 0.01
COORDINATE_DECIMALS = 5

RECOMMENDED = "recommended"
DO_NOT_TRAVEL = "do_not_travel"
NO_FORECAST = "no_forecast"


def plan_to_json(plan: Plan) -> dict[str, Any]:
    ids = [f"route-{number}" for number in range(1, len(plan.routes) + 1)]
    ranking = plan.ranking
    return {
        "departure": _time(plan.departure),
        "load_lb": plan.load_lb,
        "interval_miles": plan.interval_miles,
        "interval_widened_from": plan.interval_widened_from,
        "routes": [
            _route(route_id, route, plan.departure)
            for route_id, route in zip(ids, plan.routes, strict=True)
        ],
        "recommendation": {
            "status": _status(plan),
            "route_id": None if ranking.recommended is None else ids[ranking.recommended],
            "decided_by": ranking.decided_by,
            "order": [ids[index] for index in ranking.order],
        },
    }


def heatmap_to_json(heatmap: Heatmap) -> dict[str, Any]:
    return {
        "departure": _time(heatmap.departure),
        "load_lb": heatmap.load_lb,
        "hours": FORECAST_HOURS,
        "cell_degrees": heatmap.cell_degrees,
        "cells": [
            {**_lat_lon(cell.location), "scores": [_tenths(score) for score in cell.scores]}
            for cell in heatmap.cells
        ],
    }


def _tenths(score: float | None) -> float | None:
    """A risk score cut to one decimal, which is all the shading can show.

    Cut, not rounded: 3.96 must stay Severe (3.9), not become No Travel (4.0).
    """
    return None if score is None else math.floor(score * 10) / 10


def places_to_json(places: list[Place]) -> dict[str, Any]:
    return {"places": [{"label": place.label, **_lat_lon(place.location)} for place in places]}


def _status(plan: Plan) -> str:
    """Why there is, or is not, a recommended route."""
    if plan.ranking.recommended is not None:
        return RECOMMENDED
    best = plan.routes[plan.ranking.order[0]]
    # Unsafe routes rank last, so an unsafe best route means all are unsafe.
    return NO_FORECAST if best.risk.is_travel_advised else DO_NOT_TRAVEL


def _route(route_id: str, planned: PlannedRoute, departure: datetime) -> dict[str, Any]:
    route, risk = planned.route, planned.risk
    miles = {_level(level): _miles(risk.miles_by_level[level]) for level in RiskLevel}
    return {
        "id": route_id,
        "generated": planned.generated,
        "distance_miles": _miles(route.total_miles),
        "travel_seconds": round(route.travel_seconds),
        "arrival": _time(departure + timedelta(seconds=route.travel_seconds)),
        "risk": {
            "worst_level": _level(risk.worst_level),
            "average": (
                None
                if risk.average_risk is None
                else round(risk.average_risk, AVERAGE_RISK_DECIMALS)
            ),
            "travel_advised": risk.is_travel_advised,
            "miles": {**miles, "no_forecast": _miles(risk.unknown_miles)},
        },
        "checkpoints": [_checkpoint(assessed) for assessed in planned.checkpoints],
        "stretches": [_stretch(planned, assessed) for assessed in planned.checkpoints],
    }


def _checkpoint(assessed: AssessedCheckpoint) -> dict[str, Any]:
    checkpoint, weather, assessment = assessed.checkpoint, assessed.weather, assessed.assessment
    return {
        "mile": _miles(checkpoint.mile),
        **_lat_lon(checkpoint.location),
        "eta": _time(checkpoint.eta),
        "weather": None
        if weather is None
        else {
            "wind_gust_mph": round(weather.wind_gust_mph, 1),
            "wind_speed_mph": (
                None if weather.wind_speed_mph is None else round(weather.wind_speed_mph, 1)
            ),
            "rain_in_per_hr": round(weather.rain_in_per_hr, 3),
            "snow_in_per_hr": round(weather.snow_in_per_hr, 3),
        },
        "risk": None
        if assessment is None
        else {
            "level": _level(assessment.level),
            "wind": _level(assessment.wind),
            "rain": _level(assessment.rain),
            "snow": _level(assessment.snow),
            "raised_by_load": assessment.raised_by_load,
        },
    }


def _stretch(planned: PlannedRoute, assessed: AssessedCheckpoint) -> dict[str, Any]:
    """The road a checkpoint stands for, as a line the map can colour by risk."""
    path = planned.route.path_between(assessed.from_mile, assessed.to_mile)
    return {
        "from_mile": _miles(assessed.from_mile),
        "to_mile": _miles(assessed.to_mile),
        "level": _level(assessed.assessment.level if assessed.assessment else None),
        # GeoJSON order: longitude first.
        "path": [
            [round(lon, COORDINATE_DECIMALS), round(lat, COORDINATE_DECIMALS)]
            for lat, lon in simplify(path, DISPLAY_TOLERANCE_MILES)
        ],
    }


def _level(level: RiskLevel | None) -> str | None:
    return None if level is None else level.name.lower()


def _miles(miles: float) -> float:
    return round(miles, MILES_DECIMALS)


def _lat_lon(location: LatLon) -> dict[str, float]:
    lat, lon = location
    return {"lat": round(lat, COORDINATE_DECIMALS), "lon": round(lon, COORDINATE_DECIMALS)}


def _time(moment: datetime) -> str:
    return moment.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
