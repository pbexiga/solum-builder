"""The fixed regulator (D-227) through ngspice, against onsemi's MC78L12A figures: 12 V at
19 V in, 120 mV over 14.5-27 V (line), 20 mV over 1-100 mA (load), 1.7 V dropout, and
4.2 mA of bias current drawn from the input."""

from pathlib import Path

import pytest

from solum.circuit.build import CircuitBuilder
from solum.circuit.schema import Circuit
from solum.models import ModelLibrary, load_models
from solum.netlist import NetlistError
from solum.probe import part_view
from solum.rules.run import Checker, rule_book
from solum.sim.native import NativeNgspice
from solum.simulate import Simulator

REPO = Path(__file__).parents[2]


@pytest.fixture(scope="module")
def sim(engine: NativeNgspice) -> Simulator:
    models: ModelLibrary = load_models([REPO / "library" / "models"])
    return Simulator(engine, models)


def regulated(sim: Simulator, vin: float, load: str = "1M", model: str = "78L12") -> float:
    b = (
        CircuitBuilder("reg").rail("V+", 9)
        .part("V1", "vsource", "VS", "0", value=vin)
        .part("U1", "regulator", "VS", "o", "0", model=model)
        .part("R1", "resistor", "o", "0", value=load)
    )  # fmt: skip
    return sim.op(b.build()).voltages["o"]


def test_twelve_volts_at_the_sheets_input(sim: Simulator) -> None:
    assert regulated(sim, 19.0) == pytest.approx(12.0, abs=1e-3)


def test_line_and_load_regulation(sim: Simulator) -> None:
    line = regulated(sim, 27.0) - regulated(sim, 14.5)
    assert line == pytest.approx(0.12, abs=0.005)  # the sheet's 120 mV
    # 1 mA (12k) to 100 mA (120 Ω): the sheet's 20 mV
    load = regulated(sim, 19.0, "12k") - regulated(sim, 19.0, "120")
    assert load == pytest.approx(0.02, abs=0.002)


def test_below_dropout_the_output_follows_the_input(sim: Simulator) -> None:
    assert regulated(sim, 9.0) == pytest.approx(9.0 - 1.7, abs=0.01)
    assert regulated(sim, 0.0) == pytest.approx(0.0, abs=1e-3)
    # the corner is rounded over 0.1 V: 13.7 V in holds 11.9 V
    assert 11.85 < regulated(sim, 13.7) < 11.95


def test_a_model_of_another_type_is_refused(sim: Simulator) -> None:
    with pytest.raises(NetlistError, match="not a regulator"):
        regulated(sim, 19.0, model="TC1044S")


def test_the_input_draws_the_load_and_the_bias_current(sim: Simulator) -> None:
    b = (
        CircuitBuilder("reg").rail("V+", 19)
        .part("U1", "regulator", "V+", "o", "0", model="78L12")
        .part("R1", "resistor", "o", "0", value="1k2")
    )  # fmt: skip
    op = sim.op(b.build())
    assert op.supply["V+"] == pytest.approx(op.voltages["o"] / 1200 + 4.2e-3, rel=1e-3)


def adjusted(sim: Simulator, vin: float, r2: str = "2k2") -> float:
    """An LM317 (D-436) as TI's Typical Application: R1 240 Ω from OUT to ADJ, R2 from ADJ
    to ground."""
    b = (
        CircuitBuilder("lm317").rail("V+", 9)
        .part("V1", "vsource", "VS", "0", value=vin)
        .part("U1", "regulator", "VS", "o", "adj", model="LM317")
        .part("R1", "resistor", "o", "adj", value="240")
        .part("R2", "resistor", "adj", "0", value=r2)
    )  # fmt: skip
    return sim.op(b.build()).voltages["o"]


def test_an_lm317_sets_its_output_by_two_resistors(sim: Simulator) -> None:
    """TI's Equation 1: 1.25 V x (1 + R2/R1) + 50 µA x R2; 2k2: 12.708 + 0.110 = 12.82 V.
    Line regulation 0.01 %/V: 19 mV from 20 V to 35 V in. (Nearer its dropout, as at 15 V,
    the model's 0.1 V rounded corner, held at the reference, costs ~5 mV at the output.)"""
    assert adjusted(sim, 20.0) == pytest.approx(12.82, abs=0.01)
    assert adjusted(sim, 35.0) - adjusted(sim, 20.0) == pytest.approx(0.019, abs=0.003)
    # 1k: 1.25 x (1 + 1000/240) + 0.05 = 6.51 V, a heater's 6.3 V within its ±10 % (D-429)
    assert adjusted(sim, 12.0, "1k") == pytest.approx(6.51, abs=0.01)


def test_an_lm317_below_dropout_follows_its_input(sim: Simulator) -> None:
    """Less than 1.65 V from input to output (Figure 6-18 at 200 mA): the output is the
    input less about that (the rounded corner and ADJ's 50 µA add ~30 mV)."""
    assert adjusted(sim, 13.0) == pytest.approx(13.0 - 1.65, abs=0.05)


def test_a_78l09_from_18_v_at_80_ma_is_too_hot_and_its_view_says_so(sim: Simulator) -> None:
    """D-472, the plan's case: 9 V x 80 mA + 18 V x 3.0 mA = 0.77 W, over the 0.63 W a
    TO-92 sheds in free air ((150 - 25) / 200); the same load on a TO-220 7809 is 40 % of
    its 1.92 W."""

    def built(model: str) -> Circuit:
        return (
            CircuitBuilder("hot").rail("V+", 9)
            .part("V1", "vsource", "VS", "0", value=18.0)
            .part("U1", "regulator", "VS", "o", "0", model=model)
            .part("R1", "resistor", "o", "0", value="112", rating_w=1.0)
        ).build()  # fmt: skip

    d = part_view(sim, built("78L09"), "U1", "soft")["detail"]
    iout = 8.994 / 112
    assert d["current"] == pytest.approx(iout, rel=1e-3)
    assert d["heat"] == pytest.approx((18.0 - 8.994) * iout + 18.0 * 0.003, rel=1e-3)
    assert d["limit"] == pytest.approx(0.625) and d["load"] > 1.0
    assert d["display"]["limit"] == "625 mW"
    checker = Checker(rule_book(REPO / "library"), sim.models)
    found = {p.rule for p in checker.check(built("78L09"), sim)[0] if "U1" in p.refs}
    assert "regulator-too-hot" in found and "regulator-runs-hot" not in found
    cool = part_view(sim, built("7809"), "U1", "soft")["detail"]
    assert cool["load"] == pytest.approx(0.40, abs=0.01)
    assert not {p.rule for p in checker.check(built("7809"), sim)[0]} & {
        "regulator-too-hot",
        "regulator-runs-hot",
    }


@pytest.mark.parametrize("model", ["LM317", "78L12"])
def test_a_lifted_gnd_pin_solves_with_its_bias_current_gone(
    sim: Simulator, engine: NativeNgspice, model: str
) -> None:
    """Its gnd (an LM317's ADJ) on nothing: the bias current has nowhere to go, as on the
    bench, so the model's fades out below 0.5 V from input to gnd instead of driving the pin
    to tens of kilovolts through the leak (the 78L12 read 873 MV). ngspice solves it, gmin
    stepping completing, with nothing failed or singular (the Mac's build had called it a
    singular matrix), the output near the input, as an LM317 with ADJ open rises. Found by
    the mutation test's lift-pin on the Archibald2022's heater LM317."""
    from solum.netlist import Op, generate_netlist

    b = (
        CircuitBuilder("lifted").rail("V+", 9)
        .part("V1", "vsource", "VS", "0", value=12.0)
        .part("U1", "regulator", "VS", "o", "nc", model=model)
        .part("R1", "resistor", "o", "0", value="42")
    )  # fmt: skip
    log = engine.run(generate_netlist(b.build(), sim.models, Op()).text).log
    assert not [line for line in log if "failed" in line or "singular" in line.lower()]
    assert 9.0 < sim.op(b.build()).voltages["o"] < 12.0
