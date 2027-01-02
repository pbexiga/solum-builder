"""The *Sound card* window and the first start, on made-up sound cards (D-1058)."""

import json
import time
from pathlib import Path

import pytest

from tests.player.playing import SOMEONE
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


def lit(me: Player) -> set[str]:
    """Which of the page's buttons in a row are chosen."""
    return {p["name"] for p in me.parts if p["is"] == "button" and p.get("lit")}


def pick(where: str, what: str) -> list[str]:
    return [f"--pick={what}", f"--press={where}"]


def test_it_says_what_is_chosen(me: Player) -> None:
    start(me, EIGHT, OPEN)
    now = chosen(me)
    assert [now[name] for name in LISTS] == [
        "Another card", "Input 1", "Another card", "1 left, 2 right",
    ]  # fmt: skip
    assert {"64", "48", "Gain all the way down"} <= lit(me)
    assert {"32", "128", "256", "1024", "44.1", "88.2", "96"} <= set(me.buttons()) - lit(me)
    assert "Driver" not in now  # there's only one


def test_its_lists(me: Player) -> None:
    """One input; two outputs, or one."""
    said = start(me, EIGHT, OPEN, *(f"--press={name}" for name in LISTS))
    assert said["menus"] == [
        "One card|Another card*|Jack card",
        "|".join(f"Input {k}{'*' if k == 1 else ''}" for k in range(1, 9)),
        "One card|Another card*|Jack card",
        "1 left, 2 right*|3 left, 4 right|1 only|2 only|3 only|4 only",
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
          "--press=128")  # fmt: skip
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
        at = next(k for k, each in enumerate(said) if each.startswith("In "))
        return said[at : at + 3]

    assert delay() == ["In 1.3 ms", "Out 1.3 ms", "2.7 ms"]
    assert delay("--press=256") == ["In 5.3 ms", "Out 5.3 ms", "10.7 ms"]
    # twice the rate halves it, but for the way to 48 and back
    assert delay("--press=96")[2] == "1.4 ms"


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
    refused = ["--play=0.3", OPEN, "--press=1024"]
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
    ours = ("Play a test sound", "Gain all the way down", "By the meter", "Interface input level")
    page = [p for p in me.parts if p.get("title") in LISTS or p["name"] in ours]
    assert len(page) == 8
    page += [last, next(p for p in me.parts if p["name"] == "In")]
    assert_in_place(page, 1100, 670)


def test_the_two_ways_to_set_the_level(me: Player) -> None:
    """By the meter is 0 dBu; the other way has its own level again, another day too (D-1059)."""

    def level() -> float:
        return float(next(p["at"] for p in me.parts if p["name"] == "Interface input level"))

    start(me, EIGHT, OPEN)
    assert level() == 12.5
    start(me, OPEN, "--turn=Interface input level:9.5")
    start(me, OPEN, "--press=By the meter")
    assert level() == 0 and "By the meter" in lit(me) and not me.enabled("Interface input level")
    start(me, OPEN)
    assert level() == 0 and "By the meter" in lit(me)
    start(me, OPEN, "--press=Gain all the way down")
    assert level() == 9.5 and me.enabled("Interface input level")


def test_its_button_is_lit_while_it_is_open(me: Player) -> None:
    start(me, EIGHT, OPEN)
    assert "Sound card" in lit(me)
    start(me, OPEN, "--press=Close")
    assert "Sound card" not in lit(me) and "Close" not in me.buttons()


def test_a_first_start_takes_a_short_buffer(me: Player) -> None:
    assert start(me, "--first", "--play=0.3")["load"]["card"] == "48 kHz, 128 samples"


# ---- a microphone that would hear the speakers (D-1080) ----

OWN = "--own-speakers=One card"


def test_a_microphone_by_its_own_speakers_is_muted_until_the_person_says(me: Player) -> None:
    said = start(me, OWN, "--play=0.6")
    assert said["load"]["peak"] == 0 and {"Play anyway", "Muted"} <= set(me.buttons())
    said = start(me, OWN, "--play=0.3", "--press=Play anyway", "--play=0.6")
    assert said["load"]["peak"] > 0 and "Play anyway" not in me.buttons()
    said = start(me, OWN, "--play=0.6")
    assert said["load"]["peak"] > 0  # that pair isn't asked about again
    start(me, OWN, EIGHT, "--play=0.3")
    said = start(me, OWN, "--use-card=One card:64", "--play=0.6")
    assert said["load"]["peak"] == 0  # until there has been another


def test_it_plays_by_itself_with_another_card(me: Player) -> None:
    said = start(me, OWN, "--play=0.3", EIGHT, "--play=0.2", "--play=0.6")
    assert said["load"]["peak"] > 0 and "Play anyway" not in me.buttons()
    assert "Mute" in me.buttons()


def test_the_first_start_says_it_once_its_page_is_closed(me: Player) -> None:
    start(me, OWN, "--first", "--play=0.3")
    assert "Play anyway" not in me.buttons()
    said = start(me, OWN, "--first", "--play=0.3", "--press=Start playing", "--play=0.6")
    assert "Play anyway" in me.buttons() and said["load"]["peak"] == 0


@pytest.mark.parametrize(
    ("out", "into", "howls"),
    [
        ("analog-output-speaker", "analog-input-internal-mic", True),
        ("[Out] Speaker", "[In] Mic1", True),
        ("analog-output-headphones", "analog-input-internal-mic", False),
        ("analog-output-lineout", "analog-input-mic", False),
        ("analog-output-speaker", "analog-input-linein", False),
    ],
)
def test_linux_says_what_is_plugged_in(
    me: Player, monkeypatch: pytest.MonkeyPatch, out: str, into: str, howls: bool
) -> None:
    def said(port: str) -> str:
        return json.dumps([{"description": "One card", "active_port": port}])

    pactl = me.folder / "pactl"
    pactl.write_text(
        f"#!/bin/sh\ncase \"$*\" in *sinks) echo '{said(out)}';; *) echo '{said(into)}';; esac\n"
    )
    pactl.chmod(0o755)
    monkeypatch.setitem(SOMEONE, "PATH", f"{me.folder}:/usr/bin:/bin")
    start(me, "--play=0.3")
    assert ("Play anyway" in me.buttons()) == howls


def test_a_sound_server_that_hangs_doesnt_hold_the_window(
    me: Player, monkeypatch: pytest.MonkeyPatch
) -> None:
    pactl = me.folder / "pactl"
    pactl.write_text("#!/bin/sh\nexec sleep 20\n")
    pactl.chmod(0o755)
    monkeypatch.setitem(SOMEONE, "PATH", f"{me.folder}:/usr/bin:/bin")
    began = time.monotonic()
    start(me, "--play=0.3")
    assert time.monotonic() - began < 15
    assert "Play anyway" not in me.buttons()
