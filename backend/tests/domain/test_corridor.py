import math

import pytest

from planner.domain.corridor import (
    CELL_SIZES_DEGREES,
    MAX_CELLS,
    MIN_REACH_MILES,
    corridor_grid,
    reach_miles,
)
from planner.domain.geo import MILES_PER_DEGREE, distance_to_path_miles, haversine_miles
from tests.support import line, make_route, miles_east, northbound

# Rounding a grid point to six decimals moves it by a few inches at most.
SLACK_MILES = 0.001


def nearest_miles(point, grid) -> float:
    return min(haversine_miles(point, node) for node in grid.points)


def test_every_grid_point_is_near_a_route_and_none_is_far() -> None:
    route = northbound(miles=300)
    grid = corridor_grid([route])
    reach = reach_miles(grid.cell_degrees)

    assert grid.points
    for point in grid.points:
        assert distance_to_path_miles(point, route.points) <= reach + SLACK_MILES


def test_no_lattice_point_within_reach_is_left_out_even_past_the_ends() -> None:
    # 99 miles puts a lattice point 18 miles past the destination, just inside the reach.
    route = northbound(miles=99, lon=-100.03)
    grid = corridor_grid([route], max_cells=10_000)
    size = grid.cell_degrees
    reach = reach_miles(size)

    # Every lattice point of a generous box round the route, checked one by one.
    # The route is walked in steps, so a point at the very limit of the reach
    # may fall between two steps; anything clearly inside it may not.
    expected = set()
    for row in range(round(39 / size), round(42.5 / size) + 1):
        for column in range(round(-101 / size), round(-99 / size) + 1):
            point = (round(row * size, 6), round(column * size, 6))
            if distance_to_path_miles(point, route.points) <= 0.99 * reach:
                expected.add(point)

    assert expected <= set(grid.points)
    # Some of them lie beyond the destination, which only its own position reaches.
    end = route.points[-1]
    assert any(lat > end[0] + 0.8 * reach / MILES_PER_DEGREE for lat, _ in expected)


def test_the_grid_follows_the_whole_route_with_no_gaps() -> None:
    # A dog-leg: north, then east.
    corner = (42.0, -100.0)
    route = make_route(line((40.0, -100.0), corner) + line(corner, (42.0, -97.0))[1:])
    grid = corridor_grid([route])

    # Nowhere on the route is further from a grid point than a cell's diagonal.
    step = grid.cell_degrees * MILES_PER_DEGREE
    for point in route.points:
        assert nearest_miles(point, grid) <= step * math.sqrt(2) / 2 + SLACK_MILES


def test_grid_points_sit_on_whole_multiples_of_the_cell_size() -> None:
    grid = corridor_grid([northbound(miles=300, lon=-100.03)])

    for lat, lon in grid.points:
        assert lat / grid.cell_degrees == pytest.approx(round(lat / grid.cell_degrees), abs=1e-6)
        assert lon / grid.cell_degrees == pytest.approx(round(lon / grid.cell_degrees), abs=1e-6)
    # Not the route's own longitude: the lattice is fixed, whatever the trip.
    assert all(lon != -100.03 for _, lon in grid.points)


def test_two_trips_through_one_region_share_grid_points() -> None:
    first = corridor_grid([northbound(miles=300, lon=-100.0)])
    second = corridor_grid([northbound(miles=300, lon=-100.02)])

    assert first.cell_degrees == second.cell_degrees
    assert len(set(first.points) & set(second.points)) > len(first.points) / 2


def test_points_are_listed_south_to_north_then_west_to_east_without_repeats() -> None:
    grid = corridor_grid([northbound(miles=300), northbound(miles=300, lon=-100.1)])

    assert list(grid.points) == sorted(set(grid.points))


@pytest.mark.parametrize("miles", [5, 30, 150, 600, 2500])
def test_the_grid_stays_within_the_budget_at_any_trip_length(miles: float) -> None:
    grid = corridor_grid([northbound(miles=miles, lon=-100 + offset) for offset in (0, 0.4, 0.9)])

    assert 1 <= len(grid.points) <= MAX_CELLS


def test_a_longer_trip_gets_a_coarser_grid() -> None:
    sizes = [corridor_grid([northbound(miles=miles)]).cell_degrees for miles in (30, 300, 2500)]

    assert sizes == sorted(sizes)
    assert sizes[0] < sizes[-1]


def test_the_finest_grid_that_fits_the_budget_is_used() -> None:
    route = northbound(miles=300)
    chosen = corridor_grid([route])
    needed = len(chosen.points)

    assert chosen.cell_degrees > CELL_SIZES_DEGREES[0]
    # With room for everything, the finest size wins.
    assert corridor_grid([route], max_cells=10_000).cell_degrees == CELL_SIZES_DEGREES[0]
    # A budget of exactly what this size needs still fits it; one less does not.
    assert corridor_grid([route], max_cells=needed).cell_degrees == chosen.cell_degrees
    assert corridor_grid([route], max_cells=needed - 1).cell_degrees > chosen.cell_degrees


def test_a_smaller_budget_gives_a_coarser_grid_and_is_respected() -> None:
    route = northbound(miles=300)

    roomy = corridor_grid([route], max_cells=120)
    tight = corridor_grid([route], max_cells=15)

    assert tight.cell_degrees > roomy.cell_degrees
    assert len(tight.points) <= 15


def test_the_coarsest_grid_is_used_when_nothing_fits() -> None:
    grid = corridor_grid([northbound(miles=3000)], max_cells=1)

    assert grid.cell_degrees == CELL_SIZES_DEGREES[-1]
    assert len(grid.points) > 1


def test_a_very_short_trip_still_shows_the_weather_around_it() -> None:
    route = northbound(miles=2)
    grid = corridor_grid([route])

    assert grid.cell_degrees == CELL_SIZES_DEGREES[0]
    assert len(grid.points) >= 9
    # The grid reaches the minimum distance on every side of the trip.
    lats = [lat for lat, _ in grid.points]
    lons = [lon for _, lon in grid.points]
    margin = MIN_REACH_MILES - grid.cell_degrees * MILES_PER_DEGREE
    assert (40.0 - min(lats)) * MILES_PER_DEGREE >= margin
    assert (-100.0 - min(lons)) >= miles_east(margin) - 1e-9
    assert (max(lons) + 100.0) >= miles_east(margin) - 1e-9


def test_the_reach_grows_with_the_cell_size_but_has_a_floor() -> None:
    assert reach_miles(0.1) == MIN_REACH_MILES
    assert reach_miles(2.0) == pytest.approx(1.5 * MILES_PER_DEGREE)


def separate_routes():
    """Two routes far apart that do not meet, so nothing is enclosed between them."""
    return northbound(miles=300, lon=-104.0), northbound(miles=300, lon=-96.0)


def test_routes_apart_each_get_their_own_band() -> None:
    west, east = separate_routes()

    together = corridor_grid([west, east], max_cells=10_000)
    alone = corridor_grid([west], max_cells=10_000)

    assert set(alone.points) < set(together.points)
    # Nothing is sampled in the open country between them.
    assert not [point for point in together.points if -102 < point[1] < -98]


def loop_routes():
    """Two ways from (40, -100) to (43, -100): straight north, or out east and back."""
    start, end = (40.0, -100.0), (43.0, -100.0)
    direct = make_route(line(start, end))
    detour = make_route(
        line(start, (40.0, -97.0))
        + line((40.0, -97.0), (43.0, -97.0))[1:]
        + line((43.0, -97.0), end)[1:]
    )
    return direct, detour


def test_the_country_between_two_routes_is_filled_in() -> None:
    direct, detour = loop_routes()

    grid = corridor_grid([direct, detour], max_cells=10_000)

    # The middle of the loop is far from both routes, yet it is sampled.
    middle = (41.5, -98.5)
    assert distance_to_path_miles(middle, direct.points) > 2 * reach_miles(grid.cell_degrees)
    assert distance_to_path_miles(middle, detour.points) > 2 * reach_miles(grid.cell_degrees)
    assert nearest_miles(middle, grid) < grid.cell_degrees * MILES_PER_DEGREE
    # Every lattice point inside the loop is there: no holes are left.
    size = grid.cell_degrees
    inside = {
        (round(row * size, 6), round(column * size, 6))
        for row in range(round(40 / size), round(43 / size) + 1)
        for column in range(round(-100 / size), round(-97 / size) + 1)
    }
    assert inside <= set(grid.points)


def test_only_enclosed_country_is_filled_not_the_inside_of_a_bend() -> None:
    _, detour = loop_routes()

    grid = corridor_grid([detour], max_cells=10_000)

    # One route alone encloses nothing, however far it bends.
    assert nearest_miles((41.5, -98.5), grid) > 2 * reach_miles(grid.cell_degrees)


def test_filled_country_counts_toward_the_budget() -> None:
    direct, detour = loop_routes()

    bands_only = sum(
        len(corridor_grid([route], max_cells=10_000).points) for route in (direct, detour)
    )
    filled = corridor_grid([direct, detour], max_cells=10_000)
    capped = corridor_grid([direct, detour], max_cells=len(filled.points) - 1)

    assert len(filled.points) > bands_only
    assert capped.cell_degrees > filled.cell_degrees
    assert len(capped.points) < len(filled.points)


def test_no_routes_is_an_error() -> None:
    with pytest.raises(ValueError):
        corridor_grid([])
