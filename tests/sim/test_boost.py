"""The averaged boost (D-444) through ngspice, against the switch-level reference of
a-wai/boost_psu as drawn (.claude/skills/fit-model/worked/boost/ref.py: within about 1 % on
the output while it holds), a load step from its operating point, the part view, and the
module."""

from pathlib import Path

import numpy as np
import pytest

from solum.circuit.build import CircuitBuilder
from solum.model_checks import boost_jig
from solum.models import ModelLibrary, load_models
from solum.netlist import Op, generate_netlist
from solum.probe import part_view
from solum.sim.native import NativeNgspice
from solum.simulate import Simulator

REPO = Path(__file__).parents[2]
MODELS: ModelLibrary = load_models([REPO / "library" / "models"])


@pytest.fixture(scope="module")
def sim(engine: NativeNgspice) -> Simulator:
    return Simulator(engine, MODELS)


@pytest.mark.parametrize(
    ("vin", "r_top", "load", "ref"),
    [(12.0, 330e3, 0.002, 230.9), (12.0, 330e3, 0.025, 229.9), (9.0, 430e3, 0.01, 298.7)],
)  # the reference's outputs: .claude/skills/fit-model/worked/boost/ref_sweep.txt
def test_it_holds_the_divider_setting(sim: Simulator, vin: float, r_top: float, load: float,
                                      ref: float) -> None:  # fmt: skip
    ht = sim.op(boost_jig("MC34063A", vin, r_top, load).build()).voltages["ht"]
    assert ht == pytest.approx(ref, rel=0.012)


def test_overloaded_it_sags(sim: Simulator) -> None:
    ht = sim.op(boost_jig("MC34063A", 9.0, 330e3, 0.035).build()).voltages["ht"]
    assert 140 < ht < 175  # the most it holds from 9 V is about 22 mA at 230 V


def test_a_load_step_settles_without_hunting(engine: NativeNgspice) -> None:
    text = generate_netlist(boost_jig("MC34063A", 12.0, 330e3, 0.01).build(), MODELS, Op()).text
    step = "Istep ht 0 PWL(0 0 20m 0 20.01m 5m)\n.tran 10u 60m 0 20u"
    vec = engine.run(text.replace(".op", step)).plot("tran").vectors
    t, ht = np.asarray(vec["time"].real), np.asarray(vec["ht"].real)
    before, after = ht[(t > 10e-3) & (t < 20e-3)], ht[t > 45e-3]
    assert np.ptp(before) < 0.2  # steady from its operating point
    assert after.mean() == pytest.approx(before.mean(), abs=0.5)  # holds 15 mA too
    assert np.ptp(after) < 0.2


def _with_output(b: CircuitBuilder) -> CircuitBuilder:
    return (
        b.part("R5", "resistor", "ht", "out", value="1M")
        .part("R6", "resistor", "out", "0", value="10k")
        .part("OUT", "amp", "out")
    )


def test_the_part_view(sim: Simulator) -> None:
    c = _with_output(boost_jig("MC34063A", 12.0, 330e3, 0.01)).build()
    view = part_view(sim, c, "U1", "med")["detail"]
    assert view["set"] == pytest.approx(1.25 * (1 + 330 / 1.8))
    assert view["out"] == pytest.approx(230.5, abs=1.5)
    # 10 mA, 0.69 mA in the divider (230 V over 331.8k) and 0.23 mA in the 1M
    assert view["load"] == pytest.approx(0.01092, abs=0.0002)
    assert view["holds"]
    assert view["most"] == pytest.approx(6.50 / view["set"], rel=0.01)
    # the supply into 1M over 10k: −40 dB, so the 1.2 V bursts are about 12 mV there
    assert "−40" in view["display"]["ripple"] and "mV" in view["display"]["ripple"]
    assert "hunts in bursts" in view["display"]["bursts"]


def test_the_module_holds_its_setting_up_to_its_sheets_current(sim: Simulator) -> None:
    def out(vin: float, load: str, shdn: str = "in") -> float:
        b = (
            CircuitBuilder("m").part("V1", "vsource", "in", "0", value=vin)
            .part("PS1", "hvmodule", model="NCH6300HV", volts=170,
                  pins={"vin": "in", "shdn": shdn, "gnd": "0", "out": "o"})
            .part("R1", "resistor", "o", "0", value=load)
        )  # fmt: skip
        return sim.op(b.build()).voltages["o"]

    assert out(12.0, "2.83k") == pytest.approx(170, abs=0.5)  # 60 mA: the sheet's
    assert out(5.0, "4.25k") == pytest.approx(170, abs=0.5)  # 40 mA from 5 V
    assert out(5.0, "2.83k") < 150  # 60 mA from 5 V is past it
    assert out(12.0, "10k", shdn="0") == pytest.approx(0, abs=0.01)  # SHDN low: off
