from datetime import datetime, timedelta
from typing import Any

import pytest
from django.utils import timezone
from rest_framework.test import APIClient

from planner import plan as plan_module
from planner import providers, views
from planner.places import Place, PlaceSearchUnavailable
from planner.routing.base import NoRouteFound, RoutingUnavailable
from planner.routing.options import RouteOptions
from planner.weather.base import WeatherUnavailable
from tests.support import FakeWeather, miles_east, northbound, windy

CHEYENNE = {"lat": 41.14, "lon": -104.82}
SALT_LAKE_CITY = {"lat": 40.76, "lon": -111.89}
ROUTES = RouteOptions(
    (northbound(miles=100), northbound(miles=120, lon=-100 + miles_east(40))), generated=0
)


def trip(**changes: Any) -> dict[str, Any]:
    details = {
        "origin": CHEYENNE,
        "destination": SALT_LAKE_CITY,
        "departure": (timezone.now() + timedelta(hours=2)).isoformat(),
        "load_lb": 42_000,
    }
    details.update(changes)
    return {name: value for name, value in details.items() if value is not ...}


@pytest.fixture
def client() -> APIClient:
    return APIClient()


@pytest.fixture
def services(monkeypatch: pytest.MonkeyPatch) -> dict[str, Any]:
    """Replaces routing and weather with fakes and records what routing was asked."""
    used: dict[str, Any] = {"weather": FakeWeather(), "route_requests": []}

    def route_options(origin, destination, load_lb, departure) -> RouteOptions:
        used["route_requests"].append((origin, destination, load_lb, departure))
        return ROUTES

    monkeypatch.setattr(providers, "route_options", route_options)
    monkeypatch.setattr(providers, "weather", lambda: used["weather"])
    return used


def fail_with(monkeypatch: pytest.MonkeyPatch, name: str, error: Exception) -> None:
    def fail(*args: Any, **kwargs: Any) -> None:
        raise error

    monkeypatch.setattr(providers, name, fail)


def test_a_plan_has_routes_checkpoints_and_a_recommendation(client, services) -> None:
    response = client.post("/api/plan/", trip(), format="json")

    assert response.status_code == 200
    plan = response.json()
    assert [route["id"] for route in plan["routes"]] == ["route-1", "route-2"]
    assert plan["recommendation"]["status"] == "recommended"
    assert plan["recommendation"]["route_id"] == "route-1"  # both calm, so the faster one
    assert plan["interval_miles"] == 10
    assert plan["routes"][0]["checkpoints"][0]["risk"]["level"] == "low"
    assert plan["routes"][0]["stretches"][0]["path"][0] == [-100.0, 40.0]


def test_the_trip_details_reach_routing_and_weather(client, services) -> None:
    departure = timezone.now().replace(microsecond=0) + timedelta(hours=3)

    client.post("/api/plan/", trip(departure=departure.isoformat(), load_lb=30_500), format="json")

    assert services["route_requests"] == [((41.14, -104.82), (40.76, -111.89), 30_500.0, departure)]
    [(points, first_hour, _)] = services["weather"].requests
    assert first_hour == departure.replace(minute=0, second=0)
    assert len(points) == 11 + 13  # checkpoints every 10 miles on both routes


def test_the_load_changes_the_risk(client, services) -> None:
    services["weather"] = FakeWeather(lambda *_: windy(46))

    light = client.post("/api/plan/", trip(load_lb=30_000), format="json").json()
    heavy = client.post("/api/plan/", trip(load_lb=30_001), format="json").json()

    assert light["routes"][0]["risk"]["worst_level"] == "severe"
    assert light["recommendation"]["status"] == "recommended"
    assert heavy["routes"][0]["risk"]["worst_level"] == "no_travel"
    assert heavy["recommendation"]["status"] == "do_not_travel"


@pytest.mark.parametrize("interval", [10, 25, 50])
def test_the_sampling_interval_can_be_chosen(client, services, interval: int) -> None:
    plan = client.post("/api/plan/", trip(interval_miles=interval), format="json").json()

    assert plan["interval_miles"] == interval
    assert plan["interval_widened_from"] is None
    assert plan["routes"][0]["checkpoints"][1]["mile"] == interval


def test_the_plan_says_when_the_interval_had_to_be_widened(client, services, monkeypatch) -> None:
    monkeypatch.setattr(plan_module, "MAX_CHECKPOINTS", 12)

    plan = client.post("/api/plan/", trip(interval_miles=10), format="json").json()

    assert plan["interval_miles"] == 25
    assert plan["interval_widened_from"] == 10


def test_a_departure_up_to_an_hour_ago_is_accepted(client, services) -> None:
    just_left = (timezone.now() - timedelta(minutes=50)).isoformat()
    assert client.post("/api/plan/", trip(departure=just_left), format="json").status_code == 200


def in_hours(hours: float) -> str:
    return (timezone.now() + timedelta(hours=hours)).isoformat()


@pytest.mark.parametrize(
    ("changes", "field"),
    [
        ({"origin": ...}, "origin"),
        ({"destination": ...}, "destination"),
        ({"departure": ...}, "departure"),
        ({"load_lb": ...}, "load_lb"),
        ({"origin": {"lat": 90.1, "lon": 0}}, "origin"),
        ({"origin": {"lat": 41.14, "lon": -180.1}}, "origin"),
        ({"destination": {"lat": "north", "lon": 0}}, "destination"),
        ({"destination": {"lat": 41.14}}, "destination"),
        ({"origin": {"lat": "nan", "lon": 0}}, "origin"),
        ({"departure": "tomorrow"}, "departure"),
        ({"departure": "2026-12-23T06:00:00"}, "departure"),  # no time zone
        ({"load_lb": -1}, "load_lb"),
        ({"load_lb": 100_001}, "load_lb"),
        ({"load_lb": "heavy"}, "load_lb"),
        ({"load_lb": "inf"}, "load_lb"),
        ({"interval_miles": 15}, "interval_miles"),
    ],
)
def test_an_invalid_trip_is_refused_and_the_field_is_named(
    client, services, changes: dict[str, Any], field: str
) -> None:
    response = client.post("/api/plan/", trip(**changes), format="json")

    assert response.status_code == 400
    error = response.json()["error"]
    assert error["code"] == "invalid_request"
    assert list(error["fields"]) == [field]
    assert services["route_requests"] == []


@pytest.mark.parametrize(("hours", "ok"), [(-1.1, False), (-0.9, True), (167, True), (169, False)])
def test_the_departure_must_be_recent_or_within_a_week(
    client, services, hours: float, ok: bool
) -> None:
    response = client.post("/api/plan/", trip(departure=in_hours(hours)), format="json")
    assert response.status_code == (200 if ok else 400)


def test_a_body_that_is_not_json_is_refused(client, services) -> None:
    response = client.post("/api/plan/", "{not json", content_type="application/json")

    assert response.status_code == 400
    assert response.json()["error"]["code"] == "parse_error"


@pytest.mark.parametrize(
    ("failing", "error", "status", "code"),
    [
        ("route_options", NoRouteFound("No truck route was found."), 422, "no_route"),
        ("route_options", RoutingUnavailable("Routing is down."), 503, "routing_unavailable"),
        ("weather", WeatherUnavailable("Weather is down."), 503, "weather_unavailable"),
        ("route_options", RuntimeError("secret detail"), 500, "server_error"),
    ],
)
def test_trouble_is_reported_in_one_error_shape(
    client, services, monkeypatch, failing: str, error: Exception, status: int, code: str
) -> None:
    fail_with(monkeypatch, failing, error)

    response = client.post("/api/plan/", trip(), format="json")

    assert response.status_code == status
    body = response.json()
    assert body["error"]["code"] == code
    assert set(body["error"]) == {"code", "message"}
    assert "secret detail" not in body["error"]["message"]
    if status != 500:
        assert body["error"]["message"] == str(error)


def test_weather_trouble_after_routing_is_reported(client, services) -> None:
    def no_weather(place, hour_end):
        raise WeatherUnavailable("The weather service took too long to answer.")

    services["weather"] = FakeWeather(no_weather)

    response = client.post("/api/plan/", trip(), format="json")

    assert response.status_code == 503
    assert response.json() == {
        "error": {
            "code": "weather_unavailable",
            "message": "The weather service took too long to answer.",
        }
    }


def test_the_plan_can_only_be_posted(client, services) -> None:
    response = client.get("/api/plan/")

    assert response.status_code == 405
    assert response.json()["error"]["code"] == "method_not_allowed"


def test_one_address_can_only_ask_for_so_many_plans_a_minute(client, services, monkeypatch) -> None:
    monkeypatch.setattr(views.PlanThrottle, "THROTTLE_RATES", {"plan": "2/min"})

    statuses = [client.post("/api/plan/", trip(), format="json").status_code for _ in range(3)]

    assert statuses == [200, 200, 429]
    refused = client.post("/api/plan/", trip(), format="json")
    assert refused.json()["error"]["code"] == "throttled"
    assert "Retry-After" in refused.headers


def spoofed_statuses(client, proxies: int | None, settings) -> list[int]:
    """Three plans in a row, each claiming to come from a different address."""
    settings.REST_FRAMEWORK = {**settings.REST_FRAMEWORK, "NUM_PROXIES": proxies}
    return [
        client.post(
            "/api/plan/",
            trip(),
            format="json",
            # What the host's proxy would send on: the caller's own header, then
            # the address the proxy really heard from.
            headers={"X-Forwarded-For": f"198.51.100.{attempt}, 203.0.113.7"},
        ).status_code
        for attempt in range(3)
    ]


def test_a_made_up_forwarding_header_does_not_dodge_the_limit_behind_one_proxy(
    client, services, monkeypatch, settings
) -> None:
    monkeypatch.setattr(views.PlanThrottle, "THROTTLE_RATES", {"plan": "2/min"})

    assert spoofed_statuses(client, 1, settings) == [200, 200, 429]


def test_without_a_proxy_count_the_whole_forwarding_header_is_the_caller(
    client, services, monkeypatch, settings
) -> None:
    # The framework's behaviour that makes DJANGO_NUM_PROXIES matter when hosted.
    monkeypatch.setattr(views.PlanThrottle, "THROTTLE_RATES", {"plan": "2/min"})

    assert spoofed_statuses(client, None, settings) == [200, 200, 200]


def test_places_are_found_for_the_text_typed(client, monkeypatch) -> None:
    asked: list[str] = []

    def search(text: str) -> list[Place]:
        asked.append(text)
        return [Place("Cheyenne, WY", (41.14024, -104.8188))]

    monkeypatch.setattr(providers, "search_places", search)

    response = client.get("/api/places/", {"q": "  chey "})

    assert response.status_code == 200
    assert response.json() == {
        "places": [{"label": "Cheyenne, WY", "lat": 41.14024, "lon": -104.8188}]
    }
    assert asked == ["chey"]


@pytest.mark.parametrize("params", [{}, {"q": ""}, {"q": "c"}, {"q": " c "}, {"q": "x" * 201}])
def test_place_text_must_be_two_to_two_hundred_characters(client, monkeypatch, params) -> None:
    fail_with(monkeypatch, "search_places", AssertionError("must not search"))

    response = client.get("/api/places/", params)

    assert response.status_code == 400
    assert list(response.json()["error"]["fields"]) == ["q"]


def test_place_search_trouble_is_reported(client, monkeypatch) -> None:
    fail_with(monkeypatch, "search_places", PlaceSearchUnavailable("The place search failed."))

    response = client.get("/api/places/", {"q": "chey"})

    assert response.status_code == 503
    assert response.json() == {
        "error": {"code": "places_unavailable", "message": "The place search failed."}
    }


@pytest.mark.parametrize("path", ["/api/nothing-here/", "/elsewhere"])
def test_an_unknown_address_is_reported_in_the_same_shape(client, path: str) -> None:
    response = client.get(path)

    assert response.status_code == 404
    assert response.json() == {"error": {"code": "not_found", "message": "Not found."}}


def test_departure_is_understood_in_any_time_zone(client, services) -> None:
    moment = timezone.now().replace(microsecond=0) + timedelta(hours=2)
    in_denver = moment.astimezone(timezone.get_fixed_timezone(-7 * 60)).isoformat()

    plan = client.post("/api/plan/", trip(departure=in_denver), format="json").json()

    assert datetime.fromisoformat(plan["departure"]) == moment
    assert plan["departure"].endswith("Z")


def test_a_heatmap_has_a_grid_of_places_each_with_49_hourly_scores(client, services) -> None:
    services["weather"].rule = lambda point, label: windy(40)

    response = client.post("/api/heatmap/", trip(), format="json")

    assert response.status_code == 200
    heatmap = response.json()
    assert heatmap["hours"] == 48
    assert heatmap["load_lb"] == 42_000
    assert heatmap["cell_degrees"] in (0.1, 0.25, 0.5)
    assert 1 <= len(heatmap["cells"]) <= 120
    # 40 mph gusts with a 42,000 lb load are the middle of Severe, as on the route.
    assert all(cell["scores"] == [3.5] * 49 for cell in heatmap["cells"])
    assert all(39 < cell["lat"] < 43 and -101 < cell["lon"] < -98 for cell in heatmap["cells"])


def test_the_heatmap_covers_every_route_option_not_only_the_first(client, services) -> None:
    heatmap = client.post("/api/heatmap/", trip(), format="json").json()

    # The second route runs 40 miles east of the first, further than the grid reaches from it.
    second_route_lon = -100 + miles_east(40)
    assert heatmap["cell_degrees"] <= 0.5
    assert any(cell["lon"] >= second_route_lon for cell in heatmap["cells"])
    assert any(cell["lon"] <= -100 for cell in heatmap["cells"])
    assert any(cell["lat"] > 41.5 for cell in heatmap["cells"])  # the longer route's far end


def test_the_heatmap_is_built_around_the_same_routes_as_the_plan(client, services) -> None:
    details = trip()

    client.post("/api/plan/", details, format="json")
    client.post("/api/heatmap/", details, format="json")

    assert len(services["route_requests"]) == 2
    assert services["route_requests"][0] == services["route_requests"][1]


def test_the_heatmap_ignores_the_checkpoint_spacing_the_plan_takes(client, services) -> None:
    response = client.post("/api/heatmap/", trip(interval_miles=50), format="json")

    assert response.status_code == 200


@pytest.mark.parametrize(
    ("changes", "field"),
    [
        ({"origin": ...}, "origin"),
        ({"destination": {"lat": 91, "lon": 0}}, "destination"),
        ({"departure": "2026-12-23T06:00:00"}, "departure"),
        ({"load_lb": -1}, "load_lb"),
    ],
)
def test_a_heatmap_request_is_checked_like_a_plan_request(client, services, changes, field) -> None:
    response = client.post("/api/heatmap/", trip(**changes), format="json")

    assert response.status_code == 400
    assert response.json()["error"]["code"] == "invalid_request"
    assert field in response.json()["error"]["fields"]
    assert services["weather"].requests == []


def test_heatmap_failures_use_the_same_error_shape(client, services, monkeypatch) -> None:
    def fail(*args: Any, **kwargs: Any) -> None:
        raise WeatherUnavailable("The weather service is busy. Try again in a minute.")

    services["weather"].hourly = fail
    busy = client.post("/api/heatmap/", trip(), format="json")
    assert busy.status_code == 503
    assert busy.json()["error"]["code"] == "weather_unavailable"

    fail_with(monkeypatch, "route_options", NoRouteFound("No truck route was found."))
    lost = client.post("/api/heatmap/", trip(), format="json")
    assert lost.status_code == 422
    assert lost.json()["error"]["code"] == "no_route"


def test_one_address_can_only_ask_for_so_many_heatmaps_a_minute(
    client, services, monkeypatch
) -> None:
    monkeypatch.setattr(views.HeatmapThrottle, "THROTTLE_RATES", {"heatmap": "1/min"})

    statuses = [client.post("/api/heatmap/", trip(), format="json").status_code for _ in range(2)]

    assert statuses == [200, 429]
    # The plan has its own allowance.
    assert client.post("/api/plan/", trip(), format="json").status_code == 200


def test_the_heatmap_can_only_be_posted(client, services) -> None:
    assert client.get("/api/heatmap/").status_code == 405
