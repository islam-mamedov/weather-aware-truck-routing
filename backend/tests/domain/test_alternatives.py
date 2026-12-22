import pytest

from planner.domain.alternatives import (
    MAX_BLOCK_HALF_SIZE_MILES,
    MIN_BLOCK_HALF_SIZE_MILES,
    SAME_ROAD_MILES,
    blocking_area,
    distinct_routes,
    is_near_duplicate,
    shared_fraction,
)
from planner.domain.geo import MILES_PER_DEGREE, distance_to_path_miles, haversine_miles
from planner.domain.route import Route
from tests.support import line, make_route, miles_east, northbound

ORIGIN = (40.0, -100.0)
END_LAT = 40.0 + 100 / MILES_PER_DEGREE  # 100 miles north of the origin
MAIN = northbound(miles=100)


def leaving_main_after(share: float) -> Route:
    """A 100 mile route that follows `MAIN` for a share of the way, then heads north-east."""
    turn = (40.0 + share * 100 / MILES_PER_DEGREE, -100.0)
    leg = (1 - share) * 100 / 2**0.5  # miles north and miles east on the diagonal
    end = (turn[0] + leg / MILES_PER_DEGREE, -100 + miles_east(leg, lat=turn[0]))
    return make_route([*line(ORIGIN, turn), *line(turn, end)[1:]])


def test_a_route_shares_everything_with_itself() -> None:
    assert shared_fraction(MAIN, northbound(miles=100)) == 1


def test_routes_far_apart_share_nothing() -> None:
    assert shared_fraction(MAIN, northbound(miles=100, lon=-100 + miles_east(20))) == 0


@pytest.mark.parametrize(("gap_miles", "expected"), [(0.5, 1), (2, 0)])
def test_a_parallel_road_counts_as_the_same_road_only_when_very_close(
    gap_miles: float, expected: float
) -> None:
    assert gap_miles != SAME_ROAD_MILES
    parallel = northbound(miles=100, lon=-100 + miles_east(gap_miles))
    assert shared_fraction(MAIN, parallel) == expected


def test_shared_fraction_measures_how_much_of_the_route_is_common() -> None:
    assert shared_fraction(leaving_main_after(0.5), MAIN) == pytest.approx(0.5, abs=0.05)


@pytest.mark.parametrize(
    ("share_followed", "duplicate"), [(0.97, True), (0.8, False), (0.3, False)]
)
def test_routes_are_duplicates_when_they_share_nearly_all_their_length(
    share_followed: float, duplicate: bool
) -> None:
    assert is_near_duplicate(MAIN, leaving_main_after(share_followed)) is duplicate


def test_a_route_with_a_long_extra_loop_is_not_a_duplicate() -> None:
    # Leaves the main road half-way, goes 30 miles east and comes back.
    half_way = (40.0 + 50 / MILES_PER_DEGREE, -100.0)
    out = (half_way[0], -100 + miles_east(30))
    with_loop = make_route(
        [
            *line(ORIGIN, half_way),
            *line(half_way, out)[1:],
            *line(out, half_way)[1:],
            *line(half_way, (END_LAT, -100.0))[1:],
        ]
    )

    assert shared_fraction(MAIN, with_loop) == 1
    assert shared_fraction(with_loop, MAIN) < 0.7
    assert not is_near_duplicate(MAIN, with_loop)


def test_distinct_routes_drops_duplicates_and_keeps_the_order() -> None:
    twin = northbound(miles=100, lon=-100 + miles_east(0.2))
    east = northbound(miles=100, lon=-100 + miles_east(30))
    west = northbound(miles=100, lon=-100 - miles_east(30))

    assert distinct_routes([MAIN, twin, east, west], limit=3) == [MAIN, east, west]


def test_distinct_routes_stops_at_the_limit() -> None:
    routes = [northbound(lon=-100 + miles_east(20 * i)) for i in range(5)]
    assert distinct_routes(routes, limit=3) == routes[:3]


def test_distinct_routes_of_nothing_is_nothing() -> None:
    assert distinct_routes([], limit=3) == []


def test_a_lone_route_is_blocked_at_its_middle() -> None:
    area = blocking_area(MAIN, [])

    assert area is not None
    middle, _ = MAIN.position_at(50)
    assert ((area.south + area.north) / 2, (area.west + area.east) / 2) == pytest.approx(middle)
    # 5% of a 100 mile route.
    assert haversine_miles(middle, (area.north, middle[1])) == pytest.approx(5, abs=0.01)


def test_the_blocked_area_never_covers_the_origin_or_the_destination() -> None:
    for miles in (9, 20, 100, 439.8, 3029.1):
        route = northbound(miles=miles)
        area = blocking_area(route, [])
        assert area is not None
        assert not area.contains(route.points[0])
        assert not area.contains(route.points[-1])


def test_the_blocked_area_size_stays_within_its_limits() -> None:
    def half_size(route: Route) -> float:
        area = blocking_area(route, [])
        assert area is not None
        return (area.north - area.south) / 2 * MILES_PER_DEGREE

    assert half_size(northbound(miles=10)) == pytest.approx(MIN_BLOCK_HALF_SIZE_MILES)
    assert half_size(northbound(miles=3000)) == pytest.approx(MAX_BLOCK_HALF_SIZE_MILES)


def test_a_route_too_short_to_block_safely_gives_no_area() -> None:
    assert blocking_area(northbound(miles=6), []) is None


def test_a_route_is_blocked_where_it_runs_apart_from_the_others() -> None:
    branch = leaving_main_after(0.5)

    area = blocking_area(branch, [MAIN])

    assert area is not None
    center = ((area.south + area.north) / 2, (area.west + area.east) / 2)
    assert distance_to_path_miles(center, MAIN.points) > 2 * SAME_ROAD_MILES
    # The shared first half stays open.
    assert not any(area.contains(point) for point in MAIN.points)


def test_a_route_that_fully_overlaps_another_is_still_blocked_at_its_middle() -> None:
    area = blocking_area(MAIN, [northbound(miles=100)])

    assert area is not None
    assert area.contains(MAIN.position_at(50)[0])
