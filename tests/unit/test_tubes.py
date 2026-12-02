"""A dual triode (schema v44, D-427): the schema's whole-tube check, its refs, its pins'
socket numbers, the parts list's tube and socket, and the rules' view of it (a heater's
centre tap may stay open; the signal passes grid to plate; a spare triode is unused until
wired, and parked with its grid and cathode joined and its plate open)."""

from pathlib import Path
from typing import Any

import pytest

from solum.circuit.build import CircuitBuilder
from solum.circuit.chips import left_out, parked, unused, unused_halves
from solum.circuit.connectivity import connect
from solum.circuit.io import CircuitError, load_circuit, parse_circuit
from solum.circuit.refs import ref_problem
from solum.circuit.schema import SCHEMA_VERSION, Triode
from solum.export import bom, built_where, why_not_moved
from solum.models import ModelLibrary, load_models
from solum.netlist import heater_ohms
from solum.rules import graph
from solum.view import pin_number

REPO = Path(__file__).parents[2]
STAGE = REPO / "tests/fixtures/circuits/tube-stage.json"


@pytest.fixture(scope="module")
def models() -> ModelLibrary:
    return load_models([REPO / "library/models"])


def _tube(*units: dict[str, Any]) -> dict[str, Any]:
    return {"schema": SCHEMA_VERSION, "id": "t", "name": "t", "parts": list(units)}


def _triode(ref: str, half: str, model: str = "12AX7") -> dict[str, Any]:
    return {"ref": ref, "type": "triode", "model": model, "half": half}


def _heater(ref: str = "V1C", model: str = "12AX7") -> dict[str, Any]:
    return {"ref": ref, "type": "heater", "model": model}


def test_a_whole_tube_loads() -> None:
    c = parse_circuit(_tube(_triode("V1A", "a"), _triode("V1B", "b"), _heater()))
    assert [p.ref for p in c.parts] == ["V1A", "V1B", "V1C"]


@pytest.mark.parametrize(
    ("parts", "says"),
    [
        ([_triode("V1A", "a"), _heater()], "Tube V1 has 2 triodes, V1A and V1B, but V1B isn't"),
        ([_triode("V1A", "a"), _triode("V1B", "b")], "Tube V1's heater (pins 4, 5 and 9) is V1C"),
        ([_heater()], "V1C is a tube's heater, but tube V1 has nothing else"),
        (
            [_triode("V1A", "a"), _triode("V1B", "b"), _heater(model="12AT7")],
            "V1's units use different models",
        ),
        (
            [_triode("V1A", "a"), _triode("V1B", "b"),
             {"ref": "V1C", "type": "powerunit", "model": "12AX7"}],
            "A chip's power unit is the chip's ref",
        ),
    ],
)  # fmt: skip
def test_a_tube_missing_a_unit_or_mixing_models_is_refused(
    parts: list[dict[str, Any]], says: str
) -> None:
    with pytest.raises(CircuitError, match=says.replace("(", r"\(").replace(")", r"\)")):
        parse_circuit(_tube(*parts))


@pytest.mark.parametrize(
    ("kind", "ref", "half", "ok"),
    [
        ("triode", "V1A", "a", True), ("triode", "V12B", "b", True), ("heater", "V1C", None, True),
        ("triode", "IC1A", "a", False), ("triode", "V1C", "b", False),
        ("heater", "V1D", None, False), ("heater", "U1C", None, False),
    ],
)  # fmt: skip
def test_tube_refs(kind: str, ref: str, half: str | None, ok: bool) -> None:
    assert (ref_problem(kind, ref, half) is None) == ok


def test_a_triodes_pins_carry_their_socket_numbers(models: ModelLibrary) -> None:
    """GE ET-T509B's terminal connections: section 1 (pins 6-8) is unit A, as KiCad's
    ECC83 draws it (D-427)."""
    c = load_circuit(STAGE)
    numbers = {
        ref: {pin: pin_number(c.part(ref), pin, models) for pin in pins}
        for ref, pins in {"V1A": "PGK", "V1B": "PGK", "V1C": ("F1", "F2", "CT")}.items()
    }
    assert numbers == {
        "V1A": {"P": 6, "G": 7, "K": 8},
        "V1B": {"P": 1, "G": 2, "K": 3},
        "V1C": {"F1": 4, "F2": 5, "CT": 9},
    }


def test_a_heater_half_is_its_sheets_volts_over_half_its_current(models: ModelLibrary) -> None:
    """JJ's ECC83S: 6.3 V at 300 mA with the halves in parallel, so 42 ohm a half."""
    assert heater_ohms(models.get("12AX7")) == pytest.approx(6.3 / 0.15)


def test_the_parts_list_has_the_tube_off_the_board_and_its_socket(models: ModelLibrary) -> None:
    c = load_circuit(STAGE)
    lines = {(line.where, line.part, line.value): line for line in bom(c, models)}
    tube = lines["off-board", "Tube", "12AX7"]
    assert (tube.details, tube.refs) == ("dual triode", ("V1",))
    socket = lines["hardware", "Tube socket", "9-pin noval"]
    assert socket.refs == ("V1",)
    assert not any(line.part == "IC socket" for line in lines.values())
    assert {built_where(c.part(r)) for r in ("V1A", "V1B", "V1C")} == {"off-board"}
    assert why_not_moved(c.part("V1A")) == (
        "A tube sits in its socket, off the board, wired like a pot."
    )


def test_the_signal_passes_a_triode_from_grid_to_plate() -> None:
    c = load_circuit(STAGE)
    nets = connect(c)
    joined = graph.groups(nets.members, graph.signal_edges(c, nets))
    assert joined["g"] == joined["p"] == joined["o"]
    assert "p" in graph.bias_anchors(c, nets) and "k" in graph.bias_anchors(c, nets)


@pytest.mark.parametrize(
    ("b_nets", "spare", "is_parked"),
    [
        ((None, None, None), True, False),  # unwired: left out, its own warning
        ((None, "GND", "GND"), False, True),  # parked: grid and cathode grounded, plate open
        (("V+", "GND", "GND"), False, False),  # plate on V+: it draws current, so not parked
        ((None, "g", "k"), False, False),  # grid and cathode apart: not parked
    ],
)
def test_a_spare_triode_is_unused_until_wired_and_parked_with_grid_on_cathode(
    b_nets: tuple[str | None, ...], spare: bool, is_parked: bool
) -> None:
    c = (
        CircuitBuilder("t")
        .rail("V+", 12)
        .part("V1A", "triode", "p", "g", "k", model="12AX7", half="a")
        .part("V1B", "triode", *b_nets, model="12AX7", half="b")
        .part("V1C", "heater", "V+", None, "GND", model="12AX7")
        .part("R1", "resistor", "V+", "p", value="100k")
        .part("R2", "resistor", "g", "GND", value="1M")
        .part("R3", "resistor", "k", "GND", value="1k5")
        .build()
    )
    nets = connect(c)
    b = c.part("V1B")
    assert isinstance(b, Triode)
    assert unused(c, nets, b) is spare
    assert ("V1B" in unused_halves(c, nets)) is spare
    assert ("V1B" in left_out(c, nets)) is spare
    assert parked(c, nets, b) is is_parked
    assert "V1A" not in unused_halves(c, nets)
