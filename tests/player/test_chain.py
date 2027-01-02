"""Chains of several blocks against the same in Python, and what's done to one while it plays: no
gap, no jump, and where it ends (D-1025)."""

import json
from pathlib import Path
from typing import Any

import numpy as np
import pytest

from solum.audio.ir import load_ir
from solum.audio.nam import load_nam
from solum.audio.render import RATE, full_scale_volts, through_amp
from solum.audio.wav import Audio, write_wav
from solum.realtime.native import LIGHT, LOW_LATENCY, Samples
from solum.simulate import Simulator
from tests.player.playing import (
    CAPTURES,
    INTERFACE,
    PAF,
    assert_same,
    cab,
    clip,
    pedal_file,
    played,
    refused,
    run,
    through_paf,
    through_pedal,
    through_pedals,
)  # fmt: skip

CAPTURE = CAPTURES / "standard-random.nam"
OUT = full_scale_volts(12)  # what full scale is worth between blocks
Json = dict[str, Any]


def rig(folder: Path, *blocks: Json, events: list[Json] | None = None, **more: Any) -> str:
    path = folder / "rig.json"
    path.write_text(json.dumps({"blocks": list(blocks), "events": events or [], **more}))
    return f"--rig={path}"


def pedal(sim: Simulator, name: str, folder: Path, **more: Any) -> Json:
    return {"kind": "pedal", "file": str(pedal_file(sim, name, folder)), **more}


def amp(**controls: float) -> Json:
    return {"kind": "amp", "file": str(CAPTURE), "controls": controls}


def speaker(folder: Path, **controls: float) -> Json:
    path = folder / "cab.wav"
    path.write_bytes(cab(RATE))
    return {"kind": "cab", "file": str(path), "controls": controls}


def amped(volts: Samples, input_db: float = 0.0, output_db: float = 0.0) -> Samples:
    capture = load_nam(CAPTURE.read_bytes())
    return through_amp(volts, capture, None, input_db)[0] * OUT * 10 ** (output_db / 20)


def through_cab(volts: Samples) -> Samples:
    return through_amp(volts, None, load_ir(cab(RATE), RATE))[0] * OUT


def guitar() -> Samples:
    return clip() * full_scale_volts(INTERFACE)


def test_pedals_an_amp_and_a_cab_in_any_order(sim: Simulator, tmp_path: Path) -> None:
    """A pedal after the amp and the cab before it, the same pedal twice, and the amp's Output."""
    x = guitar()
    volts = through_pedals(sim, ["ts808", "ts808"], x)
    volts = through_cab(volts)
    volts = through_pedal(sim, "klon-centaur", volts)
    volts = amped(volts, -3.0, -9.0)
    volts = through_pedal(sim, "proco-rat", volts)
    ts808 = pedal(sim, "ts808", tmp_path)
    blocks = [ts808, ts808, speaker(tmp_path), pedal(sim, "klon-centaur", tmp_path),
              amp(input=-3, output=-9), pedal(sim, "proco-rat", tmp_path)]  # fmt: skip
    assert_same(played(tmp_path, clip(), rig(tmp_path, *blocks)), volts / OUT)


def test_what_is_off_is_a_wire(sim: Simulator, tmp_path: Path) -> None:
    rat = pedal(sim, "proco-rat", tmp_path)
    blocks = [rat | {"on": False}, pedal(sim, "ts808", tmp_path), rat | {"on": False},
              amp() | {"on": False}, speaker(tmp_path) | {"on": False}]  # fmt: skip
    theirs = through_pedal(sim, "ts808", guitar()) / OUT
    assert_same(played(tmp_path, clip(), rig(tmp_path, *blocks)), theirs)


def test_nothing_in_the_chain(tmp_path: Path) -> None:
    assert_same(played(tmp_path, clip(), rig(tmp_path)), guitar() / OUT)


def test_volume_and_the_cabs_level(tmp_path: Path) -> None:
    ours = played(tmp_path, clip(), rig(tmp_path, speaker(tmp_path, level=-6), volume=-6))
    assert_same(ours, through_cab(guitar()) / OUT * 10 ** (-12 / 20))


# ---- the EQ ----


def biquad(kind: str, hertz: float, db: float = 0.0, q: float = 0.7) -> tuple[Samples, Samples]:
    """The Audio EQ Cookbook's (Robert Bristow-Johnson)."""
    w, a = 2 * np.pi * hertz / RATE, 10 ** (db / 40)
    cos, alpha = np.cos(w), np.sin(w) / (2 * q)
    if kind == "bell":
        up, down = (
            [1 + alpha * a, -2 * cos, 1 - alpha * a],
            [1 + alpha / a, -2 * cos, 1 - alpha / a],
        )
    else:
        side = 1 + cos if kind == "low cut" else cos - 1
        up = [abs(side) / 2, -side, abs(side) / 2]
        down = [1 + alpha, -2 * cos, 1 - alpha]
    return np.array(up), np.array(down)


def filtered(up: Samples, down: Samples, x: Samples) -> Samples:
    y = np.zeros(len(x) + 2)
    x = np.concatenate([np.zeros(2), x])
    for n in range(2, len(x)):
        y[n] = (up @ x[n - 2 : n + 1][::-1] - down[1] * y[n - 1] - down[2] * y[n - 2]) / down[0]
    return y[2:]


def test_the_eq_is_the_usual_filters(tmp_path: Path) -> None:
    controls = {"low cut": 70, "low hz": 200, "low db": 3, "mid hz": 750, "mid db": -4,
                "high hz": 3200, "high db": 2.5, "high cut": 9000}  # fmt: skip
    volts = guitar()
    for up, down in (
        biquad("low cut", 70, q=2**-0.5), biquad("bell", 200, 3), biquad("bell", 750, -4),
        biquad("bell", 3200, 2.5), biquad("high cut", 9000, q=2**-0.5),
    ):  # fmt: skip
        volts = filtered(up, down, volts)
    ours = played(tmp_path, clip(), rig(tmp_path, {"kind": "eq", "controls": controls}))
    assert_same(ours, volts / OUT)


def test_a_new_eq_changes_nothing(tmp_path: Path) -> None:
    assert_same(played(tmp_path, clip(), rig(tmp_path, {"kind": "eq"})), guitar() / OUT)


# ---- the amp's EQ and the cab's cuts (D-1032) ----

SLIDERS = {80: 7.7, 240: -3.0, 750: -7.2, 2200: 1.2, 6600: 6.7}
SET = {f"eq {hertz}": db for hertz, db in SLIDERS.items()}


def test_the_amps_eq_is_five_bells_after_it(tmp_path: Path) -> None:
    volts = amped(guitar(), -3, 20)
    for hertz, db in SLIDERS.items():
        volts = filtered(*biquad("bell", hertz, db, q=0.87), volts)
    controls = {"input": -3, "output": 20} | SET
    assert_same(played(tmp_path, clip(), rig(tmp_path, amp(**controls))), volts / OUT)


def test_a_slider_has_half_its_decibels_left_halfway_to_the_next() -> None:
    """Which is what their width was chosen by. The hertz are three times one another."""
    up, down = biquad("bell", 750, 12, q=0.87)
    z = np.exp(-2j * np.pi * 750 * 3**0.5 / RATE * np.arange(3))
    assert 20 * np.log10(abs(up @ z) / abs(down @ z)) == pytest.approx(6, abs=0.1)


def test_switched_off_or_flat_the_amps_eq_is_not_there(tmp_path: Path) -> None:
    """To the last bit. A preset from before there was one has none of its controls."""
    before = played(tmp_path, clip(), rig(tmp_path, amp(output=20)))
    assert_same(before, amped(guitar(), 0, 20) / OUT)
    off = played(tmp_path, clip(), rig(tmp_path, amp(output=20, eq=1, **SET)))
    flat = played(tmp_path, clip(), rig(tmp_path, amp(output=20, eq=0, **dict.fromkeys(SET, 0))))
    assert np.array_equal(off, before)
    assert np.array_equal(flat, before)


def test_the_cabs_cuts(tmp_path: Path) -> None:
    volts = filtered(*biquad("low cut", 80, q=2**-0.5), through_cab(guitar()))
    volts = filtered(*biquad("high cut", 8000, q=2**-0.5), volts)
    cuts = {"low cut": 80, "high cut": 8000}
    assert_same(played(tmp_path, clip(), rig(tmp_path, speaker(tmp_path, **cuts))), volts / OUT)
    ends = {"low cut": 20, "high cut": 20000}
    without = played(tmp_path, clip(), rig(tmp_path, speaker(tmp_path)))
    opened = played(tmp_path, clip(), rig(tmp_path, speaker(tmp_path, **ends)))
    assert np.array_equal(opened, without)


@pytest.mark.parametrize(
    "what", ["eq off", "eq on", "a slider", "cuts in", "cuts out", "a high cut after a low"]
)
def test_the_eq_and_the_cuts_moved_while_it_plays(what: str, tmp_path: Path) -> None:
    """No jump, and it ends as if it had been so from the start."""
    cuts, none = {"low cut": 300, "high cut": 3000}, {"low cut": 20, "high cut": 20000}
    before, moves, after = {
        "eq off": (amp(**SET), [(2, 1)], amp()),
        "eq on": (amp(eq=1, **SET), [(2, 0)], amp(**SET)),
        "a slider": (amp(), [(5, 12)], amp(**{"eq 750": 12})),
        "cuts in": (speaker(tmp_path), [(1, 300), (2, 3000)], speaker(tmp_path, **cuts)),
        "a high cut after a low": (
            speaker(tmp_path, **{"low cut": 300}),
            [(2, 3000)],
            speaker(tmp_path, **cuts),
        ),
        "cuts out": (speaker(tmp_path, **cuts), [(1, 20), (2, 20000)], speaker(tmp_path, **none)),
    }[what]
    events = [{"at": 0.5, "do": "turn", "block": 1, "control": k, "to": to} for k, to in moves]
    was, ends = (played(tmp_path, held(), rig(tmp_path, each)) for each in (before, after))
    ours = played(tmp_path, held(), rig(tmp_path, before, events=events))
    assert np.array_equal(ours[: RATE // 2], was[: RATE // 2])
    assert np.abs(ours[RATE:] - ends[RATE:]).max() < 1e-3 * np.abs(ends).max()
    assert np.abs(ours[RATE:] - was[RATE:]).max() > 0.01 * np.abs(was).max()

    assert steps(ours) < 1.15 * max(steps(was), steps(ends))


# ---- quality ----


def test_one_that_cant_take_cpu_saver_plays_in_high_fidelity(
    sim: Simulator, tmp_path: Path
) -> None:
    """Whether it's the chain or a preset's pedal that asks for it."""
    ts = pedal(sim, "ts808", tmp_path)
    only_high = json.loads(Path(ts["file"]).read_text()) | {"cpu_saver": False}
    (tmp_path / "high.solum").write_text(json.dumps(only_high))
    high = ts | {"file": str(tmp_path / "high.solum")}
    usual = played(tmp_path, clip(), rig(tmp_path, ts))
    chains = rig(tmp_path, high, quality="cpu saver")
    assert np.array_equal(played(tmp_path, clip(), chains), usual)
    own = rig(tmp_path, high | {"quality": "cpu saver"})
    assert np.array_equal(played(tmp_path, clip(), own), usual)


def test_the_chains_quality_leaves_one_that_cant_take_it_playing(
    sim: Simulator, tmp_path: Path
) -> None:
    """It isn't made again, which would start it from rest in the middle of a note."""
    ts = pedal(sim, "ts808", tmp_path)
    file = changed_file(ts["file"], tmp_path / "high.solum", cpu_saver=False)
    events = [{"at": 0.5, "do": "quality", "block": 0, "to": "cpu saver"}]
    ours = played(tmp_path, held(), rig(tmp_path, file, events=events))
    assert np.array_equal(ours, played(tmp_path, held(), rig(tmp_path, file)))


def test_quality_is_the_chains_or_the_pedals_own(sim: Simulator, tmp_path: Path) -> None:
    volts = through_pedal(sim, "ts808", guitar(), LIGHT)
    volts = through_pedal(sim, "proco-rat", volts)
    blocks = [pedal(sim, "ts808", tmp_path),
              pedal(sim, "proco-rat", tmp_path, quality="high fidelity")]  # fmt: skip
    ours = played(tmp_path, clip(), rig(tmp_path, *blocks, quality="cpu saver"))
    assert_same(ours, volts / OUT)


def test_low_latency_is_every_pedals_but_those_in_cpu_saver(sim: Simulator, tmp_path: Path) -> None:
    volts = through_pedal(sim, "ts808", guitar(), LOW_LATENCY)
    saver = through_pedal(sim, "proco-rat", volts, LIGHT)
    ts, rat = pedal(sim, "ts808", tmp_path), pedal(sim, "proco-rat", tmp_path, quality="cpu saver")
    ours = played(tmp_path, clip(), rig(tmp_path, ts, rat), "--low-latency")
    assert_same(ours, saver / OUT)


def test_changes_in_quick_order_are_the_same_on_any_number_of_cores(
    sim: Simulator, tmp_path: Path
) -> None:
    """A pedal pressed on and moved a millisecond later: its fade turns back and ends on the edge of
    a buffer."""
    klon = pedal(sim, "klon-centaur", tmp_path)
    ts = pedal(sim, "ts808", tmp_path, quality="cpu saver")
    events = [
        {"at": 0.505, "do": "on", "block": 3, "to": False},
        {"at": 0.545, "do": "on", "block": 3, "to": True},
        {"at": 0.546, "do": "move", "block": 3, "to": 0},
        {"at": 0.56, "do": "low latency", "to": True},
    ]
    chain = rig(tmp_path, klon, {"kind": "eq"}, ts, events=events)
    one, three = (played(tmp_path, held(), chain, f"--cores={n}") for n in (1, 3))
    assert np.abs(one - three).max() < 1e-6


THREE = ["fuzz-face", "boss-ds1", "big-muff-pi-v3"]


@pytest.mark.parametrize("cores", [1, 3])
@pytest.mark.parametrize("mode", [0, LOW_LATENCY])
def test_pedals_in_a_row_share_one_oversampling(
    sim: Simulator, mode: int, cores: int, tmp_path: Path
) -> None:
    """One bypassed among them, one after them in CPU saver; whoever works it out."""
    volts = through_pedals(sim, THREE, 0.1 * guitar(), mode)
    volts = through_pedal(sim, "ts808", volts, LIGHT)
    off = pedal(sim, "proco-rat", tmp_path, on=False)
    fuzz, *others = (pedal(sim, name, tmp_path) for name in THREE)
    chain = [off, fuzz, off, *others, pedal(sim, "ts808", tmp_path, quality="cpu saver")]
    low = ["--low-latency"] if mode else []
    ours = played(tmp_path, 0.1 * clip(), rig(tmp_path, *chain), *low, f"--cores={cores}")
    assert_same(ours, volts / OUT)


@pytest.mark.parametrize("low", [False, True])
def test_the_delay_is_one_for_a_row_of_pedals(sim: Simulator, low: bool, tmp_path: Path) -> None:
    """Once more after what parts it, and nothing for what's bypassed or in CPU saver."""
    ts = pedal(sim, "ts808", tmp_path)
    saver, off, eq = ts | {"quality": "cpu saver"}, ts | {"on": False}, {"kind": "eq"}
    each = 3 if low else 31
    for blocks, times in (
        ([], 0), ([off], 0), ([saver, eq], 0), ([ts], 1), ([ts, off, ts, ts], 1),
        ([saver, ts, eq], 1),
        ([ts, eq, ts], 2), ([ts, saver, ts, amp()], 2), ([ts, saver, eq, ts], 3),
        ([ts, eq | {"on": False}, ts], 1),
        ([ts, {"kind": "gate"}, ts], 1), ([{"kind": "gate"}], 0),
        ([ts, {"kind": "delay"}, ts], 1), ([ts, {"kind": "delay", "on": False}, ts], 1),
    ):  # fmt: skip
        source, out = tmp_path / "in.wav", tmp_path / "out.wav"
        source.write_bytes(write_wav(Audio(RATE, clip())))
        said = run(
            str(source), str(out), rig(tmp_path, *blocks), *(["--low-latency"] if low else [])
        )
        assert f"delay {times * each} samples" in said.stdout


@pytest.mark.parametrize("low", [False, True])
@pytest.mark.parametrize(
    "what",
    ["the first pedal", "the only one off", "the only one on", "the only one removed",
     "one before an EQ", "the last after an EQ removed", "one among them to CPU saver",
     "one of CPU saver to high", "an EQ between them", "moved over an EQ", "low latency"],
)  # fmt: skip
def test_the_way_changes_under_a_chord(
    sim: Simulator, what: str, low: bool, tmp_path: Path
) -> None:
    """Where the sound is doubled moves: no gap, no jump, and it ends as if it had been so."""
    ts, klon = pedal(sim, "ts808", tmp_path), pedal(sim, "klon-centaur", tmp_path)
    eq, saver = {"kind": "eq", "controls": {"mid db": -6}}, {"quality": "cpu saver"}
    add = {"do": "add pedal", "file": ts["file"]}
    before, event, after = {
        "the first pedal": ([eq], add | {"to": 0}, [ts, eq]),
        "the only one off": ([ts, eq], {"do": "on", "block": 1, "to": False}, [eq]),
        "the only one on": (
            [ts | {"on": False}, eq], {"do": "on", "block": 1, "to": True}, [ts, eq]),
        "the only one removed": ([eq, ts], {"do": "remove", "block": 2}, [eq]),
        "one before an EQ": ([eq, klon], add | {"to": 0}, [ts, eq, klon]),
        "the last after an EQ removed": ([ts, eq, klon], {"do": "remove", "block": 3}, [ts, eq]),
        "one among them to CPU saver": (
            [ts, klon, ts], {"do": "quality", "block": 2, "to": "cpu saver"},
            [ts, klon | saver, ts]),
        "one of CPU saver to high": (
            [klon | saver], {"do": "quality", "block": 1, "to": "high fidelity"}, [klon]),
        "an EQ between them": ([ts, klon], {"do": "add eq", "to": 1}, [ts, {"kind": "eq"}, klon]),
        "moved over an EQ": ([ts, eq, klon], {"do": "move", "block": 1, "to": 1}, [eq, ts, klon]),
        "low latency": ([ts, eq, klon], {"do": "low latency", "to": not low}, [ts, eq, klon]),
    }[what]  # fmt: skip
    x, at, end = held(), RATE // 2, RATE // 5
    start = ["--low-latency"] if low else []
    was = played(tmp_path, x, rig(tmp_path, *before), *start)
    ours = played(tmp_path, x, rig(tmp_path, *before, events=[{"at": 0.5} | event]), *start)
    ends = ["--low-latency"] if low != (what == "low latency") else []
    becomes = played(tmp_path, x, rig(tmp_path, *after), *ends)
    assert np.array_equal(ours[:at], was[:at])
    assert np.abs(ours[-end:] - becomes[-end:]).max() < 0.02 * np.abs(becomes).max()
    assert steps(ours) < 1.15 * max(steps(was), steps(becomes))
    least = [quietest(was), quietest(becomes)]
    if what == "moved over an EQ":  # it leaves its place, then comes in at the other
        least.append(quietest(played(tmp_path, x, rig(tmp_path, eq, klon), *start)))
    assert quietest(ours) > 0.7 * min(least)


# ---- the guitar ----


def test_the_first_pedal_that_is_on_loads_the_pickup(sim: Simulator, tmp_path: Path) -> None:
    """With what's before it bypassed; the later ones hear the pedal before them."""
    fuzz, rat = pedal(sim, "fuzz-face", tmp_path), pedal(sim, "proco-rat", tmp_path)
    paf = {"pickup": PAF, "pot": "500k", "volume": 0.8}
    theirs = through_paf(sim, "fuzz-face", clip(), "500k", 0.8)
    alone = played(tmp_path, clip(), rig(tmp_path, fuzz, guitar=paf))
    assert_same(alone, theirs)
    before = [rat | {"on": False}] * 2
    assert_same(played(tmp_path, clip(), rig(tmp_path, *before, fuzz, guitar=paf)), theirs)
    after = played(tmp_path, clip(), rig(tmp_path, fuzz, {"kind": "eq"}, rat, guitar=paf))
    assert_same(after, through_pedal(sim, "proco-rat", theirs * OUT) / OUT)


@pytest.mark.parametrize("first", ["a buffered bypass", "an EQ"])
def test_after_a_buffer_nothing_loads_the_pickup(
    sim: Simulator, first: str, tmp_path: Path
) -> None:
    """And the guitar's volume only turns the level: an audio pot at half is a tenth."""
    fuzz, rat = pedal(sim, "fuzz-face", tmp_path), pedal(sim, "proco-rat", tmp_path)
    before = {"a buffered bypass": rat | {"on": False, "bypass": "buffered"},
              "an EQ": {"kind": "eq"}}  # fmt: skip
    ours = played(tmp_path, clip(), rig(tmp_path, before[first], fuzz,
                                        guitar={"pickup": PAF, "volume": 0.5}))  # fmt: skip
    assert_same(ours, through_pedal(sim, "fuzz-face", 0.1 * guitar()) / OUT)


def test_buffered_the_guitars_volume_does_nothing(sim: Simulator, tmp_path: Path) -> None:
    """The real guitar's is the only one then; this one's place is kept for a pickup."""
    ts = pedal(sim, "ts808", tmp_path)
    ours = played(tmp_path, clip(), rig(tmp_path, ts, guitar={"volume": 0.3}))
    assert np.array_equal(ours, played(tmp_path, clip(), rig(tmp_path, ts)))


def test_the_circuits_own_bypass_is_the_blocks(sim: Simulator, tmp_path: Path) -> None:
    """Switched off it still plays: its switch is in the circuit, and its buffer with it."""
    klon = pedal(sim, "klon-centaur-aion-built", tmp_path)
    off = [{"at": 0, "do": "on", "block": 1, "to": False}]
    ours = played(tmp_path, clip(), rig(tmp_path, klon, events=off))
    theirs = through_pedal(sim, "klon-centaur-aion-built", guitar(), positions={"SW2": 1}) / OUT
    settled = RATE // 4  # its capacitors take their new charge
    assert np.abs(ours[settled:] - theirs[settled:]).max() < 0.01 * np.abs(theirs).max()


def test_its_own_bypass_is_the_one_the_file_names(sim: Simulator, tmp_path: Path) -> None:
    """Whatever its label, and bypassed in its first position."""
    klon = pedal(sim, "klon-centaur-aion-built", tmp_path)
    file = json.loads(Path(klon["file"]).read_text())
    assert file["bypass"] == {"switch": "SW2", "position": 1}
    turned = [
        each if each["ref"] != "SW2" else each | {
            "name": "Stomp", "positions": each["positions"][::-1], "at": 1,
            "resistors": [r | {"ohms": r["ohms"][::-1]} for r in each["resistors"]],
        }
        for each in file["switches"]
    ]  # fmt: skip
    other = changed_file(klon["file"], tmp_path / "other.solum", switches=turned,
                         bypass={"switch": "SW2", "position": 0})  # fmt: skip
    for on in (True, False):
        ours = played(tmp_path, clip(), rig(tmp_path, other | {"on": on}))
        assert np.array_equal(ours, played(tmp_path, clip(), rig(tmp_path, klon | {"on": on})))


def test_a_file_that_says_none_has_no_bypass_of_its_own(sim: Simulator, tmp_path: Path) -> None:
    """Though a switch is called Bypass; one from before files said so goes by that name."""
    klon = pedal(sim, "klon-centaur-aion-built", tmp_path)
    file = json.loads(Path(klon["file"]).read_text())
    del file["bypass"]
    (tmp_path / "old.solum").write_text(json.dumps(file))
    none = changed_file(klon["file"], tmp_path / "none.solum", bypass=None)
    own, old, players = (
        played(tmp_path, clip(), rig(tmp_path, each | {"on": False}))
        for each in (klon, klon | {"file": str(tmp_path / "old.solum")}, none)
    )
    assert np.array_equal(own, old)
    ts = pedal(sim, "ts808", tmp_path) | {"on": False}
    assert_same(players, played(tmp_path, clip(), rig(tmp_path, ts)))  # the player's, a wire
    assert not np.allclose(own, players, atol=1e-4)


# ---- while it plays ----


def held() -> Samples:
    """A chord held for a second and a half, no louder nor softer: any jump in it is ours."""
    t = np.arange(3 * RATE // 2) / RATE
    swell = np.minimum(t / 0.05, 1)
    x = sum(np.sin(2 * np.pi * f * t + f) for f in (110.0, 165.0, 220.0, 330.0))
    return np.asarray(0.3 / full_scale_volts(INTERFACE) / 4 * swell * x)


def steps(y: Samples) -> float:
    """The largest jump from one sample to the next, once the sound has come up."""
    return float(np.abs(np.diff(y[RATE // 4 :])).max())


def quietest(y: Samples) -> float:
    """Around half a second, where the changes are."""
    around = y[RATE // 2 - RATE // 10 : RATE // 2 + RATE // 5]
    cycles = around.reshape(-1, RATE // 50)  # 20 ms, 2 of 110 Hz
    return float(np.sqrt((cycles**2).mean(axis=1)).min())


def changed(sim: Simulator, folder: Path, what: str) -> tuple[list[Json], list[Json], Json]:
    """The chain before a change, the change as events, and the chain it should end as."""
    ts, fuzz = pedal(sim, "ts808", folder), pedal(sim, "fuzz-face", folder)
    klon, eq = pedal(sim, "klon-centaur", folder), {"kind": "eq", "controls": {"mid db": -6}}
    chain = [ts, klon, eq]
    event, after = {
        "bypass": ({"do": "on", "block": 1, "to": False}, [ts | {"on": False}, klon, eq]),
        "remove": ({"do": "remove", "block": 1}, [klon, eq]),
        "move": ({"do": "move", "block": 1, "to": 2}, [klon, eq, ts]),
        "add": ({"do": "add pedal", "file": fuzz["file"], "to": 1}, [ts, fuzz, klon, eq]),
        "add an EQ": ({"do": "add eq", "to": 0}, [{"kind": "eq"}, ts, klon, eq]),
        "duplicate": ({"do": "duplicate", "block": 1}, [ts, ts, klon, eq]),
        "replace": ({"do": "replace", "block": 1, "to": fuzz["file"]}, [fuzz, klon, eq]),
        "one pedal's quality": (
            {"do": "quality", "block": 1, "to": "cpu saver"},
            [ts | {"quality": "cpu saver"}, klon, eq],
        ),
        "the chain's quality": ({"do": "quality", "block": 0, "to": "cpu saver"}, chain),
        "the pickup": ({"do": "guitar", "to": {"pickup": PAF}}, chain),
    }[what]
    more: Json = {"the chain's quality": {"quality": "cpu saver"},
                  "the pickup": {"guitar": {"pickup": PAF}}}.get(what, {})  # fmt: skip
    return chain, [{"at": 0.5} | event], {"blocks": after} | more


CHANGES = ["bypass", "remove", "move", "add", "add an EQ", "duplicate", "replace",
           "one pedal's quality", "the chain's quality", "the pickup"]  # fmt: skip


@pytest.mark.parametrize("what", CHANGES)
def test_a_change_while_it_plays_has_no_gap_and_no_jump(
    sim: Simulator, what: str, tmp_path: Path
) -> None:
    x, at = held(), RATE // 2
    chain, events, after = changed(sim, tmp_path, what)
    before = played(tmp_path, x, rig(tmp_path, *chain))
    ours = played(tmp_path, x, rig(tmp_path, *chain, events=events))
    ended = played(tmp_path, x, rig(tmp_path, *after.pop("blocks"), **after))
    assert np.array_equal(ours[:at], before[:at])
    assert np.abs(ours[-RATE // 5 :] - ended[-RATE // 5 :]).max() < 0.02 * np.abs(ended).max()
    if what != "add an EQ":  # a new one is flat
        assert np.abs(ours[at : at + RATE // 10] - before[at : at + RATE // 10]).max() > 1e-4

    assert steps(ours) < 1.15 * max(steps(before), steps(ended))
    assert quietest(ours) > 0.7 * min(quietest(before), quietest(ended))


def test_a_footswitch_pressed_quickly(sim: Simulator, tmp_path: Path) -> None:
    """Every 4 ms, faster than it fades: no jump, and it ends as it was."""
    x = held()
    ts = pedal(sim, "ts808", tmp_path)
    events = [{"at": 0.5 + 0.004 * k, "do": "on", "block": 1, "to": k % 2 == 1} for k in range(20)]
    on, off = (played(tmp_path, x, rig(tmp_path, ts | {"on": on})) for on in (True, False))
    ours = played(tmp_path, x, rig(tmp_path, ts, events=events))
    assert np.abs(np.diff(ours)).max() < 1.15 * max(np.abs(np.diff(y)).max() for y in (on, off))
    assert np.abs(ours[RATE:] - on[RATE:]).max() < 0.01 * np.abs(on).max()


@pytest.mark.parametrize("gap", [0.002, 0.007, 0.011, 0.012, 0.05])
def test_pressed_twice_the_pedal_after_it_is_never_played_twice(
    sim: Simulator, gap: float, tmp_path: Path
) -> None:
    """With a pickup, the pedal after it has two forms: back to the one that's still fading out."""
    klon, ts = pedal(sim, "klon-centaur", tmp_path, on=False), pedal(sim, "ts808", tmp_path)
    more = {"guitar": {"pickup": PAF}}
    events = [
        {"at": 0.5, "do": "on", "block": 1, "to": True},
        {"at": 0.5 + gap, "do": "on", "block": 1, "to": False},
    ]
    off, on = (
        played(tmp_path, held(), rig(tmp_path, klon | {"on": o}, ts, **more)) for o in (False, True)
    )
    ours = played(tmp_path, held(), rig(tmp_path, klon, ts, events=events, **more))
    assert np.abs(np.diff(ours)).max() < 1.15 * max(np.abs(np.diff(y)).max() for y in (off, on))
    assert np.abs(ours[RATE:] - off[RATE:]).max() < 0.02 * np.abs(off).max()


def test_several_changes_at_once(sim: Simulator, tmp_path: Path) -> None:
    """Asked for before the first has been heard: all of them are, in the end."""
    ts, klon = pedal(sim, "ts808", tmp_path), pedal(sim, "klon-centaur", tmp_path)
    rat = pedal(sim, "proco-rat", tmp_path)
    events = [
        {"at": 0.5, "do": "replace", "block": 1, "to": rat["file"]},
        {"at": 0.5, "do": "move", "block": 1, "to": 1},
        {"at": 0.503, "do": "add eq", "to": 0},
        {"at": 0.503, "do": "quality", "block": 0, "to": "cpu saver"},
        {"at": 0.505, "do": "replace", "block": 1, "to": ts["file"]},
        {"at": 0.505, "do": "remove", "block": 3},
    ]
    ours = played(tmp_path, held(), rig(tmp_path, ts, klon, events=events))
    ended = played(tmp_path, held(), rig(tmp_path, klon, ts, quality="cpu saver"))
    assert np.abs(ours[RATE:] - ended[RATE:]).max() < 0.02 * np.abs(ended).max()


def test_nothing_old_is_heard_when_it_comes_back(tmp_path: Path) -> None:
    """A cab switched off mid-note and on again in silence."""
    x = np.concatenate([held()[: RATE // 2], np.zeros(RATE)])
    events = [
        {"at": at, "do": "on", "block": 1, "to": to} for at, to in ((0.4, False), (1.0, True))
    ]
    ours = played(tmp_path, x, rig(tmp_path, speaker(tmp_path), events=events))
    assert np.abs(ours[: RATE // 2]).max() > 0.01
    assert np.abs(ours[RATE:]).max() < 1e-6


def changed_file(path: str, to: Path, **fields: Any) -> Json:
    to.write_text(json.dumps(json.loads(Path(path).read_text()) | fields))
    return {"kind": "pedal", "file": str(to)}


def test_replaced_by_another_pedal_it_starts_as_its_file_has_it(
    sim: Simulator, tmp_path: Path
) -> None:
    """The TS808's Tone and Level are the DS-1's too, by name and by `ref`: that means nothing.
    Nor does a file that doesn't say which circuit it's from."""
    ts, ds1 = pedal(sim, "ts808", tmp_path), pedal(sim, "boss-ds1", tmp_path)
    turned = {"controls": {"VR1": 0.8, "VR2": 0.3, "VR3": 0.6}}
    nameless = changed_file(ts["file"], tmp_path / "nameless.solum", circuit={})
    for old, new in ((ts, ds1), (nameless, nameless), (ts, nameless)):
        events = [{"at": 0, "do": "replace", "block": 1, "to": new["file"]}]
        ours = played(tmp_path, held(), rig(tmp_path, old | turned, events=events))
        assert np.array_equal(ours, played(tmp_path, held(), rig(tmp_path, new)))


def test_replaced_by_the_same_circuit_edited_it_keeps_the_knobs_both_have(
    sim: Simulator, tmp_path: Path
) -> None:
    """One renamed since stays where it was too; one that's new starts where it's drawn."""
    ts = pedal(sim, "ts808", tmp_path)
    file = json.loads(Path(ts["file"]).read_text())
    circuit = file["circuit"] | {"version": [1, 99]}
    knobs = {k["ref"]: k for k in file["knobs"]}
    old = changed_file(ts["file"], tmp_path / "old.solum", knobs=[knobs["VR1"], knobs["VR3"]])
    edited = [knobs["VR1"] | {"name": "Dirt", "at": 0.1}, knobs["VR2"] | {"at": 0.9}, knobs["VR3"]]
    new = changed_file(ts["file"], tmp_path / "new.solum", knobs=edited, circuit=circuit)
    turned = {"controls": {"VR1": 0.8, "VR3": 0.6}}
    events = [{"at": 0, "do": "replace", "block": 1, "to": new["file"]}]
    ours = played(tmp_path, held(), rig(tmp_path, old | turned, events=events))
    assert np.array_equal(ours, played(tmp_path, held(), rig(tmp_path, new | turned)))


def test_one_amp_and_one_cab(sim: Simulator, tmp_path: Path) -> None:
    one = rig(tmp_path, amp(), events=[{"at": 0, "do": "duplicate", "block": 1}])
    assert "one amp and one cab" in refused(tmp_path, one)


def test_a_change_that_cant_be_made_leaves_all_as_it_was(sim: Simulator, tmp_path: Path) -> None:
    broken = json.loads(pedal_file(sim, "ts808", tmp_path).read_text())
    broken["elements"] += "Z Z1 in 0 1\n"
    (tmp_path / "broken.solum").write_text(json.dumps(broken))
    event = {"at": 0, "do": "replace", "block": 1, "to": "broken.solum"}
    chain = rig(tmp_path, pedal(sim, "ts808", tmp_path), events=[event])
    assert "can't play Ibanez TS808" in refused(tmp_path, chain)


def test_a_missing_file_is_a_wire_until_it_is_found(sim: Simulator, tmp_path: Path) -> None:
    """The others play, a pedal behind it loads the pickup, and it comes back as it was set."""
    ts = pedal(sim, "ts808", tmp_path)
    paf = {"pickup": PAF}
    gone = {"kind": "pedal", "file": str(tmp_path / "gone.solum"), "controls": {"VR1": 0.1}}
    alone = played(tmp_path, held(), rig(tmp_path, ts, guitar=paf))
    assert np.array_equal(played(tmp_path, held(), rig(tmp_path, gone, ts, guitar=paf)), alone)
    found = [{"at": 0, "do": "replace", "block": 1, "to": ts["file"]}]
    ours = played(tmp_path, held(), rig(tmp_path, gone, events=found))
    theirs = played(tmp_path, held(), rig(tmp_path, ts | {"controls": {"VR1": 0.1}}))
    assert np.abs(ours[RATE:] - theirs[RATE:]).max() < 0.02 * np.abs(theirs).max()
