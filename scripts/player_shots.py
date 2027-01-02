"""solum-player's guide's pictures (docs/player-guide/img/), taken of the real window by
`solum-player-look`, with no screen and no sound card: a made-up card plays a made-up chord.

Usage (from the repo's top folder, after `make player`, in the dev container):

    make run CMD="python scripts/player_shots.py"          # every picture
    make run CMD="python scripts/player_shots.py tuner"    # only the ones named

Run it again whenever the window changes, with nothing else running (a busy computer shows in
the load), and look at what changed before committing. The
amp is a test capture with made-up weights and the cab is made up too: only their names show.
"""

import json
import shutil
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image

from solum.audio.render import RATE
from solum.audio.wav import Audio, write_wav
from tests.player.playing import CAPTURES, ROOT, cab

LOOK = ROOT / "build" / "player" / "solum-player-look"
PEDALS = ROOT / "build" / "player" / "pedals"
OUT = ROOT / "docs" / "player-guide" / "img"
WIDE, HIGH = 1280, 780
WIDEST = 1600  # of a picture as it's kept; the window is taken at twice its size
AMP, CAB = "Plexi crunch.nam", "4x12 V30.wav"
NAME = "Rat into the Plexi"

LISTED = ("fuzz-face", "klon-centaur", "ts808", "proco-rat", "big-muff-pi-v3", "boss-bd2",
          "dallas-rangemaster")  # fmt: skip

Box = tuple[int, int, int, int]  # left, top, right, bottom, in the window


@dataclass(frozen=True)
class Shot:
    rig: str
    does: tuple[str, ...] = ()  # solum-player-look's options, in order
    box: Box = (0, 0, WIDE, HIGH)
    saved: bool = True  # as a preset with a name


# Parts of the window
CHAIN: Box = (0, 55, WIDE, 172)
PANEL: Box = (20, 176, 744, 548)
VIEWS: Box = (744, 176, 1262, 548)
BOXES: Box = (20, 552, 1262, 736)
LIBRARY: Box = (180, 84, 1100, 698)

SHOTS = {
    "window": Shot("full", ("--press=ProCo Rat",)),
    "first-start": Shot("empty", ("--first",), (740, 0, 1262, 646)),
    "empty": Shot("empty", saved=False),
    "sound-card": Shot("full", ("--press=Sound card",), (740, 0, 1262, 592)),
    "chain": Shot("full", ("--press=ProCo Rat",), CHAIN),
    "add": Shot("full", ("--press=Add a block",), (740, 55, WIDE, 474)),
    "choose": Shot(
        "full",
        ("--press=Add a block", "--press=Pedal", "--press=Ibanez TS808 Tube Screamer"),
        LIBRARY,
    ),
    "pedal": Shot("switches", ("--press=King Nothing",), PANEL),
    "guitar-buffered": Shot("fuzz", ("--press=Guitar",), PANEL),
    "guitar": Shot(
        "fuzz", ("--press=Guitar", "--press=PAF humbucker", "--turn=Guitar volume:.7"), PANEL
    ),
    "amp-cab": Shot("full", ("--turn=Low cut:90", "--turn=High cut:7000"), BOXES),
    "gate": Shot("full", ("--press=Noise gate",), PANEL),
    "delay": Shot("full", ("--press=Delay",), PANEL),
    "reverb": Shot("full", ("--press=Reverb",), PANEL),
    "eq": Shot(
        "eq",
        ("--press=EQ", "--press=Expand", "--figure=Low dB:-3", "--figure=Mid dB:4",
         "--figure=High cut Hz:8k"),
        (20, 176, 1262, 548),
    ),
    "about": Shot("full", ("--press=Advanced", "--press=About")),
    "presets": Shot("full", (f"--press={NAME}",), (250, 0, 660, 200)),
    "library": Shot("full", ("--key=L", "--press=Pedals", "--press=ProCo Rat"), LIBRARY),
    "missing": Shot("lost", box=(20, 552, 618, 736), saved=False),
    "views": Shot("full", ("--press=ProCo Rat",), VIEWS),
    "tuner": Shot("full", ("--press=Tuner",), (690, 0, 1172, 368)),
    "global-eq": Shot("full", ("--press=Global EQ",), (505, 0, 1265, 486)),
    "bottom": Shot("full", box=(0, 744, WIDE, HIGH)),
    "delay-parts": Shot("full", ("--click=500,757", "--press=Details"), (455, 468, 1050, HIGH)),
    "advanced": Shot("full", ("--press=Advanced",), (360, 0, 1265, 745)),
    "backline": Shot("full", ("--theme=Backline", "--press=ProCo Rat")),
    "river": Shot("full", ("--theme=River", "--press=ProCo Rat")),
}  # fmt: skip


def pedal(name: str, **more: Any) -> dict[str, Any]:
    return {"kind": "pedal", "file": str(PEDALS / f"{name}.solum"), **more}


def rigs(folder: Path) -> dict[str, dict[str, Any]]:
    amp = {"kind": "amp", "file": str(folder / AMP)}
    speaker = {"kind": "cab", "file": str(folder / CAB)}
    fuzz, drive, rat = pedal("fuzz-face"), pedal("klon-centaur"), pedal("proco-rat")
    gate, eq, delay, reverb = ({"kind": k} for k in ("gate", "eq", "delay", "reverb"))
    away = {"kind": "amp", "file": "/music/captures/Small tweed.nam"}
    chains = {
        "full": [drive, rat, gate, amp, delay, reverb, speaker],
        "eq": [drive, rat, amp, eq, speaker],
        "fuzz": [fuzz, drive, amp, speaker],
        "switches": [pedal("king-nothing"), amp, speaker],
        "empty": [],
        "lost": [drive, away, speaker],
    }
    return {name: {"blocks": blocks, "volume": -12} for name, blocks in chains.items()}


def chord() -> bytes:
    """Four seconds of a held chord, for the scope, the spectrum and the meters."""
    t = np.arange(4 * RATE) / RATE
    x = sum(
        np.sin(2 * np.pi * f * k * t) / k**2
        for f in (110.0, 164.8, 220.0, 277.2)
        for k in range(1, 6)
    )
    return write_wav(Audio(RATE, 0.3 * np.asarray(x) / np.abs(x).max()))


def string() -> bytes:
    """An A string a little flat, for the tuner."""
    t = np.arange(4 * RATE) / RATE
    x = sum(np.sin(2 * np.pi * 109.6 * k * t) / k for k in range(1, 8))
    return write_wav(Audio(RATE, 0.2 * np.asarray(x)))


def take(name: str, shot: Shot, folder: Path) -> None:
    home = folder / name  # its own library and settings
    for shelf, files in {
        "Pedals": [PEDALS / f"{p}.solum" for p in LISTED],
        "Amps": [folder / AMP],
        "Cabs": [folder / CAB],
    }.items():  # fmt: skip
        (home / "Solum Player" / shelf).mkdir(parents=True)
        for file in files:
            shutil.copy(file, home / "Solum Player" / shelf)
    picture = folder / f"{name}.png"
    first = "--first" in shot.does
    named = ("--press=Save", f"--type=Name:{NAME}", "--press=Save")
    save = () if first or not shot.saved else named
    play = f"--guitar={folder / ('string.wav' if name == 'tuner' else 'chord.wav')}"
    done = subprocess.run(
        [str(LOOK), str(folder / f"{shot.rig}.json"), str(picture), f"--size={WIDE}x{HIGH}",
         "--sharp", "--card", "--any-priority", f"--home={home}", play, *save,
         "--use-card=One card:128", *shot.does, "--play=1.5"],
        capture_output=True, text=True, timeout=120,
    )  # fmt: skip
    if done.returncode != 0:
        raise RuntimeError(f"{name}: {done.stderr[-400:]}")
    if "too much for this computer" in done.stdout:
        raise RuntimeError(
            f"{name}: the computer was busy, so the player muted itself. Run it again."
        )
    whole = Image.open(picture).convert("RGB")
    left, top, right, bottom = (2 * edge for edge in shot.box)
    part = whole.crop((left, top, right, bottom))
    part.thumbnail((WIDEST, 2 * HIGH), Image.Resampling.LANCZOS)
    OUT.mkdir(parents=True, exist_ok=True)
    part.quantize(256, dither=Image.Dither.NONE).save(OUT / f"{name}.png", optimize=True)


def main(names: list[str]) -> None:
    unknown = [n for n in names if n not in SHOTS]
    if unknown:
        sys.exit(f"No picture called {', '.join(unknown)}. There are: {', '.join(SHOTS)}")
    with tempfile.TemporaryDirectory(prefix="player-shots-") as made:
        folder = Path(made)
        shutil.copy(CAPTURES / "standard-random.nam", folder / AMP)
        (folder / CAB).write_bytes(cab(RATE))
        (folder / "chord.wav").write_bytes(chord())
        (folder / "string.wav").write_bytes(string())
        for name, rig in rigs(folder).items():
            (folder / f"{name}.json").write_text(json.dumps(rig))
        with ThreadPoolExecutor(3) as pool:  # more at once and the sound breaks up in them
            taken = {n: pool.submit(take, n, SHOTS[n], folder) for n in names or SHOTS}
            for name, done in taken.items():
                done.result()
                print(name)


if __name__ == "__main__":
    main(sys.argv[1:])
