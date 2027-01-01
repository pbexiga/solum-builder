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
