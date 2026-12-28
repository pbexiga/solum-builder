"""A drawn circuit ready for solum-engine, and the file solum-player opens (D-1019).

The file holds what a player without Python needs: the element list, and for each knob its
name, where it's drawn and its resistors' ohms all along its turn, so the pot model keeps its
one owner (`solum.circuit.pot`). With a pickup drawn, also the filter that takes the pickup of
the guitar being played back out, as a render does for its clip (D-096), or it would count
twice. A draft: the format is settled with the full player.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any

from solum.audio.render import amp_net, undo_taps
from solum.circuit.connectivity import connect
from solum.circuit.schema import Circuit, Pot
from solum.netlist import input_part
from solum.realtime.compile import ElementList, compile_circuit, knob_ohms
from solum.simulate import Simulator

FORMAT = "solum-player pedal"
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


def guitar_taps(sim: Simulator, circuit: Circuit) -> list[float]:
    """The filter for what comes in from the guitar; none when no pickup is drawn."""
    guitar = input_part(circuit)
    if guitar is None or guitar.source != "pickup":
        return []
    return [float(t) for t in undo_taps(sim, guitar)]


def compile_buffered(sim: Simulator, drawn: Circuit) -> Pedal | None:
    """The pedal with a stiff source for its guitar, as after a buffer: what's played when the
    pickup's loading is switched off. None when no pickup is drawn."""
    guitar = input_part(drawn)
    if guitar is None or guitar.source != "pickup":
        return None
    return compile_pedal(sim, drawn.with_part(guitar.ref, source="ideal"))


def player_file(
    pedal: Pedal, engine: str, guitar: Sequence[float] = (), buffered: Pedal | None = None
) -> dict[str, Any]:
    """What solum-player opens. `engine`: the checksum of the solum-engine source this was
    checked with (`Library.source_checksum`); `guitar`: `guitar_taps`; `buffered`:
    `compile_buffered`."""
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
    return {
        "format": FORMAT,
        "draft": True,
        "name": pedal.circuit.name,
        "engine": engine,
        "guitar": list(guitar),
        "elements": pedal.elements.text,
        "output": pedal.probe,
        "buffered": buffered and {"elements": buffered.elements.text, "output": buffered.probe},
        "knobs": knobs,
    }
