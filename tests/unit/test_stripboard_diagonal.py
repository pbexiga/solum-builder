"""Two-legged parts lying across the grid (B3, D-418): the least span as a distance, the
holes and outline of a tilted body, and its overlaps by separating axes. Figures worked
by hand: a ¼ W resistor's body is 6.3 × 2.5 mm, the holes 2.54 mm apart."""

import math

import pytest

from solum.circuit.schema import Capacitor, Resistor
from solum.guides import footprint_table
from solum.models import load_models
from solum.stripboard.board import Layout, Placed
from solum.stripboard.check import outline_overlaps, placement_faults
from solum.stripboard.footprints import (
    Outline,
    body_holes,
    body_outline,
    leg_problem,
    one_board_part,
    outline_overlap,
)
from tests.unit.test_stripboard import LIBRARY

MODELS = load_models([LIBRARY / "models"])
TABLE = footprint_table(LIBRARY)
R1 = one_board_part(Resistor(ref="R1", pos=(0, 0), type="resistor", value=10e3), MODELS, TABLE)
R2 = one_board_part(Resistor(ref="R2", pos=(0, 0), type="resistor", value=1e3), MODELS, TABLE)
C1 = one_board_part(
    Capacitor(ref="C1", pos=(0, 0), type="capacitor", value=100e-6, kind="electrolytic"),
    MODELS,
    TABLE,
)
A1_D2 = {"1": (0, 0), "2": (3, 1)}  # √10 = 3.16 holes apart


def test_the_least_span_is_a_distance_in_holes() -> None:
    """R1 lies flat at least 3 apart: A1 to D2 is 3.16 (fine), A1 to C3 2.83 (too close);
    standing stays square to the grid; a radial goes across too."""
    assert leg_problem(R1, A1_D2, False) is None
    assert leg_problem(R1, {"1": (0, 0), "2": (2, 2)}, False) == (
        "R1 lying flat needs its legs at least 3 holes apart."
    )
    assert leg_problem(R1, {"1": (0, 0), "2": (1, 1)}, True) == (
        "R1 standing needs its legs in one row or one column."
    )
    assert leg_problem(C1, {"1": (0, 0), "2": (1, 1)}, False) is None  # 1.41 ≥ 1
    assert leg_problem(R1, {"1": (0, 0), "2": (3, 0)}, False) is None  # square: as before


def test_a_tilted_body_covers_the_holes_whose_centres_are_inside_it() -> None:
    """R1 from A1 to D2: its middle at (1.5, 0.5) holes, along (3, 1)/√10. B1 is
    (−1.27, −1.27) mm from the middle: 1.61 along (under 3.15) and 0.80 across (under
    1.25): covered, and C2 likewise. B2 is 0.80 along but 1.61 across: clear, C1 too.
    Square from A1 to D1 it covers B1 and C1."""
    assert body_holes(R1, A1_D2, False) == {(1, 0), (2, 1)}
    assert body_holes(R1, {"1": (0, 0), "2": (3, 0)}, False) == {(1, 0), (2, 0)}


def test_a_tilted_body_s_outline_is_its_corners_and_the_box_round_them() -> None:
    """Middle (3.81, 1.27) mm; the box round it reaches 3.15·cos + 1.25·sin = 3.384 mm
    either side and 3.15·sin + 1.25·cos = 2.182 mm above and below (cos = 3/√10,
    sin = 1/√10). A square one has no corners."""
    out = body_outline(R1, A1_D2, False)
    assert out is not None and len(out.corners) == 4
    cos, sin = 3 / math.sqrt(10), 1 / math.sqrt(10)
    half_x, half_y = 3.15 * cos + 1.25 * sin, 3.15 * sin + 1.25 * cos
    assert (out.x0, out.y0, out.x1, out.y1) == pytest.approx(
        (3.81 - half_x, 1.27 - half_y, 3.81 + half_x, 1.27 + half_y)
    )
    assert half_x == pytest.approx(3.384, abs=1e-3) and half_y == pytest.approx(2.182, abs=1e-3)
    square = body_outline(R1, {"1": (0, 0), "2": (3, 0)}, False)
    assert square is not None and square.corners == ()
    assert tuple(square[:4]) == pytest.approx((0.66, -1.25, 6.96, 1.25))


def test_a_tilted_box_overlaps_by_the_least_of_its_shadows() -> None:
    """A square of side 2 turned 45° (corners √2 out on each axis): against a box from
    x = 1 to 3 its shadows overlap by √2 − 1 along x (the least); a circle of radius 1 at
    (3, 0) is 3 − √2 − 1 = 0.586 mm clear of its corner. Two of them 4 mm apart: along
    their sides' normals their middles are 4/√2 = 2.83 mm apart, their shadows ±1: 0.83
    clear (apart is all it's asked)."""
    r = math.sqrt(2)
    diamond = Outline(-r, -r, r, r, 0.0, ((r, 0.0), (0.0, r), (-r, 0.0), (0.0, -r)))
    assert outline_overlap(diamond, Outline(1, -1, 3, 1)) == pytest.approx(r - 1)
    assert outline_overlap(Outline(1, -1, 3, 1), diamond) == pytest.approx(r - 1)
    assert outline_overlap(diamond, Outline(2, -1, 4, 1, 1.0)) == pytest.approx(-(3 - r - 1))
    assert outline_overlap(diamond, diamond.moved(4, 0)) == pytest.approx(2 - 2 * r)


def test_a_tilted_body_is_warned_against_a_neighbour_and_faulted_over_a_leg() -> None:
    """R1 from A1 to D2 covers C2: R2 standing in C2 is a fault. R2 lying alongside R1 a
    strip down (A2 to D3): their middles 2.54 mm apart straight down, 2.54·cos = 2.41 mm
    across their length, under the 2.5 mm width, so they touch (square resistors a strip
    apart are 2.54 mm: never warned); two strips down they're 4.82 mm apart: nothing."""
    tilted = Placed("R1", tuple(A1_D2.items()))
    board = {"R1": R1, "R2": R2}

    def faults(other: Placed) -> list[str]:
        return placement_faults(Layout(8, 6, (tilted, other)), board, set())

    def touching(other: Placed) -> list[tuple[str, ...]]:
        return [o.parts for o in outline_overlaps(Layout(8, 6, (tilted, other)), board)]

    assert "R1's body covers C2, where R2 goes." in faults(
        Placed("R2", (("1", (2, 1)), ("2", (2, 2))), standing=True)
    )
    alongside = Placed("R2", (("1", (0, 1)), ("2", (3, 2))))
    assert faults(alongside) == [] and touching(alongside) == [("R1", "R2")]
    apart = Placed("R2", (("1", (0, 2)), ("2", (3, 3))))
    assert faults(apart) == [] and touching(apart) == []
