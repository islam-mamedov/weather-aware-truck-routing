"""Ranking of route options and the choice of the recommended one.

Routes are compared on one criterion at a time, in the brief's order; a later
criterion only breaks a tie on all earlier ones. No Travel is ranked ahead of
the brief's list because it is the worse outcome.

Values are compared at the precision the app displays. Without that, two
routes sharing the same stormy stretch could differ by floating-point noise
and be "decided" on a difference nobody can see.
"""

import math
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from enum import StrEnum

from planner.domain.route_risk import RouteRisk

MILES_DECIMALS = 1
AVERAGE_RISK_DECIMALS = 2


class Criterion(StrEnum):
    NO_TRAVEL = "no_travel"
    SEVERE_MILES = "severe_miles"
    HIGH_MILES = "high_miles"
    AVERAGE_RISK = "average_risk"
    TRAVEL_TIME = "travel_time"


@dataclass(frozen=True)
class Ranking:
    order: tuple[int, ...]
    """Indexes into the routes that were ranked, best first."""
    recommended: int | None
    """The best route, or None when even the best one has a No Travel checkpoint
    or no forecast at all."""
    decided_by: Criterion | None
    """The first criterion on which the best route beats the runner-up; None
    when there is one route or the top two tie on everything."""


def _miles(value: float) -> float:
    return round(value, MILES_DECIMALS)


def _average_risk(route: RouteRisk) -> float:
    # A route with no forecast at all cannot be shown to be safe, so it sorts last.
    if route.average_risk is None:
        return math.inf
    return round(route.average_risk, AVERAGE_RISK_DECIMALS)


def _minutes(route: RouteRisk) -> float:
    return round(route.travel_seconds / 60)


# Lower is better for every measure. The first two both express "No Travel":
# any No Travel checkpoint at all, then how many miles of it.
_CRITERIA: tuple[tuple[Criterion, Callable[[RouteRisk], float]], ...] = (
    (Criterion.NO_TRAVEL, lambda route: 0 if route.is_travel_advised else 1),
    (Criterion.NO_TRAVEL, lambda route: _miles(route.no_travel_miles)),
    (Criterion.SEVERE_MILES, lambda route: _miles(route.severe_miles)),
    (Criterion.HIGH_MILES, lambda route: _miles(route.high_miles)),
    (Criterion.AVERAGE_RISK, _average_risk),
    (Criterion.TRAVEL_TIME, _minutes),
)


def _sort_key(route: RouteRisk) -> tuple[float, ...]:
    return tuple(measure(route) for _, measure in _CRITERIA)


def rank_routes(routes: Sequence[RouteRisk]) -> Ranking:
    """Order routes from best to worst and pick the one to recommend.

    Routes that tie on every criterion keep the order they were given in,
    which is the routing provider's own preference.
    """
    if not routes:
        raise ValueError("there are no routes to rank")

    keys = [_sort_key(route) for route in routes]
    order = tuple(sorted(range(len(routes)), key=keys.__getitem__))
    best = order[0]

    decided_by = None
    if len(order) > 1:
        runner_up = order[1]
        decided_by = next(
            (
                criterion
                for (criterion, _), ours, theirs in zip(
                    _CRITERIA, keys[best], keys[runner_up], strict=True
                )
                if ours != theirs
            ),
            None,
        )

    can_recommend = routes[best].is_travel_advised and routes[best].average_risk is not None
    return Ranking(
        order=order,
        recommended=best if can_recommend else None,
        decided_by=decided_by,
    )
