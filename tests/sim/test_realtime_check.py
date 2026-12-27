"""`solum live` on real circuits (D-1006): its marks and the starters' are in tests/acceptance."""

import json
from pathlib import Path

import pytest

from solum import cli
from solum.circuit.io import circuit_to_dict
from solum.models import load_models
from solum.realtime.check import LOUD, Player, tone_errors
from solum.sim.native import NativeNgspice
from solum.simulate import Simulator
from tests.conftest import CircuitBuilder

LIBRARY = Path(__file__).parents[2] / "library"
STARTERS = LIBRARY / "starters"


def test_a_circuit_it_plays(capsys: pytest.CaptureFixture[str]) -> None:
    assert cli.main(["live", "--json", str(STARTERS / "dallas-rangemaster.json")]) == 0
    said = json.loads(capsys.readouterr().out)
    assert said["playable"] and said["rested"] and said["troubles"] == []
    assert said["response_db"] < 0.5 and said["harmonics_db"] < 1
    assert said["settings"] == 3
    assert 0 < said["drawn"]["usual"] <= said["drawn"]["busiest"] <= said["dearest"]["busiest"]


def test_a_silent_circuit_has_no_harmonics_to_compare(engine: NativeNgspice) -> None:
    """A hundredth of a microvolt comes out of both, its harmonics decibels apart: no sound, not
    a wrong one."""
    b = CircuitBuilder("silent").part("IN", "guitar", "in").part("OUT", "amp", "out", value="1M")
    b.part("R1", "resistor", "in", "a", value="1M").part("R2", "resistor", "a", "out", value="1M")
    b.part("D1", "diode", "a", "0", model="1N4148").part("R3", "resistor", "out", "0", value="10m")
    sim = Simulator(engine, load_models([LIBRARY / "models"]))
    assert tone_errors(Player(sim, b.build()), LOUD) == [None] * 5


def test_one_it_doesnt(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    b = CircuitBuilder("breaks down").rail("V+", 110.0).part("IN", "guitar", "in")
    b.part("R1", "resistor", "V+", "d", value="1k").part("R2", "resistor", "in", "0", value="1M")
    b.part("D1", "diode", "0", "d", model="1N4148").part("OUT", "amp", "d")
    path = tmp_path / "breaks-down.json"
    path.write_text(json.dumps(circuit_to_dict(b.build())))
    assert cli.main(["live", str(path)]) == 1
    said = "D1 uses 1N4148: a diode that breaks down at 100 V, which the live engine can't play."
    assert said in capsys.readouterr().out
