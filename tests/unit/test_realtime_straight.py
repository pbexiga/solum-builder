"""A supply chip's formula as a straight line where the circuit rests (D-1011)."""

import math

import pytest

from solum.realtime.cards import Unreadable
from solum.realtime.straight import Line, straight_line

VOLTS = {"a": 3.0, "b": 1.0}


def line(formula: str) -> Line:
    return straight_line(formula, lambda n: Line(VOLTS[n], {n: 1.0}))


@pytest.mark.parametrize(
    ("formula", "value", "slope"),  # by v(a)
    [
        ("2*v(a,b)-0.5", 3.5, 2.0),
        ("-v(a)^2", -9.0, -6.0),
        ("2/v(a)", 2 / 3, -2 / 9),
        ("v(a)*v(a)/v(b)", 9.0, 6.0),
        ("max(v(a),2)+min(v(a),2)", 5.0, 1.0),
        ("ln(v(a))+exp(-v(a))", math.log(3) + math.exp(-3), 1 / 3 - math.exp(-3)),
        ("tanh(v(a)-3)", 0.0, 1.0),
        ("abs(v(b)-v(a))", 2.0, 1.0),
        ("(v(a)<5?2*v(a):7)", 6.0, 2.0),
        ("(v(a)<1?0:(v(a)<2?1:4*v(a)))", 12.0, 4.0),
        ("(1+tanh(8*sin(3e4*time)))*v(a)", 3.0, 1.0),  # a pump's pulses, at their average
    ],
)
def test_values_and_slopes(formula: str, value: float, slope: float) -> None:
    got = line(formula)
    assert got.value == pytest.approx(value)
    assert got.slopes.get("a", 0.0) == pytest.approx(slope)


def test_its_constant_is_what_no_volts_leave() -> None:
    """9 - (6·3): the tangent of v² at 3 V meets 0 V at -9."""
    assert line("v(a)^2").constant(VOLTS) == pytest.approx(-9.0)


@pytest.mark.parametrize("formula", ["v(a", "2 $ 3", "table(v(a),1)", "1 2", ""])
def test_what_it_cant_read(formula: str) -> None:
    with pytest.raises(Unreadable):
        line(formula)
