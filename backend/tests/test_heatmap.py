from datetime import UTC, datetime, timedelta

import pytest

from planner.domain.risk import Weather
from planner.heatmap import FORECAST_HOURS, build_heatmap
from planner.presenters import heatmap_to_json
from tests.support import CALM, FakeWeather, northbound, windy

DEPARTURE = datetime(2026, 12, 23, 13, 20, tzinfo=UTC)
ROUTES = [northbound(miles=120)]


def test_there_is_a_score_for_every_hour_from_departure_to_48_hours_later() -> None:
    heatmap = build_heatmap(ROUTES, FakeWeather(), departure=DEPARTURE, load_lb=30_000)

    assert FORECAST_HOURS == 48
    assert heatmap.cells
    for cell in heatmap.cells:
        assert (
            cell.scores == (pytest.approx(0.2),) * 49
        )  # 5 mph gusts: a fifth of the way through Low


def test_each_hour_is_rated_like_a_checkpoint_reached_at_that_moment() -> None:
    # Windy only in the hour that ends at 17:00 UTC: 16:00 to 17:00.
    def rule(point, label: datetime) -> Weather:
        return windy(40) if label == datetime(2026, 12, 23, 17, tzinfo=UTC) else CALM

    heatmap = build_heatmap(ROUTES, FakeWeather(rule), departure=DEPARTURE, load_lb=30_000)

    # Departure is 13:20, so hour 3 is 16:20 and hour 4 is 17:20.
    scores = heatmap.cells[0].scores
    assert [hour for hour, score in enumerate(scores) if score == pytest.approx(2.5)] == [3]
    assert all(score == pytest.approx(0.2) for hour, score in enumerate(scores) if hour != 3)


def test_a_departure_on_the_hour_uses_the_hour_that_ends_then() -> None:
    def rule(point, label: datetime) -> Weather:
        return windy(40) if label == datetime(2026, 12, 23, 13, tzinfo=UTC) else CALM

    on_the_hour = DEPARTURE.replace(minute=0)
    heatmap = build_heatmap(ROUTES, FakeWeather(rule), departure=on_the_hour, load_lb=30_000)

    assert heatmap.cells[0].scores[0] == pytest.approx(2.5)
    assert heatmap.cells[0].scores[1] == pytest.approx(0.2)


def test_the_load_weight_raises_the_score_as_it_does_on_the_route() -> None:
    weather = FakeWeather(lambda *_: windy(40))

    light = build_heatmap(ROUTES, weather, departure=DEPARTURE, load_lb=40_000)
    heavy = build_heatmap(ROUTES, weather, departure=DEPARTURE, load_lb=40_001)

    assert set(light.cells[0].scores) == {2.5}  # High
    assert set(heavy.cells[0].scores) == {3.5}  # Severe


def test_places_differ_and_keep_their_own_weather() -> None:
    def rule(point, label: datetime) -> Weather:
        return windy(60) if point[0] > 41 else CALM

    heatmap = build_heatmap(ROUTES, FakeWeather(rule), departure=DEPARTURE, load_lb=0)

    north = [cell for cell in heatmap.cells if cell.location[0] > 41]
    south = [cell for cell in heatmap.cells if cell.location[0] <= 41]
    assert north and south
    assert all(set(cell.scores) == {4.0} for cell in north)
    assert all(max(cell.scores) < 1 for cell in south)


def test_hours_with_no_forecast_have_no_score() -> None:
    horizon = DEPARTURE + timedelta(hours=10)
    weather = FakeWeather(lambda point, label: CALM if label <= horizon else None)

    heatmap = build_heatmap(ROUTES, weather, departure=DEPARTURE, load_lb=0)

    scores = heatmap.cells[0].scores
    assert None not in scores[:10]
    assert scores[10:] == (None,) * 39


def test_one_weather_request_covers_the_grid_and_all_the_hours() -> None:
    weather = FakeWeather()

    heatmap = build_heatmap(ROUTES, weather, departure=DEPARTURE, load_lb=0)

    assert len(weather.requests) == 1
    points, first_hour, hours = weather.requests[0]
    assert points == [cell.location for cell in heatmap.cells]
    assert first_hour == datetime(2026, 12, 23, 13, tzinfo=UTC)
    # Labels 13:00 to 14:00 two days later: the last moment, 13:20, falls in that hour.
    assert hours == 50


def test_a_departure_on_the_hour_asks_for_no_hour_it_does_not_use() -> None:
    weather = FakeWeather()

    build_heatmap(ROUTES, weather, departure=DEPARTURE.replace(minute=0), load_lb=0)

    assert weather.requests[0][2] == 49


def test_the_json_lists_each_places_scores_cut_to_one_decimal() -> None:
    def rule(point, label: datetime) -> Weather | None:
        hour = round((label - datetime(2026, 12, 23, 14, tzinfo=UTC)) / timedelta(hours=1))
        return {0: windy(30), 1: windy(44.9), 2: windy(54.9), 3: windy(60), 4: None}.get(hour, CALM)

    heatmap = build_heatmap(ROUTES, FakeWeather(rule), departure=DEPARTURE, load_lb=0)
    body = heatmap_to_json(heatmap)

    assert body["departure"] == "2026-12-23T13:20:00Z"
    assert body["load_lb"] == 0
    assert body["hours"] == 48
    assert body["cell_degrees"] == heatmap.cell_degrees
    assert len(body["cells"]) == len(heatmap.cells)
    cell = body["cells"][0]
    assert (cell["lat"], cell["lon"]) == heatmap.cells[0].location
    # 44.9 mph is 2.99 and 54.9 mph is 3.99: cut, not rounded up into the next level.
    assert cell["scores"] == [1.5, 2.9, 3.9, 4.0, None] + [0.2] * 44


def test_a_time_zone_is_required() -> None:
    with pytest.raises(ValueError):
        build_heatmap(ROUTES, FakeWeather(), departure=datetime(2026, 12, 23, 13), load_lb=0)
