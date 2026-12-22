from datetime import UTC, datetime, timedelta, timezone

import pytest

from planner.domain.checkpoints import (
    INTERVAL_CHOICES_MILES,
    MIN_FINAL_HOP_MILES,
    checkpoint_miles,
    default_interval_miles,
    sample_checkpoints,
)
from planner.domain.geo import MILES_PER_DEGREE, distance_to_path_miles
from planner.domain.route import Anchor, build_route
from tests.support import line, northbound

DEPARTURE = datetime(2026, 12, 23, 6, 0, tzinfo=UTC)


@pytest.mark.parametrize(
    ("total_miles", "interval"),
    [(0.5, 10), (150, 10), (150.1, 25), (500, 25), (500.1, 50), (3000, 50)],
)
def test_default_interval_grows_with_the_trip(total_miles: float, interval: int) -> None:
    assert default_interval_miles(total_miles) == interval


def test_the_brief_offers_three_intervals() -> None:
    assert INTERVAL_CHOICES_MILES == (10, 25, 50)


@pytest.mark.parametrize(
    ("total_miles", "interval", "expected"),
    [
        (30, 10, [0, 10, 20, 30]),
        (60, 25, [0, 25, 50, 60]),
        (120, 50, [0, 50, 100, 120]),
        (8, 10, [0, 8]),  # shorter than one interval
        (0.4, 10, [0, 0.4]),
        (31, 10, [0, 10, 20, 30, 31]),  # exactly the smallest final hop
        (30.9, 10, [0, 10, 20, 30.9]),  # mile 30 is left out: too close to the end
        (50.5, 50, [0, 50.5]),
    ],
)
def test_checkpoints_are_the_origin_every_interval_and_the_destination(
    total_miles: float, interval: float, expected: list[float]
) -> None:
    assert checkpoint_miles(total_miles, interval) == expected


@pytest.mark.parametrize("interval", INTERVAL_CHOICES_MILES)
@pytest.mark.parametrize("total_miles", [3.2, 49.99, 50, 439.8, 3029.1])
def test_no_gap_is_longer_than_the_interval_plus_the_final_hop(
    total_miles: float, interval: int
) -> None:
    miles = checkpoint_miles(total_miles, interval)
    gaps = [later - earlier for earlier, later in zip(miles, miles[1:], strict=False)]

    assert miles[0] == 0
    assert miles[-1] == total_miles
    assert all(0 < gap < interval + MIN_FINAL_HOP_MILES for gap in gaps)


@pytest.mark.parametrize(("total_miles", "interval"), [(0, 10), (-5, 10), (30, 0), (30, -10)])
def test_invalid_lengths_are_rejected(total_miles: float, interval: float) -> None:
    with pytest.raises(ValueError):
        checkpoint_miles(total_miles, interval)


def test_eta_is_departure_plus_driving_time_to_the_checkpoint() -> None:
    route = northbound(miles=30, mph=60)

    checkpoints = sample_checkpoints(route, 10, DEPARTURE)

    assert [checkpoint.mile for checkpoint in checkpoints] == pytest.approx([0, 10, 20, 30])
    minutes = [(checkpoint.eta - DEPARTURE).total_seconds() / 60 for checkpoint in checkpoints]
    assert minutes == pytest.approx([0, 10, 20, 30])


def test_eta_follows_the_provider_pace_not_an_even_speed() -> None:
    # 20 miles in the first hour, then 40 miles in the second.
    points = line((40, -100), (40 + 60 / MILES_PER_DEGREE, -100), steps=6)
    route = build_route(points, [Anchor(0, 0, 0), Anchor(2, 20, 3600), Anchor(6, 60, 7200)])

    checkpoints = sample_checkpoints(route, 10, DEPARTURE)

    minutes = [(checkpoint.eta - DEPARTURE).total_seconds() / 60 for checkpoint in checkpoints]
    assert minutes == pytest.approx([0, 30, 60, 75, 90, 105, 120])


def test_checkpoints_sit_on_the_route_at_their_mile() -> None:
    route = northbound(miles=100)

    checkpoints = sample_checkpoints(route, 25, DEPARTURE)

    assert checkpoints[0].location == route.points[0]
    assert checkpoints[-1].location == route.points[-1]
    for checkpoint in checkpoints:
        assert distance_to_path_miles(checkpoint.location, route.points) == pytest.approx(
            0, abs=1e-6
        )
        assert checkpoint.location[0] == pytest.approx(40 + checkpoint.mile / MILES_PER_DEGREE)


def test_eta_keeps_the_time_zone_of_the_departure() -> None:
    mountain_time = timezone(timedelta(hours=-7))
    departure = datetime(2026, 12, 22, 23, 0, tzinfo=mountain_time)

    last = sample_checkpoints(northbound(miles=60, mph=60), 50, departure)[-1]

    assert last.eta == datetime(2026, 12, 23, 0, 0, tzinfo=mountain_time)
    assert last.eta.utcoffset() == timedelta(hours=-7)


def test_a_departure_without_a_time_zone_is_rejected() -> None:
    with pytest.raises(ValueError, match="time zone"):
        sample_checkpoints(northbound(), 10, datetime(2026, 12, 23, 6, 0))
