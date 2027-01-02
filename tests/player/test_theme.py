"""Every colour in the window is its theme's, and another can be put on at any time (D-1063).
Backline: where its boxes are and how they move (D-1067, D-1068). River: how it flows (D-1071), and
its live waves (D-1072)."""

import re
import shutil
from collections.abc import Callable
from pathlib import Path

import numpy as np
import pytest

from solum.audio.render import RATE
from solum.audio.wav import Audio, write_wav
from tests.player.test_glass import pixels
from tests.player.test_preset_window import Player
from tests.player.test_window import amp

ROOT = Path(__file__).parents[2]
SCREENS = [
    (),
    ("--press=Advanced",),
    ("--press=Tuner",),
    ("--press=Global EQ",),
    ("--press=Guitar",),
]


def classic() -> set[int]:
    """Classic's own colours, from where they're written."""
    its = re.search(r"kClassic\{(.*?)\};", (ROOT / "player/src/theme.cpp").read_text(), re.S)
    assert its is not None
    return {int(each, 16) for each in re.findall(r"0xff([0-9a-f]{6})", its[1])}


def shown(me: Player, *options: str) -> tuple[np.ndarray, list[tuple[object, ...]]]:
    """The colours in the window, and what's written and pressed in it with its place."""
    said = me.start("--size=1100x670", *options, blocks=[amp()])
    places = [(each["is"], each["name"], *each["area"]) for each in said["parts"]]
    rgb = pixels(me.folder / "look.png")
    return rgb[:, :, 0] << 16 | rgb[:, :, 1] << 8 | rgb[:, :, 2], places


@pytest.fixture
def me(tmp_path: Path) -> Player:
    return Player(tmp_path)


@pytest.mark.parametrize("press", SCREENS)
def test_nothing_keeps_classics_colours_in_another_theme(
    me: Player, press: tuple[str, ...]
) -> None:
    usual, places = shown(me, *press)
    other, same = shown(me, *press, "--inverse")
    for kind, name, left, top, right, foot in same:
        if kind == "button" and name in (
            "Classic",
            "Backline",
            "River",
        ):  # the picker's pictures of them
            other[top:foot, left:right] = 0  # type: ignore[misc]
    tones = list(classic())
    assert len(tones) == 16
    assert np.isin(usual, tones).mean() > 0.2  # the rest is blurred
    assert np.isin(other, tones).sum() < 5  # where two others blend
    assert same == places


def test_a_theme_put_on_with_a_window_open_is_as_if_it_had_been_there(me: Player) -> None:
    come = ("--press=Advanced", "--play=.3")  # what's behind it has faded
    always, _ = shown(me, *come, "--inverse")
    now, _ = shown(me, *come, "--then-inverse")
    assert (always == now).all()


def worn(said: dict[str, object]) -> list[str]:
    """Which theme's card is lit, of those offered."""
    offered = ("Classic", "Inverse", "Square")
    parts = [p for p in said["parts"] if p["is"] == "button" and p["name"] in offered]  # type: ignore[attr-defined]
    return [p["name"] for p in parts if p.get("lit")]


def test_a_theme_picked_is_put_on_and_kept_on_this_computer(me: Player) -> None:
    come = ("--themes", "--press=Advanced")
    first = me.start(*come)
    assert [b for b in me.buttons() if b in ("Classic", "Inverse", "Square")] == [
        "Classic",
        "Inverse",
        "Square",
    ]
    assert worn(first) == ["Classic"]
    picked = me.start(*come, "--press=Inverse")
    assert worn(picked) == ["Inverse"]
    assert picked["rig"] == first["rig"]  # nothing of it in the preset
    again = me.start(*come)
    assert worn(again) == ["Inverse"]
    assert pixels(me.folder / "look.png")[2, 2].min() > 200  # Classic's is dark


def test_a_theme_that_isnt_there_any_more_gives_classic(me: Player) -> None:
    me.start("--themes", "--press=Advanced", "--press=Inverse")
    me.start()
    assert pixels(me.folder / "look.png")[2, 2].max() < 60


def test_the_themes_are_in_the_middle_of_what_the_words_leave(me: Player) -> None:
    said = me.start("--size=1280x780", "--themes", "--press=Advanced")
    area = {p["name"]: p["area"] for p in said["parts"] if p["is"] == "button"}
    left, right = area["Classic"][0], area["Square"][2]
    edge = 1280 - 28  # Advanced's own right edge
    words = edge - 880 + 24 + 125  # where "Stays on this computer." ends
    before, after = left - words, edge - right
    assert before == pytest.approx(after, abs=3)


@pytest.mark.parametrize(
    ("before", "pressed", "around"),
    [
        (("--press=Advanced",), "CPU saver", ("High fidelity", "CPU saver")),  # a pill
        (("--press=Advanced",), "Low latency", ("Low latency",)),  # a lever
    ],
)
def test_what_is_chosen_slides_to_its_place(
    me: Player, before: tuple[str, ...], pressed: str, around: tuple[str, ...]
) -> None:
    def seen(*options: str) -> np.ndarray:
        rgb, places = shown(me, *before, *options)
        areas = [next(p[2:] for p in places if p[:2] == ("button", name)) for name in around]
        left, top = (min(area[k] for area in areas) for k in (0, 1))  # type: ignore[type-var]
        right, foot = (max(area[k] for area in areas) for k in (2, 3))  # type: ignore[type-var]
        return rgb[top:foot, left:right]  # type: ignore[misc]

    there, arrived = seen(), seen(f"--press={pressed}", "--play=.3")
    assert (there != arrived).any()
    for _ in range(5):  # a busy computer may be too late to catch it
        way = seen(f"--glimpse={pressed}")
        if (way != there).any() and (way != arrived).any():
            return
    pytest.fail("It jumps.")


# ---- Backline ----

# Two cards that need no file. The delay's repeats are too close for its light to flash, so that a
# picture is the same at any moment.
GATE = {"kind": "gate"}
DELAY = {"kind": "delay", "controls": {"time": 0.1, "note": 0}}


@pytest.mark.parametrize("press", [*SCREENS, ("--press=Add a block",)])
def test_backline_has_everything_where_classic_does(me: Player, press: tuple[str, ...]) -> None:
    """But for what's in the box in use, which stands out a little."""
    _, usual = shown(me, *press, "--play=.5")
    _, other = shown(me, "--theme=Backline", *press, "--play=.5")
    assert [place[:2] for place in usual] == [place[:2] for place in other]
    gone = [np.abs(np.subtract(a[2:], b[2:])).max() for a, b in zip(usual, other, strict=True)]
    assert max(gone) <= 7
    moved = np.array([a[2:] for a, far in zip(usual, gone, strict=True) if far > 0])
    if len(moved) == 0:
        return
    left, top = moved[:, :2].min(axis=0)
    right, foot = moved[:, 2:].max(axis=0)
    for (_, name, *at), far in zip(usual, gone, strict=True):
        x, y = (at[0] + at[2]) / 2, (at[1] + at[3]) / 2  # type: ignore[operator]
        assert far > 0 or not (left < x < right and top < y < foot), name


def test_the_box_in_use_is_larger(me: Player) -> None:
    def width(*options: str) -> int:
        said = me.start("--size=1280x780", *options, "--play=.6", blocks=[GATE, amp()])
        at = [p["area"] for p in said["parts"] if p["area"][1] > 560 and p["area"][2] < 620]
        return int(max(a[2] for a in at) - min(a[0] for a in at))

    name = Path(amp()["file"]).stem
    assert width("--theme=Backline", f"--press={name}") > width("--theme=Backline") + 4
    assert width(f"--press={name}") == width()


def test_every_card_has_wear_of_its_own(me: Player) -> None:
    """Two gates the same but for their place; and none of it in the scope's graph."""

    def seen(theme: str, x: int) -> np.ndarray:
        its = (f"--theme={theme}", f"--click={x},80", "--play=.5")
        me.start("--size=1280x780", *its, blocks=[GATE, GATE])
        return pixels(me.folder / "look.png").astype(int)

    def others(theme: str) -> int:
        one, other = seen(theme, 166), seen(theme, 298)
        return int((np.abs(one - other)[180:540, 30:730].max(axis=2) > 8).sum())

    assert others("Classic") == 0
    assert others("Backline") > 300
    scope = seen("Backline", 166)
    assert (seen("Backline", 166)[180:540] == scope[180:540]).all()  # always the same
    assert scope[226:345, 775:1225].max() < 100


def test_the_amps_box_is_worn_the_same_whatever_is_in_it(me: Player, tmp_path: Path) -> None:
    twin = Path(shutil.copy(amp()["file"], tmp_path / "twin.nam"))

    def seen(*blocks: dict[str, object]) -> np.ndarray:
        me.start("--size=1280x780", "--theme=Backline", "--play=.5", blocks=[GATE, *blocks])
        return pixels(me.folder / "look.png")[556:728].astype(int)

    one, other = seen(amp()), seen({**amp(), "file": str(twin)})
    assert (one[56:, 30:610] == other[56:, 30:610]).all()  # under their names


def test_one_light_falls_across_all_the_boxes(me: Player) -> None:
    """Its beams go on, aslant, from a card to the amp's box, from the views to the cab's."""
    me.start("--size=1280x780", "--theme=Backline", "--play=.5", blocks=[GATE])
    seen = pixels(me.folder / "look.png").mean(axis=2)

    def at(y: int, x: int) -> float:
        return float(seen[y - 10 : y + 10, x - 20 : x + 20].mean())

    def beam(x: int, y: int) -> int:  # where the one through there is, so far down
        return round(x - (y - 362) * 0.586 / 0.81)

    card, views = 374, 1002  # their middles
    assert at(295, beam(card, 295)) > max(at(295, 65), at(295, 690)) + 4
    assert at(470, beam(card, 470)) > at(470, beam(card, 295) + 60) + 6
    assert at(715, beam(card, 715)) > at(715, 560) + 6
    assert at(715, beam(views, 715)) > at(715, 655) + 2


def card(me: Player, *options: str) -> np.ndarray:
    """What's left of the scope, under the chain."""
    me.start("--size=1280x780", "--theme=Backline", *options, blocks=[GATE, DELAY])
    return pixels(me.folder / "look.png")[180:545, 20:736].astype(int)


def test_the_next_card_slides_in_and_is_then_as_if_it_had_been_there(me: Player) -> None:
    before = card(me, "--play=.4")
    after = card(me, "--press=Delay", "--play=.8")
    assert np.abs(before - after).max() > 50
    for _ in range(5):  # a busy computer may be too late to catch it
        way = card(me, "--play=.4", "--glimpse=Delay", "--play=.15")
        # its dark gap, all the way down, is somewhere between the two
        gap = (way[20:340].max(axis=(0, 2)) < 40).nonzero()[0]
        if len(gap) and 5 < gap[0] < 700:
            break
    else:
        pytest.fail("It jumps.")
    back = card(me, "--press=Delay", "--glimpse=Noise gate", "--glimpse=Delay", "--play=.8")
    assert np.abs(after - back).max() <= 2


HANGS = [
    (theme, name) for theme in ("Backline", "River") for name in ("Global EQ", "Advanced", "Tuner")
]
HANGS.append(("River", "New preset"))


def whole(me: Player, theme: str, *options: str) -> np.ndarray:
    """The window without its top bar, and without what it says it costs."""
    me.start("--size=1280x780", f"--theme={theme}", *options, blocks=[GATE, DELAY, amp()])
    return pixels(me.folder / "look.png")[60:740].astype(int)


@pytest.mark.parametrize(("theme", "name"), HANGS)
def test_what_hangs_from_the_top_bar_comes_down(me: Player, theme: str, name: str) -> None:
    there = whole(me, theme, f"--press={name}", "--play=.8")
    for _ in range(5):  # a busy computer may be too late to catch it
        way = whole(me, theme, f"--glimpse={name}", "--play=.1")
        across = slice(270, 600) if name == "New preset" else slice(900, 1200)
        foot = [(each[:, across].max(axis=2) > 70).sum() for each in (way, there)]
        if np.abs(way - there).max() > 50 and foot[0] != foot[1]:
            return
    pytest.fail("It jumps.")


@pytest.mark.parametrize(("theme", "name"), HANGS)
def test_what_hung_there_leaves_nothing_behind(me: Player, theme: str, name: str) -> None:
    shut = whole(me, theme, "--play=.6")
    close = f"--press={name}" if name == "New preset" else "--press=Close"
    gone = whole(me, theme, f"--press={name}", "--play=.5", close, "--play=.8")
    assert np.abs(shut - gone).max() <= 2


# ---- River ----


@pytest.mark.parametrize("press", [*SCREENS, ("--press=Add a block",)])
def test_river_has_everything_where_classic_does(me: Player, press: tuple[str, ...]) -> None:
    _, usual = shown(me, *press, "--play=.5")
    _, other = shown(me, "--theme=River", *press, "--play=.5")
    assert usual == other


FLOWS = ["Delay", Path(amp()["file"]).stem, "Add a block"]


@pytest.mark.parametrize("name", FLOWS)
def test_river_flows_from_one_to_the_next(me: Player, name: str) -> None:
    """On the way it's like neither end, and it ends as if it had always been there."""
    before = whole(me, "River", "--play=.8")
    after = whole(me, "River", f"--press={name}", "--play=.8")
    for _ in range(5):  # a busy computer may be too late to catch it
        way = whole(me, "River", "--play=.4", f"--glimpse={name}", "--play=.2")
        if min(np.abs(way - each).max() for each in (before, after)) > 20:
            break
    else:
        pytest.fail("It jumps.")
    there = whole(me, "River", "--play=.4", f"--glimpse={name}", "--play=1")
    assert np.abs(after - there).max() <= 2


def test_river_chosen_again_on_the_way_ends_in_the_right_place(me: Player) -> None:
    quick = ("--glimpse=Delay", "--play=.15", f"--glimpse={FLOWS[1]}", "--play=.15")
    for last in ("Noise gate", "Delay"):
        slow = (
            "--press=Delay",
            f"--press={FLOWS[1]}",
            f"--press={last}",
        )  # a click leaves its mark
        after = whole(me, "River", *slow, "--play=1")
        there = whole(me, "River", *quick, f"--glimpse={last}", "--play=1")
        assert np.abs(after - there).max() <= 2


def test_river_lets_go_and_takes_up_again(me: Player) -> None:
    before = whole(me, "River", "--play=.8")
    gone = whole(me, "River", "--escape", "--play=.8")
    assert np.abs(before - gone).max() > 15
    back = whole(me, "River", "--escape", "--play=.8", "--press=Noise gate", "--play=1")
    assert np.abs(before - back).max() <= 2


FOOTSWITCH = "--click=682,371"


@pytest.mark.parametrize("on", [True, False])
def test_rivers_colour_runs_out_of_a_bypassed_block_and_into_one_switched_on(
    me: Player, on: bool
) -> None:
    def seen(*options: str, now: bool = on) -> np.ndarray:
        its = [GATE, DELAY | {"on": now}, amp()]
        me.start("--size=1280x780", "--theme=River", "--press=Delay", "--play=.8", *options,
                 blocks=its)  # fmt: skip
        return pixels(me.folder / "look.png")[60:740].astype(int)

    def coloured(rgb: np.ndarray) -> list[float]:
        """Blue against red in the card, by its rows from under the title to its foot."""
        card = rgb[150:470, 40:700]
        return list((card[:, :, 2] - card[:, :, 0]).mean(axis=1))

    before, after = seen(), seen(now=not on)
    full, empty = (coloured(each) for each in ((before, after) if on else (after, before)))
    for k in range(8):  # a busy computer may be too late to catch it
        way = coloured(seen(FOOTSWITCH, f"--play={0.05 * k + 0.02}"))
        near = [abs(w - f) < abs(w - e) for w, f, e in zip(way, full, empty, strict=True)]
        if all(near[:40]) and not any(near[-40:]):  # its colour above, and not below
            break
    else:
        pytest.fail("It jumps.")
    # there, it's as if it had always been so; and so it is back from halfway
    there = seen(FOOTSWITCH, "--play=1.2")
    assert np.abs(there - after)[:, :640].max() <= 2
    back = seen(FOOTSWITCH, FOOTSWITCH, "--play=1.2")
    assert np.abs(back - before)[:, :640].max() <= 2


def test_rivers_tile_runs_out_by_itself_and_after_a_move(me: Player) -> None:
    """Double clicked, a tile opens its block, which is switched once it's there."""
    me.start("--size=1280x780", "--theme=River", "--press=Delay", "--play=.8",
             blocks=[GATE, DELAY | {"on": False}, amp()])  # fmt: skip
    off = pixels(me.folder / "look.png")[60:740].astype(int)
    there = whole(me, "River", "--double=Delay", "--play=1.6")
    assert np.abs(there - off).max() <= 2


def test_rivers_waves_have_a_switch_of_their_own(me: Player) -> None:
    def lever(said: dict[str, object]) -> dict[str, object]:
        parts = said["parts"]
        return next(p for p in parts if p["is"] == "button" and p["name"] == "Live waves")  # type: ignore[attr-defined]

    its = lever(me.start("--press=Advanced"))
    assert (its["enabled"], its.get("lit")) == (False, True)  # for River only
    its = lever(me.start("--press=Advanced", "--press=River"))
    assert (its["enabled"], its.get("lit")) == (True, True)
    me.start("--press=Advanced", "--press=Live waves")
    assert lever(me.start("--press=Advanced")).get("lit") is None  # kept on this computer


def test_rivers_waves_are_wilder_the_harder_its_played_and_stand_still_switched_off(
    me: Player, tmp_path: Path
) -> None:
    t = np.arange(4 * RATE) / RATE

    def line(loud: float, *options: str, play: float = 3) -> np.ndarray:
        source = tmp_path / f"{loud}.wav"
        source.write_bytes(write_wav(Audio(RATE, loud * np.sin(2 * np.pi * 110 * t))))
        me.start("--size=1280x780", "--theme=River", "--card", f"--guitar={source}",
                 "--use-card=One card:64", *options, f"--play={play}",
                 blocks=[{"kind": "gate", "on": False}])  # fmt: skip
        return pixels(me.folder / "look.png")[80:118, 200:1170].astype(int)  # after the gate

    quiet, loud = line(0), line(0.5)
    tall = [(np.abs(each - each[0]).max(axis=2) > 40).any(axis=1).sum() for each in (quiet, loud)]
    assert tall[1] > 1.5 * tall[0]  # wilder the harder it's played
    line(0, "--press=Advanced", "--press=River", "--press=Live waves", "--press=Close")
    assert np.abs(line(0) - line(0.5)).max() <= 2


def test_rivers_waves_do_what_each_block_does(me: Player, tmp_path: Path) -> None:
    """One short note, a second before: the gate has shut, and the delay's first repeat is heard."""
    t = np.arange(6 * RATE) / RATE
    source = tmp_path / "note.wav"
    source.write_bytes(
        write_wav(Audio(RATE, 0.6 * np.sin(2 * np.pi * 110 * t) * np.exp(-9 * t) * (t < 1)))
    )
    delay = {"kind": "delay", "controls": {"time": 1, "note": 0, "repeats": 1, "mix": 50}}
    reverb = {"kind": "reverb", "controls": {"mix": 50, "plate decay": 10}}

    def high(play: float, *blocks: dict[str, object]) -> list[int]:
        """How many rows each block's wave takes: a tile every 132, its middle first at 166."""
        me.start("--size=1280x780", "--theme=River", "--card", f"--guitar={source}",
                 "--use-card=One card:128", f"--play={play}", blocks=list(blocks))  # fmt: skip
        rgb = pixels(me.folder / "look.png")[80:118].astype(int)
        far = [rgb[:, 166 + 132 * k + 36 : 166 + 132 * k + 96] for k in range(len(blocks) - 1)]
        return [int((np.ptp(each, axis=2).max(axis=1) > 25).sum()) for each in far]

    last = {"kind": "eq"}
    for _ in range(5):  # a busy computer may look too late
        shut, repeat, _ = high(1.2, GATE, delay, last, last)
        if repeat > 2 * shut:
            break
    else:
        pytest.fail("The repeat isn't seen.")
    assert shut <= 4  # flat
    after = high(2.2, GATE, delay, last, last)
    assert max(after) <= 3  # it has gone by
    assert high(2.2, GATE, reverb, last)[1] > max(after)  # and this still rings


def test_rivers_boxes_are_seen_through(me: Player) -> None:
    """What's behind an empty part of a card is another block's art, in its colour."""
    seen = [whole(me, "River", f"--press={name}", "--play=.8") for name in ("Delay", "Noise gate")]
    amps = [each[510:670, 30:600] for each in seen]  # the same card, and another block in use
    assert 3 < np.abs(amps[0] - amps[1]).max() < 60


def test_rivers_ink_is_the_open_blocks(me: Player) -> None:
    """What's chosen in the scope has its colour, and *Preset* beside the amp's volume doesn't."""
    for name, high in (("Delay", 2), ("Noise gate", 1)):  # blue, and green
        seen = whole(me, "River", f"--press={name}", "--play=.8")
        scope, preset = seen[142, 870], seen[517, 1138]
        assert scope.argmax() == high and np.ptp(scope) > 15
        assert np.ptp(preset) < 12


def test_rivers_waveform_goes_on_where_its_card_does(me: Player) -> None:
    """With its tile past the card's right end, the lines run on between the card and the scope."""
    far = [GATE, *[{"kind": "eq"}] * 6, DELAY, amp()]
    me.start("--size=1280x780", "--theme=River", "--press=Delay", "--play=.8", blocks=far)
    row = pixels(me.folder / "look.png")[208:246].astype(int)
    for x in (728, 742):  # in the card, and past it
        assert np.ptp(row[:, x, 2]) > 40


@pytest.mark.parametrize("theme", ["Classic", "Backline", "River"])
def test_a_long_name_keeps_inside_its_mark(me: Player, theme: str) -> None:
    long = {**amp(), "file": str(me.folder / "An amp with a name that goes on and on.nam")}
    shutil.copy(amp()["file"], long["file"])
    chosen = f"--press={Path(long['file']).stem}"
    me.start("--size=1280x780", f"--theme={theme}", chosen, "--play=.8", blocks=[long])
    row = pixels(me.folder / "look.png")[130:146].astype(int)  # the tile's middle is at 166
    wide = 58 if theme == "River" else 66
    for edge in (166 - wide, 166 + wide):
        near = row[:, edge - 4 : edge + 4].max(axis=2)
        assert near.max() < 200  # its letters are brighter


# ---- Esc ----


def tiles(said: dict[str, object]) -> list[str]:
    """Those lit in the chain."""
    parts = said["parts"]
    return [p["name"] for p in parts if p.get("lit") and p["area"][1] == 54]  # type: ignore[attr-defined]


@pytest.mark.parametrize("theme", ["Classic", "Backline", "River"])
def test_esc_lets_go_of_the_block(me: Player, theme: str) -> None:
    def seen(*options: str) -> dict[str, object]:
        its = ("--size=1280x780", f"--theme={theme}", *options, "--play=.6")
        return me.start(*its, blocks=[GATE, DELAY, amp()])

    def views(said: dict[str, object]) -> list[str]:
        """What the scope and the spectrum follow."""
        parts = [p for p in said["parts"] if p["is"] == "button"]  # type: ignore[attr-defined]
        at = [k for k, p in enumerate(parts) if p["name"] == "Main out"]
        return [parts[k - 1]["name"] for k in at]

    amps = f"--press={Path(amp()['file']).stem}"
    chosen = seen(amps)
    assert len(tiles(chosen)) == 1
    gone = seen(amps, "--escape")
    assert tiles(gone) == []
    assert views(gone) == views(chosen)  # they stay with the last one
    assert gone["rig"] == chosen["rig"]
    assert tiles(seen("--escape", "--press=Delay")) == ["Delay"]
    assert tiles(seen("--press=Delay", "--escape", "--click=400,460")) == ["Delay"]  # its card


def test_esc_closes_what_is_open_first(me: Player) -> None:
    def lit(*options: str) -> tuple[list[str], list[str]]:
        said = me.start("--size=1280x780", *options, blocks=[{"kind": "eq"}])
        return tiles(said), [b for b in me.buttons() if b in ("Scope", "Expand", "Shrink")]

    assert lit("--press=Tuner", "--escape")[0] == ["EQ"]
    wide = ("--press=Expand", "--play=.6")
    small = lit(*wide, "--escape", "--play=.6")
    assert small == lit()
    assert lit(*wide, "--escape", "--play=.6", "--escape", "--play=.6") == ([], small[1])


# ---- what moves, and no longer jumps (D-1079) ----


def caught(seen: Callable[[], np.ndarray], *ends: np.ndarray) -> np.ndarray:
    """A moment that's like neither of them: a busy computer may be too late for it at first."""
    for _ in range(5):
        way = seen()
        if min(np.abs(way - each).max() for each in ends) > 12:
            return way
    pytest.fail("It jumps.")


def test_a_theme_gives_way_to_the_next(me: Player) -> None:
    def seen(*options: str) -> np.ndarray:
        its = ("--press=Advanced", "--play=.5", *options)
        me.start("--size=1280x780", "--theme=Classic", *its, blocks=[GATE])
        return pixels(me.folder / "look.png")[:740].astype(int)

    before, after = seen(), seen("--press=Backline", "--play=1")
    way = caught(lambda: seen("--glimpse=Backline", "--play=.15"), before, after)
    low, high = np.minimum(before, after), np.maximum(before, after)
    between = (way >= low - 3) & (way <= high + 3)
    assert between.mean() > 0.99  # one picture over the other


@pytest.mark.parametrize("name", ["Advanced", "Sound card", "Tuner", "Global EQ", "New preset"])
def test_rivers_shape_goes_round_its_button_as_far_off_everywhere(me: Player, name: str) -> None:
    said = me.start(
        "--size=1280x780", "--theme=River", "--card", f"--press={name}", "--play=1", blocks=[GATE]
    )
    seen = pixels(me.folder / "look.png").mean(axis=2)
    parts = [p for p in said["parts"] if p["name"] == name and p["area"][1] < 20]  # type: ignore[attr-defined]
    x0, y0, x1, y1 = parts[0]["area"]
    end, middle = (y1 - y0) / 2, (y0 + y1) / 2
    for side, centre in ((-1, x0 + end), (1, x1 - end)):
        for angle in np.radians([10, 30, 45, 60, 80]):  # from its side to its top

            def at(off: float) -> float:
                far = end + off
                x, y = centre + side * far * np.cos(angle), middle - far * np.sin(angle)  # noqa: B023
                return float(seen[int(y), int(x)])

            assert at(2) > 45 > 38 > at(6)
    if name == "New preset":  # and its left side is one line, down to the list's round corner
        edge = [int((seen[y, 254:300] > 45).argmax()) for y in range(32, 100)]
        assert max(edge) - min(edge) <= 1


@pytest.mark.parametrize("name", ["Advanced", "Tuner", "Global EQ", "New preset"])
def test_in_classic_a_window_fades_in_and_leaves_nothing(me: Player, name: str) -> None:
    shut = whole(me, "Classic", "--play=.5")
    there = whole(me, "Classic", f"--press={name}", "--play=.5")
    caught(
        lambda: whole(me, "Classic", "--play=.5", f"--glimpse={name}", "--play=.01"), shut, there
    )
    close = "--press=New preset" if name == "New preset" else "--press=Close"
    gone = whole(me, "Classic", f"--press={name}", "--play=.5", close, "--play=.5")
    assert np.abs(shut - gone).max() <= 2


THREE = [GATE, DELAY, {"kind": "eq"}]  # at 166, 298 and 430 across


def middles(said: dict[str, object]) -> dict[str, float]:
    parts = said["parts"]
    its = [p for p in parts if p["is"] == "button" and p["area"][1] == 54]  # type: ignore[attr-defined]
    return {p["name"]: (p["area"][0] + p["area"][2]) / 2 for p in its}


@pytest.mark.parametrize("theme", ["Classic", "Backline", "River"])
def test_the_others_slide_out_of_the_way_of_a_block_that_is_dragged(me: Player, theme: str) -> None:
    def seen(*options: str) -> dict[str, object]:
        return me.start("--size=1280x780", f"--theme={theme}", *options, blocks=THREE)

    first = middles(seen())
    held = middles(seen("--hold=176,99,150", "--play=.5"))
    assert held["Noise gate"] == pytest.approx(166 + 150, abs=1)  # by where it was taken
    assert held["Delay"] == first["Noise gate"] and held["EQ"] == first["EQ"]
    for _ in range(5):
        way = middles(seen("--slide=176,99,150"))["Noise gate"]
        if first["Delay"] < way < held["Noise gate"]:
            break
    there = seen("--slide=176,99,150", "--play=.6")
    assert middles(there)["Noise gate"] == first["Delay"]
    assert [b["kind"] for b in there["rig"]["blocks"]] == ["delay", "gate", "eq"]  # type: ignore[index]


def test_rivers_tab_is_as_if_it_had_always_been_there_after_a_drag(me: Player) -> None:
    def seen(blocks: list[dict[str, object]], *options: str) -> np.ndarray:
        me.start("--size=1280x780", "--theme=River", *options, "--play=1", blocks=blocks)
        return pixels(me.folder / "look.png")[60:740].astype(int)

    after = seen([DELAY, GATE], "--press=Noise gate")
    there = seen([GATE, DELAY], "--press=Noise gate", "--slide=166,99,132")
    assert np.abs(after - there).max() <= 2


def test_rivers_eq_grows_in_one_go_with_its_tile_right_of_its_card(me: Player) -> None:
    """Left of its tile it rises over a long way while the card is narrow, and over a short one
    when it's wide. As the card's edge passes the tile it goes from the one to the other."""
    far = [GATE | {"on": False}, *[DELAY] * 3, {"kind": "eq"}]

    def rise(*options: str) -> int:
        """Where it is a little over the card's top."""
        shutil.rmtree(me.home, ignore_errors=True)  # it would stay large
        its = ("--press=EQ", "--play=1", *options)
        me.start("--size=1280x780", "--theme=River", *its, blocks=far)
        row = pixels(me.folder / "look.png")[178, 300:640].max(axis=1)
        return 300 + int(np.argmax(row > 50))

    narrow, wide = rise(), rise("--press=Expand", "--play=.8")
    assert wide - narrow > 60
    for k in range(20):  # back again, as it slows down there
        its = ("--press=Expand", "--play=.8", "--glimpse=Shrink", f"--play={0.28 + 0.01 * k}")
        if narrow + 15 < rise(*its) < wide - 15:
            return
    pytest.fail("It jumps.")
