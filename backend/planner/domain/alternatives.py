"""Telling route options apart, and choosing where to block a road to get a new one.

Two routes count as the same option when they follow the same roads for almost
their whole length: the weather along them is then the same, so showing both
would give the driver no real choice.
"""

from collections.abc import Sequence

from planner.domain.geo import Area, LatLon, distance_to_path_miles, haversine_miles
from planner.domain.route import Route

# Points this close to another route are treated as being on the same road.
SAME_ROAD_MILES = 1.0
# Two routes that share at least this much of their length are one option.
DUPLICATE_SHARE = 0.9
COMPARISON_SAMPLES = 100

# The blocked square reaches this share of the route length from its center,
# within the limits below. The upper limit keeps it inside the 160 km square
# that the routing provider accepts.
BLOCK_SHARE_OF_ROUTE = 0.05
MIN_BLOCK_HALF_SIZE_MILES = 2.0
MAX_BLOCK_HALF_SIZE_MILES = 40.0
# Candidate places to block, as shares of the route length, middle first.
_BLOCK_POSITIONS = (0.5, 0.45, 0.55, 0.4, 0.6, 0.35, 0.65, 0.3, 0.7, 0.25, 0.75, 0.2, 0.8)


def shared_fraction(route: Route, other: Route) -> float:
    """The share of ``route``'s length that runs along ``other``."""
    on_other = 0
    for sample in range(COMPARISON_SAMPLES):
        mile = (sample + 0.5) / COMPARISON_SAMPLES * route.total_miles
        location, _ = route.position_at(mile)
        if distance_to_path_miles(location, other.coarse_path) <= SAME_ROAD_MILES:
            on_other += 1
    return on_other / COMPARISON_SAMPLES


def is_near_duplicate(a: Route, b: Route) -> bool:
    """True when each route runs along the other for almost its whole length.

    Both directions are checked so that a route with a long extra loop is not
    mistaken for the shorter route it otherwise follows.
    """
    return min(shared_fraction(a, b), shared_fraction(b, a)) >= DUPLICATE_SHARE


def distinct_routes(routes: Sequence[Route], limit: int) -> list[Route]:
    """The first ``limit`` routes that are not near-duplicates of an earlier one."""
    kept: list[Route] = []
    for route in routes:
        if len(kept) == limit:
            break
        if not any(is_near_duplicate(route, earlier) for earlier in kept):
            kept.append(route)
    return kept


def blocking_area(route: Route, others: Sequence[Route]) -> Area | None:
    """A square to close on ``route`` so the next route found has to differ from it.

    The square sits where the route is furthest from the other known routes,
    so roads they share stay open. On its own, a route is blocked at its
    middle. Returns None when the route is too short to block without closing
    the origin or the destination.
    """
    half_size = min(
        MAX_BLOCK_HALF_SIZE_MILES,
        max(MIN_BLOCK_HALF_SIZE_MILES, route.total_miles * BLOCK_SHARE_OF_ROUTE),
    )
    clearance = 2 * half_size
    origin, destination = route.points[0], route.points[-1]

    best: LatLon | None = None
    best_separation = -1.0
    for position in _BLOCK_POSITIONS:
        center, _ = route.position_at(position * route.total_miles)
        if min(haversine_miles(center, origin), haversine_miles(center, destination)) < clearance:
            continue
        separation = min(
            (distance_to_path_miles(center, other.coarse_path) for other in others),
            default=0.0,
        )
        # Candidates come middle first, so ties go to the one nearest the middle.
        if separation > best_separation:
            best, best_separation = center, separation
    return Area.around(best, half_size) if best is not None else None
