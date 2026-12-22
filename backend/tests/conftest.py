import pytest
from django.core.cache import caches

from planner import providers


@pytest.fixture(autouse=True)
def fresh_caches():
    """Stored forecasts, routes, request counts and service objects never leak between tests."""
    _clear_caches()
    for build in (providers.router, providers.weather, providers.places):
        build.cache_clear()
    yield
    _clear_caches()


def _clear_caches() -> None:
    for cache in caches.all(initialized_only=False):
        cache.clear()
