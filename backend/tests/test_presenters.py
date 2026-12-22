import json
from datetime import UTC, datetime, timedelta, timezone
from typing import Any

import pytest

from planner.domain.geo import MILES_PER_DEGREE
from planner.domain.risk import Weather
from planner.places import Place
from planner.plan import build_plan
from planner.presenters import places_to_json, plan_to_json
from planner.routing.options import RouteOptions
from tests.support import CALM, FakeWeather, miles_east, northbound, windy

DEPARTURE = datetime(2026, 12, 23, 6, 0, tzinfo=UTC)
WEST = northbound(miles=100, mph=60)
EAST = northbound(miles=120, lon=-100 + miles_east(40), mph=60)
FIFTY_MILES_NORTH = 40 + 50 / MILES_PER_DEGREE


def presented(
    weather: FakeWeather | None = None, generated: int = 0, departure: datetime = DEPARTURE
) -> dict[str, Any]:
    plan = build_plan(
        RouteOptions((WEST, EAST), generated),
        weather or FakeWeather(),
        departure=departure,
        load_lb=42_000,
        interval_miles=25,
    )
    return plan_to_json(plan)


def gale_on_the_west_route(place, hour_end) -> Weather:
    return windy(60) if place[1] < -99.9 and place[0] > FIFTY_MILES_NORTH else CALM


def test_the_plan_is_plain_json() -> None:
    assert json.loads(json.dumps(presented())) == presented()


def test_trip_details_are_echoed_with_times_in_utc() -> None:
    mountain_time = timezone(timedelta(hours=-7))
    result = presented(departure=datetime(2026, 12, 22, 23, 0, tzinfo=mountain_time))

    assert result["departure"] == "2026-12-23T06:00:00Z"
    assert result["load_lb"] == 42_000
    assert result["interval_miles"] == 25
    assert result["interval_widened_from"] is None


def test_each_route_has_an_id_its_length_and_its_times() -> None:
    west, east = presented(generated=1)["routes"]

    assert (west["id"], east["id"]) == ("route-1", "route-2")
    assert (west["generated"], east["generated"]) == (False, True)
    assert west["distance_miles"] == 100.0
    assert west["travel_seconds"] == 6000
    assert west["arrival"] == "2026-12-23T07:40:00Z"
    assert east["distance_miles"] == 120.0


def test_route_risk_lists_the_miles_at_every_level() -> None:
    risk = presented(FakeWeather(gale_on_the_west_route))["routes"][0]["risk"]

    assert risk == {
        "worst_level": "no_travel",
        "average": 1.5,  # 37.5 of 100 miles at level 4
        "travel_advised": False,
        "miles": {
            "low": 62.5,
            "moderate": 0.0,
            "high": 0.0,
            "severe": 0.0,
            "no_travel": 37.5,
            "no_forecast": 0.0,
        },
    }


def test_a_checkpoint_carries_its_place_arrival_weather_and_risk() -> None:
    weather = FakeWeather(lambda *_: Weather(46.04, 0.2512, 0.5, wind_speed_mph=31.26))

    checkpoint = presented(weather)["routes"][0]["checkpoints"][1]

    assert checkpoint == {
        "mile": 25.0,
        "lat": pytest.approx(40 + 25 / MILES_PER_DEGREE, abs=1e-5),
        "lon": -100.0,
        "eta": "2026-12-23T06:25:00Z",
        "weather": {
            "wind_gust_mph": 46.0,
            "wind_speed_mph": 31.3,
            "rain_in_per_hr": 0.251,
            "snow_in_per_hr": 0.5,
        },
        "risk": {
            "level": "no_travel",
            "wind": "no_travel",
            "rain": "high",
            "snow": "moderate",
            "raised_by_load": True,
        },
    }


def test_a_checkpoint_without_a_forecast_has_no_weather_and_no_risk() -> None:
    result = presented(FakeWeather(lambda *_: None))
    route = result["routes"][0]

    assert route["checkpoints"][0]["weather"] is None
    assert route["checkpoints"][0]["risk"] is None
    assert route["stretches"][0]["level"] is None
    assert route["risk"]["worst_level"] is None
    assert route["risk"]["average"] is None
    assert route["risk"]["miles"]["no_forecast"] == 100.0


def test_stretches_join_up_from_the_origin_to_the_destination() -> None:
    route = presented(FakeWeather(gale_on_the_west_route))["routes"][0]
    stretches = route["stretches"]

    assert len(stretches) == len(route["checkpoints"])
    assert [(s["from_mile"], s["to_mile"]) for s in stretches] == [
        (0.0, 12.5),
        (12.5, 37.5),
        (37.5, 62.5),
        (62.5, 87.5),
        (87.5, 100.0),
    ]
    assert [s["level"] for s in stretches] == ["low", "low", "low", "no_travel", "no_travel"]
    # Paths are [longitude, latitude] and each starts where the previous one ended.
    assert stretches[0]["path"][0] == [-100.0, 40.0]
    assert stretches[-1]["path"][-1] == [-100.0, round(40 + 100 / MILES_PER_DEGREE, 5)]
    for before, after in zip(stretches, stretches[1:], strict=False):
        assert before["path"][-1] == after["path"][0]


def test_stretch_paths_are_thinned_for_the_map() -> None:
    # The straight test route has 101 points; a straight stretch needs two.
    assert all(len(s["path"]) == 2 for s in presented()["routes"][0]["stretches"])


def test_the_recommendation_names_the_route_and_what_decided_it() -> None:
    result = presented(FakeWeather(gale_on_the_west_route))

    assert result["recommendation"] == {
        "status": "recommended",
        "route_id": "route-2",
        "decided_by": "no_travel",
        "order": ["route-2", "route-1"],
    }


def test_no_route_is_recommended_when_every_route_has_a_no_travel_checkpoint() -> None:
    recommendation = presented(FakeWeather(lambda *_: windy(60)))["recommendation"]

    assert recommendation["status"] == "do_not_travel"
    assert recommendation["route_id"] is None
    assert recommendation["order"] == ["route-1", "route-2"]


def test_no_route_is_recommended_without_any_forecast() -> None:
    recommendation = presented(FakeWeather(lambda *_: None))["recommendation"]

    assert recommendation["status"] == "no_forecast"
    assert recommendation["route_id"] is None


def test_places_are_listed_with_their_label_and_position() -> None:
    places = [Place("Cheyenne, WY", (41.140243, -104.818802)), Place("Cheyenne, OK", (35.6, -99.7))]

    assert places_to_json(places) == {
        "places": [
            {"label": "Cheyenne, WY", "lat": 41.14024, "lon": -104.8188},
            {"label": "Cheyenne, OK", "lat": 35.6, "lon": -99.7},
        ]
    }
