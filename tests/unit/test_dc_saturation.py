"""saturation(): which active parts leave no room for a small signal at DC (D-041).

The operating points are given by hand, so each threshold is checked without ngspice.
J201: vto = -0.6708 V (library/models/jfet/J201.lib), so with Vgs = -0.3 V the edge of the
ohmic region is Vds = Vgs - Vto = 0.37 V.
"""

from collections.abc import Callable
from pathlib import Path

import pytest

from solum.analysis.dc import Saturation, bjt_bottomed, bjt_reversed, mosfet_vds_sat, saturation
from solum.circuit.build import CircuitBuilder
from solum.circuit.connectivity import connect
from solum.models import Model, ModelLibrary, load_models

MODELS = load_models([Path(__file__).parents[2] / "library" / "models"])


def states(
    c: CircuitBuilder, voltages: dict[str, float], currents: dict[str, float]
) -> list[Saturation]:
    circuit = c.build()
    return saturation(circuit, connect(circuit), {"GND": 0.0, **voltages}, currents, MODELS)


def bjt(circuit: Callable[..., CircuitBuilder]) -> CircuitBuilder:
    return circuit("bjt").rail("V+", 9.0).part("Q1", "bjt", "c", "b", "0", model="2N5089")


def jfet(circuit: Callable[..., CircuitBuilder], **fields: object) -> CircuitBuilder:
    return (
        circuit("jfet")
        .rail("V+", 9.0)
        .part("Q1", "jfet", pins={"D": "d", "G": "g", "S": "s"}, model="J201", **fields)
    )


def test_bjt_with_no_collector_current_is_cut_off(circuit: Callable[..., CircuitBuilder]) -> None:
    v = {"c": 9.0, "b": 0.2, "V+": 9.0}
    assert states(bjt(circuit), v, {"Q1.ic": 1e-9}) == [
        Saturation(
            "Q1",
            "cut off",
            "Q1 is switched off: no collector current flows, so it doesn't amplify.",
        )
    ]
    assert states(bjt(circuit), {**v, "c": 4.5, "b": 0.6}, {"Q1.ic": 1e-3}) == []


def test_bjt_regions_by_hand() -> None:
    assert bjt_bottomed(0.05, 0.6)  # under the 0.1 V floor whatever the base
    assert bjt_bottomed(0.25, 0.6)  # under 0.3 V with the collector past the base
    assert not bjt_bottomed(0.25, 0.2)  # germanium at low current still amplifies (D-133)
    assert not bjt_bottomed(4.5, 0.6)
    # backwards (D-432): the emitter 4.57 V over the collector, the base 0.55 V over it
    assert bjt_reversed(-4.57, 0.55)
    assert not bjt_reversed(-0.05, 0.55)  # bottomed out backwards: saturated
    assert not bjt_reversed(4.5, -4.0)  # the right way round


def test_a_bjt_working_backwards_is_not_saturated(circuit: Callable[..., CircuitBuilder]) -> None:
    """The Fuzz War MKI's stage (D-432): emitter on the load at 6.15 V, collector 1.58 V."""
    c = circuit("rev").rail("V+", 9.0).part("Q1", "bjt", "c", "b", "e", model="2N5088")
    v = {"c": 1.58, "b": 2.11, "e": 6.15, "V+": 9.0}
    assert states(c, v, {"Q1.ic": -2.4e-5}) == []
    assert states(c, {**v, "e": 1.6}, {"Q1.ic": -2.4e-5})[0].state == "saturated"


def test_jfet_pinched_off_and_ohmic(circuit: Callable[..., CircuitBuilder]) -> None:
    v = {"g": 0.0, "s": 0.3, "V+": 9.0}  # Vgs = -0.3 V
    assert states(jfet(circuit), {**v, "d": 4.5}, {"Q1.id": 1e-3}) == []  # Vds 4.2 V: fine
    assert states(jfet(circuit), {**v, "d": 4.5}, {"Q1.id": 1e-9}) == [
        Saturation(
            "Q1",
            "cut off",
            "Q1 is switched off (pinched off): no drain current flows, so it doesn't amplify.",
        )
    ]
    assert states(jfet(circuit), {**v, "d": 0.5}, {"Q1.id": 1e-3}) == [  # Vds 0.2 < 0.37
        Saturation(
            "Q1",
            "ohmic",
            "Q1 is in its ohmic region (Vds = 0.20 V): it acts as a resistor, not an amplifier.",
        )
    ]


def test_jfet_measured_pinch_off_replaces_the_models(
    circuit: Callable[..., CircuitBuilder],
) -> None:
    """Vds = 1.0 V is fine for the model's Vp (-0.67 V, edge 0.37 V) but ohmic for a
    measured Vp of -2.0 V (edge 1.7 V)."""
    v = {"g": 0.0, "s": 0.3, "d": 1.3, "V+": 9.0}
    assert states(jfet(circuit), v, {"Q1.id": 1e-3}) == []
    measured = jfet(circuit, measured={"idss": 5e-3, "vp": -2.0})
    assert [s.state for s in states(measured, v, {"Q1.id": 1e-3})] == ["ohmic"]


def test_mosfet_off_ohmic_and_amplifying(circuit: Callable[..., CircuitBuilder]) -> None:
    """D-175, the 2N7000 (VTO 2.3973 V): with the gate 4 V over the source the ohmic edge is
    Vds = 4 - 2.3973 = 1.60 V; just past the threshold it's the 0.2 V floor, not ~0 V."""
    c = circuit("mosfet").rail("V+", 9.0)
    c.part("Q1", "mosfet", pins={"D": "d", "G": "g", "S": "0"}, model="2N7000")
    assert states(c, {"g": 4.0, "d": 1.7, "V+": 9.0}, {"Q1.id": 0.1}) == []
    assert states(c, {"g": 4.0, "d": 1.5, "V+": 9.0}, {"Q1.id": 0.1}) == [
        Saturation(
            "Q1",
            "ohmic",
            "Q1 is fully on (ohmic, Vds = 1.50 V): it acts as a resistor, not an amplifier.",
        )
    ]
    near = {"g": 2.42, "V+": 9.0}  # the parity stage's first try: 3.9 mA, the drain at 48 mV
    assert [s.state for s in states(c, {**near, "d": 0.048}, {"Q1.id": 3.9e-3})] == ["ohmic"]
    assert states(c, {**near, "d": 0.25}, {"Q1.id": 3.9e-3}) == []
    assert states(c, {"g": 0.0, "d": 9.0, "V+": 9.0}, {"Q1.id": 1e-12}) == [
        Saturation(
            "Q1",
            "cut off",
            "Q1 is switched off: its gate is below its threshold, so no drain current flows "
            "and it doesn't amplify.",
        )
    ]


# PFET1, Add a model's P-channel test card (tests/fixtures/models/mosfets_own.lib, D-441)
PFET = Model(
    info=MODELS.get("2N7000").info.model_copy(update={"id": "PFET1", "spice_name": "PFET1"}),
    card=".model PFET1 PMOS(LEVEL=1 VTO=-2.1 KP=0.05 LAMBDA=0.01)",
)


def test_a_p_channel_mosfet_is_judged_turned_round(circuit: Callable[..., CircuitBuilder]) -> None:
    """D-471: PFET1 (VTO -2.1 V), source on 9 V, gate 4 V below it: the ohmic edge is a
    drain 4 - 2.1 = 1.9 V below the source. N-channel sums read it as always ohmic."""
    assert mosfet_vds_sat(-4.0, -2.1, "p") == pytest.approx(1.9)
    assert mosfet_vds_sat(-2.15, -2.1, "p") == pytest.approx(0.2)  # the floor
    assert mosfet_vds_sat(4.0, 2.1) == pytest.approx(1.9)
    c = circuit("pmos").rail("V+", 9.0)
    c.part("Q1", "mosfet", pins={"D": "d", "G": "g", "S": "V+"}, model="PFET1")
    lib = ModelLibrary({"PFET1": PFET})
    on = {"g": 5.0, "V+": 9.0}
    assert saturation(c.build(), connect(c.build()), {**on, "d": 4.5}, {"Q1.id": -1e-3}, lib) == []
    near = saturation(c.build(), connect(c.build()), {**on, "d": 7.5}, {"Q1.id": -1e-3}, lib)
    assert [s.state for s in near] == ["ohmic"]


def test_no_terminal_current_means_no_verdict(circuit: Callable[..., CircuitBuilder]) -> None:
    """Without the device's current (not saved by the run) nothing is claimed."""
    assert states(jfet(circuit), {"g": 0.0, "s": 0.3, "d": 0.31, "V+": 9.0}, {}) == []


def test_a_bjt_is_saturated_only_with_its_base_collector_junction_forward(
    circuit: Callable[..., CircuitBuilder],
) -> None:
    """Under 0.3 V across it, a transistor is saturated only when its collector has come
    past its base (Vce < Vbe), and always under 0.1 V. Germanium at low current runs at
    Vbe 0.17 V: the Tone Bender MkII's Q2 sits at Vce 0.27 V, collector still 0.1 V short
    of the base, amplifying."""
    on = {"Q1.ic": 1e-4}
    germanium = {"c": 0.27, "b": 0.17, "V+": 9.0}
    assert states(bjt(circuit), germanium, on) == []
    assert [s.state for s in states(bjt(circuit), {**germanium, "c": 0.12}, on)] == ["saturated"]
    starved = {"c": 0.025, "b": 0.006, "V+": 9.0}  # under 0.1 V: bottomed out regardless
    assert [s.state for s in states(bjt(circuit), starved, on)] == ["saturated"]
    silicon = {"c": 0.25, "b": 0.65, "V+": 9.0}  # silicon's Vbe is always above 0.3 V
    assert [s.state for s in states(bjt(circuit), silicon, on)] == ["saturated"]


def test_a_part_off_by_design_isnt_cut_off(circuit: Callable[..., CircuitBuilder]) -> None:
    """D-238: a rectifier or switch that's off at rest (the Dyna Comp's Q3, Q4) is marked
    `off_by_design`, so off is no fault; fully on (saturated) still is."""
    c = circuit("bjt").rail("V+", 9.0)
    c.part("Q1", "bjt", "c", "b", "0", model="2N5089", off_by_design=True)
    assert states(c, {"c": 9.0, "b": 0.2, "V+": 9.0}, {"Q1.ic": 1e-9}) == []
    assert [s.state for s in states(c, {"c": 0.05, "b": 0.7, "V+": 9.0}, {"Q1.ic": 1e-3})] == [
        "saturated"
    ]
    j = jfet(circuit, off_by_design=True)
    assert states(j, {"g": 0.0, "s": 0.3, "d": 4.5, "V+": 9.0}, {"Q1.id": 1e-9}) == []
    m = circuit("mosfet").rail("V+", 9.0)
    m.part("Q1", "mosfet", pins={"D": "d", "G": "g", "S": "0"}, model="2N7000", off_by_design=True)
    assert states(m, {"g": 0.0, "d": 9.0, "V+": 9.0}, {"Q1.id": 1e-12}) == []


def triode(circuit: Callable[..., CircuitBuilder]) -> CircuitBuilder:
    """V1A on p, g, k (100k plate load, 1M grid leak, 1k5 cathode resistor); V1B's plate
    on V+ and its grid and cathode grounded (working, if wastefully)."""
    return (
        circuit("triode")
        .rail("V+", 12.0)
        .part("R1", "resistor", "V+", "p", value="100k")
        .part("R2", "resistor", "g", "0", value="1M")
        .part("R3", "resistor", "k", "0", value="1k5")
        .part("V1A", "triode", "p", "g", "k", model="12AX7", half="a")
        .part("V1B", "triode", "V+", "0", "0", model="12AX7", half="b")
        .part("V1C", "heater", pins={"F1": "V+", "F2": "0"}, model="12AX7")
    )


def test_a_triode_cut_off_or_with_its_grid_above_its_cathode(
    circuit: Callable[..., CircuitBuilder],
) -> None:
    """D-428: cut off under 100 nA of plate current; grid current when the grid is above
    its cathode at rest. A starved stage's grid 0.5 V below its cathode, 27 µA: fine."""
    v = {"p": 9.3, "g": 0.0, "k": 0.5, "V+": 12.0}
    ok = {"V1A.ia": 27e-6, "V1B.ia": 50e-6}
    assert states(triode(circuit), v, ok) == []
    assert states(triode(circuit), {**v, "g": -9.0}, {**ok, "V1A.ia": 1e-9}) == [
        Saturation(
            "V1A",
            "cut off",
            "V1A is cut off: its grid is too far below its cathode (Vgk = -9.50 V), so no plate "
            "current flows and it doesn't amplify.",
        )
    ]
    assert states(triode(circuit), {**v, "g": 0.7}, ok) == [
        Saturation(
            "V1A",
            "grid current",
            "V1A's grid sits above its cathode at rest (Vgk = +0.20 V): grid current flows, so "
            "it clips the signal at once.",
        )
    ]
    assert states(triode(circuit), v, {}) == []  # no currents read: nothing to judge by


def test_a_parked_triode_isnt_called_cut_off(circuit: Callable[..., CircuitBuilder]) -> None:
    """D-429: a spare triode parked (grid and cathode grounded, plate open) draws nothing
    on purpose."""
    c = (
        circuit("parked")
        .rail("V+", 12.0)
        .part("R1", "resistor", "V+", "p", value="100k")
        .part("R2", "resistor", "g", "0", value="1M")
        .part("R3", "resistor", "k", "0", value="1k5")
        .part("V1A", "triode", "p", "g", "k", model="12AX7", half="a")
        .part("V1B", "triode", pins={"G": "0", "K": "0"}, model="12AX7", half="b")
        .part("V1C", "heater", pins={"F1": "V+", "F2": "0"}, model="12AX7")
    )
    v = {"p": 9.3, "g": 0.0, "k": 0.5, "V+": 12.0}
    assert states(c, v, {"V1A.ia": 27e-6, "V1B.ia": 0.0}) == []
