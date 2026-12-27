"""The LM358's output has no current at rest (D-1009): TI's own crossover test, and its cure."""

import numpy as np
import pytest

from solum.sim.native import NativeNgspice
from tests.sim.test_realtime_compile import LIBRARY

pytestmark = pytest.mark.sim
CARD = LIBRARY.get("LM358").card


def run(engine: NativeNgspice, lines: list[str], step: str, stop: str) -> tuple[np.ndarray, ...]:
    text = "\n".join(["* LM358", CARD, *lines, f".tran {step} {stop} 0 {step}", ".end", ""])
    got = engine.run(text, timeout=30).plot("tran").vectors
    return np.asarray(got["time"]), np.asarray(got["out"])


def test_a_load_that_turns_round_throws_it_off_as_ti_measured(engine: NativeNgspice) -> None:
    """SLOA277B Figures 4-7 and 4-8: 5 V held into ±1 mA jumps by about 2 V, back in 8 us."""
    t, v = run(engine, ["Vp vp 0 10", "Vin in 0 5", "X1 in out vp 0 out LM358", "R1 out t 3.9k",
                        "Vt t 0 PULSE(8.9 1.1 5u 0.2u 0.2u 17u 34u)"], "20n", "39u")  # fmt: skip
    assert v.min() == pytest.approx(2.8, abs=0.3)
    assert v.max() == pytest.approx(7.0, abs=0.3)
    off = t[(t > 5e-6) & (t < 21e-6) & (np.abs(v - 5) > 0.05)]
    assert off.max() - 5e-6 == pytest.approx(7.5e-6, abs=1e-6)


@pytest.mark.parametrize(("pull", "least", "most"), [("", 0.02, 0.2), ("R9 x 0 2.2k", 0, 0.002)])
def test_a_resistor_to_ground_cures_its_crossover(
    engine: NativeNgspice, pull: str, least: float, most: float
) -> None:
    """A gain of 11 at 30 mV into 10k: several per cent, all but gone with 2 mA drawn."""
    t, v = run(engine, ["Vp vp 0 9", "Vr r 0 4.5", "Vin s r SIN(0 0.03 1k)", "R2 x m 100k",
                        "X1 s m vp 0 x LM358", "R3 m g 10k", "C2 g 0 10u IC=4.5", "C3 x out 10u",
                        "RL out 0 10k", pull], "1u", "60m")  # fmt: skip
    grid = np.linspace(57e-3, 60e-3, 3 * 1024, endpoint=False)
    bins = np.abs(np.fft.rfft(np.interp(grid, t, v)))
    thd = np.sqrt((bins[6:63:3] ** 2).sum()) / bins[3]
    assert least <= thd < most


def test_it_still_reaches_ground(engine: NativeNgspice) -> None:
    """5 mV typical, 20 mV at most, into a load to V− (SLOS068AB 5.7)."""
    _, v = run(engine, ["Vp vp 0 5", "Vin in 0 SIN(2.5 4 100)", "X1 in out vp 0 out LM358",
                        "R1 out 0 10k"], "10u", "20m")  # fmt: skip
    assert 0 <= v.min() < 0.02
    assert v.max() == pytest.approx(3.6, abs=0.1)
