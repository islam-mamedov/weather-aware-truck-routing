"""Weather risk at a single point on a route.

Thresholds and load rules come from the assessment brief. The README section
"Assumptions and decisions" records how the brief's open points were settled.
"""

import math
from dataclasses import dataclass
from enum import IntEnum


class RiskLevel(IntEnum):
    """Ordered so that a higher value is always the worse outcome."""

    LOW = 0
    MODERATE = 1
    HIGH = 2
    SEVERE = 3
    NO_TRAVEL = 4


@dataclass(frozen=True)
class Scale:
    """Thresholds for one weather condition.

    A value on a band's lower edge belongs to that band, so a boundary value
    takes the higher risk. ``no_travel_inclusive`` says whether the No Travel
    edge itself is No Travel (wind, "55 or more") or still Severe (rain and
    snow, "more than").
    """

    moderate_from: float
    high_from: float
    severe_from: float
    no_travel_from: float
    no_travel_inclusive: bool

    def classify(self, value: float) -> RiskLevel:
        _require_non_negative(value, "weather value")
        if value > self.no_travel_from:
            return RiskLevel.NO_TRAVEL
        if value == self.no_travel_from and self.no_travel_inclusive:
            return RiskLevel.NO_TRAVEL
        if value >= self.severe_from:
            return RiskLevel.SEVERE
        if value >= self.high_from:
            return RiskLevel.HIGH
        if value >= self.moderate_from:
            return RiskLevel.MODERATE
        return RiskLevel.LOW


WIND_GUST_MPH = Scale(25, 35, 45, 55, no_travel_inclusive=True)
RAIN_IN_PER_HR = Scale(0.10, 0.25, 0.50, 1.00, no_travel_inclusive=False)
SNOW_IN_PER_HR = Scale(0.5, 1.0, 2.0, 3.0, no_travel_inclusive=False)


@dataclass(frozen=True)
class LoadRule:
    """Raises the wind level when the load is strictly heavier than a limit."""

    wind_level: RiskLevel
    load_over_lb: float
    raised_to: RiskLevel


# The brief's third load rule, "55 mph or more is No Travel for any load", is
# already the top band of WIND_GUST_MPH.
LOAD_RULES = (
    # 45-54 mph and more than 30,000 lb -> No Travel
    LoadRule(RiskLevel.SEVERE, load_over_lb=30_000, raised_to=RiskLevel.NO_TRAVEL),
    # 35-44 mph and more than 40,000 lb -> Severe
    LoadRule(RiskLevel.HIGH, load_over_lb=40_000, raised_to=RiskLevel.SEVERE),
)


@dataclass(frozen=True)
class Weather:
    """Forecast at one place and hour, in the units the brief uses."""

    wind_gust_mph: float
    rain_in_per_hr: float
    snow_in_per_hr: float
    # Sustained wind. Shown for information; the risk level uses the gust speed.
    wind_speed_mph: float | None = None


@dataclass(frozen=True)
class Assessment:
    """Risk at one checkpoint, kept per condition so the UI can explain it."""

    wind: RiskLevel
    rain: RiskLevel
    snow: RiskLevel
    raised_by_load: bool
    """True when a load rule raised the wind level above its plain band."""

    @property
    def level(self) -> RiskLevel:
        """The checkpoint's risk: its worst condition."""
        return max(self.wind, self.rain, self.snow)


def classify_wind(gust_mph: float, load_lb: float) -> RiskLevel:
    """Wind level for a gust speed, after the load rules."""
    _require_non_negative(load_lb, "load weight")
    level = WIND_GUST_MPH.classify(gust_mph)
    for rule in LOAD_RULES:
        if level is rule.wind_level and load_lb > rule.load_over_lb:
            return rule.raised_to
    return level


def assess(weather: Weather, load_lb: float) -> Assessment:
    """Classify every condition at a checkpoint for a truck carrying ``load_lb``."""
    wind = classify_wind(weather.wind_gust_mph, load_lb)
    return Assessment(
        wind=wind,
        rain=RAIN_IN_PER_HR.classify(weather.rain_in_per_hr),
        snow=SNOW_IN_PER_HR.classify(weather.snow_in_per_hr),
        raised_by_load=wind is not WIND_GUST_MPH.classify(weather.wind_gust_mph),
    )


def _require_non_negative(value: float, name: str) -> None:
    if not math.isfinite(value) or value < 0:
        raise ValueError(f"{name} must be a finite number that is zero or more, got {value!r}")
