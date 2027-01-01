"""Behind an open window it's blurred and faded, but not the top bar or the bottom line (D-1061)."""

import struct
import zlib
from pathlib import Path

import numpy as np
import pytest

from tests.player.test_preset_window import Player
from tests.player.test_window import amp

BAR, CHAIN, FOOT = 54, 167, 742  # the top bar's end, the chain's, and where the bottom line begins


def pixels(path: Path) -> np.ndarray:
    """A PNG's, each its red, green and blue: 8 bits a colour, as the player writes it."""
    data, at, packed = path.read_bytes(), 8, b""
    wide = high = each = 0
    while at < len(data):
        size, kind = struct.unpack(">I4s", data[at : at + 8])
        body = data[at + 8 : at + 8 + size]
        if kind == b"IHDR":
            wide, high, depth, colours = struct.unpack(">IIBB", body[:10])
            assert depth == 8
            each = {2: 3, 6: 4}[colours]
        elif kind == b"IDAT":
            packed += body
        at += size + 12
    lines = np.frombuffer(zlib.decompress(packed), np.uint8).reshape(high, wide * each + 1)
    out = np.zeros((high, wide * each), int)
    for y, line in enumerate(lines):
        above = out[y - 1] if y else np.zeros(wide * each, int)
        row = line[1:].astype(int)
        if line[0] == 2:
            row = (row + above) % 256
        elif line[0]:
            for x in range(wide * each):
                left = row[x - each] if x >= each else 0
                corner = above[x - each] if x >= each else 0
                guess = left + above[x] - corner
                near = min((left, above[x], corner), key=lambda its: abs(guess - its))
                add = {1: left, 3: (left + above[x]) // 2, 4: near}[int(line[0])]
                row[x] = (row[x] + add) % 256
        out[y] = row
    return out.reshape(high, wide, each)[:, :, :3]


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
