"""The hosted setup: one service answers for the built page and for the API."""

import gzip
import json
from pathlib import Path

import pytest
from django.test import Client

from planner import providers
from planner.places import Place


@pytest.fixture
def site(tmp_path: Path, settings) -> Client:
    """A client for the app serving a small stand-in for the built page."""
    (tmp_path / "assets").mkdir()
    (tmp_path / "index.html").write_text("<!doctype html><title>Truck routing</title>")
    script = "console.log('page')\n" * 200
    (tmp_path / "assets" / "index-D66OA37V.js").write_text(script)
    (tmp_path / "assets" / "index-D66OA37V.js.gz").write_bytes(gzip.compress(script.encode()))
    settings.WHITENOISE_ROOT = tmp_path
    # Each client builds its own middleware, so it picks the folder up.
    return Client()


def test_the_page_is_served_at_the_root_and_checked_again_soon(site: Client) -> None:
    response = site.get("/")

    assert response.status_code == 200
    assert response["Content-Type"].startswith("text/html")
    assert b"Truck routing" in b"".join(response.streaming_content)
    assert response["Cache-Control"] == "max-age=60, public"
    assert "Access-Control-Allow-Origin" not in response


def test_hashed_files_are_kept_by_the_browser_for_good(site: Client) -> None:
    response = site.get("/assets/index-D66OA37V.js")

    assert response.status_code == 200
    assert "immutable" in response["Cache-Control"]
    assert "max-age=315360000" in response["Cache-Control"]


def test_the_compressed_copy_is_sent_to_browsers_that_take_it(site: Client) -> None:
    packed = site.get("/assets/index-D66OA37V.js", headers={"Accept-Encoding": "gzip, br"})
    plain = site.get("/assets/index-D66OA37V.js")

    assert packed["Content-Encoding"] == "gzip"
    assert int(packed["Content-Length"]) < int(plain["Content-Length"]) / 10
    assert gzip.decompress(b"".join(packed.streaming_content)).startswith(b"console.log")
    assert "Content-Encoding" not in plain


def test_the_api_still_answers_beside_the_page(site: Client) -> None:
    assert site.get("/api/health/").json() == {"status": "ok"}


def test_an_unknown_address_is_a_json_404_not_the_page(site: Client) -> None:
    response = site.get("/assets/missing.js")

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "not_found"


@pytest.mark.parametrize("address", ["/", "/assets/index-D66OA37V.js", "/api/health/"])
def test_every_answer_carries_the_security_headers(site: Client, address: str) -> None:
    response = site.get(address)

    policy = dict(
        part.strip().split(" ", 1) for part in response["Content-Security-Policy"].split(";")
    )
    assert policy["default-src"] == "'self'"
    # The map's tiles, fonts and icons are the only thing fetched from elsewhere.
    assert policy["connect-src"] == "'self' https://tiles.openfreemap.org"
    assert policy["frame-ancestors"] == "'none'"
    assert policy["object-src"] == "'none'"
    assert "unsafe" not in response["Content-Security-Policy"]
    assert response["X-Frame-Options"] == "DENY"
    assert response["X-Content-Type-Options"] == "nosniff"


def test_api_answers_of_any_size_are_compressed(monkeypatch: pytest.MonkeyPatch) -> None:
    found = [Place(f"Springfield number {number}", (40.0, -90.0)) for number in range(40)]
    monkeypatch.setattr(providers, "search_places", lambda text: found)

    packed = Client().get("/api/places/?q=spring", headers={"Accept-Encoding": "gzip"})
    plain = Client().get("/api/places/?q=spring")

    assert packed["Content-Encoding"] == "gzip"
    assert len(packed.content) < len(plain.content) / 3
    assert json.loads(gzip.decompress(packed.content)) == plain.json()


def test_https_is_remembered_by_the_browser_when_the_host_says_the_request_was_secure(
    settings,
) -> None:
    settings.SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
    settings.SECURE_HSTS_SECONDS = 3600

    secure = Client().get("/api/health/", headers={"X-Forwarded-Proto": "https"})
    plain = Client().get("/api/health/")

    assert secure["Strict-Transport-Security"] == "max-age=3600"
    assert "Strict-Transport-Security" not in plain


def test_the_app_runs_without_a_built_page(settings) -> None:
    # As in development and in the backend's own CI job.
    del settings.WHITENOISE_ROOT

    assert Client().get("/api/health/").status_code == 200
    assert Client().get("/").status_code == 404
