"""The built-in delay: its repeats against the same in Python, its Tails, and what's done to it
while it plays (D-1050)."""

from pathlib import Path

import numpy as np
import pytest

from solum.audio.render import RATE
from solum.realtime.native import Samples
from solum.simulate import Simulator
from tests.player.playing import clip, played
from tests.player.test_chain import amp, held, pedal, rig, steps
from tests.player.test_gate import SIZES, kept, loud, words
from tests.player.test_glass import pixels
from tests.player.test_pick import Stocked, files, last, me, shelf, ts  # noqa: F401
from tests.player.test_window import Json, assert_in_place, look

FIRST = {"time": 0.587, "note": 1, "repeats": 5, "tone": 8000, "mix": 30, "tails": 1}
BEATS = [1, 3 / 4, 1 / 2, 1 / 3]
PURE = 20000
FADE = RATE // 100
OVER = 3 * RATE // 100  # from one Time to another


def delay(**controls: float) -> Json:
    return {"kind": "delay", "controls": FIRST | {"note": 0} | controls}


def quiet(x: Samples, seconds: float) -> Samples:
    """It, and silence after it."""
    return np.concatenate([x, np.zeros(int(seconds * RATE))])


def repeats(x: Samples, apart: int, count: int, tone: float = PURE) -> Samples:
    """What's to be added to x at Mix's half: each softer and darker than the one before."""
    opens = 1 if tone >= PURE else 1 - np.exp(-2 * np.pi * tone / RATE)
    darker = opens * (1 - opens) ** np.arange(400)
    softer = 0 if count == 1 else 10 ** (-40 / count / 20)
    out, one = np.zeros(len(x)), x
    for _ in range(len(x) // apart):
        late = np.concatenate([np.zeros(apart), one[:-apart]])
        one = np.convolve(late, darker)[: len(x)] if tone < PURE else late
        out += one
        one = one * softer
    return out


def off(ours: Samples, theirs: Samples) -> float:
    return float(np.abs(ours - theirs).max() / np.abs(theirs).max())


# ---- its sound ----


@pytest.mark.parametrize(
    "time, note, count, tone",
    [(0.1, 0, 4, PURE), (0.1, 0, 1, PURE), (0.3, 0, 20, PURE), (0.1, 0, 6, 2000), (0.02, 3, 9, 800),
     *((0.24, note, 3, 8000) for note in range(1, 4))],
)  # fmt: skip
def test_each_repeat_is_softer_and_darker(
    time: float, note: int, count: int, tone: float, tmp_path: Path
) -> None:
    x = quiet(clip(), 1)
    its = delay(time=time, note=note, repeats=count, tone=tone, mix=50)
    plain = played(tmp_path, x, rig(tmp_path))
    apart = round(time * BEATS[note] * RATE)
    assert (
        off(played(tmp_path, x, rig(tmp_path, its)), plain + repeats(plain, apart, count, tone))
        < 1e-5
    )


def test_mix(tmp_path: Path) -> None:
    """Your playing is whole up to halfway, and gone at the top."""
    x = quiet(clip(), 0.5)
    plain = played(tmp_path, x, rig(tmp_path))
    added = repeats(plain, RATE // 10, 4)
    for mix, dry, wet in ((0, 1, 0), (30, 1, 0.6), (50, 1, 1), (75, 0.5, 1), (100, 0, 1)):
        ours = played(tmp_path, x, rig(tmp_path, delay(time=0.1, repeats=4, tone=PURE, mix=mix)))
        assert off(ours, dry * plain + wet * added) < 1e-5


def test_at_a_mix_of_nothing_it_isnt_there(tmp_path: Path) -> None:
    ours = played(tmp_path, clip(), rig(tmp_path, delay(mix=0)))
    assert np.array_equal(ours, played(tmp_path, clip(), rig(tmp_path)))


def test_it_never_runs_away(tmp_path: Path) -> None:
    """At its most repeats and shortest Time, with Time and Note turned all the while."""
    events = [{"at": 0.1 + 0.04 * k, "do": "turn", "block": 1, "control": k % 2,
               "to": k % 6 if k % 2 else 0.02 + 0.01 * (k % 7)} for k in range(40)]  # fmt: skip
    x = quiet(0.05 * held(), 6)
    its = delay(time=0.02, repeats=20, tone=PURE, mix=100)
    ours = played(tmp_path, x, rig(tmp_path, its, events=events))
    plain = played(tmp_path, x, rig(tmp_path))
    assert np.abs(ours).max() < np.abs(plain).max() / (1 - 10 ** (-2 / 20))
    assert np.abs(ours[-RATE // 10 :]).max() < 1e-4 * np.abs(ours).max()


@pytest.mark.parametrize("control, to", [(0, 0.137), (1, 2)])
def test_another_time_fades_over_with_no_pitch_bend(
    control: int, to: float, tmp_path: Path
) -> None:
    """A tone's repeats stay at its pitch while it goes over, and are then as if always so."""
    t = np.arange(RATE) / RATE
    x = 0.1 * np.sin(2 * np.pi * 440 * t)
    its = delay(time=0.1, repeats=1, tone=PURE, mix=100)
    event = {"at": 0.5, "do": "turn", "block": 1, "control": control, "to": to}
    ours = played(tmp_path, x, rig(tmp_path, its, events=[event]))
    plain = played(tmp_path, x, rig(tmp_path))
    assert steps(ours[RATE // 5 :]) < 1.05 * steps(plain)
    apart = round(to * RATE) if control == 0 else RATE // 20
    after = slice(RATE // 2 + OVER + 1, None)
    assert off(ours[after], repeats(plain, apart, 1)[after]) < 1e-5
    # all of it is that tone, louder or softer
    part = slice(RATE // 2, RATE // 2 + OVER)
    ramp = np.linspace(0, 1, OVER)
    tones = [f(2 * np.pi * 440 * t[part]) * g for f in (np.sin, np.cos) for g in (1, ramp)]
    fitted, *_ = np.linalg.lstsq(np.stack(tones, axis=1), ours[part], rcond=None)
    assert off(np.stack(tones, axis=1) @ fitted, ours[part]) < 1e-3


# ---- Tails ----


SWITCHED = RATE // 2  # when, in all of these
ITS = {"time": 0.1, "repeats": 8, "tone": PURE, "mix": 50}


def switched(folder: Path, *events: Json, x: Samples | None = None, **controls: float) -> Samples:
    its = delay(**(ITS | controls))
    return played(folder, held() if x is None else x, rig(folder, its, events=list(events)))


OFF = {"at": 0.5, "do": "on", "block": 1, "to": False}


def test_with_tails_it_rings_out_when_its_bypassed(tmp_path: Path) -> None:
    """Your playing goes on past it, and what it held goes on as if you had stopped."""
    ours = switched(tmp_path, OFF, x=quiet(held(), 1))
    plain = played(tmp_path, quiet(held(), 1), rig(tmp_path))
    stops = plain.copy()
    stops[SWITCHED : SWITCHED + FADE] *= 1 - np.arange(1, FADE + 1) / FADE
    stops[SWITCHED + FADE :] = 0
    assert off(ours, plain + repeats(stops, RATE // 10, 8)) < 1e-5
    assert loud((ours - plain)[SWITCHED + FADE : SWITCHED + RATE // 10]) > 0.1 * loud(plain[:RATE])


@pytest.mark.parametrize(
    "events",
    [[{"at": 0, "do": "turn", "block": 1, "control": 5, "to": 0}, OFF],
     [OFF | {"at": 0.45}, {"at": 0.5, "do": "turn", "block": 1, "control": 5, "to": 0}]],
    ids=["without tails", "tails off while it rings"],
)  # fmt: skip
def test_what_cuts_it(events: list[Json], tmp_path: Path) -> None:
    ours, plain = switched(tmp_path, *events), played(tmp_path, held(), rig(tmp_path))
    assert np.array_equal(ours[SWITCHED + FADE + 64 :], plain[SWITCHED + FADE + 64 :])
    assert loud((ours - plain)[SWITCHED - FADE : SWITCHED]) > 0.1 * loud(plain)
    assert steps(ours) < 1.05 * steps(switched(tmp_path))


@pytest.mark.parametrize("tails", [0, 1])
def test_on_again_nothing_old_comes_back(tails: int, tmp_path: Path) -> None:
    """After it was cut, or had rung out: what's heard is of what's played since."""
    x = np.concatenate([held()[:SWITCHED], np.zeros(3 * RATE), clip()])
    back = OFF | {"at": 3.4, "to": True}
    ours = switched(tmp_path, OFF, back, x=x, tails=tails, repeats=2)
    plain = played(tmp_path, x, rig(tmp_path))
    since = slice(int(3.4 * RATE), None)
    assert off(ours[since], plain[since] + repeats(plain[since], RATE // 10, 2)) < 1e-5
    before = slice(int(3.2 * RATE), int(3.4 * RATE))
    assert np.array_equal(ours[before], plain[before])


def test_bypassed_from_the_start_it_isnt_there(tmp_path: Path) -> None:
    for tails in (0, 1):
        its = delay(tails=tails) | {"on": False}
        ours = played(tmp_path, clip(), rig(tmp_path, its))
        assert np.array_equal(ours, played(tmp_path, clip(), rig(tmp_path)))


def test_moved_it_goes_on_repeating(tmp_path: Path) -> None:
    x = quiet(clip(), 0.5)
    event = {"at": 0.52, "do": "move", "block": 1, "to": 1}
    moved = played(tmp_path, x, rig(tmp_path, delay(**ITS), {"kind": "eq"}, events=[event]))
    still = played(tmp_path, x, rig(tmp_path, delay(**ITS), {"kind": "eq"}))
    end = slice(int(0.8 * RATE), None)
    assert loud(moved[end]) > 0.5 * loud(still[end]) > 0


# ---- in the chain ----


@pytest.mark.parametrize("low", [False, True])
def test_between_pedals_your_playing_goes_past_untouched(
    sim: Simulator, low: bool, tmp_path: Path
) -> None:
    """At the pedals' own rate, with nothing taken off the top; and its repeats are as loud."""
    options = ["--low-latency"] if low else []
    one, two = pedal(sim, "ts808", tmp_path), pedal(sim, "klon-centaur", tmp_path)
    plain = played(tmp_path, clip(), rig(tmp_path, one, two), *options)
    for its in (delay(mix=0), delay(time=2, mix=50), delay() | {"on": False}):
        ours = played(tmp_path, clip(), rig(tmp_path, one, its, two), *options)
        assert off(ours, plain) < 1e-6
    x, saver = quiet(clip(), 0.5), one | {"quality": "cpu saver"}
    its = delay(**(ITS | {"mix": 100, "repeats": 1}))
    late = played(tmp_path, x, rig(tmp_path, saver, its), *options)
    inside = played(tmp_path, x, rig(tmp_path, one, its, two | {"on": False}, one | {"on": False}),
                    *options)  # fmt: skip
    assert loud(inside) == pytest.approx(loud(late), rel=0.05)


@pytest.mark.parametrize(
    "what", ["added", "off", "on", "removed", "moved", "the pedal before it off", "the last off"]
)
def test_no_jump_when_its_changed_under_a_chord(sim: Simulator, what: str, tmp_path: Path) -> None:
    one, two = pedal(sim, "ts808", tmp_path), pedal(sim, "klon-centaur", tmp_path)
    its = delay(time=0.1)
    without, with_it = [one, two], [one, its, two]
    chain, event, after = {
        "added": (without, {"do": "add delay", "to": 1}, with_it),
        "off": (with_it, {"do": "on", "block": 2, "to": False}, without),
        "on": ([one, its | {"on": False}, two], {"do": "on", "block": 2, "to": True}, with_it),
        "removed": (with_it, {"do": "remove", "block": 2}, without),
        "moved": (with_it, {"do": "move", "block": 2, "to": 2}, [one, two, its]),
        "the pedal before it off": (
            with_it, {"do": "on", "block": 1, "to": False}, [one | {"on": False}, its, two]),
        "the last off": (
            with_it, {"do": "on", "block": 3, "to": False}, [one, its, two | {"on": False}]),
    }[what]  # fmt: skip
    x = held()
    ours = played(tmp_path, x, rig(tmp_path, *chain, events=[{"at": 0.3} | event]))
    ends = [played(tmp_path, x, rig(tmp_path, *c)) for c in (chain, after)]
    assert steps(ours) < 1.25 * max(steps(each) for each in ends)
    around = ours[int(0.28 * RATE) : int(0.4 * RATE)].reshape(-1, RATE // 50)
    assert np.sqrt((around**2).mean(axis=1)).min() > 0.4 * min(loud(each) for each in ends)


def test_the_same_on_any_number_of_cores_and_any_buffer(sim: Simulator, tmp_path: Path) -> None:
    one, two = pedal(sim, "ts808", tmp_path), pedal(sim, "klon-centaur", tmp_path)
    its = delay(time=0.05, mix=60)
    events = [{"at": 0.2, "do": "on", "block": 2, "to": False},
              {"at": 0.3, "do": "on", "block": 1, "to": False},
              {"at": 0.4, "do": "on", "block": 2, "to": True}]  # fmt: skip
    chain = rig(tmp_path, one, its, two, events=events)
    first = played(tmp_path, clip(), chain)
    assert np.abs(first - played(tmp_path, clip(), chain, "--cores=3")).max() < 1e-6
    still = rig(tmp_path, one, its, two)
    first = played(tmp_path, clip(), still)
    assert np.abs(first - played(tmp_path, clip(), still, "--buffer=37")).max() < 1e-6


def test_the_preset_has_all_of_it(tmp_path: Path) -> None:
    its = {"time": 0.32, "note": 1, "repeats": 7, "tone": 3000, "mix": 45, "tails": 0}
    assert kept(tmp_path, clip()[:64], delay(**its)) == pytest.approx(its)
    assert kept(tmp_path, clip()[:64], {"kind": "delay"}) == FIRST


# ---- Listen ----


LISTEN = {"at": 0.3, "do": "learn", "block": 1, "to": True}


def struck(*at: float, seconds: float = 4) -> Samples:
    """Muted strings, all six in 20 ms, over a little hiss."""
    noise = np.random.default_rng(2)
    x = 1e-4 * noise.standard_normal(int(seconds * RATE))
    t = np.arange(RATE // 8) / RATE
    for start in at:
        for string in range(6):
            begins = int((start + 0.004 * string) * RATE)
            hertz = 90 * 1.33**string
            thud = np.sin(2 * np.pi * hertz * t) + 0.5 * noise.standard_normal(len(t))
            x[begins : begins + len(t)] += 0.02 * thud * np.exp(-t / 0.02)
    return np.asarray(x)


@pytest.mark.parametrize("beat", [0.3, 0.507, 0.75])
def test_listen_takes_the_beat(beat: float, tmp_path: Path) -> None:
    x = struck(*(0.5 + beat * k for k in range(5)))
    now = kept(tmp_path, x, delay(note=1), events=[LISTEN])
    assert now["time"] == pytest.approx(beat, abs=0.004)
    assert now == FIRST | {"time": now["time"]}


def test_one_stroke_out_of_time_does_nothing(tmp_path: Path) -> None:
    x = struck(0.5, 1.0, 1.58, 2.0, 2.5)
    now = kept(tmp_path, x, delay(), events=[LISTEN])
    assert now["time"] == pytest.approx(0.5, abs=0.045)


def test_a_long_rest_begins_again(tmp_path: Path) -> None:
    x = struck(0.5, 0.9, *(4 + 0.4 * k for k in range(5)), seconds=6)
    assert kept(tmp_path, x, delay(), events=[LISTEN])["time"] == pytest.approx(0.4, abs=0.004)


@pytest.mark.parametrize("what", ["stopped", "off", "too few", "only hiss"])
def test_listen_given_up_changes_nothing(what: str, tmp_path: Path) -> None:
    events = [LISTEN]
    if what in ("stopped", "off"):
        to = {"do": "learn" if what == "stopped" else "on", "block": 1, "to": False}
        events.append({"at": 1.2} | to)
    count = {"too few": 4, "only hiss": 0}.get(what, 5)
    x = struck(*(0.5 + 0.4 * k for k in range(count)))
    assert kept(tmp_path, x, delay(), events=events)["time"] == FIRST["time"]


# ---- the window ----


CARD = "--press=Delay"


def place(folder: Path, control: str, *options: str) -> float:
    _, now = look(folder, [{"kind": "delay"}, amp()], CARD, *options)
    return float(now["blocks"][0]["controls"][control])


@pytest.mark.parametrize("size", SIZES)
def test_the_card_is_in_place(size: tuple[int, int], tmp_path: Path) -> None:
    """With nothing close to the footswitch."""
    parts, _ = look(tmp_path, [{"kind": "delay"}, amp()], CARD, "--size={}x{}".format(*size))
    assert_in_place(parts, *size)
    assert {"Time", "Repeats", "Tone", "Mix"} <= {p["name"] for p in parts if p["is"] == "knob"}
    said = words(parts)
    assert "102 BPM" in said and "440 ms apart" in said and "ring out" in said


@pytest.mark.parametrize(
    "typed, seconds",
    [("400", 0.4), ("400 ms", 0.4), ("1.5 s", 1.5), ("120 bpm", 0.5), ("5000", 2), ("9 s", 2),
     ("10 bpm", 2), ("1", 0.02), ("0 bpm", 0.587), ("fast", 0.587)],
)  # fmt: skip
def test_time_can_be_typed_and_never_past_its_ends(
    typed: str, seconds: float, tmp_path: Path
) -> None:
    assert place(tmp_path, "time", f"--figure=Time:{typed}") == pytest.approx(seconds)


def test_repeats_are_whole_and_twenty_at_most(tmp_path: Path) -> None:
    assert place(tmp_path, "repeats", "--figure=Repeats:7") == 7
    assert place(tmp_path, "repeats", "--figure=Repeats:99") == 20


def test_the_card_says_what_its_set_to(tmp_path: Path) -> None:
    its = [{"kind": "delay"}, amp()]
    parts, now = look(tmp_path, its, CARD, "--press=Tails", "--figure=Time:400")
    assert now["blocks"][0]["controls"]["tails"] == 0
    said = words(parts)
    assert "stops at once" in said and "150 BPM" in said and "300 ms apart" in said


@pytest.mark.parametrize("theme", ["Classic", "Backline", "River"])
def test_a_light_flashes_with_the_repeats(theme: str, tmp_path: Path) -> None:
    x = 64 if theme == "Backline" else 70

    def lit(play: float, seconds: float, on: bool = True) -> bool:
        its = delay(time=seconds, note=0) | {"on": on}
        look(tmp_path, [its, amp()], CARD, "--size=1280x780", f"--theme={theme}", f"--play={play}")
        rgb = pixels(tmp_path / "look.png")[421:427].astype(int)
        return bool(rgb[:, x - 3 : x + 3].max(axis=2).mean() > 150)

    assert lit(0.3, 0.1)  # too close to flash: it stays lit
    assert not lit(0.3, 0.1, on=False)
    seen = {lit(0.3 + 0.07 * k, 0.5) for k in range(8)}
    assert seen == {False, True}


def test_listen_on_the_card(tmp_path: Path) -> None:
    """The made-up card plays four notes a second."""
    blocks: list[Json] = [{"kind": "delay"}, amp()]
    parts, _ = look(tmp_path, blocks, "--card", CARD, "--press=Listen", "--play=.4")
    assert "Listening..." in {p["name"] for p in parts} and "of 5" in words(parts)
    parts, now = look(tmp_path, blocks, "--card", CARD, "--press=Listen", "--play=2.5")
    assert "Listen" in {p["name"] for p in parts}
    assert now["blocks"][0]["controls"]["time"] == pytest.approx(0.25, abs=0.002)
    # with no sound card it never hears anything: it gives up
    parts, now = look(tmp_path, blocks, CARD, "--press=Listen", "--play=2")
    assert "Listen" in {p["name"] for p in parts}
    assert now["blocks"][0]["controls"]["time"] == FIRST["time"]
    parts, _ = look(tmp_path, [{"kind": "delay", "on": False}, amp()], CARD)
    assert not next(p["enabled"] for p in parts if p["name"] == "Listen")


def test_chosen_by_ear_and_from_the_library(me: Stocked) -> None:  # noqa: F811
    add = ["--press=Add a block", "--press=Built in: EQ, gate, delay, reverb, no file", CARD]
    assert me.start(*add, blocks=[{"kind": "eq"}])["heard"] == ["EQ", "Delay"]
    assert me.start(*add, "--press=Cancel", blocks=[{"kind": "eq"}])["heard"] == ["EQ"]
    assert me.start(*add, "--press=Add", blocks=[{"kind": "eq"}])["heard"] == ["EQ", "Delay"]
    assert "Listen" in me.buttons() and last(me, "Save")["enabled"]
    said = me.start(*shelf("Built in"), CARD, "--press=Add", blocks=[{"kind": "eq"}])
    assert said["heard"] == ["EQ", "Delay"]
