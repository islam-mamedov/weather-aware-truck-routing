"""On Vercel the page is served without Django; ``vercel.json`` must match the app."""

import json
from pathlib import Path

from django.test import Client

VERCEL_CONFIG = Path(__file__).resolve().parents[2] / "vercel.json"

# The headers that protect the page. Django sends them when it serves the page;
# on Vercel the page does not pass through Django, so vercel.json sends them.
PAGE_HEADERS = (
    "Content-Security-Policy",
    "X-Frame-Options",
    "X-Content-Type-Options",
    "Referrer-Policy",
    "Cross-Origin-Opener-Policy",
)


def vercel_page_headers() -> dict[str, str]:
    config = json.loads(VERCEL_CONFIG.read_text())
    rule = next(rule for rule in config["headers"] if rule["source"] == "/((?!api/).*)")
    return {header["key"]: header["value"] for header in rule["headers"]}


def test_vercel_sends_the_page_the_same_headers_as_django_does() -> None:
    from_django = Client().get("/api/health/")

    assert vercel_page_headers() == {name: from_django[name] for name in PAGE_HEADERS}


def test_vercel_sends_api_requests_to_django_and_the_rest_to_the_page() -> None:
    config = json.loads(VERCEL_CONFIG.read_text())

    assert config["services"]["api"] == {
        "root": "backend/",
        "entrypoint": "config.wsgi:application",
    }
    assert [(rule["source"], rule["destination"]["service"]) for rule in config["rewrites"]] == [
        ("/api/(.*)", "api"),
        ("/(.*)", "page"),
    ]
