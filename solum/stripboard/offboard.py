"""The off-board parts beside the board and their lugs (spec, *Off-board parts and wires*;
D-375): what's dragged in whole and wired to the board.

An off-board part is one thing bought, as the parts list counts it (D-203: a pot however
many gangs, a switch however many poles, the guitar's and amp's jacks when none is drawn),
plus *Power*, the supplies the board needs that no drawn battery or DC jack brings. Each
has its lugs, each lug an end a wire starts from: a circuit part's pin (`VR1.2`,
`VR1A.3`, `SW1.1`), a jack's sleeve the schematic doesn't draw (`IN.S`), or a supply
(`V+`, `GND`). Pure, from the circuit and its nets.

Each part's drawing is its `shape` (D-384): most are a box with their lugs in a row along
the bottom; a switch is drawn as the real one seen from behind, its lugs where they are
on it: a footswitch a square of lugs and a toggle a slim one (poles across, each pole's
lugs down, the common in the middle: lug 1 at the top, 3 at the bottom), a rotary its lugs
round a ring with the commons inside. This module is the one owner of where each lug is
(`OffItem.places`); the page draws them there and `wiring` measures from them.
"""

import math
import re
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, replace

from solum.circuit.connectivity import GROUND, SIGNAL_PINS, Nets
from solum.circuit.parts import pin_offsets
from solum.circuit.schema import (
    AmpInput,
    Battery,
    Circuit,
    DcJack,
    Guitar,
    Heater,
    Part,
    Pot,
    Switch,
    Triode,
)
from solum.circuit.switches import POLE_LETTERS, SwitchKind, lug_name
from solum.export import bom, built_where, chosen_where, jackless_ends
from solum.models import ModelLibrary
from solum.stripboard.board import Hole, Layout
from solum.stripboard.footprints import BoardPart
from solum.view import pin_number

END, SUPPLY = "end", "supply"  # kinds: a loose wire end for an undrawn jack; a supply's
FLAGS = "flags"  # drawn as each lug's wire running to its symbol: a net's flag, ground's sign
INPUT, OUTPUT = "Input", "Output"  # the loose ends' names
END_TAGS = {"out": "IN", "in": "OUT", "ring": "RING"}  # a loose end's wires' tags, by pin
SUPPLY_PARTS = (Battery, DcJack)  # a drawn supply: its own pins are the supply's wires
SLEEVE = "S"  # an undrawn jack's sleeve: `IN.S`, on ground
LUG_GAP = 2  # holes between an off-board part's lugs as drawn
FLAG_GAP = 3  # holes between a loose end's lugs: room for each one's flag
GAP = 2  # free holes between off-board parts, and between them and the margin
MARGIN = 3  # the free holes the page draws round the board (board-logic.js's MARGIN)
ROW, STOMP, TOGGLE, ROTARY, SOCKET = "row", "stomp", "toggle", "rotary", "socket"  # drawn as
TUBE_PIN_WORDS = {"P": "plate", "G": "grid", "K": "cathode", "F1": "heater", "F2": "heater",
                  "CT": "heater centre tap"}  # fmt: skip
SCREEN = "screen"  # an ECC88's pin 9, where a 12AX7 has its heater's centre tap (D-482)
SOCKET_PLACES = 10  # a noval socket's pins sit at 9 of 10 places round its ring, the gap the 10th
Place = tuple[float, float]  # a lug's place in holes from its drawing's top-left hole


@dataclass(frozen=True)
class Lug:
    """An end a wire starts from: `end` as wires name it, `label` as drawn ("2", "T",
    "V+"), `net` the circuit's net it's on; `words` what it is when the label doesn't say
    (a tube's socket pin: "V1A plate", D-430)."""

    end: str
    label: str
    net: str
    words: str = ""


@dataclass(frozen=True)
class OffItem:
    """An off-board part beside the board: `ref` its name ("VR1", "IN", "SW1", "GND"),
    `name` with its label as the parts list says it ("VR1 (Gain)", "Input", "Ground"),
    `kind` what it's drawn as (pot, jack, switch, dcjack, battery, led; `END` an undrawn
    jack's loose wire end, `SUPPLY` a supply no drawn part brings), `value` and `details`
    as the parts list has them; `lugs` in order. `shape` how it's drawn (row, stomp,
    toggle, rotary, socket, flags),
    `size` its drawing's (columns, strips) in holes and `places` each lug's place in it,
    in holes from its top-left hole (a ring's on the half-hole grid). `role` a drawn
    jack's: IN or OUT, its tip on the guitar's net or the amp's, as the tags say (D-510).
    `label` the part's own (Gain, Bypass), drawn by its ref (D-512)."""

    ref: str
    name: str
    kind: str
    value: str
    details: str
    lugs: tuple[Lug, ...]
    shape: str = ROW
    size: Hole = (3, 3)
    places: tuple[Place, ...] = ()
    role: str = ""
    label: str = ""


def row_drawing(count: int) -> tuple[Hole, tuple[Place, ...]]:
    """A box with `count` lugs in a row along its bottom, `LUG_GAP` holes apart."""
    width = max(3, LUG_GAP * count + 1)
    return (width, 3), tuple((1.0 + LUG_GAP * i, 2.0) for i in range(count))


def flags_drawing(count: int) -> tuple[Hole, tuple[Place, ...]]:
    """Loose wire ends: `count` lugs along the top, `FLAG_GAP` holes apart, each one's
    symbol (a net's flag, ground's sign) hanging below it."""
    return (FLAG_GAP * count, 3), tuple((1.0 + FLAG_GAP * i, 0.0) for i in range(count))


def grid_drawing(cells: list[tuple[int, int]], square: bool) -> tuple[Hole, tuple[Place, ...]]:
    """Lugs on a grid `LUG_GAP` holes apart, each (across, down) of `cells`, a hole clear
    of the edge; `square`: the drawing as tall as it's wide, the lugs in its middle."""
    across = max(c for c, _ in cells) + 1
    down = max(r for _, r in cells) + 1
    width, height = LUG_GAP * across + 1, LUG_GAP * down + 1
    side = max(width, height)
    dx, dy = ((side - width) // 2, (side - height) // 2) if square else (0, 0)
    size = (side, side) if square else (width, height)
    return size, tuple((1.0 + dx + LUG_GAP * c, 1.0 + dy + LUG_GAP * r) for c, r in cells)


def _half(v: float) -> float:
    return round(v * 2) / 2


def ring_drawing(poles: int, throws: int) -> tuple[Hole, list[list[Place]]]:
    """A rotary seen from behind: each pole's throws in turn round a ring from the top,
    clockwise, its common inside at the middle of its throws (the centre on a single pole).
    Per pole, its common's place then its throws'."""
    outer = poles * throws
    radius = max(2.5, _half(1.8 * outer / (2 * math.pi) + 0.25))
    side = math.ceil(2 * radius) + 3
    centre = (side - 1) / 2

    def at(angle: float, r: float) -> Place:
        a = math.radians(angle)
        return (_half(centre + r * math.cos(a)), _half(centre + r * math.sin(a)))

    found: list[list[Place]] = []
    for p in range(poles):
        middle = -90 + 360 * (p * throws + throws / 2) / outer
        common = at(middle, radius * 0.4) if poles > 1 else (_half(centre),) * 2
        found.append([common] + [at(-90 + 360 * (p * throws + t + 0.5) / outer, radius)
                                 for t in range(throws)])  # fmt: skip
    return (side, side), found


def socket_drawing(count: int) -> tuple[Hole, tuple[Place, ...]]:
    """A tube socket seen from the wiring side (V5, D-430): `count` pins round a ring of
    `SOCKET_PLACES` places, the gap at the top, pin 1 the next place clockwise and so on
    round, as a builder counts them under the chassis."""
    radius = 3.0
    side = math.ceil(2 * radius) + 3
    centre = (side - 1) / 2
    places = []
    for n in range(1, count + 1):
        a = socket_angle(n)
        places.append((_half(centre + radius * math.cos(a)), _half(centre + radius * math.sin(a))))
    return (side, side), tuple(places)


def socket_angle(pin: int) -> float:
    """Where a socket's pin is round its ring, seen from the wiring side, in radians from
    the right, clockwise on the page (y down): the gap at the top, pin 1 just after it."""
    return math.radians(-90 + 360 * pin / SOCKET_PLACES)


def switch_drawing(kind: SwitchKind) -> tuple[str, Hole, dict[str, Place]]:
    """A switch's shape, size and each lug's place by its pin name (A2, or 2 on a single
    pole), every pole's, drawn or not (D-384)."""
    letters = [p for p in POLE_LETTERS[: kind.poles].lower()] if kind.poles > 1 else [None]
    if kind.look == "rotary":
        size, rings = ring_drawing(kind.poles, len(kind.throws))
        places = {lug_name(kind, pole, lug): at for pole, ring in zip(letters, rings, strict=True)
                  for lug, at in zip(kind.lugs, ring, strict=True)}  # fmt: skip
        return ROTARY, size, places
    throws = list(kind.throws)
    half = len(throws) // 2
    down = [*throws[:half], kind.common, *throws[half:]]  # lug 1 at the top, the common mid
    keys = [lug_name(kind, pole, lug) for pole in letters for lug in kind.lugs]
    cells = [(i, down.index(lug)) for i in range(len(letters)) for lug in kind.lugs]
    shape = STOMP if kind.group == "Footswitch" else TOGGLE
    size, at = grid_drawing(cells, square=shape == STOMP)
    return shape, size, dict(zip(keys, at, strict=True))


def _lug_label(part: Part, pin: str, several: bool) -> str:
    """A lug's label: its pin ("2", "T", "+"), with the gang when a pot has several
    ("A2"; a switch pole's pins carry their letter already); a guitar's or amp's signal
    pin is its jack's tip."""
    label = "T" if isinstance(part, Guitar | AmpInput) and pin in ("out", "in") else pin
    label = "R" if isinstance(part, Guitar) and pin == "ring" else label
    return f"{part.ref[-1]}{label}" if several and not isinstance(part, Switch) else label


def _drawing(parts: list[Part], pins: list[str]) -> tuple[str, Hole, tuple[Place, ...]]:
    """How an off-board part is drawn, each of its lugs' `pins` placed: a switch by its
    type; anything else a row of lugs."""
    if isinstance(parts[0], Switch):
        shape, size, places = switch_drawing(parts[0].switch_kind)
        if all(pin in places for pin in pins):
            return shape, size, tuple(places[pin] for pin in pins)
    return (ROW, *row_drawing(len(pins)))


def _parts_of(circuit: Circuit, base: str, kind: str) -> list[Part]:
    """The circuit parts one parts-list item stands for: a pot's gangs, a switch's poles,
    a tube's triodes and heater, else the part itself."""
    chosen = chosen_where(circuit)
    return [p for p in circuit.parts if built_where(p, chosen) == "off-board" and (
        p.ref == base or (isinstance(p, Pot) and p.knob == base)
        or (isinstance(p, Switch) and p.switch == base)
        or (isinstance(p, Triode | Heater) and p.chip == base))]  # fmt: skip


def _kind(parts: list[Part]) -> str:
    part = parts[0]
    if isinstance(part, Triode | Heater):
        return "tube"
    return part.type


def tube_pin_word(part: Part, pin: str, models: ModelLibrary) -> str:
    """A tube pin in words ("plate", "heater"); the heater's CT pin is the `SCREEN` on a
    tube whose heater has no centre tap (D-482)."""
    if (pin == "CT" and isinstance(part, Heater) and part.model in models
            and not models.get(part.model).heater_tap):  # fmt: skip
        return SCREEN
    return TUBE_PIN_WORDS[pin]


def _tube_lugs(parts: list[Part], nets: Nets, models: ModelLibrary) -> list[Lug] | None:
    """A tube's lugs by its socket's pin numbers, 1 to 9, each labelled with its number;
    None when its model has no pin numbers (then it's drawn as a row by pin name)."""
    numbered = [(pin_number(p, pin, models), p, pin) for p in parts for pin in pin_offsets(p)]
    if any(n is None for n, _, _ in numbered):
        return None
    return [Lug(f"{p.ref}.{pin}", str(n), nets.net_of(p.ref, pin),
                f"{p.ref} {tube_pin_word(p, pin, models)}")
            for n, p, pin in sorted(numbered, key=lambda x: x[0] or 0)]  # fmt: skip


def off_board_items(circuit: Circuit, nets: Nets, board: Mapping[str, BoardPart],
                    models: ModelLibrary, wired: Iterable[str] = ()) -> list[OffItem]:  # fmt: skip
    """Every off-board part the Board view shows beside the board, in the parts list's
    order; then the guitar input's and the amp's loose wire ends where no jack is drawn
    (`loose_end`); then a supply's tagged wire for each supply the board needs that no
    drawn part brings (D-510): one GND for everything undrawn (the jacks' sleeves, the
    supply's ground). Ground is brought by a battery or DC jack on it, or a drawn jack's
    sleeve. A supply's tagged wire already wired (`wired`, the board's lugs) stays where
    nothing drawn brings it: it may be the board's only way to it, and soldered."""
    items: list[OffItem] = []
    brought: set[str] = set()
    for line in bom(circuit, models):
        if line.where != "off-board":
            continue
        for named in line.refs:
            base = named.split(" ")[0]
            parts = _parts_of(circuit, base, line.part.lower())
            if not parts:
                continue
            several = len(parts) > 1
            tube = _tube_lugs(parts, nets, models) if _kind(parts) == "tube" else None
            lugs = tube or [Lug(f"{p.ref}.{pin}", _lug_label(p, pin, several),
                                nets.net_of(p.ref, pin))
                            for p in parts for pin in pin_offsets(p)]  # fmt: skip
            if isinstance(parts[0], SUPPLY_PARTS):
                brought |= {lug.net for lug in lugs}
            if tube:
                shape, (size, places) = SOCKET, socket_drawing(int(lugs[-1].label))
                places = tuple(places[int(lug.label) - 1] for lug in lugs)
            else:
                shape, size, places = _drawing(parts, [lug.end.split(".")[1] for lug in lugs])
            label = getattr(parts[0], "label", None) or ""
            items.append(OffItem(base, named, _kind(parts), line.value, line.details,
                                 tuple(lugs), shape, size, places, label=label))  # fmt: skip
    items = [_with_role(i, circuit, nets) for i in items]
    items += [loose_end(p, nets) for p in jackless_ends(circuit)]
    if any(lug.net == GROUND and lug.label in (SLEEVE, GROUND)
           for i in items if i.kind == "jack" for lug in i.lugs):  # fmt: skip
        brought.add(GROUND)
    carried = {nets.net_of(*pin) for part in board.values() for pin in part.pins.values()}
    supplies = {*circuit.power.rails, GROUND}
    wanted = (supplies & carried | supplies & set(wired)) - brought
    for s in sorted(wanted, key=lambda s: (s == GROUND, s)):
        size, places = flags_drawing(1)
        name = "Ground" if s == GROUND else s
        tag = GROUND if s == GROUND else volts_tag(circuit.power.rails[s])
        details = _ground_words(items) if s == GROUND else "a wire from the supply"
        items.append(OffItem(s, name, SUPPLY, "", details, (Lug(s, tag, s),),
                             FLAGS, size, places))  # fmt: skip
    return items


def _with_role(item: OffItem, circuit: Circuit, nets: Nets) -> OffItem:
    """A drawn jack with its `role`: IN with its tip on the guitar's net, OUT on the amp's."""
    if item.kind != "jack":
        return item
    roles = {nets.net_of(p.ref, SIGNAL_PINS[p.type]): END_TAGS[SIGNAL_PINS[p.type]]
             for p in circuit.parts if isinstance(p, Guitar | AmpInput)}  # fmt: skip
    tip = next((lug.net for lug in item.lugs if lug.end.endswith(".T")), None)
    return replace(item, role=roles.get(tip or "", ""))


def _ground_words(items: list[OffItem]) -> str:
    """What the one GND wire joins (D-510): "the input and output jacks' sleeves and the
    supply's ground"."""
    ends = [{INPUT: "input", OUTPUT: "output"}[i.name] for i in items if i.kind == END]
    if not ends:
        return "the supply's ground"
    jacks = "jacks' sleeves" if len(ends) > 1 else "jack's sleeve"
    return f"the {' and '.join(ends)} {jacks} and the supply's ground"


def volts_tag(volts: float) -> str:
    """A supply's tag: its voltage, "9V", "-9V", "18V"."""
    return f"{volts:g}V"


def loose_end(part: Guitar | AmpInput, nets: Nets) -> OffItem:
    """The tagged wires standing for an undrawn jack (the guitar's input, the amp's, D-510):
    one from each of the part's pins, tagged IN or OUT (a TRS input's ring RING). Its
    sleeve goes to the one GND tag, shared with everything undrawn (`off_board_items`)."""
    lugs = [Lug(f"{part.ref}.{pin}", END_TAGS.get(pin, pin.upper()), nets.net_of(part.ref, pin))
            for pin in pin_offsets(part)]  # fmt: skip
    size, places = flags_drawing(len(lugs))
    name = INPUT if isinstance(part, Guitar) else OUTPUT
    return OffItem(part.ref, name, END, "", "a wire, no jack drawn", tuple(lugs), FLAGS, size,
                   places)  # fmt: skip


def without_spare_wires(layout: Layout, items: Iterable[OffItem], circuit: Circuit) -> Layout:
    """`layout` without the wires from a supply's tag no longer offered (D-510): a drawn
    battery, DC jack or jack's sleeve brings that supply, so the wire stands for nothing."""
    offered = {lug.end for item in items for lug in item.lugs}
    spare = {*circuit.power.rails, GROUND} - offered
    kept = tuple(w for w in layout.wires if w.lug not in spare and w.to not in spare)
    return layout if len(kept) == len(layout.wires) else replace(layout, wires=kept)


def lug_nets(items: Iterable[OffItem]) -> dict[str, str]:
    """Every lug's end → its net."""
    return {lug.end: lug.net for item in items for lug in item.lugs}


def _natural(text: str) -> list[object]:
    return [int(t) if t.isdigit() else t for t in re.split(r"(\d+)", text)]


def default_spots(items: list[OffItem], layout: Layout) -> dict[str, Hole]:
    """Where each off-board part is drawn when it hasn't been put anywhere (spec, *Wire it
    for me*): pots and the rest along the top in knob order, the input jack at the right,
    the output at the left, the supplies' symbols at the bottom left corner; footswitches below the
    board, side by side round its middle, and then the jacks at the bottom of their sides,
    so the wires between them are short (D-384). Each spot its drawing's top left hole,
    clear of the board's margin."""
    spots: dict[str, Hole] = {}
    above = -MARGIN - GAP
    below = layout.strips + MARGIN + GAP - 1
    left = -MARGIN - GAP
    right = layout.columns + MARGIN + GAP - 1
    stomps = [i for i in items if i.shape == STOMP]
    span = sum(i.size[0] for i in stomps) + GAP * (len(stomps) - 1)
    under = max(left + GAP, (layout.columns - span) // 2)
    jacks = 0 if not stomps else max(0, layout.strips - 3)
    column = 0
    supply_left = left + 1
    for item in sorted(items, key=lambda i: (i.kind != "pot", _natural(i.ref))):
        width, height = item.size
        if item.ref == "IN" or item.name == INPUT:
            spots[item.ref] = (right, jacks)
        elif item.ref == "OUT" or item.name == OUTPUT:
            spots[item.ref] = (left - width + 1, jacks)
        elif item.kind == SUPPLY:
            supply_left -= width + (GAP if supply_left <= left else 0)
            spots[item.ref] = (supply_left, below)
        elif item.shape == STOMP:
            spots[item.ref] = (under, below)
            under += width + GAP
        else:
            spots[item.ref] = (column, above - height + 1)
            column += width + GAP
    return spots
