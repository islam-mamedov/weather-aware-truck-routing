import math

import pytest

from planner.domain.risk import (
    RAIN_IN_PER_HR,
    SNOW_IN_PER_HR,
    WIND_GUST_MPH,
    RiskLevel,
    Weather,
    assess,
    classify_wind,
)

LOW, MODERATE, HIGH, SEVERE, NO_TRAVEL = RiskLevel

CALM = Weather(wind_gust_mph=0, rain_in_per_hr=0, snow_in_per_hr=0)


@pytest.mark.parametrize(
    ("gust_mph", "expected"),
    [
        (0, LOW),
        (24.9, LOW),
        (25, MODERATE),
        (34.9, MODERATE),
        (35, HIGH),
        (44.9, HIGH),
        (45, SEVERE),
        (54.9, SEVERE),
        (55, NO_TRAVEL),
        (90, NO_TRAVEL),
    ],
)
def test_wind_bands(gust_mph: float, expected: RiskLevel) -> None:
    assert WIND_GUST_MPH.classify(gust_mph) is expected


@pytest.mark.parametrize(
    ("rate", "expected"),
    [
        (0, LOW),
        (0.09, LOW),
        (0.10, MODERATE),
        (0.24, MODERATE),
        (0.25, HIGH),
        (0.49, HIGH),
        (0.50, SEVERE),
        (1.00, SEVERE),
        (1.01, NO_TRAVEL),
        (3, NO_TRAVEL),
    ],
)
def test_rain_bands(rate: float, expected: RiskLevel) -> None:
    assert RAIN_IN_PER_HR.classify(rate) is expected


@pytest.mark.parametrize(
    ("rate", "expected"),
    [
        (0, LOW),
        (0.49, LOW),
        (0.5, MODERATE),
        (0.99, MODERATE),
        (1.0, HIGH),
        (1.99, HIGH),
        (2.0, SEVERE),
        (3.0, SEVERE),
        (3.01, NO_TRAVEL),
        (6, NO_TRAVEL),
    ],
)
def test_snow_bands(rate: float, expected: RiskLevel) -> None:
    assert SNOW_IN_PER_HR.classify(rate) is expected


@pytest.mark.parametrize(
    ("gust_mph", "load_lb", "expected"),
    [
        # 45-54 mph and more than 30,000 lb -> No Travel
        (45, 30_000, SEVERE),
        (45, 30_001, NO_TRAVEL),
        (54.9, 30_001, NO_TRAVEL),
        (54.9, 0, SEVERE),
        # 35-44 mph and more than 40,000 lb -> Severe
        (35, 40_000, HIGH),
        (35, 40_001, SEVERE),
        (44.9, 40_001, SEVERE),
        (44.9, 0, HIGH),
        # the 30,000 lb limit belongs to the 45-54 band only
        (40, 35_000, HIGH),
        # a heavy load raises nothing below 35 mph
        (34.9, 80_000, MODERATE),
        (10, 80_000, LOW),
        # 55 mph or more is No Travel for any load
        (55, 0, NO_TRAVEL),
        (55, 80_000, NO_TRAVEL),
    ],
)
def test_load_rules(gust_mph: float, load_lb: float, expected: RiskLevel) -> None:
    assert classify_wind(gust_mph, load_lb) is expected


def test_risk_never_falls_as_wind_or_load_rises() -> None:
    loads = [0, 30_000, 30_001, 40_000, 40_001, 80_000]
    gusts = [mph / 2 for mph in range(0, 141)]

    for load_lb in loads:
        levels = [classify_wind(gust, load_lb) for gust in gusts]
        assert levels == sorted(levels)
    for gust in gusts:
        levels = [classify_wind(gust, load_lb) for load_lb in loads]
        assert levels == sorted(levels)


@pytest.mark.parametrize(
    ("weather", "per_condition"),
    [
        (
            Weather(wind_gust_mph=50, rain_in_per_hr=0.3, snow_in_per_hr=0.7),
            (SEVERE, HIGH, MODERATE),
        ),
        (
            Weather(wind_gust_mph=30, rain_in_per_hr=0.6, snow_in_per_hr=0.7),
            (MODERATE, SEVERE, MODERATE),
        ),
        (
            Weather(wind_gust_mph=30, rain_in_per_hr=0.3, snow_in_per_hr=2.5),
            (MODERATE, HIGH, SEVERE),
        ),
    ],
    ids=["wind is worst", "rain is worst", "snow is worst"],
)
def test_checkpoint_level_is_the_worst_condition(
    weather: Weather, per_condition: tuple[RiskLevel, RiskLevel, RiskLevel]
) -> None:
    assessment = assess(weather, load_lb=20_000)

    assert (assessment.wind, assessment.rain, assessment.snow) == per_condition
    assert assessment.level is SEVERE


def test_calm_weather_is_low_for_the_heaviest_load() -> None:
    assessment = assess(CALM, load_lb=80_000)

    assert assessment.level is LOW
    assert not assessment.raised_by_load


@pytest.mark.parametrize(
    ("load_lb", "expected_wind", "raised"),
    [(40_000, HIGH, False), (40_001, SEVERE, True)],
)
def test_assessment_says_when_the_load_raised_the_wind_level(
    load_lb: float, expected_wind: RiskLevel, raised: bool
) -> None:
    assessment = assess(
        Weather(wind_gust_mph=40, rain_in_per_hr=0, snow_in_per_hr=0), load_lb=load_lb
    )

    assert assessment.wind is expected_wind
    assert assessment.raised_by_load is raised


@pytest.mark.parametrize("bad_value", [-1, math.nan, math.inf])
def test_invalid_numbers_are_rejected(bad_value: float) -> None:
    with pytest.raises(ValueError):
        WIND_GUST_MPH.classify(bad_value)
    with pytest.raises(ValueError):
        classify_wind(10, load_lb=bad_value)
    with pytest.raises(ValueError):
        assess(Weather(wind_gust_mph=0, rain_in_per_hr=bad_value, snow_in_per_hr=0), load_lb=0)
