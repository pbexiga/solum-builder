"""Numbers read out of SPICE cards for solum-engine (D-1004): what's in a subcircuit, and an
op-amp macromodel (Boyle's, as TI's 1989 cards and most since have it) as the engine's
op-amp. Our own op-amps and triodes keep their numbers in their records (`params`)."""

import math
from collections.abc import Mapping
from dataclasses import dataclass, field

from solum.models import Model, ModelCard, logical_lines, parse_model_line
from solum.units import parse_spice_number

THERMAL_VOLTS = 0.025864926  # kT/q at 27 °C, ngspice's

# parameters ngspice takes under a second name
_ALIASES = {
    "cj0": "cjo", "pb": "vj", "mj": "m", "vt0": "vto", "va": "vaf", "vb": "var", "ik": "ikf",
    "pe": "vje", "me": "mje", "pc": "vjc", "mc": "mjc", "vth0": "vto",
}  # fmt: skip


class Unreadable(ValueError):
    """A card that isn't of a shape the engine knows; the message says what's in the way."""


def numbers(card: ModelCard) -> dict[str, float]:
    """A `.model` card's parameters as numbers, each under one name."""
    own = {} if card.type in ("NJF", "PJF") else _ALIASES  # a JFET's PB is its own
    return {
        own.get(k, "vto" if k == "vt0" else k): parse_spice_number(v)
        for k, v in card.params.items()
        if v
    }


@dataclass
class Subcircuit:
    """A `.subckt`, its names in lower case: its nodes, its element lines as words, the
    `.model` cards and subcircuits defined inside."""

    nodes: tuple[str, ...]
    elements: list[tuple[str, ...]] = field(default_factory=list)
    models: dict[str, ModelCard] = field(default_factory=dict)
    inner: dict[str, "Subcircuit"] = field(default_factory=dict)


def subcircuit(model: Model) -> Subcircuit:
    """The subcircuit `model` names, without the wrapper Tools → Add a model puts round it."""
    top = Subcircuit(())
    open_ = [top]
    for line in logical_lines(model.card.lower()):
        words = tuple(line.split())
        if not words or words[0].startswith("*"):
            continue
        if words[0] == ".subckt":
            if any("=" in w or w == "params:" for w in words):
                raise Unreadable("a subcircuit with parameters of its own")
            new = Subcircuit(words[2:])
            open_[-1].inner[words[1]] = new
            open_.append(new)
        elif words[0] == ".ends":
            open_.pop()
        elif words[0] == ".model":
            card = parse_model_line(line)
            open_[-1].models[card.name] = card
        elif words[0].startswith("."):
            raise Unreadable(f"a {words[0]} line")
        else:
            open_[-1].elements.append(words)
    found = top.inner.get(model.info.spice_name.lower())
    if found is None:
        raise Unreadable("no subcircuit of its name")
    return _unwrapped(found)


def _unwrapped(sub: Subcircuit) -> Subcircuit:
    """The one subcircuit `sub` holds, its nodes in the order `sub` gives its own; `sub`
    itself when it holds anything else."""
    if len(sub.elements) != 1 or sub.elements[0][0][0] != "x":
        return sub
    _, *outside, name = sub.elements[0]
    held = sub.inner.get(name)
    if held is None or len(held.nodes) != len(outside) or set(outside) != set(sub.nodes):
        return sub
    inside = dict(zip(outside, held.nodes, strict=True))
    held.nodes = tuple(inside[n] for n in sub.nodes)
    return _unwrapped(held)


@dataclass(frozen=True)
class OpampNumbers:
    """An op-amp as the engine plays it: an input stage into a gain node, clamped short of
    the rails, behind an output resistance. A maker's has `second` in the gain node's place."""

    siemens: float
    most_amps: float
    headroom_high: float
    headroom_low: float
    output_ohms: float
    supply_amps: float
    gain_ohms: float = 0.0
    gain_farads: float = 0.0
    second: "SecondStage | None" = None
    bias_amps: float = 0.0
    across_supply_ohms: float = 0.0
    knee: float = 0.0
    tail_amps: float = 0.0
    input_kind: str = "bjt"
    input_diode: ModelCard | None = None  # one each way across the inputs
    rail_diode: ModelCard | None = None  # from each input to V+, and from V- to each
    class_b: "ClassB | None" = None  # its output transistors, behind `output_ohms`


@dataclass(frozen=True)
class SecondStage:
    """A macromodel's second stage: ohms at its input and at its output, and what the first
    drives into the second (siemens). `farads` ties the two together, 0 when that's done
    outside. The clamps are diodes at the op-amp's output whose current, many times over,
    drives the stage back: `clamp_amps` is their IS times that."""

    first_ohms: float
    second_ohms: float
    siemens: float
    farads: float
    clamp_amps: float
    clamp_emission: float


@dataclass(frozen=True)
class ClassB:
    """An output with no current at rest (the LM358's, D-1009): a transistor up, one down, and
    one that always sinks, its base held at `sink_vbe` volts."""

    up: ModelCard
    down: ModelCard
    sink: ModelCard
    sink_vbe: float


def _class_b(params: Mapping[str, float]) -> ClassB | None:
    if "sink_vbe" not in params:
        return None
    junction, beta = {"is": str(params["out_is"])}, str(params["down_bf"])
    return ClassB(
        ModelCard(
            "qup", "NPN", junction | {"nf": str(params["up_nf"]), "bf": str(params["up_bf"])}
        ),
        ModelCard("qdn", "PNP", junction | {"bf": beta}),
        ModelCard("qsk", "NPN", junction | {"bf": beta}),
        params["sink_vbe"],
    )


def _junction(name: str, saturation: float | None) -> ModelCard | None:
    return None if saturation is None else ModelCard(name, "D", {"is": str(saturation)})


def own_opamp(params: Mapping[str, float]) -> OpampNumbers:
    """Our own card's op-amp, from its record (`OpAmpFit.params`)."""
    return OpampNumbers(
        siemens=params["gm"], most_amps=params["i_max"], gain_ohms=params["r1"],
        gain_farads=params["c1"], headroom_high=params["head_pos"],
        headroom_low=params["head_neg"], output_ohms=params["rout"], supply_amps=params["iq"],
        input_diode=_junction("din", params.get("input_is")),
        rail_diode=_junction("drail", params.get("rail_is")),
        class_b=_class_b(params),
    )  # fmt: skip


@dataclass(frozen=True)
class OtaNumbers:
    """An OTA as the engine plays it, at the control current it rests at. `loss`: what each
    input's base takes of that current; `supply_share`: what V+ gives V- of it, besides the
    output's."""

    bias: tuple[float, float, float]  # the bias pin's junction: IS, N, RS
    loss: float
    supply_share: float
    headroom_high: float
    headroom_low: float
    output_siemens: float


def own_ota(k: Mapping[str, float], pin_volts: float) -> OtaNumbers:
    """Our own card's OTA, from its record, its bias pin resting `pin_volts` over V-."""
    bias = k["bias_is"], k["bias_n"], k["bias_rs"]
    amps = _junction_amps(*bias, pin_volts)
    held = min(max(amps, 1e-7), 1e-3)  # the range its sheet's figures cover
    decades = math.log10(held)
    base = 10 ** (k["base_0"] + decades * (k["base_1"] + decades * k["base_2"]))
    over = math.log10(max(amps, 1e-7) / 1e-6)
    return OtaNumbers(
        bias, base / held, k["iq_share"], k["head_pos"] + over * k["head_pos_decade"],
        k["head_neg"] + over * k["head_neg_decade"], amps / k["early"],
    )  # fmt: skip


def _junction_amps(saturation: float, emission: float, ohms: float, volts: float) -> float:
    """What flows through a junction and its series resistance, by halving."""
    slope = emission * THERMAL_VOLTS
    low, high = 0.0, max(volts, 0.0)  # the junction's own share of the volts
    for _ in range(60):
        middle = (low + high) / 2
        if middle + ohms * saturation * math.expm1(middle / slope) < volts:
            low = middle
        else:
            high = middle
    return saturation * math.expm1(low / slope)


# Boyle's macromodel: every element it may have, the nodes it's wired to and what drives it.
# Inputs on 1 and 2, supplies on 3 and 4, output on 5 (6 and 7 the integrator's ends)
_COMMON = {
    "c1": "11 12", "dc": "5 53", "de": "54 5", "dlp": "90 91", "dln": "92 90", "dp": "4 3",
    "egnd": "99 0", "fb": "7 99", "ga": "6 0 11 12", "gcm": "0 6 10 99", "hlim": "90 0 vlim",
    "r2": "6 9", "ro1": "8 5", "ro2": "7 99", "rp": "3 4", "vb": "9 0", "vc": "3 53", "ve": "54 4",
    "vlim": "7 8", "vlp": "91 0", "vln": "0 92",
}  # fmt: skip
_OPTIONAL = {"c2": "6 7", "cee": "10 99", "css": "10 99", "ree": "10 99", "rss": "10 99"}
_INPUT_DIODES = {"dip": "1 2", "din": "2 1"}  # not Boyle's: ours, for a chip that has them (D-1008)
_BIPOLAR = {"q1": "11 2 13", "q2": "12 1 14", "re1": "13 10", "re2": "14 10"}
_NPN = {"iee": "10 4", "rc1": "3 11", "rc2": "3 12"}
_PNP = {"iee": "3 10", "rc1": "4 11", "rc2": "4 12"}
_NJF = {"iss": "10 4", "rd1": "3 11", "rd2": "3 12"}
_PJF = {"iss": "3 10", "rd1": "4 11", "rd2": "4 12"}
_JFETS = {"j1": "11 2 10", "j2": "12 1 10"}
_INPUTS = {"NPN": _BIPOLAR | _NPN, "PNP": _BIPOLAR | _PNP, "NJF": _JFETS | _NJF,
           "PJF": _JFETS | _PJF}  # fmt: skip
_SHAPE = "an op-amp card of another kind than the usual macromodel"


def macromodel(sub: Subcircuit) -> OpampNumbers:
    """A Boyle macromodel's op-amp. Each of its elements must be where Boyle's is, so a card
    that only looks like one is refused. Left out: the second pole its C1 makes (about
    10 MHz), the output's current limit, common-mode gain."""
    found = {words[0]: words[1:] for words in sub.elements}
    pair = next((found[n][-1] for n in ("q1", "j1") if n in found), None)
    if pair not in sub.models or (kind := sub.models[pair].type) not in _INPUTS:
        raise Unreadable(_SHAPE)
    needed = _COMMON | _INPUTS[kind]
    allowed = needed | _OPTIONAL | _INPUT_DIODES
    diodes = {found[n][-1] for n in _INPUT_DIODES if n in found}
    if (
        sub.nodes[:5] != ("1", "2", "3", "4", "5")
        or not needed.keys() <= found.keys()
        or len(diodes) > 1
        or (diodes and not _INPUT_DIODES.keys() <= found.keys())
    ):
        raise Unreadable(_SHAPE)
    for name, words in found.items():
        nodes = allowed.get(name, "").split()
        if not nodes or list(words[: len(nodes)]) != nodes:
            raise Unreadable(_SHAPE)

    def value(name: str) -> float:
        return parse_spice_number(found[name][-1])

    if found["fb"][2:9] != ("poly(5)", "vb", "vc", "ve", "vlp", "vln", "0"):
        raise Unreadable(_SHAPE)
    forward = parse_spice_number(found["fb"][9]) / value("r2")  # siemens, node 6 into 7
    device = numbers(sub.models[pair])
    if kind in ("NPN", "PNP"):
        tail, load = value("iee"), value("rc1")
        each = tail / 2 / THERMAL_VOLTS
        gain = load * each / (1 + each * value("re1"))
        base = tail / 2 / (device["bf"] + 1)
        bias, knee, input_kind = -base if kind == "PNP" else base, tail * value("re1"), "bjt"
    else:
        tail, load, beta = value("iss"), value("rd1"), device["beta"]
        gain, bias, knee, input_kind = load * math.sqrt(2 * beta * tail), 0.0, -beta, "jfet"
    most = value("ga") * load * tail
    clamp = numbers(sub.models[found["dc"][-1]])
    if "c2" not in found and sub.nodes[5:] != ("6", "7"):
        raise Unreadable(_SHAPE)
    second = SecondStage(
        first_ohms=value("r2"), second_ohms=value("ro2"), siemens=forward,
        farads=value("c2") if "c2" in found else 0.0,
        clamp_amps=abs(parse_spice_number(found["fb"][10])) * clamp["is"],
        clamp_emission=clamp.get("n", 1.0),
    )  # fmt: skip
    return OpampNumbers(
        siemens=value("ga") * gain, most_amps=most, headroom_high=value("vc"),
        headroom_low=value("ve"), output_ohms=value("ro1"), supply_amps=tail,
        second=second, bias_amps=bias, across_supply_ohms=value("rp"), knee=knee,
        tail_amps=tail, input_kind=input_kind,
        input_diode=sub.models[diodes.pop()] if diodes else None,
    )  # fmt: skip
