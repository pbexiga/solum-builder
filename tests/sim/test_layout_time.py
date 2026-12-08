"""The full layout's time estimate against real runs (T1, D-425): a timing test, `make perf`,
on an idle machine (D-405). Two starters, small and large, each choice: the run lands
within its band of what the page said, so "Taking a little longer than expected…" is rare."""

import threading
import time
from dataclasses import replace
from pathlib import Path

import pytest

from solum.circuit.io import load_circuit
from solum.config import load_settings
from solum.guides import footprint_table
from solum.models import load_models
from solum.stripboard import compact_job
from solum.stripboard.board import Layout, StandUp
from solum.stripboard.compact import problem

LIBRARY = Path(__file__).resolve().parents[2] / "library"
MODELS = load_models([LIBRARY / "models"])
TABLE = footprint_table(LIBRARY)
BAND = (0.6, 1.25)  # a run's time over its estimate: under 1.25 the page never says it's late

pytestmark = pytest.mark.sim


@pytest.mark.timing
@pytest.mark.parametrize("stand", ["never", "needed"])
@pytest.mark.parametrize("name", ["fuzz-face", "ts808"])
def test_a_full_layout_takes_about_what_it_said(name: str, stand: StandUp) -> None:
    circuit = load_circuit(LIBRARY / "starters" / f"{name}.json")
    kept = circuit.production_board
    layout = replace((kept.layout() if kept else None) or Layout(0, 0, ()), stand_up=stand)
    said = compact_job.estimate(layout, circuit, MODELS, TABLE).seconds
    began = time.monotonic()
    compact_job.run(problem(layout, circuit, MODELS, TABLE), layout, circuit, 1,
                    load_settings(), lambda *_: None, threading.Event())  # fmt: skip
    took = time.monotonic() - began
    assert BAND[0] <= took / said <= BAND[1], f"took {took:.1f} s, said {said:.1f} s"
