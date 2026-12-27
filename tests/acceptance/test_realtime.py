"""solum-engine's full table (D-531): every starter it plays against ngspice at three levels,
and at its knobs' corners with inputs no guitar gives. The known misses are listed with what
they measure, so none grows unseen; one that's gone fails too, to be taken off the list."""

from pathlib import Path

import numpy as np
import pytest

from solum.analysis.measures import to_db
from solum.circuit.io import load_circuit
from solum.circuit.schema import Circuit
from solum.models import load_models
from solum.realtime.check import (
    HARD,
    HARMONICS_DB,
    HEARD,
    LOUD,
    RATE,
    RESPONSE_DB,
    Player,
    hard_inputs,
    knob_corners,
    pluck,
    response_errors,
    tone_errors,
)
from solum.realtime.compile import compile_circuit, knob_ohms
from solum.realtime.native import RealtimeEngine
from solum.sim.native import NativeNgspice
from solum.simulate import Simulator
from tests.parity.test_realtime import PLAYED, REPO
from tests.sim.conftest import engine

__all__ = ["engine"]

LEVELS = (0.1, 0.3, 1.0)
# starter, volts → its worst harmonic, dB: the Rat's even ones, 60 dB down, as its LM308 slews
# (0.2 at twice this rate)
HARMONIC_MISSES = {("proco-rat", 1.0): 2.8}
# starter → its worst small-signal error at a corner, dB: Volume at 0, 80 dB down
CORNER_MISSES = {"boss-bd2": 0.55}
LOUDEST = 14.0  # volts: a 9 V supply and the 5 V input; more can only come from the solver


@pytest.fixture(scope="module")
def sim(engine: NativeNgspice) -> Simulator:
    return Simulator(engine, load_models([REPO / "library" / "models"]))


@pytest.mark.parametrize("path", PLAYED, ids=lambda p: p.stem)
def test_harmonics_at_every_level(sim: Simulator, path: Path) -> None:
    player = Player(sim, load_circuit(path))
    for volts in LEVELS:
        worst = max(abs(d) for d in tone_errors(player, volts) if d is not None)
        if (miss := HARMONIC_MISSES.get((path.stem, volts))) is None:
            assert worst < HARMONICS_DB, volts
        else:
            assert worst == pytest.approx(miss, abs=0.2), volts


@pytest.mark.parametrize("path", PLAYED, ids=lambda p: p.stem)
def test_knob_corners(sim: Simulator, path: Path) -> None:
    player = Player(sim, load_circuit(path))
    worst = 0.0
    inputs = {"silence": np.zeros(1000), "a loud note": pluck(LOUD)} | hard_inputs()
    for knobs in knob_corners(player.circuit):
        player.turn(knobs)
        assert player.rested, knobs
        worst = max(worst, float(np.abs(response_errors(player)[1]).max()))
        for name, x in inputs.items():
            assert np.abs(player.play(x)).max() < LOUDEST, (knobs, name)
    counts = player.engine.counts()
    assert (counts.unsolved, counts.resets, counts.mutes) == (0, 0, 0)
    if (miss := CORNER_MISSES.get(path.stem)) is None:
        assert worst < RESPONSE_DB
    else:
        assert worst == pytest.approx(miss, abs=0.1)


def starter(name: str) -> Circuit:
    return load_circuit(REPO / "library" / "starters" / f"{name}.json")


@pytest.mark.parametrize("name", ["boss-bd2", "boss-bd2-aion"])
def test_the_bd2s_dont_blow_up(sim: Simulator, name: str) -> None:
    """Thirty junctions, the most of any starter: at 5 V they need more than a sample's usual
    steps, and once came out at up to a million volts (D-532)."""
    player = Player(sim, starter(name))
    t = np.arange(RATE // 16) / RATE
    for knobs in knob_corners(player.circuit):
        player.turn(knobs)
        for hertz in (300, 1000, 6000, 10000):
            out = player.play(HARD * np.sin(2 * np.pi * hertz * t))
            assert np.abs(out).max() < 3.7, (knobs, hertz)  # 3.33 V solved to 1e-8 V
    counts = player.engine.counts()
    assert counts.finer > 1000 and counts.retried > 1000
    assert (counts.unsolved, counts.resets, counts.mutes) == (0, 0, 0)


# starter, volts, hertz, the most its squared error may be; knobs up, at the rate it plays at
LOUD_TREBLE = [
    ("boss-bd2-aion", 1.0, 3000.0, 1e-2),  # its last op-amp winds up against its rail
    ("boss-bd2", 1.0, 3000.0, 1e-2),
    ("fuzz-face", 1.0, 3000.0, 3e-3),  # its transistors' charge
    ("big-muff-pi-v3", 5.0, 3000.0, 2e-2),
    ("ts808", 5.0, 3000.0, 3e-3),
]


@pytest.mark.parametrize(("name", "volts", "hertz", "most"), LOUD_TREBLE)
def test_loud_treble_plays_as_ngspice_has_it(
    sim: Simulator, name: str, volts: float, hertz: float, most: float
) -> None:
    """What finer steps, the op-amps' second stage, a transistor's moving charge and a treble
    filter that lets go are for (D-534). The peak too: a Big Muff's was half as high again."""
    player = Player(sim, starter(name))
    player.turn(knob_corners(player.circuit)[-1])
    seconds = 0.015
    t = np.arange(round(seconds * RATE)) / RATE
    ours = player.play(volts * np.sin(2 * np.pi * hertz * t))
    time, waves = sim.from_rest(player.circuit, hertz, volts, seconds, 8 * RATE, [player.output])
    theirs = np.interp(t, time, waves[player.output])
    assert ((ours - theirs) ** 2).sum() < most * (theirs**2).sum()
    assert np.abs(ours).max() < 1.1 * np.abs(theirs).max()


def test_it_rests_at_the_same_point_at_any_rate(sim: Simulator) -> None:
    """Its supply comes through a protection diode: at some rates the Aion's operating point was
    found with the pedal off, and its treble filter then silenced it (D-534)."""
    player = Player(sim, starter("boss-bd2-aion"))
    player.turn(knob_corners(player.circuit)[-1])
    circuit, knobs = player.circuit, knob_ohms(player.circuit)
    ohms = list(knobs.values())
    elements = compile_circuit(circuit, sim.models, sim.op(circuit).voltages)
    ngspice = sim.ac(circuit, HEARD)
    said = to_db(ngspice.responses[player.output])[[0]]
    for rate in (384e3, 768e3, *np.geomspace(3.8e6, 29e6, 60)):
        engine = RealtimeEngine(
            elements.text, [elements.nodes[player.output]], float(rate), tuple(knobs)
        )
        engine.set_knobs(ohms)
        assert engine.rest(), rate
        assert to_db(engine.transfer(ngspice.freq[:1])) == pytest.approx(said, abs=0.1), rate
    slow = Player(sim, circuit, rate=384e3)
    assert slow.engine.design_warp(ohms).sum() == pytest.approx(1.0, abs=0.05)
