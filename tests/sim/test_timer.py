"""The averaged NE555 boost (D-455) through ngspice, on Sushi Box FX's as drawn
(`model_checks.timer_jig`), against the switch-level reference
(.claude/skills/fit-model/worked/timer/, its settled outputs with the fitted UF4007)."""

from pathlib import Path

import numpy as np
import pytest

from solum.model_checks import timer_jig
from solum.models import ModelLibrary, load_models
from solum.netlist import Op, generate_netlist
from solum.probe import part_view
from solum.sim.native import NativeNgspice
from solum.simulate import Simulator

pytestmark = pytest.mark.sim

REPO = Path(__file__).parents[2]
MODELS: ModelLibrary = load_models([REPO / "library" / "models"])

# (supply, load, the reference's output and input current): worked/timer/refgrid.txt
REFERENCE = [
    (12.0, 200e3, 266.48, 0.0992), (12.0, 33.3e3, 253.35, 0.2371),
    (12.0, 10e3, 183.96, 0.3469), (9.0, 66.7e3, 246.83, 0.1846),
    (9.0, 16.7e3, 168.69, 0.2474),
]  # fmt: skip


@pytest.fixture(scope="module")
def sim(engine: NativeNgspice) -> Simulator:
    return Simulator(engine, MODELS)


@pytest.mark.parametrize(("vin", "load", "ref", "_"), REFERENCE)
def test_its_output_matches_the_switch_level_reference(
    sim: Simulator, vin: float, load: float, ref: float, _: float
) -> None:
    hv = sim.op(timer_jig("NE555", vin, load).build()).voltages["hv"]
    assert hv == pytest.approx(ref, rel=0.01)


@pytest.mark.parametrize(("vin", "load", "_", "ref"), REFERENCE)
def test_its_input_current_matches_the_reference_but_the_chips_own(
    engine: NativeNgspice, vin: float, load: float, _: float, ref: float
) -> None:
    """The reference's 555 draws nothing; the model adds the chip's own (7.4 mA at 12 V,
    5.3 mA at 9 V, less the 1N5817's drop). The rest within 8 % (7 % at the lightest
    load, where the averaging's losses tell most)."""
    text = generate_netlist(timer_jig("NE555", vin, load).build(), MODELS, Op()).text
    vec = engine.run(text).plot("op").vectors
    drawn = -float(next(v for k, v in vec.items() if k.lower().endswith("v1#branch"))[0].real)
    chip = 2.5e-3 + 7e-4 * (vin - 0.3 - 5)
    assert drawn - chip == pytest.approx(ref, rel=0.08)


def test_a_load_step_settles_without_hunting(engine: NativeNgspice) -> None:
    text = generate_netlist(timer_jig("NE555", 12.0, 200e3).build(), MODELS, Op()).text
    step = "Istep hv 0 PWL(0 0 50m 0 50.01m 5m)\n.tran 20u 200m 0 50u"
    vec = engine.run(text.replace(".op", step)).plot("tran").vectors
    t, hv = np.asarray(vec["time"].real), np.asarray(vec["hv"].real)
    before, after = hv[(t > 30e-3) & (t < 50e-3)], hv[t > 170e-3]
    assert np.ptp(before) < 0.2  # steady from its operating point
    assert 250 < after.mean() < before.mean() - 5  # the soft loop gives way a little
    assert np.ptp(after) < 0.5


def test_the_part_view(sim: Simulator) -> None:
    b = timer_jig("NE555", 12.0, 33.3e3)
    c = b.part("OUT", "amp", "hv").build()
    view = part_view(sim, c, "U1", "med")["detail"]
    assert view["out"] == pytest.approx(253.8, abs=1.5)
    # 7.6 mA in the 33.3k, 1.1 mA in the divider, 0.25 mA in the amp's 1M
    assert view["load"] == pytest.approx(0.0089, abs=0.0003)
    assert view["holds"] and view["most"] > view["load"]
    assert view["frequency"] == pytest.approx(48e3, rel=0.05)
    assert view["chip"] == pytest.approx(2.5e-3 + 7e-4 * 6.7, rel=0.02)
    # what the view says it draws is what ngspice draws from the supply (the 1N5817's drop
    # aside: the timer sees VIN after it)
    text = generate_netlist(c, MODELS, Op()).text
    vec = sim.engine.run(text).plot("op").vectors
    drawn = -float(next(v for k, v in vec.items() if k.lower().endswith("v1#branch"))[0].real)
    assert view["input"] + view["chip"] == pytest.approx(drawn, rel=0.01)
    assert "feedback is holding" in view["display"]["cont"]
    assert "no bursts" in view["display"]["ripple"]


def test_overloaded_cont_sits_at_its_highest(sim: Simulator) -> None:
    c = timer_jig("NE555", 9.0, 10e3).part("OUT", "amp", "hv").build()
    view = part_view(sim, c, "U1", "med")["detail"]
    assert not view["holds"]
    assert "at or near its highest" in view["display"]["cont"]


def test_the_wiring_problem_shows_in_the_view(sim: Simulator) -> None:
    c = timer_jig("NE555", 12.0, 33.3e3, reset="0").part("OUT", "amp", "hv").build()
    # the run stops on it, so the view is read from a circuit the simulator refuses
    with pytest.raises(Exception, match="RESET"):
        part_view(sim, c, "U1", "med")
