from collections.abc import Callable
from typing import Any

import httpx
import pytest

from planner.places import Place, PlaceSearchUnavailable, TomTomPlaces

API_KEY = "test-key-never-shown"

Handler = Callable[[httpx.Request], httpx.Response]


def search_answering(handler: Handler) -> TomTomPlaces:
    return TomTomPlaces(API_KEY, httpx.Client(transport=httpx.MockTransport(handler)))


def result(label: str | None, lat: float = 41.14, lon: float = -104.82) -> dict[str, Any]:
    address = {} if label is None else {"freeformAddress": label}
    return {"type": "Geography", "address": address, "position": {"lat": lat, "lon": lon}}


def answering(*results: dict[str, Any]) -> Handler:
    return lambda request: httpx.Response(200, json={"results": list(results)})


class Recorder:
    request: httpx.Request

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.request = request
        return httpx.Response(200, json={"results": []})


def test_searches_towns_and_addresses_in_north_america_as_the_driver_types() -> None:
    sent = Recorder()

    search_answering(sent).search("chey")

    assert sent.request.url.path == "/search/2/search/chey.json"
    params = sent.request.url.params
    assert params["key"] == API_KEY
    assert params["typeahead"] == "true"
    assert params["limit"] == "5"
    assert params["countrySet"] == "US,CA,MX"
    assert params["idxSet"] == "Geo,PAD,Addr,Str"


@pytest.mark.parametrize(
    ("text", "raw_path"),
    [
        ("Salt Lake", b"/search/2/search/Salt%20Lake.json"),
        ("a/b?key=x&limit=99", b"/search/2/search/a%2Fb%3Fkey%3Dx%26limit%3D99.json"),
        ("../../routing", b"/search/2/search/..%2F..%2Frouting.json"),
    ],
)
def test_what_was_typed_cannot_change_the_request(text: str, raw_path: bytes) -> None:
    sent = Recorder()

    search_answering(sent).search(text)

    assert sent.request.url.raw_path.split(b"?")[0] == raw_path
    assert sent.request.url.params["key"] == API_KEY
    assert sent.request.url.params["limit"] == "5"


def test_reads_the_label_and_position_of_each_place() -> None:
    answer = answering(
        result("Cheyenne, WY", 41.14024, -104.818802), result("Cheyenne, OK", 35.6, -99.7)
    )

    assert search_answering(answer).search("chey") == [
        Place("Cheyenne, WY", (41.14024, -104.818802)),
        Place("Cheyenne, OK", (35.6, -99.7)),
    ]


def test_each_label_is_listed_once_keeping_the_best_match() -> None:
    answer = answering(
        result("Salt Lake City, UT", 40.75, -111.88),
        result("South Salt Lake, UT", 40.71, -111.88),
        result("Salt Lake City, UT", 40.66, -111.92),
    )

    assert search_answering(answer).search("salt lake") == [
        Place("Salt Lake City, UT", (40.75, -111.88)),
        Place("South Salt Lake, UT", (40.71, -111.88)),
    ]


def test_results_without_a_label_are_left_out() -> None:
    answer = answering(result(None), result(""), result("Cheyenne, WY"))
    assert [place.label for place in search_answering(answer).search("chey")] == ["Cheyenne, WY"]


def test_nothing_found_is_an_empty_list() -> None:
    assert search_answering(answering()).search("zzzzqqqq") == []


def timing_out(request: httpx.Request) -> httpx.Response:
    raise httpx.ReadTimeout("timed out", request=request)


@pytest.mark.parametrize(
    ("handler", "message"),
    [
        (lambda request: httpx.Response(429), "too many requests"),
        (lambda request: httpx.Response(403), "HTTP 403"),
        (lambda request: httpx.Response(500), "HTTP 500"),
        (timing_out, "could not be reached"),
        (lambda request: httpx.Response(200, text="<html>"), "could not be read"),
        (lambda request: httpx.Response(200, json={"unexpected": True}), "could not be read"),
        (answering({"address": {"freeformAddress": "Nowhere"}}), "could not be read"),
    ],
)
def test_trouble_is_reported_without_the_api_key(handler: Handler, message: str) -> None:
    with pytest.raises(PlaceSearchUnavailable, match=message) as caught:
        search_answering(handler).search("chey")

    assert API_KEY not in str(caught.value)
    assert caught.value.__cause__ is None
    assert caught.value.__context__ is None or caught.value.__suppress_context__


def test_a_missing_key_is_reported_before_any_request(settings: Any) -> None:
    with pytest.raises(PlaceSearchUnavailable, match="TOMTOM_API_KEY"):
        TomTomPlaces("")

    settings.TOMTOM_API_KEY = API_KEY
    assert isinstance(TomTomPlaces.from_settings(), TomTomPlaces)
