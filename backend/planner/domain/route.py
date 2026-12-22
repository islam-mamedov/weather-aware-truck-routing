"""A drivable route: its shape, and the distance and driving time to each point."""

from bisect import bisect_left, bisect_right
from collections.abc import Sequence
from dataclasses import dataclass
from functools import cached_property
from itertools import pairwise

from planner.domain.geo import LatLon, haversine_miles, simplify

# How closely `Route.coarse_path` follows the real road.
COARSE_TOLERANCE_MILES = 0.25

# Slack for floating-point noise when a caller asks for the last mile.
_MILE_EPSILON = 1e-6


@dataclass(frozen=True)
class Anchor:
    """A point where the routing provider states the distance and time so far."""

    point_index: int
    miles: float
    seconds: float


@dataclass(frozen=True, eq=False)
class Route:
    """Route points with the miles and seconds from the origin to each one.

    Routes are compared by identity: two separately built routes are different
    objects even when they follow the same road.
    """

    points: tuple[LatLon, ...]
    miles: tuple[float, ...]
    seconds: tuple[float, ...]

    def __post_init__(self) -> None:
        if len(self.points) < 2:
            raise ValueError("a route needs at least two points")
        if not len(self.points) == len(self.miles) == len(self.seconds):
            raise ValueError("points, miles and seconds must have the same length")
        for name, values in (("miles", self.miles), ("seconds", self.seconds)):
            if values[0] != 0:
                raise ValueError(f"{name} must start at zero")
            if any(later < earlier for earlier, later in pairwise(values)):
                raise ValueError(f"{name} must never decrease along the route")
        if self.miles[-1] <= 0:
            raise ValueError("a route must be longer than zero miles")

    @property
    def total_miles(self) -> float:
        return self.miles[-1]

    @property
    def travel_seconds(self) -> float:
        return self.seconds[-1]

    @cached_property
    def coarse_path(self) -> tuple[LatLon, ...]:
        """The route's shape with few points, for comparing routes cheaply."""
        return tuple(simplify(self.points, COARSE_TOLERANCE_MILES))

    def position_at(self, mile: float) -> tuple[LatLon, float]:
        """Where the truck is after ``mile`` miles, and the seconds driven to get there."""
        if not -_MILE_EPSILON <= mile <= self.total_miles + _MILE_EPSILON:
            raise ValueError(f"mile {mile} is outside the route (0 to {self.total_miles})")
        before = bisect_right(self.miles, mile) - 1
        if before < 0:
            return self.points[0], 0.0
        if before >= len(self.points) - 1:
            return self.points[-1], self.seconds[-1]

        step_miles = self.miles[before + 1] - self.miles[before]
        share = (mile - self.miles[before]) / step_miles if step_miles else 0.0
        (lat_a, lon_a), (lat_b, lon_b) = self.points[before], self.points[before + 1]
        location = (lat_a + share * (lat_b - lat_a), lon_a + share * (lon_b - lon_a))
        seconds = self.seconds[before] + share * (self.seconds[before + 1] - self.seconds[before])
        return location, seconds

    def path_between(self, start_mile: float, end_mile: float) -> list[LatLon]:
        """The shape of the route from one mile marker to another, ends included."""
        if start_mile > end_mile:
            raise ValueError("start_mile must not be after end_mile")
        start, _ = self.position_at(start_mile)
        end, _ = self.position_at(end_mile)
        # Route points that sit on either end (within rounding noise) are left
        # out, so the path never repeats a point.
        first_inside = bisect_right(self.miles, start_mile + _MILE_EPSILON)
        after_inside = bisect_left(self.miles, end_mile - _MILE_EPSILON)
        return [start, *self.points[first_inside:after_inside], end]


def build_route(points: Sequence[LatLon], anchors: Sequence[Anchor]) -> Route:
    """Spread the provider's distance and time figures over every route point.

    Anchors must cover the first and the last point. Between two anchors, each
    step gets a share of their distance and time in proportion to its length.
    """
    if len(points) < 2:
        raise ValueError("a route needs at least two points")
    if (
        len(anchors) < 2
        or anchors[0].point_index != 0
        or anchors[-1].point_index != len(points) - 1
    ):
        raise ValueError("anchors must cover the first and the last route point")
    if any(later.point_index <= earlier.point_index for earlier, later in pairwise(anchors)):
        raise ValueError("anchors must be in route order, one per point")

    miles = [0.0] * len(points)
    seconds = [0.0] * len(points)
    for start, end in pairwise(anchors):
        steps = [
            haversine_miles(points[i], points[i + 1])
            for i in range(start.point_index, end.point_index)
        ]
        span = sum(steps)
        covered = 0.0
        for offset, step in enumerate(steps, start=1):
            covered += step
            # A span of repeated points has no length to share out, so go by count.
            share = covered / span if span else offset / len(steps)
            index = start.point_index + offset
            miles[index] = start.miles + share * (end.miles - start.miles)
            seconds[index] = start.seconds + share * (end.seconds - start.seconds)
        miles[end.point_index], seconds[end.point_index] = end.miles, end.seconds

    miles[0], seconds[0] = anchors[0].miles, anchors[0].seconds
    return Route(points=tuple(points), miles=tuple(miles), seconds=tuple(seconds))
