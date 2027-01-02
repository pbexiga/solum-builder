"""Behind an open window it's blurred and faded, but not the top bar or the bottom line (D-1061)."""

from pathlib import Path

import numpy as np
import pytest
from PIL import Image

from tests.player.test_preset_window import Player
from tests.player.test_window import amp

BAR, CHAIN, FOOT = 54, 167, 742  # the top bar's end, the chain's, and where the bottom line begins


def pixels(path: Path) -> np.ndarray:
    """A PNG's, each its red, green and blue: 8 bits a colour, as the player writes it."""
    return np.asarray(Image.open(path).convert("RGB")).astype(int)


def picture(path: Path) -> np.ndarray:
    """How light each is."""
    return pixels(path).mean(axis=2)


def seen(me: Player, *press: str) -> np.ndarray:
    me.start("--size=1280x780", *press, "--play=.3", blocks=[amp()])
    return picture(me.folder / "look.png")


def edges(part: np.ndarray) -> float:
    return float(np.abs(np.diff(part, axis=1)).max())


@pytest.fixture
def me(tmp_path: Path) -> Player:
    return Player(tmp_path)


def test_behind_a_window_it_is_blurred_and_the_two_bars_are_not(me: Player) -> None:
    plain, behind = seen(me), seen(me, "--press=Advanced")
    left = slice(0, 360)  # clear of the window itself
    assert np.array_equal(plain[: BAR - 2, left], behind[: BAR - 2, left])
    chain = slice(BAR + 4, CHAIN - 4)
    assert edges(plain[chain, left]) > 100
    assert edges(behind[chain, left]) < 0.25 * edges(plain[chain, left])
    bottom = slice(FOOT + 4, None)  # its figures go on, so only as sharp, not the same
    assert edges(behind[bottom, left]) > 0.8 * edges(plain[bottom, left])


def test_adding_a_block_the_chain_stays_too(me: Player) -> None:
    plain, behind = seen(me), seen(me, "--press=Add a block")
    left = slice(0, 360)
    assert np.array_equal(plain[BAR : CHAIN - 4, left], behind[BAR : CHAIN - 4, left])
    middle = slice(CHAIN + 10, FOOT - 10)
    assert edges(behind[middle, left]) < 0.4 * edges(plain[middle, left])


def test_closed_everything_is_clear_again(me: Player) -> None:
    left = (slice(BAR, CHAIN - 4), slice(0, 360))
    assert np.array_equal(seen(me)[left], seen(me, "--press=Advanced", "--press=Close")[left])


def test_a_question_over_a_window_blurs_that_too(me: Player) -> None:
    save = ("--save", "--type=Name:Lead", "--press=Save")
    me.start(*save, blocks=[amp()])
    library = ("--press=Lead", "--press=Library...")
    over = (*library, "--press=Lead", "--press=Delete")
    top = (slice(95, 190), slice(200, 1080))  # the Library's, above the question
    assert edges(seen(me, *over)[top]) < 0.4 * edges(seen(me, *library)[top])


@pytest.mark.parametrize("name", ["Tuner", "Global EQ", "Sound card", "Advanced", "New preset"])
def test_its_button_is_lit_while_its_open(me: Player, name: str) -> None:
    def lit() -> bool:
        return any(p.get("lit") for p in me.parts if p["is"] == "button" and p["name"] == name)

    me.start(f"--press={name}", "--card", blocks=[amp()])
    assert lit()
    if name != "New preset":  # pressed beside it goes, and has no Close
        me.start(f"--press={name}", "--press=Close", "--card", blocks=[amp()])
        assert not lit()
