"""The detected type (D-530) through real ngspice: each kind of starter, and what can't be told."""

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from solum.api.app import create_app
from solum.circuit.io import load_circuit
from solum.config import load_settings
from solum.models import load_models
from solum.pedal_type import detect_type
from solum.sim.native import NativeNgspice
from solum.simulate import Simulator

pytestmark = pytest.mark.sim
REPO = Path(__file__).resolve().parents[2]


@pytest.fixture(scope="module")
def sim(engine: NativeNgspice) -> Simulator:
    return Simulator(engine, load_models([REPO / "library" / "models"]))


@pytest.mark.parametrize(
    "name",
    ["dallas-rangemaster", "ts808", "boss-bd2", "proco-rat", "boss-ds1", "fuzz-face",
     "big-muff-pi-v3", "mxr-dyna-comp"],
)  # fmt: skip
def test_a_starter_measures_as_its_type(sim: Simulator, name: str) -> None:
    c = load_circuit(REPO / "library" / "starters" / f"{name}.json")
    assert detect_type(sim, c) == c.type[0]


def test_what_cant_be_told_has_no_type(tmp_path: Path) -> None:
    """A half-drawn circuit answers no type, never an error: a save is never held up."""
    env = {"DATA_DIR": str(tmp_path / "d"), "CACHE_DIR": str(tmp_path / "c")}
    app = create_app(load_settings({**env, "LIBRARY_DIR": str(REPO / "library")}))
    with TestClient(app) as client:
        blank = client.get("/api/blank").json()["circuit"]
        for circuit in (blank, {**blank, "parts": []}, {**blank, "parts": blank["parts"][:1]}):
            r = client.post("/api/type", json={"circuit": circuit})
            assert (r.status_code, r.json()) == (200, {"type": None})
