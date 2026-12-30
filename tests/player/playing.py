"""What the player's tests share: a clip, a cab, `solum-player-render` run on them, and a pedal
played in Python."""

import json
import math
import os
import subprocess
from collections.abc import Mapping, Sequence
from pathlib import Path

import numpy as np
import pytest

from solum.audio.render import RATE, full_scale_volts, through_amp, undo_taps
from solum.audio.wav import Audio, read_wav, write_wav
from solum.circuit.io import load_circuit
from solum.guides import pickup_guide
from solum.netlist import input_part
from solum.realtime.bypass import called_bypass
from solum.realtime.check import Player
from solum.realtime.native import Resampler, Samples, load_library
from solum.realtime.pedal import buffered, compile_pedal, player_file, reacts_to_pickup
from solum.simulate import Simulator

ROOT = Path(__file__).parents[2]
RENDER = ROOT / "build" / "player" / "solum-player-render"
CAPTURES = ROOT / "tests" / "fixtures" / "nam"
CLOSE_DB = -80.0  # the difference's loudness under the sound's
PAF = "PAF humbucker"
# pytest's folders have the user's name in them, and a preset leaves such places out
SOMEONE = os.environ | {"USER": "someone"}
INTERFACE = 14.0  # dBu, not the default, so a player that ignored it would fail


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
    return subprocess.run(
        [str(RENDER), *arguments], capture_output=True, text=True, timeout=60, env=SOMEONE
    )


def assert_same(ours: Samples, theirs: Samples) -> None:
    assert len(ours) == len(theirs)
    assert 0.001 < np.abs(theirs).max() < 1  # a sound, and one the player doesn't clip
    off = np.sqrt(np.mean((ours - theirs) ** 2) / np.mean(theirs**2))
    assert 20 * math.log10(max(off, 1e-12)) < CLOSE_DB


def pedal_file(sim: Simulator, name: str, folder: Path) -> Path:
    circuit = load_circuit(ROOT / "library" / "starters" / f"{name}.json")
    ready = compile_pedal(sim, buffered(circuit))
    file = player_file(ready, load_library().version, called_bypass(circuit),
                       reacts_to_pickup(sim, ready, pickup_guide(ROOT / "library")))  # fmt: skip
    path = folder / f"{name}.solum"
    path.write_text(json.dumps(file))
    return path


def through_pedals(
    sim: Simulator, names: Sequence[str], volts: Samples, oversampling: int = 0
) -> Samples:
    """Pedals in a row, in high fidelity: up once, each at twice the rate, down once (D-1046)."""
    filters = Resampler(RATE, oversampling)
    volts = filters.up(volts)
    for name in names:
        circuit = load_circuit(ROOT / "library" / "starters" / f"{name}.json")
        player = Player(sim, buffered(circuit), rate=2 * RATE)
        resting = player.play(np.zeros(512))[-1]
        volts = player.play(volts) - resting
    return filters.down(volts)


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
    player = Player(sim, buffered(circuit), rate=RATE, oversampling=oversampling)
    if turned or positions:
        player.turn(turned, positions)
    resting = player.play(np.zeros(256))[-1]
    return player.play(volts) - resting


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


def refused(folder: Path, *options: str) -> str:
    source = folder / "in.wav"
    source.write_bytes(write_wav(Audio(RATE, clip())))
    done = run(str(source), str(folder / "out.wav"), *options)
    assert done.returncode == 1
    return done.stderr
