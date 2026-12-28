"""A drawn circuit ready for solum-engine, and the file solum-player opens (D-1019).

The file holds what a player without Python needs: the element list, and for each knob its
name, where it's drawn and its resistors' ohms all along its turn, so the pot model keeps its
one owner (`solum.circuit.pot`). It holds the pedal once for each guitar the player offers: after
a buffer, and with each pickup of the guide for it to load, as a render has it (D-096). A pickup
comes with the filter that takes the real guitar's own colour out first, or it would count
twice: one for each volume pot, as the pot is part of that colour. A draft: the format is
settled with the full player.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any

from solum.audio.render import amp_net, undo_taps
from solum.circuit.connectivity import connect
from solum.circuit.pot import pot_resistances
from solum.circuit.schema import Circuit, Pot
from solum.guides import PickupGuide
from solum.netlist import element_name, input_part
from solum.realtime.compile import ElementList, compile_circuit, knob_ohms
from solum.simulate import Simulator
from solum.units import parse_value

FORMAT = "solum-player pedal"
BUFFERED = "Off (buffered)"
CABLE_M = 3.0  # the lead between a pickup and the pedal, as the starters have
GUITAR_POTS = ("250k", "500k", "1M")  # the volume pots offered, all audio taper
GUITAR_TAPER = "A"
TURN_STEPS = 100  # a knob's turn in the file: every taper bends on one of these (a test checks)


@dataclass(frozen=True)
class Pedal:
    """A circuit as solum-engine gets it."""

    circuit: Circuit  # its bias trimmers solved
    output: str  # the net the amp is on
    elements: ElementList

    @property
    def probe(self) -> str:
        """The element list's node for the output."""
        return self.elements.nodes[self.output]


def compile_pedal(sim: Simulator, drawn: Circuit) -> Pedal:
    """`drawn` with its trimmers solved, compiled. Raises `NotPlayable` when a part can't be."""
    circuit = sim.solve_bias(drawn).circuit
    output = connect(circuit).resolve(amp_net(circuit))
    return Pedal(circuit, output, compile_circuit(circuit, sim.models, sim.op(circuit).voltages))


@dataclass(frozen=True)
class GuitarPedal:
    """The pedal with one of the guitars the player offers plugged in."""

    name: str
    pedal: Pedal
    pot: str | None = None  # the pickup's usual volume pot, of `GUITAR_POTS`; None: buffered
    # the filter for what comes in from the real guitar, with each of `GUITAR_POTS`
    taps: tuple[tuple[float, ...], ...] = ()


def compile_guitars(
    sim: Simulator, drawn: Circuit, pickups: PickupGuide
) -> tuple[GuitarPedal, ...]:
    """`drawn` after a buffer, then with each of the guide's pickups, whatever guitar it has.
    The guitar's volume is up: the player turns it (`guitar_pots`)."""
    guitar = input_part(drawn)
    if guitar is None:
        return (GuitarPedal(BUFFERED, compile_pedal(sim, drawn)),)
    buffered = drawn.with_part(guitar.ref, source="ideal", volume=None)
    out = [GuitarPedal(BUFFERED, compile_pedal(sim, buffered))]
    for p in pickups.pickups:
        circuit = drawn.with_part(
            guitar.ref,
            source="pickup",
            pickup={"r": p.r, "l": p.l, "c": p.c, "kind": p.kind},
            volume=p.volume,
            taper=GUITAR_TAPER,
            rotation=1.0,
            cable=CABLE_M,
        )
        taps = []
        for pot in GUITAR_POTS:
            real = input_part(circuit.with_part(guitar.ref, volume=pot))
            assert real is not None
            taps.append(tuple(float(t) for t in undo_taps(sim, real)))
        out.append(GuitarPedal(p.name, compile_pedal(sim, circuit), p.volume, tuple(taps)))
    return tuple(out)


def guitar_pots(ref: str) -> list[dict[str, Any]]:
    """The volume pots offered for guitar `ref`: each one's two resistors along its turn."""
    out = []
    for pot in GUITAR_POTS:
        turns = [
            pot_resistances(parse_value(pot), step / TURN_STEPS, GUITAR_TAPER)
            for step in range(TURN_STEPS + 1)
        ]
        halves = zip(("vola", "volb"), zip(*turns, strict=True), strict=True)
        resistors = [{"name": element_name("R", ref, h), "ohms": list(o)} for h, o in halves]
        out.append({"name": pot, "resistors": resistors})
    return out


def player_file(guitars: Sequence[GuitarPedal], engine: str) -> dict[str, Any]:
    """What solum-player opens. `engine`: the checksum of the solum-engine source this was
    checked with (`Library.source_checksum`)."""
    pedal = guitars[0].pedal  # its knobs are the same with any guitar
    knobs = []
    pots = [p for p in pedal.circuit.parts if isinstance(p, Pot)]
    for knob, pot in {p.knob: p for p in pots}.items():  # a dual pot's two are one
        turns = [
            knob_ohms(pedal.circuit.with_part(knob, rotation=step / TURN_STEPS))
            for step in range(TURN_STEPS + 1)
        ]
        turned = [n for n in turns[0] if turns[0][n] != turns[-1][n]]
        if turned:  # none: a pot left out of the element list
            resistors = [{"name": n, "ohms": [ohms[n] for ohms in turns]} for n in turned]
            knobs.append({"name": pot.label or knob, "at": pot.rotation, "resistors": resistors})
    guitar = input_part(pedal.circuit)
    return {
        "format": FORMAT,
        "draft": True,
        "name": pedal.circuit.name,
        "engine": engine,
        "guitars": [
            {
                "name": g.name,
                "pot": g.pot,
                "taps": [list(taps) for taps in g.taps],
                "elements": g.pedal.elements.text,
                "output": g.pedal.probe,
            }
            for g in guitars
        ],
        "guitar_pots": guitar_pots(guitar.ref) if guitar else [],
        "knobs": knobs,
    }
