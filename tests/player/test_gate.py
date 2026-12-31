"""The noise gate and the EQ's level: what's heard, Learn, and where they're chosen (D-1048,
D-1049)."""

import json
import math
from pathlib import Path

import numpy as np
import pytest

from solum.audio.render import RATE, full_scale_volts
from solum.realtime.native import Samples
from solum.simulate import Simulator
from tests.player.playing import INTERFACE, assert_same, clip, played
from tests.player.test_chain import OUT, amp, guitar, held, pedal, rig, speaker, steps
from tests.player.test_pick import Stocked, block, files, last, me, shelf, ts  # noqa: F401
from tests.player.test_preset import unpacked
from tests.player.test_window import Json, assert_in_place, look, look_at

LOUD = ["fuzz-face", "boss-ds1", "big-muff-pi-v3"]
FIRST = {"classic": 0, "threshold": -68, "decay": 0.2, "classic threshold": -45,
         "classic decay": 0.2}  # fmt: skip
CARD = "--press=Noise gate"


def gate(**controls: float) -> Json:
    """`classic_threshold` for "classic threshold"."""
    return {"kind": "gate", "controls": {k.replace("_", " "): v for k, v in controls.items()}}


def hiss(seconds: float, db: float) -> Samples:
    """Its loudness in dB under the gate's full scale."""
    noise = np.random.default_rng(1).standard_normal(int(seconds * RATE))
    return np.asarray(10 ** (db / 20) * OUT / full_scale_volts(INTERFACE) * noise)


def note(hertz: float, seconds: float, falls: float) -> Samples:
    t = np.arange(int(seconds * RATE)) / RATE
    k = np.arange(1, 9)[:, None]
    parts = np.sin(2 * np.pi * hertz * k * t) / k * np.exp(-t * (falls + k))
    return np.asarray(0.2 * parts.sum(axis=0))


def notes() -> Samples:
    """One at a quarter of a second, one at a second and a quarter, and hiss all the while."""
    x = np.zeros(int(2.25 * RATE))
    for at in (RATE // 4, RATE + RATE // 4):
        x[at : at + RATE] += note(110, 1, 12)
    return np.asarray(x + hiss(2.25, -90))


def loud(y: Samples) -> float:
    """Without what stands still: the made-up amp gives some at rest."""
    return float(np.std(y))


# ---- what's heard ----


@pytest.mark.parametrize("after", [False, True])
def test_the_hiss_of_a_loud_chain_is_gone_and_the_notes_stay(
    sim: Simulator, tmp_path: Path, after: bool
) -> None:
    pedals = [pedal(sim, name, tmp_path) for name in LOUD]
    rest = [amp(output=-20), speaker(tmp_path)] if after else []
    without = played(tmp_path, notes(), rig(tmp_path, *pedals, *rest))
    ours = played(tmp_path, notes(), rig(tmp_path, *pedals, gate(decay=0.05), *rest))
    rings = slice(int(0.37 * RATE), int(0.5 * RATE))  # past what the cab still has of the opening
    rests = slice(int(1.05 * RATE), int(1.24 * RATE))
    assert loud(without[rests]) > 0.01 * loud(without[rings])  # there was some
    assert loud(ours[rests]) < 1e-4 * loud(without[rests])
    assert loud(ours[rings] - without[rings]) < 1e-3 * loud(without[rings])


@pytest.mark.parametrize("classic", [0, 1])
def test_it_opens_in_a_millisecond_and_leaves_the_note_alone(classic: int, tmp_path: Path) -> None:
    x = np.concatenate([np.zeros(RATE // 4), 5 * held()[RATE // 4 : RATE]])
    ours = played(tmp_path, x, rig(tmp_path, gate(classic=classic)))
    plain = played(tmp_path, x, rig(tmp_path))
    opened = RATE // 4 + RATE // 500
    assert np.array_equal(ours[opened:], plain[opened:])


def test_it_closes_evenly_in_decibels_in_the_decays_time(tmp_path: Path) -> None:
    """Told to close under a held chord: 45 dB down halfway, 90 at the end, then nothing."""
    events = [{"at": 0.5, "do": "turn", "block": 1, "control": 1, "to": 0}]
    settings = gate(threshold=-60, decay=0.4)
    ours = played(tmp_path, held(), rig(tmp_path, settings, events=events))
    plain = played(tmp_path, held(), rig(tmp_path))
    for part, down in ((0.25, 22.5), (0.5, 45), (0.75, 67.5)):
        at = RATE // 2 + int(0.4 * part * RATE)
        near = slice(at - RATE // 200, at + RATE // 200)
        assert 20 * math.log10(loud(plain[near]) / loud(ours[near])) == pytest.approx(down, abs=1)
    assert not ours[int(0.91 * RATE) :].any()
    assert steps(ours) <= 1.02 * steps(plain)


@pytest.mark.parametrize("hertz", [62, 82, 110, 330])
def test_a_dying_note_doesnt_make_it_flutter(hertz: float, tmp_path: Path) -> None:
    """With the threshold Learn finds it opens once for a note."""
    x = np.concatenate([np.zeros(RATE // 4), note(hertz, 2.75, 4)]) + hiss(3, -90)
    learned = learn(tmp_path, hiss(3, -90))
    ours = played(tmp_path, x, rig(tmp_path, gate(threshold=learned, decay=0.02)))
    silent = np.abs(ours[: len(ours) // 480 * 480].reshape(-1, 480)).max(axis=1) == 0
    assert silent[0] and silent[-1]
    assert np.count_nonzero(np.diff(silent.astype(int)) == -1) == 1


def test_it_goes_by_the_guitar_or_by_what_reaches_it(tmp_path: Path) -> None:
    """After 18 dB more, hiss that a gate on the guitar shuts out opens a classic one."""
    x, louder = hiss(1, -75), {"kind": "eq", "controls": {"level": 18}}
    same = {"threshold": -55, "classic_threshold": -55}
    assert not played(tmp_path, x, rig(tmp_path, louder, gate(classic=0, **same))).any()
    ours = played(tmp_path, x, rig(tmp_path, louder, gate(classic=1, **same)))
    assert np.array_equal(
        ours[RATE // 10 :], played(tmp_path, x, rig(tmp_path, louder))[RATE // 10 :]
    )


@pytest.mark.parametrize("low", [False, True])
def test_between_pedals_it_changes_neither_sound_nor_delay(
    sim: Simulator, low: bool, tmp_path: Path
) -> None:
    """Open all the while, it isn't there: no way down and up, beside a saver either."""
    options = ["--low-latency"] if low else []
    first, second = pedal(sim, "ts808", tmp_path), pedal(sim, "klon-centaur", tmp_path)
    saver = {"quality": "cpu saver"}
    for a, b in ((first, second), (first | saver, second), (first, second | saver)):
        ours = played(tmp_path, held(), rig(tmp_path, a, gate(threshold=-100), b), *options)
        plain = played(tmp_path, held(), rig(tmp_path, a, b), *options)
        assert np.abs(ours - plain)[RATE // 4 :].max() < 1e-4 * np.abs(plain).max()


@pytest.mark.parametrize(
    "what", ["added", "off", "on", "removed", "moved", "other way", "the pedal before it off"]
)
def test_no_jump_when_its_changed_under_a_chord(sim: Simulator, what: str, tmp_path: Path) -> None:
    one, two = pedal(sim, "ts808", tmp_path), pedal(sim, "klon-centaur", tmp_path)
    its = gate(threshold=-80, classic_threshold=-80)
    chain, event = {
        "added": ([one, two], {"do": "add gate", "to": 1}),
        "off": ([one, its, two], {"do": "on", "block": 2, "to": False}),
        "on": ([one, its | {"on": False}, two], {"do": "on", "block": 2, "to": True}),
        "removed": ([one, its, two], {"do": "remove", "block": 2}),
        "moved": ([one, its, two], {"do": "move", "block": 2, "to": 2}),
        "other way": ([one, its, two], {"do": "turn", "block": 2, "control": 0, "to": 1}),
        "the pedal before it off": ([one, its, two], {"do": "on", "block": 1, "to": False}),
    }[what]
    ours = played(tmp_path, held(), rig(tmp_path, *chain, events=[{"at": 0.5} | event]))
    plain = played(tmp_path, held(), rig(tmp_path, one, two))
    ends = plain
    if what == "the pedal before it off":
        ends = played(tmp_path, held(), rig(tmp_path, one | {"on": False}, its, two))
    assert steps(ours) < 1.15 * max(steps(plain), steps(ends))
    end = slice(-RATE // 5, None)
    assert np.abs(ours[end] - ends[end]).max() < 0.02 * np.abs(ends).max()
    around = ours[RATE // 2 - RATE // 50 : RATE // 2 + RATE // 10].reshape(-1, RATE // 50)
    assert np.sqrt((around**2).mean(axis=1)).min() > 0.5 * loud(ends[end])


@pytest.mark.parametrize("classic", [0, 1])
def test_the_same_on_any_number_of_cores_and_any_buffer(
    sim: Simulator, classic: int, tmp_path: Path
) -> None:
    one, two = pedal(sim, "ts808", tmp_path), pedal(sim, "klon-centaur", tmp_path)
    events = [{"at": 0.4, "do": "on", "block": 1, "to": False},
              {"at": 0.6, "do": "turn", "block": 2, "control": 0, "to": 1 - classic}]  # fmt: skip
    chain = rig(tmp_path, one, gate(classic=classic, decay=0.03), two, events=events)
    first = played(tmp_path, notes(), chain)
    assert np.abs(first - played(tmp_path, notes(), chain, "--cores=3")).max() < 1e-6
    still = rig(tmp_path, one, gate(classic=classic, decay=0.03), two)
    first = played(tmp_path, notes(), still)
    assert np.abs(first - played(tmp_path, notes(), still, "--buffer=37")).max() < 1e-6


# ---- Learn ----


def kept(folder: Path, x: Samples, *blocks: Json, events: list[Json] | None = None) -> Json:
    """The controls of the first block, as the player saves them after `x`."""
    path = folder / "kept.solumpreset"
    played(folder, x, rig(folder, *blocks, events=events), f"--save={path}")
    out: Json = unpacked(path)[0]["blocks"][0]["controls"]
    return out


def learn(folder: Path, x: Samples) -> float:
    now = kept(folder, x, gate(), events=[{"at": 0.3, "do": "learn", "block": 1, "to": True}])
    return float(now["threshold"])


@pytest.mark.parametrize("db", [-95, -70])
def test_learn_puts_the_threshold_just_above_the_noise(db: float, tmp_path: Path) -> None:
    x = hiss(3, db)
    loudest = 20 * math.log10(np.abs(x).max() * full_scale_volts(INTERFACE) / OUT)
    found = learn(tmp_path, x)
    assert loudest + 1 < found < loudest + 4
    assert not played(tmp_path, x, rig(tmp_path, gate(threshold=found))).any()


def test_learn_is_for_the_way_it_goes_now(tmp_path: Path) -> None:
    event = {"at": 0.3, "do": "learn", "block": 1, "to": True}
    now = kept(tmp_path, hiss(3, -80), gate(classic=1), events=[event])
    assert now["threshold"] == -68 and -72 < now["classic threshold"] < -60


@pytest.mark.parametrize("what", ["stopped", "off", "taken out", "the other way", "too short"])
def test_learn_given_up_changes_nothing(what: str, tmp_path: Path) -> None:
    event = {
        "stopped": {"do": "learn", "block": 1, "to": False},
        "off": {"do": "on", "block": 1, "to": False},
        "taken out": {"do": "out", "block": 1, "to": True},
        "the other way": {"do": "turn", "block": 1, "control": 0, "to": 1},
        "too short": {"do": "volume", "to": 0},
    }[what]
    events = [{"at": 0.3, "do": "learn", "block": 1, "to": True}, {"at": 1} | event]
    x = hiss(2 if what == "too short" else 3, -80)
    now = kept(tmp_path, x, gate(), events=events)
    assert now == FIRST | {"classic": int(what == "the other way")}


# ---- the preset, and the EQ's level ----


def test_the_preset_has_both_ways(tmp_path: Path) -> None:
    its = {"classic": 1, "threshold": -61.5, "decay": 0.05, "classic threshold": -30,
           "classic decay": 1.5}  # fmt: skip
    assert kept(tmp_path, clip()[:64], {"kind": "gate", "controls": its}) == pytest.approx(its)
    assert kept(tmp_path, clip()[:64], {"kind": "gate"}) == FIRST


@pytest.mark.parametrize("db", [-18, 6])
def test_the_eqs_level_is_a_volume(db: float, tmp_path: Path) -> None:
    ours = played(tmp_path, clip(), rig(tmp_path, {"kind": "eq", "controls": {"level": db}}))
    assert_same(ours, guitar() / OUT * 10 ** (db / 20))


def test_a_preset_from_before_the_level_sounds_the_same(tmp_path: Path) -> None:
    before = {"low db": 3, "high cut": 9000}
    ours = played(tmp_path, clip(), rig(tmp_path, {"kind": "eq", "controls": before}))
    with_it = {"kind": "eq", "controls": before | {"level": 0}}
    assert np.array_equal(ours, played(tmp_path, clip(), rig(tmp_path, with_it)))
    assert kept(tmp_path, clip()[:64], {"kind": "eq", "controls": before})["level"] == 0


def test_tried_one_after_the_other_and_given_up(tmp_path: Path) -> None:
    """The EQ's place is the gate's next, and Cancel leaves neither."""
    tries = [{"at": 0.5 + 0.2 * k, "do": "try", "to": to} for k, to in enumerate(("eq", "gate"))]
    for end in ("keep", "give up"):
        ours = played(tmp_path, held(), rig(tmp_path, events=[*tries, {"at": 0.9, "do": end}]))
        plain = played(tmp_path, held(), rig(tmp_path))
        assert steps(ours) < 1.15 * steps(plain)
        assert np.abs(ours - plain)[-RATE // 5 :].max() < 1e-6


# ---- the window ----


SIZES = [(1280, 780), (1100, 670), (1920, 1080)]


def words(parts: list[Json]) -> str:
    return " ".join(p["name"] for p in parts if p["is"] == "text")


@pytest.mark.parametrize("size", SIZES)
def test_the_cards_are_in_place(size: tuple[int, int], tmp_path: Path) -> None:
    sized = "--size={}x{}".format(*size)
    for its in (gate(), gate(classic=1)):
        parts, _ = look(tmp_path, [its, amp()], CARD, sized)
        assert_in_place(parts, *size)
        assert {"Threshold", "Decay"} <= {p["name"] for p in parts if p["is"] == "knob"}
    parts, _ = look(tmp_path, [{"kind": "eq"}, amp()], "--press=EQ", sized)
    assert_in_place(parts, *size)
    assert "Level" in {p["name"] for p in parts if p["is"] == "knob"}


def test_the_knobs_are_those_of_the_way_it_goes(tmp_path: Path) -> None:
    flip = "--press=Classic"
    turns = ["--turn=Threshold:-50", flip, "--turn=Threshold:-20", "--turn=Decay:1"]
    parts, now = look(tmp_path, [gate(), amp()], CARD, *turns)
    assert "the sound that reaches it" in words(parts)
    its = now["blocks"][0]["controls"]
    assert its == pytest.approx(
        FIRST | {"classic": 1, "threshold": -50, "classic threshold": -20, "classic decay": 1}
    )
    parts, _ = look(tmp_path, [gate(), amp()], CARD, *turns, flip)
    assert next(p["at"] for p in parts if p["name"] == "Threshold") == pytest.approx(-50)
    assert "your guitar" in words(parts)


def test_learn_on_the_card(tmp_path: Path) -> None:
    blocks, card = [gate(), amp()], ["--card", CARD]
    parts, _ = look(tmp_path, blocks, *card, "--press=Learn", "--play=.5")
    assert "Listening..." in {p["name"] for p in parts} and "Keep the strings muted." in words(
        parts
    )
    parts, now = look(tmp_path, blocks, *card, "--press=Learn", "--play=3")
    assert "Learn" in {p["name"] for p in parts}
    assert now["blocks"][0]["controls"]["threshold"] > -30  # the made-up card plays loud notes
    shown = next(p["at"] for p in parts if p["name"] == "Threshold")
    assert shown == pytest.approx(now["blocks"][0]["controls"]["threshold"])
    # with no sound card it never hears anything: it gives up
    parts, now = look(tmp_path, blocks, CARD, "--press=Learn", "--play=2")
    assert "Learn" in {p["name"] for p in parts} and now["blocks"][0]["controls"] == FIRST


def test_off_it_says_so_and_cant_learn(tmp_path: Path) -> None:
    parts, _ = look(tmp_path, [gate() | {"on": False}, amp()], CARD)
    assert "Off" in words(parts)
    assert not next(p["enabled"] for p in parts if p["name"] == "Learn")


ADD = ["--press=Add a block", "--press=Built in: EQ, noise gate, delay, no file needed"]


def test_chosen_by_ear(me: Stocked, ts: list[Json], files: dict[str, Path]) -> None:  # noqa: F811
    chain = [*ts, block("amp", files["amp"])]
    name, plexi = me.start(blocks=chain)["heard"]
    me.start(*ADD, blocks=chain)
    assert not me.enabled("Add") and "From a file..." not in me.buttons()
    assert me.start(*ADD, "--press=EQ", blocks=chain)["heard"] == [name, "EQ", plexi]
    both = [*ADD, "--press=EQ", CARD]
    assert me.start(*both, blocks=chain)["heard"] == [name, "Noise gate", plexi]
    assert me.start(*both, "--press=Cancel", blocks=chain)["heard"] == [name, plexi]
    said = me.start(*both, "--press=Add", blocks=chain)
    assert said["heard"] == [name, "Noise gate", plexi]
    assert "Cancel" not in me.buttons() and "Learn" in me.buttons()  # it's open
    assert last(me, "Save")["enabled"]


def test_sixteen_at_most(me: Stocked) -> None:  # noqa: F811
    me.start(*ADD, blocks=[{"kind": "eq"}] * 16)
    assert "the most there can be" in me.words()


def test_from_the_library(me: Stocked, ts: list[Json], files: dict[str, Path]) -> None:  # noqa: F811
    chain = [*ts, block("amp", files["amp"])]
    me.start(*shelf("Built in"), blocks=chain)
    assert not me.enabled("Add")
    assert not {"Import...", "Rename...", "Delete", "Export..."} & set(me.buttons())
    said = me.start(*shelf("Built in"), CARD, "--press=Add", blocks=chain)
    assert [each["kind"] for each in said["rig"]["blocks"]] == ["pedal", "gate", "amp"]
    assert "Close" not in me.buttons()
    me.start(*shelf("Built in"), "--press=Pedals", blocks=chain)  # and back to a shelf
    assert "Import..." in me.buttons()


def test_a_gates_menu_has_nothing_about_files(tmp_path: Path) -> None:
    said = look_at(tmp_path, [gate(), amp()], CARD, "--menu=Noise gate")
    assert "Duplicate" in json.dumps(said["menus"]) and "Replace" not in json.dumps(said["menus"])
