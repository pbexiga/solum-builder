"""How a circuit plays in solum-engine: how close that is to ngspice (D-1004), what it costs and
whether hard inputs break it (D-1006). `check_live` is all of it, for `solum live`."""

import itertools
import math
import time
from collections.abc import Container, Mapping
from dataclasses import dataclass, field

import numpy as np
from numpy.typing import NDArray

from solum.analysis.measures import to_db
from solum.circuit.schema import Circuit, Pot, Switch
from solum.netlist import Ac
from solum.realtime.compile import NotPlayable, Refusal, knob_ohms
from solum.realtime.native import LIGHT, Library, RealtimeEngine, Samples
from solum.realtime.pedal import buffered, compile_pedal
from solum.simulate import Simulator

RATE = 96000  # the rate the marks are held at: the engine doesn't oversample there
HEARD = Ac(start=20.0, stop=20e3, per_decade=20)
TONE = 200.0  # Hz: its cycle is a whole number of samples at RATE
# a tone from rest, and how many of its last cycles are measured: a fuzz's bias takes most of
# that to settle, and until it has, a harmonic passing through nothing reads decibels off
SECONDS, CYCLES = 0.4, 10
HARMONICS = 5
FAINT_DB = -60.0  # harmonics further than this under the first aren't compared
SILENT = 1e-6  # volts at the amp: under it in both there is no sound to compare
# ngspice's longest step in a tone, as a rate: within 0.12 dB of its own answer at 768 kHz on
# every starter (half this rate is up to 2.7 dB off; 384 kHz is within 0.06)
STEP_RATE = 96000
NOTHING = 1e-3  # volts out for `HARD` in: under it at every setting, a pedal is silent
PLAYER_RATE = 48000  # solum-player's; its usual quality is worked out at RATE
RESPONSE_DB, HARMONICS_DB = 0.5, 1.0  # the marks (D-1004)
# what the loudest starters give, every knob up, for a `LOUD` note: 7.2 V at the peak, 3.7 V from
# one sample to the next at 48 kHz (D-1041)
PEDAL_VOLTS, PEDAL_GAIN = 7.2, 4.0
LOUD, HARD = 1.0, 5.0  # volts at the peak: a hard-picked note, and more than any guitar gives
# the block the cost is timed in, a usual one for a sound card; each is timed a few times and
# the quickest counts, as whatever else the computer did isn't the engine's
BLOCK, PASSES = 64, 3
MANY_KNOBS = 6  # with more, not every combination of them is tried
MANY_POSITIONS = 32  # the switches' too: with more combinations, each switch alone


@dataclass
class Player:
    """`circuit` in the engine, at rest, its warp filter set, heard where the amp is. Raises
    `NotPlayable` when a part can't be played."""

    sim: Simulator
    drawn: Circuit
    rate: float = RATE
    oversampling: int = 0  # as `RealtimeEngine` has it
    library: Library | None = None
    circuit: Circuit = field(init=False)  # as it's playing: trimmers solved, knobs turned
    engine: RealtimeEngine = field(init=False)
    output: str = field(init=False)  # the net the amp is on
    rested: bool = field(init=False)  # its operating point was found
    _parts: Mapping[str, str] = field(init=False)  # each element's name → its part's ref

    def __post_init__(self) -> None:
        pedal = compile_pedal(self.sim, self.drawn)
        self.circuit, self.output = pedal.circuit, pedal.output
        self._parts = pedal.elements.parts
        self.engine = RealtimeEngine(
            pedal.elements.text, [pedal.probe], self.rate,
            tuple(knob_ohms(self.circuit)), self.oversampling, library=self.library,
        )  # fmt: skip
        self._settle()

    def _settle(self) -> None:
        ohms = list(knob_ohms(self.circuit).values())
        self.engine.set_knobs(ohms)
        self.rested = self.engine.rest()
        self.engine.set_warp(self.engine.design_warp(ohms))
        self.engine.rest()  # past the fade to the new filter

    def turn(
        self, rotations: Mapping[str, float], positions: Mapping[str, int] | None = None
    ) -> None:
        """Turn some knobs (a pot's ref → its rotation), put some switches at a position (theirs →
        its index), and go to rest there."""
        for ref, rotation in rotations.items():
            self.circuit = self.circuit.with_part(ref, rotation=rotation)
        for ref, position in (positions or {}).items():
            self.circuit = self.circuit.with_part(ref, position=position)
        self._settle()

    def play(self, volts: Samples) -> Samples:
        """What the amp gets for these guitar volts, from rest."""
        self.engine.rest()
        return self.engine.process(volts)[:, 0]

    @property
    def trouble(self) -> str | None:
        """The part (its ref) the engine gave up on in the last `play`, if it did."""
        return self._parts.get(self.engine.trouble or "")


def response_errors(player: Player) -> tuple[NDArray[np.float64], NDArray[np.float64]]:
    """Frequencies from 20 Hz to 20 kHz, and how many dB the engine's small signal is over
    ngspice's at each."""
    spice = player.sim.ac(player.circuit, HEARD)
    ours = player.engine.transfer(spice.freq)
    return spice.freq, to_db(ours) - to_db(spice.responses[player.output])


def tone_errors(player: Player, volts: float) -> list[float | None]:
    """How many dB the first five harmonics of a tone are over ngspice's, both starting from
    rest; None for one too faint to compare (`FAINT_DB` under the first), and for all of a
    tone neither lets through."""
    grid = np.arange(round(SECONDS * player.rate)) / player.rate
    # ngspice's wave always at RATE: at a slower player's rate its harmonics would fold back as the
    # player's do, and hide them
    window = np.arange(round((SECONDS - CYCLES / TONE) * RATE), round(SECONDS * RATE)) / RATE
    time, waves = player.sim.from_rest(
        player.circuit, TONE, volts, SECONDS, STEP_RATE, [player.output],
        keep_from=float(window[0] - 1 / TONE),
    )  # fmt: skip
    theirs = _harmonics(np.interp(window, time, waves[player.output]))
    played = player.play(volts * np.sin(2 * np.pi * TONE * grid))
    ours = _harmonics(played[-round(CYCLES * player.rate / TONE) :])
    silence = float(to_db(np.array([SILENT + 0j]))[0])
    if max(ours[0], theirs[0]) < silence:
        return [None] * HARMONICS
    faint = theirs < theirs[0] + FAINT_DB
    return [None if f else float(d) for f, d in zip(faint, ours - theirs, strict=True)]


def _harmonics(wave: Samples) -> NDArray[np.float64]:
    """The first five harmonics' peaks (dB over 1 V) in `CYCLES` whole cycles."""
    lines = np.abs(np.fft.rfft(wave))[CYCLES * np.arange(1, HARMONICS + 1)] * 2 / len(wave)
    return np.asarray(to_db(lines.astype(np.complex128)))


def knob_corners(circuit: Circuit) -> list[dict[str, float]]:
    """Settings that find a circuit's worst (each knob's ref → rotation): every combination of
    the knobs' ends, and of their middles too when there are three or fewer. With more than
    `MANY_KNOBS`: all of them down, all up, and each one alone the other way."""
    knobs = sorted({p.knob for p in circuit.parts if isinstance(p, Pot)})
    if len(knobs) > MANY_KNOBS:
        return [
            dict.fromkeys(knobs, end) | alone
            for end in (0.0, 1.0)
            for alone in ({}, *({k: 1.0 - end} for k in knobs))
        ]
    turns = (0.0, 0.5, 1.0) if len(knobs) <= 3 else (0.0, 1.0)
    return [dict(zip(knobs, t, strict=True)) for t in itertools.product(turns, repeat=len(knobs))]


def switch_settings(circuit: Circuit, fixed: Container[str] = ()) -> list[dict[str, int]]:
    """The drawn switches' positions but the one they're drawn in (each switch's ref → its
    index): every combination, or past `MANY_POSITIONS` of them each switch by itself. `fixed`
    ones stay where they are."""
    switches = {
        p.switch: p for p in circuit.parts if isinstance(p, Switch) and p.switch not in fixed
    }
    drawn = {ref: p.position for ref, p in switches.items()}
    places = [range(len(p.position_names)) for p in switches.values()]
    if math.prod(len(p) for p in places) > MANY_POSITIONS:
        found = [drawn | {ref: k} for ref, at in zip(switches, places, strict=True) for k in at]
    else:
        found = [dict(zip(switches, c, strict=True)) for c in itertools.product(*places)]
    return [setting for setting in found if setting != drawn]


def pluck(volts: float, rate: int = RATE) -> Samples:
    """A hard-picked low E, `volts` at its peak: harmonics that die away, the high ones first."""
    t = np.arange(rate // 8) / rate
    k = np.arange(1, 25)[:, None]
    x = (np.sin(2 * np.pi * 82.4 * k * t) / k * np.exp(-t * (2 + k))).sum(axis=0)
    return np.asarray(volts * x / np.abs(x).max())


def hard_inputs(rate: int = RATE) -> dict[str, Samples]:
    """The stress test's inputs by name, `HARD` volts each."""
    t = np.arange(rate // 16) / rate
    return {
        "a hard-picked low E": pluck(HARD, rate),
        "an 82 Hz square wave": HARD * np.sign(np.sin(2 * np.pi * 82 * t)),
        "a 3 kHz sine wave": HARD * np.sin(2 * np.pi * 3000 * t),
    }


def played_inputs(rate: int = RATE) -> dict[str, Samples]:
    """The loudest a pedal hears when someone plays, by name: a guitar, and a pedal before it."""
    note = pluck(LOUD, rate)
    return {
        "a hard-picked low E": note,
        "a loud pedal before it": PEDAL_VOLTS * np.tanh(PEDAL_GAIN * note),
    }


@dataclass(frozen=True)
class Cost:
    """Shares of one core of this computer (1.0: all of it)."""

    usual: float  # over a loud note
    busiest: float  # in its dearest block


def cost(player: Player) -> Cost:
    """What a loud note costs, timed here."""
    rate = round(player.rate)
    note, size = pluck(LOUD, rate), BLOCK * rate // RATE  # as long a block at any rate
    blocks = np.split(note, range(size, len(note), size))
    seconds = np.empty((PASSES, len(blocks)))
    for row in seconds:
        player.engine.rest()
        for k, block in enumerate(blocks):
            started = time.perf_counter()
            player.engine.process(block)
            row[k] = time.perf_counter() - started
    shares = seconds.min(axis=0) * rate / [len(b) for b in blocks]
    return Cost(float(seconds.min(axis=0).sum() * rate / len(note)), float(shares.max()))


@dataclass(frozen=True)
class Trouble:
    """What went wrong in the stress test, and with the knobs (ref → rotation) or the switches
    (ref → position) where; the others as drawn."""

    knobs: Mapping[str, float]
    input: str | None  # the input the engine was muted on; None: no operating point there
    switches: Mapping[str, int] = field(default_factory=dict)
    part: str | None = None  # the part (its ref) the engine gave up on, when it can tell


@dataclass(frozen=True)
class _Stressed:
    troubles: list[Trouble]
    loudest: float  # volts out at the most


@dataclass(frozen=True)
class LiveCheck:
    """`solum live`'s answers. Refused: `reasons` and nothing else."""

    reasons: tuple[Refusal, ...] = ()
    rested: bool = False  # its operating point was found, as drawn
    # how far the small signal is from ngspice's at most, in any position of the switches...
    response_db: float = 0.0
    response_hz: float = 0.0  # ...and where
    harmonics_db: float | None = None  # the same of a loud note's harmonics; None: no sound
    drawn: Cost = Cost(0.0, 0.0)
    dearest: Cost = Cost(0.0, 0.0)  # at the next two; both empty: as drawn
    dearest_knobs: Mapping[str, float] = field(default_factory=dict)
    dearest_switches: Mapping[str, int] = field(default_factory=dict)
    settings: int = 0  # knob settings tried
    positions: int = 0  # switch settings tried besides the drawn one
    troubles: tuple[Trouble, ...] = ()
    # in solum-player's CPU saver: on what someone can play, and on the hard inputs
    saver_troubles: tuple[Trouble, ...] = ()
    saver_extremes: tuple[Trouble, ...] = ()
    silent: bool = False  # nothing came out of the hard inputs at any of those settings


Setting = tuple[Mapping[str, float], Mapping[str, int]]  # knobs, switches


def settings_to_try(circuit: Circuit, fixed: Container[str]) -> list[Setting]:
    """The knobs' corners with the switches as drawn, then the switches with the knobs so."""
    corners: list[Setting] = [(knobs, {}) for knobs in knob_corners(circuit)]
    return corners + [({}, switches) for switches in switch_settings(circuit, fixed)]


def as_drawn(circuit: Circuit) -> Setting:
    return (
        {p.knob: p.rotation for p in circuit.parts if isinstance(p, Pot)},
        {p.switch: p.position for p in circuit.parts if isinstance(p, Switch)},
    )


def stress(player: Player, setting: Setting, inputs: Mapping[str, Samples]) -> _Stressed:
    """These inputs, with the player at rest at `setting`."""
    knobs, switches = setting
    troubles = [] if player.rested else [Trouble(knobs, None, switches)]
    loudest = 0.0
    for name, volts in inputs.items():
        before = player.engine.counts().mutes
        loudest = max(loudest, float(np.ptp(player.play(volts))) / 2)
        if player.engine.counts().mutes > before:
            troubles.append(Trouble(knobs, name, switches, player.trouble))
    return _Stressed(troubles, loudest)


def in_cpu_saver(
    sim: Simulator, circuit: Circuit, library: Library | None = None, fixed: Container[str] = ()
) -> tuple[list[Trouble], list[Trouble]]:
    """What goes wrong in solum-player's CPU saver at every setting `check_live` tries: on
    `played_inputs`, and on `hard_inputs` (D-1041)."""
    player = Player(sim, buffered(circuit), PLAYER_RATE, LIGHT, library)
    knobs_drawn, switches_drawn = as_drawn(player.circuit)
    played, hard = played_inputs(PLAYER_RATE), hard_inputs(PLAYER_RATE)
    troubles: list[Trouble] = []
    extremes: list[Trouble] = []
    for knobs, switches in settings_to_try(player.circuit, fixed):
        player.turn({**knobs_drawn, **knobs}, {**switches_drawn, **switches})
        troubles += stress(player, (knobs, switches), played).troubles
        extremes += [t for t in stress(player, (knobs, switches), hard).troubles if t.input]
    return troubles, extremes


def check_live(
    sim: Simulator, circuit: Circuit, library: Library | None = None, fixed: Container[str] = ()
) -> LiveCheck:
    """Can it be played live, how close to ngspice, at what cost, and does it stand hard
    inputs: with the knobs turned every way, and the switches but the `fixed` in every position."""
    try:
        player = Player(sim, circuit, library=library)
    except NotPlayable as refused:
        return LiveCheck(reasons=refused.reasons)
    rested = player.rested
    hertz, response = response_errors(player)
    harmonics = [abs(d) for d in tone_errors(player, LOUD) if d is not None]
    drawn = dearest = cost(player)
    dearest_at: Setting = {}, {}
    knobs_drawn, switches_drawn = as_drawn(player.circuit)
    settings = settings_to_try(player.circuit, fixed)
    troubles: list[Trouble] = []
    loudest = 0.0
    for knobs, switches in settings:
        player.turn({**knobs_drawn, **knobs}, {**switches_drawn, **switches})
        if player.rested and switches:
            response = np.maximum(np.abs(response), np.abs(response_errors(player)[1]))
        stressed = stress(player, (knobs, switches), hard_inputs())
        troubles += stressed.troubles
        loudest = max(loudest, stressed.loudest)
        if (here := cost(player)).busiest > dearest.busiest:
            dearest, dearest_at = here, (knobs, switches)
    saver, extremes = in_cpu_saver(sim, circuit, library, fixed)
    positions = sum(1 for _, switches in settings if switches)
    worst = int(np.abs(response).argmax())
    return LiveCheck(
        rested=rested, response_db=float(abs(response[worst])), response_hz=float(hertz[worst]),
        harmonics_db=max(harmonics, default=None), drawn=drawn, dearest=dearest,
        dearest_knobs=dearest_at[0], dearest_switches=dearest_at[1],
        settings=len(settings) - positions, positions=positions, troubles=tuple(troubles),
        saver_troubles=tuple(saver), saver_extremes=tuple(extremes),
        silent=loudest < NOTHING,
    )  # fmt: skip
