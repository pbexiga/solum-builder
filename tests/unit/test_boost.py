"""The boost converter's wiring and its averaged sums (D-444), on a-wai/boost_psu as drawn
(`model_checks.boost_jig`): numbers worked by hand from the MC34063A record."""

from pathlib import Path

import pytest

from solum.circuit.boost import boost_divider, boost_wiring
from solum.circuit.connectivity import connect
from solum.circuit.schema import Circuit, HvModule, Mc34063
from solum.model_checks import boost_jig
from solum.models import load_models
from solum.netlist import (
    NetlistError,
    Op,
    boost_currents,
    boost_limits,
    boost_power,
    generate_netlist,
    module_currents,
    module_power,
)

MODELS = load_models([Path(__file__).parents[2] / "library" / "models"])


def _boost(c: Circuit) -> Mc34063:
    part = next(p for p in c.parts if isinstance(p, Mc34063))
    return part


def _without(c: Circuit, ref: str) -> Circuit:
    return c.model_copy(update={"parts": [p for p in c.parts if p.ref != ref]})


def test_the_wiring_finds_the_blocks_parts() -> None:
    c = boost_jig("MC34063A", 12.0, 330e3, 0.01).build()
    w = boost_wiring(c, connect(c), _boost(c))
    assert w.problems == ()
    assert (w.timing and w.timing.ref, w.sense and w.sense.ref) == ("C3", "R1")
    assert (w.inductor and w.inductor.ref, w.diode and w.diode.ref) == ("L1", "D2")
    assert w.switch is not None and w.switch.ref == "Q2"
    assert (w.supply, w.node, w.out) == ("peak", "ht1", "ht")
    assert boost_divider(c, connect(c), _boost(c), w) == (330e3, 1.8e3)


@pytest.mark.parametrize(("tap", "found"), [(False, (330e3, 1.8e3)), (True, None)])
def test_a_divider_top_split_in_series_is_read_whole(tap: bool, found: object) -> None:
    """R4 as 150k + 180k (each under a resistor's 200 V at 230 V, D-445) reads as 330k;
    with anything else on the middle net it's a tap, not a chain, so no setting."""
    b = boost_jig("MC34063A", 12.0, 330e3, None)
    r4_fb = [label for label in b.labels if label["net"] == "fb"][1]  # U1, R4, R2, C4
    r4_fb["net"] = "mid"
    next(p for p in b.parts if p["ref"] == "R4")["value"] = "150k"
    b.part("R5", "resistor", "mid", "fb", value="180k")
    if tap:
        b.part("C9", "capacitor", "mid", "0", value="1n", kind="film")
    c = b.build()
    w = boost_wiring(c, connect(c), _boost(c))
    assert boost_divider(c, connect(c), _boost(c), w) == found


@pytest.mark.parametrize(
    ("gone", "says"),
    [("C3", "timing cap"), ("R1", "sense resistor"), ("L1", "inductor"),
     ("Q2", "nothing to switch"), ("R2", None)],
)  # fmt: skip
def test_a_missing_part_says_what_to_draw(gone: str, says: str | None) -> None:
    c = _without(boost_jig("MC34063A", 12.0, 330e3, 0.01).build(), gone)
    w = boost_wiring(c, connect(c), _boost(c))
    if says is None:  # R4 still reaches pin 5: it runs, but its setting can't be read
        assert w.problems == ()
        assert boost_divider(c, connect(c), _boost(c), w) is None
        return
    assert any(says in p for p in w.problems)
    with pytest.raises(NetlistError, match=says):
        generate_netlist(c, MODELS, Op())


def test_the_per_cycle_sums_by_hand() -> None:
    c = boost_jig("MC34063A", 12.0, 330e3, 0.01).build()
    w = boost_wiring(c, connect(c), _boost(c))
    ton, toff, limit = boost_limits(_boost(c), w, MODELS)
    assert ton == pytest.approx(0.915 * 470e-12 / 35e-6)  # 12.3 µs
    assert toff == pytest.approx(0.915 * 470e-12 / 220e-6)  # 1.95 µs
    assert limit == pytest.approx(0.3 / 0.22)  # 1.36 A, under the switch's 1.5 A
    # from 12 V the inductor would reach 1.47 A in ton, so the sense limit holds it
    ipk = 0.3 / 0.22
    want = 0.93 * 100e-6 * ipk**2 / 2 / (100e-6 * ipk / 12 + toff)
    assert boost_power(_boost(c), w, MODELS, 12.0) == pytest.approx(want)  # 6.5 W
    assert want == pytest.approx(6.50, abs=0.01)
    # from 5 V the inductor reaches only 0.61 A
    low = 5 * ton / 100e-6
    want = 0.93 * 100e-6 * low**2 / 2 / (100e-6 * low / 5 + toff)
    assert boost_power(_boost(c), w, MODELS, 5.0) == pytest.approx(want)


def test_the_currents_below_and_above_the_threshold() -> None:
    c = boost_jig("MC34063A", 12.0, 330e3, 0.01).build()
    w = boost_wiring(c, connect(c), _boost(c))
    most = boost_power(_boost(c), w, MODELS, 12.0) / 230
    out, draws = boost_currents(_boost(c), w, MODELS, 12.0, 230.0, 1.0)
    assert out == pytest.approx(most, rel=1e-6)
    assert draws == pytest.approx(230 * most / (0.93 * 12) + 0.0025)
    out, _ = boost_currents(_boost(c), w, MODELS, 12.0, 230.0, 1.3)  # 50 mV over: off
    assert out < most * 1e-8


def test_a_modules_power_follows_its_sheet() -> None:
    m = HvModule.model_validate({"ref": "PS1", "type": "hvmodule", "pos": [0, 0],
                                 "model": "NCH6300HV"})  # fmt: skip
    assert module_power(m, MODELS, 3.0) == 0.0
    assert module_power(m, MODELS, 3.7) == pytest.approx(5.1)
    assert module_power(m, MODELS, 9.0) == pytest.approx(6.8 + 3.4 * 4 / 7)
    assert module_power(m, MODELS, 15.0) == pytest.approx(10.2)
    out, draws = module_currents(m, MODELS, 12.0, 100.0, on=True)
    assert out == pytest.approx(10.2 / 100)  # bounded as if at its lowest setting, 100 V
    assert draws == pytest.approx(100 * out / (0.86 * 12))
    assert module_currents(m, MODELS, 12.0, 100.0, on=False) == (0.0, 0.0)


def test_a_module_set_outside_its_range_is_refused() -> None:
    from solum.circuit.build import CircuitBuilder

    b = (
        CircuitBuilder("m").part("V1", "vsource", "in", "0", value=12)
        .part("PS1", "hvmodule", model="NCH6300HV", volts=300,
              pins={"vin": "in", "shdn": "in", "gnd": "0", "out": "o"})
        .part("R1", "resistor", "o", "0", value="100k")
    )  # fmt: skip
    with pytest.raises(NetlistError, match="100 to 230 V"):
        generate_netlist(b.build(), MODELS, Op())


def test_the_boost_goes_on_the_board_and_the_module_off_it() -> None:
    from solum.export import built_where, why_not_moved
    from solum.guides import footprint_table
    from solum.stripboard.footprints import board_parts

    c = boost_jig("MC34063A", 12.0, 330e3, 0.01).build()
    board, problems = board_parts(c, MODELS, footprint_table(Path(__file__).parents[2] / "library"))
    assert problems == []
    assert board["U1"].footprint.shape == "dip" and len(board["U1"].footprint.order) == 8
    m = HvModule.model_validate({"ref": "PS1", "type": "hvmodule", "pos": [0, 0],
                                 "model": "NCH6300HV"})  # fmt: skip
    assert built_where(m) == "off-board"
    assert why_not_moved(m) == "A module is its own board, off this one, wired like a pot."
