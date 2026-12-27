"""solum-engine against ngspice on every starter (D-1004). One note at one level here; every
level, the knobs and hard inputs: `tests/acceptance`."""

from pathlib import Path

import numpy as np
import pytest

from solum.circuit.io import load_circuit
from solum.models import load_models
from solum.realtime.check import HARMONICS_DB, RESPONSE_DB, Player, response_errors, tone_errors
from solum.sim.native import NativeNgspice
from solum.simulate import Simulator

REPO = Path(__file__).parents[2]
STARTERS = sorted((REPO / "library" / "starters").glob("*.json"))


@pytest.fixture(scope="module")
def sim(engine: NativeNgspice) -> Simulator:
    return Simulator(engine, load_models([REPO / "library" / "models"]))


@pytest.mark.parametrize("path", STARTERS, ids=lambda p: p.stem)
def test_starters_play_as_ngspice_has_them(sim: Simulator, path: Path) -> None:
    player = Player(sim, load_circuit(path))
    assert player.rested
    _, response = response_errors(player)
    assert np.abs(response).max() < RESPONSE_DB
    harmonics = [d for d in tone_errors(player, 0.3) if d is not None]
    assert max(abs(d) for d in harmonics) < HARMONICS_DB
    counts = player.engine.counts()
    assert (counts.retried, counts.unsolved, counts.resets) == (0, 0, 0)
