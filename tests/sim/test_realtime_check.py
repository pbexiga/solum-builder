"""`solum live` on real circuits (D-1006): its marks and the starters' are in tests/acceptance."""

import io
import json
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

from solum import cli
from solum.circuit.io import circuit_to_dict, load_circuit
from solum.guides import pickup_guide
from solum.models import load_models
from solum.realtime.bypass import flatter, two_way_footswitches
from solum.realtime.check import (
    LOUD,
    LiveCheck,
    Player,
    Trouble,
    check_live,
    in_cpu_saver,
    tone_errors,
)
from solum.realtime.native import RealtimeEngine, load_library
from solum.realtime.pedal import (
    buffered,
    compile_pedal,
    player_file,
    player_guitar,
    reacts_to_pickup,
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
    file = player_file(compile_pedal(sim, buffered(circuit)), "1.1", None, False)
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
    ours, theirs = (
        player_file(compile_pedal(sim, buffered(c.build())), "1.1", None, False) for c in (b, plain)
    )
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


def test_the_bypass_in_the_file(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    """The one called that, or what's said on the line; nobody's there to ask."""
    monkeypatch.setattr("sys.stdin", io.StringIO())
    b = CircuitBuilder("two").part("IN", "guitar", "in").part("OUT", "amp", "out", value="1M")
    b.part("R1", "resistor", "in", "wet", value="1k").part("R2", "resistor", "wet", "0", value="1k")
    foot = {"SW1": (("out", "a", "in"), "Bypass"), "SW2": (("a", "wet", "in"), "Boost")}
    for ref, (nets, label) in foot.items():
        for pole, its in {"a": nets, "b": (None, None, None)}.items():
            b.part(f"{ref}{pole.upper()}", "switch", *its, kind="footswitch-dpdt", pole=pole,
                   label=label)  # fmt: skip
    circuit, path = tmp_path / "two.json", tmp_path / "two.solum"
    circuit.write_text(json.dumps(circuit_to_dict(b.build())))
    for said, bypass in (
        ([], {"switch": "SW1", "position": 1}),
        (["--bypass", "SW2"], {"switch": "SW2", "position": 1}),
        (["--bypass", "none"], None),
    ):
        assert cli.main(["live", str(circuit), "--player", str(path), *said]) == 0
        assert json.loads(path.read_text())["bypass"] == bypass
    assert cli.main(["live", str(circuit), "--player", str(path), "--bypass", "SW7"]) == 1
    assert "Choose SW1, SW2, none" in capsys.readouterr().err


@pytest.mark.parametrize("mode", [0, 1], ids=["true bypass", "buffered"])
def test_the_built_klons_bypassed_position_is_the_flat_one(
    engine: NativeNgspice, mode: int
) -> None:
    """Even with every knob up, where its buffered bypass lets the effect through (D-1062)."""
    sim = Simulator(engine, load_models([LIBRARY / "models"]))
    klon = load_circuit(STARTERS / "klon-centaur-aion-built.json")
    for ref, turned in {"SW1": {"position": mode}, "VR1": {"rotation": 1.0},
                        "VR2": {"rotation": 1.0}, "VR3": {"rotation": 1.0}}.items():  # fmt: skip
        klon = klon.with_part(ref, **turned)
    assert flatter(sim, buffered(klon))(two_way_footswitches(klon)["SW2"]) == 1


def test_a_pedal_drawn_switched_off_plays(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Its battery's switch is on in the file, for good (D-1039)."""
    b = CircuitBuilder("boost").part("IN", "guitar", "in").part("OUT", "amp", "out", value="1M")
    b.part("BAT1", "battery", "V+", "minus").part("Q1", "bjt", "c", "b", "e", model="2N3904")
    b.part("SW1", "switch", "minus", "0", None, kind="spdt", label="Power", position=1)
    for ref, a, z, ohms in (("R1", "V+", "b", "430k"), ("R2", "b", "0", "100k"),
                            ("R3", "V+", "c", "10k"), ("R4", "e", "0", "1k")):  # fmt: skip
        b.part(ref, "resistor", a, z, value=ohms)
    b.part("C1", "capacitor", "in", "b", value="100n").part(
        "C2", "capacitor", "c", "out", value="1u"
    )
    circuit, path = tmp_path / "boost.json", tmp_path / "boost.solum"
    circuit.write_text(json.dumps(circuit_to_dict(b.build())))
    assert cli.main(["live", str(circuit), "--player", str(path), "--bypass", "none"]) == 0
    assert "SW1 (Power) switches the power" in capsys.readouterr().out
    file = json.loads(path.read_text())
    assert file["switches"] == []
    engine = RealtimeEngine(f"{file['elements']}V V_IN {file['input']} 0 0 1\n", [file["output"]],
                            48000, [])  # fmt: skip
    assert engine.rest()
    assert abs(engine.transfer([1000.0])[0]) == pytest.approx(9, rel=0.15)  # about R3 over R4


@pytest.mark.parametrize(
    ("starter", "reacts"),
    [
        ("fuzz-face", True),
        ("dallas-rangemaster", True),
        ("big-muff-pi-v3", False),
        ("ts808", False),
    ],
)
def test_the_file_says_whether_it_reacts_to_a_pickup(
    engine: NativeNgspice, starter: str, reacts: bool
) -> None:
    sim = Simulator(engine, load_models([LIBRARY / "models"]))
    ready = compile_pedal(sim, buffered(load_circuit(STARTERS / f"{starter}.json")))
    assert reacts_to_pickup(sim, ready, pickup_guide(LIBRARY)) is reacts


def attenuator(tmp_path: Path, goes_to: str) -> Path:
    b = CircuitBuilder("a volume").part("IN", "guitar", "in").part("OUT", "amp", "out", value="1M")
    b.part("VR1", "pot", "in", "wiper", "0", value="100k", taper="B", rotation=0.0)
    b.part("R1", "resistor", "wiper", goes_to, value="1k").part(
        "R2", "resistor", "out", "0", value="1M"
    )
    path = tmp_path / f"to-{goes_to}.json"
    path.write_text(json.dumps(circuit_to_dict(b.build())))
    return path


def test_silent_only_when_no_knob_brings_it_back(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    """Drawn with its volume at zero it's written; one wired to nothing isn't, unless told to."""
    path = tmp_path / "a.solum"
    assert cli.main(["live", str(attenuator(tmp_path, "out")), "--player", str(path)]) == 0
    assert path.exists() and "nothing comes out of it" not in capsys.readouterr().out
    path.unlink()
    live = ["live", str(attenuator(tmp_path, "0")), "--player", str(path)]
    assert cli.main(live) == 1 and not path.exists()
    said = capsys.readouterr()
    assert "wherever its knobs and switches are" in said.out and "it wasn't written" in said.err
    monkeypatch.setattr(cli, "_asking", lambda: True)
    monkeypatch.setattr("builtins.input", lambda _: "")
    assert cli.main(live) == 1 and not path.exists()
    monkeypatch.setattr("builtins.input", lambda _: "y")
    assert cli.main(live) == 0 and path.exists()
    path.unlink()
    monkeypatch.setattr(cli, "_asking", lambda: False)
    assert cli.main([*live, "--anyway"]) == 0 and path.exists()


@pytest.mark.parametrize(
    "found",
    [LiveCheck(rested=True, troubles=(Trouble({"VR1": 0.0}, "a 3 kHz sine wave"),)), LiveCheck()],
    ids=["muted at a setting", "no resting voltages"],
)
def test_one_that_goes_wrong_is_only_written_when_told_to(
    found: LiveCheck, tmp_path: Path, capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:  # fmt: skip
    path = tmp_path / "a.solum"
    live = ["live", str(attenuator(tmp_path, "out")), "--player", str(path)]
    monkeypatch.setattr("solum.realtime.check.check_live", lambda *_, **__: found)
    assert cli.main(live) == 1 and not path.exists()
    assert "won't play properly at every setting, so it wasn't written" in capsys.readouterr().err
    monkeypatch.setattr(cli, "_asking", lambda: True)
    monkeypatch.setattr("builtins.input", lambda _: "")
    assert cli.main(live) == 1 and not path.exists()
    monkeypatch.setattr("builtins.input", lambda _: "y")
    assert cli.main(live) == 0 and path.exists()
    path.unlink()
    monkeypatch.setattr(cli, "_asking", lambda: False)
    assert cli.main([*live, "--anyway"]) == 0 and path.exists()


def test_one_that_fails_in_cpu_saver_is_written_for_high_fidelity(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Asked first when someone is there; the file says it."""
    path = tmp_path / "a.solum"
    live = ["live", str(attenuator(tmp_path, "out")), "--player", str(path)]
    assert cli.main(live) == 0 and json.loads(path.read_text())["cpu_saver"] is True
    path.unlink()
    trouble = Trouble({"VR1": 0.0}, "a loud pedal before it")
    found = LiveCheck(rested=True, saver_troubles=(trouble,))
    monkeypatch.setattr("solum.realtime.check.check_live", lambda *_, **__: found)
    assert cli.main(live) == 0 and json.loads(path.read_text())["cpu_saver"] is False
    path.unlink()
    monkeypatch.setattr(cli, "_asking", lambda: True)
    monkeypatch.setattr("builtins.input", lambda _: "")
    assert cli.main(live) == 1 and not path.exists()
    monkeypatch.setattr("builtins.input", lambda _: "y")
    assert cli.main(live) == 0 and json.loads(path.read_text())["cpu_saver"] is False


@pytest.mark.parametrize("starter", ["black-eye", "boss-ds1-aion"])
def test_no_starter_fails_in_cpu_saver(engine: NativeNgspice, starter: str) -> None:
    """These two did on a 5 V square wave, until a hard sample had more steps (D-1042)."""
    sim = Simulator(engine, load_models([LIBRARY / "models"]))
    assert in_cpu_saver(sim, load_circuit(STARTERS / f"{starter}.json")) == ([], [])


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
