"""*Lay it out for me* keeps high voltage a hole apart (D-450): the boost blocks and the
high-voltage starters (D-457, D-458), laid out with their DC, have no two nets more than
150 V apart on neighbouring strips (no `strips-too-close`, D-449), and their boards check.
`make layout` (D-405)."""

import threading
from pathlib import Path

import pytest

from solum.circuit.io import load_circuit
from solum.config import load_settings
from solum.guides import footprint_table
from solum.models import ModelLibrary
from solum.simulate import Simulator
from solum.stripboard import compact_job
from solum.stripboard.board import Layout
from solum.stripboard.check import check_layout
from solum.stripboard.compact import close, finish, problem

LIBRARY = Path(__file__).resolve().parents[2] / "library"
BLOCKS = ["hv-supply-boost-v1", "hv-supply-boost-wurth-v1", "hv-supply-555-v1"]
CIRCUITS = [f"blocks/{b}" for b in BLOCKS] + ["starters/king-nothing", "starters/black-eye"]

pytestmark = [pytest.mark.acceptance, pytest.mark.layout]


@pytest.mark.parametrize("name", CIRCUITS)
def test_it_lays_out_with_high_voltage_a_hole_apart(
    name: str, models: ModelLibrary, sim: Simulator
) -> None:
    circuit, table = load_circuit(LIBRARY / f"{name}.json"), footprint_table(LIBRARY)
    layout = Layout(0, 0, (), stand_up="needed")
    pb = problem(layout, circuit, models, table, volts=dict(sim.op(circuit).voltages))
    assert pb.apart and close(pb, pb.base, models, table) > 0  # Start a board's has some
    got = compact_job.run(pb, layout, circuit, 1, load_settings(), lambda *_: None,
                          threading.Event())  # fmt: skip
    built = finish(pb, got.best, models, table)
    assert not built.fell_back
    assert close(pb, built.layout, models, table) == 0
    assert check_layout(built.layout, circuit, models, table).ok
