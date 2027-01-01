"""The *Sound card* window and the first start, on made-up sound cards (D-1058)."""

from pathlib import Path

import pytest

from tests.player.test_preset_window import Player
from tests.player.test_window import Json, amp, assert_in_place

OPEN = "--press=Sound card"
EIGHT = "--use-card=Another card:64"
LISTS = ["Input", "Input channel", "Output", "Output channels"]


@pytest.fixture
def me(tmp_path: Path) -> Player:
    return Player(tmp_path / "me")


def start(me: Player, *options: str) -> Json:
    return me.start("--card", *options, blocks=[amp()])


def chosen(me: Player) -> dict[str, str]:
    """What each list says is chosen."""
    return {p["title"]: p["name"] for p in me.parts if p["is"] == "button" and "title" in p}


def pick(where: str, what: str) -> list[str]:
    return [f"--pick={what}", f"--press={where}"]


def test_it_says_what_is_chosen(me: Player) -> None:
    start(me, EIGHT, OPEN)
    now = chosen(me)
    assert [now[name] for name in LISTS] == [
        "Another card", "Input 1", "Another card", "1 left, 2 right",
    ]  # fmt: skip
    assert (now["Buffer"], now["Sample rate"]) == ("64 samples", "48 kHz")
    assert "Driver" not in now  # there's only one


def test_its_lists(me: Player) -> None:
    """One input; two outputs, or one."""
    said = start(me, EIGHT, OPEN, *(f"--press={name}" for name in (*LISTS, "Sample rate")))
    assert said["menus"] == [
        "One card|Another card*|Jack card",
        "|".join(f"Input {k}{'*' if k == 1 else ''}" for k in range(1, 9)),
        "One card|Another card*|Jack card",
        "1 left, 2 right*|3 left, 4 right|1 only|2 only|3 only|4 only",
        "44.1 kHz|48 kHz*|88.2 kHz|96 kHz",  # none the player can't use
    ]


def test_the_guitars_card_takes_the_speakers_along(me: Player) -> None:
    start(me, OPEN, *pick("Input", "Another card"))
    assert chosen(me)["Output"] == "Another card"
    # which can then be another
    said = start(me, OPEN, *pick("Output", "One card"), "--play=0.4")
    now = chosen(me)
    assert (now["Input"], now["Output"]) == ("Another card", "One card")
    assert said["load"]["peak"] > 0


def test_what_is_chosen_is_remembered(me: Player) -> None:
    start(me, EIGHT, OPEN, *pick("Input channel", "Input 3"),
          *pick("Output channels", "3 left, 4 right"),
          *pick("Buffer", "128 samples"))  # fmt: skip
    said = start(me, OPEN, "--play=0.4")
    now = chosen(me)
    assert now["Input channel"] == "Input 3"
    assert now["Output channels"] == "3 left, 4 right"
    assert said["load"]["card"] == "48 kHz, 128 samples"
    assert said["load"]["peak"] == said["load"]["right peak"] > 0


def test_one_output_has_all_of_it(me: Player) -> None:
    both = start(me, EIGHT, "--play=0.6")["load"]
    one = start(me, OPEN, *pick("Output channels", "2 only"), "--play=0.6")["load"]
    assert chosen(me)["Output channels"] == "2 only"
    assert one["peak"] == pytest.approx(both["peak"], rel=0.05)
    assert one["right peak"] == 0  # the card has no second


def test_one_output_and_then_another_card_is_two_again(me: Player) -> None:
    start(me, EIGHT, OPEN, *pick("Output channels", "2 only"), *pick("Input", "One card"))
    assert chosen(me)["Output channels"] == "1 left, 2 right"


def test_the_cards_delay_follows_what_is_chosen(me: Player) -> None:
    """Its two parts and their sum; the pedals' isn't in it."""

    def delay(*options: str) -> list[str]:
        start(me, EIGHT, OPEN, *options, "--play=0.4")
        said = [p["name"] for p in me.parts if p["is"] == "text"]
        at = next(k for k, each in enumerate(said) if each.startswith("Input  "))
        return said[at : at + 3]

    assert delay() == ["Input  1.3 ms", "Output  1.3 ms", "2.7 ms"]
    assert delay(*pick("Buffer", "256 samples")) == ["Input  5.3 ms", "Output  5.3 ms", "10.7 ms"]
    # twice the rate halves it, but for the way to 48 and back
    assert delay(*pick("Sample rate", "96 kHz"))[2] == "1.4 ms"


def test_jacks_names_in_plain_words(me: Player) -> None:
    said = start(me, "--use-card=Jack card:64", OPEN, "--press=Input channel")
    assert said["menus"] == ["Left*|Right|Input 3"]


def test_a_test_sound_is_heard_at_each_side(me: Player) -> None:
    quiet = ["--press=Mute", "--play=0.3", OPEN, "--press=Play a test sound"]
    first = start(me, *quiet, "--play=0.1")["load"]
    assert first["peak"] == pytest.approx(0.1, rel=0.05) and first["right peak"] == 0
    both = start(me, *quiet, "--play=0.9")["load"]
    assert both["right peak"] == pytest.approx(0.1, rel=0.05)


def test_a_card_that_is_missing_at_the_start_opens_it(me: Player) -> None:
    start(me, EIGHT, OPEN, *pick("Input channel", "Input 2"))
    start(me, "--without=Another card", "--play=0.3")
    gone = 'Sound card not found: "Another card". Plug it in, or choose another.'
    assert gone in me.words() and "Close" in me.buttons()
    now = chosen(me)
    assert (now["Input"], now["Input channel"]) == ("Another card", "Input 2")
    assert not me.enabled("Input 2")
    # back, or another chosen: it plays, and the words go
    said = start(me, "--without=Another card", "--play=0.3", "--plug=Another card", "--play=2.5")
    assert gone not in me.words() and said["load"]["peak"] > 0
    assert chosen(me)["Input channel"] == "Input 2"
    said = start(
        me, "--without=Another card", "--play=0.3", *pick("Input", "One card"), "--play=0.6"
    )
    assert gone not in me.words() and said["load"]["peak"] > 0


def test_what_cannot_be_opened_is_said_and_the_card_plays_on(me: Player) -> None:
    refused = ["--play=0.3", OPEN, *pick("Buffer", "1024 samples")]
    start(me, *refused)
    assert 'Can\'t open "One card" that way. Another program may be using it.' in me.words()
    load = start(me, *refused, "--play=2.5")["load"]
    assert load["card"] == "48 kHz, 64 samples" and load["peak"] > 0


def test_a_card_that_is_there_opens_nothing(me: Player) -> None:
    start(me, "--play=0.3")
    assert "Close" not in me.buttons()


def test_the_first_start_is_silent_until_start_playing(me: Player) -> None:
    said = start(me, "--first", "--play=0.6")
    assert "Start playing" in me.buttons() and "Close" not in me.buttons()
    assert said["load"]["peak"] == 0
    assert said["levels"]["guitar"] > 0.1  # its meter goes
    # it isn't over by closing the player
    said = start(
        me,
        "--first",
        "--play=0.3",
        *pick("Input", "Another card"),
        "--press=Start playing",
        "--play=0.6",
    )
    assert "Start playing" not in me.buttons()
    assert said["load"]["peak"] > 0
    said = start(me, "--first", "--play=0.6")
    assert "Start playing" not in me.buttons() and said["load"]["peak"] > 0
    start(me, "--first", OPEN)
    assert chosen(me)["Input"] == "Another card"


@pytest.mark.parametrize(
    "how", [["--first", "--play=0.3"], [EIGHT, OPEN], ["--without=One card", "--play=0.3"]]
)
def test_it_fits_the_smallest_window(me: Player, how: list[str]) -> None:
    start(me, *how, "--size=1100x670")
    last = next(p for p in me.parts if p["name"] in ("Close", "Start playing"))
    assert last["area"][3] < 670
    ours = (*LISTS, "Buffer", "Sample rate")
    page = [p for p in me.parts if p.get("title") in ours or p["name"] == "Play a test sound"]
    assert len(page) == 7
    page += [last, next(p for p in me.parts if p["name"] == "In")]
    assert_in_place(page, 1100, 670)
