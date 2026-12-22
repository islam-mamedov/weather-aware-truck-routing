"""Checkpoints: the places along a route where the weather is sampled.

Each checkpoint carries the time the truck is expected to arrive there, so the
forecast can be read for that moment and not for the departure time.
"""

from dataclasses import dataclass
from datetime import datetime, timedelta

from planner.domain.geo import LatLon
from planner.domain.route import Route

INTERVAL_CHOICES_MILES = (10, 25, 50)

# A regular checkpoint this close to the destination adds nothing, because the
# destination is always sampled.
MIN_FINAL_HOP_MILES = 1.0


@dataclass(frozen=True)
class Checkpoint:
    mile: float
    location: LatLon
    eta: datetime


def default_interval_miles(total_miles: float) -> int:
    """The sampling interval used when the driver has not picked one.

    Short trips get dense sampling; long trips get sparser sampling so the
    number of weather lookups stays reasonable.
    """
    if total_miles <= 150:
        return 10
    if total_miles <= 500:
        return 25
    return 50


def checkpoint_miles(total_miles: float, interval_miles: float) -> list[float]:
    """Mile markers to sample: the origin, every interval, and the destination."""
    if total_miles <= 0:
        raise ValueError("total_miles must be greater than zero")
    if interval_miles <= 0:
        raise ValueError("interval_miles must be greater than zero")

    miles = [0.0]
    count = 1
    while count * interval_miles <= total_miles - MIN_FINAL_HOP_MILES:
        miles.append(float(count * interval_miles))
        count += 1
    miles.append(total_miles)
    return miles


def sample_checkpoints(
    route: Route, interval_miles: float, departure: datetime
) -> list[Checkpoint]:
    """Checkpoints along a route with the arrival time at each.

    The arrival time is the departure time plus the routing provider's driving
    time to that point. ``departure`` must carry a time zone.
    """
    if departure.tzinfo is None or departure.utcoffset() is None:
        raise ValueError("departure must include a time zone")

    checkpoints = []
    for mile in checkpoint_miles(route.total_miles, interval_miles):
        location, seconds = route.position_at(mile)
        checkpoints.append(Checkpoint(mile, location, departure + timedelta(seconds=seconds)))
    return checkpoints
