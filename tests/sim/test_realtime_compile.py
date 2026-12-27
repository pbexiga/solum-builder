"""Drawn circuits in solum-engine against ngspice, a small stage for every model in the library
the engine reads (D-1004): the starters (`tests/parity/test_realtime.py`) only use some."""

from pathlib import Path

import numpy as np
import pytest

from solum.circuit.build import CircuitBuilder
from solum.circuit.io import circuit_to_dict, load_circuit, parse_circuit
from solum.circuit.schema import Circuit
from solum.model_import import make_model
from solum.models import Model, ModelLibrary, load_models
from solum.realtime.check import RATE, Player, response_errors, tone_errors
from solum.realtime.compile import NotPlayable
from solum.sim.native import NativeNgspice
from solum.simulate import Simulator
from tests.sim.test_model_import import engine_measure
from tests.unit.test_realtime_compile import with_card

LIBRARY = load_models([Path(__file__).parents[2] / "library" / "models"])
RESPONSE_DB, HARMONICS_DB = 0.1, 0.2  # one device alone: closer than the starters' marks
MACROMODEL_DB = 0.5  # the harmonics of a maker's op-amp card, which the engine simplifies


@pytest.fixture(scope="module")
def sim(engine: NativeNgspice) -> Simulator:
    return Simulator(engine, LIBRARY)


def assert_close(
    sim: Simulator, circuit: Circuit, volts: float, harmonics_db: float = HARMONICS_DB
) -> None:
    player = Player(sim, circuit)
    assert player.rested
    _, response = response_errors(player)
    assert np.abs(response).max() < RESPONSE_DB
    harmonics = [d for d in tone_errors(player, volts) if d is not None]
    assert max(abs(d) for d in harmonics) < harmonics_db


def gain_of_11(model: Model) -> Circuit:
    b = CircuitBuilder("gain of 11").rail("V+", 9.0).part("IN", "guitar", "in")
    b.part("R1", "resistor", "V+", "ref", value="10k").part(
        "R2", "resistor", "ref", "0", value="10k"
    )
    b.part("C1", "capacitor", "ref", "0", value="47u").part(
        "C2", "capacitor", "in", "p", value="100n"
    )
    b.part("R3", "resistor", "p", "ref", value="1M").part("R4", "resistor", "x", "m", value="100k")
    b.part("R5", "resistor", "m", "g", value="10k").part("C3", "capacitor", "g", "0", value="1u")
    b.part("C4", "capacitor", "x", "out", value="1u").part("OUT", "amp", "out", value="100k")
    if "comp1" in model.info.pins:
        b.part("C5", "capacitor", "c1", "c2", value="30p")
        b.part("U1", "opamp", "p", "m", "x", model=model.id, pins={"comp1": "c1", "comp2": "c2"})
    elif model.halves == 1:
        b.part("U1", "opamp", "p", "m", "x", model=model.id)
    else:
        b.part("IC1A", "opamp", "p", "m", "x", model=model.id, half="a")
        for half in "bcd"[: model.halves - 1]:
            b.part(f"IC1{half.upper()}", "opamp", model=model.id, half=half)
    return b.build()


@pytest.mark.parametrize("name", LIBRARY.ids("opamp"))
def test_op_amps_amplify_and_clip(sim: Simulator, name: str) -> None:
    assert_close(sim, gain_of_11(LIBRARY.get(name)), 0.7, MACROMODEL_DB)


@pytest.mark.parametrize("name", ["LM308", "LM833", "NE5532"])
def test_an_op_amps_input_diodes_clip_what_comes_in(sim: Simulator, name: str) -> None:
    """The + input through 100k, the − one held: 3 V is stopped at a diode's volts (D-1008)."""
    b = CircuitBuilder("inputs apart").rail("V+", 9.0).part("IN", "guitar", "in")
    b.part("C1", "capacitor", "in", "a", value="1u").part("R1", "resistor", "a", "p", value="100k")
    b.part("R2", "resistor", "V+", "m", value="1k").part("R3", "resistor", "m", "0", value="1k")
    b.part("R4", "resistor", "p", "m", value="1M").part("R5", "resistor", "x", "0", value="10k")
    b.part("C2", "capacitor", "p", "out", value="1u").part("OUT", "amp", "out", value="1M")
    if name == "LM308":
        b.part("U1", "opamp", "p", "m", "x", model=name)
    else:
        b.part("IC1A", "opamp", "p", "m", "x", model=name, half="a")
        b.part("IC1B", "opamp", model=name, half="b")
    circuit = b.build()
    assert_close(sim, circuit, 3.0)
    player = Player(sim, circuit)
    out = player.play(3 * np.sin(2 * np.pi * 200 * np.arange(9600) / 96000))
    assert 0.55 < np.abs(out[-960:]).max() < 0.72


def test_an_opa2134s_input_stops_at_its_supplies(sim: Simulator) -> None:
    """12 V through 100k into a buffer on 9 V: held a diode past each supply (D-1008)."""
    b = CircuitBuilder("past the supply").rail("V+", 9.0).part("IN", "guitar", "in")
    b.part("C1", "capacitor", "in", "a", value="1u").part("R1", "resistor", "a", "p", value="100k")
    b.part("R2", "resistor", "V+", "p", value="1M").part("R3", "resistor", "p", "0", value="1M")
    b.part("IC1A", "opamp", "p", "x", "x", model="OPA2134", half="a")
    b.part("IC1B", "opamp", model="OPA2134", half="b")
    b.part("R4", "resistor", "x", "0", value="10k")
    b.part("C2", "capacitor", "p", "out", value="1u").part("OUT", "amp", "out", value="10M")
    circuit = b.build()
    assert_close(sim, circuit, 12.0)
    player = Player(sim, circuit)
    out = player.play(12 * np.sin(2 * np.pi * 200 * np.arange(19200) / 96000))[-960:]
    assert 9.9 < np.ptp(out) < 10.5


PLAIN = [i for t in ("diode", "led") for i in LIBRARY.ids(t) if not LIBRARY.get(i).zener]  # type: ignore[arg-type]


@pytest.mark.parametrize("name", PLAIN)
@pytest.mark.parametrize("twins", [True, False], ids=["pair", "one"])
def test_diodes_clip(sim: Simulator, name: str, twins: bool) -> None:
    kind = LIBRARY.get(name).info.type
    b = CircuitBuilder("clipper").part("IN", "guitar", "in")
    b.part("C2", "capacitor", "in", "i", value="1u").part("R1", "resistor", "i", "a", value="2k2")
    b.part("C1", "capacitor", "a", "0", value="10n").part("D1", kind, "a", "0", model=name)
    if twins:
        b.part("D2", kind, "0", "a", model=name)
    assert_close(sim, b.part("OUT", "amp", "a", value="1M").build(), 3.0)


@pytest.mark.parametrize("name", [i for i in LIBRARY.ids("diode") if LIBRARY.get(i).zener])
def test_zeners_hold_a_supply(sim: Simulator, name: str) -> None:
    b = CircuitBuilder("zener").rail("V+", 18.0).part("IN", "guitar", "in")
    b.part("R1", "resistor", "V+", "z", value="1k").part("D1", "diode", "0", "z", model=name)
    b.part("C1", "capacitor", "in", "i", value="10u").part("R2", "resistor", "i", "z", value="1k")
    assert_close(sim, b.part("OUT", "amp", "z", value="1M").build(), 1.0)


@pytest.mark.parametrize("name", LIBRARY.ids("bjt"))
def test_transistors_amplify_and_clip(sim: Simulator, name: str) -> None:
    rail, volts = ("V-", -9.0) if LIBRARY.get(name).polarity == "p" else ("V+", 9.0)
    b = CircuitBuilder("common emitter").rail(rail, volts).part("IN", "guitar", "in")
    b.part("C1", "capacitor", "in", "b", value="1u").part("R1", "resistor", rail, "b", value="100k")
    b.part("R2", "resistor", "b", "0", value="22k").part("R3", "resistor", rail, "c", value="4k7")
    b.part("R4", "resistor", "e", "0", value="1k").part("Q1", "bjt", "c", "b", "e", model=name)
    b.part("C2", "capacitor", "c", "out", value="1u")
    assert_close(sim, b.part("OUT", "amp", "out", value="100k").build(), 1.0)


@pytest.mark.parametrize("name", LIBRARY.ids("jfet"))
def test_jfets_amplify_and_clip(sim: Simulator, name: str) -> None:
    b = CircuitBuilder("common source").rail("V+", 9.0).part("IN", "guitar", "in")
    b.part("R5", "resistor", "in", "g", value="10k").part("R1", "resistor", "g", "0", value="1M")
    b.part("R3", "resistor", "V+", "d", value="4k7").part("R4", "resistor", "s", "0", value="1k")
    b.part("Q1", "jfet", "d", "g", "s", model=name).part("C2", "capacitor", "d", "out", value="1u")
    assert_close(sim, b.part("OUT", "amp", "out", value="100k").build(), 1.0)


def test_every_mosfet_is_tried() -> None:
    assert LIBRARY.ids("mosfet") == ["2N7000", "BS170", "IRF740", "LND150"]
    assert LIBRARY.ids("inverter") == ["CD4049UB"]


def assert_solved(sim: Simulator, circuit: Circuit) -> None:
    """No sample goes unsolved at 5 V, low or high."""
    player = Player(sim, circuit)
    for hertz in (200, 3000):
        player.play(5 * np.sin(2 * np.pi * hertz * np.arange(9600) / RATE))
    counts = player.engine.counts()
    assert (counts.unsolved, counts.resets, counts.mutes) == (0, 0, 0)


def mosfet_boost(name: str, source: str = "10k") -> Circuit:
    b = CircuitBuilder("common source").rail("V+", 9.0).part("IN", "guitar", "in")
    b.part("R1", "resistor", "in", "i", value=source).part("C1", "capacitor", "i", "g", value="10n")
    if name != "LND150":  # which is on with its gate at 0 V
        b.part("R2", "resistor", "V+", "g", value="10M")
    b.part("R3", "resistor", "g", "0", value="4M7").part("R4", "resistor", "V+", "d", value="4k7")
    b.part("R5", "resistor", "s", "0", value="1k").part("C2", "capacitor", "s", "0", value="10u")
    b.part("Q1", "mosfet", "d", "g", "s", model=name).part(
        "C3", "capacitor", "d", "out", value="1u"
    )
    return b.part("OUT", "amp", "out", value="100k").build()


# an IRF740's 2 nF needs ngspice at a finer tolerance: tests/sim/test_realtime_native.py
@pytest.mark.parametrize("name", ["2N7000", "BS170", "LND150"])
def test_mosfets_amplify_and_clip(sim: Simulator, name: str) -> None:
    assert_close(sim, mosfet_boost(name), 0.1)
    assert_close(sim, mosfet_boost(name), 1.0)
    assert_solved(sim, mosfet_boost(name))


def test_a_mosfets_gate_charge_is_heard_behind_a_high_resistance(sim: Simulator) -> None:
    """470k at its gate: with the capacitance to its drain held as it rests, 2.9 dB off."""
    assert_close(sim, mosfet_boost("BS170", source="470k"), 5.0, 0.3)


@pytest.mark.parametrize("name", LIBRARY.ids("mosfet"))
def test_a_mosfets_body_diode_clips(sim: Simulator, name: str) -> None:
    """Two back to back, gates on their drains: one way through a channel, back through a body
    diode."""
    b = CircuitBuilder("clippers").part("IN", "guitar", "in")
    b.part("C1", "capacitor", "in", "i", value="1u").part("R1", "resistor", "i", "out", value="2k2")
    b.part("Q1", "mosfet", "out", "out", "m", model=name)
    b.part("Q2", "mosfet", "0", "0", "m", model=name)
    circuit = b.part("OUT", "amp", "out", value="1M").build()
    assert_close(sim, circuit, 5.0)
    assert_solved(sim, circuit)


def test_a_mosfet_as_a_diode_keeps_its_treble(sim: Simulator) -> None:
    """Gate on its drain, resting at 0.8 V behind 470k. The 2N7000's card once had a drain
    resistance of a microohm, as an added one may: taken as a resistor, its rounding hid the
    rest and cost 1.1 dB at 20 kHz."""
    card = LIBRARY.get("2N7000").card.replace(" rd=0 ", " rd=1.0117e-06 ")
    assert "rd=1.0117e-06" in card
    added = Simulator(sim.engine, with_card("2N7000", "MINE", card, "2N7000"))
    b = CircuitBuilder("a MOSFET as a diode").rail("V+", 9.0).part("IN", "guitar", "in")
    b.part("C1", "capacitor", "in", "a", value="1u").part("R1", "resistor", "a", "m", value="470k")
    b.part("R2", "resistor", "a", "bias", value="100k")
    b.part("R3", "resistor", "V+", "bias", value="10k")
    b.part("R4", "resistor", "bias", "0", value="1k")
    b.part("Q1", "mosfet", "m", "m", "0", model="MINE")
    b.part("C2", "capacitor", "m", "out", value="1u")
    circuit = b.part("OUT", "amp", "out", value="10M").build()
    _, errors = response_errors(Player(added, circuit))
    assert np.abs(errors).max() < 0.05


def test_mosfets_as_diodes_clip_in_an_op_amps_feedback(sim: Simulator) -> None:
    """A Zendrive's: each in series with a Schottky, one with a germanium diode too. The second
    harmonic is 56 dB down at 0.1 V, hence its wider mark."""
    b = CircuitBuilder("lopsided clipping").rail("V+", 9.0).part("IN", "guitar", "in")
    b.part("R1", "resistor", "V+", "vb", value="10k").part("R2", "resistor", "vb", "0", value="10k")
    b.part("C1", "capacitor", "vb", "0", value="47u")
    b.part("C2", "capacitor", "in", "p", value="470n")
    b.part("R3", "resistor", "vb", "p", value="470k")
    b.part("IC1A", "opamp", "p", "n", "x", model="RC4558", half="a")
    b.part("IC1B", "opamp", "x", "y", "y", model="RC4558", half="b")
    b.part("R4", "resistor", "n", "g", value="6k2").part("C3", "capacitor", "g", "vb", value="100n")
    b.part("R5", "resistor", "n", "x", value="470k").part("C4", "capacitor", "n", "x", value="100p")
    b.part("D1", "diode", "n", "s", model="BAT41").part("D2", "diode", "s", "t", model="1N34A")
    b.part("Q1", "mosfet", "x", "x", "t", model="2N7000")
    b.part("D3", "diode", "x", "u", model="BAT41")
    b.part("Q2", "mosfet", "n", "n", "u", model="2N7000")
    b.part("C5", "capacitor", "y", "out", value="470n")
    circuit = b.part("OUT", "amp", "out", value="100k").build()
    assert_close(sim, circuit, 0.1, 0.3)
    assert_close(sim, circuit, 1.0)
    assert_solved(sim, circuit)


def inverter_drive(stages: int, series: str = "100k", feedback: str = "1M") -> Circuit:
    """4049 stages in a row as overdrives have them, the spare ones' inputs grounded."""
    b, at = CircuitBuilder("4049").rail("V+", 9.0).part("IN", "guitar", "in"), "in"
    for k, unit in enumerate("ABCDEF"):
        if k >= stages:
            b.part(f"IC1{unit}", "inverter", pins={"in": "0"}, model="CD4049UB", half=unit.lower())
            continue
        b.part(f"C{k + 1}", "capacitor", at, f"i{k}", value="68n")
        b.part(f"R{k + 1}", "resistor", f"i{k}", f"n{k}", value=series)
        b.part(f"R{k + 11}", "resistor", f"n{k}", f"o{k}", value=feedback)
        b.part(f"C{k + 11}", "capacitor", f"n{k}", f"o{k}", value="47p")
        b.part(f"IC1{unit}", "inverter", f"n{k}", f"o{k}", model="CD4049UB", half=unit.lower())
        at = f"o{k}"
    b.part("C9", "capacitor", at, "out", value="1u")
    return b.part("OUT", "amp", "out", value="100k").build()


@pytest.mark.parametrize("volts", [0.1, 1.0, 5.0])
@pytest.mark.parametrize("stages", [1, 2, 3])
def test_a_4049_overdrives(sim: Simulator, stages: int, volts: float) -> None:
    assert_close(sim, inverter_drive(stages), volts)


def test_a_4049_with_all_its_gain_is_solved(sim: Simulator) -> None:
    """Four stages with next to no feedback, a gain of a million: at 3 kHz the solver went round
    in circles until it stopped at each transistor's threshold on the way over."""
    circuit = inverter_drive(4, series="10k", feedback="10M")
    assert_close(sim, circuit, 1.0)
    assert_solved(sim, circuit)


def test_a_mosfet_the_user_added_plays(engine: NativeNgspice) -> None:
    """A P-channel, as a source follower's current source would have it: common source to V+."""
    card = (".model MYP VDMOS(pchan vto=-2 kp=0.5 lambda=0.01 rs=0.5 cgs=60p cgdmin=5p cgdmax=60p "
            "a=0.4 cjo=30p is=1p rb=0.2)")  # fmt: skip
    added = make_model(card, "MYP", "mosfet", "MYP", "myp.lib", LIBRARY, engine_measure(engine))
    mine = ModelLibrary({**{i: LIBRARY.get(i) for i in LIBRARY.ids()}, "MYP": added.model})
    b = CircuitBuilder("P-channel").rail("V+", 9.0).part("IN", "guitar", "in")
    b.part("R1", "resistor", "in", "i", value="10k").part("C1", "capacitor", "i", "g", value="10n")
    b.part("R2", "resistor", "V+", "g", value="4M7").part("R3", "resistor", "g", "0", value="10M")
    b.part("R4", "resistor", "V+", "s", value="1k").part("R5", "resistor", "d", "0", value="4k7")
    b.part("Q1", "mosfet", "d", "g", "s", model="MYP").part(
        "C2", "capacitor", "d", "out", value="1u"
    )
    circuit = b.part("OUT", "amp", "out", value="100k").build()
    for volts in (0.1, 1.0):
        assert_close(Simulator(engine, mine), circuit, volts)


@pytest.mark.parametrize("name", LIBRARY.ids("triode"))
def test_triodes_amplify_and_clip(sim: Simulator, name: str) -> None:
    b = CircuitBuilder("common cathode").rail("V+", 12.0).part("IN", "guitar", "in")
    b.part("C1", "capacitor", "in", "g", value="22n").part("R1", "resistor", "g", "0", value="1M")
    b.part("R2", "resistor", "V+", "p", value="100k").part("R3", "resistor", "k", "0", value="1k5")
    b.part("V1A", "triode", "p", "g", "k", model=name, half="a")
    b.part("V1B", "triode", "V+", "0", "0", model=name, half="b")
    b.part("V1C", "heater", pins={"F1": "V+", "F2": "0"}, model=name)
    b.part("C2", "capacitor", "p", "out", value="22n").part("OUT", "amp", "out", value="1M")
    assert_close(sim, b.build(), 1.0)


def ota_stage(
    name: str, extras: bool = False, load: str = "10k", driver: bool = False
) -> CircuitBuilder:
    """An OTA on ±9 V as a voltage-controlled amplifier: 1 V comes in as 10 mV, 0.25 mA goes
    into its bias pin. `extras`: an LM13700's linearising diodes and its buffer wired too.
    `driver`: the bias current comes from a PNP's collector, nothing else on the pin."""
    b = CircuitBuilder("vca").rail("V+", 9.0).rail("V-", -9.0).part("IN", "guitar", "in")
    b.part("C1", "capacitor", "in", "a", value="1u").part("R1", "resistor", "a", "p", value="47k")
    b.part("R2", "resistor", "p", "0", value="470").part("R3", "resistor", "m", "0", value="470")
    b.part("R5", "resistor", "x", "0", value=load)
    if driver:
        b.part("R4", "resistor", "V+", "e", value="4k7").part(
            "Q1", "bjt", "i", "b", "e", model="2N3906"
        )
        b.part("R8", "resistor", "V+", "b", value="10k").part(
            "R9", "resistor", "b", "0", value="33k"
        )
    else:
        b.part("R4", "resistor", "V+", "i", value="68k")
    pins = {"iabc": "i"}
    if extras:
        pins |= {"dbias": "d", "bufin": "x", "bufout": "y"}
        b.part("R6", "resistor", "V+", "d", value="15k").part(
            "R7", "resistor", "y", "V-", value="5k1"
        )
    if name == "CA3080":
        b.part("U1", "ota", "p", "m", "x", model=name, pins=pins | {"V-": "V-"})
    else:
        b.part("IC1A", "ota", "p", "m", "x", model=name, half="a", pins=pins | {"V-": "V-"})
        b.part("IC1B", "ota", model=name, half="b")
    b.part("C2", "capacitor", "y" if extras else "x", "out", value="1u")
    return b.part("OUT", "amp", "out", value="1M")


@pytest.mark.parametrize("volts", [0.5, 5.0, 30.0])  # straight, bent, and a square wave
@pytest.mark.parametrize("name", LIBRARY.ids("ota"))
def test_otas_amplify_and_clip(sim: Simulator, name: str, volts: float) -> None:
    assert_close(sim, ota_stage(name).build(), volts)


@pytest.mark.parametrize("name", LIBRARY.ids("ota"))
def test_an_otas_bias_current_from_a_transistor(sim: Simulator, name: str) -> None:
    circuit = ota_stage(name, driver=True).build()
    assert_close(sim, circuit, 5.0)
    player = Player(sim, circuit)
    player.play(5 * np.sin(2 * np.pi * 200 * np.arange(9600) / RATE))
    counts = player.engine.counts()
    assert (counts.unsolved, counts.resets, counts.mutes) == (0, 0, 0)


def test_an_lm13700s_diodes_and_buffer(sim: Simulator) -> None:
    assert_close(sim, ota_stage("LM13700", extras=True).build(), 5.0)


@pytest.mark.parametrize("name", LIBRARY.ids("ota"))
def test_an_ota_stops_at_its_swing(sim: Simulator, name: str) -> None:
    """Into 100k its current would make 25 V: it stops about a volt inside ±9 V."""
    circuit = ota_stage(name, load="100k").build()
    assert_close(sim, circuit, 5.0, 0.3)
    out = Player(sim, circuit).play(5 * np.sin(2 * np.pi * 200 * np.arange(9600) / RATE))
    assert 15.5 < np.ptp(out[-960:]) < 16.9


def test_an_otas_output_held_past_its_swing_is_left_there(sim: Simulator) -> None:
    """Its output in a PNP's base, a volt under V+: the half that comes from V+ can't reach
    there, and the other sinks the base's current."""
    b = CircuitBuilder("into a PNP").rail("V+", 9.0).part("IN", "guitar", "in")
    b.part("R1", "resistor", "V+", "ref", value="10k").part(
        "R2", "resistor", "ref", "0", value="10k"
    )
    b.part("C1", "capacitor", "ref", "0", value="100u").part(
        "C2", "capacitor", "in", "a", value="1u"
    )
    b.part("R3", "resistor", "a", "m", value="100k").part("R4", "resistor", "m", "ref", value="1k")
    b.part("R5", "resistor", "p", "ref", value="1k").part("R6", "resistor", "p", "0", value="470k")
    b.part("R7", "resistor", "V+", "i", value="82k").part("R8", "resistor", "V+", "x", value="15k")
    b.part("U1", "ota", "p", "m", "x", model="CA3080", pins={"iabc": "i"})
    b.part("Q1", "bjt", "c", "x", "e", model="2N3906").part(
        "R9", "resistor", "V+", "e", value="100"
    )
    b.part("R10", "resistor", "c", "0", value="1k").part("C3", "capacitor", "c", "out", value="1u")
    circuit = b.part("OUT", "amp", "out", value="1M").build()
    assert sim.op(circuit).voltages["x"] > 7.8
    assert_close(sim, circuit, 1.0)


BLOCKS = Path(__file__).parents[2] / "library" / "blocks"
# each kind of supply chip, by a block that is wired round it (D-1011)
SUPPLIES = [
    "charge-pump-doubler-chip-v1",
    "charge-pump-inverter-chip-v1",
    "regulator-12v-v1",
    "hv-supply-boost-v1",
    "hv-supply-555-v1",
    "hv-supply-module-v1",
]


def powered(name: str, listen: str) -> Circuit:
    """A transistor stage whose collector is fed from the block's output through a load that
    makes it work; heard at `listen`: its collector, or the supply itself."""
    block = load_circuit(BLOCKS / f"{name}.json")
    supply = block.ports["out"]
    high, negative = supply == "HT", "inverter" in name
    b = CircuitBuilder("stage").part("IN", "guitar", "sig")
    b.part("C91", "capacitor", "sig", "g91", value="100n")
    b.part("R91", "resistor", "g91", supply if negative else "0", value="1M")
    if high:
        b.part("V91A", "triode", "x91", "g91", "k91", model="12AX7", half="a")
        b.part("V91B", "triode", supply, "0", "k92", model="12AX7", half="b")
        b.part("V91C", "heater", pins={"F1": "V+", "F2": "0"}, model="12AX7")
        b.part("R94", "resistor", "k92", "0", value="1k5")
        b.part("R92", "resistor", supply, "x91", value="100k")
        b.part("R93", "resistor", "k91", "0", value="1k5")
    else:
        top, bottom = ("0", supply) if negative else (supply, "0")
        b.part("Q91", "jfet", "x91", "g91", "k91", model="J201")
        b.part("R92", "resistor", top, "x91", value="4k7")
        b.part("R93", "resistor", "k91", bottom, value="1k")
    b.part("OUT", "amp", "x91" if listen == "stage" else supply, value="1M")
    extra, data = b.data(), circuit_to_dict(block)
    for kind in ("parts", "labels"):
        far = [{**i, "pos": [i["pos"][0] + 4000, i["pos"][1] + 4000]} for i in extra[kind]]
        data[kind] = [*data.get(kind, []), *far]
    return parse_circuit(data | {"template": False, "ports": {}})


@pytest.mark.parametrize("name", SUPPLIES)
def test_supply_chips_feed_a_stage(sim: Simulator, name: str) -> None:
    assert_close(sim, powered(name, "stage"), 1.0)


@pytest.mark.parametrize("name", SUPPLIES)
def test_supply_chips_sag_as_ngspice_has_them(sim: Simulator, name: str) -> None:
    """The volts of the supply itself: its level at rest, and how the stage's signal moves it."""
    player = Player(sim, powered(name, "supply"))
    assert player.rested
    level = player.sim.op(player.circuit).voltages[player.output]
    assert player.play(np.zeros(100))[-1] == pytest.approx(level, rel=1e-3)
    assert np.abs(response_errors(player)[1]).max() < RESPONSE_DB


def test_an_op_amp_the_user_added_plays(engine: NativeNgspice) -> None:
    """A maker's macromodel through Tools → Add a model, its pins in another order: read inside
    its wrapper."""
    card = LIBRARY.get("LM741").card.replace("UA741    1 2 3 4 5", "UA741 2 1 3 4 5")
    pins = ["-", "+", "V+", "V-", "out"]
    added = make_model(card, "UA741", "opamp", "MY741", "ua741.lib", LIBRARY,
                       engine_measure(engine), pins)  # fmt: skip
    mine = ModelLibrary({**{i: LIBRARY.get(i) for i in LIBRARY.ids()}, "MY741": added.model})
    assert_close(Simulator(engine, mine), gain_of_11(added.model), 0.7, MACROMODEL_DB)


def test_a_pickup_and_its_volume(sim: Simulator) -> None:
    b = CircuitBuilder("pickup")
    b.part("IN", "guitar", "in", source="pickup", pickup={"r": "7k", "l": "3", "c": "110p"},
           volume="500k", rotation=0.7, cable=5)  # fmt: skip
    assert_close(sim, b.part("OUT", "amp", "in", value="1M").build(), 0.3)


def test_turning_a_knob_plays_as_drawn_there(sim: Simulator) -> None:
    def low_pass(rotation: float) -> Circuit:
        b = CircuitBuilder("volume").part("IN", "guitar", "in")
        b.part("VR1", "pot", "0", "w", "in", value="100k", rotation=rotation, taper="A")
        b.part("C1", "capacitor", "w", "0", value="1n")
        return b.part("OUT", "amp", "w", value="1M").build()

    turned, drawn = Player(sim, low_pass(0.9)), Player(sim, low_pass(0.3))
    turned.turn({"VR1": 0.3})
    x = np.sin(2 * np.pi * 1000 * np.arange(960) / RATE)
    assert turned.play(x) == pytest.approx(drawn.play(x), abs=1e-6)
    assert np.abs(response_errors(turned)[1]).max() < RESPONSE_DB


def test_the_reference_starts_at_the_operating_point(sim: Simulator) -> None:
    """10 k into 100 nF beside a 9 V divider: 4.5 V from the first sample, no charging up, and
    a 1 V sine at 318.3 Hz (2πfRC = 1, R the divider's 5 k with 5 k in series) 3 dB down."""
    b = CircuitBuilder("biased").rail("V+", 9.0).part("IN", "guitar", "in")
    b.part("R1", "resistor", "V+", "a", value="10k").part("R2", "resistor", "a", "0", value="10k")
    b.part("R3", "resistor", "a", "x", value="5k").part("C1", "capacitor", "x", "0", value="50n")
    b.part("R4", "resistor", "in", "y", value="10k").part("C2", "capacitor", "y", "0", value="50n")
    b.part("OUT", "amp", "y", value="1G")
    tone = 1 / (2 * np.pi * 10e3 * 50e-9)
    _, waves = sim.from_rest(b.build(), tone, 1.0, 0.05, 96000, ["x", "y"])
    assert waves["x"] == pytest.approx(4.5, abs=1e-3)
    late = waves["y"][len(waves["y"]) // 2 :]
    assert np.abs(late).max() == pytest.approx(0.5**0.5, rel=0.01)


def test_a_circuit_it_cant_play_says_which_part(sim: Simulator) -> None:
    b = CircuitBuilder("breaks down").rail("V+", 110.0).part("IN", "guitar", "in")
    b.part("R1", "resistor", "V+", "d", value="1k").part("R2", "resistor", "in", "0", value="1M")
    b.part("D1", "diode", "0", "d", model="1N4148").part("OUT", "amp", "d")
    with pytest.raises(NotPlayable, match="D1 uses 1N4148: a diode that breaks down"):
        Player(sim, b.build())
