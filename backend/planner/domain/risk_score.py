"""A finer risk number than the five levels, for shading the map.

A risk level is one of five steps, and a map shaded in steps looks like a
patchwork. The score adds how far through its level's band the weather is:
1.0 is the bottom edge of Moderate, 1.5 its middle, 2.0 the bottom edge of
High. Its whole part is always the level `assess` gives, so the shading can
never disagree with the routes drawn on top of it.
"""

from planner.domain.risk import (
    RAIN_IN_PER_HR,
    SNOW_IN_PER_HR,
    WIND_GUST_MPH,
    RiskLevel,
    Scale,
    Weather,
    assess,
)

# A value on a band's top edge can still belong to the band (rain of exactly
# 1.00 in/hr is Severe). Its share stops short of 1 so the score stays inside.
MAX_BAND_SHARE = 0.99


def risk_score(weather: Weather, load_lb: float) -> float:
    """The risk for a truck carrying ``load_lb``, from 0.0 to 4.0: the worst condition's score."""
    assessment = assess(weather, load_lb)
    return max(
        # A load rule raises the wind level; the gust keeps its place within the band.
        _score(assessment.wind, WIND_GUST_MPH, weather.wind_gust_mph),
        _score(assessment.rain, RAIN_IN_PER_HR, weather.rain_in_per_hr),
        _score(assessment.snow, SNOW_IN_PER_HR, weather.snow_in_per_hr),
    )


def _score(level: RiskLevel, scale: Scale, value: float) -> float:
    if level is RiskLevel.NO_TRAVEL:
        return float(RiskLevel.NO_TRAVEL)
    return level + _band_share(scale, value)


def _band_share(scale: Scale, value: float) -> float:
    """How far ``value`` is through its own band on the scale, from 0 up to just under 1."""
    edges = (0.0, scale.moderate_from, scale.high_from, scale.severe_from, scale.no_travel_from)
    band = scale.classify(value)
    low, high = edges[band], edges[band + 1]
    return min((value - low) / (high - low), MAX_BAND_SHARE)
