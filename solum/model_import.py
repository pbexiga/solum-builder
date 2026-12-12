"""Tools → Add a model (9c): a SPICE `.model` card from the user's own file, cleaned
(`clean_card`, D-029), given a quick check through the real pipeline (`model_checks`) and
saved with its record to `DATA_DIR/models/<type>/<ID>.json`. The file stays on the user's
machine. Discrete parts (diodes and LEDs, BJTs, JFETs, MOSFETs) from a `.model` card; op-amps,
MOSFETs, triodes, BJTs (a Darlington too), OTAs and CMOS inverters from a `.subckt`, with the
user's say on which node is which pin (D-195, D-441, D-481, D-501).
"""

import hashlib
import itertools
import json
import math
import multiprocessing as mp
import re
from collections.abc import Callable
from dataclasses import dataclass, replace
from datetime import date
from itertools import count
from multiprocessing.connection import Connection
from pathlib import Path
from typing import Any, Literal

from solum import model_checks, tester
from solum.model_origin import USER
from solum.models import (
    MOSFET_CARDS,
    QUANTITY_NAMES,
    QUANTITY_UNITS,
    Model,
    ModelCard,
    ModelError,
    ModelInfo,
    ModelLibrary,
    ModelType,
    Package,
    Quantity,
    Source,
    Validation,
    clean_card,
    logical_lines,
    parse_model_line,
    strip_comment,
)
from solum.sim.engine import SimEngine, SimError
from solum.units import format_quantity
from solum.words import listed

ADDED = "Tools → Add a model"
SUBCKT = "SUBCKT"  # a found card's type when it's a subcircuit
# a card's SPICE type → the part types it can be
PART_TYPES: dict[str, tuple[ModelType, ...]] = {
    "D": ("diode", "led"), "NPN": ("bjt",), "PNP": ("bjt",), "NJF": ("jfet",),
    "PJF": ("jfet",), "VDMOS": ("mosfet",), "NMOS": ("mosfet",), "PMOS": ("mosfet",),
}  # fmt: skip
# an op-amp's pins in the order its usual model gives them, and the wrapper's nodes for them
OPAMP_PINS = ("+", "-", "V+", "V-", "out")
OPAMP_NODES_MAX = 7  # an op-amp macro-model's nodes: its five, and offset-null or compensation
# a MOSFET's, D-441 (makers' cards mostly run drain, gate, source; thermal nodes after)
MOSFET_PINS = ("D", "G", "S")
# a triode's, D-481 (Koren's cards and most built on them run plate, grid, cathode)
TRIODE_PINS = ("P", "G", "K")
BJT_PINS = ("C", "B", "E")  # D-501: a transistor's, as makers' subcircuits mostly run
# an OTA's (D-501), in our stock records' order: a single's, and a dual's half's (an
# LM13700's linearising diodes' bias and its buffer, D-180)
OTA_PINS = ("+", "-", "out", "iabc", "V+", "V-")
OTA_DUAL_PINS = ("+", "-", "out", "iabc", "dbias", "bufin", "bufout", "V+", "V-")
INVERTER_PINS = ("in", "out", "V+", "V-")  # one of a CMOS hex inverter's six (D-180, D-501)
# a subcircuit part's pins, in the order its usual model gives them, and its wrapper's nodes
_SUBCKT_PINS: dict[str, tuple[tuple[str, ...], tuple[str, ...]]] = {
    "opamp": (OPAMP_PINS, ("inp", "inm", "vpos", "vneg", "out")),
    "mosfet": (MOSFET_PINS, ("d", "g", "s")),
    "triode": (TRIODE_PINS, ("p", "g", "k")),
    "bjt": (BJT_PINS, ("c", "b", "e")),
    "ota": (OTA_PINS, ("inp", "inm", "out", "iabc", "vpos", "vneg")),
    "ota2": (OTA_DUAL_PINS, ("inp", "inm", "out", "iabc", "dbias", "bufin", "bufout", "vpos",
                             "vneg")),
    "inverter": (INVERTER_PINS, ("in", "out", "vpos", "vneg")),
}  # fmt: skip
CHANNELS: dict[str, tuple[int, ...]] = {"opamp": (1, 2, 4), "ota": (1, 2), "inverter": (6,)}
# per part type, the words a node's name, or a maker's comment, uses for each pin (D-501):
# Koren's triode P G C, Duncan's A G K; a 4069's In Out Vdd Vss; the CA3080's in- in+ bias
_PIN_NAMES: dict[str, dict[str, str]] = {
    "mosfet": {"d": "D", "drain": "D", "g": "G", "gate": "G", "s": "S", "source": "S"},
    "triode": {"p": "P", "a": "P", "plate": "P", "anode": "P", "g": "G", "grid": "G",
               "k": "K", "c": "K", "cathode": "K"},
    "bjt": {"c": "C", "col": "C", "collector": "C", "b": "B", "base": "B", "e": "E",
            "emitter": "E"},
    "inverter": {"in": "in", "a": "in", "i": "in", "input": "in", "vin": "in", "out": "out",
                 "y": "out", "o": "out", "output": "out", "abar": "out", "vout": "out",
                 "vdd": "V+", "vcc": "V+", "v+": "V+", "vp": "V+", "vss": "V-", "gnd": "V-",
                 "v-": "V-", "vn": "V-", "vee": "V-"},
    "ota": {"in+": "+", "+in": "+", "inp": "+", "+": "+", "in-": "-", "-in": "-", "inn": "-",
            "inm": "-", "-": "-", "out": "out", "output": "out", "bias": "iabc", "iabc": "iabc",
            "abc": "iabc", "vcc": "V+", "v+": "V+", "vp": "V+", "vee": "V-", "v-": "V-",
            "vn": "V-", "dbias": "dbias", "diode": "dbias", "bufin": "bufin", "bufout": "bufout"},
}  # fmt: skip
# an OTA subcircuit numbered by its chip's pins (National's LM13700/NS: 1 2 3 4 5 6 7 8 11),
# each family's pin numbers as our stock record's package gives them (a unit test holds
# them to it)
NUMBERED_PINS: list[tuple[re.Pattern[str], dict[str, str]]] = [
    (re.compile(r"^LM13[67]00", re.IGNORECASE),
     {"1": "iabc", "2": "dbias", "3": "+", "4": "-", "5": "out", "6": "V-", "7": "bufin",
      "8": "bufout", "11": "V+"}),
    (re.compile(r"^(CA|LM)3080", re.IGNORECASE),
     {"2": "-", "3": "+", "4": "V-", "5": "iabc", "6": "out", "7": "V+"}),
]  # fmt: skip
# D-501: a `.subckt`'s family by its name: parts Add a model doesn't take, never guessed as
# an op-amp or a MOSFET by their nodes (logic, bridges, optocouplers, timers, regulators);
# and the OTAs and CMOS inverters it does
_LOGIC = re.compile(r"^(74|54)[A-Z]{0,6}\d|^(CD|MC1|HEF|HCF|PL)4\d{3}|^A?LVT|^ABT"
                    r"|^(N?AND|N?OR|XN?OR)\d", re.IGNORECASE)  # fmt: skip
_BRIDGE = re.compile(r"^(DB|KBP?|KBU|KBL|GBU|GBJ|GBPC|W0|DF)\d", re.IGNORECASE)
_OPTO = re.compile(r"^(4N\d\d|6N13\d|H11|PC8\d\d|TLP|MOC|CNY|IL\d|PS2\d|SFH6)", re.IGNORECASE)
_TIMER = re.compile(r"^(NE|SE|SA|NA|LM|TLC|ICM7|LMC|XR-?|MC1)?55[56]|^7555", re.IGNORECASE)
_REGULATOR = re.compile(
    r"^(LM|MC|UA|L|KA|AN)?7[89][LM]?\d\d|^(LM|LT|TL)?(317|337|1117|1085|1086|2931|2940|431)"
    r"|^(AMS|LD)1117|^REF\d|^AD(58\d|78\d)|^LM(4040|4041|336|385)", re.IGNORECASE)  # fmt: skip
# thyristors (an SCR is a pair of transistors on three nodes), transformers (Würth's 750…),
# sensors and digital pots
_OTHER = re.compile(r"^(MCR|TIC1|BT1[3-5]\d|BTA|BTB|TYN|S\d{4}[A-Z]|2N506[0-4]|C10[36])"
                    r"|^750\d{6}|^XFMR|^MPX|^X9C", re.IGNORECASE)  # fmt: skip
# comparators: not op-amps (their outputs are open-collector or logic; no comparator part)
_COMPARATOR = re.compile(r"^(LM|LP|LMV|TLC|TL|TS|MC|UA|LT|KA)?(139|239|339|393|311|111|2901|2903"
                         r"|352|372|3302|1016|1720|1011)(?!\d)", re.IGNORECASE)  # fmt: skip
_NOT_TAKEN_WORD = re.compile(r"bridge|opto|photo-?coupler|isolator|regulator|timer|transformer"
                             r"|thyristor|\bscr\b|triac|reference|comparator|multiplier"
                             r"|dc-?dc|converter", re.IGNORECASE)  # fmt: skip
_OTA_FAMILY = re.compile(r"^(CA3080|CA3280|LM3080|LM13[67]00|NE5517|AU5517)", re.IGNORECASE)
_INVERTER_FAMILY = re.compile(r"^(CD|MC1|HEF|HCF)?40(49|69)", re.IGNORECASE)
_THERMAL_NODES = {"tj", "tcase", "tc", "tamb", "temp", "thermal"}  # a power MOSFET's
# a name or comment that says tube: the words, or a small-signal triode's number (12AX7,
# 12AT7A, ECC83, E88CC, 6N2P, 6DJ8, 6922, 5751, 7025)
_TUBE_WORD = re.compile(
    r"tube|triode|valve|12A[A-Z]7|ECC\d\d|E\d\dCC|6N\d+P|6DJ8|6922|5751|7025", re.IGNORECASE
)
# the sheet's typical point to check a triode at, by family, else the 12AX7's (T1, D-481):
# past a tube's cut-off every reading is 0, and a 12AU7 at -2 V draws 30 mA
TRIODE_POINTS: list[tuple[re.Pattern[str], tuple[float, float]]] = [
    (re.compile(r"12AU7|ECC82|5814|6189", re.IGNORECASE), (250.0, -8.5)),
    (re.compile(r"ECC88|E88CC|6DJ8|6922|7308", re.IGNORECASE), (90.0, -1.3)),
]
TRIODE_POINT = (250.0, -2.0)  # the 12AX7's and the 12AT7's
# the sockets an added triode may be in, by the stock tube whose package and heater it takes
# (the ECC88's pin 9 is its screen, not a centre tap: D-482)
TRIODE_SOCKETS = {
    "12AX7": "as the 12AX7 (9-pin noval: heater 12.6 V, or 6.3 V with its centre tap)",
    "ECC88": "as the ECC88, 6DJ8, 6922 (9-pin noval: heater 6.3 V, pin 9 the screen)",
}
# the family a card's name says, to its socket: an ECC88's has no centre tap
_SOCKET_FAMILY = re.compile(r"ECC88|E88CC|6DJ8|6922|7308|6N23P|6N11", re.IGNORECASE)
# a pentode or beam tetrode, which Add a model doesn't take (D-485): the word on its
# `.subckt` line or above it (Koren's `; P G1 C G2 (PENTODE)`), a screen grid among its
# nodes (Ayumi's `A G2 G1 K`), or a power or pentode tube's number
_PENTODE_WORD = re.compile(
    r"pentode|tetrode|beam|\b(EL|EF|KT)\d\d(?!\d)|\b(6V6|6L6|6550|6AQ5|6BQ5|6CA7|5881|6P\d+P)",
    re.IGNORECASE,
)
_SCREEN_NODES = {"g2", "g3", "sg", "screen", "scr"}
STARVED = (9.0, 0.0)  # where any right triode conducts: the node-order test and the 9 V reading
# the packages an added MOSFET may say it comes in, with their legs (D-442): TO-92 parts put
# the gate in the middle and differ in which end is the drain; TO-220 power MOSFETs are
# G-D-S, the drain in the middle and on the tab
MOSFET_PACKAGES: dict[str, dict[str, int]] = {
    "TO-92 (DGS)": {"D": 1, "G": 2, "S": 3},
    "TO-92 (SGD)": {"S": 1, "G": 2, "D": 3},
    "TO-220 (GDS)": {"G": 1, "D": 2, "S": 3},
}
_PACKAGE_WORD = re.compile(r"\bTO-?(92|220)", re.IGNORECASE)
_LEGS = re.compile(r"(?<![A-Za-z])([DGS])[\s,/-]*([DGS])[\s,/-]*([DGS])(?![A-Za-z])")
_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,39}$")


@dataclass(frozen=True)
class ImportKind:
    """A kind of part Add a model takes (D-485): its name, what the file must hold for it,
    what the dialog asks, and how a refusal names it as looked for."""

    name: str
    holds: str
    asked: str
    looked: str


# what can be imported, said once: the dialog's list, the refusal and the guide's table
# (a unit test holds `docs/guide/models.md` to it)
IMPORT_KINDS = (
    ImportKind("Diode, LED, transistor (BJT), JFET", "a .model card (D, NPN or PNP, NJF or PJF); "
         "for a transistor, a .subckt with collector, base and emitter too (one or two inside: a "
         "Darlington)", "which part it is, and for a .subckt NPN or PNP",
         "a diode, LED, transistor or JFET .model card, or a transistor .subckt"),
    ImportKind("MOSFET", "a .model card (VDMOS, NMOS or PMOS), or a .subckt with drain, gate and "
         "source", "its package, and for a .subckt its channel",
         "a MOSFET .model card or .subckt"),
    ImportKind("Op-amp", "a .subckt with +, −, V+, V− and out", "single, dual or quad",
         "an op-amp .subckt"),
    ImportKind("Triode", "a .subckt with plate, grid and cathode (Koren's and most published tube "
         "models)", "its socket, its sheet's ratings and where to check it",
         "a triode .subckt"),
    ImportKind("OTA", "a .subckt with +, −, out, bias current in, V+ and V− (a dual's half: "
         "its diode bias and buffer too)", "single or dual", "an OTA .subckt"),
    ImportKind("CMOS inverter", "a .subckt of one inverter with in, out, V+ and V− (a 4049 or "
         "4069)", "nothing more: six to a package", "a CMOS inverter .subckt"),
)  # fmt: skip
NOT_YET = ("pentodes and beam tetrodes, regulators and 555 timers (ours run from the sheet's "
           "figures), logic, optocouplers, potentiometers, transformers and inductors")  # fmt: skip
# what the quick check measures per part type: (quantity, conditions, plausible range)
_TESTER = {"vcc": tester.VCC, "rc": tester.RC, "rb": tester.RB}
CHECKS: dict[str, list[tuple[Quantity, dict[str, float], tuple[float, float]]]] = {
    "diode": [("vf", {"if": 1e-3}, (0.05, 4.0)), ("vf", {"if": 10e-3}, (0.05, 5.0))],
    "led": [("vf", {"if": 2e-3}, (1.2, 4.5)), ("vf", {"if": 20e-3}, (1.2, 5.0))],
    "bjt": [
        ("tester_hfe", _TESTER, (5.0, 3000.0)), ("iceo", _TESTER, (0.0, 2e-3)),
        ("hfe", {"ic": 1e-3, "vce": 5.0}, (5.0, 3000.0)),
        ("vbe", {"ic": 1e-3, "vce": 5.0}, (0.05, 1.0)),
    ],
    "jfet": [
        ("idss", {"vds": 10.0}, (1e-6, 1.0)), ("vp", {"vds": 10.0, "id": 1e-8}, (-15.0, 15.0)),
    ],
    # held off first: a subcircuit with its nodes in the wrong order conducts there (D-441)
    "mosfet": [
        ("id_off", {"vgs": -10.0, "vds": 10.0}, (0.0, 1e-4)),
        ("ig_off", {"vgs": -10.0, "vds": 10.0}, (0.0, 1e-4)),
        ("vgs_th", {"id": 1e-3}, (-10.0, 10.0)), ("rds_on", {"vgs": 10.0, "vds": 0.1}, (1e-3, 1e4)),
    ],
    # on a 9 V pedal's ±4.5 V; the buffer and the swing first: a wrong pin order shows there
    "opamp": [
        ("buffer_out", {"supply": 4.5, "vin": 0.5}, (0.45, 0.55)),
        ("buffer_out", {"supply": 4.5, "vin": -0.5}, (-0.55, -0.45)),
        ("swing_pos", {"supply": 4.5, "load": 10e3}, (0.0, 3.0)),
        ("swing_neg", {"supply": 4.5, "load": 10e3}, (0.0, 3.0)),
        ("aol_db", {"supply": 4.5}, (60.0, 160.0)), ("gbw", {"supply": 4.5}, (1e4, 1e9)),
    ],
    # as our stock OTAs are checked (D-501): at ±15 V and 500 µA bias, the sheets' point
    "ota": [
        ("gm", {"supply": 15.0, "iabc": 500e-6}, (1e-3, 0.05)),
        ("iout_max", {"supply": 15.0, "iabc": 500e-6}, (1e-4, 2e-3)),
    ],
    # as our CD4049UB (D-501): its switching point on a pedal's 9 V, its drive at 5 V
    "inverter": [
        ("v_switch", {"supply": 9.0}, (1.0, 8.0)),
        ("iol", {"supply": 5.0, "vout": 0.4}, (1e-4, 0.1)),
        ("ioh", {"supply": 5.0, "vout": 4.6}, (1e-4, 0.1)),
    ],
}  # fmt: skip
DARLINGTON_HFE_MAX = 1e5  # a two-transistor subcircuit's plausible gain (an MPSA13's is 5,000+)
SINGLE_SUPPLY = {"v_switch", "iol", "ioh"}  # read on one supply, not ±
# a triode's readings at a check point (its conditions are the user's), and their plausible
# ranges over small-signal triodes at their sheets' points (D-481)
TRIODE_READINGS: list[tuple[Quantity, tuple[float, float]]] = [
    ("ia", (0.05e-3, 20e-3)), ("gm", (0.3e-3, 15e-3)), ("ra", (1e3, 150e3)), ("mu", (5.0, 120.0)),
]  # fmt: skip


Measure = Callable[[Model, ModelLibrary, Quantity, dict[str, float]], float]


@dataclass(frozen=True)
class Found:
    """A `.model` card or `.subckt` in an uploaded file, and the part types it can be (the
    likeliest first). A subcircuit's `nodes` are in its order, with `comment`, the comment
    lines just above it (where makers name the pins), `guesses`, per part type the pin on
    each node ("" not connected: an op-amp's in the usual order, a MOSFET's from its nodes'
    names or the comment, else D, G, S; `_guess`), and `polarity`, a MOSFET's channel or a
    transistor's type as its inner cards say ("n" when they don't)."""

    name: str
    spice_type: str
    part_types: tuple[ModelType, ...]
    nodes: tuple[str, ...] = ()
    comment: str = ""
    guesses: dict[str, tuple[str, ...]] | None = None
    polarity: Literal["n", "p"] = "n"
    # a MOSFET's package as the comment above it gives it (`MOSFET_PACKAGES`, D-442), and
    # the line it was read from; "" when it doesn't say (then the user is asked)
    package: str = ""
    package_said: str = ""
    # a triode's: where its sheet checks it (`TRIODE_POINTS`) and its socket (`TRIODE_SOCKETS`)
    point: tuple[float, float] = TRIODE_POINT
    socket: str = "12AX7"
    # the part type its own lines say it is (a `.model` card's type; a `.subckt`'s by
    # `_likely`), None when only its node count suggests one, or its name says it's a part
    # Add a model doesn't take (the community collection's kind, D-498, D-501)
    likely: ModelType | None = None
    # a `.subckt` built from bipolar transistors and no MOSFET: never offered as a MOSFET
    # (one switches much as a MOSFET does, so its checks would pass, D-500)
    bipolar: bool = False
    transistors: int = 0  # a `.subckt`'s Q elements: two, a Darlington's gain (D-501)
    resistors: bool = False  # a `.subckt` with an R inside (a Darlington's, a digital transistor's)


def cards_in(text: str) -> list[Found]:
    """The cards in a file that can be added: its top-level `.model` cards of a discrete
    part, and its top-level `.subckt`s with three nodes or more (a MOSFET, a triode or a
    transistor; with four or more, a CMOS inverter; five or more, an op-amp; six, an OTA;
    D-441, D-481, D-501). Raises `ModelError` in plain words when there are none."""
    lines = logical_lines(text)
    inline = {  # what a `.subckt` line says after its `;`, which `logical_lines` drops
        raw.split()[1].lower(): raw[len(strip_comment(raw)):]
        for raw in text.splitlines()
        if raw.lstrip().lower().startswith(".subckt") and len(raw.split()) > 1
    }  # fmt: skip
    others: list[str] = []  # what the file holds that isn't a part to add, for the refusal
    types = {  # every card's type by name, wherever it is: a MOSFET's inner card says its channel
        card.name.lower(): (card.type.upper(), ln.lower())
        for ln in lines if (card := _card(ln)) is not None
    }  # fmt: skip
    found = []
    depth = 0
    comment: list[str] = []
    said, head, body = "", "", list[str]()
    for line in lines:
        word = line.strip().split(maxsplit=1)[0].lower() if line.strip() else ""
        above = "\n".join(comment[-12:])  # the comment lines just above this one
        if word == ".subckt" and depth == 0:
            said, head, body = above, line, []
        elif depth > 0 and word != ".ends":
            body.append(line)
        depth += word == ".subckt"
        depth -= word == ".ends"
        if word == ".ends" and depth == 0:
            name, nodes = head.split()[1], _nodes(head)
            if _pentode(name, nodes, f"{said}\n{inline.get(name.lower(), '')}"):
                others.append(f"{name}, a pentode's {len(nodes)}-node .subckt (Add a model "
                              "takes triodes only)")  # fmt: skip
            elif len(nodes) < len(MOSFET_PINS):
                others.append(f"{name}, a .subckt with {_count(len(nodes), 'node')}")
            else:
                found.append(_subckt(head, said, body, types))
        card = _card(line) if word == ".model" else None
        if word == ".model" and card is None:
            unread = (line.split()[1:2] or ["no name"])[0]
            if depth == 0:
                others.append(f"a .model line it can't read ({unread})")
        elif card is not None and depth > 0:
            others.append(f"a .model {card.type.upper()} card ({card.name}) inside a .subckt only")
        comment = [*comment, line.strip()] if line.strip().startswith("*") else []
        if card is not None and depth == 0:
            if card.type.upper() not in PART_TYPES:
                others.append(f"a .model {card.type.upper()} card ({card.name})")
            else:
                package, line_said = (
                    package_in(above) if card.type.upper() in MOSFET_CARDS else ("", "")
                )  # fmt: skip
                kind = card.type.upper()
                found.append(Found(card.name, kind, PART_TYPES[kind], comment=above,
                                   package=package, package_said=line_said,
                                   likely=PART_TYPES[kind][0]))  # fmt: skip
    if not found:
        raise ModelError(refusal(others))
    return found


def _card(line: str) -> ModelCard | None:
    """A `.model` line's card, or None when it isn't one or can't be read (published files
    hold a few: `.MODEL RMOD 3 TC1=…`, `.MODEL Q (NPN …)`)."""
    if not line.strip().lower().startswith(".model"):
        return None
    try:
        return parse_model_line(line.strip())
    except ValueError:
        return None


def refusal(others: list[str]) -> str:
    """Why a file has nothing to add (D-485): the kinds looked for (`IMPORT_KINDS`), what
    it holds that isn't one, and what isn't imported yet."""
    looked = "; ".join(k.looked for k in IMPORT_KINDS)
    held = (f" It holds {listed(list(dict.fromkeys(others)), 4, '; ')}." if others
            else " It holds no .model or .subckt at all.")  # fmt: skip
    return (
        f"Nothing in that file can be added. Add a model looks for {looked}.{held} "
        f"Not imported yet: {NOT_YET}."
    )


def _count(n: int, noun: str) -> str:
    return f"{n} {noun}" if n == 1 else f"{n} {noun}s"


def _pentode(name: str, nodes: tuple[str, ...], said: str) -> bool:
    """A `.subckt` that's a pentode or beam tetrode (D-485): a screen grid among its nodes,
    or the word or a power tube's number in its name or what's said beside it."""
    return bool({n.lower() for n in nodes} & _SCREEN_NODES) or bool(
        _PENTODE_WORD.search(f"{name}\n{said}"))  # fmt: skip


def _subckt(head: str, comment: str, body: list[str], types: dict[str, tuple[str, str]]) -> Found:
    """A top-level `.subckt` (its line `head`, the `comment` above it and its `body`) as a
    part to add: the part types it can be, the likeliest first (`_likely`), each with its
    guess at the pins (`_guess`)."""
    nodes = _nodes(head)
    name = head.split()[1]
    letters = [ln.strip()[:1].lower() for ln in body]
    # the comment lines just inside it count as above it (TI's `*    TERMINALS:  C B E`)
    inside = list(itertools.takewhile(lambda ln: ln.strip().startswith("*"), body))
    comment = "\n".join(ln.strip() for ln in [*comment.splitlines(), *inside]
                        if ln.strip().lstrip("*").strip())  # a bare `*` says nothing  # fmt: skip
    # its own cards first: a library may define one name in many subcircuits (BJTDAR.LIB's
    # QPWR, NPN in the TIP120 and PNP in the TIP125)
    types = types | {card.name.lower(): (card.type.upper(), ln.lower())
                     for ln in body if (card := _card(ln)) is not None}  # fmt: skip
    # the MOSFET cards its M elements use (or any it defines): their type says the channel
    mos = [
        types[w.lower()] for ln in body if ln.strip()[:1].lower() == "m"
        for w in ln.split()[1:] if w.lower() in types
    ] or [types[c.lower()] for ln in body if ln.strip().lower().startswith(".model ")
          for c in ln.split()[1:2] if c.lower() in types]  # fmt: skip
    mos = [(kind, ln) for kind, ln in mos if kind in ("NMOS", "PMOS", "VDMOS")]
    pchan = bool(mos) and (mos[0][0] == "PMOS" or (mos[0][0] == "VDMOS" and "pchan" in mos[0][1]))
    # its Q elements' cards: the first one's type says NPN or PNP (a Sziklai pair's driver)
    # (a Q line's card comes after its nodes: its last word that names one)
    bjts = [cards[-1] for ln in body if ln.strip()[:1].lower() == "q" and (cards := [
        types[w.lower()][0] for w in ln.split()[1:]
        if types.get(w.lower(), ("",))[0] in ("NPN", "PNP")])]  # fmt: skip
    bipolar = not mos and "q" in letters and "m" not in letters
    tube = bool(_TUBE_WORD.search(f"{name}\n{comment}"))
    likely = _likely(name, comment, nodes, letters, {k for k, _ in mos}, bjts, tube)
    kinds: tuple[ModelType, ...] = ("mosfet",)
    if len(nodes) >= len(OPAMP_PINS):
        kinds = ("mosfet", "opamp") if likely == "mosfet" else ("opamp", "mosfet")
    if bipolar:
        kinds = tuple(k for k in kinds if k != "mosfet")
    transistor = any(c in ("m", "q", "j") for c in letters)
    kinds = ("triode", *kinds) if tube or (len(nodes) == 3 and not transistor) else (
        *kinds, "triode")  # fmt: skip
    # every other subcircuit type its node count fits, for the user to say (D-501): the
    # likely one first
    n = len(nodes)
    fits: dict[ModelType, bool] = {
        "bjt": n in (len(BJT_PINS), len(BJT_PINS) + 1) and not mos and not tube,
        "ota": n in (len(OTA_PINS), len(OTA_DUAL_PINS)),
        "inverter": n == len(INVERTER_PINS),
    }  # what it holds rules some out: no transistor from MOSFETs or a tube
    others = tuple(k for k, ok in fits.items() if ok and k != likely)
    kinds = (likely, *kinds, *others) if likely in fits else (*kinds, *others)
    # no tube from transistors
    if transistor and not tube:
        kinds = tuple(k for k in kinds if k != "triode")
    guesses: dict[str, tuple[str, ...]] = {
        k: _bjt_wired(nodes, body) or _guess(k, name, nodes, comment) if k == "bjt"
        else _guess(k, name, nodes, comment) for k in kinds
    }  # fmt: skip
    package, said = package_in(comment)
    point = next((at for family, at in TRIODE_POINTS if family.search(name)), TRIODE_POINT)
    socket = "ECC88" if _SOCKET_FAMILY.search(name) else "12AX7"
    polarity: Literal["n", "p"] = "p" if pchan or (not mos and bjts[:1] == ["PNP"]) else "n"
    return Found(name, SUBCKT, kinds, nodes, comment, guesses, polarity, package, said, point,
                 socket, likely, bipolar, letters.count("q"), "r" in letters)  # fmt: skip


def _likely(name: str, comment: str, nodes: tuple[str, ...], letters: list[str],
            mos: set[str], bjts: list[str], tube: bool) -> ModelType | None:  # fmt: skip
    """The part type a `.subckt`'s own lines say it is (D-498, D-501), or None: a tube by
    its name; nothing for a family Add a model doesn't take (logic, bridges, optocouplers,
    timers, regulators and references, thyristors, transformers, comparators: their nodes
    aren't an op-amp's, nor an SCR's pair a transistor); an OTA or a CMOS inverter by its
    family's name, an inverter also by four nodes holding both an N and a P MOSFET; a
    transistor from one or two Q elements of one type (`bjts`, their cards' NPN or PNP;
    both, an SCR) on three or four nodes (a substrate or thermal node); a MOSFET from an M
    element, with five nodes or more only when they're named for one; else five to seven
    nodes holding controlled sources or three transistors or more, an op-amp's."""
    said = f"{name}\n{comment}"
    if tube:
        return "triode"
    families = (_LOGIC, _BRIDGE, _OPTO, _TIMER, _REGULATOR, _OTHER, _COMPARATOR)
    if (any(f.search(name) for f in families) and not (
            _INVERTER_FAMILY.search(name))) or _NOT_TAKEN_WORD.search(said):  # fmt: skip
        return None
    if _OTA_FAMILY.search(name) and len(nodes) >= len(OTA_PINS):
        return "ota"
    complementary = {"NMOS", "PMOS"} <= mos
    if len(nodes) >= len(INVERTER_PINS) and (
            _INVERTER_FAMILY.search(name) or (len(nodes) == 4 and complementary)):  # fmt: skip
        return "inverter"
    q = letters.count("q")
    if 3 <= len(nodes) <= 4 and 1 <= q <= 2 and len(set(bjts)) < 2 and not {"m", "j"} & set(
            letters):  # an NPN and a PNP: an SCR's pair, not a transistor  # fmt: skip
        return "bjt"
    named = {n.lower() for n in nodes}
    if mos and (len(nodes) < len(OPAMP_PINS) or named & _THERMAL_NODES or
                {"D", "G", "S"} <= {_PIN_NAMES["mosfet"].get(n, "") for n in named}):  # fmt: skip
        return "mosfet"
    # an op-amp's macro-model has controlled sources, or three transistors or more (a dual
    # transistor or a pair of digital ones on six nodes isn't one)
    amplifies = bool({"e", "g", "b", "f", "h"} & set(letters)) or sum(
        c in ("q", "m", "j") for c in letters) >= 3  # fmt: skip
    return "opamp" if amplifies and len(OPAMP_PINS) <= len(nodes) <= OPAMP_NODES_MAX else None


def package_in(comment: str) -> tuple[str, str]:
    """A MOSFET's package as a maker's comment gives it (D-442), one of `MOSFET_PACKAGES`,
    and the line that says so; ("", "") when it doesn't. A TO-92 needs its leg order on the
    same line ("TO-92 (SGD)", "TO-92 pinout: D G S"), since a line elsewhere naming D, G
    and S is usually the subcircuit's node order; a TO-220 is G-D-S unless the line says
    otherwise."""
    for line in comment.splitlines():
        if (word := _PACKAGE_WORD.search(line)) is None:
            continue
        legs = next((m.groups() for m in _LEGS.finditer(line[word.end():].upper())
                     if len(set(m.groups())) == 3), None)  # fmt: skip
        name = f"TO-{word.group(1)} ({''.join(legs)})" if legs else ""
        if not legs and word.group(1) == "220":
            name = "TO-220 (GDS)"
        if name in MOSFET_PACKAGES:
            return name, line.strip().lstrip("*").strip()
    return "", ""


def _guess(part_type: str, name: str, nodes: tuple[str, ...], comment: str) -> tuple[str, ...]:
    """Which pin of a `part_type` each node is likely on (D-441, D-481, D-501), "" none:
    an op-amp's in the usual order; else by the nodes' own names (`_PIN_NAMES`: D, drain,
    in-, Vdd, …), then a chip's pin numbers (`NUMBERED_PINS`), then a run of pin names on
    one comment line (`TERMINALS: C B E`, `Connections In Out Vdd Vss`; not a package's
    leg order), then the order the comment's whole words name them in (drain, gate,
    source; plate, grid, cathode; collector, base, emitter), else the usual order on the
    first nodes. An OTA's is a dual's half's when its nine pins are all found, else a
    single's."""
    if part_type == "opamp":
        return OPAMP_PINS + ("",) * (len(nodes) - len(OPAMP_PINS))
    words = _PIN_NAMES[part_type]
    sets = [OTA_DUAL_PINS, OTA_PINS] if part_type == "ota" else [_SUBCKT_PINS[part_type][0]]
    spare = ("",) * len(nodes)
    for usual in sets:
        by_name = [words.get(n.lower(), "") for n in nodes]
        numbered = next((pins for family, pins in NUMBERED_PINS if family.search(name)), {})
        by_number = [numbered.get(n, "") for n in nodes]
        for found in (by_name, by_number):
            if sorted(p for p in found if p) == sorted(usual):
                return tuple(found)
        for line in comment.splitlines():
            if _PACKAGE_WORD.search(line) or "pinout" in line.lower():
                continue
            run = _pin_run(line, words, usual)
            if run and len(run) <= len(nodes):
                return run + spare[len(run) :]
        said: dict[str, int] = {}
        for word in re.finditer(r"[A-Za-z]{4,}", comment):
            if (pin := words.get(word.group().lower())) in usual:
                said.setdefault(pin, word.start())
        if len(said) == len(usual) and len(usual) <= len(nodes):
            return tuple(sorted(said, key=said.__getitem__)) + spare[len(usual) :]
    usual = sets[-1]
    return usual[: len(nodes)] + spare[len(usual) :]


def _bjt_wired(nodes: tuple[str, ...], body: list[str]) -> tuple[str, ...]:
    """A transistor subcircuit's pins by its wiring (D-501), or () when it doesn't say: each
    of its nodes on the terminal it reaches first through the resistors and inductors
    inside (a digital transistor's base resistor, a package's leads; not the capacitors
    and diodes across them). A Darlington's base is its driver's, its emitter its output
    transistor's (the emitter that isn't the other's base). Every pin on one node, once."""
    qs, edges = [], dict[str, set[str]]()
    for line in body:
        words = line.split()
        letter = words[0][:1].lower() if words else ""
        if letter == "q" and len(words) >= 4:
            qs.append(tuple(w.lower() for w in words[1:4]))
        elif letter in ("r", "l") and len(words) >= 3:
            a, b = words[1].lower(), words[2].lower()
            edges.setdefault(a, set()).add(b)
            edges.setdefault(b, set()).add(a)
    linked = {e for _c, _b, e in qs} & {b for _c, b, _e in qs}  # one's emitter, another's base
    ends = {"C": {c for c, _b, _e in qs}, "B": {b for _c, b, _e in qs} - linked,
            "E": {e for _c, _b, e in qs} - linked}  # fmt: skip
    pins = []
    for node in nodes:
        far, seen, step = {node.lower(): 0}, [node.lower()], 0
        while step < len(seen):
            here = seen[step]
            step += 1
            for there in edges.get(here, ()):
                if there not in far:
                    far[there] = far[here] + 1
                    seen.append(there)
        near = {pin: min((far[n] for n in at if n in far), default=math.inf)
                for pin, at in ends.items()}  # fmt: skip
        best = min(near.values())
        found = [pin for pin, d in near.items() if d == best]
        pins.append(found[0] if best < math.inf and len(found) == 1 else "")
    if sorted(p for p in pins if p) != sorted(BJT_PINS):
        return ()
    return tuple(pins)


def _pin_run(line: str, words: dict[str, str], usual: tuple[str, ...]) -> tuple[str, ...]:
    """The pins a comment line names one after another, each once and every one of
    `usual` (`* TERMINALS: C B E`), or ()."""
    run: list[str] = []
    for token in [*re.split(r"[\s,;:/()|*]+", line), ""]:
        pin = words.get(token.lower(), "")
        if pin in usual and pin not in run:
            run.append(pin)
            continue
        if sorted(run) == sorted(usual):
            return tuple(run)
        run = [pin] if pin in usual else []
    return ()


def _taken(models: ModelLibrary) -> dict[str, str]:
    """Every model's id, keyed in lower case: ngspice reads names in any case, so 2n3904
    and 2N3904 would be one card in a netlist."""
    return {i.lower(): i for i in models.ids()}


def suggested_id(card: str, models: ModelLibrary, tail: str = "") -> str:
    """The name Add a model starts with for `card` (9c): its own with `tail` (a community
    card's `-kicad`, D-498), or with `-mine` when a model has that (then `-mine-2`, …),
    cut to stay a valid name. A stock model is never replaced (D-192)."""
    taken = _taken(models)
    first = _fitted(_id_safe(card), tail)
    if first.lower() not in taken:
        return first
    card = first
    for n in count(1):
        tail = "-mine" if n == 1 else f"-mine-{n}"
        name = _fitted(card, tail)
        if name.lower() not in taken:
            return name
    raise AssertionError("unreachable")  # count() never ends


def _fitted(name: str, tail: str) -> str:
    return name[: 40 - len(tail)] + tail


def _id_safe(card: str) -> str:
    """A card's name as a model's name can be: characters a name can't hold (a community
    card's `TL072/301/TI`) become `-`."""
    return re.sub(r"[^A-Za-z0-9_.-]", "-", card).lstrip("-_.") or "model"


def _nodes(line: str) -> tuple[str, ...]:
    """A `.subckt` line's nodes: the words after its name, up to its parameters."""
    nodes = []
    for word in line.split()[2:]:
        if "=" in word or word.lower().rstrip(":") in ("params", "optional"):
            break
        nodes.append(word)
    return tuple(nodes)


_LINK = re.compile(r"https?://[^\s<>\"]+\Z", re.IGNORECASE)
LINK_MAX = 2000  # characters: a datasheet link, not a page


def is_web_link(link: str) -> bool:
    """Whether `link` is a web address alone (http or https, no spaces), as a model's
    `datasheet` must be: Add a model's field and `make links` both hold every record to it."""
    return len(link) <= LINK_MAX and _LINK.match(link) is not None


def with_datasheet(model: Model, link: str) -> Model:
    """The added model with its datasheet's link (Add a model's *Datasheet link*, for the
    parts list and its Characteristics), or as it is for none. Only a web address: it opens
    in a new tab. Raises `ModelError` in plain words."""
    link = link.strip()
    if not link:
        return model
    if not is_web_link(link):
        raise ModelError("The datasheet link must be a web address starting with https:// "
                         "(or http://). Leave it empty if you have none.")  # fmt: skip
    return replace(model, info=model.info.model_copy(update={"datasheet": link}))


@dataclass(frozen=True)
class Added:
    """A model made from an uploaded card, its quick check, and what was fixed in it."""

    model: Model
    checks: list[dict[str, Any]]  # quantity, name, value, text, at, plausible
    fixes: list[str]


def make_model(
    text: str, name: str, part_type: ModelType, model_id: str, filename: str,
    models: ModelLibrary, measure: Measure, pins: list[str] | None = None,
    channels: int | None = None, polarity: Literal["n", "p"] | None = None, package: str = "",
    tube: "TubeSpec | None" = None,
) -> Added:  # fmt: skip
    """The model for card `name` of `text` as part `part_type`, called `model_id`, checked
    with `measure`. Its card is renamed to the id, so it can't clash with another model's
    in a netlist. A subcircuit takes `pins`, the pin on each of its nodes ("" none); a chip
    `channels`, how many are in the package (`CHANNELS`; none: `channels_of`); a MOSFET or
    transistor subcircuit `polarity`, its channel or type (else as its inner cards say,
    D-441, D-501); a MOSFET `package`, one of
    `MOSFET_PACKAGES` ("" none: it can't go on a board, D-442); a triode `tube`, its socket,
    ratings and check points (else as the file's name suggests, D-481). Raises `ModelError`
    in plain words."""
    model_id = model_id.strip()
    if not _ID.match(model_id):
        raise ModelError(
            "Give the model a name of letters, digits, - _ or . (up to 40), like 2N3904-mine."
        )
    if (same := _taken(models).get(model_id.lower())) is not None:
        raise ModelError(f"There's already a model called {same}. Give this one another name.")
    found = {f.name.lower(): f for f in cards_in(text)}
    if name.lower() not in found:
        raise ModelError(f"There's no card called {name} in that file.")
    found_card = found[name.lower()]
    name = found_card.name  # as the file spells it
    if part_type == "mosfet" and found_card.bipolar:
        raise ModelError(
            f"{name} is built from bipolar transistors, not a MOSFET; it can't be added as one."
        )
    if part_type not in found_card.part_types:
        kind_said = (
            ".subckt" if found_card.spice_type == SUBCKT else f"{found_card.spice_type} card"
        )
        raise ModelError(f"{name} is a {kind_said}; it can't be a {part_type}.")
    if found_card.spice_type == SUBCKT and pins is None:
        pins = list((found_card.guesses or {}).get(part_type, ()))
    channels = channels or channels_of(part_type, pins or [])
    if channels not in CHANNELS.get(part_type, (1,)):
        raise ModelError("An op-amp comes one, two or four to a package, an OTA one or two, a "
                         "CMOS inverter six; other parts one.")  # fmt: skip
    if package and (part_type != "mosfet" or package not in MOSFET_PACKAGES):
        raise ModelError(f"A MOSFET's package is one of {', '.join(MOSFET_PACKAGES)}.")
    if part_type == "triode":
        tube = _tube(tube or TubeSpec(), found_card)
    header = f"* {name} from {filename}, added by the user {date.today().isoformat()}\n"
    kind: Literal["model", "subckt"] = "subckt" if found_card.spice_type == SUBCKT else "model"
    channel = None
    shape = "ota2" if part_type == "ota" and channels == 2 else part_type
    if kind == "subckt":
        wired = _pin_nodes(found_card, shape, pins)
        cleaned = clean_card(_definitions(text, name))
        card_text = header + _wrapper(model_id, found_card, shape, wired, cleaned.text)
        channel = (polarity or found_card.polarity) if part_type in ("mosfet", "bjt") else None
    else:
        line = next(ln.strip() for ln in logical_lines(text) if _names(ln, name))
        cleaned = clean_card(line)
        card = parse_model_line(cleaned.text.strip())
        card_text = header + ModelCard(model_id, card.type, card.params).text() + "\n"
    info = ModelInfo(
        id=model_id, type=part_type, kind=kind, spice_name=model_id, card=f"{model_id}.lib",
        description=f"{name} ({filename}, added by you)", manufacturer=cleaned.manufacturer,
        source=Source(url=filename, retrieved=date.today().isoformat(), original=USER,
                      licence="Your own file; it stays on this machine", card=name),
        fixes=cleaned.fixes, ratings=cleaned.ratings, channels=channels,
        pins=list(_SUBCKT_PINS[shape][0]) if kind == "subckt" else [], polarity=channel,
        package=_package(package, found_card, filename),
    )  # fmt: skip
    if part_type == "triode" and tube is not None:
        info = _as_tube(info, tube, models, cleaned.ratings)
    model = Model(info=info, card=card_text)
    trial = ModelLibrary({**{i: models.get(i) for i in models.ids()}, model_id: model})

    def read(quantity: Quantity, conditions: dict[str, float]) -> float:
        try:
            return measure(model, trial, quantity, conditions)
        except (SimError, ValueError, KeyError) as err:
            pins_hint = " The pin order may be wrong." if kind == "subckt" else ""
            raise ModelError(
                f"The simulator couldn't run {name} as a {part_type}, so it can't be added."
                f"{pins_hint} Check the card is complete and is the right type."
            ) from err

    if part_type == "triode" and tube is not None:
        checks, records = _triode_checks(read, name, tube.points)
        info = info.model_copy(update={"validation": records})
        return Added(Model(info=info, card=card_text), checks, cleaned.fixes)
    checks, records = [], []
    for quantity, conditions, (lo, hi) in CHECKS[part_type]:
        darlington = found_card.transistors == 2
        if quantity in ("tester_hfe", "hfe") and darlington:
            hi = DARLINGTON_HFE_MAX
        if quantity == "vbe" and (darlington or found_card.resistors):
            hi = 2.0  # two junctions, or a digital transistor's base resistor's drop too
        if quantity in ("tester_hfe", "hfe") and (darlington or found_card.resistors):
            # a base-emitter resistor inside (a Darlington's, a digital transistor's) takes the
            # tester's few µA (it reads ~0) and holds it nearly off at 1 mA: a TIP102 gains 3
            lo = 0.0 if quantity == "tester_hfe" else 1.0
        value = read(quantity, conditions)
        why = _wrong_pins(quantity, value, conditions, (lo, hi)) if kind == "subckt" else ""
        if not why and kind == "subckt" and part_type == "bjt" and quantity == "tester_hfe":
            why = _turned_round(model, trial, header + _wrapper(
                model_id, found_card, "bjt", {**wired, "C": wired["E"], "E": wired["C"]},
                cleaned.text), value, measure)  # fmt: skip
        if why:
            other = {"mosfet": "a P-channel part", "bjt": "a PNP part"}.get(part_type)
            raise ModelError(
                f"{why.format(name=name)}: the pin order is probably wrong. Check the "
                "comments above its .subckt line for which node is which."
                + (f" Or it's {other}: say so." if other and model.polarity == "n" else "")
            )  # fmt: skip
        checks.append(_reading(quantity, value, _turned(conditions, model), lo <= value <= hi))
        records.append(Validation(quantity=quantity, conditions=conditions, simulated=value,
                                  note=f"Measured when it was added ({ADDED})"))  # fmt: skip
    info = info.model_copy(update={"validation": records})
    return Added(Model(info=info, card=card_text), checks, cleaned.fixes)


def channels_of(part_type: str, pins: list[str] | tuple[str, ...]) -> int:
    """How many of a chip come to a package when not said (D-501): a CMOS inverter six,
    an OTA two when its pins have a dual's diode bias, else one."""
    if part_type == "inverter":
        return 6
    return 2 if part_type == "ota" and "dbias" in pins else 1


def _turned_round(model: Model, trial: ModelLibrary, turned_card: str, gain: float,
                  measure: Measure) -> str:  # fmt: skip
    """Why a transistor subcircuit's collector and emitter look swapped (D-501), or "": the
    tester reads half as much again or more from `turned_card`, the same wrapper with them
    turned round. Wired backwards a transistor still gains (its reverse gain: a BC109's is
    35, inside the plausible range), so the range alone can't tell. The tester's same base
    drive both ways: a gain held at 1 mA divides by the base current, near nothing turned
    round when a resistor inside feeds the base (Infineon's digital BCR148 read 3,800).
    No verdict when the tester reads under `SWAPPED_MIN` as set: it can't see the part."""
    turned = replace(model, card=turned_card)
    back = ModelLibrary({**{i: trial.get(i) for i in trial.ids()}, model.id: turned})
    try:
        other = measure(turned, back, "tester_hfe", _TESTER)
    except (SimError, ValueError, KeyError, ZeroDivisionError):
        return ""
    if gain < SWAPPED_MIN or other <= SWAPPED_MARGIN * gain:
        return ""  # the tester can't see it (a resistor inside takes its base drive), or right
    return (f"On the tester {{name}} gains {other:.0f} with its collector and emitter "
            f"swapped, {gain:.0f} as set")  # fmt: skip


SWAPPED_MARGIN = 1.5  # turned round, a transistor must gain this much more to say swapped
SWAPPED_MIN = 5.0  # a tester reading under this can't judge (a Darlington's ~0 either way)


def _reading(quantity: Quantity, value: float, at: dict[str, float], plausible: bool,
             **more: Any) -> dict[str, Any]:  # fmt: skip
    """A check's reading as the dialog shows it; an infinite one (a cut-off triode's plate
    resistance) has no value, which JSON can't carry."""
    finite = math.isfinite(value)
    return {"quantity": quantity, "name": QUANTITY_NAMES[quantity],
            "value": value if finite else None,
            "text": format_quantity(value, QUANTITY_UNITS.get(quantity, "")).strip() if finite
            else "infinite",
            "at": conditions_text(at, single=quantity in SINGLE_SUPPLY),
            "plausible": plausible and finite, **more}  # fmt: skip


@dataclass(frozen=True)
class TubeSpec:
    """What Add a model asks of a triode (D-481): its `socket` (one of `TRIODE_SOCKETS`, ""
    as the file's name suggests), the `ratings` from its sheet (`TRIODE_RATINGS`; any left
    out leave the rules that need them silent for it), and one or two check `points`,
    (plate V, grid V) with the cathode at 0 (none: its family's, `TRIODE_POINTS`)."""

    socket: str = ""
    ratings: dict[str, float] | None = None
    points: tuple[tuple[float, float], ...] = ()


# what a triode's sheet may give, and the rules that are silent for it without them
TRIODE_RATINGS = {"va_max": "triode-over-rating (plate voltage)",
                  "pa_max": "triode-over-rating (plate dissipation)",
                  "vhk_max": "triode-heater-cathode"}  # fmt: skip


def _tube(tube: TubeSpec, found: Found) -> TubeSpec:
    """A triode's `TubeSpec` checked and filled in from `found`; `ModelError` in plain words."""
    socket = tube.socket or found.socket
    if socket not in TRIODE_SOCKETS:
        raise ModelError(f"A triode's socket is one of {', '.join(TRIODE_SOCKETS)}.")
    ratings = tube.ratings or {}
    if any(k not in TRIODE_RATINGS or not 0 < v < 1e4 for k, v in ratings.items()):
        raise ModelError("Give the sheet's ratings as positive numbers: plate volts, plate "
                         "watts, heater–cathode volts.")  # fmt: skip
    points = tube.points or (found.point,)
    if len(points) > 2 or any(not (0 < va <= 600 and -100 <= vgk <= 5) for va, vgk in points):
        raise ModelError("Check a triode at one or two points: plate 1 to 600 V, grid −100 "
                         "to 5 V, as its sheet's typical characteristics give them.")  # fmt: skip
    return TubeSpec(socket, ratings, tuple(points))


_AS_OURS = "As the {socket}'s, chosen when it was added ({added}): "  # an added tube's socket


def _socket(socket: str, models: ModelLibrary) -> tuple[Package, dict[str, float],
                                                        dict[str, str]]:  # fmt: skip
    """An added triode's socket (D-481, D-482): the stock tube's package, heater ratings and
    where each was read, as chosen when it was added."""
    as_ours = _AS_OURS.format(socket=socket, added=ADDED)
    stock = models.get(socket).info
    assert stock.package is not None  # every stock tube has its socket's pins
    heater = {k: stock.ratings[k] for k in ("heater_v", "heater_i")}
    read = {k: as_ours + stock.rating_sources.get(k, stock.source.url) for k in heater}
    return stock.package.model_copy(update={"source": as_ours + stock.package.source}), heater, read


def added_socket(model: Model) -> str | None:
    """The socket an added triode was put in (`_socket`: its package says so), or None."""
    package = model.info.package
    if not model.yours or package is None:
        return None
    head, _, rest = _AS_OURS.partition("{socket}")
    before, _, _ = rest.partition("{added}")
    found = re.match(re.escape(head) + r"(\S+?)" + re.escape(before), package.source)
    return found.group(1) if found else None


def added_readings(model: Model) -> list[dict[str, Any]]:
    """An added model's readings from its quick check, as the dialog showed them (the parts
    list's entry for a model you added, in place of *How it differs*)."""
    return [_reading(v.quantity, v.simulated, v.conditions, True)
            for v in model.info.validation if v.datasheet is None]  # fmt: skip


def _as_tube(info: ModelInfo, tube: TubeSpec, models: ModelLibrary,
             own: dict[str, float]) -> ModelInfo:  # fmt: skip
    """An added triode's record: two sections and a heater in the stock tube's socket
    (`TRIODE_SOCKETS`: its package and heater copied, so the board, the heater rules and
    the wire list read it as ours), the sheet's ratings the user gave, and `va_min`, the
    lowest plate voltage it was checked at: below it nothing says the card holds (D-481)."""
    package, heater, sources = _socket(tube.socket, models)
    given = tube.ratings or {}
    sources |= {k: f"From its data sheet, given when it was added ({ADDED})" for k in given}
    low = min(va for va, _ in tube.points)
    return info.model_copy(update={
        "channels": 2, "package": package, "ratings": {**own, **heater, **given},
        "rating_sources": sources, "params": {"va_min": low},
        "param_sources": {"va_min": f"The lowest plate voltage it was checked at ({ADDED}): "
                                    "below it nothing says the card holds"},
        "note": TRIODE_CAVEAT.format(volts=f"{low:g} V"),
    })  # fmt: skip


# a published tube card's limits, said in the dialog before Add and kept in its record (D-481)
TRIODE_CAVEAT = (
    "A published tube model is usually fitted to the sheet's curves, at amp voltages (100–300 V)."
    " Below about 100 V real triodes run at half their sheet μ and on a different curve "
    "(Blencowe, Triodes at Low Voltages), and this model may not: trust it from {volts} up. For "
    "a starved-plate pedal, fit our own model to the tube's data sheet with the fit-model skill."
)


def _triode_checks(
    read: Callable[[Quantity, dict[str, float]], float], name: str,
    points: tuple[tuple[float, float], ...],
) -> tuple[list[dict[str, Any]], list[Validation]]:  # fmt: skip
    """A triode's check (D-481): first its readings at `STARVED`, where any triode wired
    right conducts and amplifies, so a wrong node order is refused there; then plate
    current, gm, plate resistance and μ at each check point beside `TRIODE_READINGS`'
    ranges, recorded; the starved readings last, shown and not judged (`starved`)."""
    va, vgk = STARVED
    at = {"va": va, "vgk": vgk}
    starved = {q: read(q, at) for q in ("ia", "gm")}
    if starved["ia"] >= 1e-6 and starved["gm"] > 0:
        starved |= {q: read(q, at) for q in ("ra", "mu")}
    if why := _triode_wrong(starved):
        raise ModelError(
            f"{why.format(name=name)}: the node order is probably wrong, or it isn't a "
            "triode. Check the comments above its .subckt line for which node is the plate, "
            "the grid and the cathode."
        )
    checks, records = [], []
    for va, vgk in points:
        at = {"va": va, "vgk": vgk}
        for quantity, (lo, hi) in TRIODE_READINGS:
            value = read(quantity, at)
            checks.append(_reading(quantity, value, at, lo <= value <= hi))
            if math.isfinite(value):
                note = f"Measured when it was added ({ADDED})"
                records.append(Validation(quantity=quantity, conditions=at, simulated=value,
                                          note=note))  # fmt: skip
    at = {"va": STARVED[0], "vgk": STARVED[1]}
    checks += [_reading(q, starved[q], at, True, starved=True) for q in ("ia", "gm", "ra", "mu")]
    return checks, records


def _triode_wrong(starved: dict[str, float]) -> str:
    """Why a triode's readings at `STARVED` say its nodes are in the wrong order, or "".
    T1 (D-481): wired right, each of seven published cards conducts there with gm above 0
    and μ 9.7 or more; each of their 35 wrong orders passes no plate current, has gm at
    or below 0, or a μ of 1 or less."""
    if starved["ia"] < 1e-6:
        return "At 9 V on its plate and 0 V on its grid, {name} passes no plate current"
    if starved["gm"] <= 0:
        return "At 9 V on its plate, {name}'s plate current falls as its grid rises"
    if starved.get("mu", 0.0) < 2:
        return "At 9 V on its plate, {name} amplifies less than twice"
    return ""


def _wrong_pins(
    quantity: Quantity, value: float, conditions: dict[str, float], plausible: tuple[float, float]
) -> str:
    """Why an op-amp reading says its pins are in the wrong order, or "". A buffer that
    doesn't follow its input has its output or supplies astray; an output that goes down
    when + is above - (a swing past the far rail) has + and - swapped, which a buffer's DC
    point can't show: positive feedback balances there too."""
    if quantity == "buffer_out" and not plausible[0] <= value <= plausible[1]:
        return (f"Wired as a buffer, {{name}}'s output doesn't follow its input "
                f"({conditions['vin']:g} V in, {value:.2f} V out)")  # fmt: skip
    if quantity in ("swing_pos", "swing_neg") and value > conditions["supply"]:
        side = "above" if quantity == "swing_pos" else "below"
        return f"With + {side} −, {{name}}'s output goes the other way"
    if quantity in ("id_off", "ig_off") and value > plausible[1]:  # a MOSFET held off, D-441
        where = "drain" if quantity == "id_off" else "gate"
        return (f"Held off, {{name}} passes {format_quantity(value, 'A').strip()} at its "
                f"{where}")  # fmt: skip
    # D-501: a transistor's base off its node, an OTA's inputs swapped or astray, an
    # inverter's input and output or supplies astray
    if quantity == "hfe" and value < plausible[0]:
        return f"At {conditions_text(conditions)}, {{name}} gains only {value:.1f}"
    if quantity == "gm" and value <= 0:
        return "With + above −, {name}'s output current flows the other way"
    if quantity in ("gm", "iout_max") and value < 1e-6:
        return "{name} gives almost no output current for its inputs"
    supply = conditions.get("supply", 0.0)
    if quantity == "v_switch" and not 0.05 * supply < value < 0.95 * supply:
        return (f"With its input tied to its output, {{name}} sits at {value:.2f} V on a "
                f"{supply:g} V supply")  # fmt: skip
    if quantity in ("iol", "ioh") and value < 1e-5:
        return f"{{name}}'s output {'sinks' if quantity == 'iol' else 'sources'} almost no current"
    return ""


def _package(name: str, found: Found, filename: str) -> Package | None:
    """An added MOSFET's package record (D-442): read from its file's comment, or chosen
    by the user from the datasheet; None when not given."""
    if not name:
        return None
    if name == found.package:
        source = f"Read from {filename}'s comment: {found.package_said}"
    else:
        source = f"Chosen from its datasheet when it was added ({ADDED})"
    return Package(name=name, pins=MOSFET_PACKAGES[name], source=source)


def _turned(conditions: dict[str, float], model: Model) -> dict[str, float]:
    """A check's conditions as applied: written for N-channel, a P-channel MOSFET's gate
    and drain voltages are turned round (`model_checks`)."""
    if model.info.type != "mosfet" or model.polarity != "p":
        return conditions
    return {k: -v if k in ("vgs", "vds") else v for k, v in conditions.items()}


def _pin_nodes(found: Found, part_type: str, pins: list[str] | None) -> dict[str, str]:
    """Which of a subcircuit's nodes each of the part's pins is on, from `pins` (the pin on
    each node in order, "" for none; the guess if not given). Each pin must be on exactly
    one node."""
    usual = _SUBCKT_PINS[part_type][0]
    guessed = (found.guesses or {}).get(part_type.removesuffix("2"), ())  # an "ota2": an OTA
    pins = list(guessed) if pins is None else pins
    if len(pins) != len(found.nodes) or sorted(p for p in pins if p) != sorted(usual):
        said = ", ".join(p.replace("-", "−") for p in usual[:-1])
        raise ModelError(
            f"Put each of {said} and {usual[-1]} on one of {found.name}'s nodes, once each."
        )
    return {pin: node for pin, node in zip(pins, found.nodes, strict=True) if pin}


def _definitions(text: str, root: str) -> str:
    """The file's definitions the `.subckt` called `root` needs, to go inside the wrapper:
    it, and every top-level `.subckt` and `.model` a needed one names, with every `.param`
    and `.func`. Commands, includes, stray elements and the rest of a library are left out
    (a community library file holds thousands of cards, D-498)."""
    blocks: list[tuple[str, list[str]]] = []  # (name in lower case, "" for a .param/.func)
    depth = 0
    for line in logical_lines(text):
        words = line.split()
        word = words[0].lower() if words else ""
        if depth == 0 and word in (".subckt", ".model") and len(words) > 1:
            blocks.append((words[1].lower(), [line]))
        elif depth == 0 and word in (".param", ".func"):
            blocks.append(("", [line]))
        elif depth > 0:
            blocks[-1][1].append(line)
        depth += word == ".subckt"
        depth -= word == ".ends" and depth > 0
    named: dict[str, list[str]] = {}
    for own, lines in blocks:
        named.setdefault(own, []).extend(lines[1:])  # past its head: what it uses
    needed, todo = set(), [root.lower()]
    while todo:
        name = todo.pop()
        if name in needed or name not in named:
            continue
        needed.add(name)
        todo.extend(w for ln in named[name] for w in _WORD.findall(ln.lower()))
    kept = [ln for own, lines in blocks if own == "" or own in needed for ln in lines]
    return "\n".join(kept) + "\n"


_WORD = re.compile(r"[^\s()=,{}']+")  # a name a definition's lines may refer to


def _wrapper(model_id: str, found: Found, part_type: str, wired: dict[str, str], body: str) -> str:
    """A `.subckt` called `model_id` with the part's usual pins (an op-amp's +, -, V+, V-,
    out; a MOSFET's D, G, S) around the user's `found` subcircuit, wired as they said, with
    the file's definitions inside it so none of its names can clash with another model's.
    A node with no pin is held to ground through 1 TΩ, so it never floats; a triode's at
    its cathode (a heater's node, D-481)."""
    usual, outer = _SUBCKT_PINS[part_type]
    held = "k" if part_type == "triode" else "0"
    pin_of = {node: pin for pin, node in wired.items()}
    free = [n for n in found.nodes if n not in pin_of]
    inner = [
        outer[usual.index(pin_of[n])] if n in pin_of else f"nc{free.index(n) + 1}"
        for n in found.nodes
    ]
    pins_said = ", ".join(f"{n} {pin_of.get(n, 'none')}" for n in found.nodes)
    own = _own_names(model_id, body)
    return (
        f"* pins as the user set them (node pin): {pins_said}\n"
        f".subckt {model_id} {' '.join(outer)}\n"
        f"X1 {' '.join(inner)} {own.get(found.name.lower(), found.name)}\n"
        + "".join(f"R_nc{i} nc{i} {held} 1e12\n" for i in range(1, len(free) + 1))
        + _renamed(body, own)
        + f".ends {model_id}\n"
    )


def _own_names(model_id: str, body: str) -> dict[str, str]:
    """Each `.subckt` the file defines, by its name in lower case, to `<id>__<name>` (the
    id made safe, below): nested
    in the wrapper isn't enough, as ngspice keeps a subcircuit's `PARAMS:` by name across
    the netlist, so a card's own 12AX7 met the stock 12AX7 there and neither ran (D-483)."""
    names = (ln.split()[1] for ln in body.splitlines()
             if ln.lower().startswith(".subckt ") and len(ln.split()) > 1)  # fmt: skip
    # a `-` or `.` in a subcircuit with PARAMS: reads as arithmetic to ngspice: the id's
    # other characters as `_`, and a few hex of its hash so two ids can't meet there
    tag = re.sub(r"[^A-Za-z0-9_]", "_", model_id)
    if tag != model_id:
        tag += "_" + hashlib.sha256(model_id.encode()).hexdigest()[:6]
    return {n.lower(): f"{tag}__{n}" for n in names}


def _renamed(body: str, own: dict[str, str]) -> str:
    """`body` with each of its own subcircuits renamed (`_own_names`): its `.subckt` and
    `.ends` lines, and the X lines that call it (the name is the last word before any
    `PARAMS:` or `name=value`)."""
    out = []
    for line in body.splitlines(keepends=True):
        words = line.split()
        low = words[0].lower() if words else ""
        if low in (".subckt", ".ends") and len(words) > 1 and words[1].lower() in own:
            line = line.replace(words[1], own[words[1].lower()], 1)
        elif low.startswith("x") and len(words) > 2:
            plain = [w for w in words[1:] if "=" not in w and w.lower() != "params:"]
            name = plain[-1] if plain else ""
            if name.lower() in own:
                end = _params_at(line)
                *_, last = re.finditer(rf"(?<=\s){re.escape(name)}(?=\s|$)", line[:end])
                line = f"{line[: last.start()]}{own[name.lower()]}{line[last.end() :]}"
        out.append(line)
    return "".join(out)


def _params_at(line: str) -> int:
    """Where an X line's parameters start (`PARAMS:` or the first `name=value`), else its end."""
    found = re.search(r"\sparams:|\s\S+\s*=", line, re.IGNORECASE)
    return found.start() if found else len(line)


_COND_UNITS = {"if": ("IF", "A"), "ic": ("IC", "A"), "id": ("ID", "A"), "vce": ("VCE", "V"),
               "ib": ("IB", "A"), "iz": ("IZ", "A"), "vr": ("VR", "V"), "vcb": ("VCB", "V"),
               "vds": ("VDS", "V"), "vgs": ("VGS", "V"), "vin": ("in", "V"),
               "load": ("into", "Ω"), "va": ("plate", "V"), "vgk": ("grid", "V"),
               "iabc": ("IABC", "A"), "vout": ("out at", "V")}  # fmt: skip


def conditions_text(conditions: dict[str, float], single: bool = False) -> str:
    """Where a check was made, in words: "IC 1 mA, VCE 5 V", "on the 9 V tester", or
    "±4.5 V, in 500 mV"; a `single` supply's "on 9 V" (an inverter's, D-501)."""
    if "rb" in conditions:
        return f"on the {conditions['vcc']:g} V tester"
    return ", ".join(
        f"on {v:g} V" if k == "supply" and single
        else f"±{v:g} V" if k == "supply"
        else f"{_COND_UNITS[k][0]} {format_quantity(v, _COND_UNITS[k][1])}" if k in _COND_UNITS
        else f"{k} {v:g}"
        for k, v in conditions.items()
    )  # fmt: skip


def _names(line: str, name: str) -> bool:
    words = line.strip().split()
    return len(words) > 1 and words[0].lower() == ".model" and words[1].lower() == name.lower()


CHECK_TIMEOUT = 30.0  # s for a whole quick check; a good card takes well under one


def check_apart(
    text: str, name: str, part_type: ModelType, model_id: str, filename: str,
    models: ModelLibrary, pins: list[str] | None = None, channels: int | None = None,
    library: str | None = None, timeout: float = CHECK_TIMEOUT,
    polarity: Literal["n", "p"] | None = None, package: str = "", tube: TubeSpec | None = None,
) -> Added:  # fmt: skip
    """`make_model`, its quick check run by an ngspice of its own in a fresh process
    (`library`: libngspice's path, as in the settings), stopped when it's late. Some cards
    and wrong pin orders set ngspice's DC solve spinning, and that ignores a halt (D-195):
    in the app's own ngspice it would hold up every later run. Raises `ModelError`."""
    ctx = mp.get_context("spawn")  # no inherited ngspice state
    receive, send = ctx.Pipe(duplex=False)
    snapshot = {i: models.get(i) for i in models.ids()}
    args = (send, library, text, name, part_type, model_id, filename, snapshot, pins, channels,
            polarity, package, tube)  # fmt: skip
    worker = ctx.Process(target=_check_in_worker, args=args, daemon=True)
    worker.start()
    send.close()
    try:
        if not receive.poll(timeout):
            hint = (
                "the pin order is probably wrong. Check the comments above its .subckt line "
                "for which node is which." if pins is not None or part_type in (
                    "opamp", "triode", "ota", "inverter")
                else "check the card is complete and is the right type."
            )  # fmt: skip
            raise ModelError(
                f"The simulator got stuck on {name} and was stopped, so it can't be added: {hint}"
            )
        ok, result = receive.recv()
    except EOFError:
        raise ModelError(
            f"The simulator stopped unexpectedly checking {name}, so it can't be added. Check "
            "the card is complete and is the right type."
        ) from None
    finally:
        if worker.is_alive():
            worker.kill()
        worker.join()
        receive.close()
    if not ok:
        raise ModelError(result)
    return result  # type: ignore[no-any-return]


def _check_in_worker(
    send: Connection, library: str | None, text: str, name: str, part_type: ModelType,
    model_id: str, filename: str, snapshot: dict[str, Model], pins: list[str] | None,
    channels: int | None, polarity: Literal["n", "p"] | None, package: str,
    tube: TubeSpec | None,
) -> None:  # fmt: skip
    """`check_apart`'s worker: the check, its `Added` (or the `ModelError`'s words) sent back."""
    from solum.sim.native import native_engine

    try:
        measure = engine_measure(native_engine(library))
        added = make_model(text, name, part_type, model_id, filename, ModelLibrary(snapshot),
                           measure, pins, channels, polarity, package, tube)  # fmt: skip
        send.send((True, added))
    except ModelError as err:
        send.send((False, str(err)))
    finally:
        send.close()


def engine_measure(engine: SimEngine) -> Measure:
    """The quick check's measure: `model_checks.measure` through `engine`."""
    return lambda model, models, quantity, conditions: model_checks.measure(
        engine, models, model, quantity, conditions
    )


def save_model(model: Model, data_dir: Path) -> Path:
    """Write a model's card and record to `DATA_DIR/models/<type>/` (the user's layer,
    over the core models, D-011). Returns the record's path."""
    folder = data_dir / "models" / model.info.type
    folder.mkdir(parents=True, exist_ok=True)
    (folder / model.info.card).write_text(model.card, encoding="utf-8")
    path = folder / f"{model.id}.json"
    record = model.info.model_dump(exclude_defaults=True)
    path.write_text(json.dumps(record, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return path


def delete_model(model: Model, data_dir: Path) -> None:
    """Delete an added model's record and card from `DATA_DIR/models/<type>/` (D-506), for
    good. A stock model is refused: only the user's own layer is ever touched."""
    if not model.yours:
        raise ModelError(f"{model.id} comes with the app, so it can't be deleted.")
    folder = data_dir / "models" / model.info.type
    for name in (f"{model.id}.json", model.info.card):
        if name:
            (folder / name).unlink(missing_ok=True)
