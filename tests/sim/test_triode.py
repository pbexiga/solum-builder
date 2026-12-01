"""A dual triode (D-427) through ngspice: a 12AX7 common-cathode stage biased as JJ's
ECC83S resistance-coupled table gives it, and its heater wired 12.6 V or 6.3 V.

JJ's table (page 1, cathode grid bias): Ub 250 V, Ra 100 kΩ, Rk 1.5 kΩ, Rg 330 kΩ gives
Ia 0.86 mA; Ub 250 V, Ra 47 kΩ, Rk 1.2 kΩ gives 1.18 mA, 10 % here as in the model's
record. The sheet's heater: 12.6 V at 150 mA, 6.3 V at 300 mA. And each triode's card in
ngspice against the fitter's own sums (`fit_models.Triode`, D-426).
"""

import importlib.util
from pathlib import Path

import numpy as np
import pytest

from solum.circuit.build import CircuitBuilder
from solum.model_checks import triode_point
from solum.models import ModelLibrary, load_models
from solum.netlist import Op, Tran, generate_netlist
from solum.sim.native import NativeNgspice
from solum.simulate import Simulator

REPO = Path(__file__).parents[2]
TRIODES = ("12AX7", "12AT7", "12AU7")
_spec = importlib.util.spec_from_file_location("fit_models", REPO / "scripts" / "fit_models.py")
assert _spec and _spec.loader
fit = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(fit)


def fitted(models: ModelLibrary, tube: str):
    """The fitter's numbers, from the card's third comment line ("G=…, mu=…, …")."""
    line = models.get(tube).card.splitlines()[2].lstrip("* ")
    return fit.Triode.from_vector([float(kv.split("=")[1]) for kv in line.split(", ")])


@pytest.fixture(scope="module")
def models() -> ModelLibrary:
    return load_models([REPO / "library" / "models"])


def tube_stage(b_plus: float, ra: str, rk: str, rg: str, heater: str = "12.6") -> CircuitBuilder:
    """V1A as a common-cathode stage (grid leak 1M, plate load `ra`, cathode `rk`, the next
    stage's grid leak `rg` through 22n), V1B's pins unused, the heater on `heater` (12.6:
    F1 on a 12.6 V source V2 and F2 on ground; 6.3: F1 and F2 on a 6.3 V source, CT on
    ground)."""
    b = CircuitBuilder("12AX7 stage").rail("V+", b_plus)
    b.part("V2", "vsource", "vh", "0", value="12.6" if heater == "12.6" else "6.3")
    b.part("IN", "guitar", "in").part("C1", "capacitor", "in", "g", value="22n")
    b.part("R1", "resistor", "g", "0", value="1M")
    b.part("R2", "resistor", "V+", "p", value=ra).part("R3", "resistor", "k", "0", value=rk)
    b.part("C2", "capacitor", "p", "o", value="22n").part("R4", "resistor", "o", "0", value=rg)
    b.part("V1A", "triode", "p", "g", "k", model="12AX7", half="a")
    b.part("V1B", "triode", model="12AX7", half="b")
    if heater == "12.6":
        b.part("V1C", "heater", pins={"F1": "vh", "F2": "0"}, model="12AX7")
    else:
        b.part("V1C", "heater", pins={"F1": "vh", "F2": "vh", "CT": "0"}, model="12AX7")
    return b.part("OUT", "amp", "o")


def _op(engine: NativeNgspice, models: ModelLibrary, b: CircuitBuilder) -> dict[str, float]:
    netlist = generate_netlist(b.build(), models, Op())
    vectors = engine.run(netlist.text).plot("op").vectors
    found = {net: float(vectors[n][0].real) for net, n in netlist.nodes.items() if n in vectors}
    found |= {k.lower(): float(v[0].real) for k, v in vectors.items() if k.endswith("#branch")}
    return found


@pytest.mark.sim
@pytest.mark.parametrize(
    ("ra", "rk", "rg", "ia"), [("100k", "1k5", "330k", 0.86e-3), ("47k", "1k2", "150k", 1.18e-3)]
)
def test_a_12ax7_stage_draws_the_sheets_plate_current(
    engine: NativeNgspice, models: ModelLibrary, ra: str, rk: str, rg: str, ia: float
) -> None:
    op = _op(engine, models, tube_stage(250.0, ra, rk, rg))
    ohms = {"100k": 100e3, "47k": 47e3}[ra]
    assert (250.0 - op["p"]) / ohms == pytest.approx(ia, rel=0.10)
    assert op["k"] == pytest.approx(ia * {"1k5": 1.5e3, "1k2": 1.2e3}[rk], rel=0.10)


@pytest.mark.sim
@pytest.mark.parametrize(("wiring", "amps"), [("12.6", 0.15), ("6.3", 0.30)])
def test_a_heater_draws_the_sheets_current_either_way_it_is_wired(
    engine: NativeNgspice, models: ModelLibrary, wiring: str, amps: float
) -> None:
    op = _op(engine, models, tube_stage(250.0, "100k", "1k5", "330k", wiring))
    rail = op["v2#branch"]
    assert abs(rail) == pytest.approx(amps, rel=1e-3)


@pytest.mark.sim
def test_a_heater_on_the_supply_rail_counts_in_what_the_rail_delivers(
    engine: NativeNgspice, models: ModelLibrary
) -> None:
    """A starved-plate pedal on 12 V (D-427): the heater wired 12.6 V straight across V+,
    so the rail delivers its 150 mA (12 V / 84 ohm: 143 mA) besides the plate's; the Power
    chip's reading and battery life read this figure."""
    b = CircuitBuilder("starved").rail("V+", 12.0).part("IN", "guitar", "in")
    b.part("C1", "capacitor", "in", "g", value="22n").part("R1", "resistor", "g", "0", value="1M")
    b.part("R2", "resistor", "V+", "p", value="100k").part("R3", "resistor", "k", "0", value="1k5")
    b.part("V1A", "triode", "p", "g", "k", model="12AX7", half="a")
    b.part("V1B", "triode", model="12AX7", half="b")
    b.part("V1C", "heater", pins={"F1": "V+", "F2": "0"}, model="12AX7")
    op = Simulator(engine, models).op(b.part("OUT", "amp", "p").build())
    plate = (12.0 - op.voltages["p"]) / 100e3
    assert op.supply["V+"] == pytest.approx(12.0 / 84.0 + plate, rel=1e-3)


@pytest.mark.sim
@pytest.mark.parametrize("tube", TRIODES)
@pytest.mark.parametrize(("va", "vgk"), [(250.0, -2.0), (100.0, -1.0), (40.0, -0.5), (12.0, 0.0),
                                         (5.0, -0.2), (1.0, 0.3)])  # fmt: skip
def test_the_card_in_ngspice_is_the_fitters_triode(
    engine: NativeNgspice, models: ModelLibrary, tube: str, va: float, vgk: float
) -> None:
    ia = triode_point(engine, models, models.get(tube), va, vgk)[0]
    assert ia == pytest.approx(
        float(fitted(models, tube).ia(np.array(va), np.array(vgk))), rel=1e-4
    )


@pytest.mark.sim
@pytest.mark.parametrize("tube", TRIODES)
def test_a_starved_stage_on_12_v_runs_a_clipping_transient(
    engine: NativeNgspice, models: ModelLibrary, tube: str
) -> None:
    """Grid-leak bias on 12 V (Blencowe's way), driven hard enough to clip both ways: the
    plate swings through the hand-over's low end every cycle and the run completes."""
    b = CircuitBuilder("starved").rail("V+", 12.0).part("IN", "guitar", "in")
    b.part("C1", "capacitor", "in", "g", value="100n").part("R1", "resistor", "g", "0", value="1M")
    b.part("R2", "resistor", "V+", "p", value="47k")
    b.part("V1A", "triode", "p", "g", "0", model=tube, half="a")
    b.part("V1B", "triode", model=tube, half="b")
    b.part("V1C", "heater", pins={"F1": "V+", "F2": "0"}, model=tube)
    b.part("C2", "capacitor", "p", "o", value="100n").part("R3", "resistor", "o", "0", value="1M")
    run = Tran(freq=1e3, amplitude=2.0, stop=20e-3, max_step=10e-6)
    netlist = generate_netlist(b.part("OUT", "amp", "o").build(), models, run)
    plate = np.asarray(engine.run(netlist.text).plot("tran").vectors[netlist.nodes["p"]].real)
    assert 0.0 < plate.min() < 4.0 and 8.0 < plate.max() <= 12.0
