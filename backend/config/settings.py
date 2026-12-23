"""Django settings for the weather-aware truck routing API.

The API is stateless: it has no database, sessions or user accounts, so the
matching Django apps and middleware are left out. Configuration comes from
environment variables; see ``.env.example``.

The page and the API always share one address, so no cross-origin setup is
needed. On Vercel the page is served for the app (``vercel.json``); run as one
server, this app serves the built page itself (``frontend/dist``).
"""

import os
import secrets
from pathlib import Path

from django.core.exceptions import ImproperlyConfigured
from django.utils.csp import CSP
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")


def env_list(name: str, default: str = "") -> list[str]:
    """Read a comma-separated environment variable as a list of trimmed values."""
    return [item.strip() for item in os.environ.get(name, default).split(",") if item.strip()]


def env_count(name: str) -> int | None:
    """Read a whole number that is zero or more; None when the variable is unset or empty."""
    value = os.environ.get(name, "").strip()
    if not value:
        return None
    if not value.isdecimal():
        raise ImproperlyConfigured(f"{name} must be a whole number, got {value!r}.")
    return int(value)


def env_secret(name: str) -> str:
    """Read a secret; when the variable is unset or empty, make a fresh random one."""
    return os.environ.get(name, "").strip() or secrets.token_urlsafe(50)


DEBUG = os.environ.get("DJANGO_DEBUG", "false").lower() == "true"

# Django needs a key, but this app signs nothing: it has no sessions, cookies
# or tokens. So the key only has to exist and be impossible to guess, and one
# made fresh at each start is as good as a stored one. A host's build step can
# also load these settings before any variable is set, which must not fail.
SECRET_KEY = env_secret("DJANGO_SECRET_KEY")

ALLOWED_HOSTS = env_list("DJANGO_ALLOWED_HOSTS", "localhost,127.0.0.1" if DEBUG else "")

INSTALLED_APPS = [
    "rest_framework",
    "planner",
]

# The security headers come first so that they are also on the page's own
# files, which WhiteNoise answers without going further down the list.
MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "django.middleware.csp.ContentSecurityPolicyMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
    # Before CommonMiddleware, which is where the host name is checked.
    "planner.middleware.HealthCheckMiddleware",
    "django.middleware.gzip.GZipMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "django.middleware.common.CommonMiddleware",
]

ROOT_URLCONF = "config.urls"
WSGI_APPLICATION = "config.wsgi.application"

DATABASES: dict[str, dict[str, object]] = {}

REST_FRAMEWORK = {
    "DEFAULT_RENDERER_CLASSES": ["rest_framework.renderers.JSONRenderer"],
    "DEFAULT_PARSER_CLASSES": ["rest_framework.parsers.JSONParser"],
    "DEFAULT_AUTHENTICATION_CLASSES": [],
    "DEFAULT_PERMISSION_CLASSES": [],
    "UNAUTHENTICATED_USER": None,
    "EXCEPTION_HANDLER": "planner.errors.exception_handler",
    # Per client address. Each plan spends routing and weather quota.
    "DEFAULT_THROTTLE_RATES": {"plan": "20/min", "heatmap": "20/min", "places": "120/min"},
    # How many proxies of the host stand in front of the app. Each one adds the
    # address it heard from to the end of X-Forwarded-For, so the client is
    # that many places from the end. Unset, the whole header is taken as the
    # client, and a caller could dodge the limits by making the header up.
    "NUM_PROXIES": env_count("DJANGO_NUM_PROXIES"),
}

# Forecasts, route options and place searches are kept in memory for a while.
# Nothing needs to outlive the process, so there is no cache server to run.
CACHES = {
    "default": {
        "BACKEND": "django.core.cache.backends.locmem.LocMemCache",
        "OPTIONS": {"MAX_ENTRIES": 20_000},
    },
    # Route options are large (up to about 5 MB for a coast-to-coast trip), and
    # an entry past its time is only dropped once its cache is full. They get a
    # small cache of their own so that they cannot fill the server's memory.
    "routes": {
        "BACKEND": "django.core.cache.backends.locmem.LocMemCache",
        "LOCATION": "routes",
        "OPTIONS": {"MAX_ENTRIES": 24},
    },
}

# The built page. In development Vite serves the page and this folder may not exist.
FRONTEND_DIST = BASE_DIR.parent / "frontend" / "dist"
if FRONTEND_DIST.is_dir():
    WHITENOISE_ROOT = FRONTEND_DIST
WHITENOISE_INDEX_FILE = True
WHITENOISE_USE_FINDERS = False
# The page is only ever loaded from this same address.
WHITENOISE_ALLOW_ALL_ORIGINS = False


def is_hashed_asset(path: str, url: str) -> bool:
    """Vite puts a hash of each file's content in its name, so these never change."""
    return url.startswith("/assets/")


# Browsers may keep hashed files for good; index.html is checked again each minute.
WHITENOISE_IMMUTABLE_FILE_TEST = is_hashed_asset

# What the page may load and where it may connect. The map draws its tiles,
# fonts and icons from one outside host; everything else is the app's own.
# vercel.json repeats these headers for the page; a test keeps the two the same.
MAP_TILES_ORIGIN = "https://tiles.openfreemap.org"
SECURE_CSP = {
    "default-src": [CSP.SELF],
    "connect-src": [CSP.SELF, MAP_TILES_ORIGIN],
    "img-src": [CSP.SELF, "data:", "blob:"],
    "worker-src": [CSP.SELF, "blob:"],
    "object-src": [CSP.NONE],
    "base-uri": [CSP.SELF],
    "form-action": [CSP.SELF],
    "frame-ancestors": [CSP.NONE],
}

# Set when the host serves the app over HTTPS behind its own proxy.
if os.environ.get("DJANGO_HTTPS", "false").lower() == "true":
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
    SECURE_HSTS_SECONDS = 365 * 24 * 60 * 60
    SECURE_HSTS_INCLUDE_SUBDOMAINS = True

SILENCED_SYSTEM_CHECKS = [
    # No cookies, sessions or logins exist, so there is no request to forge.
    "security.W003",
    # The host redirects HTTP to HTTPS before a request reaches the app.
    "security.W008",
    # Browser preload lists take whole registered domains, not a host's subdomain.
    "security.W021",
]

# Routing provider key. It stays on the server and is never sent to the browser.
TOMTOM_API_KEY = os.environ.get("TOMTOM_API_KEY", "")

LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "loggers": {
        # The HTTP client logs every request URL at INFO, and the routing
        # provider's URL contains the API key. Keep those lines out of the logs.
        "httpx": {"level": "WARNING"},
        "httpcore": {"level": "WARNING"},
    },
}

LANGUAGE_CODE = "en-us"
TIME_ZONE = "UTC"
USE_I18N = False
USE_TZ = True
