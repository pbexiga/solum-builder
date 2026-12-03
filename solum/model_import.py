"""Tools → Add a model (9c): a SPICE `.model` card from the user's own file, cleaned
(`clean_card`, D-029), given a quick check through the real pipeline (`model_checks`) and
saved with its record to `DATA_DIR/models/<type>/<ID>.json`. The file stays on the user's
machine. Discrete parts (diodes and LEDs, BJTs, JFETs, MOSFETs) from a `.model` card; op-amps
and MOSFETs from a `.subckt`, with the user's say on which node is which pin (D-195, D-441).
"""

import json
import multiprocessing as mp
import re
from collections.abc import Callable
from dataclasses import dataclass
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
)
from solum.sim.engine import SimEngine, SimError
from solum.units import format_quantity

ADDED = "Tools → Add a model"
SUBCKT = "SUBCKT"  # a found card's type when it's a subcircuit
# a card's SPICE type → the part types it can be
PART_TYPES: dict[str, tuple[ModelType, ...]] = {
    "D": ("diode", "led"), "NPN": ("bjt",), "PNP": ("bjt",), "NJF": ("jfet",),
    "PJF": ("jfet",), "VDMOS": ("mosfet",), "NMOS": ("mosfet",), "PMOS": ("mosfet",),
}  # fmt: skip
# an op-amp's pins in the order its usual model gives them, and the wrapper's nodes for them
OPAMP_PINS = ("+", "-", "V+", "V-", "out")
# a MOSFET's, D-441 (makers' cards mostly run drain, gate, source; thermal nodes after)
MOSFET_PINS = ("D", "G", "S")
# a subcircuit part's pins, in the order its usual model gives them, and its wrapper's nodes
_SUBCKT_PINS: dict[str, tuple[tuple[str, ...], tuple[str, ...]]] = {
    "opamp": (OPAMP_PINS, ("inp", "inm", "vpos", "vneg", "out")),
    "mosfet": (MOSFET_PINS, ("d", "g", "s")),
}
_PIN_WORDS = {"drain": "D", "gate": "G", "source": "S"}  # a MOSFET node's name or comment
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
}  # fmt: skip


Measure = Callable[[Model, ModelLibrary, Quantity, dict[str, float]], float]


@dataclass(frozen=True)
class Found:
    """A `.model` card or `.subckt` in an uploaded file, and the part types it can be (the
    likeliest first). A subcircuit's `nodes` are in its order, with `comment`, the comment
    lines just above it (where makers name the pins), `guesses`, per part type the pin on
    each node ("" not connected: an op-amp's in the usual order, a MOSFET's from its nodes'
    names or the comment, else D, G, S), and `polarity`, a MOSFET's channel as its inner
    cards say ("n" when they don't)."""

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


def cards_in(text: str) -> list[Found]:
    """The cards in a file that can be added: its top-level `.model` cards of a discrete
    part, and its top-level `.subckt`s with three nodes or more (a MOSFET; with five or
    more, an op-amp too, D-441). Raises `ModelError` in plain words when there are none."""
    lines = logical_lines(text)
    types = {  # every card's type by name, wherever it is: a MOSFET's inner card says its channel
        (card := parse_model_line(ln.strip())).name.lower(): (card.type.upper(), ln.lower())
        for ln in lines if ln.strip().lower().startswith(".model ")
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
        if word == ".ends" and depth == 0 and len(_nodes(head)) >= len(MOSFET_PINS):
            found.append(_subckt(head, said, body, types))
        comment = [*comment, line.strip()] if line.strip().startswith("*") else []
        if word == ".model" and depth == 0:
            card = parse_model_line(line.strip())
            if card.type.upper() in PART_TYPES:
                package, line_said = (
                    package_in(above) if card.type.upper() in MOSFET_CARDS else ("", "")
                )  # fmt: skip
                kind = card.type.upper()
                found.append(Found(card.name, kind, PART_TYPES[kind], comment=above,
                                   package=package, package_said=line_said))  # fmt: skip
    if not found:
        raise ModelError(
            "No diode, transistor, JFET or MOSFET .model card, and no MOSFET or op-amp "
            ".subckt (one with three pins or more), in that file."
        )
    return found


def _subckt(head: str, comment: str, body: list[str], types: dict[str, tuple[str, str]]) -> Found:
    """A top-level `.subckt` (its line `head`, the `comment` above it and its `body`) as a
    part to add: a MOSFET, or with five nodes or more an op-amp too, the likelier first (a
    MOSFET when it holds an M element), each with its guess at the pins."""
    nodes = _nodes(head)
    # the MOSFET cards its M elements use (or any it defines): their type says the channel
    mos = [
        types[w.lower()] for ln in body if ln.strip()[:1].lower() == "m"
        for w in ln.split()[1:] if w.lower() in types
    ] or [types[c.lower()] for ln in body if ln.strip().lower().startswith(".model ")
          for c in ln.split()[1:2] if c.lower() in types]  # fmt: skip
    mos = [(kind, ln) for kind, ln in mos if kind in ("NMOS", "PMOS", "VDMOS")]
    pchan = bool(mos) and (mos[0][0] == "PMOS" or (mos[0][0] == "VDMOS" and "pchan" in mos[0][1]))
    kinds: tuple[ModelType, ...] = ("mosfet",)
    if len(nodes) >= len(OPAMP_PINS):
        kinds = ("mosfet", "opamp") if mos else ("opamp", "mosfet")
    guesses = {
        "opamp": OPAMP_PINS + ("",) * (len(nodes) - len(OPAMP_PINS)),
        "mosfet": _mosfet_guess(nodes, comment),
    }
    package, said = package_in(comment)
    return Found(head.split()[1], SUBCKT, kinds, nodes, comment,
                 {k: guesses[k] for k in kinds}, "p" if pchan else "n", package, said)  # fmt: skip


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


def _mosfet_guess(nodes: tuple[str, ...], comment: str) -> tuple[str, ...]:
    """Which MOSFET pin each node is likely on: by the nodes' own names (D, drain, G, …),
    else by the order the comment names drain, gate and source in, else D, G, S on the
    first three. Any other node is "" (a thermal node, say)."""
    first = {n: _PIN_WORDS.get(n.lower(), n.upper() if n.upper() in MOSFET_PINS else "")
             for n in nodes}  # fmt: skip
    if sorted(p for p in first.values() if p) == sorted(MOSFET_PINS):
        return tuple(first[n] for n in nodes)
    said = comment.lower()
    if all(w in said for w in _PIN_WORDS):
        order = sorted(_PIN_WORDS, key=said.index)
        return tuple(_PIN_WORDS[w] for w in order) + ("",) * (len(nodes) - len(MOSFET_PINS))
    return MOSFET_PINS + ("",) * (len(nodes) - len(MOSFET_PINS))


def _taken(models: ModelLibrary) -> dict[str, str]:
    """Every model's id, keyed in lower case: ngspice reads names in any case, so 2n3904
    and 2N3904 would be one card in a netlist."""
    return {i.lower(): i for i in models.ids()}


def suggested_id(card: str, models: ModelLibrary) -> str:
    """The name Add a model starts with for `card` (9c): its own, or `<card>-mine` when a
    model has it (then `-mine-2`, …), cut to stay a valid name. A stock model is never
    replaced (D-192)."""
    taken = _taken(models)
    if card.lower() not in taken:
        return card
    for n in count(1):
        tail = "-mine" if n == 1 else f"-mine-{n}"
        name = card[: 40 - len(tail)] + tail
        if name.lower() not in taken:
            return name
    raise AssertionError("unreachable")  # count() never ends


def _nodes(line: str) -> tuple[str, ...]:
    """A `.subckt` line's nodes: the words after its name, up to its parameters."""
    nodes = []
    for word in line.split()[2:]:
        if "=" in word or word.lower().rstrip(":") == "params":
            break
        nodes.append(word)
    return tuple(nodes)


@dataclass(frozen=True)
class Added:
    """A model made from an uploaded card, its quick check, and what was fixed in it."""

    model: Model
    checks: list[dict[str, Any]]  # quantity, name, value, text, at, plausible
    fixes: list[str]


def make_model(
    text: str, name: str, part_type: ModelType, model_id: str, filename: str,
    models: ModelLibrary, measure: Measure, pins: list[str] | None = None, channels: int = 1,
    polarity: Literal["n", "p"] | None = None, package: str = "",
) -> Added:  # fmt: skip
    """The model for card `name` of `text` as part `part_type`, called `model_id`, checked
    with `measure`. Its card is renamed to the id, so it can't clash with another model's
    in a netlist. A subcircuit takes `pins`, the pin on each of its nodes ("" none); an
    op-amp `channels`, how many are in the package; a MOSFET subcircuit `polarity`, its
    channel (else as its inner cards say, D-441); a MOSFET `package`, one of
    `MOSFET_PACKAGES` ("" none: it can't go on a board, D-442). Raises `ModelError` in
    plain words."""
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
    if part_type not in found_card.part_types:
        kind_said = (
            ".subckt" if found_card.spice_type == SUBCKT else f"{found_card.spice_type} card"
        )
        raise ModelError(f"{name} is a {kind_said}; it can't be a {part_type}.")
    if channels not in (1, 2, 4) or (channels != 1 and part_type != "opamp"):
        raise ModelError("An op-amp comes one, two or four to a package; other parts one.")
    if package and (part_type != "mosfet" or package not in MOSFET_PACKAGES):
        raise ModelError(f"A MOSFET's package is one of {', '.join(MOSFET_PACKAGES)}.")
    header = f"* {name} from {filename}, added by the user {date.today().isoformat()}\n"
    kind: Literal["model", "subckt"] = "subckt" if found_card.spice_type == SUBCKT else "model"
    channel = None
    if kind == "subckt":
        wired = _pin_nodes(found_card, part_type, pins)
        cleaned = clean_card(_definitions(text))
        card_text = header + _wrapper(model_id, found_card, part_type, wired, cleaned.text)
        channel = (polarity or found_card.polarity) if part_type == "mosfet" else None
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
        pins=list(_SUBCKT_PINS[part_type][0]) if kind == "subckt" else [], polarity=channel,
        package=_package(package, found_card, filename),
    )  # fmt: skip
    model = Model(info=info, card=card_text)
    trial = ModelLibrary({**{i: models.get(i) for i in models.ids()}, model_id: model})
    checks, records = [], []
    for quantity, conditions, (lo, hi) in CHECKS[part_type]:
        try:
            value = measure(model, trial, quantity, conditions)
        except (SimError, ValueError, KeyError) as err:
            pins_hint = " The pin order may be wrong." if kind == "subckt" else ""
            raise ModelError(
                f"The simulator couldn't run {name} as a {part_type}, so it can't be added."
                f"{pins_hint} Check the card is complete and is the right type."
            ) from err
        if kind == "subckt" and (why := _wrong_pins(quantity, value, conditions, (lo, hi))):
            raise ModelError(
                f"{why.format(name=name)}: the pin order is probably wrong. Check the "
                "comments above its .subckt line for which node is which."
                + (" Or it's a P-channel part: say so." if part_type == "mosfet"
                   and model.polarity == "n" else "")
            )  # fmt: skip
        checks.append({"quantity": quantity, "name": QUANTITY_NAMES[quantity], "value": value,
                       "text": format_quantity(value, _UNITS[quantity]).strip(),
                       "at": _at(_turned(conditions, model)),
                       "plausible": lo <= value <= hi})  # fmt: skip
        records.append(Validation(quantity=quantity, conditions=conditions, simulated=value,
                                  note=f"Measured when it was added ({ADDED})"))  # fmt: skip
    info = info.model_copy(update={"validation": records})
    return Added(Model(info=info, card=card_text), checks, cleaned.fixes)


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
    pins = list((found.guesses or {}).get(part_type, ())) if pins is None else pins
    if len(pins) != len(found.nodes) or sorted(p for p in pins if p) != sorted(usual):
        said = ", ".join(p.replace("-", "−") for p in usual[:-1])
        raise ModelError(
            f"Put each of {said} and {usual[-1]} on one of {found.name}'s nodes, once each."
        )
    return {pin: node for pin, node in zip(pins, found.nodes, strict=True) if pin}


def _definitions(text: str) -> str:
    """A file's definitions, to go inside the wrapper: every top-level `.subckt` block,
    `.model`, `.param` and `.func`. Commands, includes and stray elements are left out."""
    kept, depth = [], 0
    for line in logical_lines(text):
        word = line.strip().split(maxsplit=1)[0].lower() if line.strip() else ""
        depth += word == ".subckt"
        if depth > 0 or word in (".model", ".param", ".func"):
            kept.append(line)
        depth -= word == ".ends" and depth > 0
    return "\n".join(kept) + "\n"


def _wrapper(model_id: str, found: Found, part_type: str, wired: dict[str, str], body: str) -> str:
    """A `.subckt` called `model_id` with the part's usual pins (an op-amp's +, -, V+, V-,
    out; a MOSFET's D, G, S) around the user's `found` subcircuit, wired as they said, with
    the file's definitions inside it so none of its names can clash with another model's.
    A node with no pin is held to ground through 1 TΩ, so it never floats."""
    usual, outer = _SUBCKT_PINS[part_type]
    pin_of = {node: pin for pin, node in wired.items()}
    free = [n for n in found.nodes if n not in pin_of]
    inner = [
        outer[usual.index(pin_of[n])] if n in pin_of else f"nc{free.index(n) + 1}"
        for n in found.nodes
    ]
    pins_said = ", ".join(f"{n} {pin_of.get(n, 'none')}" for n in found.nodes)
    return (
        f"* pins as the user set them (node pin): {pins_said}\n"
        f".subckt {model_id} {' '.join(outer)}\n"
        f"X1 {' '.join(inner)} {found.name}\n"
        + "".join(f"R_nc{i} nc{i} 0 1e12\n" for i in range(1, len(free) + 1))
        + body
        + f".ends {model_id}\n"
    )


_UNITS: dict[str, str] = {
    "vf": "V", "vbe": "V", "vp": "V", "vgs_th": "V", "iceo": "A", "idss": "A",
    "rds_on": "Ω", "id_off": "A", "ig_off": "A",
    "hfe": "", "tester_hfe": "", "buffer_out": "V", "aol_db": "dB", "gbw": "Hz",
    "swing_pos": "V", "swing_neg": "V",
}  # fmt: skip
_COND_UNITS = {"if": ("IF", "A"), "ic": ("IC", "A"), "id": ("ID", "A"), "vce": ("VCE", "V"),
               "vds": ("VDS", "V"), "vgs": ("VGS", "V"), "vin": ("in", "V"),
               "load": ("into", "Ω")}  # fmt: skip


def _at(conditions: dict[str, float]) -> str:
    """Where a check was made, in words: "IC 1 mA, VCE 5 V", "on the 9 V tester", or
    "±4.5 V, in 500 mV"."""
    if "rb" in conditions:
        return f"on the {conditions['vcc']:g} V tester"
    return ", ".join(
        f"±{v:g} V" if k == "supply"
        else f"{_COND_UNITS[k][0]} {format_quantity(v, _COND_UNITS[k][1])}"
        for k, v in conditions.items()
    )  # fmt: skip


def _names(line: str, name: str) -> bool:
    words = line.strip().split()
    return len(words) > 1 and words[0].lower() == ".model" and words[1].lower() == name.lower()


CHECK_TIMEOUT = 30.0  # s for a whole quick check; a good card takes well under one


def check_apart(
    text: str, name: str, part_type: ModelType, model_id: str, filename: str,
    models: ModelLibrary, pins: list[str] | None = None, channels: int = 1,
    library: str | None = None, timeout: float = CHECK_TIMEOUT,
    polarity: Literal["n", "p"] | None = None, package: str = "",
) -> Added:  # fmt: skip
    """`make_model`, its quick check run by an ngspice of its own in a fresh process
    (`library`: libngspice's path, as in the settings), stopped when it's late. Some cards
    and wrong pin orders set ngspice's DC solve spinning, and that ignores a halt (D-195):
    in the app's own ngspice it would hold up every later run. Raises `ModelError`."""
    ctx = mp.get_context("spawn")  # no inherited ngspice state
    receive, send = ctx.Pipe(duplex=False)
    snapshot = {i: models.get(i) for i in models.ids()}
    args = (send, library, text, name, part_type, model_id, filename, snapshot, pins, channels,
            polarity, package)  # fmt: skip
    worker = ctx.Process(target=_check_in_worker, args=args, daemon=True)
    worker.start()
    send.close()
    try:
        if not receive.poll(timeout):
            hint = (
                "the pin order is probably wrong. Check the comments above its .subckt line "
                "for which node is which." if pins is not None or part_type == "opamp"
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
    channels: int, polarity: Literal["n", "p"] | None, package: str,
) -> None:  # fmt: skip
    """`check_apart`'s worker: the check, its `Added` (or the `ModelError`'s words) sent back."""
    from solum.sim.native import native_engine

    try:
        measure = engine_measure(native_engine(library))
        added = make_model(text, name, part_type, model_id, filename, ModelLibrary(snapshot),
                           measure, pins, channels, polarity, package)  # fmt: skip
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
