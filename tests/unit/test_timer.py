"""The 555 timer's wiring and its averaged boost sums (D-455), on Sushi Box FX's NE555 boost
as drawn (`model_checks.timer_jig`): numbers worked by hand from the NE555 and IRF740
records."""

import math
from pathlib import Path

import pytest

from solum.circuit.build import CircuitBuilder
from solum.circuit.connectivity import connect
from solum.circuit.schema import Circuit, Timer
from solum.circuit.timer import timer_wiring
from solum.model_checks import timer_jig
from solum.models import load_models
from solum.netlist import (
    NetlistError,
    Op,
    generate_netlist,
    timer_currents,
    timer_most_peak,
    timer_on_time,
    timer_parts,
    timer_peak,
    timer_quiescent,
)

MODELS = load_models([Path(__file__).parents[2] / "library" / "models"])
R_LOOP = 0.3 + 0.32065 + 0.030822  # L1's 0.3 Ω, the IRF740's rd and rs


def _timer(c: Circuit) -> Timer:
    part = next(p for p in c.parts if isinstance(p, Timer))
    return part


def _wired(b: CircuitBuilder) -> tuple[Circuit, Timer]:
    c = b.build()
    return c, _timer(c)


def test_the_wiring_finds_the_drawn_parts() -> None:
    c, t = _wired(timer_jig("NE555", 12.0, 33.3e3))
    w = timer_wiring(c, connect(c), t)
    assert w.problems == ()
    assert (w.ra and w.ra.ref, w.rb and w.rb.ref, w.timing and w.timing.ref) == ("R7", "R8", "C4")
    assert (w.switch and w.switch.ref, w.inductor and w.inductor.ref) == ("Q2", "L1")
    assert w.diode is not None and w.diode.ref == "D2"
    assert [x.ref for x in w.snubber] == ["C3"]  # through R4's 2.2k
    assert (w.supply, w.node, w.out) == ("vin", "drain", "hv")


def _without(c: Circuit, ref: str) -> Circuit:
    return c.model_copy(update={"parts": [p for p in c.parts if p.ref != ref]})


@pytest.mark.parametrize(
    ("ref", "said"),
    [
        ("C4", "needs its timing parts"),
        ("R7", "needs its timing parts"),
        ("Q2", "only as a boost converter's driver"),
        ("L1", "needs an inductor from the supply"),
        ("D2", "needs an inductor from the supply"),
    ],
)
def test_a_missing_part_is_named(ref: str, said: str) -> None:
    c = _without(timer_jig("NE555", 12.0, 33.3e3).build(), ref)
    assert said in timer_wiring(c, connect(c), _timer(c)).problems[0]


def test_reset_low_and_trig_apart_are_named() -> None:
    c, t = _wired(timer_jig("NE555", 12.0, 33.3e3, reset="0", trig="trg"))
    problems = timer_wiring(c, connect(c), t).problems
    assert "RESET" in problems[0] and "TRIG" in problems[1]


def test_the_parts_figures() -> None:
    c, t = _wired(timer_jig("NE555", 12.0, 33.3e3))
    parts = timer_parts(t, timer_wiring(c, connect(c), t), MODELS)
    figures = (parts.ra, parts.rb, parts.c, parts.induct)
    assert figures == pytest.approx((1e3, 10e3, 1.5e-9, 100e-6))
    assert parts.r_loop == pytest.approx(R_LOOP)
    assert parts.c_node == pytest.approx(110e-12)  # C3 and the MOSFET's 10 pF


def test_the_on_time_is_tis_with_cont_free() -> None:
    """CONT at 2/3 VCC (its own divider): TI's tH = 0.693 (RA + RB) C (SLFS022K eq. 1),
    11.4 µs; pulled down to 4 V of 12, ln(10/8) of it."""
    c, t = _wired(timer_jig("NE555", 12.0, 33.3e3))
    parts = timer_parts(t, timer_wiring(c, connect(c), t), MODELS)
    assert timer_on_time(parts, 12.0, 8.0) == pytest.approx(math.log(2) * 11e3 * 1.5e-9)
    assert timer_on_time(parts, 12.0, 4.0) == pytest.approx(math.log(10 / 8) * 16.5e-6)


def test_the_peak_and_what_it_gives() -> None:
    c, t = _wired(timer_jig("NE555", 12.0, 33.3e3))
    w = timer_wiring(c, connect(c), t)
    parts = timer_parts(t, w, MODELS)
    ton = math.log(2) * 16.5e-6
    peak = 12 / R_LOOP * (1 - math.exp(-R_LOOP * ton / 100e-6))
    assert timer_peak(parts, 12.0, ton) == pytest.approx(peak)
    assert peak == pytest.approx(1.32, abs=0.01)
    assert timer_most_peak(t, w, MODELS, 12.0, 12.0) == pytest.approx(peak)
    out, draws, freq = timer_currents(t, w, MODELS, 12.0, 12.0, 8.0, 250.0)
    assert freq == pytest.approx(1 / (ton + 10e3 * 1.5e-9 * math.log(2) + 0.5e-6))
    taken = 50e-6 * peak**2 * freq * 250 / 238
    lost = 110e-12 * 250**2 * freq
    assert out == pytest.approx((0.95 * taken - lost) / 250)
    assert draws == pytest.approx(taken)  # what reaches the output and what's lost, over η


def test_the_chips_own_current() -> None:
    t = Timer(ref="U1", type="timer", model="NE555", pos=(0, 0))
    assert timer_quiescent(t, MODELS, 5.0) == pytest.approx(2.5e-3)
    assert timer_quiescent(t, MODELS, 12.0) == pytest.approx(2.5e-3 + 7e-3 * 0.7)


def test_a_boost_model_on_a_timer_is_refused() -> None:
    b = timer_jig("NE555", 12.0, 33.3e3)
    next(p for p in b.parts if p["ref"] == "U1")["model"] = "MC34063A"
    with pytest.raises(NetlistError, match="not a 555 timer"):
        generate_netlist(b.build(), MODELS, Op())


def test_it_goes_on_the_board_as_a_dip8() -> None:
    from solum.guides import footprint_table
    from solum.stripboard.footprints import board_parts

    table = footprint_table(Path(__file__).parents[2] / "library")
    found, problems = board_parts(timer_jig("NE555", 12.0, 33.3e3).build(), MODELS, table)
    assert problems == []
    assert len(found["U1"].footprint.order) == 8 and found["U1"].footprint.row_holes
