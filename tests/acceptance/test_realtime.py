"""solum-engine's full table (D-1004): every starter against ngspice at three levels,
and at its knobs' corners with inputs no guitar gives. The known misses are listed with what
they measure, so none grows unseen; one that's gone fails too, to be taken off the list."""

from pathlib import Path

import numpy as np
import pytest

from solum.analysis.measures import to_db
from solum.circuit.io import load_circuit
from solum.circuit.schema import Circuit
from solum.models import load_models
from solum.netlist import generate_netlist
from solum.realtime.check import (
    HARD,
    HARMONICS_DB,
    HEARD,
    LOUD,
    RATE,
    RESPONSE_DB,
    Player,
    cost,
    hard_inputs,
    knob_corners,
    pluck,
    response_errors,
    tone_errors,
)
from solum.realtime.compile import compile_circuit, knob_ohms
from solum.realtime.native import RealtimeEngine
from solum.sim.native import NativeNgspice
from solum.simulate import Simulator
from tests.parity.test_realtime import REPO, STARTERS
from tests.sim.conftest import engine

__all__ = ["engine"]

LEVELS = (0.1, 0.3, 1.0)
# starter → its worst small-signal error at a corner, dB
CORNER_MISSES = {
    "boss-bd2": 0.55,  # Volume at 0, 80 dB down
    # full Gain: ngspice's miss, not ours (test_mosfets_resting_at_no_volts)
    "hermida-zendrive-aion": 2.5,
}
LOUDEST = 14.0  # volts: a 9 V supply and the 5 V input; more can only come from the solver


@pytest.fixture(scope="module")
def sim(engine: NativeNgspice) -> Simulator:
    return Simulator(engine, load_models([REPO / "library" / "models"]))


@pytest.mark.parametrize("path", STARTERS, ids=lambda p: p.stem)
def test_harmonics_at_every_level(sim: Simulator, path: Path) -> None:
    player = Player(sim, load_circuit(path))
    for volts in LEVELS:
        worst = max(abs(d) for d in tone_errors(player, volts) if d is not None)
        assert worst < HARMONICS_DB, volts


@pytest.mark.parametrize("path", STARTERS, ids=lambda p: p.stem)
def test_knob_corners(sim: Simulator, path: Path) -> None:
    player = Player(sim, load_circuit(path))
    worst = 0.0
    inputs = {"silence": np.zeros(1000), "a loud note": pluck(LOUD)} | hard_inputs()
    for knobs in knob_corners(player.circuit):
        player.turn(knobs)
        assert player.rested, knobs
        worst = max(worst, float(np.abs(response_errors(player)[1]).max()))
        for name, x in inputs.items():
            assert np.abs(player.play(x)).max() < LOUDEST, (knobs, name)
    counts = player.engine.counts()
    assert (counts.unsolved, counts.resets, counts.mutes) == (0, 0, 0)
    if (miss := CORNER_MISSES.get(path.stem)) is None:
        assert worst < RESPONSE_DB
    else:
        assert worst == pytest.approx(miss, abs=0.1)


@pytest.mark.parametrize("volts", [0.7, 0.9, 1.1, 1.2])
def test_a_compressors_harmonics_between_the_levels(sim: Simulator, volts: float) -> None:
    """Slopes that drift while the solver's inverse stands still made its faint even harmonics up
    to 1.8 dB wrong at 0.9 and 1.1 V, and right at 1.0 (D-1020)."""
    player = Player(sim, starter("mxr-dyna-comp-aion"))
    assert max(abs(d) for d in tone_errors(player, volts) if d is not None) < HARMONICS_DB


def test_a_note_dies_away_cleanly(sim: Simulator) -> None:
    """A loud note left to ring for a second and a half, every knob up, against the engine at 16
    times the rate: in no 10 ms may the error stand out from what is left of the note. A solver
    that leaves a transistor's slope behind as it stops conducting is 20 dB under it (D-1020)."""
    drawn, times, window = starter("boss-bd2-aion"), 16, RATE // 100

    def note(rate: float) -> np.ndarray:
        t = np.arange(round(1.5 * rate)) / rate
        k = np.arange(1, 25)
        return np.asarray(
            sum(0.6 * np.sin(2 * np.pi * 82.4 * n * t) / n * np.exp(-t * (5 + 1.5 * n)) for n in k)
        )

    waves = []
    for by in (1, times):
        player = Player(sim, drawn, rate=RATE * by)
        player.turn(dict.fromkeys(knob_corners(player.circuit)[0], 1.0))
        waves.append(player.play(note(RATE * by))[::by].reshape(-1, window))
    played, truth = (w - w.mean(axis=1, keepdims=True) for w in waves)
    error = np.sqrt(((played - truth) ** 2).mean(axis=1) / (truth**2).mean(axis=1))
    assert to_db(error.astype(np.complex128)).max() < -35


def starter(name: str) -> Circuit:
    return load_circuit(REPO / "library" / "starters" / f"{name}.json")


def test_mosfets_resting_at_no_volts(sim: Simulator) -> None:
    """The Zendrive's clippers rest at 0 V, where a 2N7000 has a small conductance that's gone
    within a tenth of a millivolt. At its usual tolerance ngspice stops 0.13 mV away from 0, and
    at full Gain its curve is 2.5 dB off in the bass; tightened, it is the engine's (D-1015)."""
    player = Player(sim, starter("hermida-zendrive-aion"))
    player.turn(knob_corners(player.circuit)[-1])
    title, rest = generate_netlist(player.circuit, sim.models, HEARD).text.split("\n", 1)
    tight = sim.engine.run(f"{title}\n.options reltol=1e-6 vntol=1e-9 abstol=1e-13\n{rest}")
    curve = tight.plot("ac").vectors
    ours = to_db(player.engine.transfer(curve["frequency"].real))
    assert np.abs(ours - to_db(curve[player.output])).max() < 0.05


@pytest.mark.parametrize("name", ["boss-bd2", "boss-bd2-aion"])
def test_the_bd2s_dont_blow_up(sim: Simulator, name: str) -> None:
    """Thirty junctions, the most of any starter: at 5 V they need more than a sample's usual
    steps, and once came out at up to a million volts (D-1005)."""
    player = Player(sim, starter(name))
    t = np.arange(RATE // 16) / RATE
    for knobs in knob_corners(player.circuit):
        player.turn(knobs)
        for hertz in (300, 1000, 6000, 10000):
            out = player.play(HARD * np.sin(2 * np.pi * hertz * t))
            assert np.abs(out).max() < 3.7, (knobs, hertz)  # 3.33 V solved to 1e-8 V
    counts = player.engine.counts()
    assert counts.finer > 1000 and counts.retried > 1000
    assert (counts.unsolved, counts.resets, counts.mutes) == (0, 0, 0)


# starter, volts, hertz, the most its squared error may be; knobs up, at the rate it plays at
LOUD_TREBLE = [
    ("boss-bd2-aion", 1.0, 3000.0, 1e-2),  # its last op-amp winds up against its rail
    ("boss-bd2", 1.0, 3000.0, 1e-2),
    ("fuzz-face", 1.0, 3000.0, 3e-3),  # its transistors' charge
    ("big-muff-pi-v3", 5.0, 3000.0, 1e-3),
    ("ts808", 5.0, 3000.0, 3e-3),
    ("proco-rat", 5.0, 3000.0, 3e-4),  # its op-amp's input diodes conduct (D-1008)
]


@pytest.mark.parametrize(("name", "volts", "hertz", "most"), LOUD_TREBLE)
def test_loud_treble_plays_as_ngspice_has_it(
    sim: Simulator, name: str, volts: float, hertz: float, most: float
) -> None:
    """What finer steps, the op-amps' second stage, a transistor's moving charge and a treble
    filter that lets go are for (D-1007). The peak too: a Big Muff's was half as high again."""
    player = Player(sim, starter(name))
    player.turn(knob_corners(player.circuit)[-1])
    seconds = 0.015
    t = np.arange(round(seconds * RATE)) / RATE
    ours = player.play(volts * np.sin(2 * np.pi * hertz * t))
    time, waves = sim.from_rest(player.circuit, hertz, volts, seconds, 8 * RATE, [player.output])
    theirs = np.interp(t, time, waves[player.output])
    assert ((ours - theirs) ** 2).sum() < most * (theirs**2).sum()
    assert np.abs(ours).max() == pytest.approx(np.abs(theirs).max(), rel=0.03)


def test_it_rests_at_the_same_point_at_any_rate(sim: Simulator) -> None:
    """Its supply comes through a protection diode: at some rates the Aion's operating point was
    found with the pedal off, and its treble filter then silenced it (D-1007)."""
    player = Player(sim, starter("boss-bd2-aion"))
    player.turn(knob_corners(player.circuit)[-1])
    circuit, knobs = player.circuit, knob_ohms(player.circuit)
    ohms = list(knobs.values())
    elements = compile_circuit(circuit, sim.models, sim.op(circuit).voltages)
    ngspice = sim.ac(circuit, HEARD)
    said = to_db(ngspice.responses[player.output])[[0]]
    for rate in (384e3, 768e3, *np.geomspace(3.8e6, 29e6, 60)):
        engine = RealtimeEngine(
            elements.text, [elements.nodes[player.output]], float(rate), tuple(knobs)
        )
        engine.set_knobs(ohms)
        assert engine.rest(), rate
        assert to_db(engine.transfer(ngspice.freq[:1])) == pytest.approx(said, abs=0.1), rate
    slow = Player(sim, circuit, rate=384e3)
    assert slow.engine.design_warp(ohms).sum() == pytest.approx(1.0, abs=0.05)


@pytest.mark.parametrize("name", ["mxr-dyna-comp", "mxr-dyna-comp-aion"])
def test_a_compressor_grabs_and_lets_go_as_ngspice_has_it(
    sim: Simulator, name: str, tmp_path: Path
) -> None:
    """A loud note, then one 26 dB softer, Sustain up: how loud each cycle is while the OTA's
    control current falls and comes back (D-1012)."""
    player = Player(sim, starter(name))
    player.turn(knob_corners(player.circuit)[-1])
    hertz, seconds = 200, 1.0
    t = np.arange(round(seconds * RATE)) / RATE
    x = np.where(t < 0.4, 1.0, 0.05) * np.sin(2 * np.pi * hertz * t)
    played = tmp_path / "loud-then-soft.txt"
    np.savetxt(played, np.column_stack([t, x]), fmt="%.9e")
    time, waves = sim.recording(
        player.circuit, str(played), 1.0, seconds, RATE, [player.output], pump_ripple=False
    )

    def loudness(wave: np.ndarray) -> np.ndarray:
        return np.sqrt((wave.reshape(-1, RATE // hertz) ** 2).mean(axis=1))

    ours, theirs = loudness(player.play(x)), loudness(np.interp(t, time, waves[player.output]))
    assert theirs[0] > 3 * theirs[79]  # it grabbed...
    assert theirs[-1] > 1.5 * theirs[81]  # ...and let go
    assert np.abs(20 * np.log10(ours / theirs)).max() < 0.4


# starter → the most solver steps a sample a loud note may take, knobs as drawn: what it costs, on
# any computer (D-1017)
STEPS = {"black-eye": 2.15, "archibald2022": 1.75, "boss-bd2": 1.6, "boss-bd2-aion": 1.6}


@pytest.mark.parametrize("name", STEPS)
def test_the_dearest_starters_settle_in_few_steps(sim: Simulator, name: str) -> None:
    player = Player(sim, starter(name))
    before = player.engine.counts()
    player.play(pluck(LOUD))
    after = player.engine.counts()
    assert (after.steps - before.steps) / (after.samples - before.samples) < STEPS[name]


BUSIEST = 0.40  # of a core of the maintainer's Ryzen 7 5800X3D, at any knobs (D-1017)
# starter → what it misses the mark by, with room for the timing to wander (D-1020)
COST_MISSES = {"boss-bd2-aion": 0.48}


@pytest.mark.timing
@pytest.mark.parametrize("path", STARTERS, ids=lambda p: p.stem)
def test_a_loud_notes_busiest_block(sim: Simulator, path: Path) -> None:
    """At the knobs' corners and ten settings between (always the same ones)."""
    player = Player(sim, load_circuit(path))
    corners = knob_corners(player.circuit)
    between = np.random.default_rng(1).random((10, len(corners[0])))
    settings = corners + [dict(zip(corners[0], turn, strict=True)) for turn in between]
    dearest = 0.0
    for knobs in settings:
        player.turn(knobs)
        dearest = max(dearest, cost(player).busiest)
    assert dearest < COST_MISSES.get(path.stem, BUSIEST)
