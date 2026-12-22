import pytest

from planner.domain.geo import MILES_PER_DEGREE
from planner.domain.route import Anchor, Route, build_route
from tests.support import line, make_route

DEGREE = MILES_PER_DEGREE  # miles in one degree of latitude


class approx_points:
    """Compares lists of (lat, lon) points allowing for rounding noise."""

    def __init__(self, points: list[tuple[float, float]]) -> None:
        self.points = points

    def __eq__(self, other: object) -> bool:
        return (
            isinstance(other, list)
            and len(other) == len(self.points)
            and all(a == pytest.approx(b) for a, b in zip(other, self.points, strict=True))
        )

    def __repr__(self) -> str:
        return f"approx_points({self.points!r})"


def test_distance_and_time_are_spread_over_the_points_by_step_length() -> None:
    # The second step is three times as long as the first.
    points = [(40, -100), (40.25, -100), (41, -100)]
    route = build_route(points, [Anchor(0, 0, 0), Anchor(2, 100, 7200)])

    assert route.miles == pytest.approx((0, 25, 100))
    assert route.seconds == pytest.approx((0, 1800, 7200))


def test_provider_marks_set_the_pace_between_them() -> None:
    # Half the distance takes two thirds of the time: a slow first half.
    points = line((40, -100), (41, -100), steps=4)
    route = build_route(points, [Anchor(0, 0, 0), Anchor(2, 30, 3600), Anchor(4, 60, 5400)])

    assert route.miles == pytest.approx((0, 15, 30, 45, 60))
    assert route.seconds == pytest.approx((0, 1800, 3600, 4500, 5400))


def test_totals_come_from_the_last_anchor() -> None:
    route = build_route([(40, -100), (41, -100)], [Anchor(0, 0, 0), Anchor(1, 70.5, 4000)])

    assert route.total_miles == 70.5
    assert route.travel_seconds == 4000


def test_repeated_points_share_distance_and_time_evenly() -> None:
    same = (40, -100)
    route = build_route([same, same, same], [Anchor(0, 0, 0), Anchor(2, 10, 600)])

    assert route.miles == pytest.approx((0, 5, 10))
    assert route.seconds == pytest.approx((0, 300, 600))


@pytest.mark.parametrize(
    "anchors",
    [
        [Anchor(0, 0, 0)],
        [Anchor(0, 0, 0), Anchor(1, 30, 1800)],  # stops before the last point
        [Anchor(1, 0, 0), Anchor(2, 60, 3600)],  # starts after the first point
        [Anchor(0, 0, 0), Anchor(2, 60, 3600), Anchor(2, 60, 3600)],  # same point twice
        [Anchor(0, 5, 0), Anchor(2, 60, 3600)],  # distance does not start at zero
        [Anchor(0, 0, 0), Anchor(1, 70, 1800), Anchor(2, 60, 3600)],  # distance goes down
        [Anchor(0, 0, 0), Anchor(1, 30, 4000), Anchor(2, 60, 3600)],  # time goes down
        [Anchor(0, 0, 0), Anchor(2, 0, 0)],  # no length
    ],
)
def test_anchors_that_do_not_describe_a_route_are_rejected(anchors: list[Anchor]) -> None:
    with pytest.raises(ValueError):
        build_route(line((40, -100), (41, -100), steps=2), anchors)


def test_a_route_needs_two_points() -> None:
    with pytest.raises(ValueError):
        build_route([(40, -100)], [Anchor(0, 0, 0), Anchor(0, 1, 1)])


def test_a_route_needs_one_distance_and_one_time_per_point() -> None:
    with pytest.raises(ValueError):
        Route(points=((40, -100), (41, -100)), miles=(0, 69), seconds=(0, 1800, 3600))


def test_position_at_the_ends_is_the_origin_and_the_destination() -> None:
    route = make_route(line((40, -100), (41, -100)), mph=60)

    assert route.position_at(0) == ((40, -100), 0)
    assert route.position_at(route.total_miles) == ((41, -100), route.travel_seconds)


def test_position_between_points_is_interpolated() -> None:
    route = make_route([(40, -100), (41, -100)], mph=60)

    location, seconds = route.position_at(DEGREE / 4)

    assert location == pytest.approx((40.25, -100))
    assert seconds == pytest.approx(DEGREE / 4 * 60)  # one minute per mile at 60 mph


def test_position_follows_the_bends_of_the_route() -> None:
    north_then_east = [(40, -100), (41, -100), (41, -99)]
    route = make_route(north_then_east)

    location, _ = route.position_at(DEGREE + 10)

    assert location[0] == pytest.approx(41)
    assert -100 < location[1] < -99


def test_position_uses_the_provider_pace_not_an_even_speed() -> None:
    points = line((40, -100), (41, -100), steps=4)
    slow_start = build_route(points, [Anchor(0, 0, 0), Anchor(2, 30, 3600), Anchor(4, 60, 5400)])

    assert slow_start.position_at(15)[1] == pytest.approx(1800)
    assert slow_start.position_at(45)[1] == pytest.approx(4500)


@pytest.mark.parametrize("mile", [-0.1, 70])
def test_position_outside_the_route_is_rejected(mile: float) -> None:
    route = build_route([(40, -100), (41, -100)], [Anchor(0, 0, 0), Anchor(1, 69, 4000)])
    with pytest.raises(ValueError):
        route.position_at(mile)


def test_rounding_noise_at_the_last_mile_is_tolerated() -> None:
    route = build_route([(40, -100), (41, -100)], [Anchor(0, 0, 0), Anchor(1, 69, 4000)])
    assert route.position_at(69 + 1e-9) == ((41, -100), 4000)


def test_coarse_path_keeps_the_shape_with_far_fewer_points() -> None:
    north_then_east = [*line((40, -100), (41, -100)), *line((41, -100), (41, -99))[1:]]
    route = make_route(north_then_east)

    assert route.coarse_path == ((40, -100), (41, -100), (41, -99))


def test_the_path_between_two_mile_markers_includes_both_ends() -> None:
    # Points at miles 0, 25, 50, 75 and 100.
    route = build_route(
        line((40, -100), (41, -100), steps=4), [Anchor(0, 0, 0), Anchor(4, 100, 6000)]
    )

    assert route.path_between(30, 80) == approx_points(
        [(40.3, -100), (40.5, -100), (40.75, -100), (40.8, -100)]
    )


def test_a_path_that_starts_or_ends_on_a_route_point_does_not_repeat_it() -> None:
    route = build_route(
        line((40, -100), (41, -100), steps=4), [Anchor(0, 0, 0), Anchor(4, 100, 6000)]
    )

    assert route.path_between(25, 75) == [(40.25, -100), (40.5, -100), (40.75, -100)]
    assert route.path_between(0, 100) == list(route.points)


def test_a_path_within_one_step_is_just_its_two_ends() -> None:
    route = build_route([(40, -100), (41, -100)], [Anchor(0, 0, 0), Anchor(1, 100, 6000)])
    assert route.path_between(10, 20) == approx_points([(40.1, -100), (40.2, -100)])


def test_a_path_cannot_run_backwards() -> None:
    route = build_route([(40, -100), (41, -100)], [Anchor(0, 0, 0), Anchor(1, 100, 6000)])
    with pytest.raises(ValueError):
        route.path_between(20, 10)
