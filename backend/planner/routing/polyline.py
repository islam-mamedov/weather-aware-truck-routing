"""The encoded polyline format: a compact text form of a list of map points."""

from planner.domain.geo import LatLon


def decode_polyline(encoded: str, precision: int = 5) -> list[LatLon]:
    """Decode an encoded polyline into ``(latitude, longitude)`` points.

    Raises ValueError when the text is cut off or holds characters outside the
    format.
    """
    factor = 10**precision
    points: list[LatLon] = []
    lat = lon = 0
    position = 0
    while position < len(encoded):
        lat_change, position = _read_number(encoded, position)
        lon_change, position = _read_number(encoded, position)
        lat += lat_change
        lon += lon_change
        points.append((lat / factor, lon / factor))
    return points


def _read_number(encoded: str, position: int) -> tuple[int, int]:
    """Read one signed number; return it with the position just after it."""
    value = shift = 0
    while True:
        if position >= len(encoded):
            raise ValueError("encoded polyline is cut off")
        chunk = ord(encoded[position]) - 63
        if not 0 <= chunk < 64:
            raise ValueError("encoded polyline has an invalid character")
        position += 1
        value |= (chunk & 0x1F) << shift
        shift += 5
        if chunk < 0x20:
            break
    return (~(value >> 1) if value & 1 else value >> 1), position
