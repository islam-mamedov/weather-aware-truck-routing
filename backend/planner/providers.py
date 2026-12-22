"""The outside services the views use, built once per process and cached.

Views go through this module so that tests can swap any service for a fake.
"""

import hashlib
from datetime import datetime
from functools import cache

from django.core.cache import cache as django_cache
from django.core.cache import caches

from planner.domain.geo import LatLon
from planner.places import Place, TomTomPlaces
from planner.routing.options import RouteOptions, find_route_options
from planner.routing.tomtom import TomTomRouter
from planner.weather.base import WeatherProvider
from planner.weather.cache import CachedWeather
from planner.weather.open_meteo import OpenMeteo

# Typical traffic for a departure time does not change within minutes.
ROUTES_TTL_SECONDS = 10 * 60
PLACES_TTL_SECONDS = 24 * 60 * 60


@cache
def router() -> TomTomRouter:
    return TomTomRouter.from_settings()


@cache
def weather() -> WeatherProvider:
    return CachedWeather(OpenMeteo(), django_cache)


@cache
def places() -> TomTomPlaces:
    return TomTomPlaces.from_settings()


def route_options(
    origin: LatLon, destination: LatLon, load_lb: float, departure: datetime
) -> RouteOptions:
    """Route options for a trip, reusing a recent answer for the same trip."""
    key = _key("routes", origin, destination, load_lb, departure.replace(second=0, microsecond=0))
    # A cache of their own: see CACHES in the settings.
    stored = caches["routes"]
    options = stored.get(key)
    if options is None:
        options = find_route_options(router(), origin, destination, load_lb, departure)
        stored.set(key, options, ROUTES_TTL_SECONDS)
    return options


def search_places(text: str) -> list[Place]:
    """Places matching the text, reusing a recent answer for the same text."""
    key = _key("places", " ".join(text.lower().split()))
    found = django_cache.get(key)
    if found is None:
        found = places().search(text)
        django_cache.set(key, found, PLACES_TTL_SECONDS)
    return found


def _key(kind: str, *parts: object) -> str:
    """A cache key of fixed length and safe characters for any input."""
    digest = hashlib.sha256(repr(parts).encode()).hexdigest()
    return f"{kind}:{digest}"
