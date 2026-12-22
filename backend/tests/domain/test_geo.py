import math

import pytest

from planner.domain.geo import (
    MILES_PER_DEGREE,
    Area,
    distance_to_path_miles,
    haversine_miles,
    simplify,
)
from tests.support import line, miles_east

ONE_MILE_NORTH = 1 / MILES_PER_DEGREE


def test_one_degree_of_latitude_is_about_69_miles() -> None:
    assert haversine_miles((40, -100), (41, -100)) == pytest.approx(69.09, abs=0.01)


def test_a_degree_of_longitude_shrinks_away_from_the_equator() -> None:
    at_equator = haversine_miles((0, -100), (0, -99))
    at_60_north = haversine_miles((60, -100), (60, -99))
    assert at_equator == pytest.approx(69.09, abs=0.01)
    assert at_60_north == pytest.approx(at_equator / 2, rel=0.001)


def test_distance_is_zero_to_the_same_point_and_the_same_both_ways() -> None:
    a, b = (41.14, -104.82), (40.76, -111.89)
    assert haversine_miles(a, a) == 0
    assert haversine_miles(a, b) == haversine_miles(b, a)


def test_distance_to_a_path_is_measured_square_to_the_nearest_stretch() -> None:
    path = [(40, -100), (41, -100)]
    beside = (40.5, -100 + miles_east(3, lat=40.5))
    assert distance_to_path_miles(beside, path) == pytest.approx(3, abs=0.01)


def test_distance_past_the_end_of_a_path_is_to_its_end_point() -> None:
    path = [(40, -100), (41, -100)]
    assert distance_to_path_miles((41 + 2 * ONE_MILE_NORTH, -100), path) == pytest.approx(2)
    assert distance_to_path_miles((40 - 5 * ONE_MILE_NORTH, -100), path) == pytest.approx(5)


def test_a_point_on_the_path_is_zero_miles_away() -> None:
    assert distance_to_path_miles((40.25, -100), [(40, -100), (41, -100)]) == pytest.approx(0)


def test_the_nearest_of_several_stretches_wins() -> None:
    corner = [(40, -100), (41, -100), (41, -99)]
    near_second_stretch = (41 + 4 * ONE_MILE_NORTH, -99.5)
    assert distance_to_path_miles(near_second_stretch, corner) == pytest.approx(4, abs=0.01)


def test_a_one_point_path_is_measured_to_that_point() -> None:
    assert distance_to_path_miles((40 + ONE_MILE_NORTH, -100), [(40, -100)]) == pytest.approx(1)


def test_an_empty_path_is_rejected() -> None:
    with pytest.raises(ValueError):
        distance_to_path_miles((40, -100), [])


def test_simplify_drops_points_on_a_straight_line() -> None:
    assert simplify(line((40, -100), (41, -100)), tolerance_miles=0.1) == [(40, -100), (41, -100)]


def test_simplify_keeps_a_corner() -> None:
    path = [*line((40, -100), (41, -100)), *line((41, -100), (41, -99))[1:]]
    assert simplify(path, tolerance_miles=0.1) == [(40, -100), (41, -100), (41, -99)]


@pytest.mark.parametrize(("tolerance", "bump_kept"), [(0.25, True), (0.49, True), (0.51, False)])
def test_simplify_keeps_a_bump_only_when_it_is_bigger_than_the_tolerance(
    tolerance: float, bump_kept: bool
) -> None:
    bump = (40.5, -100 + miles_east(0.5, lat=40.5))
    simplified = simplify([(40, -100), bump, (41, -100)], tolerance_miles=tolerance)
    assert (bump in simplified) is bump_kept


def test_simplified_path_stays_within_the_tolerance_of_every_original_point() -> None:
    wiggly = [(40 + i * 0.01, -100 + 0.02 * math.sin(i / 3)) for i in range(200)]
    simplified = simplify(wiggly, tolerance_miles=0.25)

    assert len(simplified) < len(wiggly) / 2
    assert simplified[0] == wiggly[0]
    assert simplified[-1] == wiggly[-1]
    assert max(distance_to_path_miles(point, simplified) for point in wiggly) <= 0.26


@pytest.mark.parametrize("path", [[], [(40, -100)], [(40, -100), (41, -100)]])
def test_simplify_leaves_paths_of_up_to_two_points_alone(path: list[tuple[float, float]]) -> None:
    assert simplify(path, tolerance_miles=1) == path


def test_simplify_rejects_a_negative_tolerance() -> None:
    with pytest.raises(ValueError):
        simplify([(40, -100), (41, -100)], tolerance_miles=-1)


def test_an_area_reaches_the_given_miles_in_every_direction() -> None:
    center = (40.0, -100.0)
    area = Area.around(center, half_size_miles=10)

    assert haversine_miles(center, (area.north, -100)) == pytest.approx(10, abs=0.01)
    assert haversine_miles(center, (area.south, -100)) == pytest.approx(10, abs=0.01)
    assert haversine_miles(center, (40, area.east)) == pytest.approx(10, abs=0.01)
    assert haversine_miles(center, (40, area.west)) == pytest.approx(10, abs=0.01)


def test_an_area_contains_points_inside_it_and_on_its_edge_only() -> None:
    area = Area(south=39, west=-101, north=41, east=-99)

    assert area.contains((40, -100))
    assert area.contains((41, -99))
    assert not area.contains((41.01, -100))
    assert not area.contains((40, -98.99))


@pytest.mark.parametrize("half_size", [0, -5])
def test_an_area_needs_a_positive_size(half_size: float) -> None:
    with pytest.raises(ValueError):
        Area.around((40, -100), half_size)
