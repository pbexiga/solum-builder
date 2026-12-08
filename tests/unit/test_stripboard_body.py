"""Sliding a body along its legs (B4, D-419): how far it may go, where it sits by default
(an axial part centred, a radial with stretched legs over its first leg), the holes and
outline it then covers, the place edit keeping it, the file keeping it and the v43
migration keeping old radials centred. Figures worked by hand: a ¼ W resistor's body is
6.3 × 2.5 mm, lying flat at least 3 holes; a 100 µF electrolytic 6.3 mm round and a 47 µF
5 mm, both at least 1 hole; the holes 2.54 mm apart."""

from pathlib import Path

import pytest

from solum.circuit.io import circuit_to_dict, load_circuit
from solum.circuit.schema import SCHEMA_VERSION, Capacitor, Resistor
from solum.guides import footprint_table
from solum.models import load_models
from solum.stripboard.board import Hole, Layout, Placed, layout_data, layout_from_data
from solum.stripboard.check import outline_overlaps
from solum.stripboard.edit import BoardEdit, edit_layout
from solum.stripboard.footprints import (
    body_holes,
    body_offset,
    body_outline,
    body_room,
    one_board_part,
    settled_body,
)
from tests.unit.test_stripboard import LIBRARY

REPO = Path(__file__).resolve().parents[2]
MODELS = load_models([LIBRARY / "models"])
TABLE = footprint_table(LIBRARY)
R1 = one_board_part(Resistor(ref="R1", pos=(0, 0), type="resistor", value=10e3), MODELS, TABLE)


def _cap(ref: str, value: float) -> Capacitor:
    return Capacitor(ref=ref, pos=(0, 0), type="capacitor", value=value, kind="electrolytic")


C1 = one_board_part(_cap("C1", 100e-6), MODELS, TABLE)  # 6.3 mm round
C2 = one_board_part(_cap("C2", 47e-6), MODELS, TABLE)  # 5 mm round
A1_F1: dict[str, Hole] = {"1": (0, 0), "2": (5, 0)}  # R1 two holes past its least span
A1_D1: dict[str, Hole] = {"1": (0, 0), "2": (3, 0)}  # C1 two holes past its pitch


def test_the_room_is_the_span_past_the_least_halved() -> None:
    """R1 at 5 holes, least 3: a hole each way; at 3, none; standing, none. C1 at 3 holes,
    pitch 1: a hole each way. Across the grid, A1 to D2 (√10 = 3.162): 0.081."""
    assert body_room(R1, A1_F1, False) == pytest.approx(1.0)
    assert body_room(R1, {"1": (0, 0), "2": (3, 0)}, False) == 0
    assert body_room(R1, A1_F1, True) == 0
    assert body_room(C1, A1_D1, False) == pytest.approx(1.0)
    assert body_room(R1, {"1": (0, 0), "2": (3, 1)}, False) == pytest.approx(0.0811, abs=1e-4)


def test_the_default_is_centred_but_a_stretched_radial_over_its_first_leg() -> None:
    """R1 centred (0); C1 stretched over its + leg (pin 1): a hole towards it (−1), and the
    other way round when pin 1 is the right-hand leg; at its pitch, centred. A slide is kept
    within the room."""
    assert body_offset(R1, A1_F1, False) == 0
    assert body_offset(C1, A1_D1, False) == pytest.approx(-1.0)
    assert body_offset(C1, {"2": (0, 0), "1": (3, 0)}, False) == pytest.approx(-1.0)
    assert body_offset(C1, {"1": (0, 0), "2": (1, 0)}, False) == 0
    assert body_offset(R1, A1_F1, False, 0.5) == 0.5
    assert body_offset(R1, A1_F1, False, 3.0) == pytest.approx(1.0)
    assert body_offset(R1, A1_F1, False, -3.0) == pytest.approx(-1.0)


def test_a_slid_body_covers_other_holes() -> None:
    """R1 from A1 to F1, centred at 2.5 holes: C1 and D1 are 1.27 mm from its middle, under
    its half length (3.15), B1 and E1 3.81 mm: clear. Slid a hole back (middle at 1.5), B1
    and C1; a hole on, D1 and E1."""
    assert body_holes(R1, A1_F1, False) == {(2, 0), (3, 0)}
    assert body_holes(R1, A1_F1, False, -1.0) == {(1, 0), (2, 0)}
    assert body_holes(R1, A1_F1, False, 1.0) == {(3, 0), (4, 0)}


def test_a_stretched_electrolytic_sits_over_its_plus_leg() -> None:
    """C1 (radius 3.15 mm) from A1 to D1, by default its middle half a hole from A1 (pin 1):
    B1 1.27 mm away, A2/A0 and B2/B0 2.84 mm (under 3.15): covered; C1 3.81 mm: clear.
    Centred (body 0, middle at 1.5 holes): B1, C1 and the holes above and below them."""
    assert body_holes(C1, A1_D1, False) == {(1, 0), (0, 1), (0, -1), (1, 1), (1, -1)}
    assert body_holes(C1, A1_D1, False, 0.0) == {(1, 0), (2, 0), (1, 1), (1, -1), (2, 1),
                                                 (2, -1)}  # fmt: skip
    out = body_outline(C1, A1_D1, False)
    assert out is not None and out.radius == pytest.approx(3.15)
    assert ((out.x0 + out.x1) / 2, (out.y0 + out.y1) / 2) == pytest.approx((1.27, 0.0))


def test_a_slid_outline_moves_along_the_legs() -> None:
    """R1 from A1 to F1 slid back a hole: its box from 1.5 · 2.54 − 3.15 = 0.66 mm to
    6.96 mm, ±1.25 mm across. Across the grid, A1 to D2 slid by 0.081 holes (its room):
    the middle moves 0.081 · 2.54 = 0.206 mm along (3, 1)/√10."""
    out = body_outline(R1, A1_F1, False, -1.0)
    assert out is not None
    assert (out.x0, out.y0, out.x1, out.y1) == pytest.approx((0.66, -1.25, 6.96, 1.25))
    legs: dict[str, Hole] = {"1": (0, 0), "2": (3, 1)}
    middle, slid = body_outline(R1, legs, False), body_outline(R1, legs, False, 1.0)
    assert middle is not None and slid is not None
    room = body_room(R1, legs, False) * 2.54
    assert slid.x0 - middle.x0 == pytest.approx(room * 3 / 10**0.5)
    assert slid.y0 - middle.y0 == pytest.approx(room * 1 / 10**0.5)


def test_a_slid_resistor_clears_its_neighbour() -> None:
    """R1 from A1 to F1 centred reaches 9.50 mm; C2 (radius 2.5) from E2 to F2, its middle
    at (11.43, 2.54) mm, is 2.32 mm from R1's corner (9.50, 1.25): they touch. Slid back
    half a hole, R1 ends at 8.23 mm, 3.45 mm away: apart."""
    board = {"R1": R1, "C2": C2}
    c2 = Placed("C2", (("1", (4, 1)), ("2", (5, 1))))

    def touching(body: float | None) -> list[tuple[str, ...]]:
        r1 = Placed("R1", tuple(A1_F1.items()), body=body)
        return [o.parts for o in outline_overlaps(Layout(8, 4, (r1, c2)), board)]

    assert touching(None) == [("C2", "R1")] or touching(None) == [("R1", "C2")]
    assert touching(-0.5) == []


def test_a_body_is_kept_only_where_it_isn_t_the_default() -> None:
    """Kept to a thousandth, within the room; none at the default (R1 centred, C1 over its
    + leg), standing, or where there's no room."""
    assert settled_body(R1, A1_F1, False, 0.5) == 0.5
    assert settled_body(R1, A1_F1, False, 2.0) == 1.0
    assert settled_body(R1, A1_F1, False, 0.0) is None
    assert settled_body(R1, A1_F1, False, None) is None
    assert settled_body(R1, A1_F1, True, 0.5) is None
    assert settled_body(R1, {"1": (0, 0), "2": (3, 0)}, False, 0.5) is None
    assert settled_body(C1, A1_D1, False, -1.0) is None
    assert settled_body(C1, A1_D1, False, 0.0) == 0.0


def test_the_place_edit_keeps_the_body_and_the_file_writes_it() -> None:
    """A place edit with `body` keeps it, settled; the plain form writes `bodies` and reads
    it back; placed at the default, none."""
    board = {"R1": R1}
    empty = Layout(8, 4, ())

    def placed(body: float | None) -> Layout:
        edit = BoardEdit("place", "R1", tuple(A1_F1.items()), body=body)
        return edit_layout(empty, edit, board, started=True, grow=False).layout

    slid = placed(0.5)
    assert slid.parts[0].body == 0.5 and layout_data(slid)["bodies"] == {"R1": 0.5}
    assert layout_from_data(layout_data(slid)).parts[0].body == 0.5
    assert placed(0.0).parts[0].body is None and layout_data(placed(0.0))["bodies"] == {}


def test_a_v42_board_keeps_its_stretched_radials_centred() -> None:
    """v43 (D-419): a v42 board's radial capacitor with legs more than a hole apart (C1,
    A1 to D1) gets its body centred (0), so it's drawn and checked as before; one a hole
    apart (C2), the resistor and the axial electrolytic get none. A v43 file without
    `bodies` saves none."""
    c = load_circuit(REPO / "tests/fixtures/circuits/old/schema-v42.json")
    assert c.schema_ == SCHEMA_VERSION and c.production_board is not None
    assert c.production_board.bodies == {"C1": 0.0}
    assert {p.ref: p.body for p in c.production_board.layout().parts} == {
        "C1": 0.0, "C2": None, "R1": None, "C3": None}  # fmt: skip
    assert circuit_to_dict(c)["boards"][0]["layout"]["bodies"] == {"C1": 0.0}
    v43 = load_circuit(REPO / "tests/fixtures/circuits/old/schema-v40.json")
    assert "bodies" not in circuit_to_dict(v43)["boards"][0]["layout"]
