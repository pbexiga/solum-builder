"""Every colour in the window is its theme's, and another can be put on at any time (D-1063)."""

import re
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


def test_one_theme_is_nothing_to_pick(me: Player) -> None:
    me.start("--press=Advanced")
    assert "Classic" not in me.buttons()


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
