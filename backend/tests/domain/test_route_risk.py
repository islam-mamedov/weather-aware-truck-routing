import pytest

from planner.domain.risk import RiskLevel
from planner.domain.route_risk import (
    CheckpointRisk,
    segment_bounds,
    segment_lengths,
    summarize_route,
)

LOW, MODERATE, HIGH, SEVERE, NO_TRAVEL = RiskLevel


def checkpoints(*pairs: tuple[float, RiskLevel | None]) -> list[CheckpointRisk]:
    return [CheckpointRisk(mile, level) for mile, level in pairs]


def test_stretches_run_from_midpoint_to_midpoint_and_cover_the_route() -> None:
    assert segment_bounds([0, 25, 50, 60], total_miles=60) == [
        (0, 12.5),
        (12.5, 37.5),
        (37.5, 55),
        (55, 60),
    ]
    assert segment_bounds([0], total_miles=8) == [(0, 8)]


def test_each_checkpoint_covers_halfway_to_its_neighbours() -> None:
    assert segment_lengths([0, 10, 20, 30], total_miles=30) == [5, 10, 10, 5]


def test_a_short_final_hop_gets_a_short_stretch() -> None:
    assert segment_lengths([0, 25, 50, 60], total_miles=60) == [12.5, 25, 17.5, 5]


def test_a_single_checkpoint_covers_the_whole_route() -> None:
    assert segment_lengths([0], total_miles=8) == [8]


@pytest.mark.parametrize(
    "miles",
    [[0, 10, 20, 30, 40, 43.01], [0, 7.3, 19.9, 43.01], [5, 12], [0, 0, 43.01]],
)
def test_stretches_add_up_to_the_route_length(miles: list[float]) -> None:
    assert sum(segment_lengths(miles, total_miles=43.01)) == pytest.approx(43.01)


@pytest.mark.parametrize(
    ("miles", "total_miles"),
    [
        ([], 10),
        ([0, 10], 0),
        ([0, 10], -5),
        ([0, 11], 10),
        ([-1, 5], 10),
        ([0, 6, 5], 10),
    ],
)
def test_invalid_checkpoints_are_rejected(miles: list[float], total_miles: float) -> None:
    with pytest.raises(ValueError):
        segment_lengths(miles, total_miles)


def test_miles_are_added_up_per_level() -> None:
    route = summarize_route(
        checkpoints((0, LOW), (10, HIGH), (20, SEVERE), (30, HIGH), (40, LOW)),
        total_miles=40,
        travel_seconds=3600,
    )

    assert route.miles_by_level == {LOW: 10, MODERATE: 0, HIGH: 20, SEVERE: 10, NO_TRAVEL: 0}
    assert (route.high_miles, route.severe_miles, route.no_travel_miles) == (20, 10, 0)
    assert route.unknown_miles == 0
    assert route.worst_level is SEVERE
    assert route.is_travel_advised


def test_average_risk_is_weighted_by_distance() -> None:
    # 5 mi Low (0), 10 mi Severe (3), 5 mi Moderate (1): (0*5 + 3*10 + 1*5) / 20
    route = summarize_route(
        checkpoints((0, LOW), (10, SEVERE), (20, MODERATE)), total_miles=20, travel_seconds=0
    )

    assert route.average_risk == pytest.approx(1.75)


def test_miles_without_a_forecast_count_toward_no_level() -> None:
    route = summarize_route(
        checkpoints((0, MODERATE), (10, MODERATE), (20, None), (30, None)),
        total_miles=30,
        travel_seconds=0,
    )

    assert route.unknown_miles == 15
    assert sum(route.miles_by_level.values()) == 15
    assert route.average_risk == pytest.approx(1.0)
    assert route.worst_level is MODERATE


def test_a_route_with_no_forecast_has_no_average() -> None:
    route = summarize_route(checkpoints((0, None), (10, None)), total_miles=10, travel_seconds=0)

    assert route.unknown_miles == 10
    assert route.average_risk is None
    assert route.worst_level is None


def test_any_no_travel_checkpoint_makes_the_route_unsafe_even_on_a_tiny_stretch() -> None:
    # The destination sits 0.02 mi after the last sampled checkpoint.
    route = summarize_route(
        checkpoints((0, LOW), (10, LOW), (10.02, NO_TRAVEL)), total_miles=10.02, travel_seconds=0
    )

    assert route.no_travel_miles == pytest.approx(0.01)
    assert not route.is_travel_advised


def test_negative_travel_time_is_rejected() -> None:
    with pytest.raises(ValueError):
        summarize_route(checkpoints((0, LOW)), total_miles=10, travel_seconds=-1)
