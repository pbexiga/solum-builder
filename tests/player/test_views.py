"""The scope and the spectrum beside the open block (D-1053), on the made-up sound card, which plays
notes of 82.4 Hz with hard edges: odd harmonics only."""

import math
import struct
import wave
from pathlib import Path
from typing import Any

import pytest

from solum.audio.render import full_scale_volts
from solum.simulate import Simulator
from tests.player.test_window import amp, look_at, pedal

Json = dict[str, Any]
VOLTS = full_scale_volts(12.5)  # the card's (D-1057)
OVER = 0.5  # dB: what's 12 dBu between blocks is full scale in the spectrum
# its own picture is off (D-1054), so that only the views want its sound
EQ: Json = {"kind": "eq", "controls": {"level": 6}, "view": {"spectrum": False}}
MAIN = "--press=Scope: Main out", "--press=Spectrum: Main out"
SCOPE, SPECTRUM = "790,201", "790,388"  # their names, at 1280 by 780


def views(folder: Path, blocks: list[Json], *options: str, **more: Any) -> Json:
    said = look_at(folder, blocks, "--views", "--card", *options, "--play=0.6", **more)
    out: Json = said["views"]
    out["names"] = [part["name"] for part in said["parts"]]
    return out


def tone(folder: Path, hertz: float, size: float) -> str:
    """A second of it, which goes round without a seam, for the made-up card to play."""
    path = folder / "tone.wav"
    with wave.open(str(path), "wb") as out:
        out.setparams((1, 2, 48000, 0, "NONE", ""))
        turn = 2 * math.pi * hertz / 48000
        samples = [round(32767 * size * math.sin(turn * k)) for k in range(48000)]
        out.writeframes(struct.pack("<48000h", *samples))
    return f"--guitar={path}"


def point(hertz: float) -> int:
    return round(559 * math.log(hertz / 20) / math.log(1000))


def top(curve: list[float], hertz: float) -> float:
    return max(curve[point(hertz) - 4 : point(hertz) + 5])


def db(x: float) -> float:
    return 20 * math.log10(x)


def test_a_block_shows_what_goes_in_and_what_comes_out(tmp_path: Path) -> None:
    # half a second more, as the splash of the first note is still falling at 0.6
    said = views(tmp_path, [EQ], tone(tmp_path, 1002, 0.1), "--use-card=One card:64", "--play=0.5")
    spectrum, scope = said["spectrum"], said["scope"]
    # the spectrum is of the out alone: what goes in is what the block before gives
    assert scope["lines"] == 2 and spectrum["lines"] == 1
    assert top(spectrum["after"], 1000) == pytest.approx(db(0.1) + 6 + OVER, abs=0.2)
    assert max(spectrum["after"][point(300)], spectrum["after"][point(4000)]) < db(0.1) + 6 - 50
    assert max(scope["in"]) == pytest.approx(0.1 * VOLTS, rel=0.02)
    assert max(scope["after"]) == pytest.approx(0.1 * VOLTS * 10 ** (6 / 20), rel=0.02)
    # two divisions up at 1, 2 or 5: it comes closer only slowly after a louder note
    assert 2 * scope["each"] >= max(scope["after"])
    assert scope["written"] in ("0.5 V/div", "1.0 V/div", "1 V/div")
    # it begins as the sound rises through the middle, so it stands still
    assert abs(scope["in"][0]) < 0.3 * max(scope["in"]) and scope["in"][3] > 0


def test_a_pedal_at_twice_the_rate_is_read_the_same(sim: Simulator, tmp_path: Path) -> None:
    """Two pedals in a row share their doubled stretch, so the second is watched inside it."""
    blocks = [pedal(sim, name, tmp_path) for name in ("klon-centaur", "ts808")]
    tones = (tone(tmp_path, 1002, 0.02), "--use-card=One card:64")
    second = views(tmp_path, blocks, *tones, "--press=Ibanez TS808 Tube Screamer")
    first = views(tmp_path, blocks, *tones)
    assert top(first["spectrum"]["after"], 1000) > db(0.02)
    assert top(second["spectrum"]["after"], 1000) > top(second["spectrum"]["after"], 3000) + 3
    between = max(first["scope"]["after"])
    assert max(second["scope"]["in"]) == pytest.approx(between, rel=0.05)
    assert second["scope"]["lines"] == 2 and max(second["scope"]["after"]) > 0.05


def test_the_main_out_is_one_line_with_its_peaks(tmp_path: Path) -> None:
    said = views(tmp_path, [EQ], MAIN[0], MAIN[1], volume=-12)
    assert said["scope"]["main"] and said["spectrum"]["main"]
    assert said["scope"]["lines"] == said["spectrum"]["lines"] == 1
    assert said["taped"] == [False, True, False, False, False]
    spectrum = said["spectrum"]
    assert spectrum["peaks"] and "Peaks" in said["names"]
    assert all(held >= now for held, now in zip(spectrum["held"], spectrum["after"], strict=True))
    # the note dies away and the peak stands
    assert top(spectrum["held"], 247) > top(spectrum["after"], 247)
    # a block has its peaks too
    said = views(tmp_path, [EQ])
    assert said["spectrum"]["peaks"] and "Peaks" in said["names"]
    assert top(said["spectrum"]["held"], 247) > top(said["spectrum"]["after"], 247)


def test_each_chooses_for_itself_and_all_is_kept(tmp_path: Path) -> None:
    home = f"--home={tmp_path / 'home'}"
    pressed = (MAIN[1], "--press=Peaks", "--press=Full range", "--press=Scope")
    said = views(tmp_path, [EQ], home, *pressed)
    for each in (said, views(tmp_path, [EQ, amp()], home)):  # and at the next start
        assert each["spectrum"]["main"] and each["spectrum"]["open"] and not each["scope"]["open"]
        assert each["spectrum"]["wide"] and not each["spectrum"]["peaks"]
        assert not each["scope"]["main"]


def test_closed_it_costs_nothing(tmp_path: Path) -> None:
    said = views(tmp_path, [EQ], "--press=Scope")
    assert said["scope"]["high"] == 40 and said["scope"]["after"] == []
    assert said["spectrum"]["high"] == 306  # the rest of the 360
    assert said["taped"] == [False, False, True, False, False]
    said = views(tmp_path, [EQ], "--press=Scope", "--press=Spectrum")
    assert said["scope"]["high"] == said["spectrum"]["high"] == 40
    assert not any(said["taped"])
    assert max(said["spectrum"]["after"]) < -100
    # a click anywhere on the bar opens it
    said = views(tmp_path, [EQ], "--press=Scope", f"--click={SCOPE}")
    assert said["scope"]["open"] and said["scope"]["high"] == 173 and said["scope"]["after"]
    # and on an open one, away from its buttons, nothing
    assert views(tmp_path, [EQ], f"--click={SPECTRUM}")["spectrum"]["open"]


def test_the_amp_and_the_guitar_have_theirs(tmp_path: Path) -> None:
    capture = look_at(tmp_path, [EQ, amp()])["heard"][1]
    said = views(tmp_path, [EQ, amp()], f"--press={capture}")
    assert said["taped"] == [False, False, False, True, False] and said["scope"]["lines"] == 2
    said = views(tmp_path, [EQ], "--press=Guitar")
    assert said["taped"] == [True, False, False, False, False]
    assert said["scope"]["lines"] == 1 and 0 < max(said["scope"]["after"]) < 0.31 * VOLTS


def test_bypassed_there_is_one_line_and_none_from_a_missing_one(tmp_path: Path) -> None:
    said = views(tmp_path, [{**EQ, "on": False}])
    assert said["scope"]["lines"] == said["spectrum"]["lines"] == 1
    assert 0 < max(said["scope"]["after"]) < 0.31 * VOLTS  # not 6 dB up
    gone = {"kind": "pedal", "file": "gone.solum"}
    said = views(tmp_path, [gone])
    assert "can't be played" in said["scope"]["says"] and said["scope"]["lines"] == 0
    # the main out still has the guitar
    said = views(tmp_path, [gone], MAIN[0])
    assert said["scope"]["says"] == "" and max(said["scope"]["after"]) > 0


def test_another_block_begins_afresh(tmp_path: Path) -> None:
    """A chosen block's sound is that block's, not the last one's."""
    blocks = [EQ, {"kind": "gate", "controls": {"threshold": 0}}]
    sound = (tone(tmp_path, 1002, 0.02), "--use-card=One card:64")
    spectrum = views(tmp_path, blocks, *sound, "--press=Noise gate")["spectrum"]
    assert top(spectrum["after"], 1000) < db(0.02) + 7
