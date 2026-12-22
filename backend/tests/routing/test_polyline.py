import pytest

from planner.routing.polyline import decode_polyline
from tests.support import encode_polyline

# The worked example from the format's published description.
REFERENCE_TEXT = "_p~iF~ps|U_ulLnnqC_mqNvxq`@"
REFERENCE_POINTS = [(38.5, -120.2), (40.7, -120.95), (43.252, -126.453)]


def test_decodes_the_reference_example() -> None:
    assert decode_polyline(REFERENCE_TEXT) == REFERENCE_POINTS


def test_empty_text_is_no_points() -> None:
    assert decode_polyline("") == []


def test_decoding_reverses_encoding() -> None:
    points = [(41.13983, -104.82001), (41.10521, -105.24287), (-33.86882, 151.20929), (0.0, 0.0)]
    assert decode_polyline(encode_polyline(points)) == points


def test_precision_sets_the_number_of_decimal_places() -> None:
    points = [(41.1398312, -104.8200145), (41.1052177, -105.2428713)]
    assert decode_polyline(encode_polyline(points, precision=7), precision=7) == points


@pytest.mark.parametrize(
    "text",
    [
        REFERENCE_TEXT[:-1],  # last number cut short
        REFERENCE_TEXT[:5],  # a latitude with no longitude
        "_p~iF ~ps|U",  # a character outside the format
    ],
)
def test_damaged_text_is_rejected(text: str) -> None:
    with pytest.raises(ValueError):
        decode_polyline(text)
