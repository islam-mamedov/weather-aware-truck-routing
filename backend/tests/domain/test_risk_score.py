import itertools

import pytest

from planner.domain.risk import RiskLevel, Weather, assess
from planner.domain.risk_score import risk_score


def weather(gust: float = 0, rain: float = 0, snow: float = 0) -> Weather:
    return Weather(wind_gust_mph=gust, rain_in_per_hr=rain, snow_in_per_hr=snow)


GUSTS = [0, 10, 24.9, 25, 30, 34.9, 35, 40, 44.9, 45, 50, 54.9, 55, 70]
RAINS = [0, 0.05, 0.1, 0.2, 0.25, 0.4, 0.5, 0.75, 1.0, 1.01, 2]
SNOWS = [0, 0.3, 0.5, 0.8, 1.0, 1.5, 2.0, 2.5, 3.0, 3.01, 5]
LOADS = [0, 30_000, 30_001, 40_000, 40_001, 80_000]


def test_the_whole_part_of_the_score_is_always_the_risk_level() -> None:
    for gust, rain, snow, load in itertools.product(GUSTS, RAINS, SNOWS, LOADS):
        conditions = weather(gust, rain, snow)
        score = risk_score(conditions, load)

        assert int(score) == assess(conditions, load).level, (gust, rain, snow, load, score)
        assert 0 <= score <= 4


@pytest.mark.parametrize(
    ("conditions", "expected"),
    [
        (weather(), 0.0),
        (weather(gust=12.5), 0.5),  # halfway through Low (0 to 25 mph)
        (weather(gust=25), 1.0),  # the bottom edge of Moderate
        (weather(gust=30), 1.5),
        (weather(gust=40), 2.5),
        (weather(gust=47.5), 3.25),
        (weather(gust=55), 4.0),
        (weather(gust=90), 4.0),  # nothing is worse than No Travel
        (weather(rain=0.05), 0.5),
        (weather(rain=0.375), 2.5),
        (weather(rain=0.75), 3.5),
        (weather(rain=1.5), 4.0),
        (weather(snow=0.25), 0.5),
        (weather(snow=1.5), 2.5),
        (weather(snow=2.5), 3.5),
        (weather(snow=4), 4.0),
    ],
)
def test_the_fraction_is_how_far_through_the_band_the_weather_is(
    conditions: Weather, expected: float
) -> None:
    assert risk_score(conditions, load_lb=0) == pytest.approx(expected)


def test_the_top_edge_of_severe_rain_and_snow_stays_severe() -> None:
    # "More than 1.00" is No Travel, so exactly 1.00 is still Severe.
    assert risk_score(weather(rain=1.0), 0) == pytest.approx(3.99)
    assert risk_score(weather(snow=3.0), 0) == pytest.approx(3.99)


def test_the_worst_condition_sets_the_score() -> None:
    assert risk_score(weather(gust=30, rain=0.75, snow=0.25), 0) == pytest.approx(3.5)
    assert risk_score(weather(gust=40, rain=0.05, snow=1.5), 0) == pytest.approx(2.5)


def test_a_load_rule_lifts_the_wind_score_by_whole_levels() -> None:
    # 40 mph is the middle of High; over 40,000 lb it is the middle of Severe.
    assert risk_score(weather(gust=40), 40_000) == pytest.approx(2.5)
    assert risk_score(weather(gust=40), 40_001) == pytest.approx(3.5)
    # 45 to 54 mph over 30,000 lb is No Travel, which has no fraction.
    assert risk_score(weather(gust=50), 30_000) == pytest.approx(3.5)
    assert risk_score(weather(gust=50), 30_001) == 4.0
    assert assess(weather(gust=50), 30_001).level is RiskLevel.NO_TRAVEL


def test_the_score_never_falls_as_the_weather_worsens() -> None:
    for load in LOADS:
        scores = [risk_score(weather(gust=gust / 2), load) for gust in range(0, 140)]
        assert scores == sorted(scores)
    rains = [risk_score(weather(rain=rain / 100), 0) for rain in range(0, 150)]
    assert rains == sorted(rains)
    snows = [risk_score(weather(snow=snow / 20), 0) for snow in range(0, 80)]
    assert snows == sorted(snows)


def test_invalid_weather_is_rejected_as_it_is_for_the_levels() -> None:
    with pytest.raises(ValueError):
        risk_score(weather(gust=-1), 0)
    with pytest.raises(ValueError):
        risk_score(weather(), load_lb=-1)
