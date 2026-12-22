from datetime import UTC, datetime, timedelta

import pytest

from planner import plan as plan_module
from planner.domain.geo import MILES_PER_DEGREE
from planner.domain.recommendation import Criterion
from planner.domain.risk import RiskLevel
from planner.domain.route import Route
from planner.plan import Plan, build_plan
from planner.routing.options import RouteOptions
from tests.support import CALM, FakeWeather, miles_east, northbound, windy

DEPARTURE = datetime(2026, 12, 23, 6, 0, tzinfo=UTC)
LOW, NO_TRAVEL = RiskLevel.LOW, RiskLevel.NO_TRAVEL


def route(miles: float = 120, miles_to_the_east: float = 0, mph: float = 60) -> Route:
    return northbound(miles=miles, lon=-100 + miles_east(miles_to_the_east), mph=mph)


def plan_for(
    *routes: Route,
    weather: FakeWeather | None = None,
    departure: datetime = DEPARTURE,
    load_lb: float = 42_000,
    interval_miles: float | None = None,
    generated: int = 0,
) -> Plan:
    return build_plan(
        RouteOptions(tuple(routes), generated),
        weather or FakeWeather(),
        departure=departure,
        load_lb=load_lb,
        interval_miles=interval_miles,
    )


def levels(plan: Plan, route_index: int = 0) -> list[RiskLevel | None]:
    return [
        assessed.assessment.level if assessed.assessment else None
        for assessed in plan.routes[route_index].checkpoints
    ]


@pytest.mark.parametrize(
    ("route_miles", "interval"),
    [((100, 400), 10), ((160, 600), 25), ((600, 160), 25), ((510, 900), 50)],
)
def test_the_default_interval_follows_the_shortest_route(
    route_miles: tuple[float, float], interval: int
) -> None:
    plan = plan_for(route(route_miles[0]), route(route_miles[1], miles_to_the_east=40))
    assert plan.interval_miles == interval


def test_a_chosen_interval_is_used_for_every_route() -> None:
    plan = plan_for(route(120), route(200, miles_to_the_east=40), interval_miles=50)

    assert plan.interval_miles == 50
    assert [a.checkpoint.mile for a in plan.routes[0].checkpoints] == pytest.approx(
        [0, 50, 100, 120]
    )
    assert [a.checkpoint.mile for a in plan.routes[1].checkpoints] == pytest.approx(
        [0, 50, 100, 150, 200]
    )


def test_a_chosen_interval_that_fits_is_not_widened() -> None:
    plan = plan_for(route(120), route(200, miles_to_the_east=40), interval_miles=10)

    assert plan.interval_miles == 10
    assert plan.interval_widened_from is None


@pytest.mark.parametrize(
    ("most_checkpoints", "used"),
    [
        (34, 10),  # 13 + 21 checkpoints at 10 miles: exactly the limit
        (33, 25),  # one too many, so 25 miles: 6 + 9
        (15, 25),
        (14, 50),  # 4 + 5
        (9, 50),
        (5, 50),  # the widest choice is used however many it needs
    ],
)
def test_an_interval_too_fine_for_the_trip_is_widened_to_the_next_that_fits(
    monkeypatch: pytest.MonkeyPatch, most_checkpoints: int, used: int
) -> None:
    monkeypatch.setattr(plan_module, "MAX_CHECKPOINTS", most_checkpoints)

    plan = plan_for(route(120), route(200, miles_to_the_east=40), interval_miles=10)

    assert plan.interval_miles == used
    assert plan.interval_widened_from == (None if used == 10 else 10)
    assert plan.routes[0].checkpoints[1].checkpoint.mile == pytest.approx(used)


def test_the_default_interval_is_widened_too_and_says_what_it_was(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(plan_module, "MAX_CHECKPOINTS", 13)

    # By default every 10 miles: 13 + 15 checkpoints. Every 25 miles: 6 + 7.
    plan = plan_for(route(120), route(140, miles_to_the_east=40))

    assert plan.interval_miles == 25
    assert plan.interval_widened_from == 10


def test_a_coast_to_coast_trip_stays_within_the_weather_budget() -> None:
    weather = FakeWeather()
    routes = [route(2_700, miles_to_the_east=40 * index) for index in range(3)]

    plan = plan_for(*routes, weather=weather, interval_miles=10)

    assert plan.interval_miles == 25
    assert plan.interval_widened_from == 10
    assert len(weather.requests[0][0]) <= plan_module.MAX_CHECKPOINTS


def test_one_weather_request_covers_every_checkpoint_of_every_route() -> None:
    weather = FakeWeather()

    plan = plan_for(
        route(120), route(200, miles_to_the_east=40), weather=weather, interval_miles=50
    )

    [(points, _, _)] = weather.requests
    expected = [a.checkpoint.location for planned in plan.routes for a in planned.checkpoints]
    assert points == expected
    assert len(points) == 4 + 5


@pytest.mark.parametrize(
    ("minutes_past_six", "hours"),
    [
        (0, 3),  # 06:00 to 08:00 needs the hours labelled 06, 07 and 08
        (20, 4),  # 06:20 to 08:20 runs into the hour labelled 09
        (59, 4),
    ],
)
def test_the_weather_request_spans_departure_to_the_last_arrival(
    minutes_past_six: int, hours: int
) -> None:
    weather = FakeWeather()

    plan_for(
        route(120, mph=60),
        weather=weather,
        departure=DEPARTURE + timedelta(minutes=minutes_past_six),
    )

    [(_, first_hour, asked_hours)] = weather.requests
    assert first_hour == DEPARTURE
    assert asked_hours == hours


def test_weather_is_read_for_the_arrival_time_not_the_departure_time() -> None:
    # Calm until 07:00, then a gale everywhere. The truck covers a mile a minute.
    def gale_from_seven(place, hour_end):
        return windy(60) if hour_end > DEPARTURE + timedelta(hours=1) else CALM

    plan = plan_for(route(120, mph=60), weather=FakeWeather(gale_from_seven), interval_miles=25)

    # Miles 0, 25 and 50 are reached by 07:00; miles 75, 100 and 120 after it.
    assert levels(plan) == [LOW, LOW, LOW, NO_TRAVEL, NO_TRAVEL, NO_TRAVEL]


def test_weather_is_read_for_each_checkpoint_place() -> None:
    fifty_miles_north = 40 + 50 / MILES_PER_DEGREE

    def gale_in_the_north(place, hour_end):
        return windy(60) if place[0] > fifty_miles_north else CALM

    plan = plan_for(route(100), weather=FakeWeather(gale_in_the_north), interval_miles=25)

    assert levels(plan) == [LOW, LOW, LOW, NO_TRAVEL, NO_TRAVEL]


@pytest.mark.parametrize(
    ("load_lb", "level"), [(30_000, RiskLevel.SEVERE), (30_001, RiskLevel.NO_TRAVEL)]
)
def test_the_load_weight_is_applied_to_every_checkpoint(load_lb: float, level: RiskLevel) -> None:
    plan = plan_for(route(100), weather=FakeWeather(lambda *_: windy(46)), load_lb=load_lb)

    assert set(levels(plan)) == {level}
    assert plan.load_lb == load_lb


def test_checkpoints_past_the_forecast_have_no_risk_level() -> None:
    def nothing_after_seven(place, hour_end):
        return CALM if hour_end <= DEPARTURE + timedelta(hours=1) else None

    plan = plan_for(route(120), weather=FakeWeather(nothing_after_seven), interval_miles=25)

    assert levels(plan) == [LOW, LOW, LOW, None, None, None]
    risk = plan.routes[0].risk
    assert risk.unknown_miles == pytest.approx(120 - 62.5)
    assert risk.miles_by_level[LOW] == pytest.approx(62.5)
    assert plan.routes[0].checkpoints[-1].weather is None


def test_each_checkpoint_stands_for_the_road_halfway_to_its_neighbours() -> None:
    plan = plan_for(route(120), interval_miles=50)

    checkpoints = plan.routes[0].checkpoints
    assert [a.from_mile for a in checkpoints] == pytest.approx([0, 25, 75, 110])
    assert [a.to_mile for a in checkpoints] == pytest.approx([25, 75, 110, 120])


def test_route_risk_adds_up_the_checkpoint_stretches() -> None:
    fifty_miles_north = 40 + 50 / MILES_PER_DEGREE
    weather = FakeWeather(lambda place, _: windy(60) if place[0] > fifty_miles_north else CALM)

    risk = plan_for(route(100), weather=weather, interval_miles=25).routes[0].risk

    assert risk.miles_by_level[LOW] == pytest.approx(62.5)
    assert risk.no_travel_miles == pytest.approx(37.5)
    assert risk.total_miles == pytest.approx(100)
    assert risk.travel_seconds == pytest.approx(6000)
    assert not risk.is_travel_advised


def test_the_safer_route_is_recommended_over_the_faster_one() -> None:
    fast, slow = route(100, mph=65), route(100, miles_to_the_east=40, mph=50)
    # Strong wind along the fast route only.
    weather = FakeWeather(lambda place, _: windy(47) if place[1] < -99.9 else CALM)

    plan = plan_for(fast, slow, weather=weather, load_lb=20_000)

    assert plan.ranking.recommended == 1
    assert plan.ranking.order == (1, 0)
    assert plan.ranking.decided_by is Criterion.SEVERE_MILES


def test_generated_routes_are_marked() -> None:
    plan = plan_for(route(100), route(100, 40), route(100, 80), generated=1)
    assert [planned.generated for planned in plan.routes] == [False, False, True]


def test_the_plan_keeps_the_routes_in_the_order_given() -> None:
    first, second = route(100), route(150, miles_to_the_east=40)
    plan = plan_for(first, second)

    assert [planned.route for planned in plan.routes] == [first, second]
    assert plan.departure == DEPARTURE
