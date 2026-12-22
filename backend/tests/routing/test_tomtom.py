import json
import logging
from collections.abc import Callable
from datetime import datetime, timedelta, timezone
from typing import Any

import httpx
import pytest

from planner.domain.geo import Area
from planner.routing.base import NoRouteFound, RouteRequest, RoutingError, RoutingUnavailable
from planner.routing.tomtom import METERS_PER_MILE, TomTomRouter
from tests.support import encode_polyline, line

API_KEY = "test-key-never-shown"
CHEYENNE = (41.14, -104.8202)
SALT_LAKE_CITY = (40.7608, -111.891)
REQUEST = RouteRequest(CHEYENNE, SALT_LAKE_CITY, vehicle_weight_lb=77_000)
POINTS = line((40.0, -100.0), (41.0, -100.0), steps=4)

Handler = Callable[[httpx.Request], httpx.Response]


def router_answering(handler: Handler) -> TomTomRouter:
    return TomTomRouter(API_KEY, httpx.Client(transport=httpx.MockTransport(handler)))


def tomtom_route(
    miles: float = 60, seconds: int = 3600, progress: list[dict[str, Any]] | None = None
) -> dict[str, Any]:
    route: dict[str, Any] = {
        "summary": {"lengthInMeters": miles * METERS_PER_MILE, "travelTimeInSeconds": seconds},
        "legs": [{"encodedPolyline": encode_polyline(POINTS), "encodedPolylinePrecision": 5}],
    }
    if progress is not None:
        route["progress"] = progress
    return route


def mark(point_index: int, miles: float, seconds: int) -> dict[str, Any]:
    return {
        "pointIndex": point_index,
        "distanceInMeters": miles * METERS_PER_MILE,
        "travelTimeInSeconds": seconds,
    }


def answering(*routes: dict[str, Any]) -> Handler:
    return lambda request: httpx.Response(200, json={"routes": list(routes)})


def failing(status: int, code: str | None = None) -> Handler:
    body = {"detailedError": {"code": code, "message": "details"}} if code else {}
    return lambda request: httpx.Response(status, json=body)


class Recorder:
    """Answers with one route and keeps the request it was sent."""

    request: httpx.Request

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.request = request
        return httpx.Response(200, json={"routes": [tomtom_route()]})


def test_asks_for_a_truck_route_between_the_two_places() -> None:
    sent = Recorder()

    router_answering(sent).find_routes(REQUEST, alternatives=2)

    assert sent.request.method == "GET"
    assert sent.request.url.path == (
        "/routing/1/calculateRoute/41.140000,-104.820200:40.760800,-111.891000/json"
    )
    params = sent.request.url.params
    assert params["key"] == API_KEY
    assert params["travelMode"] == "truck"
    assert params["vehicleCommercial"] == "true"
    assert params["maxAlternatives"] == "2"
    assert params["routeRepresentation"] == "encodedPolyline"
    assert params.get_list("extendedRouteRepresentation") == ["distance", "travelTime"]


def test_sends_the_vehicle_weight_in_kilograms() -> None:
    sent = Recorder()
    router_answering(sent).find_routes(REQUEST)
    assert sent.request.url.params["vehicleWeight"] == "34927"  # 77,000 lb


def test_sends_the_departure_time_in_utc() -> None:
    sent = Recorder()
    mountain_time = timezone(timedelta(hours=-7))
    leaving = datetime(2026, 12, 22, 18, 30, tzinfo=mountain_time)

    router_answering(sent).find_routes(RouteRequest(CHEYENNE, SALT_LAKE_CITY, 77_000, leaving))

    assert sent.request.url.params["departAt"] == "2026-12-23T01:30:00Z"


def test_leaves_the_departure_time_out_when_there_is_none() -> None:
    sent = Recorder()
    router_answering(sent).find_routes(REQUEST)
    assert "departAt" not in sent.request.url.params


def test_a_departure_time_without_a_time_zone_is_rejected() -> None:
    with pytest.raises(ValueError, match="time zone"):
        RouteRequest(CHEYENNE, SALT_LAKE_CITY, 77_000, datetime(2026, 12, 22, 18, 30))


def test_areas_to_avoid_are_posted_as_rectangles() -> None:
    sent = Recorder()
    area = Area(south=41.33, west=-108.98, north=41.96, east=-108.12)

    router_answering(sent).find_routes(REQUEST, avoid=[area])

    assert sent.request.method == "POST"
    assert sent.request.url.params["travelMode"] == "truck"
    assert json.loads(sent.request.content) == {
        "avoidAreas": {
            "rectangles": [
                {
                    "southWestCorner": {"latitude": 41.33, "longitude": -108.98},
                    "northEastCorner": {"latitude": 41.96, "longitude": -108.12},
                }
            ]
        }
    }


def test_reads_the_shape_length_and_driving_time_of_a_route() -> None:
    [route] = router_answering(answering(tomtom_route(miles=60, seconds=3600))).find_routes(REQUEST)

    assert route.points == tuple(POINTS)  # exact: these points survive five decimal places
    assert route.total_miles == pytest.approx(60)
    assert route.travel_seconds == 3600
    # Without marks along the way the pace is even.
    assert route.seconds == pytest.approx((0, 900, 1800, 2700, 3600))


def test_uses_the_distance_and_time_marks_along_the_route() -> None:
    slow_start = [mark(0, 0, 0), mark(2, 30, 2400), mark(4, 60, 3600)]

    [route] = router_answering(answering(tomtom_route(progress=slow_start))).find_routes(REQUEST)

    assert route.miles == pytest.approx((0, 15, 30, 45, 60))
    assert route.seconds == pytest.approx((0, 1200, 2400, 3000, 3600))


@pytest.mark.parametrize(
    "progress",
    [
        [],
        [mark(0, 0, 0)],
        [mark(0, 0, 0), mark(2, 30, 2400)],  # stops before the end
        [mark(1, 15, 900), mark(4, 60, 3600)],  # starts after the origin
        [mark(0, 0, 0), mark(3, 45, 2400), mark(2, 30, 3000), mark(4, 60, 3600)],  # out of order
        [mark(0, 0, 0), mark(2, 30, 4000), mark(4, 60, 3600)],  # time runs backwards
        [mark(0, 0, 0), mark(3, 30, 1800), mark(2, 30, 1800), mark(4, 60, 3600)],  # steps back
        [mark(0, 0, 0), mark(2, 30, 1800), mark(2, 30, 1800), mark(4, 60, 3600)],  # repeats a point
        [mark(0, 0, 0), {"pointIndex": 4}],  # fields missing
        "not a list",
    ],
)
def test_marks_that_make_no_sense_are_ignored(progress: Any) -> None:
    [route] = router_answering(answering(tomtom_route(progress=progress))).find_routes(REQUEST)

    assert route.total_miles == pytest.approx(60)
    assert route.seconds == pytest.approx((0, 900, 1800, 2700, 3600))


def test_returns_routes_in_the_order_given() -> None:
    answer = answering(tomtom_route(miles=60), tomtom_route(miles=75), tomtom_route(miles=90))

    routes = router_answering(answer).find_routes(REQUEST, alternatives=2)

    assert [route.total_miles for route in routes] == pytest.approx([60, 75, 90])


@pytest.mark.parametrize("code", ["MAP_MATCHING_FAILURE", "NO_ROUTE_FOUND"])
def test_places_that_cannot_be_joined_mean_no_route(code: str) -> None:
    with pytest.raises(NoRouteFound):
        router_answering(failing(400, code)).find_routes(REQUEST)


def test_an_answer_without_routes_means_no_route() -> None:
    with pytest.raises(NoRouteFound):
        router_answering(answering()).find_routes(REQUEST)


def test_a_route_of_no_length_means_the_two_places_are_the_same() -> None:
    with pytest.raises(NoRouteFound, match="same place"):
        router_answering(answering(tomtom_route(miles=0, seconds=0))).find_routes(REQUEST)


@pytest.mark.parametrize(
    ("handler", "message"),
    [
        (failing(401, "Unauthorized"), "rejected the API key"),
        (failing(403, "Forbidden"), "rejected the API key"),
        (failing(429), "too many requests"),
        (failing(400, "BAD_INPUT"), "HTTP 400, BAD_INPUT"),
        (failing(500), "HTTP 500"),
        (failing(503), "HTTP 503"),
        (lambda request: httpx.Response(200, text="<html>not json</html>"), "could not be read"),
        (lambda request: httpx.Response(200, json={"unexpected": True}), "could not be read"),
        (answering({"summary": {"lengthInMeters": 5}, "legs": []}), "could not be read"),
        (answering({**tomtom_route(), "legs": [{"encodedPolyline": "_p~"}]}), "could not be read"),
    ],
)
def test_provider_trouble_is_reported_as_unavailable(handler: Handler, message: str) -> None:
    with pytest.raises(RoutingUnavailable, match=message):
        router_answering(handler).find_routes(REQUEST)


def timing_out(request: httpx.Request) -> httpx.Response:
    raise httpx.ReadTimeout("timed out", request=request)


def refusing_connection(request: httpx.Request) -> httpx.Response:
    raise httpx.ConnectError("connection refused", request=request)


@pytest.mark.parametrize(
    ("handler", "message"),
    [(timing_out, "took too long"), (refusing_connection, "could not be reached")],
)
def test_network_trouble_is_reported_as_unavailable(handler: Handler, message: str) -> None:
    with pytest.raises(RoutingUnavailable, match=message):
        router_answering(handler).find_routes(REQUEST)


@pytest.mark.parametrize(
    "handler",
    [
        timing_out,
        refusing_connection,
        failing(401, "Unauthorized"),
        failing(400, "MAP_MATCHING_FAILURE"),
        failing(500),
        lambda request: httpx.Response(200, text="<html>not json</html>"),
        # A failing answer that repeats the request URL, key included.
        lambda request: httpx.Response(500, json={"detailedError": {"code": str(request.url)}}),
    ],
)
def test_errors_never_carry_the_api_key(handler: Handler) -> None:
    with pytest.raises(RoutingError) as caught:
        router_answering(handler).find_routes(REQUEST)

    error = caught.value
    assert API_KEY not in str(error)
    assert API_KEY not in repr(error)
    # The HTTP client's own error names the full URL, so it must not be chained.
    assert error.__cause__ is None
    assert error.__context__ is None or error.__suppress_context__


def test_a_missing_key_is_reported_before_any_request() -> None:
    with pytest.raises(RoutingUnavailable, match="TOMTOM_API_KEY"):
        TomTomRouter("")


def test_the_key_comes_from_settings(settings: Any) -> None:
    settings.TOMTOM_API_KEY = ""
    with pytest.raises(RoutingUnavailable, match="TOMTOM_API_KEY"):
        TomTomRouter.from_settings()

    settings.TOMTOM_API_KEY = API_KEY
    assert isinstance(TomTomRouter.from_settings(), TomTomRouter)


@pytest.mark.parametrize("logger_name", ["httpx", "httpcore"])
def test_the_http_client_does_not_log_request_urls(logger_name: str) -> None:
    # It logs each URL at INFO, and TomTom URLs contain the key.
    assert logging.getLogger(logger_name).getEffectiveLevel() >= logging.WARNING
