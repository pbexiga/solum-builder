"""The checks behind the rule files: one function per rule, registered by name (D-077).

A check looks at a `Context` (the circuit and its nets; after `.op` also the operating
point; for a failed run, the error) and yields a `Hit` per thing it found: which part
and nets to highlight and the values its rule's texts fill in (`{ref}`, `{volts}`...).
Thresholds that are design choices, not datasheet values, are named constants here.
"""

import math
from collections.abc import Callable, Iterator, Mapping
from dataclasses import dataclass, field
from functools import cached_property

from solum.analysis.dc import Saturation, bjt_reversed, opamp_input_limits, saturation
from solum.bias import BiasError
from solum.circuit.boost import boost_wiring
from solum.circuit.cables import battery_cutter, plug_said
from solum.circuit.chips import halves, left_out, parked, spare_ota, supply_nets, unused_halves
from solum.circuit.connectivity import (
    GROUND,
    ConnectivityError,
    Nets,
    clash_text,
    loose_parts,
    spare_poles,
)
from solum.circuit.parts import (
    COMP_PINS,
    EXTRA_PINS,
    OPAMP_PIN_ROLES,
    POWER_PINS,
    closed_contacts,
    pin_offsets,
    switch_contacts,
)
from solum.circuit.pot import MIN_RESISTANCE
from solum.circuit.pump import SPARE_PINS, pump_wiring
from solum.circuit.ratings import (
    CAP_MARGIN,
    HEATER_TOLERANCE,
    RESISTOR_MAX_V,
    SAFE_DC,
    cap_rating,
    needs_rating,
    regulator_heat_at,
    regulator_limit,
    resistor_needs_rating,
    resistor_rating,
    supply_top,
)
from solum.circuit.refs import ref_key
from solum.circuit.schema import (
    CHIP_UNITS,
    POLARISED,
    RATED,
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
    PowerUnit,
    Regulator,
    Resistor,
    Switch,
    Timer,
    Trimmer,
    Triode,
    VSource,
)
from solum.circuit.supply import battery_of, live_rails, on_battery, powered_off
from solum.circuit.switches import CUSTOM
from solum.circuit.timer import timer_wiring
from solum.guides import FootprintTable
from solum.models import Model, ModelError, ModelLibrary
from solum.netlist import NetlistError, boost_peak, pump_frequency, timer_most_peak
from solum.rules import graph
from solum.rules.rule import Layer
from solum.sim.engine import SimError, singular_nodes, stuck_at
from solum.simulate import OpResult, Simulator
from solum.stripboard.board import BoardError, hole_name
from solum.units import format_quantity, parse_value, series_values
from solum.view import probe_nets, rail_nets, spare_pins
from solum.words import listed

# Design choices (D-077), not datasheet values:
JFET_VDS_LOW = 1.0  # volts: less leaves a JFET stage almost no room to swing (SPEC §4)
GATE_FORWARD = 0.5  # volts: a JFET gate this far forward of its source conducts
DEFAULT_RATING_W = 0.25  # watts: the usual pedal resistor, when no rating is given
REVERSE_LIMIT = 0.5  # volts: a polarised cap reversed by more is fitted the wrong way
OUTPUT_DC_LIMIT = 0.1  # volts: more DC at the output thumps the amp when switched
SHORT_OHMS = 1.0  # ohms: a resistor this small between two supplies is a short
SHOWN_NETS = 3  # nets named in a message before "and N more"
AUDIO_TOP = 20e3  # hertz: a pump below this can be heard as a whine (D-093)
C0G_TOP = 10e-9  # farads: C0G ceramics are sold up to about this (capacitor guide, D-095)
# Build checks (9d1, D-203):
POWER_MARGIN = 0.5  # a resistor dissipating more than this share of its rating runs hot
SUPPLY_PATH_OHMS = 1e3  # a supply filter resistor is under this (10-100 Ω); more biases (D-238)
SAG_SHARE = 0.5  # a supply-path net under this share of its rail has lost the supply (D-238)
RIPPLE_HEARD = 30e-6  # volts peak to peak: a boost's bursts at the output heard above this (D-444)


@dataclass(frozen=True)
class Hit:
    """One thing a check found: what to highlight and what to fill the texts with."""

    ref: str | None = None
    nets: tuple[str, ...] = ()
    values: Mapping[str, str] = field(default_factory=dict)
    refs: tuple[str, ...] = ()  # more parts to highlight, after `ref` (a grouped problem)
    at: tuple[tuple[int, int], ...] = ()  # spots on the sheet, when no part or net says where


@dataclass
class Context:
    """What the checks look at. `nets` is None when the wiring contradicts itself."""

    circuit: Circuit
    models: ModelLibrary
    nets: Nets | None
    wiring_error: ConnectivityError | None = None
    op: OpResult | None = None
    error: Exception | None = None  # a failed run (sim_error layer)
    nodes: Mapping[str, str] = field(default_factory=dict)  # SPICE node → net, for errors
    elements: Mapping[str, str] = field(default_factory=dict)  # SPICE element → ref, for errors
    sim: Simulator | None = None  # for a check that needs more than the `.op` (D-444)
    table: FootprintTable | None = None  # the board's sizes, for a check on the board (D-449)
    showing: str | None = None  # the board a board check looks at (None: production, D-478)

    @property
    def n(self) -> Nets:
        assert self.nets is not None, "topology checks run only on consistent wiring"
        return self.nets

    def net(self, part: Part, pin: str) -> str:
        return self.n.net_of(part.ref, pin)

    def v(self, part: Part, pin: str) -> float:
        assert self.op is not None
        return self.op.voltages[self.net(part, pin)]

    def volts(self, net: str) -> float:
        assert self.op is not None
        return self.op.voltages[net]

    def parts[T: Part](self, kind: type[T]) -> list[T]:
        """The parts of `kind` that are simulated: a chip's unused half isn't (D-140), nor
        a loose part (D-165)."""
        return [p for p in self.circuit.parts if isinstance(p, kind) and self.simulated(p)]

    def simulated(self, part: Part) -> bool:
        return part.ref not in self.spare | self.loose

    @cached_property
    def spare(self) -> set[str]:
        """A chip's unused halves: left out of the netlist and of every rule but their own."""
        return unused_halves(self.circuit, self.n)

    @cached_property
    def loose(self) -> set[str]:
        """Parts no current can reach: left out of the netlist (D-165)."""
        return loose_parts(self.circuit, self.n)

    def supply(self, part: ChipUnit) -> tuple[str, str]:
        """The nets on a chip's V+ and V- pins."""
        return supply_nets(self.circuit, self.n, part)

    def model(
        self,
        part: Diode
        | Led
        | Jfet
        | Bjt
        | Mosfet
        | ChipUnit
        | Triode
        | Heater
        | ChargePump
        | Regulator,
    ) -> Model:
        return self.models.get(part.model)

    @cached_property
    def supplies(self) -> set[str]:
        return rail_nets(self.circuit, self.n)

    @cached_property
    def hard(self) -> set[str]:
        """Nets held at a fixed voltage by a supply: GND, rails, DC source pins."""
        found = set(self.supplies)
        for p in self.parts(VSource):
            found |= {self.net(p, "+"), self.net(p, "-")}
        battery = battery_of(self.circuit, self.n)
        if battery is not None:
            found |= {self.net(battery, "+"), self.net(battery, "-")}
        return found

    @cached_property
    def quiet(self) -> set[str]:
        """Nets a signal can't pass through: supplies and AC-grounded bias nets."""
        return graph.quiet_nets(self.circuit, self.n)

    @cached_property
    def known_volts(self) -> dict[str, float]:
        """Nets whose voltage the file states: GND and the rails."""
        return {GROUND: 0.0, **live_rails(self.circuit)}

    @cached_property
    def biased(self) -> set[str]:
        """Nets whose DC voltage something sets (see `graph.bias_edges`)."""
        joined = graph.groups(self.n.members, graph.bias_edges(self.circuit, self.n))
        anchors = graph.bias_anchors(self.circuit, self.n)
        return {net for net, group in joined.items() if group & anchors}

    @cached_property
    def saturated(self) -> list[Saturation]:
        assert self.op is not None
        return saturation(self.circuit, self.n, self.op.voltages, self.op.currents, self.models)


CheckFn = Callable[[Context], Iterator[Hit]]
CHECKS: dict[str, tuple[Layer, CheckFn]] = {}


def check(layer: Layer) -> Callable[[CheckFn], CheckFn]:
    """Register a check under its function name for rule files to name."""

    def register(fn: CheckFn) -> CheckFn:
        CHECKS[fn.__name__] = (layer, fn)
        return fn

    return register


def _input_name(pin: str) -> str:
    """An op-amp input as printed: `+`, or a real minus sign (U+2212)."""
    return "+" if pin == "+" else chr(0x2212)


def _v(x: float) -> str:
    return f"{x:.2f} V"


# ---- topology -----------------------------------------------------------------------


@check("topology")
def labels_joined(ctx: Context) -> Iterator[Hit]:
    if ctx.wiring_error is not None:
        err = ctx.wiring_error
        yield Hit(values={"what": clash_text(set(err.names))}, at=err.at)  # D-335


def _pins_left_open(part: Part) -> set[str]:
    """Pins that may sensibly connect to nothing: a pot's ends (wired as a variable
    resistor), a switch's throws (a spare position), unused compensation pins, a
    TRS jack's ring, a charge pump's pins 1, 6 and 7 and a heater's centre tap (12.6 V
    wiring, D-427)."""
    if isinstance(part, Pot | Trimmer):
        return {"1", "3"}
    if isinstance(part, Switch):
        return {throw for _, throw in switch_contacts(part)}
    if isinstance(part, DcJack):
        return {"sw"}  # the battery lug: only a battery uses it (D-143)
    if isinstance(part, Guitar):
        return {"ring"}  # a TRS jack's ring: only a battery uses it
    if isinstance(part, Jack):
        return {"R"}  # a TRS jack's ring: a battery's switch, or nothing (D-174)
    if isinstance(part, Heater):  # 12.6 V across F1 and F2 leaves the centre tap open
        return {"CT"}
    if isinstance(part, Ota):  # an LM13700's diodes and buffer are used or not (D-180)
        return {"dbias", "bufin", "bufout"}
    if isinstance(part, ChargePump):  # boost or FB, LV or VREF, OSC (v28)
        return set(SPARE_PINS)
    return {*COMP_PINS, *EXTRA_PINS} if isinstance(part, Opamp) else set()


def _open_pins(ctx: Context, part: Part) -> str | None:
    """`pins 1 and 2`: the part's pins that connect to nothing (pins that may be left
    open aside, and a spare OTA's output and bias current together), or None."""
    ports = set(ctx.circuit.ports.values()) if ctx.circuit.template else set()
    found = [
        pin
        for pin in pin_offsets(part)
        if pin not in _pins_left_open(part)
        and len(ctx.n.members[net := ctx.net(part, pin)]) == 1
        and net not in ctx.supplies
        and net not in ports
    ]
    if isinstance(part, Ota) and spare_ota(ctx.circuit, ctx.n, part):
        found = [pin for pin in found if pin not in ("out", "iabc")]  # off, as datasheets leave it
    if isinstance(part, Triode) and parked(ctx.circuit, ctx.n, part):
        found = [pin for pin in found if pin != "P"]  # a spare triode's plate, left open
    if not found:
        return None
    return f"{'pin' if len(found) == 1 else 'pins'} {listed(found, 9)}"


@check("topology")
def unconnected_pin(ctx: Context) -> Iterator[Hit]:
    for part in ctx.circuit.parts:
        if part.ref in ctx.spare | ctx.loose:
            continue  # their own warnings say what to do
        if pins := _open_pins(ctx, part):
            yield Hit(part.ref, values={"pins": pins})


@check("topology")
def part_not_simulated(ctx: Context) -> Iterator[Hit]:
    """A part no current reaches, left out of the simulation (D-165)."""
    spare = spare_poles(ctx.circuit, ctx.n)
    for part in ctx.circuit.parts:
        if part.ref in ctx.loose - spare - ctx.spare:  # a chip's spare unit: its own rule
            pins = _open_pins(ctx, part)
            verb = "connect" if pins and pins.startswith("pins") else "connects"
            yield Hit(part.ref, values={"open": f" ({pins} {verb} to nothing)" if pins else ""})


@check("topology")
def model_missing(ctx: Context) -> Iterator[Hit]:
    """A part naming a model the library doesn't have (one added on another computer, or
    deleted since): the circuit opens and draws, and this says which model to add (D-508)."""
    for part in ctx.circuit.parts:
        model = getattr(part, "model", None)
        if model and model not in ctx.models:
            yield Hit(part.ref, values={"model": model})


@check("topology")
def no_dc_path(ctx: Context) -> Iterator[Hit]:
    edges = graph.spice_edges(ctx.circuit, ctx.n)
    with_pins = [n for n, pins in ctx.n.members.items() if any(r not in ctx.loose for r, _ in pins)]
    joined = graph.groups([*with_pins, GROUND], edges)
    floating = sorted(n for n in with_pins if GROUND not in joined[n])
    if floating:
        which = (
            f"net {floating[0]} has"
            if len(floating) == 1
            else f"nets {listed(floating, SHOWN_NETS)} have"
        )
        yield Hit(nets=tuple(floating), values={"which": which})


@check("topology")
def opamp_no_feedback(ctx: Context) -> Iterator[Hit]:
    for p in ctx.parts(Opamp):
        out, minus = ctx.net(p, "out"), ctx.net(p, "-")
        edges = graph.signal_edges(ctx.circuit, ctx.n, skip=p.ref)
        if minus not in graph.reachable(out, edges, blocked=ctx.quiet):
            yield Hit(p.ref, (minus, out))


@check("topology")
def opamp_no_dc_feedback(ctx: Context) -> Iterator[Hit]:
    """Feedback through capacitors only (opamp-no-feedback covers none at all); a path
    through another op-amp's output from the outside isn't feedback (D-247)."""
    for p in ctx.parts(Opamp):
        out, minus = ctx.net(p, "out"), ctx.net(p, "-")
        signal = graph.signal_edges(ctx.circuit, ctx.n, skip=p.ref)
        if minus not in graph.reachable(out, signal, blocked=ctx.quiet):
            continue
        steady = graph.signal_edges(ctx.circuit, ctx.n, skip=p.ref, dc=True)
        arcs = graph.one_way_outputs(ctx.circuit, ctx.n, steady, p.ref)
        if minus not in graph.reachable(out, arcs, blocked=ctx.quiet, directed=True):
            yield Hit(p.ref, (minus, out))


@check("topology")
def opamp_input_unbiased(ctx: Context) -> Iterator[Hit]:
    for p in ctx.parts(Opamp):
        for pin in ("+", "-"):
            net = ctx.net(p, pin)
            if net not in ctx.biased:
                yield Hit(p.ref, (net,), {"input": _input_name(pin)})


@check("topology")
def transistor_input_unbiased(ctx: Context) -> Iterator[Hit]:
    for p in [
        p for p in ctx.circuit.parts if isinstance(p, Bjt | Jfet | Mosfet) and ctx.simulated(p)
    ]:
        pin, name = ("B", "base") if isinstance(p, Bjt) else ("G", "gate")
        net = ctx.net(p, pin)
        if net not in ctx.biased:
            yield Hit(p.ref, (net,), {"pin": name})


@check("topology")
def triode_grid_unbiased(ctx: Context) -> Iterator[Hit]:
    """A triode's grid with no DC path to a set voltage (no grid leak, V4): in ngspice its
    own grid current holds it, but a real one floats, charges and blocks the stage."""
    for p in ctx.parts(Triode):
        net = ctx.net(p, "G")
        if net not in ctx.biased:
            yield Hit(p.ref, (net,), {"pin": _pin(ctx, p, "G")})


@check("topology")
def opamp_supply_missing(ctx: Context) -> Iterator[Hit]:
    powered = {GROUND, *ctx.circuit.power.rails}
    holders = _power_holders(ctx)
    power_pins = {(p.ref, pin) for p in holders for pin in POWER_PINS}
    for p in holders:
        for pin in POWER_PINS:
            supply = ctx.net(p, pin)
            if supply in powered or set(ctx.n.members[supply]) - power_pins:
                continue
            if any(lb.net == supply for lb in ctx.circuit.labels):
                where = f"is on {supply}, which isn't a supply here"
                yield Hit(p.ref, (supply,), {"where": where, "pin": pin})
            else:  # wired to nothing, or only to other chips' supply pins (D-237)
                alone = len(ctx.n.members[supply]) == 1
                where = "connects to nothing" if alone else "connects only to chips' supply pins"
                yield Hit(p.ref, (supply,), {"where": where, "pin": pin})


def _power_holders(ctx: Context) -> list[ChipUnit | PowerUnit]:
    """The parts with a chip's V+ and V- pins: singles and power units (D-179, D-180)."""
    return [p for p in ctx.circuit.parts
            if isinstance(p, PowerUnit) or (isinstance(p, CHIP_UNITS) and not p.half)]  # fmt: skip


@check("topology")
def opamp_output_on_supply(ctx: Context) -> Iterator[Hit]:
    for p in ctx.parts(Opamp):
        out = ctx.net(p, "out")
        if out in ctx.supplies:
            yield Hit(p.ref, (out,), {"net": out})


def _pin(ctx: Context, p: ChipUnit | Triode, pin: str) -> str:
    """`pin 7` from the model's datasheet numbers, else the pin's name (`out`)."""
    number = ctx.model(p).pin_number(pin, p.half)
    return f"pin {number}" if number else pin


@check("topology")
def opamp_half_unused(ctx: Context) -> Iterator[Hit]:
    """A chip's half with nothing on it: wire it as a buffer (D-140)."""
    for p in ctx.circuit.parts:
        if not isinstance(p, Opamp) or p.ref not in ctx.spare:
            continue
        pos, neg = ctx.supply(p)
        if "VREF" in ctx.n.members:
            mid = "VREF"
        else:
            high = ctx.known_volts.get(pos)
            low = ctx.known_volts.get(neg, 0.0)
            volts = format_quantity((high + low) / 2, "V") if high is not None else "half-supply"
            mid = f"a {volts} point (two equal resistors, 100k each, from {pos} to {neg})"
        yield Hit(
            p.ref,
            values={
                "chip": p.chip, "model": p.model, "out": _pin(ctx, p, "out"),
                "minus": _pin(ctx, p, "-"), "plus": _pin(ctx, p, "+"), "mid": mid,
            },
        )  # fmt: skip


_UNIT_NOUNS = {"inverter": "inverters", "ota": "OTAs"}


@check("topology")
def chip_unit_unused(ctx: Context) -> Iterator[Hit]:
    """A 4049's inverter or an LM13700's OTA with nothing on it (D-180): a CMOS input
    left floating draws current and can oscillate, so it's tied to a supply; an OTA's
    inputs go to ground and its bias current is left off."""
    for p in ctx.circuit.parts:
        if not isinstance(p, Inverter | Ota) or p.ref not in ctx.spare:
            continue
        pos, neg = ctx.supply(p)
        if isinstance(p, Inverter):
            how = (f"Tie its input ({_pin(ctx, p, 'in')}) to {neg} (or {pos}), and leave its "
                   f"output ({_pin(ctx, p, 'out')}) unconnected.")  # fmt: skip
        else:
            how = (f"Wire its + and − inputs ({_pin(ctx, p, '+')}, {_pin(ctx, p, '-')}) to "
                   f"{neg}, and leave its bias input ({_pin(ctx, p, 'iabc')}) unconnected so it "
                   "draws no current.")  # fmt: skip
        n = len(halves(ctx.circuit, p))
        yield Hit(
            p.ref,
            values={"chip": p.chip, "model": p.model, "units": f"{n} {_UNIT_NOUNS[p.type]}",
                    "how": how},
        )  # fmt: skip


@check("topology")
def triode_spare(ctx: Context) -> Iterator[Hit]:
    """A tube's triode with nothing on it (V4): a real tube has both, and a floating grid
    picks up hum and noise, so it's parked: grid and cathode to ground, plate left open.
    Not simulated while unwired (a floating grid has no DC solution)."""
    for p in ctx.circuit.parts:
        if isinstance(p, Triode) and p.ref in ctx.spare:
            pins = {pin: _pin(ctx, p, pin) for pin in ("P", "G", "K")}
            yield Hit(
                p.ref,
                values={"tube": p.chip, "model": p.model, "plate": pins["P"],
                        "grid": pins["G"], "cathode": pins["K"]},
            )  # fmt: skip


@check("topology")
def opamp_pin_not_simulated(ctx: Context) -> Iterator[Hit]:
    """A wired pin the model has no node for: offset null, no-connect, or compensation on
    a model without it (D-140). The simulation leaves it open."""
    for p in ctx.parts(Opamp):
        simulated = set(ctx.model(p).info.pins)
        for pin in (*COMP_PINS, *EXTRA_PINS):
            if pin in simulated or pin not in pin_offsets(p):
                continue
            net = ctx.net(p, pin)
            if len(ctx.n.members[net]) > 1 or any(lb.net == net for lb in ctx.circuit.labels):
                yield Hit(
                    p.ref,
                    (net,),
                    {"pin": _pin(ctx, p, pin), "role": OPAMP_PIN_ROLES[pin], "model": p.model},
                )


@check("topology")
def opamp_inputs_tied(ctx: Context) -> Iterator[Hit]:
    for p in ctx.parts(Opamp):
        if ctx.net(p, "+") == ctx.net(p, "-"):
            yield Hit(p.ref, (ctx.net(p, "+"),))


@check("topology")
def transistor_pins_shorted(ctx: Context) -> Iterator[Hit]:
    # Base to collector is a diode-connected transistor and gate to source a JFET current
    # source: both deliberate, so not flagged.
    # A MOSFET's gate to drain is a diode-connected one, also deliberate.
    pairs = {"bjt": (("C", "E"), ("B", "E")), "jfet": (("D", "S"),), "mosfet": (("D", "S"),)}
    for p in [
        p for p in ctx.circuit.parts if isinstance(p, Bjt | Jfet | Mosfet) and ctx.simulated(p)
    ]:
        for a, b in pairs[p.type]:
            if ctx.net(p, a) == ctx.net(p, b):
                yield Hit(p.ref, (ctx.net(p, a),), {"pins": f"{a} and {b}"})


@check("topology")
def part_shorted(ctx: Context) -> Iterator[Hit]:
    for p in [
        q
        for q in ctx.circuit.parts
        if isinstance(q, Resistor | Capacitor | Inductor | Diode | Led | Pot | Trimmer)
    ]:
        found = {ctx.net(p, pin) for pin in pin_offsets(p)}
        if len(found) == 1:
            yield Hit(p.ref, tuple(found))


@check("topology")
def led_no_resistor(ctx: Context) -> Iterator[Hit]:
    for p in ctx.parts(Led):
        a, k = ctx.net(p, "A"), ctx.net(p, "K")
        if a != k and a in ctx.hard and k in ctx.hard:
            yield Hit(p.ref, (a, k), {"anode": a, "cathode": k})


@check("topology")
def diode_across_supply(ctx: Context) -> Iterator[Hit]:
    known = ctx.known_volts
    for p in ctx.parts(Diode):
        a, k = ctx.net(p, "A"), ctx.net(p, "K")
        if a in known and k in known and known[a] > known[k]:
            yield Hit(p.ref, (a, k), {"anode": a, "cathode": k})


@check("topology")
def dc_source_on_supply(ctx: Context) -> Iterator[Hit]:
    """V+ and V- come from the Power menu only (D-091): a DC source on one fights it."""
    rails = ctx.circuit.power.rails
    for p in ctx.parts(VSource):
        on = [net for pin in ("+", "-") if (net := ctx.net(p, pin)) in rails]
        if on:
            yield Hit(p.ref, tuple(on), {"net": on[0]})


def _bulk_to_ground(ctx: Context, net: str) -> bool:
    """A capacitor big enough to hold a supply up (`graph.AC_GROUND_FARADS`) from `net`
    to ground."""
    for p in ctx.parts(Capacitor):
        ends = {ctx.net(p, "1"), ctx.net(p, "2")}
        if ends == {net, GROUND} and parse_value(p.value) >= graph.AC_GROUND_FARADS:
            return True
    return False


@check("topology")
def pump_in_audio_band(ctx: Context) -> Iterator[Hit]:
    """A charge pump's ripple is at its pump frequency: below 20 kHz it can whine."""
    for p in ctx.parts(ChargePump):
        wiring = pump_wiring(ctx.circuit, ctx.n, p)
        try:
            freq = pump_frequency(p, ctx.models, wiring.boost)
        except NetlistError:
            continue  # not a pump chip: the run says so
        if freq < AUDIO_TOP:
            yield Hit(p.ref, tuple(wiring.outputs), {"freq": format_quantity(freq, "Hz")})


@check("topology")
def pump_no_reservoir(ctx: Context) -> Iterator[Hit]:
    for p in ctx.parts(ChargePump):
        for out in pump_wiring(ctx.circuit, ctx.n, p).outputs:
            if not _bulk_to_ground(ctx, out):
                yield Hit(p.ref, (out,), {"net": out})


@check("topology")
def supply_no_bulk(ctx: Context) -> Iterator[Hit]:
    """Each supply an IC runs from (op-amps' supplies, pumps' inputs) has a bulk cap to
    ground. A block is a fragment, pasted into a circuit that has its own."""
    if ctx.circuit.template:
        return
    users: dict[str, str] = {}
    for p in ctx.circuit.parts:
        if isinstance(p, Opamp):
            nets = list(ctx.supply(p))
        elif isinstance(p, ChargePump):
            nets = [ctx.net(p, "in")]
        else:
            continue
        for net in nets:
            users.setdefault(net, p.ref)
    for net, ref in users.items():
        known = net in ctx.circuit.power.rails or ctx.n.members.get(net)
        if net != GROUND and known and not _bulk_to_ground(ctx, net):
            yield Hit(ref, (net,), {"net": net})


def _supply_path(
    ctx: Context, net: str, backwards: bool
) -> Iterator[tuple[Diode | Inductor | Resistor, str]]:
    """The parts a supply passes through from `net` (diodes, inductors, resistors under
    `SUPPLY_PATH_OHMS`) and the net at each one's other end. A diode is passed from its
    cathode only when `backwards` (a protection diode on the rail itself, fitted the wrong
    way): further in, a diode met at its cathode is a clamp (the Archibald's D1), D-437."""
    path: list[Diode | Inductor | Resistor] = [
        *ctx.parts(Diode), *ctx.parts(Inductor), *ctx.parts(Resistor)
    ]  # fmt: skip
    for p in path:
        if isinstance(p, Resistor) and parse_value(p.value) > SUPPLY_PATH_OHMS:
            continue
        ends = [ctx.net(p, pin) for pin in (("A", "K") if isinstance(p, Diode) else ("1", "2"))]
        if net not in ends or ends[0] == ends[1]:
            continue
        if isinstance(p, Diode) and ends[1] == net and not backwards:
            continue
        yield p, ends[1] if ends[0] == net else ends[0]


@check("operating_point")
def supply_sags(ctx: Context) -> Iterator[Hit]:
    """Every net on a rail's way in holds at least half of it (D-238): a protection diode
    fitted backwards starves a circuit no op-amp rule would catch (the Dyna Comp's)."""
    rails = ctx.circuit.power.rails
    for rail, rail_volts in rails.items():
        if not rail_volts or rail not in ctx.n.members:
            continue
        paths: dict[str, tuple[str, ...]] = {rail: ()}
        queue = [rail]
        while queue:
            net = queue.pop(0)
            for p, other in _supply_path(ctx, net, backwards=net == rail):
                if other in paths or other == GROUND or other in rails:
                    continue
                paths[other] = (*paths[net], p.ref)
                queue.append(other)
        sagged = [n for n in paths if n != rail and ctx.volts(n) / rail_volts < SAG_SHARE]
        if sagged:
            named = {lb.net for lb in ctx.circuit.labels}
            # the circuit's own name for it (VA) if it has one, else the first net it's lost by
            net = min(sagged, key=lambda n: (n not in named, len(paths[n])))
            parts = paths[net]
            yield Hit(parts[0], (net,), refs=parts[1:], values={
                "net": net, "volts": _v(ctx.volts(net)), "rail": rail,
                "rail_volts": _v(rail_volts), "parts": listed(list(parts), 9),
            })  # fmt: skip


def cap_advice(farads: float) -> str:
    """Which kind to use instead, by value (the capacitor guide, D-095)."""
    if farads <= C0G_TOP:
        return "a C0G (NP0) ceramic or a film capacitor"
    if farads < graph.AC_GROUND_FARADS:
        return "a film capacitor"
    return "a film capacitor, or an electrolytic for big values"


@check("topology")
def cap_kind_signal_path(ctx: Context) -> Iterator[Hit]:
    """A general-purpose ceramic or a tantalum with a pin on a signal net. Caps between
    quiet nets (a supply, or a bias net another big cap holds still, to ground) are
    decoupling: left alone. The cap itself doesn't count, or every big one would make
    its own net quiet (a tone or bypass cap)."""
    for p in ctx.parts(Capacitor):
        if p.kind not in ("ceramic", "tantalum"):
            continue
        quiet = ctx.supplies | graph.ac_grounds(ctx.circuit, ctx.n, ctx.supplies, skip=p.ref)
        signal = tuple(n for n in (ctx.net(p, "1"), ctx.net(p, "2")) if n not in quiet)
        if signal:
            kind = "general-purpose ceramic" if p.kind == "ceramic" else p.kind
            yield Hit(p.ref, signal, {"kind": kind, "advice": cap_advice(parse_value(p.value))})


@check("topology")
def rail_shorted(ctx: Context) -> Iterator[Hit]:
    known = ctx.known_volts

    def shorts(x: str, y: str) -> bool:
        return x in known and y in known and known[x] != known[y]

    for p in ctx.parts(Resistor):
        a, b = ctx.net(p, "1"), ctx.net(p, "2")
        if parse_value(p.value) <= SHORT_OHMS and shorts(a, b):
            yield Hit(p.ref, (a, b), {"a": a, "b": b})
    for s in ctx.parts(Switch):
        for c, t in closed_contacts(s):
            a, b = ctx.net(s, c), ctx.net(s, t)
            if shorts(a, b):
                yield Hit(s.ref, (a, b), {"a": a, "b": b})


@check("topology")
def switch_pulldown_missing(ctx: Context) -> Iterator[Hit]:
    """A net that only a switch ties to a DC voltage floats in the switch's other
    positions; a capacitor on it charges up and pops when it's switched back in."""
    caps = {ctx.net(c, pin) for c in ctx.parts(Capacitor) for pin in ("1", "2")}
    for s in ctx.parts(Switch):
        others = [  # the whole switch out: all its poles (D-143)
            p for p in ctx.circuit.parts if not (isinstance(p, Switch) and p.switch == s.switch)
        ]
        without = ctx.circuit.model_copy(update={"parts": others})
        edges = graph.bias_edges(without, ctx.n)
        joined = graph.groups(ctx.n.members, edges)
        anchors = graph.bias_anchors(without, ctx.n)
        pins = sorted({ctx.net(s, pin) for pin in pin_offsets(s)})
        for net in pins:
            if net in caps and not joined[net] & anchors:
                yield Hit(s.ref, (net,), {"net": net})


@check("topology")
def bias_target_unknown(ctx: Context) -> Iterator[Hit]:
    for p in ctx.parts(Trimmer):
        if p.bias_target is None:
            continue
        try:
            ctx.n.resolve(p.bias_target.node)
        except ConnectivityError:
            yield Hit(p.ref, values={"node": p.bias_target.node})


@check("topology")
def signal_path_broken(ctx: Context) -> Iterator[Hit]:
    probes = probe_nets(ctx.circuit, ctx.n)
    if probes.input is None or probes.output is None:
        return
    edges = graph.signal_edges(ctx.circuit, ctx.n)
    if probes.output not in graph.reachable(probes.input, edges, blocked=ctx.quiet):
        yield Hit(
            nets=(probes.input, probes.output),
            values={"input": probes.input, "output": probes.output},
        )


@check("topology")
def no_guitar_input(ctx: Context) -> Iterator[Hit]:
    if not ctx.circuit.template and not ctx.parts(Guitar):
        yield Hit()


@check("topology")
def no_amp_output(ctx: Context) -> Iterator[Hit]:
    if not ctx.circuit.template and not ctx.parts(AmpInput):
        yield Hit()


@check("topology")
def battery_cable_out(ctx: Context) -> Iterator[Hit]:
    """The battery's - goes to a TRS jack's ring and there's no TS plug in it: the
    ring is open, so the battery is cut off (D-185). Said whenever the battery is in use
    (not cut off by a DC plug anyway), worded by what it leaves without power: the whole
    circuit (`powered_off`) or only what the battery feeds (D-358)."""
    battery, jack = battery_of(ctx.circuit, ctx.n), battery_cutter(ctx.circuit)
    if battery is None or jack is None:
        return
    plus = ctx.net(battery, "+")
    if on_battery(ctx.circuit) is not None or powered_off(ctx.circuit):
        left = "the circuit has no supply"
    elif plus in live_rails(ctx.circuit):
        return  # beside a DC plug on its rail: the supply still holds it, nothing goes off
    else:
        # part-powered (D-358): its dead chips' models make a supply up (D-359)
        left = (
            f"what it powers ({plus}) has no supply, so its voltages and sound here aren't "
            "real: the chip models don't switch off cleanly"
        )
    yield Hit(
        jack.ref,
        (ctx.net(battery, "-"),),
        {"battery": battery.ref, "cable": plug_said(jack), "left": left},
    )


@check("topology")
def battery_beside_adapter(ctx: Context) -> Iterator[Hit]:
    """The battery's + is on a supply rail, not the DC jack's battery lug, so a DC plug
    doesn't cut it off: it stays connected beside the adapter (D-185)."""
    battery = next(iter(ctx.parts(Battery)), None)
    jack = next(iter(ctx.parts(DcJack)), None)
    if battery is None or jack is None:
        return
    plus = ctx.net(battery, "+")
    if plus in ctx.circuit.power.rails and plus != ctx.net(jack, "sw"):
        yield Hit(battery.ref, (plus,), {"jack": jack.ref, "net": plus})


# ---- operating point ----------------------------------------------------------------


def _saturated(
    ctx: Context, kind: type[Part] | tuple[type[Part], ...], state: str
) -> Iterator[Hit]:
    for s in ctx.saturated:
        part = ctx.circuit.part(s.ref)
        if isinstance(part, kind) and s.state == state:
            yield Hit(s.ref, values={"detail": s.message})


@check("operating_point")
def opamp_railed(ctx: Context) -> Iterator[Hit]:
    for hit in _saturated(ctx, (Opamp, Ota), "railed"):  # an OTA too (D-238)
        part = ctx.circuit.part(str(hit.ref))
        yield Hit(hit.ref, (ctx.net(part, "out"),), {"volts": _v(ctx.v(part, "out"))})


@check("operating_point")
def bjt_saturated(ctx: Context) -> Iterator[Hit]:
    for hit in _saturated(ctx, Bjt, "saturated"):
        part = ctx.circuit.part(str(hit.ref))
        sign = 1.0 if ctx.model(part).polarity == "n" else -1.0  # type: ignore[arg-type]
        vce = sign * (ctx.v(part, "C") - ctx.v(part, "E"))
        yield Hit(hit.ref, values={"vce": _v(vce)})


@check("operating_point")
def bjt_reversed_bias(ctx: Context) -> Iterator[Hit]:
    """A transistor working backwards, its emitter above its collector (D-432)."""
    left = left_out(ctx.circuit, ctx.n)
    for part in ctx.circuit.parts:
        if not isinstance(part, Bjt) or part.ref in left:
            continue
        polarity = ctx.model(part).polarity
        if polarity is None:
            continue
        sign = 1.0 if polarity == "n" else -1.0
        vce = sign * (ctx.v(part, "C") - ctx.v(part, "E"))
        if bjt_reversed(vce, sign * (ctx.v(part, "B") - ctx.v(part, "C"))):
            yield Hit(part.ref, values={"vec": _v(-vce)})


@check("operating_point")
def bjt_cut_off(ctx: Context) -> Iterator[Hit]:
    yield from _saturated(ctx, Bjt, "cut off")


@check("operating_point")
def jfet_cut_off(ctx: Context) -> Iterator[Hit]:
    yield from _saturated(ctx, Jfet, "cut off")


@check("operating_point")
def jfet_ohmic(ctx: Context) -> Iterator[Hit]:
    for hit in _saturated(ctx, Jfet, "ohmic"):
        part = ctx.circuit.part(str(hit.ref))
        yield Hit(hit.ref, values={"vds": _v(abs(ctx.v(part, "D") - ctx.v(part, "S")))})


@check("operating_point")
def triode_cut_off(ctx: Context) -> Iterator[Hit]:
    yield from _saturated(ctx, Triode, "cut off")  # D-428


@check("operating_point")
def triode_grid_current(ctx: Context) -> Iterator[Hit]:
    for hit in _saturated(ctx, Triode, "grid current"):  # D-428
        part = ctx.circuit.part(str(hit.ref))
        yield Hit(hit.ref, values={"vgk": _v(ctx.v(part, "G") - ctx.v(part, "K"))})


def _jfet_sign(ctx: Context, p: Jfet) -> float | None:
    polarity = ctx.model(p).polarity
    return None if polarity is None else (1.0 if polarity == "n" else -1.0)


@check("operating_point")
def jfet_vds_low(ctx: Context) -> Iterator[Hit]:
    flagged = {s.ref for s in ctx.saturated}
    for p in ctx.parts(Jfet):
        sign = _jfet_sign(ctx, p)
        if sign is None or p.ref in flagged:
            continue
        vds = sign * (ctx.v(p, "D") - ctx.v(p, "S"))
        if vds < JFET_VDS_LOW:
            yield Hit(p.ref, (ctx.net(p, "D"),), {"vds": _v(vds), "limit": _v(JFET_VDS_LOW)})


@check("operating_point")
def jfet_gate_forward(ctx: Context) -> Iterator[Hit]:
    for p in ctx.parts(Jfet):
        sign = _jfet_sign(ctx, p)
        if sign is None:
            continue
        vgs = sign * (ctx.v(p, "G") - ctx.v(p, "S"))
        if vgs > GATE_FORWARD:
            yield Hit(p.ref, (ctx.net(p, "G"),), {"vgs": _v(vgs)})


def _supply_volts(ctx: Context, p: Opamp | Ota) -> tuple[float, float]:
    pos, neg = ctx.supply(p)
    return ctx.volts(pos), ctx.volts(neg)


@check("operating_point")
def opamp_input_common_mode(ctx: Context) -> Iterator[Hit]:
    """Op-amps' and OTAs' inputs (D-238); a spare OTA's grounded inputs are fine."""
    chips: list[Opamp | Ota] = [*ctx.parts(Opamp), *ctx.parts(Ota)]
    for p in chips:
        if spare_ota(ctx.circuit, ctx.n, p):
            continue
        high, low = _supply_volts(ctx, p)
        limits = opamp_input_limits(ctx.model(p), high, low)
        if limits is None:
            continue
        span = f"the {_v(limits[0])} to {_v(limits[1])} the {p.model} handles on this supply"
        if limits[0] > limits[1]:  # a supply too low for the chip (D-238)
            span = f"any range: the {p.model} has none on {_v(high - low)} of supply"
        for pin in ("+", "-"):
            v = ctx.v(p, pin)
            if not limits[0] <= v <= limits[1]:
                yield Hit(
                    p.ref,
                    (ctx.net(p, pin),),
                    {"input": _input_name(pin), "volts": _v(v), "range": span},
                )


@check("operating_point")
def opamp_supply_over_max(ctx: Context) -> Iterator[Hit]:
    for p in ctx.parts(Opamp):
        high, low = _supply_volts(ctx, p)
        limit = ctx.model(p).info.ratings.get("vs_max")
        if limit is not None and high - low > limit:
            yield Hit(p.ref, values={"volts": _v(high - low), "limit": _v(limit), "model": p.model})


@check("topology")
def opamp_supply_reversed(ctx: Context) -> Iterator[Hit]:
    """From the supply voltages the file states (ngspice can't solve a reversed op-amp)."""
    known = ctx.known_volts
    for p in _power_holders(ctx):
        pos, neg = ctx.net(p, "V+"), ctx.net(p, "V-")
        if pos not in known or neg not in known:
            continue
        high, low = known[pos], known[neg]
        if high <= low:
            yield Hit(p.ref, values={"pos": pos, "neg": neg, "high": _v(high), "low": _v(low)})


def _over(value: float, limit: float | None) -> bool:
    return limit is not None and value > limit


@check("operating_point")
def bjt_over_vce(ctx: Context) -> Iterator[Hit]:
    for p in ctx.parts(Bjt):
        vce = abs(ctx.v(p, "C") - ctx.v(p, "E"))
        limit = ctx.model(p).info.ratings.get("vceo")
        if _over(vce, limit):
            yield Hit(p.ref, values={"vce": _v(vce), "limit": _v(limit or 0), "model": p.model})


@check("operating_point")
def bjt_over_current(ctx: Context) -> Iterator[Hit]:
    assert ctx.op is not None
    for p in ctx.parts(Bjt):
        ic = abs(ctx.op.currents.get(f"{p.ref}.ic", 0.0))
        limit = ctx.model(p).info.ratings.get("ic")
        if _over(ic, limit):
            yield Hit(
                p.ref,
                values={
                    "current": format_quantity(ic, "A"),
                    "limit": format_quantity(limit or 0, "A"),
                    "model": p.model,
                },
            )


@check("operating_point")
def diode_over_current(ctx: Context) -> Iterator[Hit]:
    assert ctx.op is not None
    for p in [p for p in ctx.circuit.parts if isinstance(p, Diode | Led) and ctx.simulated(p)]:
        current = ctx.op.currents.get(f"{p.ref}.id", 0.0)
        limit = ctx.model(p).info.ratings.get("if_avg")
        if _over(current, limit):
            yield Hit(
                p.ref,
                values={
                    "current": format_quantity(current, "A"),
                    "limit": format_quantity(limit or 0, "A"),
                    "model": p.model,
                },
            )


@check("operating_point")
def diode_over_reverse(ctx: Context) -> Iterator[Hit]:
    for p in [p for p in ctx.circuit.parts if isinstance(p, Diode | Led) and ctx.simulated(p)]:
        reverse = ctx.v(p, "K") - ctx.v(p, "A")
        limit = ctx.model(p).info.ratings.get("vr_max")
        if _over(reverse, limit):
            yield Hit(
                p.ref, values={"volts": _v(reverse), "limit": _v(limit or 0), "model": p.model}
            )


@check("operating_point")
def resistor_over_power(ctx: Context) -> Iterator[Hit]:
    for p in ctx.parts(Resistor):
        across = ctx.v(p, "1") - ctx.v(p, "2")
        power = across * across / max(parse_value(p.value), MIN_RESISTANCE)
        rating = p.rating_w or DEFAULT_RATING_W
        if power > rating:
            given = "its" if p.rating_w else "the usual"
            yield Hit(
                p.ref,
                values={
                    "power": format_quantity(power, "W"),
                    "rating": f"{given} {format_quantity(rating, 'W')} rating",
                },
            )


@check("operating_point")
def pump_supply_over_max(ctx: Context) -> Iterator[Hit]:
    for p in ctx.parts(ChargePump):
        across = ctx.v(p, "in") - ctx.v(p, "gnd")
        limit = ctx.model(p).info.ratings.get("vs_max")
        if limit is not None and across > limit:
            yield Hit(p.ref, values={"volts": _v(across), "limit": _v(limit), "model": p.model})


@check("operating_point")
def chip_pin_wired_wrong(ctx: Context) -> Iterator[Hit]:
    """A pin whose meaning is the chip's own within its family (a pump's 1, 6, 7), tied to
    the chip's ground or to a supply where its sheet rules that out, above the supply its
    sheet gives when it gives one (D-468): a circuit drawn for one chip of the family, run
    with another."""
    for p in ctx.parts(ChargePump):
        gnd, supply = ctx.net(p, "gnd"), ctx.v(p, "in") - ctx.v(p, "gnd")
        for pin, spare in spare_pins(p, ctx.models).items():
            net = ctx.net(p, pin)
            on = "gnd" if net in (gnd, GROUND) else "supply" if net in ctx.supplies else None
            if on is None or on not in spare.not_on:
                continue
            if spare.above is not None and supply <= spare.above:
                continue
            wiring = "ground" if on == "gnd" else f"a supply ({net})"
            yield Hit(p.ref, (net,), {
                "pin": pin, "name": spare.name, "model": p.model, "wiring": wiring,
                "volts": _v(supply), "why": spare.why, "fix": spare.fix,
            })  # fmt: skip


@check("operating_point")
def boost_ripple_heard(ctx: Context) -> Iterator[Hit]:
    """A boost's bursts (its model's measured size and frequencies, not simulated) reach
    the pedal's output above `RIPPLE_HEARD`, by an AC measure from its output (D-444)."""
    if ctx.sim is None:
        return
    for p in ctx.parts(Mc34063):
        wiring = boost_wiring(ctx.circuit, ctx.n, p)
        if wiring.problems or not wiring.out:
            continue
        k = ctx.models.get(p.model).info.params
        freqs = (k["burst_f_lo"], k["burst_f_hi"])
        ratios = ctx.sim.supply_ripple(ctx.circuit, wiring.out, freqs)
        if ratios is None:
            continue
        worst = max(ratios) * k["burst_pp"]
        if worst > RIPPLE_HEARD:
            yield Hit(p.ref, (wiring.out,), {
                "volts": format_quantity(worst, "V"), "net": wiring.out,
                "bursts": format_quantity(k["burst_pp"], "V"),
                "lo": format_quantity(freqs[0], "Hz"), "hi": format_quantity(freqs[1], "Hz"),
            })  # fmt: skip


def _boost_coils(ctx: Context) -> Iterator[tuple[str, Inductor, float, float, float]]:
    """Each boost converter drawn whole, a boost chip's (D-448) or a 555's (D-455): the
    chip's ref, its inductor, the inductor's peak each cycle (`boost_peak`, or
    `timer_most_peak` with CONT at its highest), and its input and output from its GND."""
    for p in ctx.parts(Mc34063):
        wiring = boost_wiring(ctx.circuit, ctx.n, p)
        if wiring.problems or wiring.inductor is None or not wiring.out:
            continue
        gnd = ctx.v(p, "gnd")
        vin = ctx.volts(wiring.supply) - gnd
        peak = boost_peak(p, wiring, ctx.models, vin)
        yield p.ref, wiring.inductor, peak, vin, ctx.volts(wiring.out) - gnd
    for t in ctx.parts(Timer):
        tw = timer_wiring(ctx.circuit, ctx.n, t)
        if tw.problems or tw.inductor is None or not tw.out:
            continue
        gnd = ctx.v(t, "gnd")
        vin = ctx.volts(tw.supply) - gnd
        peak = timer_most_peak(t, tw, ctx.models, vin, ctx.v(t, "vcc") - gnd)
        yield t.ref, tw.inductor, peak, vin, ctx.volts(tw.out) - gnd


@check("operating_point")
def boost_inductor_needs_rating(ctx: Context) -> Iterator[Hit]:
    """A boost's inductor with no rated current (D-448): it takes the input current in
    pulses up to its peak, which it has to be bought for."""
    for ref, coil, peak, _, _ in _boost_coils(ctx):
        if coil.rating_a is None:
            yield Hit(coil.ref, values={"boost": ref, "peak": format_quantity(peak, "A")})


@check("operating_point")
def boost_inductor_over_current(ctx: Context) -> Iterator[Hit]:
    """A boost's inductor whose peak each cycle is over its rated current (D-448)."""
    for ref, coil, peak, _, _ in _boost_coils(ctx):
        if coil.rating_a is not None and peak > coil.rating_a:
            yield Hit(coil.ref, values={"boost": ref, "peak": format_quantity(peak, "A"),
                                        "rating": format_quantity(coil.rating_a, "A")})  # fmt: skip


@check("operating_point")
def boost_inductor_over_voltage(ctx: Context) -> Iterator[Hit]:
    """A boost's inductor with more across it while the switch is off (the output less
    the input, its switch end flying up to the output) than its working voltage, when its
    maker gives one (D-448)."""
    for ref, coil, _, vin, vout in _boost_coils(ctx):
        across = vout - vin
        if coil.rating_v is not None and across > coil.rating_v:
            yield Hit(coil.ref, values={"boost": ref, "volts": _q(across),
                                        "rating": _q(coil.rating_v)})  # fmt: skip


_ON_INPUT, _IN_TO_OUT = "on its input", "from its input to its output"


@check("operating_point")
def regulator_input_over_max(ctx: Context) -> Iterator[Hit]:
    """A fixed regulator's input over its `vi_max`; an adjustable one's input-to-output
    difference over its `vio_max` (it floats with its output, D-436)."""
    for p in ctx.parts(Regulator):
        ratings = ctx.model(p).info.ratings
        floats = "vio_max" in ratings
        across = ctx.v(p, "in") - ctx.v(p, "out" if floats else "gnd")
        limit = ratings["vio_max"] if floats else ratings.get("vi_max")
        where = _IN_TO_OUT if floats else _ON_INPUT
        if limit is not None and across > limit:
            values = {"volts": _v(across), "limit": _v(limit), "model": p.model, "where": where}
            yield Hit(p.ref, values=values)


@check("operating_point")
def regulator_dropout(ctx: Context) -> Iterator[Hit]:
    """Less than its output plus its dropout across a regulator: it can't hold its output.
    An adjustable one (D-436) holds `v_out` above its ADJ pin, so its own test is the input
    to output difference against the dropout, and the output it's set for."""
    for p in ctx.parts(Regulator):
        model = ctx.model(p)
        params = model.info.params
        across = ctx.v(p, "in") - ctx.v(p, "gnd")
        needs = params["v_out"] + params["v_dropout"]
        if across < needs:
            if model.adjustable:
                values = {"volts": _v(ctx.v(p, "in") - ctx.v(p, "out")), "where": _IN_TO_OUT,
                          "needs": _v(params["v_dropout"]), "model": p.model,
                          "vout": "its output"}  # fmt: skip
            else:
                values = {"volts": _v(across), "needs": _v(needs), "model": p.model,
                          "where": _ON_INPUT, "vout": _v(params["v_out"])}  # fmt: skip
            yield Hit(p.ref, (ctx.net(p, "in"), ctx.net(p, "out")), values)


def _regulator_heat(ctx: Context, p: Regulator) -> tuple[float, float] | None:
    """A regulator's heat and its package's limit in free air (D-472); None without the
    limit in its record or its output current in the run."""
    assert ctx.op is not None
    model = ctx.model(p)
    limit = regulator_limit(model)
    heat = regulator_heat_at(p, model, ctx.n, ctx.op.voltages, ctx.op.currents)
    return None if limit is None or heat is None else (heat, limit)


def _heat_values(ctx: Context, p: Regulator, power: float, limit: float) -> dict[str, str]:
    package = ctx.model(p).info.package
    small = package is not None and package.name.startswith("TO-92")
    bigger = (
        "the same voltage in a TO-220 (a 7809 for a 78L09, near 2 W in free air)"
        if small
        else "a heatsink bolted to its tab"
    )
    return {
        "power": format_quantity(power, "W"),
        "limit": format_quantity(limit, "W"),
        "share": f"{power / limit:.0%}",
        "model": p.model,
        "package": package.name if package else "its package",
        "bigger": bigger,
    }


@check("operating_point")
def regulator_too_hot(ctx: Context) -> Iterator[Hit]:
    """More heat than its package sheds in free air (D-472): it shuts itself down."""
    for p in ctx.parts(Regulator):
        found = _regulator_heat(ctx, p)
        if found is not None and found[0] > found[1]:
            yield Hit(p.ref, values=_heat_values(ctx, p, *found))


@check("operating_point")
def regulator_runs_hot(ctx: Context) -> Iterator[Hit]:
    """Within its package's limit but past `POWER_MARGIN` of it (D-472), as a resistor's."""
    for p in ctx.parts(Regulator):
        found = _regulator_heat(ctx, p)
        if found is not None and POWER_MARGIN * found[1] < found[0] <= found[1]:
            yield Hit(p.ref, values=_heat_values(ctx, p, *found))


@check("operating_point")
def cap_over_voltage(ctx: Context) -> Iterator[Hit]:
    for p in ctx.parts(Capacitor):
        across = abs(ctx.v(p, "1") - ctx.v(p, "2"))
        if _over(across, p.rating_v):
            yield Hit(p.ref, values={"volts": _v(across), "limit": _v(p.rating_v or 0)})


@check("operating_point")
def electrolytic_reversed(ctx: Context) -> Iterator[Hit]:
    for p in ctx.parts(Capacitor):
        if p.kind not in POLARISED:
            continue
        across = ctx.v(p, "1") - ctx.v(p, "2")
        if across < -REVERSE_LIMIT:
            yield Hit(
                p.ref, (ctx.net(p, "1"), ctx.net(p, "2")), {"volts": _v(-across), "kind": p.kind}
            )


@check("operating_point")
def output_dc(ctx: Context) -> Iterator[Hit]:
    out = probe_nets(ctx.circuit, ctx.n).output
    if out is not None and out in (ctx.op.voltages if ctx.op else {}):
        v = ctx.volts(out)
        if abs(v) > OUTPUT_DC_LIMIT:
            yield Hit(nets=(out,), values={"net": out, "volts": _v(v)})


# ---- build checks (9d1, D-203): what the parts list needs to say what to buy -----------


def _refs(parts: list[Part]) -> tuple[str, ...]:
    return tuple(sorted((p.ref for p in parts), key=ref_key))


@check("topology")
def cap_no_kind(ctx: Context) -> Iterator[Hit]:
    """Capacitors with no type: one problem for them all."""
    found = _refs([p for p in ctx.circuit.parts if isinstance(p, Capacitor) and p.kind is None])
    if found:
        which = f"{found[0]} has" if len(found) == 1 else f"{listed(list(found), SHOWN_NETS)} have"
        yield Hit(found[0], refs=found[1:], values={"which": which})


def cap_rating_advice(volts: float, kind: str | None = None) -> str:
    """The smallest rating sold with `volts` inside `CAP_MARGIN` of it (`cap_rating`), of
    `kind`'s series."""
    rating = cap_rating(volts, kind)
    if rating is None:
        return f"one rated well above {format_quantity(volts, 'V')}"
    return f"{format_quantity(rating, 'V')} or more"


@check("topology")
def cap_no_rating(ctx: Context) -> Iterator[Hit]:
    """Electrolytics and tantalums with no voltage rating (the advice from the highest
    supply, `supply_top`, as *Use suggested ratings* fills it, D-360: no capacitor sees
    more without a charge pump, which its own rule checks)."""
    found = _refs(
        [p for p in ctx.circuit.parts
         if isinstance(p, Capacitor) and p.kind in RATED and p.rating_v is None]
    )  # fmt: skip
    if found:
        top = supply_top(ctx.circuit) or 9.0
        which = f"{found[0]} has" if len(found) == 1 else f"{listed(list(found), SHOWN_NETS)} have"
        advice = cap_rating_advice(top)
        yield Hit(found[0], refs=found[1:], values={"which": which, "advice": advice})


# parts bought by model: a package with pin numbers says how they go in the board
PACKAGED = (Diode, Led, Jfet, Bjt, Mosfet, *CHIP_UNITS, ChargePump)


@check("topology")
def part_no_package(ctx: Context) -> Iterator[Hit]:
    """A transistor, diode or chip whose model has no package (pin numbers): one problem
    per model, naming every part on it, a chip's units included."""
    by_model: dict[str, list[Part]] = {}
    for p in ctx.circuit.parts:
        model = getattr(p, "model", None)
        if (
            isinstance(p, PACKAGED)
            and model
            and model in ctx.models
            and ctx.models.get(model).info.package is None
        ):
            by_model.setdefault(model, []).append(p)
    for model, parts in sorted(by_model.items()):
        refs = _refs(parts)
        yield Hit(
            refs[0], refs=refs[1:], values={"model": model, "parts": listed(list(refs), SHOWN_NETS)}
        )


@check("topology")
def switch_custom(ctx: Context) -> Iterator[Hit]:
    """A custom switch (its own contacts) names no part to buy: once per switch."""
    seen: set[str] = set()
    for p in ctx.circuit.parts:
        if isinstance(p, Switch) and p.kind == CUSTOM and p.switch not in seen:
            seen.add(p.switch)
            yield Hit(p.ref, values={"switch": p.switch})


@check("operating_point")
def cap_rating_close(ctx: Context) -> Iterator[Hit]:
    """Within its rating but with less room than `CAP_MARGIN` leaves (over it,
    cap-over-voltage says so)."""
    for p in ctx.parts(Capacitor):
        across = abs(ctx.v(p, "1") - ctx.v(p, "2"))
        if p.rating_v is not None and CAP_MARGIN * p.rating_v < across <= p.rating_v:
            advice = cap_rating_advice(across, p.kind)
            values = {"volts": _v(across), "limit": _v(p.rating_v), "advice": advice}
            yield Hit(p.ref, values=values)


@check("operating_point")
def resistor_over_voltage(ctx: Context) -> Iterator[Hit]:
    """More across a resistor than its working voltage (D-429): its own when the file gives
    one (D-446), else the usual `RESISTOR_MAX_V`. Past it, it can arc or break down however
    little power it takes. Below it, the power rules cover √(P·R)."""
    for p in ctx.parts(Resistor):
        across = abs(ctx.v(p, "1") - ctx.v(p, "2"))
        limit = p.rating_v or RESISTOR_MAX_V
        if across > limit:
            given = "its" if p.rating_v else "a resistor's usual"
            yield Hit(p.ref, values={"volts": _v(across), "limit": _v(limit), "given": given,
                                     "advice": resistor_rating_advice(across)})  # fmt: skip


def resistor_rating_advice(volts: float) -> str:
    """The working voltage to give a resistor with `volts` across it (`resistor_rating`),
    and what gives it (D-446)."""
    found = resistor_rating(volts)
    if found is None:
        return f"one rated well above {_q(volts)}, or several in series sharing it"
    rating, what = found
    return f"{_q(rating)} or more, {what}"


@check("operating_point")
def resistor_needs_working_voltage(ctx: Context) -> Iterator[Hit]:
    """A resistor on the high-voltage side with no working voltage (`resistor_needs_rating`,
    D-446). Over the usual one, `resistor_over_voltage` says so instead."""
    for p in ctx.parts(Resistor):
        ends = (ctx.v(p, "1"), ctx.v(p, "2"))
        across = abs(ends[0] - ends[1])
        if resistor_needs_rating(p, ends) and across <= RESISTOR_MAX_V:
            yield Hit(p.ref, values={"top": _q(max(abs(ends[0]), abs(ends[1]))),
                                     "across": _q(across),
                                     "advice": resistor_rating_advice(across)})  # fmt: skip


@check("operating_point")
def resistor_power_close(ctx: Context) -> Iterator[Hit]:
    """Within its rating (or the usual ¼ W) but past `POWER_MARGIN` of it."""
    for p in ctx.parts(Resistor):
        across = ctx.v(p, "1") - ctx.v(p, "2")
        power = across * across / max(parse_value(p.value), MIN_RESISTANCE)
        rating = p.rating_w or DEFAULT_RATING_W
        if POWER_MARGIN * rating < power <= rating:
            given = "its" if p.rating_w else "the usual"
            yield Hit(
                p.ref,
                values={
                    "power": format_quantity(power, "W"),
                    "rating": f"{given} {format_quantity(rating, 'W')} rating",
                    "share": f"{power / rating:.0%}",
                },
            )


# ---- failed runs --------------------------------------------------------------------


def _log_has(ctx: Context, *phrases: str) -> bool:
    """The failed run's log mentions a phrase, and no singular matrix: a floating net makes
    ngspice's later steps fail too, and sim_no_dc_path already says why."""
    log = ctx.error.log if isinstance(ctx.error, SimError) else []
    if singular_nodes(log):
        return False
    return any(phrase in line.lower() for line in log for phrase in phrases)


@check("sim_error")
def sim_no_dc_path(ctx: Context) -> Iterator[Hit]:
    if not isinstance(ctx.error, SimError):
        return
    by_node = {node.lower(): net for node, net in ctx.nodes.items()}
    found = [by_node[n.lower()] for n in singular_nodes(ctx.error.log) if n.lower() in by_node]
    if found:
        which = (
            f"net {found[0]} has" if len(found) == 1 else f"nets {listed(found, SHOWN_NETS)} have"
        )
        yield Hit(nets=tuple(found), values={"which": which})


def _stuck(ctx: Context) -> Hit:
    """Where a failed run got stuck (`stuck_at`), as parts and nets, with `where` for the
    message: " It got stuck at Q1." (empty when ngspice named nowhere). A name inside a
    chip's model (`xu1.5`, `q.xu1.q4`) is that chip; a plain node is its net (D-345)."""
    log = ctx.error.log if isinstance(ctx.error, SimError) else []
    net_of = {node.lower(): net for node, net in ctx.nodes.items()}
    refs: list[str] = []
    nets: list[str] = []
    for name in (n.lower() for n in stuck_at(log)):
        ref = next((ctx.elements[s] for s in name.split(".") if s in ctx.elements), None)
        if ref is not None:
            refs.append(ref)
        elif name in net_of:
            nets.append(net_of[name])
    refs, nets = list(dict.fromkeys(refs)), list(dict.fromkeys(nets))
    places = list(refs)
    if nets:
        places.append(f"net {nets[0]}" if len(nets) == 1 else f"nets {listed(nets, SHOWN_NETS)}")
    where = f" It got stuck at {listed(places, SHOWN_NETS)}." if places else ""
    return Hit(refs[0] if refs else None, tuple(nets), {"where": where}, tuple(refs[1:]))


@check("sim_error")
def sim_timestep_too_small(ctx: Context) -> Iterator[Hit]:
    if _log_has(ctx, "timestep too small"):
        yield _stuck(ctx)


@check("sim_error")
def sim_no_convergence(ctx: Context) -> Iterator[Hit]:
    if _log_has(
        ctx,
        "gmin stepping failed",
        "source stepping failed",
        "iteration limit reached",
        "no convergence",
    ):
        yield _stuck(ctx)


@check("sim_error")
def bias_unreachable(ctx: Context) -> Iterator[Hit]:
    if isinstance(ctx.error, BiasError):
        yield Hit(ctx.error.ref, values={"detail": str(ctx.error)})


@check("sim_error")
def sim_failed(ctx: Context) -> Iterator[Hit]:
    if ctx.error is not None:
        ref = ctx.error.ref if isinstance(ctx.error, NetlistError) else None
        yield Hit(ref, values={"detail": str(ctx.error)})


# ---- tubes and high voltage (V4, D-429) ---------------------------------------------


@check("operating_point")
def cap_needs_rating(ctx: Context) -> Iterator[Hit]:
    """A film or ceramic with no rating and more across it than one from the drawer may
    take (`needs_rating`): the smallest rating sold for its kind with room."""
    for p in ctx.parts(Capacitor):
        across = abs(ctx.v(p, "1") - ctx.v(p, "2"))
        if needs_rating(p, across):
            yield Hit(p.ref, values={"volts": _q(across), "kind": _KIND_WORDS[str(p.kind)],
                                     "advice": cap_rating_advice(across, p.kind)})  # fmt: skip


_KIND_WORDS = {"film": "film", "ceramic": "ceramic", "c0g": "C0G ceramic"}


@check("operating_point")
def triode_over_rating(ctx: Context) -> Iterator[Hit]:
    """A triode past its sheet's limiting values at rest: plate voltage, plate dissipation
    or cathode current (the model's `va_max`, `pa_max`, `ik_max`)."""
    for p in ctx.parts(Triode):
        limits = ctx.model(p).info.ratings
        va = ctx.v(p, "P") - ctx.v(p, "K")
        ia = ctx.op.currents.get(f"{p.ref}.ia", 0.0) if ctx.op else 0.0
        ik = ia + (ctx.op.currents.get(f"{p.ref}.ig", 0.0) if ctx.op else 0.0)
        over = [
            f"{what} {format_quantity(value, unit)} (limit {format_quantity(limit, unit)})"
            for what, value, unit, limit in (
                ("plate voltage", va, "V", limits.get("va_max")),
                ("plate dissipation", va * ia, "W", limits.get("pa_max")),
                ("cathode current", ik, "A", limits.get("ik_max")),
            )
            if limit is not None and value > limit
        ]
        if over:
            yield Hit(p.ref, values={"model": p.model, "over": listed(over, SHOWN_NETS)})


@check("operating_point")
def triode_heater_cathode(ctx: Context) -> Iterator[Hit]:
    """More between a triode's cathode and its heater than the sheet allows (`vhk_max`):
    a cathode follower high on a high-voltage supply, its heater at ground."""
    heaters = {h.chip: h for h in ctx.circuit.parts if isinstance(h, Heater)}
    for p in ctx.parts(Triode):
        limit = ctx.model(p).info.ratings.get("vhk_max")
        heater = heaters.get(p.chip)
        if limit is None or heater is None:
            continue
        assert ctx.op is not None
        ends = [v for pin in ("F1", "F2") if (v := ctx.op.voltages.get(ctx.net(heater, pin)))
                is not None]  # an unwired end's net isn't simulated  # fmt: skip
        if not ends:
            continue
        k = ctx.v(p, "K")
        worst = max(ends, key=lambda h: abs(h - k))
        if abs(worst - k) > limit:
            yield Hit(p.ref, values={"volts": _q(abs(worst - k)), "limit": _q(limit),
                                     "heater": heater.ref})  # fmt: skip


@check("operating_point")
def triode_below_model(ctx: Context) -> Iterator[Hit]:
    """A tube whose plate sits at rest below where its model is known to hold (its
    `va_min`: an added card's lowest check point, D-481; ours have none, D-426), plate to
    cathode as a sheet measures it: one hit per tube naming each working section's plate,
    a parked one left out (D-485)."""
    tubes: dict[str, list[Triode]] = {}
    for p in ctx.parts(Triode):
        if not parked(ctx.circuit, ctx.n, p):
            tubes.setdefault(p.chip, []).append(p)
    for chip, sections in tubes.items():
        floor = ctx.model(sections[0]).info.params.get("va_min")
        plates = sorted((s.ref, ctx.v(s, "P") - ctx.v(s, "K")) for s in sections)
        if floor is None or all(va >= floor for _, va in plates):
            continue
        words = [f"{ref}'s plate sits at {_q(va)}" if i == 0 else f"{ref}'s at {_q(va)}"
                 for i, (ref, va) in enumerate(plates)]  # fmt: skip
        refs = tuple(ref for ref, _ in plates)
        yield Hit(refs[0], refs=refs[1:], values={
            "tube": chip, "model": sections[0].model, "plates": " and ".join(words),
            "volts": _q(floor)})  # fmt: skip


@check("topology")
def triode_grid_leak_high(ctx: Context) -> Iterator[Hit]:
    """A grid circuit's resistance past the sheet's limit (`rg_max`, cathode bias): the
    resistance from the grid to where its DC is set, through resistors alone."""
    anchors = graph.bias_anchors(ctx.circuit, ctx.n)
    for p in ctx.parts(Triode):
        limit = ctx.model(p).info.ratings.get("rg_max")
        grid = ctx.net(p, "G")
        if limit is None or grid not in ctx.biased:
            continue  # no grid leak at all: triode-grid-unbiased says so
        ohms = graph.ohms_between(ctx.circuit, ctx.n, [grid], anchors - {grid})
        if limit < ohms < float("inf"):
            yield Hit(p.ref, (grid,), {"ohms": format_quantity(ohms, "Ω"),
                                       "limit": format_quantity(limit, "Ω"),
                                       "model": p.model})  # fmt: skip


def _heater_words(volts: float, tap: bool) -> dict[str, str]:
    """heater-over-voltage's sentences for a heater with a centre tap (a 12AX7's: 6.3 V a
    half, or 12.6 V across) or without one (an ECC88's one filament, D-482)."""
    rated, both = _q(volts), _q(2 * volts)
    if not tap:
        return {
            "across": "its heater",
            "made": f"The heater is one filament made for {rated}, give or take a tenth "
                    "(pin 9 is the screen between its two systems, not a centre tap).",
            "usually": "There's no 12.6 V wiring for this tube.",
            "wire": f"Feed pins 4 and 5 from a {rated} supply: drop the supply to it with a "
                    "regulator, or put two of these heaters in series across 12.6 V.",
        }  # fmt: skip
    return {
        "across": "a heater half",
        "made": f"Each half of the heater is made for {rated}, give or take a tenth.",
        "usually": f"Usually the heater is wired for {rated} (pins 4 and 5 joined against 9) "
                   f"on a supply that wants the {both} wiring.",
        "wire": f"For a {both} supply, wire the heater across pins 4 and 5 and leave pin 9 "
                f"open; for {rated}, join pins 4 and 5 and feed pin 9. Or drop the supply to "
                "it with a regulator.",
    }  # fmt: skip


@check("operating_point")
def heater_over_voltage(ctx: Context) -> Iterator[Hit]:
    """A heater half with more than its sheet's voltage plus `HEATER_TOLERANCE`: wired for
    6.3 V on a 12 V supply. Under it is a design choice (a 12.6 V heater on 9 V)."""
    for p in ctx.parts(Heater):
        model = ctx.model(p)
        rated = model.info.ratings["heater_v"]
        halves = (
            [ctx.v(p, "F1") - ctx.v(p, "CT"), ctx.v(p, "CT") - ctx.v(p, "F2")]
            if model.heater_tap
            else [ctx.v(p, "F1") - ctx.v(p, "F2")]  # one filament (D-482)
        )
        worst = max(abs(h) for h in halves)
        if worst > rated * (1 + HEATER_TOLERANCE):
            yield Hit(p.ref, values={"volts": _q(worst), "rated": _q(rated), "model": p.model,
                                     **_heater_words(rated, model.heater_tap)})  # fmt: skip


@check("operating_point")
def high_voltage(ctx: Context) -> Iterator[Hit]:
    """A net more than `SAFE_DC` from ground at rest: one problem for the circuit, naming
    the highest. The app shows it as a banner too (D-429)."""
    assert ctx.op is not None
    found = {n: v for n, v in ctx.op.voltages.items() if n in ctx.n.members}
    if not found:
        return
    net = max(found, key=lambda n: abs(found[n]))
    if abs(found[net]) > SAFE_DC:
        yield Hit(None, (net,), {"net": net, "volts": _q(abs(found[net])),
                                 "limit": _q(SAFE_DC)})  # fmt: skip


# IPC-2221B Table 6-1, B2 (bare outer copper, sea level to 3050 m), peak volts → mm: the
# rows past 150 V, then 0.005 mm a volt past 500 (D-449)
STRIP_CLEARANCE = ((300.0, 1.25), (500.0, 2.5))
CLEARANCE_FROM = 150.0  # the row where B2 first rises past 0.6 mm


def clearance_mm(volts: float) -> float:
    """IPC-2221B's B2 clearance for `volts` (over `CLEARANCE_FROM`) between bare copper."""
    for top, mm in STRIP_CLEARANCE:
        if volts <= top:
            return mm
    return STRIP_CLEARANCE[-1][1] + 0.005 * (volts - STRIP_CLEARANCE[-1][0])


BOARD_CHECKS = frozenset({"strips_too_close"})  # the checks that read a board (D-478)


@check("operating_point")
def strips_too_close(ctx: Context) -> Iterator[Hit]:
    """Two nets more than `CLEARANCE_FROM` apart at rest on neighbouring strips of the
    board (`strip_neighbours`): only the gap between strips parts them (D-449)."""
    assert ctx.op is not None
    board = ctx.circuit.board(ctx.showing)
    if board is None or ctx.table is None:
        return
    # imported here: the board check imports export, which imports this module
    from solum.stripboard.check import read_layout, strip_neighbours

    try:
        r = read_layout(board.layout(), ctx.circuit, ctx.models, ctx.table)
    except (BoardError, ModelError, ValueError):
        return  # a board the board view refuses: its own faults say why
    volts = ctx.op.voltages
    for (a, b), (top, bottom) in strip_neighbours(r).items():
        if a not in volts or b not in volts:
            continue
        apart = abs(volts[a] - volts[b])
        if apart > CLEARANCE_FROM:
            where = f"{hole_name(top)} and {hole_name(bottom)}"
            yield Hit(None, (a, b), {"a": a, "b": b, "volts": _q(apart), "where": where,
                                     "mm": f"{clearance_mm(apart):g} mm"})  # fmt: skip


BLEED_SECONDS = 60.0  # a high-voltage capacitor should fall below `SAFE_DC` this soon (D-429)


@check("operating_point")
def bleeder_missing(ctx: Context) -> Iterator[Hit]:
    """A capacitor charged past `SAFE_DC` that its resistors don't drain below it within
    `BLEED_SECONDS` once the power is off: the time R·C·ln(V / 60 V), R the resistance
    across it through resistors alone (a bleeder, a divider, a plate resistor's path)."""
    for p in ctx.parts(Capacitor):
        across = abs(ctx.v(p, "1") - ctx.v(p, "2"))
        if across <= SAFE_DC:
            continue
        a, b = ctx.net(p, "1"), ctx.net(p, "2")
        ohms = graph.ohms_between(ctx.circuit, ctx.n, [a], [b])
        seconds = ohms * parse_value(p.value) * math.log(across / SAFE_DC)
        if seconds > BLEED_SECONDS:
            held = "for good" if ohms == float("inf") else f"for {seconds:.0f} s"
            yield Hit(p.ref, values={"volts": _q(across), "held": held, "limit": _q(SAFE_DC),
                                     "advice": _bleeder(across, parse_value(p.value))})  # fmt: skip


def _bleeder(volts: float, farads: float) -> str:
    """A bleeder for `farads` charged to `volts`: the largest E6 value that brings it under
    `SAFE_DC` in half `BLEED_SECONDS` (the least heat), its power, and how many in series
    keep each under a resistor's working voltage (`RESISTOR_MAX_V`)."""
    most = BLEED_SECONDS / 2 / (farads * math.log(volts / SAFE_DC))
    ohms = series_values(1e3, max(most, 1e3), "E6")[-1]
    watts = format_quantity(volts * volts / ohms, "W")
    split = math.ceil(volts / RESISTOR_MAX_V)
    each = (f"; {split} in series adding up to it, so each has under {_q(RESISTOR_MAX_V)}"
            if split > 1 else "")  # fmt: skip
    return f"{format_quantity(ohms, 'Ω')} ({watts} at {_q(volts)}{each})"


def _q(volts: float) -> str:
    """`250 V`: volts as the high-voltage rules word them."""
    return format_quantity(volts, "V")
