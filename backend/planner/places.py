"""Turning what the driver types into places on the map (TomTom Search API).

Like routing, the request URL contains the API key, so errors raised here
never carry the URL.
"""

from dataclasses import dataclass
from typing import Any
from urllib.parse import quote

import httpx
from django.conf import settings

from planner.domain.geo import LatLon

BASE_URL = "https://api.tomtom.com/search/2/search"
TIMEOUT = httpx.Timeout(10.0, connect=5.0)
# Cities, towns, streets and street addresses; no shops or other businesses.
PLACE_KINDS = "Geo,PAD,Addr,Str"
COUNTRIES = "US,CA,MX"


class PlaceSearchUnavailable(Exception):
    """The place search failed. The message is safe to show to the user."""


@dataclass(frozen=True)
class Place:
    label: str
    location: LatLon


class TomTomPlaces:
    def __init__(self, api_key: str, client: httpx.Client | None = None) -> None:
        if not api_key:
            raise PlaceSearchUnavailable("Place search is not set up: TOMTOM_API_KEY is missing.")
        self._api_key = api_key
        self._client = client or httpx.Client(timeout=TIMEOUT)

    @classmethod
    def from_settings(cls) -> "TomTomPlaces":
        return cls(settings.TOMTOM_API_KEY)

    def search(self, text: str, limit: int = 5) -> list[Place]:
        """Places matching what has been typed so far, best match first."""
        params = {
            "key": self._api_key,
            "typeahead": "true",
            "limit": str(limit),
            "countrySet": COUNTRIES,
            "idxSet": PLACE_KINDS,
        }
        try:
            response = self._client.get(f"{BASE_URL}/{quote(text, safe='')}.json", params=params)
        except httpx.HTTPError:
            raise PlaceSearchUnavailable("The place search could not be reached.") from None
        if response.status_code == 429:
            raise PlaceSearchUnavailable(
                "The place search is receiving too many requests. Try again in a moment."
            )
        if response.status_code != 200:
            raise PlaceSearchUnavailable(f"The place search failed (HTTP {response.status_code}).")

        try:
            results = response.json()["results"]
            places = [place for result in results if (place := _place(result)) is not None]
        except (ValueError, KeyError, TypeError):
            raise PlaceSearchUnavailable(
                "The place search sent an answer that could not be read."
            ) from None
        # A city and its county can share a label; show each label once, best match first.
        by_label: dict[str, Place] = {}
        for place in places:
            by_label.setdefault(place.label, place)
        return list(by_label.values())


def _place(result: dict[str, Any]) -> Place | None:
    """A place from one search result, or None when the result has no usable label."""
    label = result.get("address", {}).get("freeformAddress")
    if not isinstance(label, str) or not label:
        return None
    position = result["position"]
    return Place(label, (float(position["lat"]), float(position["lon"])))
