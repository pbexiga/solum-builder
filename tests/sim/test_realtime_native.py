"""solum-engine on hand-written element lists (engine/README.md): against numbers worked by hand
and against ngspice, in every build this processor can run. Drawn circuits: the parity suite."""

import hashlib
import math
import re
from itertools import pairwise
from pathlib import Path

import numpy as np
import pytest

from solum.realtime.native import (
    FILES,
    LIGHT,
    LOW_LATENCY,
    WARP_TAPS,
    Library,
    RealtimeEngine,
    RealtimeError,
    Resampler,
    Samples,
    load_library,
)
from solum.sim.native import NativeNgspice

ENGINE = Path(__file__).resolve().parents[2] / "engine"
RATE = 96000

FASTEST = load_library()
BUILDS = [load_library(build="x86-64"), FASTEST] if FASTEST.build_name in FILES else [FASTEST]

RC = "V VIN in 0 0 1\nR R1 in out 1000\nC C1 out 0 1e-7\n"
CLIPPER = (
    "V VIN in 0 0 1\nR R1 in out 2200\nC C1 out 0 1e-8\nD D1 out 0 2.32e-9 1.797 0.2449 8e-12 1\n"
)
# 2N3904: polarity IS NF NR BF BR ISE NE ISC NC 1/VAF 1/VAR 1/IKF 1/IKR NKF RE RC RB CBE CBC
NPN = (
    f"1 6.048e-15 1 1 221.5 5.326 0 1.5 1.708e-11 1.582 {1 / 105.1} 0 {1 / 0.4559} 0 0.8007 "
    "0.01413 0.8693 0"
)
NO_CHARGE = "0 1 0 0 1 0 0.5 0"  # its capacitances stay as they rest
STAGE = (
    "R R1 vcc b 1e5\nR R2 b 0 2.2e4\nR RC vcc c 4700\nR RE e 0 1000\nC CIN in b 1e-6\n"
    f"V VIN in 0 0 1\nQ Q1 c b e {NPN} 0 0 {NO_CHARGE}\n"
)
# our TL072 card: gm isat R C headrooms rout iq bias rp, half the supply, a plain tanh
TL072 = "1.13683e-5 1e-5 1.75927e10 5e-13 1.33 1.33 125 0.0014 0 0 9 0 0 bjt"
GAIN_OF_11 = (
    "V VP vp 0 9 0\nV VN vn 0 -9 0\nV VIN in 0 0 1\n"
    f"O U1 in fb vp vn out {TL072}\nR RF out fb 1e4\nR RG fb 0 1000\nR RL out 0 1e4\n"
)
# a 12AU7 stage on 9 V, its coupling capacitor charging through the grid
TRIODE_STAGE = (
    "V VP vp 0 9 0\nV VIN in 0 0 1\nC CIN in g 4.7e-8\nR RG g 0 1e6\nR RP vp p 1e5\n"
    "T V1 p g 0 3.62059e-05 15.4155 2.46097 0.150435 0.000430668 1.32674 6.40272 0.00139744 "
    "16.7524 1.28368 3.8827 122.575 1.9e-12 1.63e-12 1.9e-12\nC CO p out 1e-7\nR RO out 0 1e6\n"
)


@pytest.fixture(params=BUILDS, ids=lambda b: b.build_name)
def library(request: pytest.FixtureRequest) -> Library:
    found: Library = request.param
    return found


def playing(elements: str, *probes: str, library: Library, rate: float = RATE,
            oversampling: int = 1, knobs: tuple[str, ...] = ()) -> RealtimeEngine:  # fmt: skip
    engine = RealtimeEngine(elements, probes or ("out",), rate, knobs, oversampling, library)
    assert engine.rest()
    return engine


def sine(hertz: float, volts: float, seconds: float, rate: float = RATE) -> Samples:
    return volts * np.sin(2 * np.pi * hertz * np.arange(round(seconds * rate)) / rate)


def decibels(x: complex) -> float:
    return 20 * math.log10(abs(x))


def spice_plays(engine: NativeNgspice, lines: str, node: str, volts: float, hertz: float,
                seconds: float) -> Samples:  # fmt: skip
    """ngspice playing a sine at `in`, on the engine's grid."""
    net = f"check\nVIN in 0 DC 0 SIN(0 {volts} {hertz})\n{lines}\n"
    net += f".options reltol=1e-5\n.tran {1 / RATE} {seconds} 0 {1 / (16 * RATE)}\n.end"
    vectors = engine.run(net).plot("tran").vectors
    t = np.arange(round(seconds * RATE)) / RATE
    return np.interp(t, np.asarray(vectors["time"]), np.asarray(vectors[node]))


def test_the_library_was_built_from_this_source() -> None:
    """A changed engine/ that wasn't built would be tested as it was before."""
    names = ["solum_engine.h", "build.sh"]
    names += sorted(f"src/{p.name}" for p in (ENGINE / "src").glob("*.h"))
    names += sorted(f"src/{p.name}" for p in (ENGINE / "src").glob("*.cpp"))
    source = b"".join((ENGINE / name).read_bytes() for name in names)
    assert FASTEST.source_checksum == hashlib.sha256(source).hexdigest(), (
        "engine/ has changed since solum-engine was built: run make dev-image "
        "(on a Mac, make mac-app)"
    )


def test_divider(library: Library) -> None:
    e = playing("V V1 a 0 9 0\nR R1 a out 1000\nR R2 out 0 2000\n", library=library)
    assert e.process(np.zeros(4))[:, 0] == pytest.approx([6.0] * 4, abs=1e-7)
    assert (e.states, e.ports) == (0, 0)


def test_a_current_set_by_volts(library: Library) -> None:
    """1 mA a volt of a 3 V node, out of a 2k: 6 V, and the input the same way."""
    e = playing("V V1 a 0 3 1\nG G1 0 out a 0 1e-3\nR R1 out 0 2000\n", library=library)
    assert e.process(np.array([0.0, 0.5]))[:, 0] == pytest.approx([6.0, 7.0], abs=1e-5)


# 0.7 V on its bias pin's junction is 57 µA; a 10k beside it takes 70 µA
PIN_AMPS = 1e-16 * math.expm1(0.7 / 0.025864926)
OTA = (
    "V VP up 0 9 0\nR RP up vp 1000\nV VN vn 0 -9 0\nV VIN in 0 0 1\n"
    f"I IB 0 i {PIN_AMPS + 7e-5}\nR RI i vn 10000\nR RL out 0 10000\n"
    "A U1 in 0 vp vn out i 1e-16 1 0 0 1.5 {halves} 1 1 9\n"
)


def test_an_ota_by_hand(library: Library) -> None:
    """The bias pin's current steered by tanh(v / 2 kT/q) into 10k: half of it at 28.4 mV, and
    V+ gives twice the current. With the half from V+ off, the other sinks half at rest."""
    e = playing(OTA.format(halves="1 1"), "out", "vp", library=library)
    half, most = 2 * 0.025864926 * math.atanh(0.5), PIN_AMPS * 1e4
    assert abs(e.transfer([100.0])[0]) == pytest.approx(most / (2 * 0.025864926), rel=1e-4)
    out = e.process(np.array([0.0, half, -half, 5.0]))
    assert out[:, 0] == pytest.approx([0, most / 2, -most / 2, most], abs=1e-5)
    assert out[0, 1] == pytest.approx(9 - 2 * PIN_AMPS * 1e3, abs=1e-5)
    sinking = playing(OTA.format(halves="0 1"), library=library)
    assert sinking.process(np.zeros(1))[0, 0] == pytest.approx(-most / 2, abs=1e-5)


def test_rc_corner(library: Library) -> None:
    e = playing(RC, library=library)
    corner = 1 / (2 * math.pi * 1000 * 1e-7)  # 1592 Hz
    # the trapezoidal rule plays f as tan(pi f / rate) rate / pi: ten times the corner lands at
    # 17.5 kHz, 0.83 dB too low, which the warp filter puts back
    late = math.tan(math.pi * 10 * corner / RATE) * RATE / math.pi / corner
    down = [decibels(h) for h in e.transfer([20, corner, 10 * corner])]
    squeezed = -10 * math.log10(1 + late**2)
    assert squeezed == pytest.approx(-20.87, abs=0.01)
    assert down == pytest.approx([0, -3.01, squeezed], abs=0.02)
    e.set_warp(e.design_warp())
    warped = [decibels(h) for h in e.transfer([20, corner, 10 * corner])]
    assert warped == pytest.approx([0, -3.0103, -20.0432], abs=0.02)


def test_rl_corner(library: Library) -> None:
    e = playing("V VIN in 0 0 1\nL L1 in out 0.1\nR R1 out 0 1000\n", library=library)
    corner = 1000 / (2 * math.pi * 0.1)
    assert decibels(e.transfer([corner])[0]) == pytest.approx(-3.0103, abs=0.02)


def test_what_a_small_signal_hears_is_what_is_played(library: Library) -> None:
    e = playing(CLIPPER, library=library)
    heard = e.transfer([1000])[0]
    out = e.process(sine(1000, 1e-4, 0.1))[-RATE // 100 :, 0]  # ten cycles, settled
    assert np.abs(np.fft.rfft(out))[10] / len(out) * 2 == pytest.approx(1e-4 * abs(heard), rel=1e-4)


def test_diode_clipper_against_ngspice(engine: NativeNgspice, library: Library) -> None:
    card = ".model D D(is=2.32e-09 n=1.797 rs=0.2449 cjo=4e-12)"
    lines = f"R1 in out 2200\nC1 out 0 1e-8\nD1 out 0 D\nD2 0 out D\n{card}"
    reference = spice_plays(engine, lines, "out", 1.0, 500, 0.01)
    out = playing(CLIPPER, library=library).process(sine(500, 1.0, 0.01))[:, 0]
    assert np.abs(reference).max() == pytest.approx(0.54, abs=0.06)  # it does clip
    assert np.abs(out - reference).max() < 2e-3


def test_transistor_stage_against_ngspice(engine: NativeNgspice, library: Library) -> None:
    card = (".model N NPN(is=6.048e-15 bf=221.5 ikf=0.4559 vaf=105.1 br=5.326 isc=1.708e-11 "
            "nc=1.582 re=0.01413 rc=0.8693 nkf=0.8007)")  # fmt: skip
    lines = ("VCC vcc 0 9\nR1 vcc b 1e5\nR2 b 0 2.2e4\nRC vcc c 4700\nRE e 0 1000\n"
             f"CIN in b 1e-6\nQ1 c b e N\n{card}")  # fmt: skip
    reference = spice_plays(engine, lines, "c", 1.0, 500, 0.01)
    e = playing("V V1 vcc 0 9 0\n" + STAGE, "c", library=library)
    out = e.process(sine(500, 1.0, 0.01))[:, 0]
    assert out[0] == pytest.approx(reference[0], abs=1e-3)
    assert np.ptp(reference) > 4
    assert np.abs(out - reference).max() < 0.01


def test_jfet_follower_against_ngspice(engine: NativeNgspice, library: Library) -> None:
    lines = ("VDD d 0 9\nRG in 0 1e6\nRS s 0 1e4\nJ1 d in s N\n"
             ".model N NJF(vto=-2 beta=1e-3 lambda=0.002 is=1e-14)")  # fmt: skip
    reference = spice_plays(engine, lines, "s", 1.0, 500, 0.01)
    e = playing("V VDD d 0 9 0\nV VIN in 0 0 1\nR RS s 0 1e4\n"
                "J J1 d in s 1 -2 1e-3 0.002 1e-14 0 0 0 0\n", "s", library=library)  # fmt: skip
    assert np.abs(e.process(sine(500, 1.0, 0.01))[:, 0] - reference).max() < 1e-3


@pytest.mark.parametrize("sign", [1, -1], ids=["N", "P"])
def test_a_mosfet_conducts_both_ways(engine: NativeNgspice, library: Library, sign: int) -> None:
    """A switch held half open with the signal through it: its drain above its source and below,
    LAMBDA, THETA and MTRIODE at work, and 2 nF at its gate that moves. The body diode is an
    element of its own."""
    lines = (f"VG g1 0 {3 * sign}\nR1 in d 1000\nR2 s 0 1000\nRG g1 g 10000\nM1 d g s N\n"
             f".model N VDMOS({'pchan ' * (sign < 0)}vto={2 * sign} kp=5e-3 lambda=0.03 theta=0.1 "
             "ksubthres=0.2 subshift=0.05 mtriode=1.5 rd=2 rs=3 rg=50 cgs=1e-10 cgdmin=1e-10 "
             "cgdmax=2e-9 a=0.5 cjo=0 is=1e-13)")  # fmt: skip
    reference = spice_plays(engine, lines, "s", 4.0, 1000, 0.01)
    at_rest = 1e-10 + 1.9e-9 * (math.pi / 2 + math.tanh(1.5)) / (1 + math.pi / 2)  # gate 3 V up
    ends = "s d" if sign > 0 else "d s"
    e = playing(f"V VG g1 0 {3 * sign} 0\nV VIN in 0 0 1\nR R1 in d 1000\nR R2 s 0 1000\n"
                f"R RG g1 g 10000\nD D1 {ends} 1e-13 1 0 0 0\n"
                f"M M1 d g s {sign} {2 * sign} 5e-3 0.03 0.1 0.2 0.05 1.5 2 3 50 1e-10 {at_rest} "
                "1e-10 2e-9 0.5\n", "s", library=library)  # fmt: skip
    out = e.process(sine(1000, 4.0, 0.01))[:, 0]
    assert reference.max() > 0.5 and reference.min() < -0.5
    assert np.abs(out - reference).max() < 5e-3


def test_a_power_mosfets_gate_charge_moves(engine: NativeNgspice) -> None:
    """An IRF740 as a boost, 2 nF from its drain to its gate that a loud note turns up and down.
    Here and not with the drawn circuits: at its usual tolerance ngspice's own answer moves by
    0.3 dB with its step."""
    lines = ("VCC vcc 0 9\nR9 in i 10000\nC1 i g 1e-7\nR1 vcc g 1e6\nR2 g 0 1e6\nR3 vcc d 4700\n"
             "R4 s 0 1000\nC3 s 0 1e-5\nM1 d g s N\n.model N VDMOS(vto=4.2612 kp=10.63 "
             "ksubthres=0.32888 mtriode=0.89385 lambda=0.0028292 rs=0.030822 rd=0.32065 "
             "cgs=1.1467e-09 cgdmax=2.238e-09 cgdmin=1e-14 a=0.51919 cjo=0)")  # fmt: skip
    reference = spice_plays(engine, lines, "d", 1.0, 200, 0.05)
    start = ("V VCC vcc 0 9 0\nV VIN in 0 0 1\nR R9 in i 10000\nC C1 i g 1e-7\nR R1 vcc g 1e6\n"
             "R R2 g 0 1e6\nR R3 vcc d 4700\nR R4 s 0 1000\nC C3 s 0 1e-5\n"
             "M M1 d g s 1 4.2612 10.63 0.0028292 0 0.32888 0 0.89385 0.32065 0.030822 0 "
             "1.1467e-09 ")  # fmt: skip
    gate, drain = playing(f"{start}0 0 0 1\n", "g", "d", library=FASTEST).process([0.0])[0]
    x, swing = 0.51919 * (gate - drain), 2.238e-09 / (1 + math.pi / 2)
    farads = 2.238e-09 - swing + swing * (math.tanh(x) if x > 0 else math.atan(x))
    moves = playing(f"{start}{farads} 1e-14 2.238e-09 0.51919\n", "d", library=FASTEST)
    stays = playing(f"{start}{farads} 0 0 1\n", "d", library=FASTEST)
    x200 = sine(200, 1.0, 0.05)
    off = [np.sqrt(np.mean((e.process(x200)[:, 0] - reference) ** 2)) for e in (moves, stays)]
    assert np.ptp(reference) > 2
    assert off[0] < 0.01 and off[1] > 0.05, off


def test_opamp_gain_and_clipping(library: Library) -> None:
    e = playing(GAIN_OF_11, library=library)
    assert abs(e.transfer([100])[0]) == pytest.approx(11, rel=2e-3)
    assert np.abs(e.process(sine(100, 0.5, 0.02))).max() == pytest.approx(5.5, rel=3e-3)
    loud = e.process(sine(100, 5.0, 0.02))[:, 0]
    # to 1.33 V of the 9 V rails, less what 125 ohms loses to the load
    assert (loud.max(), loud.min()) == pytest.approx((7.67, -7.67), abs=0.15)


def test_supply_through_a_protection_diode(engine: NativeNgspice) -> None:
    """At rest nothing but that diode feeds the circuit, and the engine's reduced equations see
    1e12 ohms there: the Fuzz War's rest came out tens of millivolts off, by another amount in
    each build, until it was polished on the whole network."""
    diode = "V V1 v 0 9 0\nD D100 v vcc 8.823e-05 2.334 0.01307 0 0\nC C100 vcc 0 1e-4\n"
    lines = ("V1 v 0 9\nD1 v vcc D\nR1 vcc b 1e5\nR2 b 0 2.2e4\nRC vcc c 4700\nRE e 0 1000\n"
             "Q1 c b e N\n.model D D(is=8.823e-05 n=2.334 rs=0.01307)\n"
             ".model N NPN(is=6.048e-15 bf=221.5 ikf=0.4559 vaf=105.1 br=5.326 isc=1.708e-11 "
             "nc=1.582 re=0.01413 rc=0.8693 nkf=0.8007)")  # fmt: skip
    op = engine.run(f"check\n{lines}\n.op\n.end").plot("op").vectors
    nodes = ("vcc", "b", "c", "e")
    rests = [playing(diode + STAGE, *nodes, library=b).process(np.zeros(1))[0] for b in BUILDS]
    for rest in rests:
        assert rest == pytest.approx([float(op[n][0]) for n in nodes], abs=1e-3)
    for one, other in pairwise(rests):
        assert one == pytest.approx(other, abs=1e-6)


def test_the_builds_play_the_same() -> None:
    x = sine(220, 2.0, 0.05)
    outs = [playing(CLIPPER, library=b).process(x) for b in BUILDS]
    for one, other in pairwise(outs):
        assert np.abs(one - other).max() < 1e-5


def test_silence_stays_at_rest(library: Library) -> None:
    e = playing("V V1 vcc 0 9 0\n" + STAGE, "c", library=library)
    out = e.process(np.zeros(RATE))[:, 0]
    assert 0 < out[0] < 9
    assert np.ptp(out) < 1e-6


@pytest.mark.parametrize(
    "elements", [CLIPPER, GAIN_OF_11, "V V1 vcc 0 9 0\nR RO c out 1\n" + STAGE]
)
def test_a_five_volt_square_never_blows_up(elements: str, library: Library) -> None:
    e = playing(elements, library=library)
    out = e.process(5 * np.sign(sine(82, 1.0, 0.25)))
    assert np.isfinite(out).all() and np.abs(out).max() < 12
    assert e.counts().resets == 0


def test_a_failed_run_goes_back_to_rest(library: Library) -> None:
    """Whatever comes in, no NaN goes out, and it plays on."""
    e = playing(CLIPPER, library=library)
    x = sine(500, 1.0, 0.01)
    before = e.process(x)
    broken = e.process([0.5, math.nan, 0.5])
    assert np.isfinite(broken).all() and broken[1, 0] == 0
    assert e.counts().resets == 1
    e.rest()
    assert e.process(x) == pytest.approx(before, abs=1e-5)


def lost_at(volts: np.ndarray, library: Library) -> tuple[RealtimeEngine, Samples]:
    e = playing(TRIODE_STAGE, library=library)
    return e, e.process(volts)[:, 0]


def test_a_circuit_it_cant_solve_is_muted(library: Library) -> None:
    """Two thousand volts into a grid: more steps than a sample may have. The output fades within
    a few milliseconds, the work stays bounded, and it plays on a quarter of a second after."""
    usual = sine(220, 0.3, 0.5)
    e, before = lost_at(usual, library)
    assert e.counts().mutes == 0 and not e.muted and e.trouble is None
    out = e.process(sine(3000, 2000, 0.1))[:, 0]
    assert e.muted and e.trouble == "V1"
    counts = e.counts()
    assert counts.mutes == 1 and counts.unsolved > 1000 and counts.resets == 0
    assert np.abs(out).max() < 12 and not out[RATE // 100 :].any()
    assert counts.steps < 25 * (len(out) + len(usual))
    after = e.process(usual)[:, 0]
    assert not e.muted and e.counts().mutes == 1
    assert not after[: RATE // 5].any()
    assert after[-RATE // 10 :] == pytest.approx(before[-RATE // 10 :], abs=0.02)


@pytest.mark.parametrize("volts", [40, 60, 80])
def test_a_large_jump_into_a_grid_is_solved(volts: float, library: Library) -> None:
    """As between a tube pedal's stages, in light mode: at 2 V a step it takes dozens (D-1042)."""
    e = playing(TRIODE_STAGE, library=library, rate=48000, oversampling=LIGHT)
    e.process(volts * np.sign(sine(82, 1, 0.1, 48000)))
    counts = e.counts()
    assert (counts.unsolved, counts.mutes) == (0, 0)


def test_rest_opens_the_mute(library: Library) -> None:
    e, _ = lost_at(sine(3000, 2000, 0.05), library)
    assert e.muted
    e.rest()
    assert not e.muted and e.process(sine(220, 0.3, 0.05)).any()


def test_loudness_never_mutes(library: Library) -> None:
    e = playing(RC, library=library)
    assert np.abs(e.process(sine(100, 5e4, 0.1))).max() > 4e4
    assert (e.counts().mutes, e.muted) == (0, False)


def test_a_reset_mutes_at_once(library: Library) -> None:
    e = playing(CLIPPER, library=library)
    x = sine(500, 1.0, 0.002)
    assert e.process(x).any()
    x[64] = math.nan
    assert not e.process(x)[64:].any()
    assert e.muted


def test_counts(library: Library) -> None:
    e = playing(CLIPPER, library=library)
    e.process(sine(500, 0.3, 0.01))
    counts = e.counts()
    assert counts.samples == 960 and 960 <= counts.steps < 3 * 960
    assert (counts.finer, counts.retried, counts.unsolved) == (0, 0, 0)
    assert (counts.resets, counts.mutes) == (0, 0)


def test_hard_samples_are_taken_in_finer_steps(engine: NativeNgspice) -> None:
    """A diode that opens within a sample: how far into it is heard."""
    lines = ("R1 in out 2200\nC1 out 0 1e-8\nD1 out 0 D\nD2 0 out D\n"
             ".model D D(is=2.32e-9 n=1.797 rs=0.2449 cjo=4e-12)")  # fmt: skip
    reference = spice_plays(engine, lines, "out", 5.0, 6000, 0.01)
    e = playing(CLIPPER, library=FASTEST)
    out = e.process(sine(6000, 5.0, 0.01))[:, 0]
    assert e.counts().finer > 100 and e.counts().retried == 0
    assert np.abs(out - reference)[RATE // 1000 :].max() < 0.02


def test_a_large_transistors_charge_moves(engine: NativeNgspice) -> None:
    """A germanium transistor, 200 pF and 0.1 µs, driven to both its ends."""
    lines = ("V1 vcc 0 9\nR1 in b 1e4\nR2 vcc b 4.7e5\nRC vcc out 4700\nQ1 out b 0 N\n"
             ".model N NPN(is=2.9e-5 bf=108 br=9.2 "
             "cjc=1.96e-10 vjc=0.75 mjc=0.33 tf=1.06e-7)")  # fmt: skip
    reference = spice_plays(engine, lines, "out", 2.0, 3000, 0.01)
    start = ("V VCC vcc 0 9 0\nV VIN in 0 0 1\nR R1 in b 1e4\nR R2 vcc b 4.7e5\n"
             "R RC vcc out 4700\n"
             "Q Q1 out b 0 1 2.9e-5 1 1 108 9.2 0 1.5 0 2 0 0 0 0 0.5 0 0 0 ")  # fmt: skip
    rest = playing(f"{start}0 0 {NO_CHARGE}\n", "b", "out", library=FASTEST).process([0.0])[0]
    base, collector = rest
    amps = (9 - collector) / 4700
    farads = f"{1.06e-7 * amps / 0.02586} {1.96e-10 / (1 + (collector - base) / 0.75) ** 0.33}"
    moves = f"{start}{farads} 0 0.75 0.33 1.96e-10 0.75 0.33 0.5 1.06e-7\n"
    stands = f"{start}{farads} {NO_CHARGE}\n"
    x = sine(3000, 2.0, 0.01)
    off = [
        (playing(e, library=FASTEST).process(x)[:, 0] - reference).std() for e in (moves, stands)
    ]
    assert off[0] < off[1] / 5


def test_block_size_makes_no_difference(library: Library) -> None:
    x = sine(220, 1.0, 0.02, 48000)
    whole = playing(CLIPPER, library=library, rate=48000, oversampling=2).process(x)
    for size in (1, 7, 64, 100):
        e = playing(CLIPPER, library=library, rate=48000, oversampling=2)
        parts = [e.process(x[k : k + size]) for k in range(0, len(x), size)]
        assert np.array_equal(np.concatenate(parts), whole)


def test_turning_a_knob_is_the_same_as_drawing_it_there(library: Library) -> None:
    def low_pass(ohms: float) -> str:
        return CLIPPER.replace("R R1 in out 2200", f"R R1 in out {ohms}")

    turned = playing(low_pass(2200), library=library, knobs=("R1",))
    turned.set_knobs([47000])
    assert turned.rest()
    drawn = playing(low_pass(47000), library=library)
    x = sine(500, 1.0, 0.01)
    assert turned.process(x) == pytest.approx(drawn.process(x), abs=1e-6)
    assert turned.design_warp([47000]) == pytest.approx(drawn.design_warp(), abs=1e-6)


def test_more_knobs_than_a_pedal_has(library: Library) -> None:
    names = tuple(f"R{k}" for k in range(20))
    chain = "V VIN n0 0 0 1\n" + "".join(f"R {r} n{k} n{k + 1} 50\n" for k, r in enumerate(names))
    e = playing(chain + "R RL n20 0 1000\n", "n20", library=library, knobs=names)
    e.set_knobs([100] * 20)
    assert e.process([3.0])[0, 0] == pytest.approx(1.0, abs=1e-7)  # 1000 of 3000 ohms


@pytest.mark.parametrize("rate", [44100, 48000, 96000])
def test_oversampling_is_flat_to_20_khz(rate: float, library: Library) -> None:
    wire = "V VIN in 0 0 1\nR R1 in out 1\nR R2 out 0 1e6\n"
    e = playing(wire, library=library, rate=rate, oversampling=2)
    for hertz in (100, 5000, 20000):
        x = sine(hertz, 1.0, 0.05, rate)
        out, late = e.process(x)[:, 0], e.latency
        settled = slice(4 * late, None)
        delayed = np.concatenate([np.zeros(late), x[: len(x) - late]])
        assert np.abs(out[settled] - delayed[settled]).max() < 3e-3
    assert e.latency < rate * 1.5e-3


@pytest.mark.parametrize("rate", [44100, 48000])
def test_low_latency_is_as_loud_and_a_tenth_as_late(rate: float, library: Library) -> None:
    """What an impulse comes out as, with the usual filters and the prompt ones: the same loudness
    to 20 kHz, and the delay by its phase, as its peak says little (D-1044)."""
    wire = "V VIN in 0 0 1\nR R1 in out 1\nR R2 out 0 1e6\n"
    hertz = np.array([100, 1000, 5000, 10000, 15000, 20000])
    impulse = np.zeros(2048)
    impulse[0] = 1
    n = np.arange(len(impulse))
    turns = np.exp(-2j * np.pi * np.outer(hertz, n) / rate)

    def measured(mode: int) -> tuple[RealtimeEngine, Samples, Samples]:
        e = playing(wire, library=library, rate=rate, oversampling=mode)
        out = e.process(impulse)[:, 0]
        heard = turns @ out
        return e, np.abs(heard), ((turns @ (n * out)) / heard).real

    usual, loud, late = measured(0)
    prompt, as_loud, later = measured(LOW_LATENCY)
    assert 20 * np.log10(as_loud / loud) == pytest.approx(0, abs=0.001)
    assert late == pytest.approx(usual.latency, abs=0.01)
    assert prompt.latency == 3
    assert (later[:3] / rate * 1e3 < 0.08).all()  # ms, up to 5 kHz
    if rate == 48000:
        assert later / rate * 1e3 == pytest.approx(
            [0.061, 0.061, 0.064, 0.075, 0.1, 0.177], abs=1e-3
        )


@pytest.mark.parametrize("mode", [0, LOW_LATENCY])
def test_the_oversampling_by_itself_is_the_engines(mode: int, library: Library) -> None:
    """Up, the engine at twice the rate, and down: the same as the engine that does all of it."""
    x = sine(3000, 2.0, 0.02)
    alone = Resampler(48000, mode, library)
    whole = playing(CLIPPER, library=library, rate=48000, oversampling=mode)
    inner = playing(CLIPPER, library=library, rate=96000)
    parts = [alone.up(each) for each in np.split(x, 8)]  # it remembers from one block to the next
    ours = alone.down(inner.process(np.concatenate(parts))[:, 0])
    assert ours == pytest.approx(whole.process(x)[:, 0], abs=1e-9)
    assert alone.latency == whole.latency


def test_the_oversampling_by_itself_refuses_what_it_cant(library: Library) -> None:
    for rate, mode in ((22050, 0), (48000, LIGHT), (48000, 2)):
        with pytest.raises(RealtimeError):
            Resampler(rate, mode, library)


def test_low_latency_changes_nothing_where_there_is_no_oversampling(library: Library) -> None:
    x = sine(3000, 2.0, 0.02)
    usual, prompt = (
        playing(CLIPPER, library=library, rate=96000, oversampling=mode)
        for mode in (0, LOW_LATENCY)
    )
    assert prompt.latency == 0
    assert np.array_equal(prompt.process(x), usual.process(x))


def test_oversampling_is_the_engines_choice(library: Library) -> None:
    assert playing(RC, library=library, rate=48000, oversampling=0).latency > 0
    assert playing(RC, library=library, rate=96000, oversampling=0).latency == 0


@pytest.mark.parametrize("elements", [CLIPPER, TRIODE_STAGE], ids=["clipper", "triode"])
def test_the_same_note_twice(elements: str, library: Library) -> None:
    """Rest leaves nothing behind, whatever was played before it and wherever the knobs went: to
    the last bit, as a hard sample can turn on it. The Black Eye's note came out up to 2
    thousandths of its peak different, a Bluesbreaker's harsh one 9 % (D-1021)."""
    knob, drawn = ("R1", 2200) if elements == CLIPPER else ("RP", 1e5)
    e = playing(elements, library=library, rate=48000, oversampling=2, knobs=(knob,))
    e.set_warp(e.design_warp([drawn]))
    note, harsh = (sine(f, 5.0, 0.0201, 48000) for f in (220, 7000))
    outs = []
    for before in (note[:0], harsh, note[:101], harsh[:7]):
        e.set_knobs([3 * drawn])
        e.process(before)
        e.set_knobs([drawn])
        assert e.rest()
        outs.append(e.process(note))
    assert e.counts().finer > 0  # the finer steps' solver is in it too
    for again in outs[1:]:
        assert np.array_equal(again, outs[0])


def test_listening_elsewhere_doesnt_disturb_it(library: Library) -> None:
    """A Scope moves from node to node while the amp plays on. To rounding, not to the last bit:
    how many rows are taken at once decides whether the compiler fuses a multiply and an add."""

    def made() -> RealtimeEngine:
        e = playing(TRIODE_STAGE, "out", "p", "g", library=library, rate=48000, oversampling=2)
        e.set_warp(e.design_warp())
        assert e.rest()
        return e

    x = sine(220, 1.0, 0.06, 48000)
    whole, e = made().process(x), made()
    e.set_probes(["out"])
    parts = [e.process(x[:960])]
    e.set_probes(["g", "out"])
    parts.append(e.process(x[960:1920]))
    e.set_probes(["p", "out", "g"])
    parts.append(e.process(x[1920:]))
    assert [p.shape for p in parts] == [(960, 1), (960, 2), (960, 3)]
    heard = np.concatenate([parts[0][:, 0], parts[1][:, 1], parts[2][:, 1]])
    assert heard == pytest.approx(whole[:, 0], abs=1e-9)
    # one that is new is there from the first sample, and right once its filters have filled
    grid, plate = parts[1][:, 0], parts[2][:, 0]
    assert np.abs(grid).max() < 2.5 and np.abs(grid - whole[960:1920, 2])[100:].max() < 1e-4
    assert plate.min() > 0 and plate.max() < 9
    assert np.abs(plate - whole[1920:, 1])[100:].max() < 1e-4
    assert parts[2][:, 2] == pytest.approx(whole[1920:, 2], abs=1e-6)  # heard before: no gap


def test_each_probe_has_its_own_warp_filter(library: Library) -> None:
    """Designed and handed over while it isn't heard, it's there when it is."""
    e = playing(RC, "in", "out", library=library)
    both = e.design_warp()
    e.set_probes(["out"])
    assert e.design_warp() == pytest.approx(both[1:], abs=1e-12)
    corner = 10 / (2 * math.pi * 1000 * 1e-7)
    e.set_probes(["in", "out"])
    e.set_warp(both)
    e.set_probes(["out"])
    assert decibels(e.transfer([corner], probe=1)[0]) == pytest.approx(-20.0432, abs=0.02)


def test_refused_probes(library: Library) -> None:
    e = playing(RC, "in", "out", library=library)
    for wrong in ([], ["out", "out"], ["c"]):
        with pytest.raises(RealtimeError):
            e.set_probes(wrong)
    assert e.process([1.0]).shape == (1, 2)  # as before
    e.set_probes(["out"])
    with pytest.raises(RealtimeError, match="isn't heard"):
        e.transfer([100.0], probe=0)


def test_the_version_is_the_headers(library: Library) -> None:
    header = (ENGINE / "solum_engine.h").read_text()
    numbers = re.findall(r"#define SOLUM_ENGINE_(?:MAJOR|MINOR) (\d+)", header)
    assert library.version == ".".join(numbers)


def test_the_modes_are_the_headers() -> None:
    header = (ENGINE / "solum_engine.h").read_text()
    for name, mode in (("LIGHT", LIGHT), ("LOW_LATENCY", LOW_LATENCY)):
        assert re.findall(rf"#define SOLUM_ENGINE_{name} \((-\d+)\)", header) == [str(mode)]


@pytest.mark.parametrize("rate", [44100, 48000, 96000])
def test_light_mode_has_no_delay_at_any_rate(rate: float, library: Library) -> None:
    assert playing(RC, library=library, rate=rate, oversampling=LIGHT).latency == 0


def test_light_modes_treble_is_right_up_to_12_khz(library: Library) -> None:
    """At 48 kHz, two low-passes at 8 kHz with a buffer between (D-1023). Without its filter
    the engine would be 3.1 dB low at 12 kHz; at 96 kHz light mode's is normal mode's."""
    two = "V VIN in 0 0 1\nR R1 in a 1000\nC C1 a 0 2e-8\nG G1 0 b a 0 0.001\n"
    two += "R R2 b 0 1000\nR R3 b out 1e5\nC C2 out 0 2e-10\n"

    def off(rate: float, hertz: float, mode: int) -> float:
        e = playing(two, library=library, rate=rate, oversampling=mode)
        e.set_warp(e.design_warp())
        true = 1 / (1 + 2j * np.pi * hertz * 2e-5) / (1 + 2j * np.pi * hertz * 2.02e-5)
        return decibels(e.transfer([hertz])[0] / true)

    for hertz in (1000, 6000, 11500):
        assert off(48000, hertz, LIGHT) == pytest.approx(0, abs=0.1)
    assert off(48000, 20000, LIGHT) < -5
    assert off(48000, 20000, 0) == pytest.approx(0, abs=0.1)
    assert off(96000, 20000, LIGHT) == pytest.approx(0, abs=0.1)


def test_light_mode_takes_hard_samples_in_fewer_parts(library: Library) -> None:
    """The same samples are hard, and cost fewer steps each."""
    x = sine(3000, 5.0, 0.05, 48000)
    spent = []
    for mode in (1, LIGHT):
        e = playing(GAIN_OF_11, library=library, rate=48000, oversampling=mode)
        e.process(x)
        spent.append(e.counts())
    normal, light = spent
    assert light.finer > 100
    assert light.steps < 0.8 * normal.steps


def test_rest_doesnt_click(library: Library) -> None:
    """A probe with volts at rest is there from the first sample, through the filters too."""
    e = playing("V V1 vcc 0 9 0\n" + STAGE, "c", library=library, rate=48000, oversampling=2)
    e.set_warp(e.design_warp())
    e.rest()
    assert np.ptp(e.process(np.zeros(500))) < 1e-5


def test_the_warp_filter_lets_go_of_a_clipped_wave(library: Library) -> None:
    """It puts back what a small signal loses; on a clipped one that would be an overshoot."""

    def peak(volts: float, warped: bool) -> float:
        e = playing(CLIPPER, library=library)
        if warped:
            e.set_warp(e.design_warp())
            assert e.rest()
        return float(np.abs(e.process(sine(15000, volts, 0.02))[RATE // 100 :]).max())

    quiet, loud = (peak(volts, True) / peak(volts, False) for volts in (1e-3, 5.0))
    assert quiet > 1.05
    assert loud == pytest.approx(1, abs=0.01)


def test_a_new_warp_filter_fades_in(library: Library) -> None:
    e = playing(RC, library=library)
    e.process(np.ones(2000))
    louder = np.zeros((1, WARP_TAPS))
    louder[0, 0] = 2.0
    e.set_warp(louder)
    out = e.process(np.ones(64))[:, 0]
    assert np.diff(out) == pytest.approx([1 / 64] * 63, abs=1e-6)
    assert out[-1] == pytest.approx(2.0, abs=1e-6)


@pytest.mark.parametrize(
    ("elements", "probe", "message"),
    [
        ("X X1 a b 1\n", "a", "element X1 is of a kind the engine doesn't know"),
        ("R R1 a\n", "a", "element R1 has too few values"),
        ("R R1 a 0 1 2\n", "a", "element R1 has too many values"),
        ("R R1 a 0 4k7\n", "a", "element R1 has '4k7' for a number"),
        ("R R1 a 0 0\n", "a", "element R1 has a value that must be above 0"),
        ("R R1 a 0 1\nR R1 a 0 2\n", "a", "element R1 is there twice"),
        ("R R1 a 0 1\n", "b", "no node called b"),
        ("R R1 a 0 1\n", "", "no probe was asked for"),
        ("V V1 a 0 9 0\nV V2 a 0 5 0\n", "a", "the circuit has no solution"),
        ("".join(f"D D{k} a{k} 0 1e-9 1 0 0 0\n" for k in range(65)), "a0", "too many nonlinear"),
    ],
)
def test_refusals(elements: str, probe: str, message: str) -> None:
    with pytest.raises(RealtimeError, match=message):
        RealtimeEngine(elements, [probe] if probe else [], RATE)


def test_refused_rates_and_knobs() -> None:
    with pytest.raises(RealtimeError, match="44100"):
        RealtimeEngine(RC, ["out"], 22050)
    with pytest.raises(RealtimeError, match="no resistor called R9"):
        RealtimeEngine(RC, ["out"], RATE, ["R9"])
    e = RealtimeEngine(RC, ["out"], RATE, ["R1"])
    with pytest.raises(ValueError, match="1 knob resistors, not 2"):
        e.set_knobs([1, 2])
    with pytest.raises(RealtimeError, match="above 0"):
        e.set_knobs([0])
    with pytest.raises(RealtimeError, match="no probe 3"):
        e.transfer([100], probe=3)
