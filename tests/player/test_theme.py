"""Every colour in the window is its theme's, and another can be put on at any time (D-1063).
Backline: where its boxes are and how they move (D-1067, D-1068)."""

import re
import shutil
from pathlib import Path

import numpy as np
import pytest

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
        if kind == "button" and name in ("Classic", "Backline"):  # the picker's pictures of them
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

GATE, DELAY = ({"kind": "gate"}, {"kind": "delay"})  # two cards that need no file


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


def test_every_card_has_wear_of_its_own(me: Player, tmp_path: Path) -> None:
    """Two amps the same but for their names; and none of it in the scope's graph."""
    twin = Path(shutil.copy(amp()["file"], tmp_path / "twin.nam"))

    def seen(theme: str, file: str) -> np.ndarray:
        blocks = [GATE, {**amp(), "file": file}]
        me.start("--size=1280x780", f"--theme={theme}", "--play=.5", blocks=blocks)
        return pixels(me.folder / "look.png").astype(int)

    def others(theme: str) -> int:
        """Under their names."""
        one, other = seen(theme, amp()["file"]), seen(theme, str(twin))
        return int((np.abs(one - other)[612:736, 30:610].max(axis=2) > 8).sum())

    assert others("Classic") == 0
    assert others("Backline") > 300
    scope = seen("Backline", amp()["file"])
    assert (seen("Backline", amp()["file"])[612:736] == scope[612:736]).all()  # always the same
    assert scope[226:345, 775:1225].max() < 100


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


HANGS = ["Global EQ", "Advanced", "Tuner"]


def whole(me: Player, *options: str) -> np.ndarray:
    """The window without its top bar, and without what it says it costs."""
    me.start("--size=1280x780", "--theme=Backline", *options, blocks=[GATE])
    return pixels(me.folder / "look.png")[60:740].astype(int)


@pytest.mark.parametrize("name", HANGS)
def test_what_hangs_from_the_top_bar_comes_down(me: Player, name: str) -> None:
    there = whole(me, f"--press={name}", "--play=.8")
    for _ in range(5):  # a busy computer may be too late to catch it
        way = whole(me, f"--glimpse={name}", "--play=.1")
        foot = [(each[:, 900:1200].max(axis=2) > 70).sum() for each in (way, there)]
        if np.abs(way - there).max() > 50 and foot[0] != foot[1]:
            return
    pytest.fail("It jumps.")


@pytest.mark.parametrize("name", HANGS)
def test_what_hung_there_leaves_nothing_behind(me: Player, name: str) -> None:
    shut = whole(me, "--play=.6")
    gone = whole(me, f"--press={name}", "--play=.5", "--press=Close", "--play=.8")
    assert np.abs(shut - gone).max() <= 2


# ---- Esc ----


def tiles(said: dict[str, object]) -> list[str]:
    """Those lit in the chain."""
    parts = said["parts"]
    return [p["name"] for p in parts if p.get("lit") and p["area"][1] == 54]  # type: ignore[attr-defined]


@pytest.mark.parametrize("theme", ["Classic", "Backline"])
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
