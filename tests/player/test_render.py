"""solum-player's chain against Solum Builder's own (D-1019): the same pedal, clip, capture and
cab through `solum-player-render` and through solum-engine and `solum.audio.render` in Python.
Run by `make player-test`, after `make player`; never in `make check`."""

import itertools
import json
import math
import subprocess
from collections.abc import Mapping
from pathlib import Path
from typing import Any

import numpy as np
import pytest

from solum.audio.ir import load_ir
from solum.audio.nam import load_nam
from solum.audio.render import RATE, full_scale_volts, through_amp, undo_taps
from solum.audio.wav import Audio, read_wav, write_wav
from solum.circuit.io import load_circuit
from solum.guides import pickup_guide
from solum.models import load_models
from solum.netlist import input_part
from solum.realtime.check import Player
from solum.realtime.native import LIGHT, Samples, load_library
from solum.realtime.pedal import buffered, compile_pedal, player_file
from solum.sim.native import NativeNgspice, native_engine
from solum.simulate import Simulator

ROOT = Path(__file__).parents[2]
RENDER = ROOT / "build" / "player" / "solum-player-render"
CAPTURES = ROOT / "tests" / "fixtures" / "nam"
CLOSE_DB = -80.0  # the difference's loudness under the sound's
PAF = "PAF humbucker"
INTERFACE = 14.0  # dBu, not the default, so a player that ignored it would fail


@pytest.fixture(scope="module")
def sim() -> Simulator:
    engine: NativeNgspice = native_engine()
    return Simulator(engine, load_models([ROOT / "library" / "models"]))


def clip() -> Samples:
    """Half a second of a plucked chord as an interface gives it, about 0.5 V at its peak."""
    t = np.arange(RATE // 2) / RATE
    k = np.arange(1, 20)[:, None]
    x = sum(
        (np.sin(2 * np.pi * f * k * t) / k * np.exp(-t * (3 + k))).sum(axis=0)
        for f in (110.0, 164.8, 220.0)
    )
    quiet = np.zeros(1000)  # the pickup's filter starts from silence in both
    x = np.concatenate([quiet, np.asarray(x)])
    return np.asarray(0.5 / full_scale_volts(INTERFACE) * x / np.abs(x).max())


def cab(rate: int) -> bytes:
    """A made-up cab: a few resonances dying away, in a tenth of a second."""
    t = np.arange(rate // 10) / rate
    parts = ((90, 60, 0.5), (400, 150, 1.0), (2500, 700, 1.5), (4000, 900, -0.8))
    h = sum(a * np.exp(-t * d) * np.sin(2 * np.pi * f * t) for f, d, a in parts)
    return write_wav(Audio(rate, np.asarray(h)))


def played(folder: Path, x: Samples, *options: str) -> Samples:
    source, out = folder / "in.wav", folder / "out.wav"
    source.write_bytes(write_wav(Audio(RATE, x)))
    done = run(str(source), str(out), f"--interface={INTERFACE}", *options)
    assert done.returncode == 0, done.stderr
    audio = read_wav(out.read_bytes())
    assert audio.rate == RATE
    return audio.samples


def run(*arguments: str) -> "subprocess.CompletedProcess[str]":
    if not RENDER.exists():
        pytest.fail("Build the player first: make player")
    return subprocess.run([str(RENDER), *arguments], capture_output=True, text=True, timeout=60)


def assert_same(ours: Samples, theirs: Samples) -> None:
    assert len(ours) == len(theirs)
    assert 0.001 < np.abs(theirs).max() < 1  # a sound, and one the player doesn't clip
    off = np.sqrt(np.mean((ours - theirs) ** 2) / np.mean(theirs**2))
    assert 20 * math.log10(max(off, 1e-12)) < CLOSE_DB


def pedal_file(sim: Simulator, name: str, folder: Path) -> Path:
    circuit = load_circuit(ROOT / "library" / "starters" / f"{name}.json")
    file = player_file(compile_pedal(sim, buffered(circuit)), load_library().version)
    path = folder / f"{name}.solum"
    path.write_text(json.dumps(file))
    return path


def through_pedal(
    sim: Simulator,
    name: str,
    volts: Samples,
    oversampling: int = 0,
    positions: Mapping[str, int] | None = None,
    **turned: float,
) -> Samples:
    """The pedal's output as a render hears it, less its volts at rest."""
    circuit = load_circuit(ROOT / "library" / "starters" / f"{name}.json")
    player = Player(sim, circuit, rate=RATE, oversampling=oversampling)
    if turned or positions:
        player.turn(turned, positions)
    resting = player.play(np.zeros(256))[-1]
    return player.play(volts) - resting


@pytest.mark.parametrize("name", ["ts808", "mxr-dyna-comp", "boss-bd2"])
def test_the_whole_chain(sim: Simulator, name: str, tmp_path: Path) -> None:
    x = clip()
    capture, wav = CAPTURES / "standard-random.nam", tmp_path / "cab.wav"
    wav.write_bytes(cab(RATE))
    ours = played(
        tmp_path, x, f"--pedal={pedal_file(sim, name, tmp_path)}", f"--amp={capture}",
        f"--cab={wav}", "--input=-6",
    )  # fmt: skip
    volts = through_pedal(sim, name, x * full_scale_volts(INTERFACE))
    theirs = through_amp(volts, load_nam(capture.read_bytes()), load_ir(cab(RATE), RATE), -6.0)[0]
    assert_same(ours, theirs)


def test_light_mode(sim: Simulator, tmp_path: Path) -> None:
    """The engine's own (D-1023), its warp filter's too; and not what normal mode plays."""
    x = clip()
    pedal = f"--pedal={pedal_file(sim, 'boss-ds1', tmp_path)}"
    volts = through_pedal(sim, "boss-ds1", x * full_scale_volts(INTERFACE), LIGHT)
    theirs = through_amp(volts, None, None)[0]
    assert_same(played(tmp_path, x, pedal, "--light"), theirs)
    assert np.abs(played(tmp_path, x, pedal) - theirs).max() > 0.01 * np.abs(theirs).max()


def through_paf(sim: Simulator, name: str, x: Samples, pot: str, volume: float) -> Samples:
    """Python's: the real guitar's colour out, its volume up, then a PAF into the pedal.
    What `undo_taps` does to the sound is `test_audio_render.py`'s."""
    paf = next(p for p in pickup_guide(ROOT / "library").pickups if p.name == PAF)
    circuit = load_circuit(ROOT / "library" / "starters" / f"{name}.json").with_part(
        "IN", source="pickup", pickup={"r": paf.r, "l": paf.l, "c": paf.c}, volume=pot, cable=3.0,
        rotation=1.0,
    )  # fmt: skip
    guitar = input_part(circuit)
    assert guitar is not None
    volts = np.convolve(x * full_scale_volts(INTERFACE), undo_taps(sim, guitar))[: len(x)]
    player = Player(sim, circuit.with_part("IN", rotation=volume), rate=RATE)
    resting = player.play(np.zeros(256))[-1]
    return through_amp(player.play(volts) - resting, None, None)[0]


@pytest.mark.parametrize("name", ["fuzz-face", "ts808"])
def test_the_pickup_chosen_is_loaded_by_the_pedal(
    sim: Simulator, name: str, tmp_path: Path
) -> None:
    """Whatever guitar is drawn."""
    x = clip()
    theirs = through_paf(sim, name, x, "500k", 1.0)
    pedal = f"--pedal={pedal_file(sim, name, tmp_path)}"
    assert_same(played(tmp_path, x, pedal, f"--pickup={PAF}"), theirs)
    off = played(tmp_path, x, pedal)
    apart = np.sqrt(np.mean((off - theirs) ** 2) / np.mean(theirs**2))
    assert apart > 0.5 if name == "fuzz-face" else apart < 0.2


@pytest.mark.parametrize("pot", ["250k", "500k", "1M"])
def test_the_guitars_volume_pot(sim: Simulator, pot: str, tmp_path: Path) -> None:
    x = clip()
    pedal = f"--pedal={pedal_file(sim, 'fuzz-face', tmp_path)}"
    ours = played(tmp_path, x, pedal, f"--pickup={PAF}", f"--pot={pot}", "--guitar-volume=80")
    assert_same(ours, through_paf(sim, "fuzz-face", x, pot, 0.8))


def test_the_guitars_volume_turned_while_playing(sim: Simulator, tmp_path: Path) -> None:
    x = np.concatenate([clip(), clip()])
    pedal = f"--pedal={pedal_file(sim, 'fuzz-face', tmp_path)}"
    during = played(tmp_path, x, pedal, f"--pickup={PAF}", "--turn-guitar=0")
    half = len(x) // 2
    assert np.abs(during[:half]).max() > 0.01
    assert np.abs(during[-RATE // 10 :]).max() < 0.01 * np.abs(during[:half]).max()


def test_with_no_pickup_the_guitar_comes_as_after_a_buffer(sim: Simulator, tmp_path: Path) -> None:
    x = clip()
    drawn = load_circuit(ROOT / "library" / "starters" / "fuzz-face.json")
    player = Player(sim, drawn.with_part("IN", source="ideal"), rate=RATE)
    resting = player.play(np.zeros(256))[-1]
    volts = player.play(x * full_scale_volts(INTERFACE)) - resting
    ours = played(tmp_path, x, f"--pedal={pedal_file(sim, 'fuzz-face', tmp_path)}")
    assert_same(ours, through_amp(volts, None, None)[0])


def test_knobs_turned_before_and_while_playing(sim: Simulator, tmp_path: Path) -> None:
    x = np.concatenate([clip(), clip()])
    pedal = f"--pedal={pedal_file(sim, 'ts808', tmp_path)}"
    names = {k["label"]: k["ref"] for k in ts808_knobs()}
    there = {names["Distortion"]: 0.9, names["Tone"]: 0.2}
    volts = through_pedal(sim, "ts808", x * full_scale_volts(INTERFACE), **there)
    theirs = through_amp(volts, None, None)[0]
    before = played(tmp_path, x, pedal, "--set=Distortion:90", "--set=Tone:20")
    assert_same(before, theirs)
    during = played(tmp_path, x, pedal, "--turn=Distortion:90", "--turn=Tone:20")
    settled = len(x) // 2 + RATE // 5
    assert np.abs(during[:settled] - theirs[:settled]).max() > 0.01
    off = during[settled:] - theirs[settled:]
    assert np.abs(off).max() < 0.01 * np.abs(theirs[settled:]).max()


# the starters that draw a switch; the Bluesbreaker's three have 24 combinations
SWITCHED = [
    "archibald2022", "big-muff-aion-halo", "boss-ds1-aion", "king-nothing",
    "klon-centaur-aion-built", "marshall-bluesbreaker-aion", "mxr-dyna-comp-aion",
    "tone-bender-mk2-mode",
]  # fmt: skip


def test_every_starter_with_a_switch_is_tried() -> None:
    files = (ROOT / "library" / "starters").glob("*.json")
    assert sorted(f.stem for f in files if '"type": "switch"' in f.read_text()) == SWITCHED


@pytest.mark.parametrize("name", SWITCHED)
def test_its_switches_in_every_position(sim: Simulator, name: str, tmp_path: Path) -> None:
    """The one element list, its switches put there, against a circuit drawn that way."""
    x = clip()[: RATE // 4]
    path = pedal_file(sim, name, tmp_path)
    switches = json.loads(path.read_text())["switches"]
    assert switches
    starter = load_circuit(ROOT / "library" / "starters" / f"{name}.json")
    drawn = compile_pedal(sim, buffered(starter)).circuit
    heard = set()
    for combination in itertools.product(*(enumerate(s["positions"]) for s in switches)):
        circuit = drawn  # its trimmers where they were solved
        for switch, (position, _) in zip(switches, combination, strict=True):
            circuit = circuit.with_part(switch["ref"], position=position)
        player = Player(sim, circuit, rate=RATE)
        resting = player.play(np.zeros(256))[-1]
        theirs = through_amp(player.play(x * full_scale_volts(INTERFACE)) - resting, None, None)[0]
        put = [f"--set={s['name']}:{p}" for s, (_, p) in zip(switches, combination, strict=True)]
        ours = played(tmp_path, x, f"--pedal={path}", *put)
        assert_same(ours, theirs)
        heard.add(np.round(ours, 4).tobytes())
    assert len(heard) > 1


def test_a_switch_thrown_while_playing(sim: Simulator, tmp_path: Path) -> None:
    x = np.concatenate([clip(), clip()])
    name, there = "boss-ds1-aion", {"SW1": 1}  # LEDs, louder than the diodes it's drawn with
    volts = through_pedal(sim, name, x * full_scale_volts(INTERFACE), positions=there)
    theirs = through_amp(volts, None, None)[0]
    pedal = f"--pedal={pedal_file(sim, name, tmp_path)}"
    during = played(tmp_path, x, pedal, "--turn=Mode:LEDs")
    half, settled = len(x) // 2, len(x) // 2 + 3 * RATE // 10  # a capacitor takes its new charge
    assert np.abs(during[:half] - theirs[:half]).max() > 0.01
    off = during[settled:] - theirs[settled:]
    assert np.abs(off).max() < 0.01 * np.abs(theirs).max()


def ts808_knobs() -> list[dict[str, Any]]:
    circuit = json.loads((ROOT / "library" / "starters" / "ts808.json").read_text())
    return [p for p in circuit["parts"] if p["type"] == "pot"]


def test_a_capture_of_several_sizes_at_its_own_level(tmp_path: Path) -> None:
    doc = json.loads((CAPTURES / "slimmable-random.nam").read_text())
    doc["metadata"]["input_level_dbu"] = 18.3
    doc["config"]["submodels"].sort(key=lambda sub: sub["max_value"])  # as real files have them
    capture = tmp_path / "loud.nam"
    capture.write_text(json.dumps(doc))
    x = clip()
    model = load_nam(capture.read_bytes())
    assert model.input_level_dbu == 18.3
    theirs = through_amp(x * full_scale_volts(INTERFACE), model, None)[0]
    volume = 0.5 / np.abs(theirs).max()
    ours = played(tmp_path, x, f"--amp={capture}", f"--volume={20 * math.log10(volume)}")
    assert_same(ours, theirs * volume)


@pytest.mark.parametrize("rate", [44100, 48000, 96000])
def test_a_cab_at_any_rate(rate: int, tmp_path: Path) -> None:
    x = clip()
    wav = tmp_path / "cab.wav"
    wav.write_bytes(cab(rate))
    volts = x * full_scale_volts(INTERFACE)
    theirs = through_amp(volts, None, load_ir(cab(rate), RATE))[0]
    assert_same(played(tmp_path, x, f"--cab={wav}"), theirs)


def test_switched_off_they_leave_the_sound_alone(tmp_path: Path) -> None:
    x = clip()
    wav = tmp_path / "cab.wav"
    wav.write_bytes(cab(RATE))
    ours = played(tmp_path, x, f"--amp={CAPTURES / 'standard-random.nam'}", f"--cab={wav}",
                  "--amp-off", "--cab-off", "--input=6")  # fmt: skip
    assert_same(ours, through_amp(x * full_scale_volts(INTERFACE), None, None)[0])


@pytest.mark.parametrize("buffer", [1, 37, 480])
def test_any_buffer_size_sounds_the_same(sim: Simulator, buffer: int, tmp_path: Path) -> None:
    x = clip()[: RATE // 5]
    wav = tmp_path / "cab.wav"
    wav.write_bytes(cab(RATE))
    chain = (f"--pedal={pedal_file(sim, 'ts808', tmp_path)}",
             f"--amp={CAPTURES / 'standard-random.nam'}", f"--cab={wav}")  # fmt: skip
    assert_same(played(tmp_path, x, *chain, f"--buffer={buffer}"), played(tmp_path, x, *chain))


def test_never_louder_than_full_scale(tmp_path: Path) -> None:
    out = played(tmp_path, clip(), "--volume=60")
    assert np.abs(out).max() == pytest.approx(1.0)


def refused(folder: Path, *options: str) -> str:
    source = folder / "in.wav"
    source.write_bytes(write_wav(Audio(RATE, clip())))
    done = run(str(source), str(folder / "out.wav"), *options)
    assert done.returncode == 1
    return done.stderr


def test_files_it_cant_play_are_refused_in_plain_english(sim: Simulator, tmp_path: Path) -> None:
    nonsense = tmp_path / "nonsense.nam"
    nonsense.write_text("not json")
    assert "isn't a NAM capture" in refused(tmp_path, f"--amp={nonsense}")
    wav = tmp_path / "in.wav"
    assert "isn't a NAM capture" in refused(tmp_path, f"--amp={wav}")
    slow = json.loads((CAPTURES / "standard-random.nam").read_text()) | {"sample_rate": 44100}
    (tmp_path / "slow.nam").write_text(json.dumps(slow))
    assert "made at 44.1 kHz" in refused(tmp_path, f"--amp={tmp_path / 'slow.nam'}")
    assert "isn't a WAV" in refused(tmp_path, f"--cab={nonsense}")
    room = tmp_path / "room.wav"
    room.write_bytes(write_wav(Audio(RATE, np.ones(3 * RATE))))
    assert "3.0 s long" in refused(tmp_path, f"--cab={room}")
    silent = tmp_path / "silent.wav"
    silent.write_bytes(write_wav(Audio(RATE, np.zeros(100))))
    assert "IR is silent" in refused(tmp_path, f"--cab={silent}")
    assert "isn't a pedal" in refused(tmp_path, f"--pedal={nonsense}")

    pedal = json.loads(pedal_file(sim, "ts808", tmp_path).read_text())
    odd = tmp_path / "odd.solum"
    odd.write_text(json.dumps(pedal | {"knobs": [{"name": "Tone"}]}))
    assert "is damaged" in refused(tmp_path, f"--pedal={odd}")
    odd.write_text(json.dumps(pedal | {"switches": None}))
    assert "is damaged" in refused(tmp_path, f"--pedal={odd}")
    odd.write_text(json.dumps(pedal | {"version": 2}))
    assert "for a newer solum-player" in refused(tmp_path, f"--pedal={odd}")
    odd.write_text(json.dumps(pedal | {"format": "solum-player pedal"}))
    assert "Write it again from its circuit" in refused(tmp_path, f"--pedal={odd}")
    pedal["elements"] += "Z Z1 in 0 1\n"
    odd.write_text(json.dumps(pedal))
    assert "can't play Ibanez TS808" in refused(tmp_path, f"--pedal={odd}")


def test_a_field_it_doesnt_know_is_passed_over(sim: Simulator, tmp_path: Path) -> None:
    """So something can be added to the file without breaking the players there are."""
    x = clip()
    path = pedal_file(sim, "ts808", tmp_path)
    plain = played(tmp_path, x, f"--pedal={path}")
    path.write_text(json.dumps(json.loads(path.read_text()) | {"later": {"a": [1]}}))
    assert np.array_equal(played(tmp_path, x, f"--pedal={path}"), plain)
