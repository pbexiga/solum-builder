"""The tuner (D-1055): what it hears of made-up strings, through solum-player-render, and its
window."""

import math
from pathlib import Path
from typing import Any

import numpy as np
import pytest

from solum.audio.render import RATE
from solum.audio.wav import Audio, write_wav
from solum.realtime.native import Samples
from tests.player.playing import run
from tests.player.test_window import look_at

Json = dict[str, Any]
OPEN = "--press=Tuner"
STRINGS = {  # at A = 440
    "B0": 30.868, "F♯1": 46.249, "E2": 82.407, "A2": 110.0, "D3": 146.832, "G3": 195.998,
    "B3": 246.942, "E4": 329.628, "E6": 1318.510,
}  # fmt: skip


def string(hertz: float, first: float = 1.0, stiff: float = 0.0, peak: float = 0.08) -> Samples:
    """Two seconds of a plucked string after a moment of silence. `first`: how strong its lowest
    partial is; `stiff`: how far the others are sharp of their places, as a real string's are."""
    t = np.arange(2 * RATE) / RATE
    x = np.zeros_like(t)
    for k in range(1, 30):
        partial = hertz * k * math.sqrt((1 + stiff * k * k) / (1 + stiff))
        if partial < 12000:
            size = math.sin(math.pi * k * 0.13) / k * (first if k == 1 else 1)
            x += size * np.sin(2 * np.pi * partial * t + k) * np.exp(-t * (0.5 + 0.25 * k))
    return np.concatenate([np.zeros(RATE // 5), peak * x / np.abs(x).max()])


def heard(folder: Path, x: Samples, a: float = 440) -> list[tuple[float, str, float, str]]:
    """Fifteen times a second: the seconds, the note shown, its cents and its words."""
    source = folder / "string.wav"
    source.write_bytes(write_wav(Audio(RATE, x)))
    done = run(str(source), "none", f"--tune={a}")
    assert done.returncode == 0, done.stderr
    rows = [line.split("\t") for line in done.stdout.splitlines()]
    return [(float(at), note, float(cents), says) for at, _, note, cents, says in rows]


@pytest.mark.parametrize("cents", [-30, 0, 7])
@pytest.mark.parametrize("name", STRINGS)
def test_it_names_a_string_and_how_far_out_it_is(name: str, cents: int, tmp_path: Path) -> None:
    rows = heard(tmp_path, string(STRINGS[name] * 2 ** (cents / 1200), stiff=1e-4))
    shown = [row for row in rows if row[1] != "-"]
    assert {row[1] for row in shown} == {name}  # never another octave, not for a moment
    assert shown[0][0] < 0.2 + 0.35  # soon after it's picked
    assert max(abs(row[2] - cents) for row in shown) < 1
    words = {-30: "30 cents flat", 0: "In tune", 7: "7 cents sharp"}[cents]
    assert shown[-1][3] == words


@pytest.mark.parametrize("name", ["E2", "A2", "G3"])
def test_a_weak_lowest_partial_is_still_the_note(name: str, tmp_path: Path) -> None:
    rows = heard(tmp_path, string(STRINGS[name], first=0.12, stiff=1e-4))
    assert {row[1] for row in rows} == {"-", name}
    assert abs(rows[-1][2]) < 0.5


def test_hum_is_no_string(tmp_path: Path) -> None:
    t = np.arange(int(2.2 * RATE)) / RATE
    hum = 4e-4 * np.sin(2 * np.pi * 50 * t) + 2e-4 * np.sin(2 * np.pi * 150 * t)
    assert {row[1] for row in heard(tmp_path, hum)} == {"-"}
    # nor when a note has died away into it
    rows = heard(tmp_path, string(STRINGS["G3"], peak=0.02) + hum)
    assert {row[1] for row in rows} == {"-", "G3"}


def test_another_string_and_then_none(tmp_path: Path) -> None:
    silence = np.zeros(2 * RATE)
    rows = heard(tmp_path, np.concatenate([string(110), string(146.832), silence]))
    order = [row[1] for k, row in enumerate(rows) if k == 0 or rows[k - 1][1] != row[1]]
    assert order == ["-", "A2", "D3", "-"]


def test_its_a_can_be_another(tmp_path: Path) -> None:
    rows = heard(tmp_path, string(108.0), a=432)
    assert rows[-1][1] == "A2" and abs(rows[-1][2]) < 0.5


# ---- its window ----


def window(folder: Path, *options: str, hertz: float = 110.0) -> Json:
    """`hertz`: a whole number of quarters, so the made-up card plays it round without a seam."""
    t = np.arange(4 * RATE) / RATE
    x = sum(np.sin(2 * np.pi * hertz * k * t) / k for k in range(1, 8))
    source = folder / "tone.wav"
    source.write_bytes(write_wav(Audio(RATE, 0.04 * np.asarray(x))))
    return look_at(folder, [{"kind": "gate", "on": False}], "--views", "--card",
                   f"--guitar={source}", "--use-card=One card:64", *options)  # fmt: skip


def test_the_window_shows_the_guitars_note(tmp_path: Path) -> None:
    said = window(tmp_path, OPEN, "--play=1", hertz=108.5)
    its = said["tuner"]
    out = 1200 * math.log2(108.5 / 110)
    assert its["open"] and its["note"] == "A2"
    assert its["hertz"] == pytest.approx(108.5, abs=0.05)
    assert its["cents"] == pytest.approx(out, abs=0.5)
    assert its["needle"] == pytest.approx(out, abs=0.5)
    assert its["says"] == "24 cents flat"


def test_it_listens_only_while_its_open(tmp_path: Path) -> None:
    closed = "--press=Scope", "--press=Spectrum"
    for options, taped in ((), False), ((OPEN,), True), ((OPEN, "--press=Close"), False):
        said = window(tmp_path, *closed, *options)
        assert said["views"]["taped"] == [taped, False, False, False, False], options


def test_it_mutes_unless_told_not_to(tmp_path: Path) -> None:
    home = f"--home={tmp_path / 'home'}"

    def peak(*options: str) -> float:
        said = window(tmp_path, home, *options, "--play=0.3")
        loud: float = said["load"]["peak"]
        return loud

    assert peak() > 0.01
    assert peak(OPEN) == 0
    assert peak(OPEN, "--press=Close") > 0.01
    assert peak("--press=Mute", OPEN, "--press=Close") == 0  # the person's own Mute stays
    assert peak(OPEN, "--press=Mute while tuning") > 0.01
    assert peak(OPEN) > 0.01  # and it's kept


def test_its_a_is_kept_on_the_computer(tmp_path: Path) -> None:
    home = f"--home={tmp_path / 'home'}"

    def buttons(said: Json) -> list[str]:
        return [part["name"] for part in said["parts"] if part["is"] == "button"]

    said = window(tmp_path, home, OPEN, "--figure=A:432")
    assert said["tuner"]["a"] == 432
    again = window(tmp_path, home, OPEN)
    assert again["tuner"]["a"] == 432 and again["rig"] == said["rig"] and "Reset" in buttons(again)
    said = window(tmp_path, home, OPEN, "--press=Reset")
    assert said["tuner"]["a"] == 440 and "Reset" not in buttons(said)
    for typed, a in ("900", 480), ("12", 400), ("", 440):
        assert window(tmp_path, OPEN, f"--figure=A:{typed}")["tuner"]["a"] == a, typed


def test_its_a_can_be_dragged(tmp_path: Path) -> None:
    number = next(part for part in window(tmp_path, OPEN)["parts"] if part["name"] == "440")
    left, top, right, bottom = number["area"]
    at = f"{round((left + right) / 2)},{round((top + bottom) / 2)}"
    for down, a in (-12, 443), (32, 432), (-900, 480):
        said = window(tmp_path, OPEN, f"--slide={at},0,{down}")
        assert said["tuner"]["a"] == a
        moved = next(part for part in said["parts"] if part["name"] == str(a))
        assert moved["area"] == number["area"]  # it stays where it was


def test_the_strobe_goes_the_way_its_out_and_is_kept(tmp_path: Path) -> None:
    home = f"--home={tmp_path / 'home'}"
    assert window(tmp_path, OPEN)["tuner"]["type"] == "arc"
    speeds = []
    for hertz, strobe in (109.0, ("--press=Strobe",)), (109.75, ()), (110.0, ()), (111.0, ()):
        its = window(tmp_path, home, OPEN, *strobe, "--play=1", hertz=hertz)["tuner"]
        assert its["type"] == "strobe"
        speeds.append(its["speed"])
    flat, nearly, exact, sharp = speeds
    assert flat < nearly < -10 and sharp > 50
    assert exact == pytest.approx(0, abs=1)  # pixels a second: it stands still
