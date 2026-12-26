"""How a circuit plays in solum-engine, and how close that is to ngspice (D-531)."""

from dataclasses import dataclass, field

import numpy as np
from numpy.typing import NDArray

from solum.analysis.measures import to_db
from solum.audio.render import amp_net
from solum.circuit.connectivity import connect
from solum.circuit.schema import Circuit
from solum.netlist import Ac
from solum.realtime.compile import compile_circuit, knob_ohms
from solum.realtime.native import Library, RealtimeEngine, Samples
from solum.simulate import Simulator

RATE = 96000  # the rate the marks are held at: the engine doesn't oversample there
HEARD = Ac(start=20.0, stop=20e3, per_decade=20)
TONE = 200.0  # Hz: its cycle is a whole number of samples at RATE
# a tone from rest, and how many of its last cycles are measured: a fuzz's bias takes most of
# that to settle, and until it has, a harmonic passing through nothing reads decibels off
SECONDS, CYCLES = 0.4, 10
HARMONICS = 5
FAINT_DB = -60.0  # harmonics further than this under the first aren't compared
# ngspice's longest step in a tone, as a rate: within 0.12 dB of its own answer at 768 kHz on
# every starter (half this rate is up to 2.7 dB off; 384 kHz is within 0.06)
STEP_RATE = 96000


@dataclass
class Player:
    """`circuit` in the engine, at rest, its warp filter set, heard where the amp is. Raises
    `NotPlayable` when a part can't be played."""

    sim: Simulator
    drawn: Circuit
    rate: float = RATE
    library: Library | None = None
    circuit: Circuit = field(init=False)  # as it's playing: trimmers solved, knobs turned
    engine: RealtimeEngine = field(init=False)
    output: str = field(init=False)  # the net the amp is on
    rested: bool = field(init=False)  # its operating point was found

    def __post_init__(self) -> None:
        self.circuit = self.sim.solve_bias(self.drawn).circuit
        self.output = connect(self.circuit).resolve(amp_net(self.circuit))
        elements = compile_circuit(
            self.circuit, self.sim.models, self.sim.op(self.circuit).voltages
        )
        self.engine = RealtimeEngine(
            elements.text, [elements.nodes[self.output]], self.rate,
            tuple(knob_ohms(self.circuit)), library=self.library,
        )  # fmt: skip
        self._settle()

    def _settle(self) -> None:
        ohms = list(knob_ohms(self.circuit).values())
        self.engine.set_knobs(ohms)
        self.rested = self.engine.rest()
        self.engine.set_warp(self.engine.design_warp(ohms))
        self.engine.rest()  # past the fade to the new filter

    def turn(self, rotations: dict[str, float]) -> None:
        """Turn some knobs (a pot's ref → its rotation) and go to rest there."""
        for ref, rotation in rotations.items():
            self.circuit = self.circuit.with_part(ref, rotation=rotation)
        self._settle()

    def play(self, volts: Samples) -> Samples:
        """What the amp gets for these guitar volts, from rest."""
        self.engine.rest()
        return self.engine.process(volts)[:, 0]


def response_errors(player: Player) -> tuple[NDArray[np.float64], NDArray[np.float64]]:
    """Frequencies from 20 Hz to 20 kHz, and how many dB the engine's small signal is over
    ngspice's at each."""
    spice = player.sim.ac(player.circuit, HEARD)
    ours = player.engine.transfer(spice.freq)
    return spice.freq, to_db(ours) - to_db(spice.responses[player.output])


def tone_errors(player: Player, volts: float) -> list[float | None]:
    """How many dB the first five harmonics of a tone are over ngspice's, both starting from
    rest; None for one too faint to compare (`FAINT_DB` under the first)."""
    grid = np.arange(round(SECONDS * RATE)) / RATE
    window = grid[-round(CYCLES * RATE / TONE) :]
    time, waves = player.sim.from_rest(
        player.circuit, TONE, volts, SECONDS, STEP_RATE, [player.output],
        keep_from=float(window[0] - 1 / TONE),
    )  # fmt: skip
    theirs = _harmonics(np.interp(window, time, waves[player.output]))
    played = player.play(volts * np.sin(2 * np.pi * TONE * grid))
    ours = _harmonics(played[-len(window) :])
    faint = theirs < theirs[0] + FAINT_DB
    return [None if f else float(d) for f, d in zip(faint, ours - theirs, strict=True)]


def _harmonics(wave: Samples) -> NDArray[np.float64]:
    """The first five harmonics' levels (dB) in `CYCLES` whole cycles."""
    lines = np.abs(np.fft.rfft(wave))[CYCLES * np.arange(1, HARMONICS + 1)]
    return np.asarray(to_db(lines.astype(np.complex128)))
