"""solum-engine's light mode by its own, looser marks against ngspice (D-1023): every starter at
48 kHz, where a player runs it. Normal mode's are in `test_realtime.py`."""

from pathlib import Path

import numpy as np
import pytest

from solum.circuit.io import load_circuit
from solum.models import load_models
from solum.realtime.check import (
    HARD,
    LOUD,
    RESPONSE_DB,
    Player,
    cost,
    hard_inputs,
    knob_corners,
    pluck,
    response_errors,
    tone_errors,
)
from solum.realtime.native import LIGHT, LOW_LATENCY, Samples
from solum.sim.native import NativeNgspice
from solum.simulate import Simulator
from tests.acceptance.test_realtime import CORNER_MISSES, LOUDEST
from tests.parity.test_realtime import REPO, STARTERS
from tests.sim.conftest import engine

__all__ = ["engine"]

RATE = 48000
TREBLE = 11500.0  # Hz: right up to here, duller above (its filter stops at 12 kHz)
HARMONICS_DB = 1.5  # normal mode's mark is 1.0
FALSE_TONES_DB = -15.0  # under a loud high note, knobs as drawn


@pytest.fixture(scope="module")
def sim(engine: NativeNgspice) -> Simulator:
    return Simulator(engine, load_models([REPO / "library" / "models"]))


def light(sim: Simulator, path: Path) -> Player:
    return Player(sim, load_circuit(path), rate=RATE, oversampling=LIGHT)


def starter(name: str) -> Path:
    return REPO / "library" / "starters" / f"{name}.json"


@pytest.mark.parametrize("path", STARTERS, ids=lambda p: p.stem)
def test_harmonics_at_every_level(sim: Simulator, path: Path) -> None:
    player = light(sim, path)
    for volts in (0.1, 0.3, 1.0):
        worst = max(abs(d) for d in tone_errors(player, volts) if d is not None)
        assert worst < HARMONICS_DB, volts


@pytest.mark.parametrize("volts", [0.65, 0.7, 0.75, 0.8, 0.85, 0.9, 1.1, 1.2])
def test_a_compressors_harmonics_between_the_levels(sim: Simulator, volts: float) -> None:
    """Why light mode solves each sample as closely as normal mode does: with twice the
    tolerance, or without the drift's last passes, these came out up to 4 dB wrong."""
    player = light(sim, starter("mxr-dyna-comp-aion"))
    assert max(abs(d) for d in tone_errors(player, volts) if d is not None) < HARMONICS_DB


@pytest.mark.parametrize("path", STARTERS, ids=lambda p: p.stem)
def test_knob_corners(sim: Simulator, path: Path) -> None:
    player = light(sim, path)
    inputs = {"silence": np.zeros(1000), "a loud note": pluck(LOUD, RATE)} | hard_inputs(RATE)
    worst = 0.0
    for knobs in knob_corners(player.circuit):
        player.turn(knobs)
        assert player.rested, knobs
        hertz, off = response_errors(player)
        worst = max(worst, float(np.abs(off[hertz < TREBLE]).max()))
        for name, x in inputs.items():
            assert np.abs(player.play(x)).max() < LOUDEST, (knobs, name)
    counts = player.engine.counts()
    assert (counts.unsolved, counts.resets, counts.mutes) == (0, 0, 0)
    assert worst < max(RESPONSE_DB, CORNER_MISSES.get(path.stem, 0.0) + 0.1)


# starter → its false tones under a loud high note, dB
FALSE_MISSES = {"fuzz-war-bellum-mk1": -10.5}  # normal mode's are at -34


@pytest.mark.parametrize("path", STARTERS, ids=lambda p: p.stem)
def test_false_tones(sim: Simulator, path: Path) -> None:
    """What light mode is worse at: harmonics past 24 kHz fold back as tones that aren't in the
    note. 1340 Hz at 1 V, about the highest fret of the high E picked as hard as can be; ngspice
    has none of them (75 dB down, what its steps leave). Normal mode's are about 11 dB lower."""
    false = false_tones(light(sim, path))
    if (miss := FALSE_MISSES.get(path.stem)) is None:
        assert false < FALSE_TONES_DB
    else:
        assert false == pytest.approx(miss, abs=1.0)


@pytest.mark.parametrize("path", STARTERS, ids=lambda p: p.stem)
def test_low_latency_has_no_more_false_tones(sim: Simulator, path: Path) -> None:
    """Than normal mode, pedal by pedal (D-1044): any to speak of within a decibel."""
    usual, prompt = (
        false_tones(Player(sim, load_circuit(path), rate=RATE, oversampling=mode))
        for mode in (0, LOW_LATENCY)
    )
    assert prompt < max(usual + 1.0, -50.0)


def false_tones(player: Player, hertz: int = 1340) -> float:
    """How loud everything between a tone's harmonics is, dB under them."""
    size, step = RATE // 20, hertz // 20  # samples looked at, and lines from harmonic to harmonic
    t = np.arange(3 * size) / RATE
    wave = player.play(LOUD * np.sin(2 * np.pi * hertz * t))[-size:]
    power = np.abs(np.fft.rfft((wave - wave.mean()) * blackman_harris(size))) ** 2
    heard = power[: 20000 // 20 + 1]
    line = np.arange(len(heard))
    near = np.abs(line - step * np.round(line / step)) <= 4  # the window's own width
    between = heard[~near & (line > 4)].sum()
    return float(10 * np.log10(between / heard[near & (line > 4)].sum()))


def blackman_harris(size: int) -> Samples:
    turn = 2 * np.pi * np.arange(size) / size
    weights = (0.35875, -0.48829, 0.14128, -0.01168)
    return np.asarray(sum(w * np.cos(k * turn) for k, w in enumerate(weights)))


@pytest.mark.parametrize("name", ["boss-bd2", "boss-bd2-aion"])
def test_the_bd2s_dont_blow_up(sim: Simulator, name: str) -> None:
    """A sample at 48 kHz may take twice the steps one at 96 may: without that, hard inputs a
    player can give muted the Black Eye, and a BD-2 at 10 kHz."""
    player = light(sim, starter(name))
    t = np.arange(RATE // 16) / RATE
    for knobs in knob_corners(player.circuit):
        player.turn(knobs)
        for hertz in (300, 1000, 6000, 10000):
            out = player.play(HARD * np.sin(2 * np.pi * hertz * t))
            assert np.abs(out).max() < 3.7, (knobs, hertz)
    counts = player.engine.counts()
    assert (counts.unsolved, counts.resets, counts.mutes) == (0, 0, 0)


@pytest.mark.timing
@pytest.mark.parametrize("name", ["boss-bd2-aion", "black-eye", "archibald2022", "ts808"])
def test_it_costs_less_than_normal_mode(sim: Simulator, name: str) -> None:
    """All its knobs up: usually about 0.6 of normal mode's cost, 0.7 in the busiest block."""
    costs = []
    for mode in (0, LIGHT):
        player = Player(sim, load_circuit(starter(name)), rate=RATE, oversampling=mode)
        player.turn(dict.fromkeys(knob_corners(player.circuit)[0], 1.0))
        costs.append(cost(player))
    normal, cheap = costs
    assert cheap.usual < 0.7 * normal.usual
    assert cheap.busiest < 0.9 * normal.busiest
