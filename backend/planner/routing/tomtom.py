"""TomTom Routing API (version 1, ``calculateRoute``).

Version 1 is used because it has a truck travel mode. The newer "Orbis"
endpoint rejected ``travelMode=truck`` when it was tried in December 2026.

TomTom takes the API key as a query parameter, so the key is part of every
request URL. Errors raised here never carry the URL, and ``settings.LOGGING``
keeps the HTTP client from logging it.
"""

import re
from collections.abc import Sequence
from datetime import UTC
from itertools import pairwise
from typing import Any

import httpx
from django.conf import settings

from planner.domain.geo import Area
from planner.domain.route import Anchor, Route, build_route
from planner.routing.base import NoRouteFound, RouteRequest, RoutingUnavailable
from planner.routing.polyline import decode_polyline

BASE_URL = "https://api.tomtom.com/routing/1/calculateRoute"
# A coast-to-coast request with alternatives took about 20 seconds when measured.
TIMEOUT = httpx.Timeout(45.0, connect=5.0)

KG_PER_LB = 0.45359237
METERS_PER_MILE = 1609.344

# Error codes that mean "these two places cannot be joined", not "something broke".
_NO_ROUTE_CODES = {"MAP_MATCHING_FAILURE", "NO_ROUTE_FOUND"}
_PLAIN_CODE = re.compile(r"[A-Za-z_]{1,40}")


class TomTomRouter:
    """Truck routes from TomTom, as `planner.routing.base.RoutingProvider`."""

    def __init__(self, api_key: str, client: httpx.Client | None = None) -> None:
        if not api_key:
            raise RoutingUnavailable("Routing is not set up: TOMTOM_API_KEY is missing.")
        self._api_key = api_key
        self._client = client or httpx.Client(timeout=TIMEOUT)

    @classmethod
    def from_settings(cls) -> "TomTomRouter":
        return cls(settings.TOMTOM_API_KEY)

    def find_routes(
        self, request: RouteRequest, *, alternatives: int = 0, avoid: Sequence[Area] = ()
    ) -> list[Route]:
        payload = self._fetch(request, alternatives, avoid)
        try:
            routes = [_parse_route(route) for route in payload["routes"]]
        except (KeyError, IndexError, TypeError, ValueError):
            raise RoutingUnavailable(
                "The routing service sent an answer that could not be read."
            ) from None
        if not routes:
            raise NoRouteFound("No truck route was found between these two places.")
        return routes

    def _fetch(self, request: RouteRequest, alternatives: int, avoid: Sequence[Area]) -> Any:
        (lat_a, lon_a), (lat_b, lon_b) = request.origin, request.destination
        url = f"{BASE_URL}/{lat_a:.6f},{lon_a:.6f}:{lat_b:.6f},{lon_b:.6f}/json"
        params: dict[str, str | list[str]] = {
            "key": self._api_key,
            "travelMode": "truck",
            "vehicleCommercial": "true",
            "vehicleWeight": str(round(request.vehicle_weight_lb * KG_PER_LB)),
            "maxAlternatives": str(alternatives),
            # Ten times smaller than a list of coordinates.
            "routeRepresentation": "encodedPolyline",
            # Adds the distance and driving time at points along the route.
            "extendedRouteRepresentation": ["distance", "travelTime"],
        }
        if request.depart_at is not None:
            params["departAt"] = request.depart_at.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
        body = (
            {"avoidAreas": {"rectangles": [_rectangle(area) for area in avoid]}} if avoid else None
        )

        try:
            response = self._client.request(
                "POST" if body else "GET", url, params=params, json=body
            )
        except httpx.TimeoutException:
            raise RoutingUnavailable("The routing service took too long to answer.") from None
        except httpx.HTTPError:
            raise RoutingUnavailable("The routing service could not be reached.") from None

        if response.status_code == 200:
            try:
                return response.json()
            except ValueError:
                raise RoutingUnavailable(
                    "The routing service sent an answer that could not be read."
                ) from None
        raise _failure(response)


def _failure(response: httpx.Response) -> NoRouteFound | RoutingUnavailable:
    status = response.status_code
    code = _error_code(response)
    if status == 400 and code in _NO_ROUTE_CODES:
        return NoRouteFound(
            "No truck route was found. Check that both places are near a road a truck can use."
        )
    if status in (401, 403):
        return RoutingUnavailable("The routing service rejected the API key.")
    if status == 429:
        return RoutingUnavailable(
            "The routing service is receiving too many requests. Try again in a moment."
        )
    detail = f"HTTP {status}, {code}" if code else f"HTTP {status}"
    return RoutingUnavailable(f"The routing service failed ({detail}).")


def _error_code(response: httpx.Response) -> str:
    """The provider's short error code, or "" when it is not a plain code.

    Anything else is dropped so that text echoed back by the provider, which
    could include the request URL and its key, never reaches an error message.
    """
    try:
        code = response.json()["detailedError"]["code"]
    except (ValueError, KeyError, TypeError):
        return ""
    return code if isinstance(code, str) and _PLAIN_CODE.fullmatch(code) else ""


def _rectangle(area: Area) -> dict[str, dict[str, float]]:
    return {
        "southWestCorner": {"latitude": area.south, "longitude": area.west},
        "northEastCorner": {"latitude": area.north, "longitude": area.east},
    }


def _parse_route(data: dict[str, Any]) -> Route:
    summary = data["summary"]
    total_miles = summary["lengthInMeters"] / METERS_PER_MILE
    if total_miles <= 0:
        raise NoRouteFound("The origin and the destination are the same place.")

    points = []
    for leg in data["legs"]:
        points.extend(
            decode_polyline(leg["encodedPolyline"], leg.get("encodedPolylinePrecision", 5))
        )
    end = Anchor(len(points) - 1, total_miles, float(summary["travelTimeInSeconds"]))
    return build_route(points, _anchors(data.get("progress"), end))


def _anchors(progress: object, end: Anchor) -> list[Anchor]:
    """TomTom's distance and time marks along the route.

    When the marks are missing or do not make sense, only the start and the
    end are used, which spreads the driving time evenly over the distance.
    """
    start_and_end = [Anchor(0, 0.0, 0.0), end]
    if not isinstance(progress, list):
        return start_and_end
    try:
        anchors = [
            Anchor(
                int(mark["pointIndex"]),
                mark["distanceInMeters"] / METERS_PER_MILE,
                float(mark["travelTimeInSeconds"]),
            )
            for mark in progress
        ]
    except (KeyError, TypeError, ValueError):
        return start_and_end

    usable = (
        len(anchors) >= 2
        and anchors[0] == start_and_end[0]
        and anchors[-1].point_index == end.point_index
        and anchors[-1].miles > 0
        and all(
            a.point_index < b.point_index and a.miles <= b.miles and a.seconds <= b.seconds
            for a, b in pairwise(anchors)
        )
    )
    return anchors if usable else start_and_end
