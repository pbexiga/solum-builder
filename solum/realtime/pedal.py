"""A drawn circuit ready for solum-engine, and the file solum-player opens (D-1019, D-1024).

The file, `.solum`, holds what a player without Python needs: the element list, the node the
guitar plugs into and the one the amp is on, and each knob and switch: its name, where it's
drawn and its resistors' ohms all along its turn or at each position, so the pot model and the
switches keep their one owner (`solum.circuit.pot`, `solum.circuit.switches`). Nothing in it
depends on a sample rate. Its shape is written down in `docs/maintainer/solum-player/solum-file.md`.

The guitars the player offers are its own (`player/data/guitar.json`, written by
`scripts/player_guitar.py` from `player_guitar`): each pickup's elements, which it puts where the
guitar plugs in, as a render has it (D-096), and the filter that takes the real guitar's own
colour out first, or it would count twice: one for each volume pot, as the pot is part of it.
"""

from collections.abc import Container
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

from solum.analysis.measures import to_db
from solum.audio.render import RATE, amp_net, undo_taps
from solum.bias import bias_trimmers
from solum.circuit.connectivity import connect
from solum.circuit.pot import pot_resistances
from solum.circuit.schema import SCHEMA_VERSION, Circuit, Pot, Switch
from solum.guides import Pickup, PickupGuide
from solum.netlist import Ac, element_name, input_part
from solum.realtime.compile import ElementList, compile_circuit, knob_ohms
from solum.simulate import Simulator
from solum.units import parse_value

if TYPE_CHECKING:
    from solum.realtime.bypass import Bypass

FORMAT = "solum pedal"
# goes up only when a player made before would play the file wrong: it ignores what it doesn't know
FORMAT_VERSION = 1
CABLE_M = 3.0  # the lead between a pickup and the pedal, as the starters have
GUITAR_POTS = ("250k", "500k", "1M")  # the volume pots offered, all audio taper
GUITAR_TAPER = "A"
GUITAR_NODE = "IN"  # stands for the pedal's input in a pickup's elements
# of the pickups, the one that tells the starters apart best: Big Muffs 2 dB, a Rangemaster 4
TELLING_PICKUP, REACTS_DB = "Tele bridge", 3.0
REACTS_AT = Ac(start=1000.0, stop=2000.0, per_decade=10)  # its first, 1 kHz, is what's read
MOST_CONTROLS = 20  # two pages of the player's card (`kMostControls` in player/src/control.h)
TURN_STEPS = 100  # a knob's turn in the file: every taper bends on one of these (a test checks)


@dataclass(frozen=True)
class Pedal:
    """A circuit as solum-engine gets it."""

    circuit: Circuit  # its bias trimmers solved, and left there: they're inside the box
    output: str  # the net the amp is on
    elements: ElementList

    @property
    def probe(self) -> str:
        """The element list's node for the output."""
        return self.elements.nodes[self.output]


def compile_pedal(sim: Simulator, drawn: Circuit) -> Pedal:
    """`drawn` with its trimmers solved, compiled. Raises `NotPlayable` when a part can't be."""
    circuit = sim.solve_bias(drawn).circuit
    for trimmer in bias_trimmers(circuit):
        circuit = circuit.with_part(trimmer.ref, bias_target=None)
    output = connect(circuit).resolve(amp_net(circuit))
    return Pedal(circuit, output, compile_circuit(circuit, sim.models, sim.op(circuit).voltages))


def buffered(drawn: Circuit) -> Circuit:
    """`drawn` with its guitar after a buffer, whatever guitar it has."""
    guitar = input_part(drawn)
    return drawn.with_part(guitar.ref, source="ideal", volume=None) if guitar else drawn


def with_pickup(drawn: Circuit, pickup: Pickup) -> Circuit:
    """`drawn` with this pickup plugged in, its volume pot the usual one and all the way up."""
    guitar = input_part(drawn)
    assert guitar is not None
    return drawn.with_part(
        guitar.ref,
        source="pickup",
        pickup={"r": pickup.r, "l": pickup.l, "c": pickup.c, "kind": pickup.kind},
        volume=pickup.volume,
        taper=GUITAR_TAPER,
        rotation=1.0,
        cable=CABLE_M,
    )


def reacts_to_pickup(sim: Simulator, pedal: Pedal, guide: PickupGuide) -> bool:
    """Whether a `buffered` circuit's quiet sound at 1 kHz, its knobs as drawn, is clearly louder
    or softer plugged into a pickup, as a fuzz's mostly is (D-1037)."""
    if input_part(pedal.circuit) is None:
        return False
    pickup = next(p for p in guide.pickups if p.name == TELLING_PICKUP)
    loud, plugged = (
        to_db(sim.ac(circuit, REACTS_AT).responses[pedal.output])[0]
        for circuit in (pedal.circuit, with_pickup(pedal.circuit, pickup))
    )
    return bool(abs(plugged - loud) > REACTS_DB)


def player_file(
    pedal: Pedal, engine: str, bypass: "Bypass | None", reacts: bool,
    fixed: Container[str] = (), saver: bool = True,
) -> dict[str, Any]:  # fmt: skip
    """What solum-player opens. `pedal`: a `buffered` circuit's. `engine`: the solum-engine
    version this was checked with (`Library.version`). `bypass`: the drawn one, or None.
    `reacts`: `reacts_to_pickup`'s.
    `fixed`: the switches left out of it, where they are for good (`powered`). `saver`: it plays
    properly in the player's CPU saver too (`saver_troubles`)."""
    circuit = pedal.circuit
    lines = pedal.elements.text.splitlines()
    guitar, node = input_part(circuit), None
    if guitar is not None:  # its source is the player's to put in
        [source] = [s for s in lines if s.split()[:2] == ["V", element_name("V", guitar.ref)]]
        lines.remove(source)
        node = source.split()[2]
    knobs = _knobs(circuit)
    switches = [s for s in _switches(circuit) if s["ref"] not in fixed]
    own = bypass.switch if bypass else None
    count = len(knobs) + sum(s["kind"] != "footswitch" and s["ref"] != own for s in switches)
    if count > MOST_CONTROLS:
        raise ValueError(
            f"This pedal has {count} knobs and switches, and solum-player shows {MOST_CONTROLS} "
            "at most. Put fixed resistors in place of some."
        )
    return {
        "format": FORMAT,
        "version": FORMAT_VERSION,
        "name": circuit.name,
        "type": circuit.type,
        "circuit": {
            "id": circuit.id,
            "version": [circuit.version.major, circuit.version.minor],
            "schema": SCHEMA_VERSION,
        },
        "engine": engine,
        "input": node,
        "output": pedal.probe,
        "knobs": knobs,
        "switches": switches,
        "bypass": {"switch": bypass.switch, "position": bypass.position} if bypass else None,
        "reacts_to_pickup": reacts,
        "cpu_saver": saver,
        "elements": "\n".join(lines) + "\n",
    }


def _knobs(circuit: Circuit) -> list[dict[str, Any]]:
    out = []
    pots = [p for p in circuit.parts if isinstance(p, Pot)]
    for ref, pot in {p.knob: p for p in pots}.items():  # a dual pot's two are one
        turns = [
            knob_ohms(circuit.with_part(ref, rotation=step / TURN_STEPS))
            for step in range(TURN_STEPS + 1)
        ]
        if resistors := _moving(turns):
            out.append({"ref": ref, "name": pot.label or ref, "at": pot.rotation,
                        "resistors": resistors})  # fmt: skip
    return out


def _switches(circuit: Circuit) -> list[dict[str, Any]]:
    out = []
    poles = [p for p in circuit.parts if isinstance(p, Switch)]
    for ref, switch in {p.switch: p for p in poles}.items():
        names = switch.position_names
        places = [knob_ohms(circuit.with_part(ref, position=k)) for k in range(len(names))]
        if resistors := _moving(places):
            out.append({"ref": ref, "name": switch.label or ref,
                        "kind": switch.switch_kind.group.lower(), "at": switch.position,
                        "positions": names, "resistors": resistors})  # fmt: skip
    return out


def _moving(places: list[dict[str, float]]) -> list[dict[str, Any]]:
    """The resistors that aren't the same everywhere, each with its ohms at every place. None: a
    part left out of the element list."""
    names = [n for n in places[0] if len({ohms[n] for ohms in places}) > 1]
    return [{"name": n, "ohms": [ohms[n] for ohms in places]} for n in names]


# ---- the player's own guitars ----


def player_guitar(sim: Simulator, plain: Circuit, pickups: PickupGuide) -> dict[str, Any]:
    """What `player/data/guitar.json` holds: the guide's pickups and the volume pots. `plain`:
    any circuit with a guitar."""
    drawn = buffered(plain)
    without = compile_pedal(sim, drawn).elements.text.splitlines()
    guitar = input_part(drawn)
    assert guitar is not None
    source = element_name("V", guitar.ref)
    [node] = [s.split()[2] for s in without if s.split()[1] == source]
    offered = []
    for p in pickups.pickups:
        circuit = with_pickup(drawn, p)
        lines = compile_pedal(sim, circuit).elements.text.splitlines()
        own = [s.split() for s in lines if s not in without]
        taps = []
        for pot in GUITAR_POTS:
            real = input_part(circuit.with_part(guitar.ref, volume=pot))
            assert real is not None
            # nine figures: 120 dB under what the interface gives
            taps.append([float(f"{t:.9g}") for t in undo_taps(sim, real)])
        offered.append({
            "name": p.name, "kind": p.kind, "pot": p.volume, "taps": taps,
            "elements": "\n".join(
                " ".join([*w[:2], *(GUITAR_NODE if n == node else n for n in w[2:4]), *w[4:]])
                for w in own
            ),
        })  # fmt: skip
    return {
        "about": "Written by scripts/player_guitar.py: change library/guides/pickups.yaml instead.",
        "rate": RATE,  # the samples a second the taps are for
        "node": GUITAR_NODE,
        "pickups": offered,
        "pots": _guitar_pots(guitar.ref),
    }


def _guitar_pots(ref: str) -> list[dict[str, Any]]:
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
