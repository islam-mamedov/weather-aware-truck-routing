from datetime import UTC, datetime, timedelta

import pytest
from django.conf import settings
from django.core.cache import cache, caches

from planner import providers
from planner.places import Place
from planner.routing.options import RouteOptions
from planner.weather.cache import CachedWeather
from tests.support import northbound

CHEYENNE, SALT_LAKE_CITY, DENVER = (41.14, -104.82), (40.76, -111.89), (39.74, -104.99)
DEPARTURE = datetime(2026, 12, 23, 6, 0, tzinfo=UTC)


@pytest.fixture
def searches(monkeypatch: pytest.MonkeyPatch) -> list[tuple]:
    """Replaces the real route search and records each time it runs."""
    made: list[tuple] = []

    def find(router, origin, destination, load_lb, depart_at):
        made.append((origin, destination, load_lb, depart_at))
        return RouteOptions((northbound(),), generated=0)

    monkeypatch.setattr(providers, "router", lambda: object())
    monkeypatch.setattr(providers, "find_route_options", find)
    return made


def test_the_same_trip_is_routed_once(searches: list[tuple]) -> None:
    first = providers.route_options(CHEYENNE, SALT_LAKE_CITY, 42_000, DEPARTURE)
    again = providers.route_options(CHEYENNE, SALT_LAKE_CITY, 42_000, DEPARTURE)

    assert searches == [(CHEYENNE, SALT_LAKE_CITY, 42_000, DEPARTURE)]
    assert again.routes[0].points == first.routes[0].points


def test_a_departure_within_the_same_minute_is_the_same_trip(searches: list[tuple]) -> None:
    providers.route_options(CHEYENNE, SALT_LAKE_CITY, 42_000, DEPARTURE)
    providers.route_options(CHEYENNE, SALT_LAKE_CITY, 42_000, DEPARTURE + timedelta(seconds=40))

    assert len(searches) == 1


@pytest.mark.parametrize(
    "other_trip",
    [
        (DENVER, SALT_LAKE_CITY, 42_000, DEPARTURE),
        (CHEYENNE, DENVER, 42_000, DEPARTURE),
        (SALT_LAKE_CITY, CHEYENNE, 42_000, DEPARTURE),
        (CHEYENNE, SALT_LAKE_CITY, 30_000, DEPARTURE),
        (CHEYENNE, SALT_LAKE_CITY, 42_000, DEPARTURE + timedelta(minutes=1)),
    ],
)
def test_any_change_to_the_trip_is_routed_again(searches: list[tuple], other_trip: tuple) -> None:
    providers.route_options(CHEYENNE, SALT_LAKE_CITY, 42_000, DEPARTURE)
    providers.route_options(*other_trip)

    assert len(searches) == 2


def test_routes_are_kept_apart_from_the_small_entries_in_a_cache_with_few_places(
    searches: list[tuple],
) -> None:
    limit = settings.CACHES["routes"]["OPTIONS"]["MAX_ENTRIES"]
    cache.set("forecast", "stays")

    for minute in range(limit * 3):
        providers.route_options(
            CHEYENNE, SALT_LAKE_CITY, 42_000, DEPARTURE + timedelta(minutes=minute)
        )

    # Route options are megabytes each; however many trips are planned, only a few are held.
    assert limit <= 30
    assert len(caches["routes"]._cache) <= limit
    assert len(cache._cache) == 1
    assert cache.get("forecast") == "stays"


def test_the_same_text_is_searched_once_whatever_its_case_and_spacing(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    searched: list[str] = []

    class FakePlaces:
        def search(self, text: str) -> list[Place]:
            searched.append(text)
            return [Place("Cheyenne, WY", CHEYENNE)]

    monkeypatch.setattr(providers, "places", FakePlaces)

    assert providers.search_places("Chey") == [Place("Cheyenne, WY", CHEYENNE)]
    assert providers.search_places("  chey ") == [Place("Cheyenne, WY", CHEYENNE)]
    providers.search_places("cheyenne")

    assert searched == ["Chey", "cheyenne"]


def test_weather_goes_through_the_cache_and_is_built_once() -> None:
    assert isinstance(providers.weather(), CachedWeather)
    assert providers.weather() is providers.weather()
