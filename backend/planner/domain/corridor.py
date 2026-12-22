"""The grid of places around the routes where the heatmap samples the weather.

Grid points sit on a fixed lattice of whole multiples of the cell size, so
trips through the same region ask for the same places and can share stored
forecasts. The cell size adapts to the trip: the finest one that keeps the
number of points, and so the number of weather calls, within a budget.
"""

import math
from collections.abc import Iterator, Sequence
from dataclasses import dataclass

from planner.domain.geo import MILES_PER_DEGREE, LatLon, haversine_miles
from planner.domain.route import Route

# Finest first. The last one is used however many points it needs.
CELL_SIZES_DEGREES = (0.1, 0.25, 0.5, 1.0, 1.5, 2.0, 3.0, 4.0)
# Each grid point costs one weather call; see the provider's limits in the README.
MAX_CELLS = 120
# How far from a route the grid reaches: this share of the cell size, but never
# less than the minimum, so even a short trip shows the weather around it.
REACH_IN_CELLS = 0.75
MIN_REACH_MILES = 20.0
# Routes are walked in steps this small compared with the reach, so no grid
# point near a bend is missed.
STEPS_PER_REACH = 4


@dataclass(frozen=True)
class Grid:
    cell_degrees: float
    # South to north, then west to east.
    points: tuple[LatLon, ...]


def corridor_grid(routes: Sequence[Route], max_cells: int = MAX_CELLS) -> Grid:
    """The lattice points near any of the routes, at the finest size within the budget."""
    if not routes:
        raise ValueError("there are no routes to build a grid around")
    for size in CELL_SIZES_DEGREES:
        is_coarsest = size == CELL_SIZES_DEGREES[-1]
        nodes = _nodes_near(routes, size, math.inf if is_coarsest else max_cells)
        if nodes is not None:
            return Grid(size, tuple(_position(node, size) for node in sorted(nodes)))
    raise AssertionError("the coarsest grid has no limit, so it always fits")


def reach_miles(cell_degrees: float) -> float:
    """How far from a route a grid point of this cell size can be."""
    return max(MIN_REACH_MILES, REACH_IN_CELLS * cell_degrees * MILES_PER_DEGREE)


def _position(node: tuple[int, int], size: float) -> LatLon:
    row, column = node
    # Rounded so that 3 * 0.1 is 0.3, not 0.30000000000000004.
    return (round(row * size, 6), round(column * size, 6))


def _nodes_near(routes: Sequence[Route], size: float, limit: float) -> set[tuple[int, int]] | None:
    """Lattice points within reach of a route, and those the routes enclose.

    None as soon as there are more than ``limit``.
    """
    reach = reach_miles(size)
    step = reach / STEPS_PER_REACH
    nodes: set[tuple[int, int]] = set()
    for route in routes:
        steps = max(1, math.ceil(route.total_miles / step))
        for index in range(steps + 1):
            point, _ = route.position_at(route.total_miles * index / steps)
            nodes.update(_nodes_within(point, size, reach))
            if len(nodes) > limit:
                return None
    nodes |= _enclosed(nodes)
    return nodes if len(nodes) <= limit else None


def _enclosed(nodes: set[tuple[int, int]]) -> set[tuple[int, int]]:
    """Lattice points that ``nodes`` surround on all sides.

    The routes of one trip leave and arrive together, so the country between
    two of them is ringed by grid points. Filling it in shows the weather a
    driver would cross when weighing one route against the other.
    """
    rows = [row for row, _ in nodes]
    columns = [column for _, column in nodes]
    # A margin of one all round is outside for certain; flood inward from it.
    south, north = min(rows) - 1, max(rows) + 1
    west, east = min(columns) - 1, max(columns) + 1
    outside = {(south, west)}
    frontier = [(south, west)]
    while frontier:
        row, column = frontier.pop()
        for neighbour in (
            (row + 1, column),
            (row - 1, column),
            (row, column + 1),
            (row, column - 1),
        ):
            inside_box = south <= neighbour[0] <= north and west <= neighbour[1] <= east
            if inside_box and neighbour not in nodes and neighbour not in outside:
                outside.add(neighbour)
                frontier.append(neighbour)
    return {
        (row, column)
        for row in range(south, north + 1)
        for column in range(west, east + 1)
        if (row, column) not in nodes and (row, column) not in outside
    }


def _nodes_within(point: LatLon, size: float, reach: float) -> Iterator[tuple[int, int]]:
    lat, lon = point
    lat_span = reach / MILES_PER_DEGREE
    # Meridians close in toward the poles; the floor keeps the span finite there.
    lon_span = lat_span / max(math.cos(math.radians(lat)), 0.01)
    for row in range(math.ceil((lat - lat_span) / size), math.floor((lat + lat_span) / size) + 1):
        for column in range(
            math.ceil((lon - lon_span) / size), math.floor((lon + lon_span) / size) + 1
        ):
            if haversine_miles(point, _position((row, column), size)) <= reach:
                yield (row, column)
