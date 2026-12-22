"""What the rest of the app needs from a routing provider."""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import Protocol

from planner.domain.geo import Area, LatLon
from planner.domain.route import Route


class RoutingError(Exception):
    """A routing request failed. The message is safe to show to the user."""


class NoRouteFound(RoutingError):
    """There is no truck route between the two places."""


class RoutingUnavailable(RoutingError):
    """The provider could not be reached, refused the request or sent nonsense."""


@dataclass(frozen=True)
class RouteRequest:
    origin: LatLon
    destination: LatLon
    vehicle_weight_lb: float
    # Lets the provider use typical traffic for that time. None means "now".
    depart_at: datetime | None = None

    def __post_init__(self) -> None:
        if self.depart_at is not None and self.depart_at.utcoffset() is None:
            raise ValueError("depart_at must include a time zone")


class RoutingProvider(Protocol):
    def find_routes(
        self, request: RouteRequest, *, alternatives: int = 0, avoid: Sequence[Area] = ()
    ) -> list[Route]:
        """The best route first, then up to ``alternatives`` others.

        No route may pass through an ``avoid`` area. Raises `NoRouteFound` or
        `RoutingUnavailable`.
        """
        ...
