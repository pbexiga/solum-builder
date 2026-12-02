"""The settle search on real starters (D-122): the default 2 s limit covers the slowest
starter, the Fuzz War MKI (its reversed stages' bases charge through their coupling caps
for about 1.6 s), and the search for it stays quick (a timing test, `make perf`)."""

import time
from pathlib import Path

import pytest

from solum.circuit.io import load_circuit
from solum.circuit.schema import Circuit
from solum.models import load_models
from solum.sim.native import NativeNgspice
from solum.simulate import MAX_SETTLE_S, Settling, Simulator

pytestmark = pytest.mark.sim
REPO = Path(__file__).resolve().parents[2]


def mk1() -> Circuit:
    return load_circuit(REPO / "library" / "starters" / "fuzz-war-bellum-mk1.json")


def test_the_slowest_starter_resolves_under_the_default_limit(engine: NativeNgspice) -> None:
    sim = Simulator(engine, load_models([REPO / "library" / "models"]))
    found = sim.settling(mk1())
    assert found == Settling(1.6, True) and found.seconds <= MAX_SETTLE_S


@pytest.mark.timing
def test_the_slowest_starters_search_is_quick(engine: NativeNgspice) -> None:
    """Timed 2026-12-02 at 1.8 s; under 4 s on an idle machine."""
    sim = Simulator(engine, load_models([REPO / "library" / "models"]))
    began = time.perf_counter()
    sim.settling(mk1())
    assert time.perf_counter() - began < 4.0
