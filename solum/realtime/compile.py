"""A circuit as the element list solum-engine plays (`engine/README.md`, D-1004).

Reads the elements `solum.netlist` writes, the one owner of circuit → elements, and their
cards. What the engine can't play is refused by part, all of it at once. Not carried over from
a card: transit times (but a transistor's at rest), temperature, a diode's recombination and
high-current figures, a substrate; `solum.realtime.check` measures what that costs.
"""

import math
from collections import Counter
from collections.abc import Mapping
from dataclasses import dataclass, field, replace

from solum.circuit.boost import boost_wiring
from solum.circuit.chips import left_out
from solum.circuit.connectivity import connect
from solum.circuit.pot import pot_resistances
from solum.circuit.schema import (
    Bjt,
    ChargePump,
    Circuit,
    Diode,
    HvModule,
    Inverter,
    Jfet,
    Led,
    Mc34063,
    Mosfet,
    Opamp,
    Ota,
    Part,
    Pot,
    Regulator,
    Switch,
    Timer,
    Triode,
)
from solum.circuit.timer import timer_wiring
from solum.models import Model, ModelCard, ModelLibrary, parse_model_cards
from solum.netlist import Ac, contact_ohms, element_name, generate_netlist, spice_number
from solum.realtime.cards import (
    THERMAL_VOLTS,
    OpampNumbers,
    Subcircuit,
    Unreadable,
    macromodel,
    numbers,
    own_opamp,
    own_ota,
    subcircuit,
)
from solum.realtime.straight import Line, straight_line
from solum.units import parse_spice_number, parse_value

# chips that only make a supply: the netlist has each averaged, and the engine plays that as the
# straight line it is at rest (D-1011)
_SUPPLY_CHIPS = ChargePump | HvModule | Mc34063 | Regulator | Timer
_STEEPEST = 40.0  # a junction's exponent at rest is held to this
# a transistor with less than either keeps its capacitances as they rest: silicon, at a few
# picofarads. Germanium's hundreds bend a Fuzz Face's sound as they move (D-1007)
_MOVING_FARADS, _MOVING_SECONDS = 50e-12, 20e-9


@dataclass(frozen=True)
class Refusal:
    """Why a part can't be played live, in plain English (`ref` None: no one part)."""

    ref: str | None
    text: str


class NotPlayable(ValueError):
    """The engine can't play this circuit: `reasons`, one a part."""

    def __init__(self, reasons: tuple[Refusal, ...]) -> None:
        super().__init__(" ".join(r.text for r in reasons))
        self.reasons = reasons


@dataclass(frozen=True)
class ElementList:
    text: str
    nodes: Mapping[str, str]  # net name → the list's node
    parts: Mapping[str, str] = field(default_factory=dict)  # an element's name → its part's ref


def knob_ohms(circuit: Circuit) -> dict[str, float]:
    """What a hand can change, by its resistors' names in the element list: each pot's two at
    its rotation, and a switch's contacts at its position (D-1024). The names are the engine's
    knobs, the ohms what one turned or thrown hands it."""
    out: dict[str, float] = {}
    skipped = left_out(circuit, connect(circuit))
    for p in circuit.parts:
        if p.ref in skipped:
            continue
        if isinstance(p, Pot):
            halves = pot_resistances(parse_value(p.value), p.rotation, p.taper)
            out |= {element_name("R", p.ref, s): r for s, r in zip("ab", halves, strict=True)}
        elif isinstance(p, Switch):
            out |= contact_ohms(p)
    return out


def compile_circuit(
    circuit: Circuit, models: ModelLibrary, rest: Mapping[str, float]
) -> ElementList:
    """The element list of `circuit`, its bias trimmers solved already. `rest`: each net's
    volts with no signal, where junction capacitances are taken. Raises `NotPlayable`, or
    `NetlistError` for a circuit no simulator can run."""
    netlist = generate_netlist(circuit, models, Ac())
    volts = {node: rest[net] for net, node in netlist.nodes.items() if net in rest}
    cards = {c.name.lower(): c for c in parse_model_cards(netlist.text)}
    writer = _Writer(circuit, models, volts | {"0": 0.0}, cards)
    writer.supply = sum(
        abs(_source(e.tokens)[0]) for e in netlist.elements if e.tokens[0][0].upper() == "V"
    )
    ends = Counter(node for e in netlist.elements for node in set(e.tokens[1:]))
    writer.alone = {node for node, count in ends.items() if count == 1}
    refused: dict[str | None, Refusal] = {}
    parts: dict[str, str] = {}
    for element in netlist.elements:
        if element.ref in refused:
            continue
        written = len(writer.lines)
        if why := writer.write(element.ref, element.tokens):
            refused[element.ref] = Refusal(element.ref, why)
        elif element.ref:
            parts |= dict.fromkeys((x.split()[1] for x in writer.lines[written:]), element.ref)
    if refused:
        raise NotPlayable(tuple(refused.values()))
    return ElementList("\n".join(writer.lines) + "\n", netlist.nodes, parts)


def _boost_switches(circuit: Circuit) -> set[str]:
    """The MOSFETs that boost converters switch. Averaged, a boost never does (D-444, D-455):
    its MOSFET stays off."""
    nets = connect(circuit)
    timers = [timer_wiring(circuit, nets, p).switch for p in circuit.parts if isinstance(p, Timer)]
    boosts = [
        boost_wiring(circuit, nets, p).switch for p in circuit.parts if isinstance(p, Mc34063)
    ]
    return {switch.ref for switch in (*timers, *boosts) if switch}


@dataclass(frozen=True)
class _DiodeLine:
    """A diode; `twin`: a second one back to back with it, sharing its port."""

    name: str
    anode: str
    cathode: str
    card: ModelCard
    values: tuple[float, float, float]  # IS, N, RS
    farads: float
    twin: bool = False

    def text(self) -> str:
        numbers = [spice_number(x) for x in (*self.values, self.farads)]
        return " ".join(["D", self.name, self.anode, self.cathode, *numbers, str(int(self.twin))])


class _Writer:
    def __init__(self, circuit: Circuit, models: ModelLibrary, volts: Mapping[str, float],
                 cards: Mapping[str, ModelCard]) -> None:  # fmt: skip
        self.circuit, self.models, self.volts, self.cards = circuit, models, volts, cards
        self.supply = 0.0  # volts: every source in the circuit added up
        self.alone: set[str] = set()  # nodes with one pin on them
        self.switches = _boost_switches(circuit)
        # a node a formula holds (one inside a supply chip) → its volts from this other node
        self.held: dict[str, tuple[str, Line]] = {}
        self.lines: list[str] = []
        self.diodes: dict[int, _DiodeLine] = {}  # line number → a diode still without a twin

    def write(self, ref: str | None, words: tuple[str, ...]) -> str | None:
        """The line for one netlist element of part `ref`; why not, when it can't be."""
        part = self.circuit.part(ref) if ref else None
        if ref in self.switches and words[0][0].upper() == "M":
            return None
        try:
            if words[0][0].upper() == "X":
                assert part is not None
                self._subcircuit(part, words)
            elif isinstance(part, _SUPPLY_CHIPS):
                self._supply_chip(words)
            else:
                self._element(words, self.cards)
        except Unreadable as err:
            model = getattr(part, "model", None)
            using = f"{ref} uses {model}: {err}" if model else f"{ref or words[0]}: {err}"
            return f"{using}, which the live engine can't play."
        return None

    def _add(self, *items: str | float) -> None:
        self.lines.append(" ".join(x if isinstance(x, str) else spice_number(x) for x in items))

    def _across(self, a: str, b: str) -> float:
        """Volts from `a` to `b` at rest; 0 where the operating point doesn't say (a node
        inside a part)."""
        return self.volts[a] - self.volts[b] if a in self.volts and b in self.volts else 0.0

    # ---- plain elements ----

    def _element(self, words: tuple[str, ...], cards: Mapping[str, ModelCard]) -> None:
        name, kind = words[0], words[0][0].upper()
        match kind:
            case "R" | "C" | "L":
                self._add(kind, name, *words[1:3], parse_spice_number(words[3]))
            case "V":
                self._add("V", name, *words[1:3], *_source(words))
            case "I":
                self._add("I", name, *words[1:3], _source(words)[0])
            case "D":
                self._diode(name, words[1], words[2], cards[words[3].lower()])
            case "Q":
                self._bjt(words[:4], cards[words[4].lower()])
            case "J":
                self._jfet(words[:4], cards[words[4].lower()])
            case "M":
                self._mosfet(words, cards)
            case _:
                raise Unreadable("a card with formulas in it")

    # ---- supply chips ----

    def _supply_chip(self, words: tuple[str, ...]) -> None:
        """An element of an averaged supply chip: its formulas as straight lines, the nodes
        they hold folded into what looks at them."""
        name, a, b = words[:3]
        if name[0].upper() == "B":
            kind, _, formula = " ".join(words[3:]).partition("=")
            line = straight_line(formula.strip("{}"), self._line_of)
            if kind.upper() == "V":
                self.held[a] = b, line
            else:
                self._current(name, a, b, line)
        elif a in self.held:  # the resistor behind a held node: the same current as
            assert name[0].upper() == "R"  # this resistor and a source beside it
            beside, line = self.held[a]
            ohms = parse_spice_number(words[3])
            self._add("R", name, beside, b, ohms)
            self._current(f"{name}_held", beside, b, line.through(line.value / ohms, 1 / ohms))
        else:
            self._element(words, self.cards)

    def _line_of(self, node: str) -> Line:
        if node in self.held:
            beside, line = self.held[node]
            return self._line_of(beside) + line
        if node == "0":
            return Line(0.0)
        # one inside a chip (a pump's own output) isn't known at rest: only where a formula is
        # straight anyway
        return Line(self.volts.get(node, 0.0), {node: 1.0})

    def _current(self, name: str, a: str, b: str, line: Line) -> None:
        """A current from `a` to `b` that follows other nodes' volts."""
        rest = {n: self.volts.get(n, 0.0) for n in line.slopes}
        self._add("I", name, a, b, line.constant(rest))
        for n, slope in line.slopes.items():
            if slope:
                self._add("G", f"{name}_{n}", a, b, n, "0", slope)

    # ---- devices of their own ----

    def _subcircuit(self, part: Part, words: tuple[str, ...]) -> None:
        name, *nodes, _ = words
        assert isinstance(part, Opamp | Inverter | Ota | Triode | Diode | Led | Bjt | Jfet | Mosfet)
        model = self.models.get(part.model)
        if isinstance(part, Opamp):
            self._opamp(name, dict(zip(model.info.pins, nodes, strict=True)), model)
        elif isinstance(part, Ota):
            self._ota(name, dict(zip(model.info.pins, nodes, strict=True)), model)
        elif isinstance(part, Inverter):
            self._inverter(name, dict(zip(model.info.pins, nodes, strict=True)), model)
        elif isinstance(part, Triode):
            self._triode(name, dict(zip(model.info.pins, nodes, strict=True)), model)
        else:
            self._opened(name, nodes, subcircuit(model))

    def _inverter(self, name: str, pins: Mapping[str, str], model: Model) -> None:
        """Its transistors and its input's diode. Its output never leaves its supply, so the
        diodes that would stop it there are only their capacitance."""
        high, low = pins["V+"], pins["V-"]
        if pins["in"] in (high, low) and pins["out"] in self.alone:  # a spare
            return
        sub = subcircuit(model)
        ends = dict(zip(model.info.pins, sub.nodes, strict=True))
        supply = {ends["V+"], ends["V-"]}
        sub.elements = [e for e in sub.elements if e[0][0] != "d" or set(e[1:3]) != supply]
        self._opened(name, list(pins.values()), sub, body_diodes=False)

    def _opened(
        self, name: str, nodes: list[str], sub: Subcircuit, body_diodes: bool = True
    ) -> None:
        """A subcircuit of plain elements (a zener's diodes and source), each on its own."""
        outside = dict(zip(sub.nodes, nodes, strict=True)) | {"0": "0"}
        cards = {k: replace(c, name=f"{name}.{k}") for k, c in sub.models.items()}
        for inner, *words in sub.elements:
            count = 3 if inner[0] in "qjm" else 2
            placed = [outside.get(n, f"{name}.{n}".lower()) for n in words[:count]]
            opened = (f"{inner[0]}{name}_{inner}", *placed, *words[count:])
            if inner[0] == "m":
                self._mosfet(opened, cards, body_diodes)
            else:
                self._element(opened, cards)

    # ---- devices ----

    def _diode(self, name: str, anode: str, cathode: str, card: ModelCard) -> None:
        k = numbers(card)
        _level_one(k)
        breakdown = k.get("bv", math.inf)
        # a boost makes more than the sources give: a plate halfway up it swings to twice its rest
        most = max(self.supply, -2 * self._across(anode, cathode))
        # an LED's card gives its sheet's reverse limit, which nobody designs to reach
        if breakdown <= most and not self._is_led(name):
            raise Unreadable(f"a diode that breaks down at {breakdown:g} V")
        farads = _junction(k.get("cjo", 0.0), k.get("vj", 1.0), k.get("m", 0.5),
                           k.get("fc", 0.5), self._across(anode, cathode))  # fmt: skip
        values = (k.get("is", 1e-14), k.get("n", 1.0), k.get("rs", 0.0))
        new = _DiodeLine(name, anode, cathode, card, values, farads)
        for at, other in self.diodes.items():
            if (other.anode, other.cathode, other.card) == (cathode, anode, card):
                pair = replace(other, farads=other.farads + farads, twin=True)
                self.lines[at] = pair.text()
                del self.diodes[at]
                return
        self.diodes[len(self.lines)] = new
        self.lines.append(new.text())

    def _is_led(self, name: str) -> bool:
        leds = (p.ref for p in self.circuit.parts if isinstance(p, Led))
        return name in {element_name("D", ref) for ref in leds}

    def _bjt(self, words: tuple[str, ...], card: ModelCard) -> None:
        name, c, b, e = words
        k = numbers(card)
        _level_one(k)
        sign = -1 if card.type == "PNP" else 1
        vbe, vbc = sign * self._across(b, e), sign * self._across(b, c)
        saturation, forward = k.get("is", 1e-16), k.get("nf", 1.0) * THERMAL_VOLTS
        fc = k.get("fc", 0.5)
        emitter = k.get("cje", 0.0), k.get("vje", 0.75), k.get("mje", 0.33)
        collector = k.get("cjc", 0.0), k.get("vjc", 0.75), k.get("mjc", 0.33)
        transit = k.get("tf", 0.0)
        moves = max(emitter[0], collector[0]) > _MOVING_FARADS or transit > _MOVING_SECONDS
        cbe = _junction(*emitter, fc, vbe)
        cbe += transit * saturation / forward * math.exp(min(vbe / forward, _STEEPEST))
        cbc = _junction(*collector, fc, vbc)
        over = [1 / k[x] if k.get(x) else 0.0 for x in ("vaf", "var", "ikf", "ikr")]
        self._add(
            "Q", name, c, b, e, sign, saturation, k.get("nf", 1.0), k.get("nr", 1.0),
            k.get("bf", 100.0), k.get("br", 1.0), k.get("ise", 0.0), k.get("ne", 1.5),
            k.get("isc", 0.0), k.get("nc", 2.0), *over, k.get("nkf", 0.5), k.get("re", 0.0),
            k.get("rc", 0.0), k.get("rb", 0.0), cbe, cbc,
            moves * emitter[0], *emitter[1:], moves * collector[0], *collector[1:], fc,
            moves * transit,
        )  # fmt: skip

    def _jfet(self, words: tuple[str, ...], card: ModelCard) -> None:
        name, d, g, s = words
        k = numbers(card)
        _level_one(k)
        if k.get("b", 1.0) != 1.0 or k.get("n", 1.0) != 1.0:
            raise Unreadable("a JFET card with a B or an N of its own")
        sign = -1 if card.type == "PJF" else 1
        pb, fc = k.get("pb", 1.0), k.get("fc", 0.5)
        cgs, cgd = (
            _junction(k.get(name, 0.0), pb, 0.5, fc, sign * self._across(g, other))
            for name, other in (("cgs", s), ("cgd", d))
        )
        self._add("J", name, d, g, s, sign, k.get("vto", -2.0), k.get("beta", 1e-4),
                  k.get("lambda", 0.0), k.get("is", 1e-14), k.get("rd", 0.0), k.get("rs", 0.0),
                  cgs, cgd)  # fmt: skip

    def _mosfet(
        self, words: tuple[str, ...], cards: Mapping[str, ModelCard], body_diode: bool = True
    ) -> None:
        """ngspice's VDMOS, its own defaults where the card is silent. `body_diode`: whether it
        may conduct; its capacitance is there either way."""
        name, d, g, s, model, *more = words
        card = cards.get(model.lower())
        if card is None or card.type != "VDMOS" or more:
            raise Unreadable("a MOSFET card of another kind than VDMOS")
        k = numbers(card)
        if "rq" in k and "vq" in k:
            raise Unreadable("a MOSFET card with quasi-saturation (RQ and VQ)")
        sign = -1 if "pchan" in card.params else 1
        farads = k.get("cgdmin", 2e-11), k.get("cgdmax", 2e-9), k.get("a", 1.0)
        self._add(
            "M", name, d, g, s, sign, k.get("vto", 3.0 * sign), k.get("kp", 25.0 + 10 * sign),
            k.get("lambda", 0.0), k.get("theta", 0.0), k.get("ksubthres", 0.1),
            k.get("subshift", 0.0), k.get("mtriode", 1.0), k.get("rd", 0.0), k.get("rs", 0.0),
            k.get("rg", 0.0), k.get("cgs", 1.4e-9),
            _gate_drain(*farads, sign * self._across(g, d)), *farads,
        )  # fmt: skip
        if k.get("rds"):
            self._add("R", f"R{name}ds", d, s, k["rds"])
        ends = (s, d) if sign > 0 else (d, s)
        junction = {"cjo": 5e-10, "vj": 0.8} | {
            x: k[x] for x in ("is", "n", "bv", "cjo", "vj", "m", "fc") if x in k
        }
        if body_diode:
            said = {x: str(v) for x, v in junction.items()} | {"rs": str(k.get("rb", 0.0))}
            self._diode(f"D{name}", *ends, ModelCard(f"{card.name}.body", "D", said))
        else:
            volts = self._across(*ends)
            resting = _junction(junction["cjo"], junction["vj"], junction.get("m", 0.5),
                                junction.get("fc", 0.5), volts)  # fmt: skip
            self._add("C", f"C{name}", *ends, resting)

    def _triode(self, name: str, pins: Mapping[str, str], model: Model) -> None:
        k = model.info.params
        if "Gg" not in k:
            raise Unreadable("a tube model that isn't one of ours")
        high = [k[x] for x in ("G", "mu", "gamma", "C")]
        low = [k.get(f"{x}_lo", h) for x, h in zip(("G", "mu", "gamma", "C"), high, strict=True)]
        self._add("T", name, pins["P"], pins["G"], pins["K"], *high, k["Gg"], k["xi"], k["Cg"],
                  *low, k.get("Vx", 1.0), k["cgk"], k["cga"], k["cak"])  # fmt: skip

    def _opamp(self, name: str, pins: Mapping[str, str], model: Model) -> None:
        params = model.info.params
        o = own_opamp(params) if "i_max" in params else macromodel(subcircuit(model))
        ends = [pins[p] for p in ("+", "-", "V+", "V-", "out")]
        half = self._across(pins["V+"], pins["V-"]) / 2
        if o.input_diode:
            card = replace(o.input_diode, name=f"{name}.{o.input_diode.name}")
            self._diode(f"D{name}", pins["+"], pins["-"], card)
            self._diode(f"D{name}_back", pins["-"], pins["+"], card)
        if o.rail_diode:
            card = replace(o.rail_diode, name=f"{name}.{o.rail_diode.name}")
            for i in ("+", "-"):
                self._diode(f"D{name}{i}high", pins[i], pins["V+"], card)
                self._diode(f"D{name}{i}low", pins["V-"], pins[i], card)
        if (output := o.class_b) is not None:
            high, low, out = ends[2:]
            base, sink = (f"{name}.{n}".lower() for n in ("b2", "s"))
            self._bjt((f"Q{name}up", high, base, out), output.up)
            self._bjt((f"Q{name}dn", low, base, out), output.down)
            self._bjt((f"Q{name}sk", out, sink, low), output.sink)
            self._add("V", f"V{name}sk", sink, low, output.sink_vbe, 0)
            ends[-1] = base
        if (stage := o.second) is not None:
            inside = [pins.get(p, f"{name}.{p}".lower()) for p in ("comp1", "comp2")]
            self._add("P", name, *ends, *inside, o.siemens, o.most_amps,
                      stage.first_ohms, stage.second_ohms, stage.siemens, stage.clamp_amps,
                      stage.clamp_emission, *_opamp_ends(o, half))  # fmt: skip
            if stage.farads:
                self._add("C", f"C{name}", *inside, stage.farads)
        else:
            self._add("O", name, *ends, o.siemens, o.most_amps, o.gain_ohms, o.gain_farads,
                      *_opamp_ends(o, half))  # fmt: skip

    def _ota(self, name: str, pins: Mapping[str, str], model: Model) -> None:
        k = model.info.params
        if "bias_is" not in k:
            raise Unreadable("an OTA model that isn't one of ours")
        if "dbias" in pins:
            self._ota_extras(name, pins, k)
        if pins["iabc"] in self.alone:  # no current into it, none out: a spare
            return
        o = own_ota(k, self._across(pins["iabc"], pins["V-"]))
        plus, minus, high, low, out = (pins[p] for p in ("+", "-", "V+", "V-", "out"))
        inputs = (self._across(plus, low) + self._across(minus, low)) / 2
        if not k["cm_neg"] < inputs < self._across(high, low) - k["cm_pos"]:
            raise Unreadable("inputs that rest outside the range they work in")
        # where the rest of the circuit holds the output past its swing, that half of it is off
        source = self._across(high, out) > o.headroom_high
        sink = self._across(out, low) > o.headroom_low
        self._add("A", name, plus, minus, high, low, out, pins["iabc"], *o.bias, o.loss,
                  o.supply_share, int(source), int(sink), source * o.headroom_high,
                  sink * o.headroom_low, self._across(high, low) / 2)  # fmt: skip
        if o.output_siemens:  # to halfway between its supplies
            for rail in (high, low):
                self._add("R", f"R{name}{rail}", out, rail, 2 / o.output_siemens)
        self._add("C", f"C{name}out", out, low, k["c_out"])
        self._add("C", f"C{name}through", minus, out, k["c_through"])
        for i in ("+", "-"):
            self._add("C", f"C{name}{i}", pins[i], low, k["c_in"])

    def _ota_extras(self, name: str, pins: Mapping[str, str], k: Mapping[str, float]) -> None:
        """An LM13700's linearising diodes and its buffer, those that are wired."""
        junction = {"is": str(k["junction_is"])}
        if pins["dbias"] not in self.alone:
            card = ModelCard(f"{name}.dlin", "D", junction)
            for i in ("+", "-"):
                self._diode(f"D{name}{i}", pins["dbias"], pins[i], card)
        if self.alone.isdisjoint((pins["bufin"], pins["bufout"])):
            card = ModelCard("qbuf", "NPN", junction | {"bf": str(k["buffer_bf"])})
            middle = f"{name}.q13b".lower()
            self._bjt((f"Q{name}12", pins["V+"], pins["bufin"], middle), card)
            self._bjt((f"Q{name}13", pins["V+"], middle, pins["bufout"]), card)


def _opamp_ends(o: OpampNumbers, half_supply: float) -> tuple[str | float, ...]:
    """What both op-amp elements end with."""
    return (o.headroom_high, o.headroom_low, o.output_ohms, o.supply_amps, o.bias_amps,
            o.across_supply_ohms, half_supply, o.knee, o.tail_amps, o.input_kind)  # fmt: skip


def _level_one(card: Mapping[str, float]) -> None:
    if card.get("level", 1.0) != 1.0:
        raise Unreadable(f"a level {card['level']:g} card")


def _source(words: tuple[str, ...]) -> tuple[float, float]:
    """A source's DC, and how much of the guitar it carries (its AC): `DC 0 AC 1`, or a
    bare number."""
    said = " ".join(words[3:]).upper().split()
    values = dict(zip(said[::2], said[1::2], strict=True)) if len(said) > 1 else {"DC": said[0]}
    return parse_spice_number(values.get("DC", "0")), parse_spice_number(values.get("AC", "0"))


def _gate_drain(least: float, most: float, bend: float, volts: float) -> float:
    """A VDMOS's gate-drain capacitance with its gate `volts` over its drain."""
    swing = (most - least) / (1 + math.pi / 2)
    x = bend * volts
    return most - swing + swing * (math.tanh(x) if x > 0 else math.atan(x))


def _junction(farads: float, potential: float, grading: float, fc: float, volts: float) -> float:
    """A junction's capacitance at `volts` forward, as ngspice has it: a straight line past
    `fc` of its potential."""
    if volts < fc * potential:
        return farads * math.pow(1 - volts / potential, -grading)
    slope = 1 - fc * (1 + grading) + grading * volts / potential
    return farads * slope * math.pow(1 - fc, -1 - grading)
