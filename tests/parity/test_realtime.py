"""solum-engine against ngspice on every starter it plays, and the ones it refuses (D-531). One
note at one level here; every level, the knobs and hard inputs: `tests/acceptance`."""

from pathlib import Path

import numpy as np
import pytest

from solum.circuit.io import load_circuit
from solum.models import load_models
from solum.realtime.check import Player, response_errors, tone_errors
from solum.realtime.compile import NotPlayable
from solum.sim.native import NativeNgspice
from solum.simulate import Simulator

REPO = Path(__file__).parents[2]
RESPONSE_DB, HARMONICS_DB = 0.5, 1.0  # the marks (D-531)
REFUSED = {
    "archibald2022": {"IC2": "a charge pump", "IC3": "a voltage regulator"},
    "black-eye": {"U1": "a 555 timer", "Q2": "a MOSFET"},
    "king-nothing": {"U101": "a 555 timer", "Q102": "a MOSFET"},
    "klon-centaur": {"U3": "a charge pump"},
    "klon-centaur-aion": {"IC3": "a charge pump"},
    "klon-centaur-aion-built": {"IC3": "a charge pump"},
    "mxr-dyna-comp": {"U1": "an OTA"},
    "mxr-dyna-comp-aion": {"IC1A": "an OTA", "IC1B": "an OTA"},
}
STARTERS = sorted((REPO / "library" / "starters").glob("*.json"))
PLAYED = [p for p in STARTERS if p.stem not in REFUSED]


@pytest.fixture(scope="module")
def sim(engine: NativeNgspice) -> Simulator:
    return Simulator(engine, load_models([REPO / "library" / "models"]))


@pytest.mark.parametrize("path", PLAYED, ids=lambda p: p.stem)
def test_starters_play_as_ngspice_has_them(sim: Simulator, path: Path) -> None:
    player = Player(sim, load_circuit(path))
    assert player.rested
    _, response = response_errors(player)
    assert np.abs(response).max() < RESPONSE_DB
    harmonics = [d for d in tone_errors(player, 0.3) if d is not None]
    assert max(abs(d) for d in harmonics) < HARMONICS_DB
    counts = player.engine.counts()
    assert (counts.unsettled, counts.resets) == (0, 0)


@pytest.mark.parametrize("name", REFUSED)
def test_starters_it_cant_play_name_the_part(sim: Simulator, name: str) -> None:
    with pytest.raises(NotPlayable) as refused:
        Player(sim, load_circuit(REPO / "library" / "starters" / f"{name}.json"))
    said = {r.ref: r.text for r in refused.value.reasons}
    assert said == {
        ref: f"{ref} is {what}, which the live engine can't play yet."
        for ref, what in REFUSED[name].items()
    }
