"""The window's keys, and the window behind About that lists them (D-1081)."""

from pathlib import Path

import pytest

from tests.player.test_preset_window import Player, save_as
from tests.player.test_window import Json

GATE: Json = {"kind": "gate"}
EQ: Json = {"kind": "eq"}
DELAY: Json = {"kind": "delay"}
REVERB: Json = {"kind": "reverb"}
CHAIN = [GATE, EQ, DELAY, REVERB]


@pytest.fixture
def me(tmp_path: Path) -> Player:
    return Player(tmp_path / "me")


def keys(*pressed: str) -> list[str]:
    return [f"--key={each}" for each in pressed]


def is_open(me: Player, *options: str, blocks: list[Json] | None = None) -> str:
    """The block whose card is shown, told by a part only it has."""
    me.start(*options, "--play=.6", blocks=CHAIN if blocks is None else blocks)
    there = {p["name"] for p in me.parts}
    only = {
        "gate": "Threshold",
        "eq": "Expand",
        "delay": "Repeats",
        "reverb": "Pre-delay",
        "guitar": "Buffered",
    }
    found = [block for block, part in only.items() if part in there]
    assert len(found) == 1, (found, there)
    return found[0]


def on(said: Json) -> list[bool]:
    return [bool(each.get("on", True)) for each in said["rig"]["blocks"]]


def name(me: Player) -> str:
    """The preset's, in the top bar."""
    bar = [p for p in me.parts if p["is"] == "button" and p["area"][1] < 54]
    return str(min(bar, key=lambda p: p["area"][0])["name"])


# ---- the chain ----


@pytest.mark.parametrize(
    ("pressed", "block"),
    [
        (["cursor right"], "eq"),
        (["cursor right"] * 4, "guitar"),  # past the end
        (["cursor right"] * 5, "gate"),
        (["cursor left"], "guitar"),
        (["cursor left"] * 2, "reverb"),
        (["3"], "delay"),
        (["3", "0"], "guitar"),
        (["3", "7"], "delay"),  # there's no seventh
        (["3", "ctrl + 1"], "delay"),  # nor a ninth
        (["3", "escape", "cursor right"], "guitar"),
        (["3", "escape", "cursor left"], "guitar"),
    ],
)
def test_arrows_and_numbers_choose_a_block(me: Player, pressed: list[str], block: str) -> None:
    assert is_open(me, *keys(*pressed)) == block


def test_with_ctrl_the_numbers_go_on_from_nine(me: Player) -> None:
    many = [GATE] * 8 + [DELAY, EQ]
    assert is_open(me, *keys("ctrl + 1"), blocks=many) == "delay"
    assert is_open(me, *keys("ctrl + 2"), blocks=many) == "eq"


def test_choosing_changes_nothing_that_is_heard(me: Player) -> None:
    before = me.start(blocks=CHAIN)["rig"]
    walked = me.start(
        *keys("cursor right", "cursor up", "cursor down", "2", "cursor left"), blocks=CHAIN
    )
    assert walked["rig"] == before


def test_space_is_the_footswitch_of_the_block_chosen(me: Player) -> None:
    assert on(me.start(*keys("2", "spacebar"), blocks=CHAIN)) == [True, False, True, True]
    assert all(on(me.start(*keys("2", "spacebar", "spacebar"), blocks=CHAIN)))
    assert all(on(me.start(*keys("2", "escape", "spacebar"), blocks=CHAIN)))  # nothing is chosen
    assert all(on(me.start(*keys("0", "spacebar"), blocks=CHAIN)))  # the guitar has none


def test_held_down_it_switches_once_but_arrows_go_on(me: Player) -> None:
    assert on(me.start(*keys("2"), "--hold-key=spacebar", blocks=CHAIN)) == [
        True,
        False,
        True,
        True,
    ]
    assert is_open(me, "--hold-key=cursor right") == "reverb"


def test_delete_does_nothing(me: Player) -> None:
    said = me.start(*keys("2", "delete", "backspace"), blocks=CHAIN)
    assert len(said["rig"]["blocks"]) == 4


# ---- what opens ----


def test_m_mutes_and_plays_again(me: Player) -> None:
    def title(*pressed: str) -> str:
        me.start(*keys(*pressed), blocks=CHAIN)
        return next(each for each in me.buttons() if each in ("Mute", "Muted"))

    assert title("m") == "Muted"
    assert title("m", "m") == "Mute"


def test_t_and_g_open_their_window_and_close_it(me: Player) -> None:
    assert me.start(*keys("t"), blocks=CHAIN)["tuner"]["open"]
    assert not me.start(*keys("t", "t"), blocks=CHAIN)["tuner"]["open"]
    me.start(*keys("g"), blocks=CHAIN)
    assert "Close" in me.buttons()
    me.start(*keys("g", "g"), blocks=CHAIN)
    assert "Close" not in me.buttons()


@pytest.mark.parametrize(
    ("key", "there"),
    [
        ("a", "Pedal:"),
        ("l", "Cabs"),
        ("ctrl + O", "Library..."),
        ("ctrl + S", "Group"),
        ("ctrl + shift + S", "Group"),
    ],
)
def test_what_else_a_key_opens(me: Player, key: str, there: str) -> None:
    me.start(blocks=CHAIN)
    shut = me.buttons()
    me.start(*keys(key), blocks=CHAIN)
    opened = me.buttons()
    assert not any(each.startswith(there) for each in shut)
    titles = [str(p.get("title", "")) for p in me.parts]
    assert any(each.startswith(there) for each in opened + titles)


@pytest.mark.parametrize("window", ["Tuner", "Global EQ", "Advanced", "Sound card"])
def test_with_a_window_open_the_keys_leave_the_rest_alone(me: Player, window: str) -> None:
    open_it = ["--card", f"--press={window}"]
    before = me.start(*open_it, blocks=CHAIN)
    shown = me.buttons()
    after = me.start(
        *open_it, *keys("spacebar", "m", "3", "cursor right", "l", "a", "ctrl + N"), blocks=CHAIN
    )
    assert after["rig"] == before["rig"]
    assert me.buttons() == shown


# ---- presets ----


@pytest.fixture
def three(me: Player) -> Player:
    """Lead and Rhythm in no group, Ambient in one; Rhythm is playing."""
    me.start(*save_as("Ambient"), blocks=[GATE])
    for name, before in (("Lead", "Ambient"), ("Rhythm", "Lead")):
        me.start(f"--press={before}", "--press=Save as...", f"--type=Name:{name}", "--press=Save")
    (me.presets / "Live").mkdir()
    (me.presets / "Ambient.solumpreset").rename(me.presets / "Live" / "Ambient.solumpreset")
    return me


@pytest.mark.parametrize(
    ("pressed", "playing"),
    [
        (["page up"], "Lead"),
        (["page down"], "Ambient"),
        (["page down"] * 2, "Lead"),
        (["page down"] * 3, "Rhythm"),
        (["page up"] * 2, "Ambient"),
    ],
)
def test_page_up_and_down_go_round_the_presets(
    three: Player, pressed: list[str], playing: str
) -> None:
    three.start(*keys(*pressed))
    assert name(three) == playing


def test_from_a_new_preset_they_begin_at_an_end(three: Player) -> None:
    for key, first in (("page down", "Lead"), ("page up", "Ambient")):
        three.start(*keys("ctrl + N"))
        assert name(three) == "New preset"
        three.start(*keys("ctrl + N", key))
        assert name(three) == first


@pytest.mark.parametrize("key", ["page up", "page down", "ctrl + N"])
def test_what_is_not_saved_is_asked_about_first(three: Player, key: str) -> None:
    changed = ["--turn=Threshold:-50", *keys(key)]
    said = three.start(*changed)
    assert {"Save", "Don't save", "Cancel"} <= set(three.buttons())
    assert name(three) == "Rhythm"
    three.start(*changed, "--press=Cancel")
    assert name(three) == "Rhythm" and three.enabled("Save")
    assert three.start(*changed, *keys(key))["rig"] == said["rig"]  # asked once
    three.start(*changed, "--press=Don't save")
    assert name(three) != "Rhythm"


def test_one_preset_alone_stays(me: Player) -> None:
    me.start(*save_as("Lead"), blocks=[GATE])
    me.start("--turn=Threshold:-50", *keys("page down"))
    assert name(me) == "Lead" and "Don't save" not in me.buttons()


# ---- About ----


def test_about_has_the_version_the_licence_and_every_key(me: Player) -> None:
    me.start("--press=Advanced", "--press=About")
    words = me.words()
    assert "0.1.0" in words and "solum-engine 1." in words
    assert "no warranty" in words
    links = {"solumfx.com", "github.com/pbexiga/solum-builder", "AGPL-3.0", "Names and logo"}
    assert links | {"Guide"} <= set(me.buttons())
    for key in ("1 to 8", "Space", "Esc", "Page Up, Page Down"):
        assert key in words
    me.start("--press=Advanced", "--press=About", "--press=Close")
    assert "CPU saver" in me.buttons()  # back to Advanced
