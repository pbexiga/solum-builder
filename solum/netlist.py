"""Circuit → SPICE netlist. The only code that writes netlists from circuits.

One netlist holds one analysis (D-028). Nets map to SPICE nodes (`GND` is node 0);
`Netlist.nodes` keeps that map so results can be read back by net name.
"""

import itertools
import math
import re
from collections.abc import Iterable
from dataclasses import dataclass, field

from solum.circuit.boost import PIN_NUMBERS as BOOST_PINS
from solum.circuit.boost import BoostWiring, boost_wiring
from solum.circuit.cables import battery_cut_off
from solum.circuit.chips import left_out, supply_nets
from solum.circuit.connectivity import GROUND, Nets, connect, loose_net, loose_parts
from solum.circuit.parts import POWER_PINS, closed_contacts, pin_offsets, switch_contacts
from solum.circuit.pot import pot_resistances
from solum.circuit.pump import pump_wiring
from solum.circuit.schema import (
    AmpInput,
    Battery,
    Bjt,
    Capacitor,
    ChargePump,
    ChipUnit,
    Circuit,
    DcJack,
    Diode,
    Guitar,
    Heater,
    HvModule,
    Inductor,
    Inverter,
    Jack,
    Jfet,
    Led,
    Mc34063,
    Mosfet,
    Opamp,
    Ota,
    Part,
    Pot,
    Regulator,
    Resistor,
    Switch,
    Timer,
    Trimmer,
    Triode,
    VSource,
)
from solum.circuit.supply import battery_of, live_rails, on_battery
from solum.circuit.timer import PIN_NUMBERS as TIMER_PINS
from solum.circuit.timer import TimerWiring, timer_wiring
from solum.models import FitError, Model, ModelCard, ModelLibrary, model_cards_text
from solum.units import format_quantity, parse_value

SWITCH_ON = 0.01  # ohms across a closed contact
SWITCH_OFF = 1e12  # ohms across an open one (keeps unused throws from floating)
# ngspice's gmin as a resistor: a triode's plate and grid to its cathode (D-431), a lone
# MOSFET gate to its source, a block's undriven port to ground (D-470), so an open pin
# solves rather than leaving a singular matrix
GMIN_LEAK = 1e12
# Typical guitar cable (Sound On Sound, "Choosing guitar cables"; library/guides/pickups.yaml)
CABLE_FARADS_PER_METRE = 100e-12
PUMP_STEPS = 20  # transient steps per pump cycle: within 0.2 dB of 100 steps (D-093)
PUMP_EDGE = 8  # sharpness of its on/off switching (tanh of this x a sine; D-093)
PUMP_LEAK = 1e9  # ohms holding a pump's inner node and pins, a regulator's gnd (D-437)


class NetlistError(ValueError):
    """The circuit can't be turned into a netlist (plain-English message); `ref`: the part
    it's about, when one is (D-345)."""

    def __init__(self, message: str, ref: str | None = None) -> None:
        super().__init__(message)
        self.ref = ref


@dataclass(frozen=True)
class Op:
    """DC operating point, plus each transistor's current (for saturation checks)."""


@dataclass(frozen=True)
class Ac:
    """Small-signal frequency response with a 1 V AC source at the guitar input."""

    start: float = 10.0
    stop: float = 100e3
    per_decade: int = 50
    # For measuring each semiconductor as an N-port (`Simulator.linearise`, D-079): `sense`
    # puts a 0 V source in series with every semiconductor pin, so its current can be read;
    # `inject` (a net) drives 1 A AC into that net instead of 1 V at the guitar input.
    sense: bool = False
    inject: str | None = None
    # `open`: the guitar or the amp left out, 1 GΩ to ground in its place so its net keeps
    # a path at DC: an impedance looking into the circuit from there (D-127); or a triode,
    # each of its pins so: what its plate and cathode drive, its load lines (D-428).
    open: str | None = None


@dataclass(frozen=True)
class Tran:
    """Transient with a sine at the guitar input. `save` lists nets to keep (empty = all).

    With `source_file`, the guitar plays a recording instead of the sine: a text file of
    "time volts" lines read by XSPICE's `filesource`, scaled by `gain` (audio renders;
    a file is as fast as the built-in sine, an inline PWL source ~50 times slower).

    `pump_ripple` False runs every charge pump at its average: no switching, so no 25 kHz
    steps to follow (an audio render about ten times faster; its whine is left out).

    `keep_from`: only the points from that time on come back (a wait's last point is all
    that's wanted of it). `state` and `coil_amps`: where the run begins instead of the
    operating point, each SPICE node's volts and each inductor's amps (by its element
    name in lower case) as an earlier run left them (`Simulator.tran`'s wait, D-275)."""

    freq: float
    amplitude: float
    stop: float
    max_step: float
    save: tuple[str, ...] = ()
    source_file: str | None = None
    gain: float = 1.0
    pump_ripple: bool = True
    keep_from: float = 0.0
    state: tuple[tuple[str, float], ...] = ()
    coil_amps: tuple[tuple[str, float], ...] = ()


@dataclass(frozen=True)
class Dc:
    """DC sweep of one ideal source (a `vsource` part, by ref), for device curves."""

    source: str
    start: float
    stop: float
    step: float


Analysis = Op | Ac | Tran | Dc


@dataclass(frozen=True)
class Element:
    """One element line as tokens (`("R1", "in", "out", "10000")`) and the part it came
    from (None for the ideal supply's sources)."""

    ref: str | None
    tokens: tuple[str, ...]


@dataclass(frozen=True)
class Sensed:
    """A semiconductor pin with a 0 V sense source (`Ac.sense`): the net it's on, its SPICE
    node, and the source whose current (`<source>#branch`) flows into the pin."""

    pin: str
    net: str
    node: str
    source: str


@dataclass(frozen=True)
class Netlist:
    text: str
    nodes: dict[str, str]  # net name → SPICE node
    devices: dict[str, str] = field(default_factory=dict)  # ref → SPICE device for currents
    elements: tuple[Element, ...] = ()
    sensed: dict[str, tuple["Sensed", ...]] = field(default_factory=dict)  # `Ac.sense`
    # a triode's plate and grid currents at the operating point (`Op` only): "V1A.ia" and
    # "V1A.ig" → the 0 V source in series with the pin, its branch current into the pin
    meters: dict[str, str] = field(default_factory=dict)

    def node(self, net: str) -> str:
        try:
            return self.nodes[net]
        except KeyError:
            raise KeyError(f"No net {net!r} in this netlist.") from None


def spice_number(value: float) -> str:
    return f"{value:.12g}"


def node_names(nets: Iterable[str]) -> dict[str, str]:
    """A unique, ngspice-safe node name for each net, in sorted net order. GND → 0."""
    names: dict[str, str] = {}
    used = {"0"}
    for net in sorted(set(nets)):
        if net == GROUND:
            names[net] = "0"
            continue
        base = re.sub(r"[^a-z0-9_]", "_", net.lower())
        if base == "0" or not base.strip("_"):
            base = f"n{base}"
        name, i = base, 2
        while name in used:
            name, i = f"{base}_{i}", i + 1
        used.add(name)
        names[net] = name
    return names


def element_name(letter: str, ref: str, suffix: str = "") -> str:
    """SPICE element name: `R1` stays `R1`, a pot `VR1` becomes `R_VR1_a`."""
    base = ref if ref[0].upper() == letter else f"{letter}_{ref}"
    return f"{base}_{suffix}" if suffix else base


@dataclass
class _Emitter:
    circuit: Circuit
    nets: Nets
    models: ModelLibrary
    nodes: dict[str, str]
    lines: list[str] = field(default_factory=list)
    used_models: list[Model] = field(default_factory=list)
    extra_cards: list[str] = field(default_factory=list)
    devices: dict[str, str] = field(default_factory=dict)
    elements: list[Element] = field(default_factory=list)
    current: str | None = None  # the part being emitted
    sense: bool = False
    ripple: bool = True  # charge pumps switch (False: their average, `Tran.pump_ripple`)
    sensed: dict[str, tuple[Sensed, ...]] = field(default_factory=dict)
    meter: bool = False  # an `Op`: a triode's plate and grid through 0 V sources (`meters`)
    meters: dict[str, str] = field(default_factory=dict)

    def pin(self, part: Part, pin: str) -> str:
        return self.nodes[self.nets.net_of(part.ref, pin)]

    def rail(self, net: str) -> str:
        return self.nodes[net]

    def connected(self, part: Part, pin: str) -> bool:
        """The pin joins something: another pin or a label."""
        net = self.nets.net_of(part.ref, pin)
        return len(self.nets.members[net]) > 1 or any(lb.net == net for lb in self.circuit.labels)

    def add(self, *items: str) -> None:
        self.lines.append(" ".join(items))
        self.elements.append(Element(self.current, items))

    def model(
        self, part: Diode | Led | Jfet | Bjt | Mosfet | ChipUnit | Triode, kind: str
    ) -> Model:
        model = self.models.get(part.model)
        if model.info.type != kind:
            raise NetlistError(
                f"{part.ref} uses {part.model}, which is a {model.info.type} model, not a "
                f"{kind} model. Pick a {kind} model.",
                part.ref,
            )
        self.used_models.append(model)
        return model

    def device(self, part: Part, letter: str, model: Model, pins: dict[str, str]) -> None:
        """A semiconductor: a primitive (`D`, `J`, `Q`) or an `X` subcircuit instance."""
        if model.info.kind == "subckt":
            try:  # the model's own pins, in its order (unused comp pins left out)
                pins = {role: pins[role] for role in model.info.pins}
            except KeyError as err:
                raise NetlistError(
                    f"Model {model.id} has a pin {err} that {part.ref} lacks.", part.ref
                ) from None
        if self.sense:
            pins = self.sense_pins(part, pins)
        if model.statement is not None and model.statement.type.upper() in ("NMOS", "PMOS"):
            pins = {**pins, "B": pins["S"]}  # a four-pin MOSFET's body on its source (D-441)
        if model.info.kind == "subckt":
            self.add(element_name("X", part.ref), *pins.values(), model.info.spice_name)
            return
        name = element_name(letter, part.ref)
        self.devices[part.ref] = name
        self.add(name, *pins.values(), self.model_name(part, model))

    def sense_pins(self, part: Part, pins: dict[str, str]) -> dict[str, str]:
        """Each pin moved to an inner node behind a 0 V source (`Ac.sense`)."""
        net_of = {node: net for net, node in self.nodes.items()}
        used = set(self.nodes.values())
        inner, found = {}, []
        for pin, node in pins.items():
            # pin names like V+ and V- must stay apart: + → p, - → m
            spelled = re.sub(r"[^A-Za-z0-9]", "_", pin.replace("+", "p").replace("-", "m"))
            safe = f"{part.ref}_{spelled}".lower()
            name, i = f"s_{safe}", 2
            while name in used:
                name, i = f"s_{safe}_{i}", i + 1
            used.add(name)
            source = element_name("V", f"S{part.ref}", spelled)
            self.add(source, node, name, "DC", "0")
            inner[pin] = name
            found.append(Sensed(pin, net_of[node], node, source))
        self.sensed[part.ref] = tuple(found)
        return inner

    def model_name(self, part: Part, model: Model) -> str:
        if isinstance(part, Jfet) and part.measured is not None:
            return self.measured_jfet(part, model)
        if isinstance(part, Bjt) and part.measured is not None:
            return self.measured_bjt(part, model)
        return model.info.spice_name

    def measured_bjt(self, part: Bjt, model: Model) -> str:
        """A copy of the model card with its gain scaled to the measured hFE (D-130, D-153)."""
        card = model.statement
        assert part.measured is not None
        if card is None or model.bjt_spec() is None:
            raise NetlistError(
                f"{part.ref}: a measured gain needs a transistor model card; {model.id} isn't "
                "one. Pick another model or use the model's gain.",
                part.ref,
            )
        try:
            fit = self.models.bjt_fit(model, part.measured.hfe, part.measured.leakage)
        except FitError as err:  # the run's error, on this part (D-345)
            raise NetlistError(str(err), part.ref) from None
        params = {**card.params, "bf": spice_number((model.param("bf") or 100.0) * fit.scale)}
        if (ise := model.param("ise")) is not None:
            params["ise"] = spice_number(ise / fit.scale)
        name = f"{card.name}_{part.ref}"
        self.extra_cards.append(ModelCard(name, card.type, params).text())
        return name

    def measured_jfet(self, part: Jfet, model: Model) -> str:
        """A copy of the model card with VTO and BETA set from measured Idss and Vp."""
        card = model.statement
        assert part.measured is not None
        if card is None or model.jfet_spec() is None:
            raise NetlistError(
                f"{part.ref}: measured Idss/Vp need a level-1 JFET model; {model.id} isn't one. "
                "Pick another model or remove the measured values.",
                part.ref,
            )
        vp, idss = part.measured.vp, part.measured.idss
        if (vp > 0) != (model.polarity == "p"):
            sign = "negative" if model.polarity == "n" else "positive"
            raise NetlistError(
                f"{part.ref}: an {model.id}'s pinch-off voltage is {sign}.", part.ref
            )
        params = {**card.params, "vto": spice_number(vp), "beta": spice_number(idss / vp**2)}
        name = f"{card.name}_{part.ref}"
        self.extra_cards.append(ModelCard(name, card.type, params).text())
        return name


def _resistor(e: _Emitter, p: Resistor) -> None:
    e.add(
        element_name("R", p.ref), e.pin(p, "1"), e.pin(p, "2"), spice_number(parse_value(p.value))
    )


def _capacitor(e: _Emitter, p: Capacitor) -> None:
    e.add(
        element_name("C", p.ref), e.pin(p, "1"), e.pin(p, "2"), spice_number(parse_value(p.value))
    )


def _inductor(e: _Emitter, p: Inductor) -> None:
    """The coil, with its wire's resistance in series where it has one (D-173)."""
    one, two = e.pin(p, "1"), e.pin(p, "2")
    if p.resistance > 0:
        mid = f"{p.ref.lower()}_wire"
        e.add(element_name("R", p.ref, "wire"), one, mid, spice_number(p.resistance))
        one = mid
    e.add(element_name("L", p.ref), one, two, spice_number(parse_value(p.value)))


def _pot(e: _Emitter, p: Pot | Trimmer) -> None:
    low, high = pot_resistances(parse_value(p.value), p.rotation, p.taper)
    e.add(element_name("R", p.ref, "a"), e.pin(p, "1"), e.pin(p, "2"), spice_number(low))
    e.add(element_name("R", p.ref, "b"), e.pin(p, "2"), e.pin(p, "3"), spice_number(high))


def contact_ohms(p: Switch) -> dict[str, float]:
    """The pole's contacts at its position: each one's resistor by name, and its ohms."""
    closed = set(closed_contacts(p))
    return {
        element_name("R", p.ref, throw): SWITCH_ON if (common, throw) in closed else SWITCH_OFF
        for common, throw in switch_contacts(p)
    }


def _switch(e: _Emitter, p: Switch) -> None:
    """A resistor per contact of the pole, open or closed (D-143: one part per pole)."""
    contacts = zip(switch_contacts(p), contact_ohms(p).items(), strict=True)
    for (common, throw), (name, ohms) in contacts:
        e.add(name, e.pin(p, common), e.pin(p, throw), spice_number(ohms))


def _diode(e: _Emitter, p: Diode | Led) -> None:
    model = e.model(p, p.type)
    e.device(p, "D", model, {"A": e.pin(p, "A"), "K": e.pin(p, "K")})


def _jfet(e: _Emitter, p: Jfet) -> None:
    model = e.model(p, "jfet")
    e.device(p, "J", model, {k: e.pin(p, k) for k in ("D", "G", "S")})


def _mosfet(e: _Emitter, p: Mosfet) -> None:
    """ngspice's VDMOS (three pins, the body diode inside, D-175); a four-pin NMOS or PMOS
    card with its body on the source; or a user's subcircuit in its wrapper, its drain
    current read through a 0 V source (D-441)."""
    model = e.model(p, "mosfet")
    pins = {k: e.pin(p, k) for k in ("D", "G", "S")}
    if not e.connected(p, "G"):  # its driver gone: off, not a singular matrix (D-456)
        e.add(element_name("R", f"L{p.ref}", "G"), pins["G"], pins["S"], spice_number(GMIN_LEAK))
    if model.info.kind == "subckt" and e.meter:
        pins["D"] = _meter(e, p, "D", pins["D"], "id")
    e.device(p, "M", model, pins)


def _meter(e: _Emitter, p: Part, pin: str, node: str, key: str) -> str:
    """A 0 V source from `node` to a new inner node for `pin`, whose branch current (into
    the pin) is `meters["<ref>.<key>"]`; returns the inner node. For a current ngspice
    can't read inside a subcircuit."""
    used = set(e.nodes.values())
    inner, i = f"m_{p.ref.lower()}_{pin.lower()}", 2
    while inner in used:
        inner, i = f"m_{p.ref.lower()}_{pin.lower()}_{i}", i + 1
    source = element_name("V", f"M{p.ref}", pin)
    e.add(source, node, inner, "DC", "0")
    e.meters[f"{p.ref}.{key}"] = source
    return inner


def _bjt(e: _Emitter, p: Bjt) -> None:
    """A transistor: ngspice's Q on its card, or a user's subcircuit in its wrapper (D-501),
    its collector and base currents read through 0 V sources at the operating point, as
    a MOSFET subcircuit's drain is (`Q1.ic`, `Q1.ib`: what the tester and the rules read)."""
    model = e.model(p, "bjt")
    pins = {k: e.pin(p, k) for k in ("C", "B", "E")}
    if model.info.kind == "subckt":
        if p.measured is not None:
            raise NetlistError(
                f"{p.ref}: a measured gain needs a transistor model card; {model.id} is a "
                "subcircuit. Pick another model or use the model's gain.",
                p.ref,
            )
        if e.meter:
            pins["C"] = _meter(e, p, "C", pins["C"], "ic")
            pins["B"] = _meter(e, p, "B", pins["B"], "ib")
    e.device(p, "Q", model, pins)
    if p.measured is not None and p.measured.leakage is not None:
        icbo = e.models.bjt_fit(model, p.measured.hfe, p.measured.leakage).icbo
        if icbo != 0:
            _leak(e, p, model, pins, icbo)


def _leak(e: _Emitter, p: Bjt, model: Model, pins: dict[str, str], icbo: float) -> None:
    """A measured leakage (D-130): a hidden current from collector to base, Icbo, which
    the transistor's gain turns into its leakage with the base open. It makes up the
    difference from the model's own, so the Geofex tester reads yours (`BjtFit`); a part
    leaking less than its model takes some of the model's away. No single model parameter
    is leakage alone (IS, ISC and BR all shape the junctions too)."""
    c, b = pins["C"], pins["B"]
    ends = (b, c) if model.polarity == "p" else (c, b)  # inside: N side to P side
    e.add(element_name("I", p.ref, "leak"), *ends, "DC", spice_number(icbo))


def _chip_unit(e: _Emitter, p: ChipUnit) -> None:
    """An op-amp, inverter or OTA (D-180): its model's subcircuit on its own pins, run from
    the chip's supply (a single's own V+ and V-, else its power unit's, D-179)."""
    model = e.model(p, p.type)
    pins = {k: e.pin(p, k) for k in pin_offsets(p) if k not in POWER_PINS}
    pos, neg = supply_nets(e.circuit, e.nets, p)
    pins |= {"V+": e.rail(pos), "V-": e.rail(neg)}
    e.device(p, "X", model, pins)


def _triode(e: _Emitter, p: Triode) -> None:
    """One triode of a tube (D-427): its model's subcircuit on plate, grid and cathode."""
    model = e.model(p, "triode")
    pins = {k: e.pin(p, k) for k in ("P", "G", "K")}
    for pin in ("P", "G"):  # the conductance ngspice gives a junction (gmin), which a model
        # of current sources lacks: an open plate (a parked spare) solves, no singular matrix
        if pins[pin] != pins["K"]:
            leak = element_name("R", f"L{p.ref}", pin)
            e.add(leak, pins[pin], pins["K"], spice_number(GMIN_LEAK))
    if e.meter:  # its plate and grid currents, which ngspice can't read inside the card
        for pin, key in (("P", "ia"), ("G", "ig")):
            pins[pin] = _meter(e, p, pin, pins[pin], key)
    e.device(p, "X", model, pins)


def heater_ohms(model: Model) -> float:
    """Each half of a tube's heater as a resistor (D-427): the sheet's heater voltage over
    its current with the halves in parallel (6.3 V, 0.3 A: 42 ohm a half), so 12.6 V across
    F1 and F2 or 6.3 V from F1 and F2 joined to CT draws the sheet's current. A heater with
    no centre tap (`Model.heater_tap`, D-482) is one filament: its voltage over its current.
    A hot filament's resistance; a cold one's is lower, which only matters at switch-on."""
    ratings = model.info.ratings
    if not model.heater_tap:
        return ratings["heater_v"] / ratings["heater_i"]
    return ratings["heater_v"] / (ratings["heater_i"] / 2)


def _heater(e: _Emitter, p: Heater) -> None:
    """A tube's heater (D-427): F1 to CT and CT to F2, each `heater_ohms`; without a centre
    tap (D-482) one filament F1 to F2, the CT pin (its screen) held to F2 by a leak so a
    screen wired to nothing else still has a voltage."""
    model = e.models.get(p.model)
    ohms = spice_number(heater_ohms(model))
    if not model.heater_tap:
        e.add(element_name("R", p.ref, "1"), e.pin(p, "F1"), e.pin(p, "F2"), ohms)
        e.add(element_name("R", p.ref, "S"), e.pin(p, "CT"), e.pin(p, "F2"),
              spice_number(GMIN_LEAK))  # fmt: skip
        return
    e.add(element_name("R", p.ref, "1"), e.pin(p, "F1"), e.pin(p, "CT"), ohms)
    e.add(element_name("R", p.ref, "2"), e.pin(p, "CT"), e.pin(p, "F2"), ohms)


def _vsource(e: _Emitter, p: VSource) -> None:
    value = spice_number(parse_value(p.value))
    e.add(element_name("V", p.ref), e.pin(p, "+"), e.pin(p, "-"), "DC", value)


def _battery(e: _Emitter, p: Battery) -> None:
    """The battery (D-143): its voltage, behind its internal resistance if it has one.
    Left out when a DC plug cuts it off through the jack's battery lug; wired anywhere
    else it stays beside the adapter (D-185), which needs that resistance: two ideal
    supplies on one net have no solution."""
    if battery_of(e.circuit, e.nets) is not p:
        return
    plus = e.pin(p, "+")
    if on_battery(e.circuit) is None and p.resistance is None:
        net = e.nets.net_of(p.ref, "+")
        if net in live_rails(e.circuit):
            raise NetlistError(
                f"{p.ref}'s + is on {net}, so with the DC plug in the battery and the adapter "
                f"both hold {net}, which can't be simulated. Wire {p.ref}'s + to the DC jack's "
                "battery lug (bat) so the plug cuts it off, or give the battery an internal "
                "resistance.",
                p.ref,
            )
    if p.resistance is not None:
        inner = f"{p.ref.lower()}_cell"
        e.add(element_name("R", p.ref), inner, plus, spice_number(parse_value(p.resistance)))
        plus = inner
    # a cable out cutting the battery off (D-354): no supply at all, so DC reads 0 V
    volts = 0.0 if battery_cut_off(e.circuit) else parse_value(p.volts)
    e.add(element_name("V", p.ref), plus, e.pin(p, "-"), "DC", spice_number(volts))


def _dcjack(e: _Emitter, p: DcJack) -> None:
    """The DC jack's battery lug (D-143): on the sleeve with no plug in, open with one.
    The sleeve and centre are only where the Power menu's supply comes in."""
    if e.connected(p, "sw"):
        joined = SWITCH_OFF if p.plugged else SWITCH_ON
        e.add(element_name("R", p.ref, "sw"), e.pin(p, "sw"), e.pin(p, "+"), spice_number(joined))


def _jack(e: _Emitter, p: Jack) -> None:
    """A TRS jack's ring (D-185): a TS plug's long sleeve joins it to S; with a TRS
    plug (its ring its own, D-355) or none it's open. The rest of a jack is drawing only
    (D-174)."""
    if p.trs and e.connected(p, "R") and e.connected(p, "S"):
        joined = SWITCH_ON if p.plug == "ts" else SWITCH_OFF
        e.add(element_name("R", p.ref, "ring"), e.pin(p, "R"), e.pin(p, "S"), spice_number(joined))


def _amp(e: _Emitter, p: AmpInput) -> None:
    e.add(element_name("R", p.ref), e.pin(p, "in"), "0", spice_number(parse_value(p.value)))


def pump_frequency(part: ChargePump, models: ModelLibrary, boost: bool) -> float:
    """How often the pump moves charge (Hz): its chip's pump frequency, boosted when
    `boost` (pin 1 on V+, `PumpWiring.boost`) and the chip has a boost pin. NetlistError
    for a chip that isn't a charge pump."""
    model = models.get(part.model)
    if model.info.type != "chargepump":
        raise NetlistError(
            f"{part.ref} uses {part.model}, which is a {model.info.type} model, not a charge "
            "pump. Pick a charge-pump chip.",
            part.ref,
        )
    params = model.info.params
    return params["f_pump_boost"] if boost and "f_pump_boost" in params else params["f_pump"]


def pump_resistance(
    part: ChargePump, cap: Capacitor, models: ModelLibrary, boost: bool = False
) -> float:
    """The pump's output resistance with the cap drawn (D-226): the sheet's, measured with
    its own cap (`c_pump`), less that cap's share 1/(f·C) plus the drawn cap's, at the
    pump frequency in use."""
    params = models.get(part.model).info.params
    freq, sheet = pump_frequency(part, models, boost), params["r_out"]
    drawn = parse_value(cap.value)
    if drawn <= 0:
        raise NetlistError(
            f"{cap.ref} has no value, so {part.ref} can't pump. Give it one.", cap.ref
        )
    return sheet - 1 / (freq * params["c_pump"]) + 1 / (freq * drawn)


def _chargepump(e: _Emitter, p: ChargePump) -> None:
    """The averaged pump (D-093), fed by its drawn parts (D-226): an ideal doubler (2 x in,
    into the diodes' junction through a copy of D1) or inverter (-in, on VOUT), less the
    chip's own drop, behind its output resistance with the drawn cap (`pump_resistance`),
    delivering its charge in half-cycle pulses at the pump frequency. At time 0 (and so in
    .op and .ac) the pulses sit at their average, so DC and small-signal results are the
    pump's steady state. The input draws the output current times the ratio, plus the
    chip's quiescent current. CAP+ and CAP- sit at their averages, half V+ and half VOUT,
    as a meter reads them (Aion's Klon: 5.02 and -4.66 V); a wired pin 1, 6 or 7 is held
    to ground by a leak (D-437)."""
    wiring = pump_wiring(e.circuit, e.nets, p)
    if wiring.problems:
        raise NetlistError(wiring.problems[0], p.ref)
    params = e.models.get(p.model).info.params
    drop = params.get("v_drop", 0.0)
    boosted = wiring.boost and "f_pump_boost" in params
    i_q = params.get("i_q_boost", params["i_q"]) if boosted else params["i_q"]
    pins = {k: e.pin(p, k) for k in ("in", "gnd", "cap+", "cap-", "out")}
    if wiring.doubler:
        pins["junction"] = e.rail(wiring.doubler.junction)
    if e.sense:
        pins = e.sense_pins(p, pins)
    vin, gnd = pins["in"], pins["gnd"]
    # its charge in half-cycle pulses; without ripple, their average (the pulses at t = 0)
    freq = spice_number(2 * math.pi * pump_frequency(p, e.models, wiring.boost))
    gate = f"(1+tanh({PUMP_EDGE}*sin({freq}*time)))" if e.ripple else "1"
    draws: list[str] = []
    if wiring.doubler:
        node = f"{p.ref.lower()}_pump_sw"
        r_out = spice_number(pump_resistance(p, wiring.doubler.cap, e.models, wiring.boost))
        charge = f"{gate}*(2*v({vin},{gnd})-{spice_number(drop)}-v({node},{gnd}))/{r_out}"
        e.add(element_name("B", p.ref, "dbl"), gnd, node, f"I={{{charge}}}")
        draws.append(f"2*{charge}")
        _doubler_diode(e, p, wiring.doubler.low, node, pins["junction"], gnd)
    if wiring.negative and wiring.flying:
        out = pins["out"]
        r_out = spice_number(pump_resistance(p, wiring.flying, e.models, wiring.boost))
        charge = f"{gate}*(-v({vin},{gnd})+{spice_number(drop)}-v({out},{gnd}))/{r_out}"
        e.add(element_name("B", p.ref, "out"), gnd, out, f"I={{{charge}}}")
        draws.append(f"-1*{charge}")
    e.add(element_name("B", p.ref, "in"), vin, gnd, f"I={{{'+'.join(draws)}+{spice_number(i_q)}}}")
    # CAP+ and CAP- at their averages, as a meter reads them: half V+, half VOUT
    for name, pin, ends in (("cp", "cap+", (vin, gnd)), ("cm", "cap-", (gnd, pins["out"]))):
        for i, end in enumerate(ends, 1):
            leak = spice_number(2 * PUMP_LEAK)
            e.add(element_name("R", p.ref, f"{name}{i}"), pins[pin], end, leak)
    # pins 1, 6 and 7 (boost or FB, LV or VREF, OSC) aren't modelled: one wired to no more
    # than a cap (the Archibald's 100n on the LT1054's FB) would float, so a leak holds it
    for pin in ("1", "6", "7"):
        if e.connected(p, pin) and (node := e.pin(p, pin)) not in (vin, gnd):
            e.add(element_name("R", p.ref, f"p{pin}"), node, gnd, spice_number(PUMP_LEAK))


def _doubler_diode(e: _Emitter, p: ChargePump, low: Diode, node: str, junction: str,
                   gnd: str) -> None:  # fmt: skip
    """The pump's charge reaches the junction through a copy of D1, the diode it flows
    through in a real doubler (drawn D1, from V+, then sits reverse-biased)."""
    diode = e.models.get(low.model)
    if diode.info.type != "diode":
        raise NetlistError(
            f"{low.ref} uses {low.model}, which isn't a diode model. Pick a diode.", low.ref
        )
    if diode.info.kind == "subckt":
        raise NetlistError(
            f"{low.ref} is a zener ({low.model}), but {p.ref}'s doubler needs a plain diode "
            "there, such as the 1N5817.",
            low.ref,
        )
    e.used_models.append(diode)
    e.add(element_name("R", p.ref, "leak"), node, gnd, spice_number(PUMP_LEAK))
    e.add(element_name("D", p.ref, "1"), node, junction, diode.info.spice_name)


REG_SMOOTH = 0.1  # volts: how gently the regulator's output bends into dropout and to 0 V
REG_BIAS_FULL = 1.0  # volts in to gnd from which the regulator's bias current is whole (D-474)


def _soft_min(a: str, b: str) -> str:
    """min(a, b) with its corner rounded over REG_SMOOTH volts, smooth for Newton and never
    overflowing: min less a softplus of the gap."""
    w = spice_number(REG_SMOOTH)
    return f"(min({a},{b})-{w}*ln(1+exp(-abs(({a})-({b}))/{w})))"


def _regulator(e: _Emitter, p: Regulator) -> None:
    """A fixed linear regulator (D-227), from its sheet's figures: `v_out` (at `v_in_ref`
    in, moving `line` volts per input volt), never above the input less `v_dropout`, nor
    below 0 V; behind `r_out` (its load regulation). The input draws the output current
    plus `i_bias`. Ripple on the input passes at `line` (the sheet's ripple rejection, about
    the same), at every frequency."""
    model = e.models.get(p.model)
    if model.info.type != "regulator":
        raise NetlistError(
            f"{p.ref} uses {p.model}, which is a {model.info.type} model, not a regulator. "
            "Pick a regulator.",
            p.ref,
        )
    k = model.info.params
    pins = {name: e.pin(p, name) for name in ("in", "gnd", "out")}
    if e.sense:
        pins = e.sense_pins(p, pins)
    elif e.meter:  # its output current, `"U1.io"` (into the pin: minus what it gives), D-472
        pins["out"] = _meter(e, p, "out", pins["out"], "io")
    vin, gnd, out = pins["in"], pins["gnd"], pins["out"]
    inner = f"{p.ref.lower()}_reg"
    vi = f"v({vin},{gnd})"
    held = (
        f"{spice_number(k['v_out'])}+{spice_number(k['line'])}*({vi}-{spice_number(k['v_in_ref'])})"
    )
    headroom = f"{vi}-{spice_number(k['v_dropout'])}"
    w = spice_number(REG_SMOOTH)
    m = _soft_min(held, headroom)
    floor = f"(max({m},0)+{w}*ln(1+exp(-abs({m})/{w})))"
    r_out = spice_number(k["r_out"])
    e.add(element_name("B", p.ref, "v"), inner, gnd, f"V={{{floor}}}")
    e.add(element_name("R", p.ref, "out"), inner, out, r_out)
    # its bias current flows only while the chip has a supply across in and gnd: none at
    # 0 V, all of it from 1 V (in use there's always its dropout or more), a smoothstep
    # between, so a gnd on nothing isn't pushed to i_bias × the leak below (tens of kV)
    # (D-474); exactly zero, as any curve that only tends to it leaves the pin volts out
    x = f"min(max({vi}/{spice_number(REG_BIAS_FULL)},0),1)"
    on = f"({x}*{x}*(3-2*{x}))"
    draw = f"(v({inner},{gnd})-v({out},{gnd}))/{r_out}+{spice_number(k['i_bias'])}*{on}"
    e.add(element_name("B", p.ref, "in"), vin, gnd, f"I={{{draw}}}")
    # a leak from gnd to out: in dropout the output no longer depends on gnd, so a gnd
    # (an LM317's ADJ) with nothing else on it would leave the matrix singular (D-437)
    e.add(element_name("R", p.ref, "lk"), gnd, out, spice_number(PUMP_LEAK))


BOOST_GAIN = 400.0  # per volt at FB: how sharply the averaged boost holds its threshold
MODULE_GAIN = 20.0  # per volt at HVOUT: the module's own hold on its set voltage


def boost_limits(
    p: Mc34063, wiring: BoostWiring, models: ModelLibrary
) -> tuple[float, float, float]:
    """The averaged boost's per-cycle figures from its drawn parts (D-444): the on and off
    times (s, from the timing cap) and its peak-current limit (A: 0.3 V over the sense
    resistor, or the switch's own with none). NetlistError when a part has no value."""
    k = models.get(p.model).info.params
    assert wiring.timing is not None and wiring.inductor is not None
    ct = parse_value(wiring.timing.value)
    if ct <= 0 or parse_value(wiring.inductor.value) <= 0:
        bad = wiring.timing if ct <= 0 else wiring.inductor
        raise NetlistError(f"{bad.ref} has no value, so {p.ref} can't run. Give it one.", bad.ref)
    sense = parse_value(wiring.sense.value) if wiring.sense else 0.0
    limit = min(k["v_ipk"] / sense, k["i_sw"]) if sense > 0 else k["i_sw"]
    return k["v_osc"] * ct / k["i_chg"], k["v_osc"] * ct / k["i_dischg"], limit


def boost_peak(p: Mc34063, wiring: BoostWiring, models: ModelLibrary, vin: float) -> float:
    """The inductor's peak current each cycle (A, D-444): the lower of the peak-current
    limit and vin·ton/L (it starts each cycle from nothing: discontinuous). What its rated
    current is held to (D-448)."""
    ton, _, limit = boost_limits(p, wiring, models)
    assert wiring.inductor is not None
    return min(limit, max(vin, 1e-3) * ton / parse_value(wiring.inductor.value))


def boost_power(p: Mc34063, wiring: BoostWiring, models: ModelLibrary, vin: float) -> float:
    """The most the averaged boost delivers (W) from `vin` (D-444): each cycle the inductor
    takes Ipk = the lower of the peak limit and vin·ton/L and gives L·Ipk²/2 (it runs
    discontinuous), times the efficiency, at f = 1 / (L·Ipk/vin + toff)."""
    _, toff, _ = boost_limits(p, wiring, models)
    assert wiring.inductor is not None
    induct = parse_value(wiring.inductor.value)
    eta = models.get(p.model).info.params["eta"]
    if vin <= 0:
        return 0.0
    ipk = boost_peak(p, wiring, models, vin)
    return eta * induct * ipk**2 / 2 / (induct * ipk / vin + toff)


def boost_currents(
    p: Mc34063, wiring: BoostWiring, models: ModelLibrary, vin: float, vout: float, vfb: float
) -> tuple[float, float]:
    """What the averaged boost delivers and draws (A) at these volts (its input, output and
    pin 5, from GND), as `_boost` writes it for ngspice: the output current, and the input's
    (pin 7's side) plus the chip's own on VCC."""
    k = models.get(p.model).info.params
    ipk = boost_peak(p, wiring, models, vin)
    most = min(boost_power(p, wiring, models, vin) / max(vout, 1.0), ipk / 2)
    out = most * 0.5 * (1 + math.tanh(BOOST_GAIN * (k["v_ref"] - vfb)))
    return out, vout * out / (k["eta"] * max(vin, 1e-3)) + k["i_q"]


def _boost(e: _Emitter, p: Mc34063) -> None:
    """The averaged boost (D-444), fed by its drawn parts (`circuit.boost`): a current into
    the diode's cathode through a copy of the drawn diode, the most the inductor carries per
    cycle (`boost_power` over the output's volts, at most half the peak current) while pin
    5 sits below the chip's
    threshold, falling to nothing just above it. The input (pin 7's side) draws the output's
    power over the efficiency; VCC the chip's own current. The switch never switches: a
    drawn MOSFET stays off, its gate pulled down as drawn. Pins the model doesn't use are
    held to GND by a leak, as a pump's (D-437)."""
    model = e.models.get(p.model)
    if model.info.type != "mc34063":
        raise NetlistError(
            f"{p.ref} uses {p.model}, which is a {model.info.type} model, not a boost "
            "converter. Pick a boost chip.",
            p.ref,
        )
    wiring = boost_wiring(e.circuit, e.nets, p)
    if wiring.problems:
        raise NetlistError(wiring.problems[0], p.ref)
    assert wiring.diode is not None and wiring.inductor is not None
    k = model.info.params
    ton, toff, limit = boost_limits(p, wiring, e.models)
    induct = parse_value(wiring.inductor.value)
    pins = {name: e.pin(p, name) for name in BOOST_PINS}
    pins["supply"], pins["out"] = e.rail(wiring.supply), e.rail(wiring.out)
    if e.sense:
        pins = e.sense_pins(p, pins)
    gnd, supply, out = pins["gnd"], pins["supply"], pins["out"]
    vin = f"max(v({supply},{gnd}),1e-3)"
    ipk = f"min({spice_number(limit)},{vin}*{spice_number(ton / induct)})"
    power = (
        f"{spice_number(k['eta'] * induct / 2)}*({ipk})^2"
        f"/({spice_number(induct)}*({ipk})/{vin}+{spice_number(toff)})"
    )
    vref, fb = spice_number(k["v_ref"]), pins["fb"]
    # never more than Ipk/2 on average (each cycle's current falls from Ipk to nothing): it
    # bounds the current while the output is low, as at start-up
    most = f"min(({power})/max(v({out},{gnd}),1),({ipk})/2)"
    drive = f"{most}*0.5*(1+tanh({spice_number(BOOST_GAIN)}*({vref}-v({fb},{gnd}))))"
    node = f"{p.ref.lower()}_bst"
    e.add(element_name("B", p.ref, "out"), gnd, node, f"I={{{drive}}}")
    e.add(element_name("R", p.ref, "leak"), node, gnd, spice_number(PUMP_LEAK))
    _rectifier_copy(e, p, wiring.diode, node, out)
    draw = f"v({out},{gnd})*({drive})/({spice_number(k['eta'])}*{vin})"
    e.add(element_name("B", p.ref, "in"), supply, gnd, f"I={{{draw}}}")
    e.add(element_name("B", p.ref, "q"), pins["vcc"], gnd, f"I={{{spice_number(k['i_q'])}}}")
    for name in ("swc", "swe", "ct", "fb", "drc"):  # unmodelled, or only sensed: held
        if e.connected(p, name) and (net := pins[name]) != gnd:
            e.add(element_name("R", p.ref, f"p{name}"), net, gnd, spice_number(PUMP_LEAK))


@dataclass(frozen=True)
class TimerParts:
    """A 555 boost's figures from its drawn parts (D-455): the timing resistors `ra`, `rb`
    (ohms) and cap `c` (F), the inductor (H), the loop's resistance (the coil's and the
    switch's on-resistance, ohms) and the drain node's capacitance (F: the snubber's caps
    and the switch's own share), each charged and dumped every cycle."""

    ra: float
    rb: float
    c: float
    induct: float
    r_loop: float
    c_node: float


def timer_parts(p: Timer, wiring: TimerWiring, models: ModelLibrary) -> TimerParts:
    """`TimerParts` from `wiring` (drawn whole)."""
    k = models.get(p.model).info.params
    assert wiring.ra and wiring.rb and wiring.timing and wiring.inductor and wiring.switch
    named = (wiring.ra, wiring.rb, wiring.timing, wiring.inductor)
    ra, rb, c, induct = (parse_value(x.value) for x in named)
    fet = models.get(wiring.switch.model)
    r_fet = (fet.param("rd") or 0.0) + (fet.param("rs") or 0.0)
    c_node = sum(parse_value(x.value) for x in wiring.snubber) + k["c_fet"]
    return TimerParts(ra, rb, c, induct, max(wiring.inductor.resistance + r_fet, 1e-3), c_node)


def timer_on_time(parts: TimerParts, vcc: float, vcont: float) -> float:
    """How long the output stays high each cycle (s, D-455): the cap charges through RA and
    RB from CONT/2 to CONT (TI SLFS022K 6.3.2, with CONT where the drawn parts hold it)."""
    vc = min(max(vcont, 0.01), vcc - 0.05)
    return (parts.ra + parts.rb) * parts.c * math.log((vcc - vc / 2) / (vcc - vc))


def timer_peak(parts: TimerParts, vin: float, ton: float) -> float:
    """The inductor's peak current (A) after `ton` from `vin` through the loop's
    resistance: it starts each cycle from nothing (discontinuous)."""
    return max(vin, 1e-3) / parts.r_loop * (1 - math.exp(-parts.r_loop * ton / parts.induct))


def timer_most_peak(p: Timer, wiring: TimerWiring, models: ModelLibrary, vin: float,
                    vcc: float) -> float:  # fmt: skip
    """The highest peak the inductor sees (A): CONT can't rise past the chip's own divider
    (2/3 VCC), so the on time stops there. What its rated current is held to (D-448)."""
    parts = timer_parts(p, wiring, models)
    return timer_peak(parts, vin, timer_on_time(parts, vcc, vcc * 2 / 3))


def timer_currents(
    p: Timer, wiring: TimerWiring, models: ModelLibrary, vin: float, vcc: float,
    vcont: float, vout: float,
) -> tuple[float, float, float]:  # fmt: skip
    """What the averaged 555 boost delivers and draws (A) at these volts, as `_timer`
    writes it for ngspice: the output current, the input's (the inductor's supply) and the
    switching frequency (Hz). Each cycle the coil takes L·Ipk²/2, and while it empties into
    the output the supply gives more: Vout/(Vout − Vin) times as much; the drain node's
    charge, C·Vout², is lost each cycle; the efficiency takes the rest. The input's current
    is that power over Vin."""
    k = models.get(p.model).info.params
    parts = timer_parts(p, wiring, models)
    ton = timer_on_time(parts, vcc, vcont)
    freq = 1 / (ton + parts.rb * parts.c * math.log(2) + k["t_dis"])
    ipk = timer_peak(parts, vin, ton)
    taken = parts.induct / 2 * ipk**2 * freq * max(vout, vin + 1) / max(vout - vin, 1)
    lost = min(parts.c_node * vout**2 * freq, k["eta"] * taken)
    out = min((k["eta"] * taken - lost) / max(vout, 1), ipk / 2)
    return out, (vout * out + lost) / (k["eta"] * max(vin, 1e-3)), freq


def timer_quiescent(p: Timer, models: ModelLibrary, vcc: float) -> float:
    """The chip's own supply current (A) at `vcc`: its sheet's 5 V and 15 V figures (output
    high and low averaged) joined by a line."""
    k = models.get(p.model).info.params
    return max(k["i_q_5"] + (k["i_q_15"] - k["i_q_5"]) * (vcc - 5) / 10, 0.0)


def _timer(e: _Emitter, p: Timer) -> None:
    """The averaged 555 boost (D-455), fed by its drawn parts (`circuit.timer`): the chip's
    5k-5k-5k divider on CONT is drawn into the netlist, so the drawn transistor that pulls
    CONT down holds the output, as on the board; a current into the output through a copy
    of the drawn diode, what `timer_currents` gives for CONT's and the input's volts. The
    input (the inductor's supply) draws it over the efficiency, VCC the chip's own current.
    The switch never switches: a drawn MOSFET stays off, its gate held down. Pins the model
    doesn't use are held to GND by a leak, as a pump's (D-437)."""
    model = e.models.get(p.model)
    if model.info.type != "timer":
        raise NetlistError(
            f"{p.ref} uses {p.model}, which is a {model.info.type} model, not a 555 timer. "
            "Pick a timer.",
            p.ref,
        )
    wiring = timer_wiring(e.circuit, e.nets, p)
    if wiring.problems:
        raise NetlistError(wiring.problems[0], p.ref)
    assert wiring.diode is not None
    k = model.info.params
    parts = timer_parts(p, wiring, e.models)
    pins = {name: e.pin(p, name) for name in TIMER_PINS}
    pins["supply"], pins["hv"] = e.rail(wiring.supply), e.rail(wiring.out)
    if e.sense:
        pins = e.sense_pins(p, pins)
    gnd, vcc_pin, cont = pins["gnd"], pins["vcc"], pins["cont"]
    low = f"{p.ref.lower()}_lo"
    r_div = spice_number(k["r_div"])
    e.add(element_name("R", p.ref, "d1"), vcc_pin, cont, r_div)
    e.add(element_name("R", p.ref, "d2"), cont, low, r_div)
    e.add(element_name("R", p.ref, "d3"), low, gnd, r_div)
    n = spice_number
    # helper nodes, each a B source's voltage: the on time in µs, the coil's peak in A, the
    # frequency in kHz (scaled so ngspice's voltage tolerance stays far under them)
    us, ipk, khz = (f"{p.ref.lower()}_{name}" for name in ("ton", "ipk", "khz"))
    vcc = f"max(v({vcc_pin},{gnd}),0.1)"
    vc = f"max(min(v({cont},{gnd}),{vcc}-0.05),0.01)"
    on = f"{n((parts.ra + parts.rb) * parts.c * 1e6)}*ln(({vcc}-{vc}/2)/({vcc}-{vc}))"
    e.add(element_name("B", p.ref, "ton"), us, gnd, f"V={{{on}}}")
    vin, vout = f"max(v({pins['supply']},{gnd}),1e-3)", f"v({pins['hv']},{gnd})"
    peak = (
        f"{vin}/{n(parts.r_loop)}*(1-exp(-{n(parts.r_loop / parts.induct * 1e-6)}*v({us},{gnd})))"
    )
    e.add(element_name("B", p.ref, "ipk"), ipk, gnd, f"V={{{peak}}}")
    off_us = n((parts.rb * parts.c * math.log(2) + k["t_dis"]) * 1e6)
    e.add(element_name("B", p.ref, "khz"), khz, gnd, f"V={{1e3/(v({us},{gnd})+{off_us})}}")
    taken = (f"({n(parts.induct / 2 * 1e3)}*v({ipk},{gnd})^2*v({khz},{gnd})"
             f"*max({vout},{vin}+1)/max({vout}-{vin},1))")  # fmt: skip
    eta = n(k["eta"])
    lost = f"min({n(parts.c_node * 1e3)}*{vout}^2*v({khz},{gnd}),{eta}*{taken})"
    drive = f"min(({eta}*{taken}-{lost})/max({vout},1),v({ipk},{gnd})/2)"
    node = f"{p.ref.lower()}_bst"
    e.add(element_name("B", p.ref, "out"), gnd, node, f"I={{{drive}}}")
    e.add(element_name("R", p.ref, "leak"), node, gnd, spice_number(PUMP_LEAK))
    _rectifier_copy(e, p, wiring.diode, node, pins["hv"])
    draw = f"({vout}*{drive}+{lost})/({eta}*{vin})"
    e.add(element_name("B", p.ref, "in"), pins["supply"], gnd, f"I={{{draw}}}")
    i5, i15 = n(k["i_q_5"]), n(k["i_q_15"])
    quiet = f"max({i5}+({i15}-{i5})*(v({vcc_pin},{gnd})-5)/10,0)"
    e.add(element_name("B", p.ref, "q"), vcc_pin, gnd, f"I={{{quiet}}}")
    for name in ("trig", "out", "thres", "disch"):  # unmodelled: held
        if e.connected(p, name) and (net := pins[name]) != gnd:
            e.add(element_name("R", p.ref, f"p{name}"), net, gnd, spice_number(PUMP_LEAK))


def _rectifier_copy(e: _Emitter, p: Mc34063 | Timer, diode: Diode, node: str, out: str) -> None:
    """A boost's current reaches its output through a copy of its drawn diode, as a
    doubler's through a copy of D1 (D-226): the drawn one then sits reverse-biased."""
    model = e.models.get(diode.model)
    if model.info.type != "diode" or model.info.kind == "subckt":
        raise NetlistError(
            f"{diode.ref} ({diode.model}) can't be {p.ref}'s rectifier: pick a plain fast "
            "diode rated for the output's voltage, such as the BYV26.",
            diode.ref,
        )
    e.used_models.append(model)
    e.add(element_name("D", p.ref, "1"), node, out, model.info.spice_name)


def module_power(p: HvModule, models: ModelLibrary, vin: float) -> float:
    """The most a high-voltage module gives (W) from `vin` (D-444): its sheet's typical
    output power at 3.7, 5 and 12 V, joined by straight lines, held past 12 V, none below
    its least input."""
    k = models.get(p.model).info.params
    points = [(k["vin_min"], k["p_37"]), (5.0, k["p_5"]), (12.0, k["p_12"])]
    if vin < points[0][0]:
        return 0.0
    for (v0, p0), (v1, p1) in itertools.pairwise(points):
        if vin <= v1:
            return p0 + (p1 - p0) * (vin - v0) / (v1 - v0)
    return points[-1][1]


def _module_power_expr(p: HvModule, models: ModelLibrary, vin: str) -> str:
    """`module_power` as an ngspice expression of `vin` (a node voltage)."""
    k = models.get(p.model).info.params
    lo, p37, p5, p12 = (spice_number(k[n]) for n in ("vin_min", "p_37", "p_5", "p_12"))
    first = f"({p37}+({p5}-{p37})*({vin}-{lo})/(5-{lo}))"
    second = f"({p5}+({p12}-{p5})*({vin}-5)/7)"
    ramp = f"({vin}<5?{first}:({vin}<12?{second}:{p12}))"
    return f"({vin}<{lo}?0:{ramp})"


def module_currents(p: HvModule, models: ModelLibrary, vin: float, vout: float,
                    on: bool) -> tuple[float, float]:  # fmt: skip
    """What a high-voltage module delivers and draws (A) at these volts, as `_hvmodule`
    writes it for ngspice; nothing while SHDN isn't tied to VIN (`on`)."""
    k = models.get(p.model).info.params
    if not on:
        return 0.0, 0.0
    most = module_power(p, models, max(vin, 1e-3)) / max(vout, k["v_min"])
    out = most * 0.5 * (1 + math.tanh(MODULE_GAIN * (parse_value(p.volts) - vout)))
    return out, vout * out / (k["eta"] * max(vin, 1e-3))


def _hvmodule(e: _Emitter, p: HvModule) -> None:
    """A ready-made high-voltage module (D-444): a current into HVOUT holding it at its set
    voltage, up to its sheet's power at this input (`module_power`) over the volts, while
    SHDN is tied to VIN; the input draws the output's power over the efficiency."""
    model = e.models.get(p.model)
    if model.info.type != "hvmodule":
        raise NetlistError(
            f"{p.ref} uses {p.model}, which is a {model.info.type} model, not a high-voltage "
            "module. Pick a module.",
            p.ref,
        )
    k = model.info.params
    volts = parse_value(p.volts)
    if not k["v_min"] <= volts <= k["v_max"]:
        raise NetlistError(
            f"{p.ref} is set to {format_quantity(volts, 'V')}: the {p.model} sets "
            f"{k['v_min']:g} to {k['v_max']:g} V. Set it in that range.",
            p.ref,
        )
    pins = {name: e.pin(p, name) for name in ("vin", "gnd", "out", "shdn")}
    if e.sense:
        pins = e.sense_pins(p, pins)
    vin_net, gnd, out = pins["vin"], pins["gnd"], pins["out"]
    on = e.nets.net_of(p.ref, "shdn") == e.nets.net_of(p.ref, "vin")
    vin = f"max(v({vin_net},{gnd}),1e-3)"
    power = _module_power_expr(p, e.models, vin) if on else "0"
    # its power over the output's volts, but never as if they were below its lowest
    # setting: about the sheet's most current (100 mA), and bounded while the output is low
    most = f"({power})/max(v({out},{gnd}),{spice_number(k['v_min'])})"
    drive = (
        f"{most}*0.5*(1+tanh({spice_number(MODULE_GAIN)}*({spice_number(volts)}-v({out},{gnd}))))"
    )
    e.add(element_name("B", p.ref, "out"), gnd, out, f"I={{{drive}}}")
    e.add(element_name("R", p.ref, "leak"), out, gnd, spice_number(PUMP_LEAK))
    draw = f"v({out},{gnd})*({drive})/({spice_number(k['eta'])}*{vin})"
    e.add(element_name("B", p.ref, "in"), vin_net, gnd, f"I={{{draw}}}")
    if e.connected(p, "shdn") and pins["shdn"] not in (vin_net, gnd):
        e.add(element_name("R", p.ref, "shdn"), pins["shdn"], gnd, spice_number(PUMP_LEAK))


def _emit(e: _Emitter, part: Part, analysis: Analysis) -> None:
    e.current = part.ref
    match part:
        case Resistor():
            _resistor(e, part)
        case Capacitor():
            _capacitor(e, part)
        case Inductor():
            _inductor(e, part)
        case Pot() | Trimmer():
            _pot(e, part)
        case Switch():
            _switch(e, part)
        case Diode() | Led():
            _diode(e, part)
        case Jfet():
            _jfet(e, part)
        case Bjt():
            _bjt(e, part)
        case Mosfet():
            _mosfet(e, part)
        case Opamp() | Inverter() | Ota():
            _chip_unit(e, part)
        case Triode():
            _triode(e, part)
        case Heater():
            _heater(e, part)
        case VSource():
            _vsource(e, part)
        case ChargePump():
            _chargepump(e, part)
        case Regulator():
            _regulator(e, part)
        case Mc34063():
            _boost(e, part)
        case Timer():
            _timer(e, part)
        case HvModule():
            _hvmodule(e, part)
        case AmpInput():
            _amp(e, part)
        case Battery():
            _battery(e, part)
        case DcJack():
            _dcjack(e, part)
        case Jack():
            _jack(e, part)
        case Guitar():
            _guitar(e, part, analysis)


OPEN_OHMS = 1e9  # what a part left out leaves at its pin: nothing, but a path at DC


def _leave_out(e: _Emitter, p: Part) -> None:
    """The guitar, the amp or a triode left out (`Ac.open`): a triode's load lines are
    what its plate and cathode see without it (D-428)."""
    if isinstance(p, Triode):
        for end in ("P", "G", "K"):
            e.add(element_name("R", f"{p.ref}_open", end), e.pin(p, end), "0",
                  spice_number(OPEN_OHMS))  # fmt: skip
        return
    pin = {Guitar: "out", AmpInput: "in"}.get(type(p))
    if pin is None:
        raise NetlistError(
            f"Only the guitar, the amp or a triode can be left out, not {p.ref}.", p.ref
        )
    e.add(element_name("R", f"{p.ref}_open"), e.pin(p, pin), "0", spice_number(OPEN_OHMS))


def _guitar(e: _Emitter, p: Guitar, analysis: Analysis) -> None:
    if isinstance(analysis, Ac):
        stimulus = "DC 0 AC 0" if analysis.inject else "DC 0 AC 1"
    elif isinstance(analysis, Tran):
        stimulus = f"DC 0 SIN(0 {spice_number(analysis.amplitude)} {spice_number(analysis.freq)})"
    else:
        stimulus = "DC 0"
    if p.trs and e.connected(p, "ring"):  # a TS plug's sleeve joins the ring (D-364)
        joined = SWITCH_ON if p.plug == "ts" else SWITCH_OFF
        e.add(element_name("R", p.ref, "ring"), e.pin(p, "ring"), "0", spice_number(joined))
    out = e.pin(p, "out")
    recording = analysis.source_file if isinstance(analysis, Tran) else None
    if p.source == "ideal":
        level = 1.0
        if p.volume is not None:  # a buffer after the guitar's volume: only its level turns
            low, high = pot_resistances(parse_value(p.volume), p.rotation, p.taper)
            level = low / (low + high)
        _guitar_source(e, p, out, _scaled(stimulus, level), recording, analysis, level)
        return
    assert p.pickup is not None
    name = f"{out}_{p.ref.lower()}"
    src, mid = f"{name}_emf", f"{name}_coil"
    coil = f"{name}_pu" if p.volume is not None else out
    _guitar_source(e, p, src, stimulus, recording, analysis)
    e.add(element_name("R", p.ref, "coil"), src, mid, spice_number(parse_value(p.pickup.r)))
    e.add(element_name("L", p.ref), mid, coil, spice_number(parse_value(p.pickup.l)))
    e.add(element_name("C", p.ref, "coil"), coil, "0", spice_number(parse_value(p.pickup.c)))
    if p.volume is not None:  # the volume pot: lug 3 the coil, wiper the output, lug 1 ground
        low, high = pot_resistances(parse_value(p.volume), p.rotation, p.taper)
        e.add(element_name("R", p.ref, "vola"), "0", out, spice_number(low))
        e.add(element_name("R", p.ref, "volb"), out, coil, spice_number(high))
    if p.cable > 0:
        farads = p.cable * CABLE_FARADS_PER_METRE
        e.add(element_name("C", p.ref, "cable"), out, "0", spice_number(farads))


def _scaled(stimulus: str, level: float) -> str:
    """A guitar stimulus at `level` times its size: the AC magnitude and a SIN's
    amplitude (`DC 0 AC 1`, `DC 0 SIN(0 0.3 200)`); the DC stays 0."""
    if level == 1.0:
        return stimulus
    words = stimulus.split()
    for i, w in enumerate(words[:-1]):
        if w in ("AC", "SIN(0"):
            words[i + 1] = spice_number(float(words[i + 1]) * level)
    return " ".join(words)


def _guitar_source(
    e: _Emitter,
    p: Guitar,
    node: str,
    stimulus: str,
    recording: str | None,
    analysis: Analysis,
    level: float = 1.0,
) -> None:
    """The guitar's voltage source: `stimulus`, or a recording played from a file, at
    `level` times its size (a buffered guitar's volume, D-134)."""
    if recording is None:
        e.add(element_name("V", p.ref), node, "0", stimulus)
        return
    if '"' in recording or "\n" in recording:
        raise NetlistError("The recording's file name can't be used.")
    assert isinstance(analysis, Tran)
    model = f"rec_{p.ref.lower()}"
    e.add(element_name("A", p.ref), f"%vd([{node} 0])", model)
    e.extra_cards.append(
        f'.model {model} filesource (file="{recording}" amploffset=[0] '
        f"amplscale=[{spice_number(analysis.gain * level)}] timeoffset=0 timescale=1 "
        "timerelative=false amplstep=false)"
    )


def rail_sources(circuit: Circuit) -> dict[str, str]:
    """Rail net → the SPICE source that holds it (`V_RAIL1`...), whose branch current is
    what the supply delivers; on a battery, the battery's source for the positive rails
    (D-143)."""
    battery = on_battery(circuit)
    live = live_rails(circuit)
    sources = {}
    for i, name in enumerate(sorted(circuit.power.rails), start=1):
        if name in live:
            sources[name] = element_name("V", f"RAIL{i}")
        elif battery is not None:
            sources[name] = element_name("V", battery.ref)
    return sources


def input_part(circuit: Circuit) -> Guitar | None:
    """The circuit's guitar input (there is at most one: it's always IN, D-141)."""
    return next((p for p in circuit.parts if isinstance(p, Guitar)), None)


def _analysis_lines(analysis: Analysis, e: _Emitter, netlist_nodes: dict[str, str]) -> list[str]:
    if isinstance(analysis, Op):
        currents = []
        for ref, name in sorted(e.devices.items()):
            part = e.circuit.part(ref)
            if isinstance(part, Bjt):
                currents += [f"@{name.lower()}[ic]", f"@{name.lower()}[ib]"]
            elif isinstance(part, Jfet | Mosfet | Diode | Led):
                currents.append(f"@{name.lower()}[id]")
        return ([f".save all {' '.join(currents)}"] if currents else []) + [".op"]
    if isinstance(analysis, Dc):
        source = element_name("V", analysis.source)
        sweep = (analysis.start, analysis.stop, analysis.step)
        return [f".dc {source} {' '.join(spice_number(x) for x in sweep)}"]
    if isinstance(analysis, Ac):
        return [f".ac dec {analysis.per_decade} {spice_number(analysis.start)} "
                f"{spice_number(analysis.stop)}"]  # fmt: skip
    lines = []
    if analysis.save:
        saved = [f"v({netlist_nodes[n]})" for n in analysis.save if netlist_nodes[n] != "0"]
        lines.append(f".save {' '.join(saved)}")
    pumps = [
        pump_frequency(p, e.models, pump_wiring(e.circuit, e.nets, p).boost)
        for p in e.circuit.parts
        if isinstance(p, ChargePump) and analysis.pump_ripple
    ]
    step = spice_number(min([analysis.max_step, *(1 / (PUMP_STEPS * f) for f in pumps)]))
    tran = f".tran {step} {spice_number(analysis.stop)} {spice_number(analysis.keep_from)} {step}"
    if analysis.state:
        lines += [f".ic v({node})={volts!r}" for node, volts in analysis.state]
        tran += " uic"  # start from the .ic lines and the inductors' ic=, not a DC solve
    lines.append(tran)
    return lines


def _with_currents(lines: list[str], coil_amps: tuple[tuple[str, float], ...]) -> list[str]:
    """`lines` with each inductor starting at its current (`Tran.coil_amps`)."""
    amps = dict(coil_amps)
    return [
        f"{line} ic={amps[name]!r}" if (name := line.split()[0].lower()) in amps else line
        for line in lines
    ]


def generate_netlist(
    circuit: Circuit, models: ModelLibrary, analysis: Analysis, nets: Nets | None = None
) -> Netlist:
    """The SPICE netlist for one analysis of `circuit`. Deterministic for equal inputs."""
    e = _emitter(circuit, models, nets)
    nets, nodes = e.nets, e.nodes
    e.sense = isinstance(analysis, Ac) and analysis.sense
    e.meter = isinstance(analysis, Op)
    e.ripple = not isinstance(analysis, Tran) or analysis.pump_ripple
    guitar = input_part(circuit)
    # a current driven into a net needs no guitar: a triode's load lines (D-428)
    driven = isinstance(analysis, Ac) and analysis.inject
    if guitar is None and isinstance(analysis, Ac | Tran) and not driven:
        raise NetlistError("Add a guitar input to the circuit to see its response.")
    if isinstance(analysis, Dc):
        swept = next((p for p in circuit.parts if p.ref == analysis.source), None)
        if not isinstance(swept, VSource):
            raise NetlistError(
                f"A DC sweep needs a voltage source to sweep; {analysis.source} isn't one."
            )
    if isinstance(analysis, Ac) and analysis.inject:
        if analysis.inject not in nodes:
            raise NetlistError(f"There's no net {analysis.inject!r} to drive.")
        require_wired(circuit, nets, analysis.inject)
    if isinstance(analysis, Tran):
        for net in analysis.save:
            if net not in nodes:
                raise NetlistError(f"There's no net {net!r} to record.")
            require_wired(circuit, nets, net)

    e.current = None
    sources = rail_sources(circuit)
    for name, volts in sorted(live_rails(circuit).items()):
        e.add(sources[name], nodes[name], "0", "DC", spice_number(volts))
    opened = analysis.open if isinstance(analysis, Ac) else None
    skipped = left_out(circuit, nets)  # unused halves and loose parts (D-140, D-165)
    for part in circuit.parts:
        if part.ref in skipped:
            continue
        if part.ref == opened:
            _leave_out(e, part)
        else:
            _emit(e, part, analysis)
    e.current = None
    from solum.rules.graph import floating_ports  # graph builds on view, which uses this module

    for net in floating_ports(circuit, nets):  # a block alone: nothing drives its ports
        e.add(f"R_PORT_{nodes[net]}", nodes[net], "0", spice_number(GMIN_LEAK))
    if isinstance(analysis, Ac) and analysis.inject:
        e.add("I_INJECT", "0", nodes[analysis.inject], "DC", "0", "AC", "1")

    cards = model_cards_text(e.used_models)
    coil_amps = analysis.coil_amps if isinstance(analysis, Tran) else ()
    body = [
        f"* {circuit.name}".replace("\n", " "),
        *(_with_currents(e.lines, coil_amps) if coil_amps else e.lines),
        *([cards] if cards else []),
        *e.extra_cards,
        *_analysis_lines(analysis, e, nodes),
        ".end",
    ]
    return Netlist(
        text="\n".join(body) + "\n",
        nodes=nodes,
        devices=e.devices,
        elements=tuple(e.elements),
        sensed=e.sensed,
        meters=e.meters,
    )


def require_wired(circuit: Circuit, nets: Nets, net: str) -> None:
    """NetlistError if only loose parts touch `net`: the simulation leaves them out, so
    it has nothing to record or drive there (D-165)."""
    loose = loose_parts(circuit, nets)
    if loose_net(nets, loose, net):
        refs = sorted({ref for ref, _ in nets.members[net]})
        verb, them = ("isn't", "it") if len(refs) == 1 else ("aren't", "them")
        raise NetlistError(
            f"{' and '.join(refs)} {verb} wired into the circuit yet, so the simulation "
            f"leaves {them} out and there's nothing to measure here. Wire {them} in first.",
            refs[0],
        )


def _emitter(circuit: Circuit, models: ModelLibrary, nets: Nets | None) -> _Emitter:
    nets = nets or connect(circuit)
    rail_nets = set(circuit.power.rails)
    nodes = node_names([*nets.members, *rail_nets, GROUND])
    return _Emitter(circuit, nets, models, nodes)


def part_elements(
    circuit: Circuit,
    parts: Iterable[Part],
    models: ModelLibrary,
    analysis: Analysis,
    nets: Nets | None = None,
) -> list[tuple[Element, ...]]:
    """The elements each of `parts` would add to `circuit`'s netlist: copies of its parts
    with other values (a slider's steps), wired as the circuit's own part with that ref."""
    e = _emitter(circuit, models, nets)
    out = []
    for part in parts:
        e.elements = []
        _emit(e, part, analysis)
        out.append(tuple(e.elements))
    return out
