"""A triode as a stage (V3, D-428), through ngspice: its plate and grid currents read at
the operating point, its part view's plate curves and load lines, and its row in Bias &
headroom. The load lines are checked against the resistors by hand."""

from pathlib import Path

import numpy as np
import pytest

from solum.circuit.build import CircuitBuilder
from solum.circuit.io import load_circuit
from solum.models import load_models
from solum.netlist import TRIODE_LEAK
from solum.probe import part_view, stages_view
from solum.sim.native import NativeNgspice
from solum.simulate import Simulator

pytestmark = pytest.mark.sim
REPO = Path(__file__).resolve().parents[2]
# the starved 12AX7 stage on 12 V: 100k plate load, 1k5 cathode resistor (unbypassed),
# 1M grid leak, out through 100n into 1M and the amp's 1M
STAGE = REPO / "tests" / "fixtures" / "circuits" / "tube-stage.json"


@pytest.fixture(scope="module")
def sim(engine: NativeNgspice) -> Simulator:
    return Simulator(engine, load_models([REPO / "library" / "models"]))


def stage_250(grid_leak: str = "1M") -> CircuitBuilder:
    """JJ's ECC83S table stage: 250 V, 100k plate load, 1k5 cathode, the next grid 330k
    (and the amp's 1M after it)."""
    b = CircuitBuilder("250 V stage").rail("V+", 250.0).part("IN", "guitar", "in")
    b.part("C1", "capacitor", "in", "g", value="22n")
    b.part("R1", "resistor", "g", "0", value=grid_leak)
    b.part("R2", "resistor", "V+", "p", value="100k").part("R3", "resistor", "k", "0", value="1k5")
    b.part("C2", "capacitor", "p", "o", value="22n").part("R4", "resistor", "o", "0", value="330k")
    b.part("V1A", "triode", "p", "g", "k", model="12AX7", half="a")
    b.part("V1B", "triode", "V+", "0", "0", model="12AX7", half="b")
    b.part("V1C", "heater", pins={"F1": "V+", "F2": "0"}, model="12AX7")
    return b.part("OUT", "amp", "o")


def test_the_plate_and_grid_currents_are_read_at_the_operating_point(sim: Simulator) -> None:
    op = sim.op(stage_250().build())
    assert op.currents["V1A.ia"] == pytest.approx((250.0 - op.voltages["p"]) / 100e3, rel=1e-6)
    # the grid's current comes up through its 1M leak, so the grid sits below ground; the
    # netlist's 1 TΩ gmin from grid to cathode (D-431) takes its share too
    vg, vk = op.voltages["g"], op.voltages["k"]
    assert op.currents["V1A.ig"] == pytest.approx(-vg / 1e6 + (vk - vg) / TRIODE_LEAK, rel=1e-4)
    assert op.currents["V1A.ia"] == pytest.approx(0.86e-3, rel=0.10)  # JJ's table


def test_a_starved_stages_load_lines_by_hand(sim: Simulator) -> None:
    """DC: 100k + 1k5 = 101.5k, meeting the voltage axis at the 12 V supply. AC at 1 kHz:
    100k ∥ (1M + 1M through 100n, 500k) = 83.3k, plus the unbypassed 1k5 = 84.8k."""
    d = part_view(sim, load_circuit(STAGE), "V1A", "med")["detail"]
    plate = d["plate"]
    assert plate["dc_line"]["ohms"] == pytest.approx(101.5e3, rel=0.01)
    assert plate["dc_line"]["va"][1] == pytest.approx(12.0, abs=0.1)
    assert plate["ac_line"]["ohms"] == pytest.approx(84.8e3, rel=0.01)
    assert plate["point"] == pytest.approx([d["vak"], d["ia"]])
    # the bias point is on the plate curve at its own grid voltage
    on = np.interp(d["vak"], plate["bias"]["va"], plate["bias"]["ia"])
    assert on == pytest.approx(d["ia"], rel=0.01)
    assert plate["grids"][0] == 0.0 and min(plate["grids"]) <= d["vgk"]
    assert plate["top"] >= plate["dc_line"]["va"][1]
    assert d["mu"] == pytest.approx(d["gm"] * d["ra"])
    # up: the 27 µA or so falls to nothing through the plate's 83.3k (the 1k5 isn't at
    # the plate); down: it rises to where grid current starts
    stage = d["stage"]
    assert stage["terminal"] == "P" and stage["limits"] == ["cut-off", "grid current"]
    assert stage["headroom"]["up"] == pytest.approx(d["ia"] * 83.3e3, rel=0.01)
    more = plate["grid_current"] - d["ia"]
    assert stage["headroom"]["down"] == pytest.approx(more * 83.3e3, rel=0.01)


def test_a_250_v_stage_draws_its_grid_curves_to_cut_off(sim: Simulator) -> None:
    d = part_view(sim, stage_250().build(), "V1A", "med")["detail"]
    grids = d["plate"]["grids"]
    assert grids[:2] == [0.0, -0.5] and -4.0 <= grids[-1] <= -2.5  # a 12AX7 cuts off near -3 V
    assert d["plate"]["top"] == pytest.approx(300.0)
    # 100k ∥ 330k ∥ the amp's 1M, plus the 1k5
    load = 1 / (1 / 100e3 + 1 / 330e3 + 1 / 1e6)
    assert d["plate"]["ac_line"]["ohms"] == pytest.approx(load + 1.5e3, rel=0.01)


def test_a_cathode_follower_is_a_buffer_judged_at_its_cathode(sim: Simulator) -> None:
    """Plate on the 12 V rail, grid held at 6 V through 1M, 47k from the cathode to ground:
    more current lifts the cathode, so its room up ends at grid current."""
    b = CircuitBuilder("follower").rail("V+", 12.0).part("IN", "guitar", "in")
    b.part("C1", "capacitor", "in", "g", value="100n").part("R1", "resistor", "g", "b", value="1M")
    b.part("R2", "resistor", "V+", "b", value="100k").part("R3", "resistor", "b", "0", value="100k")
    b.part("R4", "resistor", "k", "0", value="47k")
    b.part("C2", "capacitor", "k", "o", value="100n")
    b.part("V1A", "triode", "V+", "g", "k", model="12AX7", half="a")
    b.part("V1B", "triode", "V+", "0", "0", model="12AX7", half="b")
    b.part("V1C", "heater", pins={"F1": "V+", "F2": "0"}, model="12AX7")
    c = b.part("OUT", "amp", "o").build()
    d = part_view(sim, c, "V1A", "med")["detail"]
    assert d["stage"]["terminal"] == "K" and d["stage"]["follower"]
    assert d["stage"]["limits"] == ["grid current", "cut-off"]
    assert d["plate"]["ac_line"]["ohms"] == pytest.approx(47e3 * 1e6 / 1.047e6, rel=0.01)
    rows = stages_view(sim, c)["rows"]
    assert [(r["label"], r["role"]) for r in rows] == [("V1A", "buffer")]
    assert "(to grid current)" in rows[0]["bias"]["text"]


def test_a_triode_in_bias_and_headroom(sim: Simulator) -> None:
    view = stages_view(sim, load_circuit(STAGE))
    (row,) = view["rows"]
    assert (row["label"], row["role"], row["state"]) == ("V1A", "gain stage", None)
    text = row["bias"]["text"]
    assert "of room up (to cut-off)" in text and "down (to grid current)" in text
    detail = part_view(sim, load_circuit(STAGE), "V1A", "med")["detail"]["stage"]["headroom"]
    assert row["limit"] == pytest.approx(min(detail["up"], detail["down"]), rel=1e-6)
    assert view["summary"].startswith("Clips first: V1A (gain stage)")


def test_a_heaters_view_reads_what_it_draws(sim: Simulator) -> None:
    """12 V across F1 and F2 (12.6 V wiring): 12 / 84 Ω = 143 mA, 1.71 W."""
    d = part_view(sim, load_circuit(STAGE), "V1C", "med")["detail"]
    assert d["current"] == pytest.approx(12.0 / 84.0, rel=1e-3)
    assert d["power"] == pytest.approx(144.0 / 84.0, rel=1e-3)
    assert d["rated"] == {"v": 6.3, "i": 0.3}
    assert d["display"]["under"] is None  # 6 V a half: 5 % under, inside the tolerance


def test_an_under_heated_heater_is_noted_in_its_view(sim: Simulator) -> None:
    """D-429: a 12.6 V heater on 9 V, as the Valvecaster's: 4.5 V a half, 29 % under."""
    c = load_circuit(STAGE)
    c = c.model_copy(update={"power": c.power.model_copy(update={"rails": {"V+": 9.0}})})
    under = part_view(sim, c, "V1C", "med")["detail"]["display"]["under"]
    assert under.startswith("4.5 V a half, 29% under its 6.3 V")
