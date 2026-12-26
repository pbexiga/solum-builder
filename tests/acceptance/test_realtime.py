"""solum-engine's full table (D-531): every starter it plays against ngspice at three levels,
and at its knobs' corners with inputs no guitar gives. The known misses are listed with what
they measure, so none grows unseen; one that's gone fails too, to be taken off the list."""

import itertools
from pathlib import Path

import numpy as np
import pytest

from solum.circuit.io import load_circuit
from solum.circuit.schema import Pot
from solum.models import load_models
from solum.realtime.check import RATE, Player, response_errors, tone_errors
from solum.sim.native import NativeNgspice
from solum.simulate import Simulator
from tests.parity.test_realtime import HARMONICS_DB, PLAYED, REPO, RESPONSE_DB
from tests.sim.conftest import engine

__all__ = ["engine"]

LEVELS = (0.1, 0.3, 1.0)
# starter, volts → its worst harmonic, dB: the Rat's second, 60 dB down (its LM308 slewing)
HARMONIC_MISSES = {("proco-rat", 1.0): 1.7}
# starter → its worst small-signal error at a corner, dB: Volume at 0, 80 to 100 dB down
CORNER_MISSES = {"boss-bd2": 0.55, "boss-bd2-aion": 3.27}
# at 5 V and the knobs up the solver runs out of steps and the output blows up (L2 mends it)
BLOW_UPS = {"boss-bd2", "boss-bd2-aion"}
LOUDEST = 14.0  # volts: a 9 V supply and the 5 V input; more can only come from the solver


@pytest.fixture(scope="module")
def sim(engine: NativeNgspice) -> Simulator:
    return Simulator(engine, load_models([REPO / "library" / "models"]))


def hard_inputs() -> list[np.ndarray]:
    t = np.arange(RATE // 16) / RATE
    square, sine = np.sign(np.sin(2 * np.pi * 82 * t)), np.sin(2 * np.pi * 3000 * t)
    return [np.zeros(len(t)), pluck(), 5 * square, 5 * sine]


def pluck() -> np.ndarray:
    """A hard-picked low E, 5 V at its peak: harmonics that die away, the high ones first."""
    t = np.arange(RATE // 8) / RATE
    k = np.arange(1, 25)[:, None]
    x = (np.sin(2 * np.pi * 82.4 * k * t) / k * np.exp(-t * (2 + k))).sum(axis=0)
    return np.asarray(5 * x / np.abs(x).max())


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
    knobs = sorted({p.knob for p in player.circuit.parts if isinstance(p, Pot)})
    turns = (0.0, 0.5, 1.0) if len(knobs) <= 3 else (0.0, 1.0)
    worst, blown = 0.0, []
    for turn in itertools.product(turns, repeat=len(knobs)):
        player.turn(dict(zip(knobs, turn, strict=True)))
        assert player.rested, turn
        worst = max(worst, float(np.abs(response_errors(player)[1]).max()))
        for x in hard_inputs():
            before = player.engine.counts().resets
            out = player.play(x)
            assert np.isfinite(out).all(), turn
            if np.abs(out).max() > LOUDEST or player.engine.counts().resets > before:
                blown.append(turn)
    if (miss := CORNER_MISSES.get(path.stem)) is None:
        assert worst < RESPONSE_DB
    else:
        assert worst == pytest.approx(miss, abs=0.1)
    assert bool(blown) == (path.stem in BLOW_UPS), blown
