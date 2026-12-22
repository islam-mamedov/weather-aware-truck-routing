from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime

import pytest

from planner.domain.geo import Area
from planner.domain.route import Route
from planner.routing.base import NoRouteFound, RouteRequest, RoutingError, RoutingUnavailable
from planner.routing.options import EMPTY_TRUCK_LB, find_route_options
from tests.support import line, make_route, miles_east, northbound

ORIGIN = (40.0, -100.0)
DESTINATION = (41.4, -100.0)


def route(miles_to_the_east: float = 0, mph: float = 60, miles: float = 100) -> Route:
    """A northbound route; different offsets give clearly different routes."""
    return northbound(miles=miles, lon=-100 + miles_east(miles_to_the_east), mph=mph)


A, B, C = route(0), route(30), route(60)


@dataclass
class Call:
    request: RouteRequest
    alternatives: int
    avoid: tuple[Area, ...]


@dataclass
class ScriptedProvider:
    """Gives one prepared answer per call, in order, and records the calls."""

    answers: list[list[Route] | RoutingError]
    calls: list[Call] = field(default_factory=list)

    def find_routes(
        self, request: RouteRequest, *, alternatives: int = 0, avoid: Sequence[Area] = ()
    ) -> list[Route]:
        self.calls.append(Call(request, alternatives, tuple(avoid)))
        answer = self.answers[len(self.calls) - 1]
        if isinstance(answer, RoutingError):
            raise answer
        return answer


def options(provider: ScriptedProvider, load_lb: float = 42_000):
    return find_route_options(provider, ORIGIN, DESTINATION, load_lb)


def test_three_distinct_provider_routes_need_one_request() -> None:
    provider = ScriptedProvider([[A, B, C]])

    found = options(provider)

    assert found.routes == (A, B, C)
    assert found.generated == 0
    assert [(call.alternatives, call.avoid) for call in provider.calls] == [(2, ())]


def test_the_request_carries_the_trip_and_the_whole_vehicle_weight() -> None:
    provider = ScriptedProvider([[A, B, C]])
    leaving = datetime(2026, 12, 23, 6, 0, tzinfo=UTC)

    find_route_options(provider, ORIGIN, DESTINATION, load_lb=42_000, depart_at=leaving)

    assert provider.calls[0].request == RouteRequest(
        ORIGIN, DESTINATION, vehicle_weight_lb=42_000 + EMPTY_TRUCK_LB, depart_at=leaving
    )


def test_a_missing_third_route_is_generated_by_blocking_the_known_two() -> None:
    provider = ScriptedProvider([[A, B], [C]])

    found = options(provider)

    assert found.routes == (A, B, C)
    assert found.generated == 1
    generating = provider.calls[1]
    assert generating.alternatives == 0
    assert generating.request == provider.calls[0].request
    assert len(generating.avoid) == 2
    # One blocked area on each known route, in the same order.
    assert any(generating.avoid[0].contains(point) for point in A.points)
    assert any(generating.avoid[1].contains(point) for point in B.points)
    assert not any(generating.avoid[0].contains(point) for point in B.points)


def test_roads_shared_by_the_known_routes_stay_open() -> None:
    # The branch follows A for its first half, then leaves it to the north-east.
    turn = A.position_at(50)[0]
    branch = make_route([*line(ORIGIN, turn), *line(turn, (41.0, -100 + miles_east(50)))[1:]])
    provider = ScriptedProvider([[A, branch], [C]])

    options(provider)

    block_on_a, block_on_branch = provider.calls[1].avoid
    assert not any(block_on_a.contains(point) for point in branch.points)
    assert not any(block_on_branch.contains(point) for point in A.points)


def test_two_missing_routes_take_two_generating_requests() -> None:
    provider = ScriptedProvider([[A], [B], [C]])

    found = options(provider)

    assert found.routes == (A, B, C)
    assert found.generated == 2
    assert [len(call.avoid) for call in provider.calls] == [0, 1, 2]


def test_near_duplicate_provider_routes_count_once() -> None:
    twin_of_a = route(0.2)
    provider = ScriptedProvider([[A, twin_of_a, B], [C]])

    found = options(provider)

    assert found.routes == (A, B, C)
    assert found.generated == 1


def test_generating_stops_when_the_new_route_repeats_a_known_one() -> None:
    provider = ScriptedProvider([[A, B], [route(30.2)]])

    found = options(provider)

    assert found.routes == (A, B)
    assert found.generated == 0
    assert len(provider.calls) == 2


@pytest.mark.parametrize(("mph", "accepted"), [(31, True), (29, False)])
def test_a_generated_route_more_than_twice_as_slow_as_the_fastest_is_dropped(
    mph: float, accepted: bool
) -> None:
    slow = route(60, mph=mph)  # same length as the others, so 30 mph is twice as slow
    provider = ScriptedProvider([[A, B], [slow]])

    assert (slow in options(provider).routes) is accepted


@pytest.mark.parametrize(
    "trouble",
    [NoRouteFound("blocked every road"), RoutingUnavailable("too many requests")],
)
def test_trouble_while_generating_only_means_fewer_options(trouble: RoutingError) -> None:
    provider = ScriptedProvider([[A, B], trouble])

    found = options(provider)

    assert found.routes == (A, B)
    assert found.generated == 0


def test_a_trip_too_short_to_block_is_not_sent_back_to_the_provider() -> None:
    short = route(miles=5)
    provider = ScriptedProvider([[short]])

    found = options(provider)

    assert found.routes == (short,)
    assert len(provider.calls) == 1


@pytest.mark.parametrize(
    "trouble",
    [NoRouteFound("no road"), RoutingUnavailable("could not be reached")],
)
def test_trouble_on_the_first_request_is_passed_on(trouble: RoutingError) -> None:
    with pytest.raises(type(trouble)):
        options(ScriptedProvider([trouble]))


def test_a_provider_with_no_routes_means_no_route() -> None:
    with pytest.raises(NoRouteFound):
        options(ScriptedProvider([[]]))
