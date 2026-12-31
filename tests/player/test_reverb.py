"""The built-in reverb: how each type dies away, its own knobs, and what's done to it while it plays
(D-1051)."""

from functools import cache
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
import pytest

from solum.audio.render import RATE
from solum.realtime.native import Samples
from solum.simulate import Simulator
from tests.player.playing import INTERFACE, clip, played, run
from tests.player.test_chain import amp, held, pedal, rig, speaker, steps
from tests.player.test_delay import off, quiet
from tests.player.test_gate import SIZES, kept, loud, words
from tests.player.test_pick import Stocked, block, files, last, me, shelf, ts  # noqa: F401
from tests.player.test_window import Json, assert_in_place, look

TYPES = ["room", "hall", "church", "plate", "spring", "wash"]
OWN = {"room": (0.5, 6000, 0.005), "hall": (2.2, 5000, 0.025), "plate": (1.2, 6000, 0.01),
       "church": (5, 4000, 0.04), "spring": (2, 6000, 0), "wash": (7, 0, 0.02)}  # fmt: skip
FIRST = {
    "type": 3,
    "mix": 20,
    "tails": 1,
    "swell": 0.6,
    "motion": 35,
    "springs": 0,
    "dwell": 30,
} | {
    f"{name} {knob}": at
    for name, own in OWN.items()
    for knob, at in zip(("decay", "tone", "pre-delay"), own, strict=True)
}
NO_TONE = 20000
CLICK = RATE // 100


def reverb(kind: str = "plate", **controls: float) -> Json:
    """`decay`, `tone` and `pre` are that type's own."""
    own = {"decay": "decay", "tone": "tone", "pre": "pre-delay"}
    named = {f"{kind} {own[k]}" if k in own else k: v for k, v in controls.items()}
    return {"kind": "reverb", "controls": {"type": TYPES.index(kind)} | named}


@cache
def click(kind: str, seconds: float, **controls: float) -> Samples:
    """What a click gives, the reverb alone."""
    x = np.zeros(CLICK + int(seconds * RATE))
    x[CLICK] = 0.5
    with TemporaryDirectory() as folder:
        its = reverb(kind, **({"mix": 100} | controls))
        return played(Path(folder), x, rig(Path(folder), its))[CLICK:]


def band(x: Samples, hertz: float) -> Samples:
    """About an octave of it, by a filter that rings for no longer than it must."""
    f = np.maximum(np.fft.rfftfreq(2 * len(x), 1 / RATE), 1)
    part = np.fft.rfft(x, 2 * len(x)) * np.exp(-0.5 * (np.log2(f / hertz) / 0.3) ** 2)
    return np.asarray(np.fft.irfft(part)[: len(x)])


def decay(x: Samples) -> float:
    """Seconds to fall 60 dB, from how it falls between 5 and 35."""
    left = np.cumsum(x[::-1] ** 2)[::-1]
    db = 10 * np.log10(left / left[0] + 1e-30)
    part = slice(int(np.argmax(db < -5)), int(np.argmax(db < -35)))
    return float(-60 / np.polyfit(np.arange(len(x))[part] / RATE, db[part], 1)[0])


def peak_at(x: Samples) -> float:
    """Seconds until it's loudest, over a tenth of a second."""
    wide = RATE // 10
    energy = np.convolve(x**2, np.ones(wide) / wide)[wide - 1 :]
    return float(np.argmax(energy[: len(x) - wide]) / RATE)


# ---- its sound ----


@pytest.mark.parametrize("kind", TYPES)
@pytest.mark.parametrize("seconds", [0.5, 1.2, 5, 10])
def test_decay_is_what_its_set_to(kind: str, seconds: float) -> None:
    tone = 0 if kind == "wash" else NO_TONE
    x = click(kind, 1.3 * seconds + 0.5, decay=seconds, tone=tone, swell=0, pre=0)
    # half a second is only a few times round the longest lines
    few = seconds < 1 and kind in ("church", "wash")
    assert decay(band(x, 500)) == pytest.approx(seconds, rel=0.2 if few else 0.1)


@pytest.mark.parametrize("kind", TYPES[:5])
def test_the_treble_dies_faster_as_tone_goes_down(kind: str) -> None:
    """At Tone, in about half the time."""
    found = [
        decay(band(click(kind, 3, decay=2, tone=t, pre=0), 3000)) for t in (NO_TONE, 3000, 800)
    ]
    assert found[0] > 1.4 * found[1] > 1.4 * 1.4 * found[2]
    assert found[1] == pytest.approx(1, rel=0.25)


def test_the_washs_tone_lifts_and_lowers_its_upper_mids() -> None:
    low, flat, high = (click("wash", 4, decay=3, tone=t) for t in (-9, 0, 9))
    for hertz, by in ((2500, 9), (200, 1)):
        up, down = (
            20 * np.log10(loud(band(x, hertz)) / loud(band(flat, hertz))) for x in (high, low)
        )
        assert up == pytest.approx(-down, abs=0.5)
        assert up > 7 if by == 9 else up < 1.5
    assert decay(band(high, 2500)) == pytest.approx(decay(band(low, 2500)), rel=0.05)


def scale() -> Samples:
    """Notes from all over the neck, so that no type is lucky with a few."""
    t = np.arange(RATE // 8) / RATE
    k = np.arange(1, 13)[:, None]
    notes = []
    for hertz in 82.4 * 2 ** (np.arange(0, 40, 2) / 12):
        parts = np.sin(2 * np.pi * hertz * k * t) / k * np.exp(-t * (6 + 2 * k))
        notes.append(parts.sum(axis=0))
    return np.asarray(0.05 * np.concatenate(notes))


def test_every_type_is_as_loud(tmp_path: Path) -> None:
    """With its first settings, and at other Decays."""
    x = quiet(scale(), 5)
    found = {}
    for kind in TYPES:
        for seconds in (OWN[kind][0], 0.5, 4):
            y = played(tmp_path, x, rig(tmp_path, reverb(kind, mix=100, decay=seconds)))
            found[kind, seconds] = 20 * np.log10(loud(y) / loud(x))
    middle = np.median(list(found.values()))
    assert all(abs(v - middle) < 2.5 for v in found.values())


@pytest.mark.parametrize("kind", TYPES)
def test_pre_delay_is_right_to_the_sample(kind: str) -> None:
    none, late = (click(kind, 1, pre=p, swell=0, motion=0) for p in (0, 0.137))
    first = [int(np.argmax(np.abs(x) > 1e-7)) for x in (none, late)]
    # a plate has no first echo that stands still: its lines have moved a little by then
    assert first[1] - first[0] == pytest.approx(
        round(0.137 * RATE), abs=10 if kind == "plate" else 0
    )
    assert first[0] < 0.06 * RATE


def test_swell_is_how_long_it_takes_to_come_up() -> None:
    assert peak_at(click("plate", 1)) < 0.06
    assert peak_at(click("wash", 4, swell=0, decay=3)) < 0.15
    found = [peak_at(click("wash", 6, swell=s, decay=3)) for s in (0.3, 1, 2)]
    assert found == pytest.approx([0.3, 1, 2], abs=0.35)
    assert found == sorted(found)
    slow = click("wash", 6, swell=2, decay=3)  # no attack of its own
    assert loud(slow[: RATE // 5]) < 0.1 * loud(slow[RATE * 3 // 2 : RATE * 2])


@pytest.mark.parametrize("springs", [1, 2])
def test_more_springs_die_as_slowly_and_are_as_loud(springs: int, tmp_path: Path) -> None:
    x = click("spring", 3, springs=springs, decay=2, tone=NO_TONE)
    assert decay(band(x, 500)) == pytest.approx(2, rel=0.1)
    y = quiet(scale(), 3)
    two, more = (played(tmp_path, y, rig(tmp_path, reverb("spring", mix=100, springs=s)))
                 for s in (0, springs))  # fmt: skip
    assert loud(more) == pytest.approx(loud(two), rel=0.2)
    assert loud(more - two) > 0.5 * loud(two)


def test_dwell_drives_the_springs(tmp_path: Path) -> None:
    """More harmonics, however quiet the amp before it is, and about as loud."""
    x = 0.1 * np.sin(2 * np.pi * 220 * np.arange(2 * RATE) / RATE)

    def harmonics(dwell: float, level: float) -> float:
        its = reverb("spring", mix=100, dwell=dwell)
        y = played(tmp_path, level * x, rig(tmp_path, its))[RATE:]
        power = np.abs(np.fft.rfft(y * np.hanning(RATE)))
        return float(power[655:666].max() / power[215:226].max())

    assert harmonics(100, 1) > 5 * harmonics(0, 1)
    assert harmonics(100, 0.01) == pytest.approx(harmonics(100, 1), rel=0.02)
    y = quiet(scale(), 3)
    soft, hard = (loud(played(tmp_path, y, rig(tmp_path, reverb("spring", mix=100, dwell=d))))
                  for d in (0, 100))  # fmt: skip
    assert hard == pytest.approx(soft, rel=0.35)


def test_motion_moves_the_wash() -> None:
    """A held tone wavers with it, and hardly without."""
    t = np.arange(6 * RATE) / RATE
    x = 0.1 * np.sin(2 * np.pi * 880 * t)

    def wavers(motion: float) -> float:
        with TemporaryDirectory() as name:
            its = reverb("wash", mix=100, motion=motion, swell=0, decay=2)
            y = played(Path(name), x, rig(Path(name), its))[3 * RATE :]
        level = np.sqrt((y.reshape(-1, RATE // 20) ** 2).mean(axis=1))
        return float(level.std() / level.mean())

    assert wavers(100) > 2 * wavers(0)


@pytest.mark.parametrize("kind", TYPES)
def test_no_tone_rings_out_of_the_tail(kind: str) -> None:
    """Its strongest one over what's around it, against what noise that dies as fast has."""

    def ring(y: Samples) -> float:
        out, n = [], RATE // 4
        for at in range(int(0.3 * RATE), int(1.6 * RATE), n // 2):
            part = y[at : at + n] * 10 ** (3 * np.arange(n) / RATE / 2) * np.hanning(n)
            power = np.abs(np.fft.rfft(part, 4 * n)[200:4000]) ** 2
            around = np.convolve(power, np.ones(201) / 201, "same")
            out.append(10 * np.log10((power / around)[100:-100].max()))
        return float(np.mean(out))

    tone = 0 if kind == "wash" else NO_TONE
    noise = np.random.default_rng(1).standard_normal(3 * RATE)
    assert ring(click(kind, 3, decay=2, tone=tone, swell=0)) < 4 + ring(
        noise * 10 ** (-3 * np.arange(3 * RATE) / RATE / 2)
    )


@pytest.mark.parametrize("kind", TYPES)
def test_it_never_grows(kind: str, tmp_path: Path) -> None:
    """At its longest, with all of that type's knobs turned all the while."""
    k = TYPES.index(kind)
    others = [(5, 0, 2), (6, 0, 100)] if kind == "spring" else [(3, 0, 2), (4, 0, 100)]
    ends = [(7 + 3 * k, 0.2, 10), (8 + 3 * k, *((-9, 9) if kind == "wash" else (500, NO_TONE))),
            (9 + 3 * k, 0, 0.2), *others]  # fmt: skip
    events = [{"at": 0.2 + 0.05 * j, "do": "turn", "block": 1, "control": ends[j % 5][0],
               "to": ends[j % 5][1 + j // 5 % 2]} for j in range(30)]  # fmt: skip
    events.append({"at": 1.8, "do": "turn", "block": 1, "control": 7 + 3 * k, "to": 10})
    x = quiet(0.1 * held(), 10)
    y = played(tmp_path, x, rig(tmp_path, reverb(kind, mix=100, decay=10), events=events))
    assert np.isfinite(y).all() and np.abs(y).max() < 6 * np.abs(x).max()
    late = [loud(y[int(a * RATE) : int((a + 1) * RATE)]) for a in (4.5, 6.5, 8.5, 10.4)]
    assert late == sorted(late, reverse=True) and late[-1] < 0.5 * late[0]


# ---- Mix, its types and Tails ----


def test_mix(tmp_path: Path) -> None:
    """Your playing is whole up to halfway, and gone at the top."""
    x = quiet(clip(), 0.5)
    plain = played(tmp_path, x, rig(tmp_path))
    wet = played(tmp_path, x, rig(tmp_path, reverb(mix=100)))
    for mix, dry, share in ((0, 1, 0), (20, 1, 0.4), (50, 1, 1), (75, 0.5, 1)):
        ours = played(tmp_path, x, rig(tmp_path, reverb(mix=mix)))
        assert off(ours, dry * plain + share * wet) < 1e-5


@pytest.mark.parametrize(
    "before, after", [("plate", "church"), ("hall", "spring"), ("spring", "wash"), ("wash", "room")]
)
def test_another_type_fades_over(before: str, after: str, tmp_path: Path) -> None:
    """With no jump, and then it's as if it had only then begun to hear."""
    x = held()
    event = {"at": 0.5, "do": "turn", "block": 1, "control": 0, "to": TYPES.index(after)}
    both = {"swell": 0, "motion": 0}
    ours = played(tmp_path, x, rig(tmp_path, reverb(before, mix=100, **both), events=[event]))
    ends = [played(tmp_path, x, rig(tmp_path, reverb(k, mix=100, **both))) for k in (before, after)]
    assert steps(ours) < 1.3 * max(steps(each) for each in ends)
    assert np.array_equal(ours[: RATE // 2], ends[0][: RATE // 2])
    end = slice(int(1.3 * RATE), None)
    assert loud(ours[end]) == pytest.approx(loud(ends[1][end]), rel=0.6)


def test_another_number_of_springs_fades_over(tmp_path: Path) -> None:
    its = reverb("spring", mix=100)
    event = {"at": 0.5, "do": "turn", "block": 1, "control": 5, "to": 2}
    ours = played(tmp_path, held(), rig(tmp_path, its, events=[event]))
    ends = [
        played(tmp_path, held(), rig(tmp_path, reverb("spring", mix=100, springs=s)))
        for s in (0, 2)
    ]
    assert steps(ours) < 1.3 * max(steps(each) for each in ends)
    assert loud(ours - ends[0]) > 0.1 * loud(ours)


def test_going_through_the_types_leaves_nothing_old(tmp_path: Path) -> None:
    events = [{"at": 0.5 + 0.004 * k, "do": "turn", "block": 1, "control": 0, "to": k % 6}
              for k in range(15)]  # the last is Church  # fmt: skip
    x = np.concatenate([held()[: RATE // 2], np.zeros(3 * RATE)])
    ours = played(tmp_path, x, rig(tmp_path, reverb("church", mix=100), events=events))
    assert steps(ours) < 1.3 * steps(played(tmp_path, x, rig(tmp_path, reverb("church", mix=100))))
    assert np.abs(ours[2 * RATE :]).max() < 1e-3 * np.abs(ours).max()


SWITCHED = RATE // 2
OFF = {"at": 0.5, "do": "on", "block": 1, "to": False}


@pytest.mark.parametrize("kind", TYPES)
def test_with_tails_it_rings_out_when_its_bypassed(kind: str, tmp_path: Path) -> None:
    x, its = quiet(held(), 1), reverb(kind, mix=50, motion=0, decay=1)
    ours = played(tmp_path, x, rig(tmp_path, its, events=[OFF]))
    plain = played(tmp_path, x, rig(tmp_path))
    added = ours - plain
    assert loud(added[SWITCHED + RATE // 20 : SWITCHED + RATE // 5]) > 0.1 * loud(plain[:RATE])
    assert loud(added[2 * RATE :]) < 0.03 * loud(added[SWITCHED : SWITCHED + RATE // 5])


@pytest.mark.parametrize("what", ["without tails", "taken out"])
def test_what_cuts_it(what: str, tmp_path: Path) -> None:
    its = reverb("church", mix=50, tails=what != "without tails")
    event = OFF if what == "without tails" else {"at": 0.5, "do": "out", "block": 1, "to": True}
    ours = played(tmp_path, held(), rig(tmp_path, its, events=[event]))
    plain = played(tmp_path, held(), rig(tmp_path))
    end = slice(SWITCHED + RATE // 100 + 64, None)
    assert np.array_equal(ours[end], plain[end])
    assert steps(ours) < 1.1 * steps(played(tmp_path, held(), rig(tmp_path, its)))


@pytest.mark.parametrize("kind", TYPES)
def test_on_again_nothing_old_comes_back(kind: str, tmp_path: Path) -> None:
    x = quiet(held()[:SWITCHED], 1.5)
    back = OFF | {"at": 1, "to": True}
    its = reverb(kind, mix=50, tails=0)
    ours = played(tmp_path, x, rig(tmp_path, its, events=[OFF, back]))
    assert np.abs(ours[RATE:]).max() < 1e-6


def test_rung_out_or_bypassed_it_isnt_there(tmp_path: Path) -> None:
    x = np.concatenate([held()[:SWITCHED], np.zeros(3 * RATE), clip()])
    ours = played(tmp_path, x, rig(tmp_path, reverb(decay=0.2), events=[OFF]))
    plain = played(tmp_path, x, rig(tmp_path))
    end = slice(int(3.2 * RATE), None)
    assert np.array_equal(ours[end], plain[end])
    never = played(tmp_path, x, rig(tmp_path, reverb() | {"on": False}))
    assert np.array_equal(never, plain)


# ---- in the chain ----


def test_between_pedals_your_playing_goes_past_untouched(sim: Simulator, tmp_path: Path) -> None:
    one, two = pedal(sim, "ts808", tmp_path), pedal(sim, "klon-centaur", tmp_path)
    plain = played(tmp_path, clip(), rig(tmp_path, one, two))
    assert off(played(tmp_path, clip(), rig(tmp_path, one, reverb(mix=0), two)), plain) < 1e-6


@pytest.mark.parametrize("kind", TYPES)
def test_the_same_on_any_number_of_cores_and_any_buffer(
    sim: Simulator, kind: str, tmp_path: Path
) -> None:
    turn = {"at": 0.2, "do": "turn", "block": 2, "control": 7 + 3 * TYPES.index(kind), "to": 1}
    chain = rig(tmp_path, pedal(sim, "ts808", tmp_path), reverb(kind, mix=60), events=[turn])
    first = played(tmp_path, clip(), chain)
    assert np.abs(first - played(tmp_path, clip(), chain, "--cores=3")).max() < 1e-6
    still = rig(tmp_path, reverb(kind, mix=60))
    first = played(tmp_path, clip(), still)
    assert np.abs(first - played(tmp_path, clip(), still, "--buffer=37")).max() < 1e-6


def test_the_preset_has_every_types_own_knobs(tmp_path: Path) -> None:
    assert kept(tmp_path, clip()[:64], {"kind": "reverb"}) == pytest.approx(FIRST)
    its = {k: v * 0.9 for k, v in FIRST.items()} | {
        "type": 3,
        "tails": 0,
        "springs": 2,
        "wash tone": -4,
    }
    now = kept(tmp_path, clip()[:64], {"kind": "reverb", "controls": its})
    assert now == pytest.approx(its)


@pytest.mark.parametrize(
    "event",
    [
        {"do": "add reverb", "to": 0},
        {"do": "duplicate", "block": 1},
        {"do": "try", "to": "reverb", "place": 0, "block": 2},
    ],
)
def test_there_can_be_one(event: Json, tmp_path: Path) -> None:
    source = tmp_path / "in.wav"
    played(tmp_path, clip(), rig(tmp_path))  # writes it
    chain = rig(tmp_path, reverb(), {"kind": "eq"}, speaker(tmp_path), events=[{"at": 0} | event])
    done = run(str(source), str(tmp_path / "out.wav"), f"--interface={INTERFACE}", chain)
    assert done.returncode == 1 and "There's a reverb in the chain already" in done.stderr


# ---- the window ----


CARD = "--press=Reverb"
OPEN = {"plate": {"Decay", "Tone", "Pre-delay", "Mix"},
        "spring": {"Dwell", "Decay", "Tone", "Pre-delay", "Mix"},
        "wash": {"Swell", "Motion", "Light", "Linger", "Distance", "Mix"}}  # fmt: skip


@pytest.mark.parametrize("size", SIZES)
@pytest.mark.parametrize("kind", OPEN)
def test_the_card_is_in_place(kind: str, size: tuple[int, int], tmp_path: Path) -> None:
    """With the knobs of its type and no other's, and nothing close to the footswitch."""
    options = CARD, "--size={}x{}".format(*size)
    parts, _ = look(tmp_path, [amp(), reverb(kind)], *options)
    assert_in_place(parts, *size)
    knobs = {p["name"] for p in parts if p["is"] == "knob"}
    assert OPEN[kind] <= knobs
    assert not (set().union(*OPEN.values()) - OPEN[kind]) & knobs
    assert "rings out" in words(parts)
    assert ({"2", "3", "5"} <= {p["name"] for p in parts}) == (kind == "spring")


def placed(folder: Path, kind: str, control: str, *options: str) -> float:
    _, now = look(folder, [amp(), reverb(kind)], CARD, *options)
    return float(now["blocks"][1]["controls"][control])


@pytest.mark.parametrize(
    "typed, seconds", [("3", 3), ("3 s", 3), ("400 ms", 0.4), ("99", 10), ("0", 0.2)]
)
def test_decay_is_typed_in_seconds(typed: str, seconds: float, tmp_path: Path) -> None:
    assert placed(tmp_path, "plate", "plate decay", f"--figure=Decay:{typed}") == seconds


def test_what_the_card_turns_is_its_types_own(tmp_path: Path) -> None:
    _, now = look(tmp_path, [amp(), reverb("spring")], CARD, "--press=5", "--press=Tails",
                  "--figure=Pre-delay:30", "--figure=Dwell:70")  # fmt: skip
    changed = {"type": 4, "springs": 2, "tails": 0, "spring pre-delay": 0.03, "dwell": 70}
    assert now["blocks"][1]["controls"] == pytest.approx(FIRST | changed)
    assert placed(tmp_path, "wash", "wash tone", "--figure=Light:-4") == -4


# ---- choosing one ----


ADD = ["--press=Add a block", "--press=Built in: EQ, gate, delay, reverb, no file"]


def test_each_goes_where_it_does_best(
    me: Stocked,  # noqa: F811
    ts: list[Json],  # noqa: F811
    files: dict[str, Path],  # noqa: F811
) -> None:
    """A delay and a reverb between the amp and the cab, the delay first."""
    plexi, cab = block("amp", files["amp"]), block("cab", files["cab"])

    def heard(what: str, *chain: Json) -> list[str]:
        said = me.start(*ADD, f"--press={what}", "--press=Add", blocks=list(chain))
        return [each["kind"] for each in said["rig"]["blocks"]]

    space = {"kind": "reverb"}
    assert heard("Reverb", *ts, plexi, cab) == ["pedal", "amp", "reverb", "cab"]
    assert heard("Delay", *ts, plexi, cab) == ["pedal", "amp", "delay", "cab"]
    assert heard("Delay", *ts, plexi, space, cab) == ["pedal", "amp", "delay", "reverb", "cab"]
    assert heard("Delay", space, *ts, plexi, cab) == ["reverb", "pedal", "amp", "delay", "cab"]
    assert heard("Reverb", *ts, plexi) == ["pedal", "amp", "reverb"]
    assert heard("Reverb", *ts, cab) == ["pedal", "reverb", "cab"]
    assert heard("Noise gate", *ts, plexi, cab) == ["pedal", "gate", "amp", "cab"]


def test_trying_one_after_another_moves_it_where_it_belongs(
    me: Stocked,  # noqa: F811
    ts: list[Json],  # noqa: F811
    files: dict[str, Path],  # noqa: F811
) -> None:
    chain = [*ts, block("amp", files["amp"]), block("cab", files["cab"])]
    name, plexi, cab = me.start(blocks=chain)["heard"]
    tried = [*ADD, "--press=EQ", "--press=Reverb"]
    assert me.start(*tried, blocks=chain)["heard"] == [name, plexi, "Reverb", cab]
    assert me.start(*tried, "--press=EQ", blocks=chain)["heard"] == [name, "EQ", plexi, cab]
    assert me.start(*tried, "--press=Cancel", blocks=chain)["heard"] == [name, plexi, cab]


def test_with_one_there_another_cant_be_chosen(me: Stocked) -> None:  # noqa: F811
    for way in (ADD, shelf("Built in")):
        for chain, free in (([{"kind": "eq"}], True), ([{"kind": "eq"}, reverb()], False)):
            me.start(*way, blocks=chain)
            assert last(me, "Reverb")["enabled"] == free
