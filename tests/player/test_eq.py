"""The EQ's screen, its Flat and its picture, and the global EQ after every preset (D-1054)."""

import math
from itertools import pairwise
from pathlib import Path
from typing import Any

import numpy as np
import pytest

from tests.player.playing import clip, played
from tests.player.test_chain import rig
from tests.player.test_views import db, tone, top
from tests.player.test_window import amp, assert_in_place, look, look_at, names

Json = dict[str, Any]
SET: Json = {
    "low cut": 70, "low hz": 200, "low db": 3, "mid hz": 750, "mid db": -4,
    "high hz": 3200, "high db": 2.5, "high cut": 9000, "level": 1.5,
}  # fmt: skip
EQ: Json = {"kind": "eq", "controls": SET}
NEW: Json = {
    "low cut": 20, "low hz": 200, "low db": 0, "mid hz": 750, "mid db": 0,
    "high hz": 3200, "high db": 0, "high cut": 20000, "level": 0, "flat": 0,
}  # fmt: skip
# the picture on the card, at 1280 by 780: 50 Hz to 10 kHz across, 15 dB up and down
LEFT, WIDE, MIDDLE, PER_DB = 70, 476, 328, 176 / 30


def across(hertz: float) -> int:
    return round(LEFT + WIDE * math.log(hertz / 50) / math.log(200))


def drag(hertz: float, at_db: float, to: float, down: int) -> str:
    x, y = across(hertz), round(MIDDLE - PER_DB * at_db)
    return f"--slide={x},{y},{across(to) - x},{down}"


def controls(folder: Path, blocks: list[Json], *options: str) -> Json:
    out: Json = look(folder, blocks, *options)[1]["blocks"][0]["controls"]
    return out


def test_a_point_is_dragged_to_its_hertz_and_its_db(tmp_path: Path) -> None:
    flat = [{"kind": "eq"}]
    now = controls(tmp_path, flat, drag(750, 0, 1500, -35))
    assert now["mid hz"] == pytest.approx(1500, rel=0.02)
    assert now["mid db"] == pytest.approx(35 / PER_DB, abs=0.1)
    assert {k: v for k, v in now.items() if "mid" not in k} == pytest.approx(
        {k: v for k, v in NEW.items() if "mid" not in k}, abs=1e-6
    )
    # up or down by hand it keeps its hertz; and no further than a band goes
    now = controls(tmp_path, flat, f"--slide={across(750)},{MIDDLE},2,80")
    assert now["mid hz"] == 750 and now["mid db"] == -12


def test_points_pass_each_other(tmp_path: Path) -> None:
    now = controls(tmp_path, [{"kind": "eq"}], drag(750, 0, 250, 0))
    drawn = controls(tmp_path, [{"kind": "eq", "controls": {"mid hz": 250}}], drag(200, 0, 400, 0))
    assert now["low hz"] == 200 and drawn["low hz"] > drawn["mid hz"] == 250
    # each to its own end
    assert controls(tmp_path, [{"kind": "eq"}], drag(200, 0, 4000, 0))["low hz"] == 500
    assert controls(tmp_path, [{"kind": "eq"}], drag(3200, 0, 300, 0))["high hz"] == 1000
    wide = [{"kind": "eq", "controls": {"low hz": 900, "mid hz": 8000, "high cut": 1200}}]
    now = controls(tmp_path, wide)  # saved when they went further (D-1079)
    assert (now["low hz"], now["mid hz"], now["high cut"]) == (500, 5000, 2000)


def test_the_line_goes_with_its_level(tmp_path: Path) -> None:
    """A point is where the line is, so that's where it's taken."""
    for level in (6, -6):
        blocks = [{"kind": "eq", "controls": {"level": level}}]
        now = controls(tmp_path, blocks, drag(750, level, 750, -35))
        assert now["mid db"] == pytest.approx(35 / PER_DB, abs=0.1) and now["level"] == level
        assert controls(tmp_path, blocks, drag(750, 0, 750, -35))["mid db"] == 0
    # moved in the window, the line is there at once
    now = controls(tmp_path, [{"kind": "eq"}], "--figure=Level:6", drag(750, 6, 750, -35))
    assert now["mid db"] == pytest.approx(35 / PER_DB, abs=0.1)


def test_the_line_stays_in_the_graph(tmp_path: Path) -> None:
    """Its top goes up with the line, its bottom down: 30 dB still, so a dB is as high as ever."""
    for level, high in ((13, 15), (18, 19), (-18, 11)):
        blocks = [{"kind": "eq", "controls": {"level": level}}]
        y, down = round(MIDDLE + PER_DB * (high - 15 - level)), 35 if level > 0 else -35
        now = controls(tmp_path, blocks, f"--slide={across(750)},{y},0,{down}")
        assert now["mid db"] == pytest.approx(-down / PER_DB, abs=0.1)
    # a line higher than that has more of them: 36 dB up at 1 kHz
    most = {"mid hz": 1000, "high hz": 1000, "mid db": 12, "high db": 12, "level": 12}
    top = MIDDLE - 15 * PER_DB + 7
    now = controls(
        tmp_path, [{"kind": "eq", "controls": most}], f"--slide={across(1000)},{top:.0f},0,44"
    )
    assert 24 - now["mid db"] - now["high db"] == pytest.approx(44 / 176 * 40, abs=0.5)
    # a point dragged further than it goes: the graph waits until it's let go
    now = controls(tmp_path, [{"kind": "eq", "controls": {"level": 10}}], drag(750, 10, 750, -30))
    assert now["mid db"] == pytest.approx(30 / PER_DB, abs=0.1)


def test_a_cut_goes_sideways_and_is_off_at_its_end(tmp_path: Path) -> None:
    start = [{"kind": "eq"}]
    now = controls(tmp_path, start, f"--slide={LEFT + 7},{MIDDLE},{across(100) - LEFT - 7},-40")
    assert now["low cut"] == pytest.approx(100, rel=0.03)
    assert now["low db"] == pytest.approx(0, abs=1e-6)
    # at the picture's side, though that's 50 Hz here
    cut = [{"kind": "eq", "controls": {"low cut": 100}}]
    assert controls(tmp_path, cut, drag(100, -3, 40, 0))["low cut"] == 20


def test_its_figures_are_typed(tmp_path: Path) -> None:
    typed = ("--figure=High Hz:4.5k", "--figure=High dB:-3,5", "--figure=High cut Hz:8k")
    now = controls(tmp_path, [EQ], *typed, "--figure=Low cut Hz:off", "--figure=Level:-2")
    assert (now["high hz"], now["high cut"], now["low cut"]) == (4500, 8000, 20)
    assert (now["high db"], now["level"]) == pytest.approx((-3.5, -2))
    said = names(look(tmp_path, [EQ])[0], "text")
    for word in ("70 Hz", "200", "+3.0", "750", "-4.0", "3.2k", "+2.5", "9 kHz", "1.5 dB"):
        assert word in said


def test_flat_goes_there_and_back(tmp_path: Path) -> None:
    now = controls(tmp_path, [EQ], "--press=Flat")
    assert now["flat"] == 1 and now == pytest.approx(SET | {"flat": 1})
    assert controls(tmp_path, [EQ], "--press=Flat", "--press=Flat") == pytest.approx(
        SET | {"flat": 0}
    )
    # heard, it's the Level alone
    flat = played(tmp_path, clip(), rig(tmp_path, {"kind": "eq", "controls": SET | {"flat": 1}}))
    level = played(tmp_path, clip(), rig(tmp_path, {"kind": "eq", "controls": {"level": 1.5}}))
    assert np.max(np.abs(flat - level)) < 1e-6
    # a band moved then is the new setting, the others as flat as they were heard
    now = controls(tmp_path, [EQ], "--press=Flat", drag(750, 0, 750, -35))
    assert now["mid db"] == pytest.approx(35 / PER_DB, abs=0.1)
    assert now | {"mid db": 0} == pytest.approx(NEW | {"level": 1.5}, abs=1e-6)


def test_flat_held_resets_it(tmp_path: Path) -> None:
    moved = {"kind": "eq", "controls": SET | {"mid hz": 900}}
    held = "--hold=240,213,0"
    assert controls(tmp_path, [moved], held, "--play=1") == pytest.approx(NEW, abs=1e-6)
    # let go before that, it's a press
    assert controls(tmp_path, [moved], held)["mid hz"] == 900
    _, state = look(tmp_path, [moved], "--menu=EQ", "--pick=Reset")
    assert state["blocks"][0]["controls"] == pytest.approx(NEW, abs=1e-6)


def test_each_eq_has_its_own_picture(tmp_path: Path) -> None:
    """In the preset, with the rest of the block."""
    blocks = [EQ, amp(), {"kind": "eq", "view": {"full range": True}}]
    _, state = look(tmp_path, blocks, "--press=EQ: Full range", "--press=EQ: Peaks")
    usual = {"spectrum": True, "peaks": True, "full range": False}
    assert state["blocks"][0]["view"] == usual | {"peaks": False, "full range": True}
    assert state["blocks"][2]["view"] == usual | {"full range": True}
    assert "view" not in state["blocks"][1]
    # and the spectrum beside it another
    said = look_at(tmp_path, [EQ], "--views", "--press=EQ: Full range")
    assert not said["views"]["spectrum"]["wide"]


def test_its_spectrum_off_costs_nothing(tmp_path: Path) -> None:
    without: Json = {**EQ, "view": {"spectrum": False}}
    for block, wanted in ((EQ, True), (without, False)):
        closed = ("--press=Scope", "--press=Spectrum")
        said = look_at(tmp_path, [block], "--card", "--views", *closed)
        assert said["views"]["taped"] == [False, False, wanted, False, False]


def test_not_on_the_large_card_it_costs_nothing(tmp_path: Path) -> None:
    """Another block has the card; the amp hasn't one there, so with it the EQ is still in view."""
    blocks = [EQ, {"kind": "gate"}, amp()]
    _, gate, capture = look_at(tmp_path, blocks)["heard"]
    closed = ("--press=Scope", "--press=Spectrum")
    for pressed, wanted in ((gate, False), (capture, True)):
        said = look_at(tmp_path, blocks, "--card", "--views", *closed, f"--press={pressed}")
        assert any(said["views"]["taped"]) == wanted, pressed


def test_expanded_it_has_the_views_room(tmp_path: Path) -> None:
    home = f"--home={tmp_path / 'home'}"
    blocks = [EQ, amp()]
    parts, _ = look(tmp_path, blocks, home, "--press=Expand", "--play=.5")
    again, _ = look(tmp_path, blocks, home)  # it's kept
    for now in (parts, again):
        assert_in_place(now, 1280, 780)
        assert "Main out" not in names(now, "button") and "Shrink" in names(now, "button")
        foot = next(part for part in now if part["name"] == "On")
        assert foot["area"][0] > 1100
    capture = look_at(tmp_path, blocks)["heard"][1]
    for back in (f"--press={capture}", "--press=Shrink"):  # the amp has a scope to show
        parts, _ = look(tmp_path, blocks, home, back, "--play=.5")
        assert_in_place(parts, 1280, 780)
        assert "Main out" in names(parts, "button")


def test_it_grows_over_the_views(tmp_path: Path) -> None:
    for _ in range(5):  # a busy computer may be too late to catch it
        parts, _ = look(tmp_path, [EQ, amp()], "--play=.2", "--glimpse=Expand")
        foot = next(part for part in parts if part["name"] == "On")
        if foot["area"][0] < 1100:
            assert "Main out" in names(parts, "button")  # still there, under it
            return
    pytest.fail("It jumps.")


def test_its_bands_are_one_pill(tmp_path: Path) -> None:
    for pressed in ((), ("--press=Expand", "--play=.5")):
        parts, _ = look(tmp_path, [EQ], *pressed)
        bands = [part["area"] for part in parts if part["name"].endswith(" band")]
        assert len(bands) == 5
        for one, other in pairwise(bands):
            assert one[2] == pytest.approx(other[0], abs=1)  # no gap between them


@pytest.mark.parametrize("size", ["1100x670", "1280x1000", "1920x1080"])
@pytest.mark.parametrize("pressed", [(), ("--press=Expand", "--play=.5")])
def test_it_fits(size: str, pressed: tuple[str, ...], tmp_path: Path) -> None:
    parts, _ = look(tmp_path, [EQ, amp()], f"--size={size}", *pressed)
    assert_in_place(parts, *(int(x) for x in size.split("x")))


GLOBAL = "--press=Global EQ"


def test_the_global_eq_is_the_computers(tmp_path: Path) -> None:
    home = f"--home={tmp_path / 'home'}"
    blocks: list[Json] = [{"kind": "gate"}]
    said = look_at(tmp_path, blocks, home, GLOBAL, "--press=On", "--figure=Level:-4",
                   "--figure=Mid dB:6", "--press=EQ: Full range")  # fmt: skip
    plain = look_at(tmp_path, blocks)
    assert said["rig"] == plain["rig"]  # nothing of it in the preset
    assert not plain["global eq"]["on"] and plain["global eq"]["view"]["full range"]
    for now in (said, look_at(tmp_path, blocks, home)):  # and at the next start
        its = now["global eq"]
        assert its["on"] and not its["view"]["full range"]
        assert (its["controls"]["level"], its["controls"]["mid db"]) == pytest.approx((-4, 6))
    assert any(part["name"] == "Close" for part in said["parts"])
    parts, _ = look(tmp_path, blocks, GLOBAL, "--press=Close")
    assert not any(part["name"] == "Close" for part in parts)


def test_the_global_eq_is_heard_after_the_volume(tmp_path: Path) -> None:
    def out(*options: str) -> float:
        # the spectrum at the right shows the main out
        said = look_at(tmp_path, [{"kind": "gate", "on": False}], "--views", "--card",
                       tone(tmp_path, 750, 0.1), "--use-card=One card:64",
                       "--press=Spectrum: Main out", *options, "--play=0.6", volume=-6)  # fmt: skip
        return top(said["views"]["spectrum"]["after"], 750)

    level = db(0.1) + 0.5  # in at 12.5 dBu, out at 12 (D-1057)
    louder = (GLOBAL, "--figure=Mid dB:6", "--figure=Level:3")
    assert out() == pytest.approx(level - 6, abs=0.2)
    assert out(*louder) == pytest.approx(level - 6, abs=0.2)  # it isn't on
    assert out(*louder, "--press=On") == pytest.approx(level + 3, abs=0.2)
    assert out(*louder, "--press=On", "--press=Flat") == pytest.approx(level - 3, abs=0.2)
