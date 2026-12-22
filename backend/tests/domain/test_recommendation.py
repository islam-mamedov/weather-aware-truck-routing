import pytest

from planner.domain.recommendation import Criterion, rank_routes
from planner.domain.risk import RiskLevel
from planner.domain.route_risk import RouteRisk

HOUR = 3600.0


def route(
    *,
    no_travel: float = 0,
    severe: float = 0,
    high: float = 0,
    average_risk: float | None = 0.5,
    hours: float = 5,
    worst_level: RiskLevel | None = None,
) -> RouteRisk:
    """A 300-mile route described only by the numbers the ranking reads."""
    miles = {
        RiskLevel.LOW: 300 - no_travel - severe - high,
        RiskLevel.MODERATE: 0.0,
        RiskLevel.HIGH: high,
        RiskLevel.SEVERE: severe,
        RiskLevel.NO_TRAVEL: no_travel,
    }
    if worst_level is None:
        worst_level = max(level for level, length in miles.items() if length > 0)
    return RouteRisk(
        total_miles=300,
        travel_seconds=hours * HOUR,
        miles_by_level=miles,
        unknown_miles=0,
        average_risk=average_risk,
        worst_level=worst_level,
    )


def test_fewest_severe_miles_wins_over_everything_after_it() -> None:
    ranking = rank_routes(
        [
            route(severe=20, high=0, average_risk=0.2, hours=4),
            route(severe=10, high=90, average_risk=1.5, hours=9),
        ]
    )

    assert ranking.order == (1, 0)
    assert ranking.recommended == 1
    assert ranking.decided_by is Criterion.SEVERE_MILES


def test_high_miles_break_a_tie_on_severe_miles() -> None:
    ranking = rank_routes(
        [
            route(severe=10, high=40, average_risk=0.2, hours=4),
            route(severe=10, high=30, average_risk=1.5, hours=9),
        ]
    )

    assert ranking.order == (1, 0)
    assert ranking.decided_by is Criterion.HIGH_MILES


def test_average_risk_breaks_a_tie_on_high_miles() -> None:
    ranking = rank_routes(
        [
            route(high=30, average_risk=0.9, hours=4),
            route(high=30, average_risk=0.6, hours=9),
        ]
    )

    assert ranking.order == (1, 0)
    assert ranking.decided_by is Criterion.AVERAGE_RISK


def test_travel_time_breaks_a_tie_on_all_risk_measures() -> None:
    ranking = rank_routes([route(hours=6), route(hours=5), route(hours=5.5)])

    assert ranking.order == (1, 2, 0)
    assert ranking.recommended == 1
    assert ranking.decided_by is Criterion.TRAVEL_TIME


def test_no_travel_miles_outrank_severe_miles() -> None:
    ranking = rank_routes(
        [
            route(no_travel=5, severe=0, hours=4),
            route(no_travel=0, severe=120, hours=9),
        ]
    )

    assert ranking.order == (1, 0)
    assert ranking.recommended == 1
    assert ranking.decided_by is Criterion.NO_TRAVEL


def test_nothing_is_recommended_when_every_route_has_no_travel_miles() -> None:
    ranking = rank_routes([route(no_travel=30), route(no_travel=10), route(no_travel=20)])

    assert ranking.order == (1, 2, 0)
    assert ranking.recommended is None
    assert ranking.decided_by is Criterion.NO_TRAVEL


def test_a_no_travel_checkpoint_on_a_negligible_stretch_still_loses_to_a_clean_route() -> None:
    ranking = rank_routes(
        [
            route(no_travel=0.01, hours=4, worst_level=RiskLevel.NO_TRAVEL),
            route(hours=9),
        ]
    )

    assert ranking.order == (1, 0)
    assert ranking.recommended == 1
    assert ranking.decided_by is Criterion.NO_TRAVEL


def test_differences_below_display_precision_do_not_decide() -> None:
    # Floating-point noise on a shared stormy stretch must fall through to travel time.
    ranking = rank_routes(
        [
            route(severe=30.000000000000004, average_risk=0.8000001, hours=6),
            route(severe=30.0, average_risk=0.8, hours=5),
        ]
    )

    assert ranking.order == (1, 0)
    assert ranking.decided_by is Criterion.TRAVEL_TIME


def test_full_ties_keep_the_given_order() -> None:
    ranking = rank_routes([route(), route(), route()])

    assert ranking.order == (0, 1, 2)
    assert ranking.recommended == 0
    assert ranking.decided_by is None


def test_a_single_route_is_recommended_without_a_deciding_criterion() -> None:
    ranking = rank_routes([route(severe=40)])

    assert ranking.order == (0,)
    assert ranking.recommended == 0
    assert ranking.decided_by is None


def test_a_route_with_no_forecast_ranks_after_assessed_routes_and_is_never_recommended() -> None:
    unassessed = route(average_risk=None, hours=3)

    assert rank_routes([unassessed, route(average_risk=2.5, hours=9)]).order == (1, 0)
    assert rank_routes([unassessed]).recommended is None


def test_ranking_needs_at_least_one_route() -> None:
    with pytest.raises(ValueError):
        rank_routes([])
