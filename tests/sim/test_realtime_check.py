"""`solum live` on real circuits (D-1006): its marks and the starters' are in tests/acceptance."""

import json
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

from solum import cli
from solum.circuit.io import circuit_to_dict, load_circuit
from solum.guides import pickup_guide
from solum.models import load_models
from solum.realtime.check import LOUD, Player, check_live, tone_errors
from solum.realtime.native import RealtimeEngine, load_library
from solum.realtime.pedal import (
    buffered,
    compile_pedal,
    player_file,
    player_guitar,
    with_pickup,
)
from solum.sim.native import NativeNgspice
from solum.simulate import Simulator
from tests.conftest import CircuitBuilder

LIBRARY = Path(__file__).parents[2] / "library"
STARTERS = LIBRARY / "starters"
GUITAR = LIBRARY.parent / "player" / "data" / "guitar.json"


def test_a_circuit_it_plays(capsys: pytest.CaptureFixture[str]) -> None:
    assert cli.main(["live", "--json", str(STARTERS / "dallas-rangemaster.json")]) == 0
    said = json.loads(capsys.readouterr().out)
    assert said["playable"] and said["rested"] and said["troubles"] == []
    assert said["response_db"] < 0.5 and said["harmonics_db"] < 1
    assert said["settings"] == 3
    assert 0 < said["drawn"]["usual"] <= said["drawn"]["busiest"] <= said["dearest"]["busiest"]


def test_the_file_for_the_player(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """It plays as the circuit does, and with every guitar offered (D-1019)."""
    path = tmp_path / "rangemaster.solum"
    starter = STARTERS / "dallas-rangemaster.json"
    assert cli.main(["live", str(starter), "--player", str(path)]) == 0
    said = capsys.readouterr()
    assert "Can it be played live? Yes." in said.out and str(path) in said.err
    file = json.loads(path.read_text())
    assert file["engine"] == load_library().version
    for elements, more in with_every_guitar(file):
        resistors = [r for k in file["knobs"] for r in k["resistors"]] + more
        engine = RealtimeEngine(elements, [file["output"]], 48000, [r["name"] for r in resistors])
        engine.set_knobs([r["ohms"][50] for r in resistors])
        assert engine.rest()


def with_every_guitar(file: dict[str, Any]) -> Iterator[tuple[str, list[dict[str, Any]]]]:
    """The whole element list and the guitar's own resistors, as the player puts them together."""
    guitar = json.loads(GUITAR.read_text())
    yield f"{file['elements']}V V_IN {file['input']} 0 0 1\n", []
    for pickup in guitar["pickups"]:
        lines = pickup["elements"].replace(f" {guitar['node']} ", f" {file['input']} ")
        [pot] = [p for p in guitar["pots"] if p["name"] == pickup["pot"]]
        yield file["elements"] + lines + "\n", pot["resistors"]


def test_the_players_guitars_are_the_guides(engine: NativeNgspice) -> None:
    """player/data/guitar.json: run scripts/player_guitar.py when this fails."""
    sim = Simulator(engine, load_models([LIBRARY / "models"]))
    plain = load_circuit(STARTERS / "fuzz-face.json")
    ours, theirs = json.loads(GUITAR.read_text()), player_guitar(sim, plain, pickup_guide(LIBRARY))
    assert [len(t) for p in ours["pickups"] for t in p["taps"]] == [128] * 3 * 5
    for old, new in zip(ours["pickups"], theirs["pickups"], strict=True):
        for a, b in zip(old.pop("taps"), new.pop("taps"), strict=True):
            assert a == pytest.approx(b, abs=1e-7)
    assert ours == theirs


@pytest.mark.parametrize("starter", ["tone-bender-mk2-mode", "marshall-bluesbreaker-aion"])
def test_a_pickup_put_in_by_the_player_is_one_drawn(engine: NativeNgspice, starter: str) -> None:
    """The same element list, but for rounding in what the operating point gives."""
    sim = Simulator(engine, load_models([LIBRARY / "models"]))
    circuit = load_circuit(STARTERS / f"{starter}.json")
    file = player_file(compile_pedal(sim, buffered(circuit)), "1.1")
    _, *made = with_every_guitar(file)
    for (elements, _), pickup in zip(made, pickup_guide(LIBRARY).pickups, strict=True):
        theirs = compile_pedal(sim, with_pickup(circuit, pickup)).elements.text
        ours = sorted(line.split() for line in elements.splitlines())
        for a, b in zip(ours, sorted(line.split() for line in theirs.splitlines()), strict=True):
            assert a[:4] == b[:4]
            assert [number(w) for w in a[4:]] == pytest.approx([number(w) for w in b[4:]], rel=1e-6)


def number(word: str) -> float:
    try:
        return float(word)
    except ValueError:  # a node, or `bjt`
        return float(sum(word.encode()))


def test_the_guitar_drawn_is_ignored(engine: NativeNgspice) -> None:
    """Its pickup, its pot and where that's turned: the player has its own (D-1019)."""
    b = CircuitBuilder("own").part("OUT", "amp", "in", value="1M")
    coil = {"r": "10k", "l": "4", "c": "100p"}
    b.part("IN", "guitar", "in", source="pickup", pickup=coil, volume="300k", rotation=0.2)
    sim = Simulator(engine, load_models([]))
    plain = CircuitBuilder("own").part("OUT", "amp", "in", value="1M").part("IN", "guitar", "in")
    ours, theirs = (player_file(compile_pedal(sim, buffered(c.build())), "1.1") for c in (b, plain))
    assert ours == theirs


def test_its_switches_are_tried_in_every_position(engine: NativeNgspice) -> None:
    """Three resistors a selector picks: the check is right in each, and says how many."""
    b = CircuitBuilder("picks").part("IN", "guitar", "in").part("OUT", "amp", "out", value="1M")
    b.part("R1", "resistor", "in", "out", value="10k").part("SW1", "switch", "out", "a", "b", "c",
                                                            kind="rotary-1p3t")  # fmt: skip
    for ref, lug, ohms in (("R2", "a", "10k"), ("R3", "b", "1k"), ("R4", "c", "100")):
        b.part(ref, "resistor", lug, "0", value=ohms)
    sim = Simulator(engine, load_models([]))
    found = check_live(sim, b.build())
    assert (found.positions, found.settings, found.troubles) == (2, 1, ())
    assert found.response_db < 0.01
    player = Player(sim, b.build())
    for position, gain in enumerate((0.5, 1 / 11, 1 / 101)):
        player.turn({}, {"SW1": position})
        assert abs(player.engine.transfer([1000.0])[0]) == pytest.approx(gain, rel=0.01)


def test_no_file_where_it_cant_be_written(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    path = tmp_path / "nowhere" / "pedal.solum"
    starter = STARTERS / "dallas-rangemaster.json"
    assert cli.main(["live", str(starter), "--player", str(path)]) == 1
    assert "Couldn't write" in capsys.readouterr().err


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
    pedal = tmp_path / "breaks-down.solum"
    assert cli.main(["live", str(path), "--player", str(pedal)]) == 1
    assert not pedal.exists()
    said = "D1 uses 1N4148: a diode that breaks down at 100 V, which the live engine can't play."
    assert said in capsys.readouterr().out
