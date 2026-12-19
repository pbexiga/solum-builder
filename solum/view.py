"""What the viewer draws: parts with their pin positions and nets, labels, wires, net
anchors, probes and the knob controls. Geometry comes from `solum.circuit.parts` and nets
from `solum.circuit.connectivity`, so the browser never re-derives either.
"""

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

from solum.circuit.boost import boost_wiring
from solum.circuit.cables import Socket, cable_key, jacks_into, plug_names, plugs, switching_jacks
from solum.circuit.chips import supply_nets, unused_halves
from solum.circuit.connectivity import GROUND, ConnectivityError, Nets, connect, on_segment
from solum.circuit.io import circuit_to_dict
from solum.circuit.open_pins import open_pins
from solum.circuit.parts import COMP_PINS, pin_positions
from solum.circuit.pump import pump_wiring
from solum.circuit.ratings import cap_rating_view
from solum.circuit.schema import (
    CHIP_UNITS,
    POLARISED,
    AmpInput,
    Battery,
    Bjt,
    Capacitor,
    ChargePump,
    Circuit,
    DcJack,
    Diode,
    Guitar,
    Heater,
    HvModule,
    Inverter,
    Jack,
    Jfet,
    Label,
    Mc34063,
    Mosfet,
    Opamp,
    Ota,
    Part,
    Point,
    Pot,
    PowerUnit,
    Regulator,
    Switch,
    Timer,
    Trimmer,
    Triode,
    VSource,
)
from solum.circuit.supply import battery_wiring, power_chip
from solum.circuit.switches import POLE_LETTERS, contacts_text, lug_name
from solum.circuit.timer import timer_wiring
from solum.models import ModelError, ModelLibrary, SparePin
from solum.netlist import input_part
from solum.units import format_value, parse_value


@dataclass(frozen=True)
class ProbeNets:
    """The nets every view compares against: the guitar input and the pedal output."""

    input: str | None
    output: str | None


def probe_nets(circuit: Circuit, nets: Nets) -> ProbeNets:
    """`probes.in` / `probes.out` if set, else the guitar's and the amp's nets."""

    def pick(name: str | None, fallback: tuple[str, str] | None) -> str | None:
        if name:
            try:
                return nets.resolve(name)
            except ConnectivityError:
                pass
        return nets.net_of(*fallback) if fallback else None

    guitar = input_part(circuit)
    amp = next((p for p in circuit.parts if isinstance(p, AmpInput)), None)
    return ProbeNets(
        input=pick(circuit.probes.in_, (guitar.ref, "out") if guitar else None),
        output=pick(circuit.probes.out, (amp.ref, "in") if amp else None),
    )


def rail_nets(circuit: Circuit, nets: Nets) -> set[str]:
    """Supply nets: the power rails, every chip's supply nets (its V+ and V- pins'),
    each charge pump's outputs (D-093) and its own nets (CAP+, CAP-, a doubler's diode
    junction: D-226), each regulator's input and output (D-227), a boost's supply, output
    and switch node and a high-voltage module's input and output (D-444), and GND."""
    rails = {*circuit.power.rails, GROUND}
    for p in circuit.parts:
        if isinstance(p, CHIP_UNITS):
            rails |= set(supply_nets(circuit, nets, p))
        elif isinstance(p, ChargePump):  # its outputs, and the nets inside it (no signal)
            wiring = pump_wiring(circuit, nets, p)
            rails |= {*wiring.driven, nets.net_of(p.ref, "cap+"), nets.net_of(p.ref, "cap-")}
        elif isinstance(p, Regulator):  # what it takes and what it makes (D-227)
            rails |= {nets.net_of(p.ref, "in"), nets.net_of(p.ref, "out")}
        elif isinstance(p, Mc34063):  # its supply, output and switch node (D-444)
            bw = boost_wiring(circuit, nets, p)
            rails |= {nets.net_of(p.ref, "vcc"), bw.supply, bw.node, bw.out} - {""}
        elif isinstance(p, Timer):  # its supply, output and switch node (D-455)
            tw = timer_wiring(circuit, nets, p)
            rails |= {nets.net_of(p.ref, "vcc"), tw.supply, tw.node, tw.out} - {""}
        elif isinstance(p, HvModule):
            rails |= {nets.net_of(p.ref, "vin"), nets.net_of(p.ref, "out")}
    return rails


def part_text(part: Part, pickups: Mapping[str, str] | None = None) -> str:
    """The value line drawn under a part's ref: `4k7`, `500k A`, `2N5089`. A guitar's is
    what it simulates (D-137): the pickup's name from the guide (`pickups`: kind → name),
    "Your pickup" for values of your own, or "Buffered"."""
    match part:
        case Pot():
            return f"{part.value} {part.taper}"
        case Switch():  # a multi-pole switch's type once, under its last pole (D-143)
            switch = part.switch_kind
            last = part.pole is None or part.pole == POLE_LETTERS[switch.poles - 1].lower()
            return switch.short if last else ""
        case VSource():
            return f"{format_value(parse_value(part.value))} V"
        case Battery():
            state = f" {part.state}" if part.state else ""
            return f"{parse_value(part.volts):g} V{state}"
        case DcJack():  # its symbol says plugged in or not, following the Power switch
            return ""
        case Jack():
            return part.label or ("TRS" if part.trs else "TS")
        case Guitar():
            if part.source != "pickup" or part.pickup is None:
                return "Buffered"
            kind = part.pickup.kind
            return (pickups or {}).get(kind, "pickup") if kind else "Your pickup"
        case AmpInput():
            return f"amp {part.value}"
    model = getattr(part, "model", None)
    if model is not None:
        return str(model)
    value = getattr(part, "value", None)
    if value is None:
        return ""
    return value if isinstance(value, str) else format_value(value)


def drawn_pins(
    circuit: Circuit, nets: Nets, part: Part, models: ModelLibrary | None = None
) -> dict[str, tuple[Point, str]]:
    """Pin name → (position, net) for the pins that are drawn and probed: all of them,
    except op-amp compensation pins that connect to nothing on a model without them (most
    have none; with `models`, an LM308's are drawn, D-140)."""
    labelled = {lb.net for lb in circuit.labels}
    pins = {}
    for name, pos in pin_positions(part).items():
        net = nets.net_of(part.ref, name)
        wired = len(nets.members[net]) > 1 or net in labelled
        if name in COMP_PINS and not wired and name not in _model_pins(part, models):
            continue
        pins[name] = (pos, net)
    return pins


def guitar_setup(guitar: Guitar, pickups: Mapping[str, str] | None = None) -> str:
    """What the guitar volume's knob says under it (D-466): the pickup and the cable it
    simulates ("Strat single coil, 3 m cable"), or "Buffered: no pickup load"."""
    pickup = part_text(guitar, pickups)
    if pickup == "Buffered":
        return "Buffered: no pickup load"
    cable = f"{guitar.cable:g} m cable" if guitar.cable > 0 else "no cable"
    return f"{pickup}, {cable}"


def controls(circuit: Circuit, pickups: Mapping[str, str] | None = None) -> list[dict[str, Any]]:
    """One knob per pot (a dual pot's gangs share it, D-217) and one selector per switch,
    in file order (SPEC §1); the guitar's volume is a pot like the others (D-096), marked
    `guitar` so the pane can set it apart (D-465), with its `setup` (`guitar_setup`, the
    guide's names in `pickups`, D-466). The trimmers last, for the pane's closed fold
    (D-512): one its bias target sets is `held`, saying why."""
    found: list[dict[str, Any]] = []
    cables: list[dict[str, Any]] = []
    trimmers: list[dict[str, Any]] = []
    jacks = switching_jacks(circuit)
    for p in circuit.parts:
        if isinstance(p, Guitar):
            if p.has_volume:
                found.append(
                    {"ref": p.ref, "kind": "pot", "label": "Guitar volume", "value": p.volume,
                     "taper": p.taper, "rotation": p.rotation, "guitar": True,
                     "setup": guitar_setup(p, pickups)}
                )  # fmt: skip
            if p.ref in jacks:  # its input jack's cable, unless a J drawn into it has it (D-364)
                cables.append(_cable_switch(p, "Guitar cable"))
        elif isinstance(p, Pot) and p.gang in (None, "a"):  # one per dual pot (D-217)
            knob: dict[str, Any] = {
                "ref": p.knob, "kind": "pot", "label": p.label or p.knob, "value": p.value,
                "taper": p.taper, "rotation": p.rotation,
            }  # fmt: skip
            if p.gang:
                knob["refs"] = circuit.units(p.knob)
            found.append(knob)
        elif isinstance(p, Switch) and p.pole in (None, "a"):  # one per switch (D-143)
            poles = [q.ref for q in circuit.parts if isinstance(q, Switch) and q.switch == p.switch]
            kind = p.switch_kind
            found.append(
                {"ref": p.switch, "kind": "switch", "label": p.label or p.switch,
                 "refs": poles, "position": p.position, "positions": p.position_names,
                 "contacts": [f"{name}: {contacts_text(kind, i)}"
                              for i, name in enumerate(kind.positions)]}
            )  # fmt: skip
        elif isinstance(p, DcJack):
            # the jack's plug picks the supply (D-143), or is the only one (D-359): a switch
            battery = any(isinstance(q, Battery) for q in circuit.parts)
            found.append(
                {"ref": p.ref, "kind": "switch", "label": "Power", "refs": [p.ref],
                 "position": 0 if p.plugged else 1,
                 "positions": ["DC jack", "Battery"] if battery else ["Plugged in", "Unplugged"],
                 "field": "plugged", "values": [True, False]}
            )  # fmt: skip
        elif isinstance(p, Jack) and p.ref in jacks:
            # what's in it switches the guitar, amp, ring, battery (D-354, D-355)
            cables.append(_cable_switch(p, f"{p.label or p.ref} cable"))
        elif isinstance(p, Trimmer):
            trimmers.append(_trimmer_knob(p))
    # the cables after the pedal's own knobs and switches (D-364), the trimmers last (D-512)
    return found + cables + trimmers


def _trimmer_knob(p: Trimmer) -> dict[str, Any]:
    """A trimmer's knob in Knobs' Trimmers fold (D-512), named as a pot's is (its ref beside
    it, as every knob's); `held` when
    its bias target sets it, so there's nothing to turn."""
    knob: dict[str, Any] = {
        "ref": p.ref, "kind": "trimmer", "label": p.label or p.ref, "value": p.value,
        "taper": p.taper, "rotation": p.rotation,
    }  # fmt: skip
    if p.bias_target:
        t = p.bias_target
        knob["held"] = (
            f"Set by its target ({t.node} at {t.volts:g} V). Open it and remove the target "
            "to turn it here."
        )
    return knob


def _cable_switch(p: Socket, label: str) -> dict[str, Any]:
    """A jack's cable switch in Knobs: what's in it, each position setting `plug`."""
    return {"ref": cable_key(p), "kind": "switch", "label": label, "refs": [p.ref],
            "position": plugs(p).index(p.plug), "positions": plug_names(p), "field": "plug",
            "values": list(plugs(p))}  # fmt: skip


def _sign(x: int) -> int:
    return (x > 0) - (x < 0)


def _wire_ways(circuit: Circuit, at: Point) -> set[Point]:
    """The directions wires leave point `at` in (both ways for one passing through)."""
    ways: set[Point] = set()
    for w in circuit.wires:
        ends = (w.from_, w.to)
        if at in ends:
            far = w.to if at == w.from_ else w.from_
            ways.add((_sign(far[0] - at[0]), _sign(far[1] - at[1])))
        elif on_segment(at, w.from_, w.to):
            d = (_sign(w.to[0] - w.from_[0]), _sign(w.to[1] - w.from_[1]))
            ways |= {d, (-d[0], -d[1])}
    return ways


SIDES: tuple[Point, ...] = ((0, -1), (0, 1), (1, 0), (-1, 0))
"""Where a label off a pin puts its text, in order of preference: above, below, right, left."""


def _label_view(lb: Label, side: Point) -> dict[str, Any]:
    """A label as the canvas draws it."""
    return {"net": lb.net, "pos": list(lb.pos), "side": list(side), "rot": lb.rot}


def label_sides(circuit: Circuit) -> list[Point]:
    """For each label, the unit direction its text goes: away from the part whose pin it
    sits on (clear of the symbol); off a pin, the first of `SIDES` no wire leaves the
    label by, so the text doesn't sit on a wire (D-114)."""
    away: dict[Point, Point] = {}
    for p in circuit.parts:
        for pos in pin_positions(p).values():
            dx, dy = pos[0] - p.pos[0], pos[1] - p.pos[1]
            away.setdefault(pos, (_sign(dx), 0) if abs(dx) >= abs(dy) else (0, _sign(dy)))

    def free(at: Point) -> Point:
        ways = _wire_ways(circuit, at)
        return next((s for s in SIDES if s not in ways), SIDES[0])

    return [away.get(lb.pos) or free(lb.pos) for lb in circuit.labels]


def junctions(circuit: Circuit) -> list[Point]:
    """Points where three or more wire ends, pins or passing wires meet (drawn as dots)."""
    pins = [pos for p in circuit.parts for pos in pin_positions(p).values()]
    ends = [pt for w in circuit.wires for pt in (w.from_, w.to)]
    found = []
    for pt in sorted(set(ends)):
        through = sum(
            1 for w in circuit.wires if pt not in (w.from_, w.to) and on_segment(pt, w.from_, w.to)
        )
        if ends.count(pt) + pins.count(pt) + 2 * through >= 3:
            found.append(pt)
    return found


def wire_nets(circuit: Circuit, nets: Nets) -> list[str | None]:
    """The net each wire belongs to (None for a wire that touches nothing)."""
    known: dict[Point, str] = {lb.pos: lb.net for lb in circuit.labels}
    for p in circuit.parts:
        for name, pos in pin_positions(p).items():
            known[pos] = nets.net_of(p.ref, name)
    result: list[str | None] = [None] * len(circuit.wires)
    changed = True
    while changed:  # spread nets along chains of wires
        changed = False
        for i, w in enumerate(circuit.wires):
            if result[i] is not None:
                continue
            hit = next((n for pt, n in known.items() if on_segment(pt, w.from_, w.to)), None)
            if hit is not None:
                result[i] = hit
                known[w.from_] = known[w.to] = hit
                changed = True
    return result


def _model_pins(part: Part, models: ModelLibrary | None) -> set[str]:
    """The pins a part's model simulates (an op-amp subcircuit's), if known."""
    model = getattr(part, "model", None)
    if models is None or model is None or model not in models:
        return set()
    return set(models.get(model).info.pins)


def pin_number(part: Part, pin: str, models: ModelLibrary | None) -> int | None:
    """A chip unit's pin's datasheet number (D-140, D-180), a power unit's (D-179), a
    regulator's (D-227), a tube's socket pin (D-427), a boost's or a module's (D-444) or a
    timer's (D-455), when its model's record has them."""
    chips = (*CHIP_UNITS, Triode, PowerUnit, Heater, Regulator, Mc34063, Timer, HvModule)
    if not isinstance(part, chips) or models is None or part.model not in models:
        return None
    half = part.half if isinstance(part, (*CHIP_UNITS, Triode)) else None
    return models.get(part.model).pin_number(pin, half)


def spare_pins(part: Part, models: ModelLibrary | None) -> dict[str, SparePin]:
    """The pins whose meaning is this chip's own within its family (a charge pump's 1, 6,
    7; an ECC88's pin 9, the screen where a 12AX7 has its heater's centre tap, D-482), by
    pin, from its model's record (D-468); none for any other part."""
    if not isinstance(part, ChargePump | Heater) or models is None or part.model not in models:
        return {}
    package = models.get(part.model).info.package
    return package.spare if package else {}


def spare_pin_name(part: Part, pin: str, models: ModelLibrary | None) -> str | None:
    """A spare pin's name on this chip ("LV", "FB/SD"), or None (D-468)."""
    spare = spare_pins(part, models).get(pin)
    return spare.name if spare else None


def spare_pin_about(part: Part, pin: str, models: ModelLibrary | None) -> str | None:
    """What a spare pin does on this chip, in words, or None (D-468)."""
    spare = spare_pins(part, models).get(pin)
    return spare.does if spare else None


def switch_draw(part: Switch) -> dict[str, Any]:
    """A pole's symbol (D-143): its lugs (the common first), at each position the lug its
    common joins (None: open), and its look (a toggle's column, a rotary's arc, 9c)."""
    kind = part.switch_kind
    index = POLE_LETTERS.index(part.pole.upper()) if part.pole else 0
    return {
        "kind": part.kind, "pole": part.pole, "look": kind.look,
        "names": part.position_names if part.names else None, "position": part.position,
        "lugs": [lug_name(kind, part.pole, lug) for lug in kind.lugs],
        "closed": [None if (lug := c[index]) is None else lug_name(kind, part.pole, lug)
                   for c in kind.closed],
    }  # fmt: skip


def _draw_fields(part: Part) -> dict[str, Any]:
    """What a symbol needs beyond its type: a capacitor's kind, a switch's poles/throws,
    a chip unit's chip and half, a power unit's chip."""
    if isinstance(part, Capacitor):
        # its kind for View → Capacitor types ("100n film")
        return {"polarised": part.kind in POLARISED, "kind": part.kind}
    if isinstance(part, Switch):
        return switch_draw(part)
    if isinstance(part, DcJack):
        return {"plugged": part.plugged}
    if isinstance(part, Socket) and part.trs:  # the plug drawn, per Knobs position too
        return {"trs": True, "plug": part.plug, "plugs": list(plugs(part))}
    if isinstance(part, Guitar | Jack):
        return {"trs": part.trs}
    if isinstance(part, Opamp):
        return {"chip": part.chip, "half": part.half, "show_pins": part.show_pins}
    if isinstance(part, Inverter | Ota):
        return {"chip": part.chip, "half": part.half}
    if isinstance(part, Triode):
        return {"chip": part.chip, "half": part.half}
    if isinstance(part, PowerUnit | Heater):
        return {"chip": part.chip}
    return {}


def _polarity(part: Part, models: ModelLibrary | None) -> str | None:
    if models is None or not isinstance(part, Bjt | Jfet | Mosfet):
        return None
    try:
        return models.get(part.model).polarity
    except ModelError:
        return None


def _part_entry(
    p: Part,
    pins: list[dict[str, Any]],
    models: ModelLibrary | None,
    pickups: Mapping[str, str] | None,
) -> dict[str, Any]:
    return {
        "ref": p.ref, "type": p.type, "pos": list(p.pos), "rot": p.rot,
        "text": part_text(p, pickups),
        "label": getattr(p, "label", None), "pins": pins,
        "note": p.note or None, "polarity": _polarity(p, models),
        "draw": _draw_fields(p) | _model_draw(p, models),
    }  # fmt: skip


def _model_draw(part: Part, models: ModelLibrary | None) -> dict[str, Any]:
    """What a part's model changes in its drawing: a depletion MOSFET's solid channel
    (D-178), a zener's bent cathode bar (D-229), an adjustable regulator's ADJ (D-436), a
    charge pump's names for its pins 1, 6 and 7 (D-468)."""
    if isinstance(part, ChargePump):  # its pins 1, 6, 7 named as its sheet names them (D-468)
        names = {pin: sp.name for pin, sp in spare_pins(part, models).items()}
        return {"pin_names": names} if names else {}
    if models is None or not isinstance(part, Mosfet | Diode | Regulator):
        return {}
    try:
        model = models.get(part.model)
    except ModelError:
        return {}
    if isinstance(part, Mosfet):
        return {"depletion": True} if model.depletion else {}
    if isinstance(part, Regulator):
        return {"adjustable": True} if model.adjustable else {}
    return {"zener": True} if model.zener else {}


def text_entries(circuit: Circuit) -> list[dict[str, Any]]:
    """The sheet's text blocks (D-091): drawn, never part of the circuit."""
    return [{"title": t.title, "text": t.text, "pos": list(t.pos)} for t in circuit.texts]


def _unconnected_view(
    circuit: Circuit,
    models: ModelLibrary | None,
    err: ConnectivityError,
    pickups: Mapping[str, str] | None,
) -> dict[str, Any]:
    """Geometry only, for wiring that contradicts itself mid-edit (two labels joined):
    the editor can still draw it and undo, `problem` says what's wrong and `clash` where
    (the labels wired together, D-335)."""
    parts = [
        _part_entry(
            p,
            [{"name": n, "pos": list(pos), "net": None} for n, pos in pin_positions(p).items()
             if n not in COMP_PINS],
            models, pickups,
        )
        for p in circuit.parts
    ]  # fmt: skip
    return {
        "circuit": circuit_to_dict(circuit),
        "parts": parts,
        "labels": [
            _label_view(lb, side)
            for lb, side in zip(circuit.labels, label_sides(circuit), strict=True)
        ],
        "wires": [{"from": list(w.from_), "to": list(w.to), "net": None} for w in circuit.wires],
        "texts": text_entries(circuit),
        "junctions": [list(j) for j in junctions(circuit)],
        "nets": {},
        "probes": {"in": None, "out": None},
        "controls": controls(circuit, pickups),
        "power": power_chip(circuit),
        "cap_rating": cap_rating_view(circuit),  # filled on choosing the type (D-360)
        "battery_wiring": None,
        "problem": str(err),
        "clash": [list(p) for p in err.at],
    }


def circuit_view(
    circuit: Circuit,
    models: ModelLibrary | None = None,
    pickups: Mapping[str, str] | None = None,
) -> dict[str, Any]:
    """Everything the schematic, the knobs panel and the probes need, as JSON-ready data.
    With `models`, transistors carry their polarity (`n`/`p`) for the symbol's arrow;
    with `pickups` (the guide's kind → name), the guitar shows its pickup's name.
    When the wiring contradicts itself, nets are left out and `problem` says why."""
    try:
        nets = connect(circuit)
    except ConnectivityError as err:
        return _unconnected_view(circuit, models, err, pickups)
    rails = rail_nets(circuit, nets)
    from solum.rules.graph import ac_grounds  # graph builds on this module's rail_nets

    biased = ac_grounds(circuit, nets, rails)

    parts = [
        _part_entry(
            p,
            [{"name": name, "pos": list(pos), "net": net, "number": pin_number(p, name, models)}
             for name, (pos, net) in drawn_pins(circuit, nets, p, models).items()],
            models, pickups,
        )
        for p in circuit.parts
    ]  # fmt: skip
    spare = unused_halves(circuit, nets)
    for entry, p in zip(parts, circuit.parts, strict=True):
        if entry["ref"] in spare:
            entry["draw"]["unused"] = True
        else:  # a pin connected to nothing, as Problems says: marked at its end (D-513)
            found = set(open_pins(circuit, nets, p, rails))
            for pin in entry["pins"]:
                if pin["name"] in found:
                    pin["open"] = True
        if isinstance(p, Guitar) and (into := jacks_into(circuit, nets, p)):
            entry["draw"] = {"trs": False, "taken": into[0].ref}  # its jack is J (D-364)
            entry["pins"] = [pin for pin in entry["pins"] if pin["name"] != "ring"]

    anchors: dict[str, list[Point]] = {name: [] for name in nets.members}
    for lb in circuit.labels:
        anchors[lb.net].append(lb.pos)
    for name, members in nets.members.items():
        if not anchors[name] and members:
            ref, pin = members[0]
            anchors[name].append(pin_positions(circuit.part(ref))[pin])

    probes = probe_nets(circuit, nets)
    return {
        "circuit": circuit_to_dict(circuit),
        "parts": parts,
        "labels": [
            _label_view(lb, side)
            for lb, side in zip(circuit.labels, label_sides(circuit), strict=True)
        ],
        "wires": [
            {"from": list(w.from_), "to": list(w.to), "net": net}
            for w, net in zip(circuit.wires, wire_nets(circuit, nets), strict=True)
        ],
        "texts": text_entries(circuit),
        "junctions": [list(j) for j in junctions(circuit)],
        "nets": {
            name: {
                "anchors": [list(a) for a in anchors[name]],
                "rail": name in rails,
                # a bias net a big cap holds still (VREF, the Klon's VR): drawn as a supply
                "bias": name in biased,
                "note": circuit.net_notes.get(name),
            }
            for name in sorted(nets.members)
        },
        "probes": {"in": probes.input, "out": probes.output},
        "controls": controls(circuit, pickups),
        "power": power_chip(circuit),
        "cap_rating": cap_rating_view(circuit),  # filled on choosing the type (D-360)
        "battery_wiring": battery_wiring(circuit, nets),
        "problem": None,
    }
