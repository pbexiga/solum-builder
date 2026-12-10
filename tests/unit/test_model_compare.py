"""A community card beside our model (solum/model_compare.py, D-499): a datasheet figure
met or missed, and its limits in words. The measuring is in tests/sim/test_model_compare.py."""

import math

import pytest

from solum.model_compare import meets, sheet_text
from solum.models import DatasheetRange


def sheet(**limits: float) -> DatasheetRange:
    return DatasheetRange(source="test", **limits)


@pytest.mark.parametrize(
    ("limits", "value", "met"),
    [
        ({"min": 100, "max": 300}, 200.0, True),
        ({"min": 100, "max": 300}, 99.0, False),
        ({"min": 100, "max": 300}, 301.0, False),
        ({"min": 40}, 1e6, True),
        ({"max": 0.2}, 0.21, False),
        ({"typ": 0.62, "tol": 0.05}, 0.66, True),
        ({"typ": 0.62, "tol": 0.05}, 0.68, False),
        ({"typ": 3e6}, 1.0, None),  # compared only: no limit to meet
        ({"min": 1}, None, False),  # no reading misses
        ({"min": 1}, math.nan, False),
    ],
)
def test_a_reading_meets_the_sheet_inside_its_limits(
    limits: dict[str, float], value: float | None, met: bool | None
) -> None:
    assert meets(sheet(**limits), value) is met


def test_the_sheets_limits_in_words() -> None:
    assert sheet_text(sheet(min=100, max=300), "") == "100 to 300"
    assert sheet_text(sheet(min=40), "") == "at least 40"
    assert sheet_text(sheet(max=0.2), "V") == "at most 200 mV"
    assert sheet_text(sheet(typ=0.12, tol=0.01), "V") == "120 mV ± 10 mV"
    assert sheet_text(sheet(typ=3e6), "Hz") == "typ 3 MHz"
    assert sheet_text(sheet(), "V") == "compared"


def test_every_quantity_has_a_unit() -> None:
    from solum.models import QUANTITY_NAMES, QUANTITY_UNITS

    assert set(QUANTITY_UNITS) == set(QUANTITY_NAMES)
