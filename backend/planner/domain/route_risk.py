"""Risk along a whole route: how many miles fall at each level.

A checkpoint is a point sample. To turn samples into miles, each checkpoint
stands for the stretch of road reaching halfway to its neighbours, so the
stretches cover the route exactly once.
"""

import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from itertools import pairwise

from planner.domain.risk import RiskLevel


@dataclass(frozen=True)
class CheckpointRisk:
    mile: float
    """Distance from the origin along the route."""
    level: RiskLevel | None
    """None when there is no forecast for the arrival time."""


@dataclass(frozen=True)
class RouteRisk:
    total_miles: float
    travel_seconds: float
    miles_by_level: Mapping[RiskLevel, float]
    """Every level is present, with 0.0 where the route has none."""
    unknown_miles: float
    """Miles whose checkpoint has no forecast. They count toward no level."""
    average_risk: float | None
    """Distance-weighted mean level (Low = 0 ... No Travel = 4) over the miles
    that have a forecast; None when none do."""
    worst_level: RiskLevel | None

    @property
    def no_travel_miles(self) -> float:
        return self.miles_by_level[RiskLevel.NO_TRAVEL]

    @property
    def severe_miles(self) -> float:
        return self.miles_by_level[RiskLevel.SEVERE]

    @property
    def high_miles(self) -> float:
        return self.miles_by_level[RiskLevel.HIGH]

    @property
    def is_travel_advised(self) -> bool:
        """False as soon as any checkpoint is No Travel, however short its stretch."""
        return self.worst_level is not RiskLevel.NO_TRAVEL


def segment_bounds(
    checkpoint_miles: Sequence[float], total_miles: float
) -> list[tuple[float, float]]:
    """The stretch of road each checkpoint stands for, as (start mile, end mile).

    The boundary between two neighbouring checkpoints is the midpoint between
    them. The first stretch starts at mile 0 and the last ends at the end of
    the route, so the stretches cover the route exactly once.
    """
    if not math.isfinite(total_miles) or total_miles <= 0:
        raise ValueError(f"total_miles must be a positive number, got {total_miles!r}")
    if not checkpoint_miles:
        raise ValueError("a route needs at least one checkpoint")
    if any(not 0 <= mile <= total_miles for mile in checkpoint_miles):
        raise ValueError("every checkpoint must lie between mile 0 and the end of the route")
    if any(later < earlier for earlier, later in pairwise(checkpoint_miles)):
        raise ValueError("checkpoints must be ordered by distance from the origin")

    midpoints = [(earlier + later) / 2 for earlier, later in pairwise(checkpoint_miles)]
    return list(pairwise([0.0, *midpoints, total_miles]))


def segment_lengths(checkpoint_miles: Sequence[float], total_miles: float) -> list[float]:
    """Miles of road each checkpoint stands for; they add up to ``total_miles``."""
    return [end - start for start, end in segment_bounds(checkpoint_miles, total_miles)]


def summarize_route(
    checkpoints: Sequence[CheckpointRisk], total_miles: float, travel_seconds: float
) -> RouteRisk:
    """Add up the miles at each risk level for one route."""
    if not math.isfinite(travel_seconds) or travel_seconds < 0:
        raise ValueError(f"travel_seconds must be zero or more, got {travel_seconds!r}")
    lengths = segment_lengths([checkpoint.mile for checkpoint in checkpoints], total_miles)

    miles_at: dict[RiskLevel | None, list[float]] = {level: [] for level in (*RiskLevel, None)}
    for checkpoint, length in zip(checkpoints, lengths, strict=True):
        miles_at[checkpoint.level].append(length)

    miles_by_level = {level: math.fsum(miles_at[level]) for level in RiskLevel}
    forecast_miles = math.fsum(miles_by_level.values())
    weighted_levels = math.fsum(level * miles for level, miles in miles_by_level.items())
    known_levels = [checkpoint.level for checkpoint in checkpoints if checkpoint.level is not None]

    return RouteRisk(
        total_miles=total_miles,
        travel_seconds=travel_seconds,
        miles_by_level=miles_by_level,
        unknown_miles=math.fsum(miles_at[None]),
        average_risk=weighted_levels / forecast_miles if forecast_miles > 0 else None,
        worst_level=max(known_levels, default=None),
    )
