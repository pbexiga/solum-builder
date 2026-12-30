"""Several cores for one chain, what it costs, and what's done when it's too much (D-1035,
D-1036)."""

import json
import re
from pathlib import Path

import numpy as np
import pytest

from solum.simulate import Simulator
from tests.player.playing import cab, run
from tests.player.test_chain import amp as amp_block
from tests.player.test_chain import clip, held, pedal, played, rig, speaker
from tests.player.test_preset_window import Player
from tests.player.test_window import Json, amp, assert_in_place, look_at, names

ROUNDING = 1e-7  # of full scale: the amp's own, in smaller pieces


# ---- the same sound ----


@pytest.mark.parametrize("buffer", [16, 32, 64, 100, 128, 1024])
def test_several_cores_give_the_same_sound(sim: Simulator, buffer: int, tmp_path: Path) -> None:
    blocks = [pedal(sim, name, tmp_path) for name in ("klon-centaur", "ts808", "proco-rat")]
    chain = rig(tmp_path, *blocks, amp_block(output=-6), speaker(tmp_path))
    size = f"--buffer={buffer}"
    one = played(tmp_path, clip(), chain, size)
    assert np.abs(one).max() > 0.001
    for cores in (2, 3):
        ours = played(tmp_path, clip(), chain, size, f"--cores={cores}")
        assert np.abs(ours - one).max() < ROUNDING


def test_pedals_alone_are_the_same_to_the_last_bit(sim: Simulator, tmp_path: Path) -> None:
    chain = rig(tmp_path, *(pedal(sim, name, tmp_path) for name in ("ts808", "boss-ds1")))
    one = played(tmp_path, clip(), chain)
    assert np.array_equal(played(tmp_path, clip(), chain, "--cores=3"), one)


def test_changes_while_it_plays_are_the_same_on_several_cores(
    sim: Simulator, tmp_path: Path
) -> None:
    ts, klon = pedal(sim, "ts808", tmp_path), pedal(sim, "klon-centaur", tmp_path)
    rat = pedal(sim, "proco-rat", tmp_path)
    events: list[Json] = [
        {"at": 0.2, "do": "on", "block": 1, "to": False},
        {"at": 0.3, "do": "replace", "block": 2, "to": rat["file"]},
        {"at": 0.3, "do": "move", "block": 1, "to": 1},
        {"at": 0.4, "do": "add eq", "to": 0},
        {"at": 0.5, "do": "remove", "block": 2},
        {"at": 0.6, "do": "on", "block": 1, "to": True},
    ]
    chain = rig(tmp_path, ts, klon, events=events)
    one = played(tmp_path, held(), chain)
    # what's switched off hears silence from a piece's end, and a piece is smaller on several
    assert (
        np.abs(played(tmp_path, held(), chain, "--cores=3") - one).max() < 1e-3 * np.abs(one).max()
    )


# ---- what it would take ----


def would_take(chain: str, folder: Path, *options: str) -> int:
    (folder / "none.wav").write_bytes(cab(48000))
    done = run(str(folder / "none.wav"), str(folder / "out.wav"), chain, "--would-take", *options)
    assert done.returncode == 0, done.stderr
    found = re.search(r"would take (\d+) %", done.stdout)
    assert found is not None, done.stdout
    return int(found[1])


def test_a_chain_is_timed_before_it_is_played(sim: Simulator, tmp_path: Path) -> None:
    """Only what holds on any computer: more takes longer, and two cores less than one."""
    bd2 = pedal(sim, "boss-bd2-aion", tmp_path)
    one = would_take(rig(tmp_path, bd2), tmp_path)
    four = rig(tmp_path, *[bd2] * 4)
    alone, shared = would_take(four, tmp_path), would_take(four, tmp_path, "--cores=2")
    assert 0 < one < alone
    assert shared < alone
    assert would_take(rig(tmp_path), tmp_path) == 0


# ---- how it's going ----


def after(folder: Path, *loads: str) -> Json:
    said: Json = look_at(folder, [amp()], *(f"--load={each}" for each in loads))["load"]
    return said


@pytest.mark.parametrize(
    ("loads", "warning"),
    [
        (["0.6:3"], ""),
        (["0.9:0.1", "0.3:1"], "Nearly full"),
        (["0.9:0.1", "0.3:4"], ""),  # it goes back by itself
        (["1.2:0.002", "0.3:1"], "Breaking up"),
        (["1.2:0.002", "0.3:4"], ""),
    ],
)
def test_the_load_warns(loads: list[str], warning: str, tmp_path: Path) -> None:
    load = after(tmp_path, *loads)
    assert (load["warning"], load["too much"]) == (warning, False)


def test_it_stops_when_it_breaks_up_without_a_pause(tmp_path: Path) -> None:
    """A tenth of a second of it."""
    assert not after(tmp_path, "1.3:0.05")["too much"]
    assert after(tmp_path, "1.3:0.12")["too much"]


def test_it_stops_when_it_crackles_on(tmp_path: Path) -> None:
    """Three late buffers a second, for three seconds."""
    second = ["1.2:0.004", "0.5:0.996"]
    assert not after(tmp_path, *second * 2, "0.5:2")["too much"]
    assert after(tmp_path, *second * 3)["too much"]


def test_one_hiccup_does_not_stop_it(tmp_path: Path) -> None:
    """The computer looked elsewhere for a while: ten buffers, or one of half a second."""
    assert not after(tmp_path, "0.5:1", "3:0.0133", "0.5:3")["too much"]
    assert not after(tmp_path, "0.5:1", "400:0.001", "0.5:3")["too much"]


@pytest.mark.parametrize(
    ("loads", "cores"),
    [
        (["0.4:3"], 1),
        (["0.6:0.01"], 2),
        (["0.6:0.01", "0.4:20"], 2),
        (["0.6:0.01", "0.2:4"], 2),
        (["0.6:0.01", "0.2:6"], 1),
        (["0.6:0.001", "0.8:0.001"], 3),
        (["0.8:0.01", "0.4:6"], 2),
    ],
)
def test_the_cores_are_as_many_as_it_needs(loads: list[str], cores: int, tmp_path: Path) -> None:
    assert after(tmp_path, *loads)["using"] == cores


# ---- at a sound card, a made-up one ----


def test_it_plays_at_the_card_and_stops_when_told(sim: Simulator, tmp_path: Path) -> None:
    blocks = [pedal(sim, "ts808", tmp_path), amp()]
    load = look_at(tmp_path, blocks, "--card", "--play=0.6")["load"]
    assert load["buffer"] == 64
    assert load["card"] == "48 kHz, 64 samples"
    assert load["now"] > 0
    assert load["peak"] > 0.001
    muted = look_at(tmp_path, blocks, "--card", "--press=Mute", "--play=0.3")["load"]
    assert muted["peak"] == 0


def test_a_core_without_real_time_priority_is_not_used(tmp_path: Path) -> None:
    """There's none to be had where the tests run."""
    said = look_at(tmp_path, [amp()], "--card", "--press=Advanced", "--press=Two", "--play=0.5")
    assert (said["load"]["ready"], said["load"]["using"]) == (0, 1)
    assert (said["load"]["shown"], said["load"]["refused"]) == ("1 core", True)
    assert "it stays on one" in " ".join(names(said["parts"], "text"))
    options = ("--any-priority", "--press=Advanced", "--press=Two", "--play=0.5")
    said = look_at(tmp_path, [amp()], "--card", *options)
    assert (said["load"]["ready"], said["load"]["using"]) == (2, 2)
    assert (said["load"]["shown"], said["load"]["refused"]) == ("2 cores", False)
    assert "Now using two" in " ".join(names(said["parts"], "text"))


def test_too_much_silences_the_card_until_it_plays_again(tmp_path: Path) -> None:
    much = ("--card", "--play=0.2", "--load=1.3:0.2")
    stopped = look_at(tmp_path, [amp()], *much, "--play=0.3")["load"]
    assert stopped["too much"]
    assert stopped["peak"] == 0
    # half a second unheard first
    again = look_at(tmp_path, [amp()], *much, "--press=Play again", "--play=1")["load"]
    assert not again["too much"]
    assert again["peak"] > 0


def test_another_card_plays_on(sim: Simulator, tmp_path: Path) -> None:
    """And one that was chosen after it was too much starts it again."""
    blocks = [pedal(sim, "ts808", tmp_path), amp()]
    change = ("--use-card=Another card:128", "--play=0.8")
    for before in ((), ("--load=1.3:0.2",)):
        said = look_at(tmp_path, blocks, "--card", "--play=0.2", *before, *change)
        assert (said["load"]["buffer"], said["load"]["too much"]) == (128, False)
        assert said["load"]["peak"] > 0
        assert "Play again" not in names(said["parts"], "button")


# ---- in the window ----


@pytest.fixture
def me(tmp_path: Path) -> Player:
    return Player(tmp_path / "me")


def test_when_it_is_too_much_it_says_so_and_plays_again(
    sim: Simulator, me: Player, tmp_path: Path
) -> None:
    blocks = [pedal(sim, "ts808", tmp_path), amp()]
    much = "--load=1.3:0.2"
    said = me.start(much, blocks=blocks)
    assert said["load"]["warning"] == "Too much"
    assert "breaking up" in me.words()
    assert {"Play again", "Sound card...", "CPU saver"} <= set(me.buttons())
    assert "Muted" in me.buttons()

    said = me.start(much, "--press=Play again", blocks=blocks)
    assert not said["load"]["too much"]
    assert "Play again" not in me.buttons()
    assert "Mute" in me.buttons()

    said = me.start(much, "--press=CPU saver", blocks=blocks)
    assert said["rig"]["quality"] == "cpu saver"
    assert not said["load"]["too much"]


def test_nothing_is_offered_that_would_not_help(me: Player) -> None:
    me.start("--load=1.3:0.2", blocks=[amp()])
    assert "Play again" in me.buttons()
    assert "CPU saver" not in me.buttons()


SAVE = ("--press=Save", "--type=Name:Heavy", "--press=Save")


@pytest.fixture
def heavy(sim: Simulator, me: Player, tmp_path: Path) -> Player:
    """Someone with a preset called Heavy, with a pedal that has a quality of its own."""
    block = pedal(sim, "ts808", tmp_path) | {"quality": "high fidelity"}
    me.start(*SAVE, blocks=[block, amp()])
    assert me.files() == ["Heavy.solumpreset"]
    return me


def opened(me: Player, *then: str, takes: str = "1.18,0.8") -> Json:
    (me.home / "look.settings").unlink()  # or it'd be open from the start
    return me.start(f"--would-take={takes}", "--press=New preset", "--press=Heavy", *then)


def test_a_preset_that_will_not_keep_up_asks_first(heavy: Player) -> None:
    assert opened(heavy)["heard"] == []
    assert "118 %" in heavy.words()
    assert "80 %" in heavy.words()
    assert opened(heavy, "--press=Cancel")["heard"] == []


def test_a_preset_can_be_loaded_all_the_same(heavy: Player) -> None:
    said = opened(heavy, "--press=Load anyway")
    assert len(said["heard"]) == 2
    assert said["rig"]["quality"] == "high fidelity"


def test_a_preset_loaded_in_cpu_saver_has_every_pedal_in_it(heavy: Player) -> None:
    said = opened(heavy, "--press=Load in CPU saver")
    assert said["rig"]["quality"] == "cpu saver"
    assert said["rig"]["blocks"][0]["quality"] == "default"
    assert heavy.enabled("Save")  # it isn't as it was saved


def test_a_preset_that_keeps_up_just_opens(heavy: Player) -> None:
    assert len(opened(heavy, takes="0.95")["heard"]) == 2


def test_advanced_sets_the_whole_chain(sim: Simulator, me: Player, tmp_path: Path) -> None:
    own = pedal(sim, "ts808", tmp_path) | {"quality": "high fidelity"}
    blocks = [own, pedal(sim, "proco-rat", tmp_path)]
    said = me.start("--press=Advanced", "--press=CPU saver", blocks=blocks)
    assert_in_place([p for p in me.parts if p["name"] == "Close"], 1280, 780)
    assert said["rig"]["quality"] == "cpu saver"
    said = me.start("--press=Advanced", "--press=All back to default", blocks=blocks)
    assert [block["quality"] for block in said["rig"]["blocks"]] == ["default", "default"]
    assert "All back to default" not in me.buttons()


def test_advanced_sets_each_pedal(sim: Simulator, me: Player, tmp_path: Path) -> None:
    ts, rat = pedal(sim, "ts808", tmp_path), pedal(sim, "proco-rat", tmp_path)
    press = ("--press=Advanced", "--press=ProCo Rat: CPU saver")
    said = me.start(*press, blocks=[ts, {"kind": "eq"}, rat])
    first, _, last = said["rig"]["blocks"]
    assert (first["quality"], last["quality"]) == ("default", "cpu saver")
    assert said["rig"]["quality"] == "high fidelity"
    assert "All back to default" in me.buttons()
    # the rest of a long list is scrolled to, and works
    said = me.start(*press, blocks=[ts] * 9 + [rat])
    assert [block["quality"] for block in said["rig"]["blocks"]] == ["default"] * 9 + ["cpu saver"]
    me.start("--press=Advanced", blocks=[{"kind": "eq"}])
    assert "There's no pedal in the chain." in me.words()


def test_the_cores_chosen_are_remembered(me: Player) -> None:
    assert me.start("--press=Advanced", "--press=One")["load"]["cores"] == 1
    assert me.start("--load=0.9:1")["load"]["using"] == 1
    assert {"Automatic", "One"} <= set(names(me.start("--press=Advanced")["parts"], "button"))
    assert me.start("--press=Advanced", "--press=Automatic")["load"]["cores"] == 0


def test_low_latency_is_on_until_its_turned_off_and_remembered(
    sim: Simulator, me: Player, tmp_path: Path
) -> None:
    blocks = [pedal(sim, "ts808", tmp_path)]
    me.start("--press=Advanced", blocks=blocks)
    [box] = [part for part in me.parts if part["name"] == "Low latency"]
    assert box["lit"] and "A row adds 0.06 ms" in me.words()
    me.start("--press=Advanced", "--press=Low latency", blocks=blocks)
    assert "A row adds 0.65 ms" in me.words()
    me.start("--press=Delay", "--press=Details", blocks=blocks)
    assert "0.65 ms" in me.words() and "Low latency, in Advanced" in me.words()


def test_delay_says_where_it_comes_from(sim: Simulator, tmp_path: Path) -> None:
    """The card's two parts, the chain's and what they come to; with the details, each block's."""
    ts, rat = pedal(sim, "ts808", tmp_path), pedal(sim, "proco-rat", tmp_path)
    blocks = [ts, rat, rat | {"quality": "cpu saver"}, ts, ts | {"on": False}, rat | {"out": True},
              {"kind": "eq"}, {"kind": "pedal", "file": "gone.solum"},
              amp() | {"on": False}]  # fmt: skip

    def said(*options: str) -> list[str]:
        parts = look_at(tmp_path, blocks, *options)["parts"]
        assert_in_place([part for part in parts if part["name"] in ("Details", "Less")], 1280, 780)
        words = names(parts, "text")
        first = words.index("Sound card, in")
        return words[first : first + 2 * (4 + len(blocks))]

    sums = ["1.33 ms", "1.33 ms", "0.12 ms", "2.79 ms"]
    assert said("--card", "--play=0.2", "--press=Delay")[1:8:2] == sums
    assert said("--press=Delay")[1:8:2] == ["-", "-", "0.12 ms", "0.12 ms"]
    details = said("--card", "--play=0.2", "--press=Delay", "--press=Details")[1::2]
    each = ["0.06 ms", "Shared", "0 ms", "0.06 ms", "Bypassed", "Taken out", "0 ms", "Not found",
            "Bypassed"]  # fmt: skip
    assert details == [*sums, *each]


def test_what_cannot_be_played_costs_nothing(tmp_path: Path) -> None:
    gone = {"kind": "pedal", "file": str(tmp_path / "gone.solum")}
    (tmp_path / "rig.json").write_text(json.dumps({"blocks": [gone]}))
    assert would_take(f"--rig={tmp_path}/rig.json", tmp_path) <= 1
