"""Distances and shapes on the Earth's surface, in miles.

Points are ``(latitude, longitude)`` pairs in degrees. The flat-map shortcuts
used for nearby points are not valid across the 180° meridian or near the
poles, which is fine for road routes in North America.
"""

import math
from collections.abc import Sequence
from dataclasses import dataclass
from itertools import pairwise

LatLon = tuple[float, float]

EARTH_RADIUS_MILES = 3958.7613
MILES_PER_DEGREE = EARTH_RADIUS_MILES * math.pi / 180


def haversine_miles(a: LatLon, b: LatLon) -> float:
    """Great-circle distance between two points."""
    lat_a, lat_b = math.radians(a[0]), math.radians(b[0])
    half_dlat = (lat_b - lat_a) / 2
    half_dlon = math.radians(b[1] - a[1]) / 2
    h = math.sin(half_dlat) ** 2 + math.cos(lat_a) * math.cos(lat_b) * math.sin(half_dlon) ** 2
    return 2 * EARTH_RADIUS_MILES * math.asin(math.sqrt(h))


def distance_to_path_miles(point: LatLon, path: Sequence[LatLon]) -> float:
    """Distance from a point to the nearest place on a path.

    Uses a flat map centred on the point, so it is accurate for the nearby
    parts of the path, which are the ones that decide the answer.
    """
    if not path:
        raise ValueError("path must not be empty")
    if len(path) == 1:
        return haversine_miles(point, path[0])

    lat, lon = point
    lon_scale = math.cos(math.radians(lat))
    nearest_sq = math.inf
    for (lat_a, lon_a), (lat_b, lon_b) in pairwise(path):
        # Segment end points relative to the point, in degrees of latitude.
        ax, ay = (lon_a - lon) * lon_scale, lat_a - lat
        dx, dy = (lon_b - lon_a) * lon_scale, lat_b - lat_a
        length_sq = dx * dx + dy * dy
        if length_sq:
            along = min(1.0, max(0.0, -(ax * dx + ay * dy) / length_sq))
            ax, ay = ax + along * dx, ay + along * dy
        nearest_sq = min(nearest_sq, ax * ax + ay * ay)
    return math.sqrt(nearest_sq) * MILES_PER_DEGREE


def simplify(path: Sequence[LatLon], tolerance_miles: float) -> list[LatLon]:
    """Drop points that sit within ``tolerance_miles`` of the simplified line.

    Douglas-Peucker: the first and last points always stay, and the result
    never strays further than the tolerance from the original path.
    """
    if tolerance_miles < 0:
        raise ValueError("tolerance_miles must not be negative")
    count = len(path)
    if count < 3:
        return list(path)

    lon_scale = math.cos(math.radians(sum(lat for lat, _ in path) / count))
    xs = [lon * lon_scale * MILES_PER_DEGREE for _, lon in path]
    ys = [lat * MILES_PER_DEGREE for lat, _ in path]
    tolerance_sq = tolerance_miles**2

    keep = bytearray(count)
    keep[0] = keep[-1] = 1
    pending = [(0, count - 1)]
    while pending:
        first, last = pending.pop()
        ax, ay = xs[first], ys[first]
        dx, dy = xs[last] - ax, ys[last] - ay
        length_sq = dx * dx + dy * dy
        furthest, furthest_sq = -1, tolerance_sq
        for i in range(first + 1, last):
            px, py = xs[i] - ax, ys[i] - ay
            if length_sq:
                along = min(1.0, max(0.0, (px * dx + py * dy) / length_sq))
                px, py = px - along * dx, py - along * dy
            distance_sq = px * px + py * py
            if distance_sq > furthest_sq:
                furthest, furthest_sq = i, distance_sq
        if furthest >= 0:
            keep[furthest] = 1
            pending.append((first, furthest))
            pending.append((furthest, last))
    return [point for point, kept in zip(path, keep, strict=True) if kept]


@dataclass(frozen=True)
class Area:
    """A rectangle on the map, by its edges in degrees."""

    south: float
    west: float
    north: float
    east: float

    @classmethod
    def around(cls, center: LatLon, half_size_miles: float) -> "Area":
        """A square reaching ``half_size_miles`` from the center in each direction."""
        if half_size_miles <= 0:
            raise ValueError("half_size_miles must be greater than zero")
        lat, lon = center
        dlat = half_size_miles / MILES_PER_DEGREE
        dlon = dlat / math.cos(math.radians(lat))
        return cls(south=lat - dlat, west=lon - dlon, north=lat + dlat, east=lon + dlon)

    def contains(self, point: LatLon) -> bool:
        lat, lon = point
        return self.south <= lat <= self.north and self.west <= lon <= self.east
