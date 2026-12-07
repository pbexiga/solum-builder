"""Each board part's footprint (D-367): how its legs may sit and what its body covers,
from the footprints table (`library/guides/footprints.yaml`), and which circuit pin each
leg carries. A chip of several units is one board part (IC1), its legs its pin numbers.
"""

import math
import re
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from functools import cache
from itertools import pairwise
from typing import Literal, NamedTuple

from solum.circuit.parts import pin_offsets
from solum.circuit.schema import (
    CHIP_UNITS,
    POLARISED,
    Bjt,
    Capacitor,
    ChargePump,
    ChipUnit,
    Circuit,
    Diode,
    Inductor,
    Jfet,
    Led,
    Mc34063,
    Mosfet,
    Part,
    PowerUnit,
    Regulator,
    Resistor,
    Switch,
    Timer,
    Trimmer,
)
from solum.circuit.switches import POLE_LETTERS, lug_name
from solum.export import built_where, chosen_where
from solum.guides import AxialSize, FootprintTable, InlineSize, PatternSize, RadialSize
from solum.markings import resistor_bands
from solum.models import Model, ModelError, ModelLibrary
from solum.rules.checks import DEFAULT_RATING_W
from solum.stripboard.board import PITCH, Hole
from solum.units import parse_value
from solum.words import with_article

Shape = Literal["axial", "radial", "inline", "pattern", "dip", "sil"]
Offsets = tuple[tuple[str, int, int], ...]  # a pattern's legs: (leg, column, strip) its own way
PinRef = tuple[str, str]
# in a package's name; SOD- only for the surface-mount outlines (SOD-57 is an axial glass
# body, the BYV26's, D-443)
SURFACE_MOUNT = ("SMD", "SC-59", "SC-70", "SOT-", "SOD-123", "SOD-323", "SOD-523", "SOD-923")


@dataclass(frozen=True)
class Footprint:
    """`steps`: the leg spacings, in holes (an inline's step; a radial's from the first up,
    no most, D-410: the steps are the spans the layout help tries);
    `flat`/`stand`: an axial's least span lying flat and standing (D-410); the body in mm
    (`length` along the legs' line, `width` across, or `diameter`; none: covers no hole);
    `order`: the legs in a line or a chip's, in pin order; `row_holes`: a DIP's rows apart;
    `package`: the table's package it was sized by, for the drawing (an inline part's);
    a `pattern`'s legs at fixed `offsets`, turned any way, `mirrors` whether it may also
    go mirrored (its legs' names reversed), `arrangement` how its legs go, in words (the
    triangle trimmer, D-393; a four-legged inductor, D-448)."""

    shape: Shape
    steps: tuple[int, ...] = ()
    flat: int = 0
    stand: int = 0
    length: float = 0.0
    width: float = 0.0
    diameter: float = 0.0
    order: tuple[str, ...] = ()
    row_holes: int = 0
    package: str = ""
    offsets: Offsets = ()
    mirrors: bool = False
    arrangement: str = ""


@dataclass(frozen=True)
class BoardPart:
    """A part as the board sees it: `pins` the circuit pin on each leg; `free` legs carry
    a pin the drawing doesn't use (a chip's offset null): alone on their strip; any other
    leg not in `pins` is a no-connect, free to share."""

    ref: str
    footprint: Footprint
    pins: dict[str, PinRef]
    free: frozenset[str] = field(default_factory=frozenset)
    kind: str = ""  # its type, for the words: resistor, bjt, chip...

    @property
    def legs(self) -> tuple[str, ...]:
        """Its leg names: in a line's or a chip's order, else its pins'."""
        return self.footprint.order or tuple(self.pins)


class NoFootprint(ValueError):
    """A part the table has no size for (plain-English message)."""


def _by_package[S: RadialSize | InlineSize](sizes: Iterable[S], package: str) -> S | None:
    """The entry whose `package` starts the model's package name, the longest match."""
    fits = [s for s in sizes if s.package and package.startswith(s.package)]
    return max(fits, key=lambda s: len(s.package or ""), default=None)


def _radial(size: RadialSize) -> Footprint:
    return Footprint("radial", tuple(size.holes), length=size.length, width=size.width,
                     diameter=size.diameter)  # fmt: skip


def _inline(size: InlineSize, order: tuple[str, ...]) -> Footprint:
    return Footprint("inline", tuple(size.holes), length=size.length, width=size.width,
                     diameter=size.diameter, order=order, package=size.package or "")  # fmt: skip


ADAPTER_PACKAGE = "TO-92"  # what a surface-mount transistor's adapter takes (D-392)
ADAPTER_ORDER = {"jfet": ("D", "S", "G")}  # Aion's JFET adapter, as the J201; others keep 1-2-3


def surface_mount(model: Model) -> bool:
    """Whether the model's package is surface-mount (its name says so)."""
    package = model.info.package
    return package is not None and any(word in package.name for word in SURFACE_MOUNT)


def _package(model: Model, ref: str, adapter: bool = False) -> str:
    """The model's package, or the adapter's when a surface-mount part is on one (D-392)."""
    if model.info.package is None:
        raise NoFootprint(
            f"{ref}'s model {model.info.id} has no package with pin numbers, so its legs "
            "can't be placed. Choose a model that has one."
        )
    package = model.info.package.name
    if surface_mount(model):
        if adapter:
            return ADAPTER_PACKAGE
        raise NoFootprint(
            f"{ref}'s {model.info.id} is surface-mount ({package}): it can't go on a "
            "stripboard. Choose a through-hole model for it, or put it on a TO-92 adapter "
            "(its Mounting)."
        )
    return package


def _pin_order(model: Model) -> tuple[str, ...]:
    pins = model.part_pins()
    return tuple(sorted(pins, key=lambda p: pins[p]))


def column_rows(sizes: Sequence[RadialSize], rating_v: float | None) -> list[RadialSize] | None:
    """The rows a capacitor rated `rating_v` is sized by (D-447): its rated-voltage column,
    the lowest at or above its rating (no rating: the lowest); every row when the table
    has no columns (any rating); None when every column is under its rating. A part takes
    the first row that holds its value: under the column's smallest value, its case."""
    columns = sorted({s.max_v for s in sizes if s.max_v is not None})
    if not columns:
        return list(sizes)
    column = next((v for v in columns if rating_v is None or v >= rating_v * 0.999), None)
    return None if column is None else [s for s in sizes if s.max_v == column]


def _patterned(ref: str, size: PatternSize, kind: str) -> BoardPart:
    """A part on legs at fixed holes (D-448): its two pins on `size.pins`, the other legs
    holding it down, connected to nothing."""
    offsets = tuple((leg, x, y) for leg, x, y in size.offsets)
    order = tuple(leg for leg, _, _ in offsets)
    shape = Footprint("pattern", (1,), length=size.length, width=size.width,
                      diameter=size.diameter, order=order, offsets=offsets,
                      arrangement=size.arrangement)  # fmt: skip
    pins = {size.pins[0]: (ref, "1"), size.pins[1]: (ref, "2")}
    return BoardPart(ref, shape, pins, kind=kind)


def two_leg_footprint(part: Part, models: ModelLibrary, table: FootprintTable) -> Footprint:
    """A resistor's, inductor's, capacitor's, diode's or on-board LED's footprint."""
    ref = part.ref
    if isinstance(part, Resistor):
        watts = part.rating_w or DEFAULT_RATING_W
        size = next((s for s in table.axial["resistor"] if (s.max_watts or 0) >= watts), None)
        if size is None:
            raise NoFootprint(f"There's no board size for a {watts:g} W resistor ({ref}) yet.")
        return Footprint("axial", flat=size.flat, stand=size.stand, length=size.length,
                         width=size.diameter)  # fmt: skip
    if isinstance(part, Inductor):  # a listed power one by its kind (D-448), else one size (D-437)
        listed = next((s for s in table.radial.get("inductor", []) if s.package == part.kind),
                      None)  # fmt: skip
        if listed is not None:
            return _radial(listed)
        coil = table.axial["inductor"][0]
        return Footprint("axial", flat=coil.flat, stand=coil.stand, length=coil.length,
                         width=coil.diameter)  # fmt: skip
    if isinstance(part, Diode):
        package = _package(models.get(part.model), ref)
        axial = next((s for s in table.axial["diode"] if package.startswith(s.package or "-")),
                     None)  # fmt: skip
        if axial is None:
            raise NoFootprint(f"There's no board size for {ref}'s package ({package}) yet.")
        return Footprint("axial", flat=axial.flat, stand=axial.stand, length=axial.length,
                         width=axial.diameter)  # fmt: skip
    if isinstance(part, Led):
        package = _package(models.get(part.model), ref)
        led = _by_package(table.radial["led"], package)
        if led is None:
            raise NoFootprint(f"There's no board size for {ref}'s package ({package}) yet.")
        return _radial(led)
    if isinstance(part, Capacitor):
        if part.kind is None:
            raise NoFootprint(
                f"{ref} has no type, so its size isn't known: set its type (film, "
                "electrolytic...) in its properties."
            )
        value = parse_value(part.value)

        def holds(size: AxialSize | RadialSize) -> bool:
            return parse_value(size.max_value or "0") >= value * 0.999

        if part.axial and part.kind == "electrolytic":  # D-411
            flat = next((s for s in table.axial["electrolytic"] if holds(s)), None)
            if flat is None:
                raise NoFootprint(
                    f"There's no board size for an axial electrolytic as big as {ref} yet."
                )
            return Footprint("axial", flat=flat.flat, stand=flat.stand, length=flat.length,
                             width=flat.diameter)  # fmt: skip
        sizes = table.radial.get(part.kind)
        if sizes is None:
            raise NoFootprint(f"There's no board size for {part.kind} capacitors ({ref}) yet.")
        rows = column_rows(sizes, part.rating_v)
        if rows is None:
            raise NoFootprint(
                f"There's no board size for {with_article(part.kind)} rated {part.rating_v:g} V "
                f"({ref}) yet."
            )
        cap = next((s for s in rows if holds(s)), None)
        if cap is None:
            raise NoFootprint(
                f"There's no board size for {with_article(part.kind)} as big as {ref} yet."
            )
        return _radial(cap)
    raise NoFootprint(f"There's no board size for {part.type}s ({ref}) yet.")


def _three_leg(part: Bjt | Jfet | Mosfet | Regulator, models: ModelLibrary,
               table: FootprintTable) -> BoardPart:  # fmt: skip
    model = models.get(part.model)
    on_adapter = getattr(part, "adapter", False) and surface_mount(model)
    package = _package(model, part.ref, on_adapter)
    size = _by_package(table.inline, package)
    if size is None:
        raise NoFootprint(f"There's no board size for {part.ref}'s package ({package}) yet.")
    order = ADAPTER_ORDER.get(part.type, _pin_order(model)) if on_adapter else _pin_order(model)
    pins = {pin: (part.ref, pin) for pin in order}
    return BoardPart(part.ref, _inline(size, order), pins, kind=part.type)


_CHIP_PACKAGE = re.compile(r"(\d+)-pin (DIP|SIL)")


def _chip(ref: str, units: Sequence[Part], model: Model, table: FootprintTable) -> BoardPart:
    """A chip, its units and power unit together: legs by pin number."""
    package = _package(model, ref)
    found = _CHIP_PACKAGE.match(package)
    if found is None:
        raise NoFootprint(f"There's no board size for {ref}'s package ({package}) yet.")
    count = int(found.group(1))
    order = tuple(str(n) for n in range(1, count + 1))
    pins: dict[str, PinRef] = {}
    for unit in units:
        half = getattr(unit, "half", None)
        for pin in pin_offsets(unit):
            number = model.pin_number(pin, half) or (int(pin) if pin.isdigit() else None)
            if number is not None:
                pins[str(number)] = (unit.ref, pin)
    named = model.info.package.pins if model.info.package else {}
    free = frozenset(str(n) for p, n in named.items() if p != "nc" and str(n) not in pins)
    if found.group(2) == "DIP":
        shape = Footprint("dip", width=table.dip.width, order=order, row_holes=table.dip.row_holes)
    else:
        shape = Footprint("sil", (1,), length=count * PITCH, width=table.sil.width, order=order)
    return BoardPart(ref, shape, pins, free, kind="chip")


def _dip_switch(ref: str, poles: Sequence[Switch], table: FootprintTable) -> BoardPart:
    """A DIP switch, its poles together as a chip's DIP (D-397): switch k (pole k) from
    pin k, its lug 1, to the pin across from it, its lug 2."""
    kind = poles[0].switch_kind
    count = 2 * kind.poles
    pins: dict[str, PinRef] = {}
    for part in poles:
        k = POLE_LETTERS.index(part.pole.upper()) + 1 if part.pole else 1
        pins[str(k)] = (part.ref, lug_name(kind, part.pole, "1"))
        pins[str(count + 1 - k)] = (part.ref, lug_name(kind, part.pole, "2"))
    size = table.dip_switch
    order = tuple(str(n) for n in range(1, count + 1))
    shape = Footprint("dip", length=kind.poles * PITCH + size.extra, width=size.width,
                      order=order, row_holes=size.row_holes)  # fmt: skip
    return BoardPart(ref, shape, pins, kind="switch")


def board_ref(part: Part) -> str:
    """The board part a circuit part is on: a chip unit's chip (`IC1` for `IC1A`), a
    switch pole's switch (`SW3` for `SW3A`), else its own ref."""
    if isinstance(part, Switch):
        return part.switch
    return part.chip if isinstance(part, (PowerUnit, *CHIP_UNITS)) else part.ref


def board_refs(circuit: Circuit) -> set[str]:
    """Every board part the circuit has, placeable now or not (D-376)."""
    chosen = chosen_where(circuit)
    return {board_ref(p) for p in circuit.parts if built_where(p, chosen) == "board"}


def one_board_part(part: Part, models: ModelLibrary, table: FootprintTable) -> BoardPart:
    """A part that isn't a chip's unit as it goes on the board; `NoFootprint` or
    `ModelError` saying why when it can't."""
    if isinstance(part, ChargePump | Mc34063 | Timer):
        return _chip(part.ref, [part], models.get(part.model), table)
    if isinstance(part, Switch):
        if part.switch_kind.group != "DIP":
            raise NoFootprint(f"There's no board size for a {part.switch_kind.short} switch yet.")
        return _dip_switch(part.switch, [part], table)
    if isinstance(part, Bjt | Jfet | Mosfet | Regulator):
        return _three_leg(part, models, table)
    if isinstance(part, Trimmer):
        order = ("1", "2", "3")
        pins = {pin: (part.ref, pin) for pin in order}
        if part.style == "inline":
            return BoardPart(part.ref, _inline(table.trimmer, order), pins, kind="trimmer")
        size = table.trimmer_triangle
        shape = Footprint("pattern", (1,), length=size.length, width=size.width, order=order,
                          offsets=TRIANGLE, mirrors=True, arrangement=TRIANGLE_WORDS)  # fmt: skip
        return BoardPart(part.ref, shape, pins, kind="trimmer")
    if isinstance(part, Inductor):
        pattern = next((s for s in table.pattern if s.package == part.kind), None)
        if pattern is not None:
            return _patterned(part.ref, pattern, part.type)
    footprint = two_leg_footprint(part, models, table)
    pins = {pin: (part.ref, pin) for pin in pin_offsets(part)}
    return BoardPart(part.ref, footprint, pins, kind=part.type)


def board_parts(circuit: Circuit, models: ModelLibrary,
                table: FootprintTable) -> tuple[dict[str, BoardPart], list[str]]:  # fmt: skip
    """The parts that go on the board, by board ref, and what can't go on one (plain
    English, one sentence per part)."""
    found: dict[str, BoardPart] = {}
    problems: list[str] = []
    chips: dict[str, list[ChipUnit | PowerUnit]] = {}
    switches: dict[str, list[Switch]] = {}
    chosen = chosen_where(circuit)
    for part in circuit.parts:
        if built_where(part, chosen) != "board":
            continue
        try:
            if isinstance(part, (PowerUnit, *CHIP_UNITS)):
                chips.setdefault(part.chip, []).append(part)
            elif isinstance(part, Switch) and part.switch_kind.group == "DIP":
                switches.setdefault(part.switch, []).append(part)
            else:
                found[part.ref] = one_board_part(part, models, table)
        except (NoFootprint, ModelError) as err:
            if str(err) not in problems:
                problems.append(str(err))
    for chip, units in chips.items():
        try:
            model = models.get(units[0].model)
            found[chip] = _chip(chip, units, model, table)
        except (NoFootprint, ModelError) as err:
            problems.append(str(err))
    for ref, poles in switches.items():
        found[ref] = _dip_switch(ref, poles, table)
    return found, problems


def look(part: BoardPart, circuit_part: Part | None) -> dict[str, object]:
    """How a board part is marked, for its realistic drawing (D-378): a resistor's colour
    bands (`markings.resistor_bands`, 4 bands with a gold 5 % one; none when its value has
    no code), the leg on a polarised capacitor's − stripe, the leg at a diode's band or an
    LED's flat (the cathode), a TO-92's flat face (its legs as read from the face, left to
    right: the package's pin order)."""
    if isinstance(circuit_part, Resistor):
        try:
            bands = resistor_bands(parse_value(circuit_part.value))
        except ValueError:
            bands = None
        return {"bands": [*bands, "gold"]} if bands else {}
    if isinstance(circuit_part, Capacitor) and circuit_part.kind in POLARISED:
        return {"minus": "2"}
    if isinstance(circuit_part, Diode | Led):
        return {"cathode": "K"}
    if part.footprint.package == "TO-92":
        return {"face": True}
    return {}


def drawing_data(parts: dict[str, BoardPart], circuit: Circuit) -> dict[str, dict[str, object]]:
    """What the Board view draws each board part from (D-368), as plain JSON: its shape,
    legs in order, the spacings allowed, the body in mm, `refs` the circuit parts on it
    (a chip's units), so selecting it lights them on the schematic, `look`, its markings
    (D-378), and a capacitor's kind (`capacitor`: film, ceramic, electrolytic...)."""
    kinds = {p.ref: p for p in circuit.parts}
    out: dict[str, dict[str, object]] = {}
    for ref, part in sorted(parts.items()):
        fp = part.footprint
        out[ref] = {
            "shape": fp.shape, "kind": part.kind, "legs": list(part.legs),
            "steps": list(fp.steps), "flat": fp.flat, "stand": fp.stand,
            "length": fp.length, "width": fp.width, "diameter": fp.diameter,
            "row_holes": fp.row_holes,
            "offsets": [list(o) for o in fp.offsets], "mirrors": fp.mirrors,
            "refs": sorted({pin[0] for pin in part.pins.values()} or {ref}),
            "look": look(part, kinds.get(ref)),
        }  # fmt: skip
        cap = kinds.get(ref)
        if isinstance(cap, Capacitor) and cap.kind:  # a film cap's short legs, said (D-420)
            out[ref]["capacitor"] = cap.kind
    return out


def _line(holes: list[Hole]) -> tuple[int, int] | None:
    """The unit step from each hole to the next when they're in a straight row or column
    with equal gaps, as (dx, dy) in holes, else None."""
    (x0, y0), (x1, y1) = holes[0], holes[1]
    dx, dy = x1 - x0, y1 - y0
    if (dx == 0) == (dy == 0):
        return None
    for (ax, ay), (bx, by) in pairwise(holes):
        if (bx - ax, by - ay) != (dx, dy):
            return None
    return dx, dy


def dip_legs(pins: int, pin1: Hole, turned: bool = False, row_holes: int = 3) -> dict[str, Hole]:
    """A DIP's legs: pin 1 at `pin1`, pins down the left column and back up the right one
    `row_holes` to the right; `turned` (180°): pin 1 at `pin1` going up, the other row to
    the left."""
    half = pins // 2
    x, y = pin1
    sign = -1 if turned else 1
    legs = {}
    for k in range(half):
        legs[str(k + 1)] = (x, y + sign * k)
        legs[str(pins - k)] = (x + sign * row_holes, y + sign * k)
    return legs


# the triangle trimmer its own way: 1 above 3, the wiper a hole back to the left (D-393)
TRIANGLE: Offsets = (("1", 1, 0), ("2", 0, 1), ("3", 1, 2))
TRIANGLE_WORDS = (
    "1 and 3 two holes apart in a line, the wiper (2) a hole back from the middle of them"
)


def pattern_legs(offsets: Offsets, turns: int, at: Hole = (0, 0),
                 mirrored: bool = False) -> dict[str, Hole]:  # fmt: skip
    """A pattern's legs turned a quarter clockwise `turns` times, the corner of their box
    at `at`; `mirrored`: its legs' names reversed over the same holes (a triangle trimmer's
    ends 1 and 3 changed round: it turns the other way to set, which a trimmer doesn't
    mind, the user, D-393)."""
    names = [leg for leg, _, _ in offsets]
    if mirrored:
        names.reverse()
    legs = {name: (x, y) for name, (_, x, y) in zip(names, offsets, strict=True)}
    for _ in range(turns % 4):
        legs = {leg: (-y, x) for leg, (x, y) in legs.items()}
    x0, y0 = min(x for x, _ in legs.values()), min(y for _, y in legs.values())
    return {leg: (x - x0 + at[0], y - y0 + at[1]) for leg, (x, y) in legs.items()}


def leg_problem(part: BoardPart, legs: dict[str, Hole], standing: bool) -> str | None:
    """What's wrong with where the legs are, in plain English, or None."""
    fp = part.footprint
    names = set(part.legs)
    if set(legs) != names:
        want = ", ".join(sorted(names))
        return f"{part.ref} needs exactly its legs placed ({want})."
    if standing and fp.shape != "axial":
        return f"{part.ref} can't be stood up: only resistors and diodes stand."
    if fp.shape in ("axial", "radial"):
        a, b = legs.values()
        if standing and a[0] != b[0] and a[1] != b[1]:  # only one lying flat goes across (D-418)
            return f"{part.ref} standing needs its legs in one row or one column."
        span = math.hypot(a[0] - b[0], a[1] - b[1])  # a distance in holes: across too (D-418)
        if fp.shape == "radial" and _short(span, fp.steps[0]):  # no most: leads bent (D-410)
            return f"{part.ref}'s legs must be at least {_holes(fp.steps[0])} apart."
        if fp.shape == "axial" and standing and _short(span, fp.stand):
            return f"{part.ref} standing needs its legs at least {_holes(fp.stand)} apart."
        if fp.shape == "axial" and not standing and _short(span, fp.flat):
            return f"{part.ref} lying flat needs its legs at least {_holes(fp.flat)} apart."
        return None
    if fp.shape == "dip":
        count = len(fp.order)
        pin1 = legs["1"]
        options = (dip_legs(count, pin1, t, fp.row_holes) for t in (False, True))
        if legs not in list(options):
            return (
                f"{part.ref} sits across the strips: pins 1 to {count // 2} down one column, "
                f"the rest back up the column {fp.row_holes} holes over."
            )
        return None
    if fp.shape == "pattern":
        x0, y0 = min(x for x, _ in legs.values()), min(y for _, y in legs.values())
        mirrors = (False, True) if fp.mirrors else (False,)
        if all(legs != pattern_legs(fp.offsets, t, (x0, y0), m)
               for t in range(4) for m in mirrors):  # fmt: skip
            return f"{part.ref}'s legs: {fp.arrangement}."
        return None
    step = _line([legs[n] for n in fp.order])
    if step is None or abs(step[0] + step[1]) not in fp.steps:
        return f"{part.ref}'s legs go in a line, in order, {_holes_text(fp.steps)} apart."
    return None


def _short(span: float, least: int) -> bool:
    """Whether legs `span` holes apart (straight or across) are closer than `least`."""
    return span < least - 1e-9


def _holes(count: int) -> str:
    """'1 hole', '3 holes' (the browser's `spanProblem` says the same, D-417)."""
    return f"{count} {'hole' if count == 1 else 'holes'}"


def _holes_text(steps: tuple[int, ...]) -> str:
    """Leg steps in words: "1 hole", "1 or 2 holes", "2 to 4 holes"."""
    unit = "hole" if steps == (1,) else "holes"
    if len(steps) > 2 and list(steps) == list(range(steps[0], steps[-1] + 1)):
        return f"{steps[0]} to {steps[-1]} {unit}"
    return f"{' or '.join(str(n) for n in steps)} {unit}"


LEAD = 0.6  # mm: a ¼ W resistor's or a small diode's lead, bent over a standing body (D-403)


class Outline(NamedTuple):
    """A body's outline in mm: its box (`x0`..`y1`), a circle's `radius` (0: a box), and a
    box lying across the grid's `corners` (D-418; none when square to it: the box is it)."""

    x0: float
    y0: float
    x1: float
    y1: float
    radius: float = 0.0
    corners: tuple[tuple[float, float], ...] = ()

    def moved(self, dx: float, dy: float) -> "Outline":
        """The outline `dx`, `dy` mm along."""
        return Outline(self.x0 + dx, self.y0 + dy, self.x1 + dx, self.y1 + dy, self.radius,
                       tuple((x + dx, y + dy) for x, y in self.corners))  # fmt: skip


def _along(fp: Footprint, legs: Iterable[Hole]) -> tuple[float, float]:
    """The unit step along a body's length: a two-legged part's from one leg to the other
    (across the grid when it lies across, D-418); else along the row when its legs spread
    as far that way as down the column (a DIP's down its column)."""
    holes = list(legs)
    xs, ys = [h[0] for h in holes], [h[1] for h in holes]
    if fp.shape in ("axial", "radial") and len(holes) == 2:
        dx, dy = holes[1][0] - holes[0][0], holes[1][1] - holes[0][1]
        if dx and dy:
            n = math.hypot(dx, dy)
            return dx / n, dy / n
    if fp.shape != "dip" and max(xs) - min(xs) >= max(ys) - min(ys):
        return 1.0, 0.0
    return 0.0, 1.0


def body_room(part: BoardPart, legs: dict[str, Hole], standing: bool) -> float:
    """How far the body may slide each way from the middle of its legs, in holes (D-419):
    an axial part lying flat or a radial part, the legs' distance less its least span (an
    axial's flat span, a radial's pitch: the body plus a lead bend each end), halved; 0
    for any other part, a standing one, or legs at their least span."""
    fp = part.footprint
    if standing or fp.shape not in ("axial", "radial") or len(legs) != 2:
        return 0.0
    (ax, ay), (bx, by) = legs.values()
    least = fp.flat if fp.shape == "axial" else fp.steps[0]
    return max(0.0, (math.hypot(bx - ax, by - ay) - least) / 2)


def body_offset(part: BoardPart, legs: dict[str, Hole], standing: bool,
                body: float | None = None) -> float:  # fmt: skip
    """Where the body sits (D-419): its middle's distance from the middle of its legs,
    towards its last leg, in holes. `body` is the builder's, kept within `body_room`; none:
    the default, centred, but a radial whose legs are stretched past its pitch over its
    first leg (an electrolytic's +), as a part with one lead bent out sits."""
    room = body_room(part, legs, standing)
    if body is None:
        return -room if part.footprint.shape == "radial" else 0.0
    return min(max(body, -room), room)


def settled_body(part: BoardPart, legs: dict[str, Hole], standing: bool,
                 body: float | None) -> float | None:  # fmt: skip
    """`body` as a placed part keeps it (D-419): within its room, to a thousandth of a
    hole; none where that's the default (a part that can't slide included)."""
    if body is None:
        return None
    at = round(body_offset(part, legs, standing, body), 3)
    return None if abs(at - body_offset(part, legs, standing)) < 1e-6 else at


def _shift(part: BoardPart, legs: dict[str, Hole], standing: bool,
           body: float | None) -> tuple[float, float]:  # fmt: skip
    """The body's move from the middle of its legs, in holes (`body_offset` along them)."""
    offset = body_offset(part, legs, standing, body)
    if not offset:
        return 0.0, 0.0
    names = part.legs if set(part.legs) == set(legs) else tuple(legs)  # a test's bare part
    (ax, ay), (bx, by) = legs[names[0]], legs[names[-1]]
    n = math.hypot(bx - ax, by - ay)
    return offset * (bx - ax) / n, offset * (by - ay) / n


def body_holes(part: BoardPart, legs: dict[str, Hole], standing: bool,
               body: float | None = None) -> set[Hole]:  # fmt: skip
    """The holes the part's body covers, its own legs left out (legs already checked); a
    chip's, the holes between its rows (D-401). `body`: where it's slid to (D-419)."""
    fp = part.footprint
    if standing or not (fp.diameter or fp.length or fp.shape == "dip"):
        return set()
    x0 = min(h[0] for h in legs.values())
    y0 = min(h[1] for h in legs.values())
    shift = _shift(part, legs, standing, body)
    shape = _body_shape(fp, frozenset((h[0] - x0, h[1] - y0) for h in legs.values()), shift)
    return {(x + x0, y + y0) for x, y in shape}


def body_outline(part: BoardPart, legs: dict[str, Hole], standing: bool,
                 body: float | None = None) -> Outline | None:  # fmt: skip
    """The body's real outline in mm (hole (0, 0) at 0, 0), centred as `_body_shape`
    centres it: a circle's box and radius, or a box (radius 0), turned with its legs when
    they lie across the grid (D-418); None for no body (D-394). `body`: where it's slid
    to along its legs (D-419).
    A standing part's body is over its first leg, its lead bent over to the other: a box
    along the legs as wide as the body, from the body's far side to the lead's (D-403)."""
    fp = part.footprint
    if standing:
        if not fp.width:
            return None
        r = fp.width / 2
        (ax, ay), (bx, by) = legs[part.legs[0]], legs[part.legs[-1]]
        ux, uy = (bx > ax) - (bx < ax), (by > ay) - (by < ay)  # from the body to the lead
        ends = [(ax * PITCH - ux * r, ay * PITCH - uy * r),
                (bx * PITCH + ux * LEAD / 2, by * PITCH + uy * LEAD / 2)]  # fmt: skip
        across = (r * abs(uy), r * abs(ux))  # half the body's width, across the legs' line
        x0, x1 = sorted(x for x, _ in ends)
        y0, y1 = sorted(y for _, y in ends)
        return Outline(x0 - across[0], y0 - across[1], x1 + across[0], y1 + across[1])
    if not (fp.diameter or fp.length or fp.width):
        return None
    xs, ys = [h[0] for h in legs.values()], [h[1] for h in legs.values()]
    sx, sy = _shift(part, legs, standing, body)
    cx, cy = (min(xs) + max(xs)) / 2 + sx, (min(ys) + max(ys)) / 2 + sy
    cx, cy = cx * PITCH, cy * PITCH
    if fp.diameter:
        r = fp.diameter / 2
        return Outline(cx - r, cy - r, cx + r, cy + r, r)
    dx, dy = _along(fp, legs.values())
    length = fp.length or (len(fp.order) // 2) * PITCH
    if dx and dy:  # lying across the grid (D-418): its four corners, and the box round them
        hl, hw = length / 2, fp.width / 2
        corners = tuple((cx + a * hl * dx - b * hw * dy, cy + a * hl * dy + b * hw * dx)
                        for a, b in ((-1, -1), (1, -1), (1, 1), (-1, 1)))  # fmt: skip
        cxs, cys = [x for x, _ in corners], [y for _, y in corners]
        return Outline(min(cxs), min(cys), max(cxs), max(cys), 0.0, corners)
    hx, hy = (length / 2, fp.width / 2) if dx else (fp.width / 2, length / 2)
    return Outline(cx - hx, cy - hy, cx + hx, cy + hy)


def outline_overlap(a: Outline, b: Outline) -> float:
    """How far two bodies' outlines run into each other, in mm (0 or less: apart): two
    circles by their centres, a circle and a box by the box's point nearest the centre (the
    centre inside the box: the radius plus its way to the nearest side), two boxes by the
    lesser of their overlaps across and along (D-394). Used against a small margin only:
    the outlines are one maker's, so the amount is never shown (D-398). A body lying across
    the grid by the separating axes: the least its shapes overlap seen along any (D-418)."""
    if a.corners or b.corners:
        return _across_overlap(a, b)
    if a[4] and b[4]:
        ax, ay, bx, by = (a[0] + a[2]) / 2, (a[1] + a[3]) / 2, (b[0] + b[2]) / 2, (b[1] + b[3]) / 2
        return a[4] + b[4] - math.hypot(ax - bx, ay - by)
    if a[4] or b[4]:
        circle, box = (a, b) if a[4] else (b, a)
        cx, cy = (circle[0] + circle[2]) / 2, (circle[1] + circle[3]) / 2
        if box[0] <= cx <= box[2] and box[1] <= cy <= box[3]:
            return circle[4] + min(cx - box[0], box[2] - cx, cy - box[1], box[3] - cy)
        nx, ny = min(max(cx, box[0]), box[2]), min(max(cy, box[1]), box[3])
        return circle[4] - math.hypot(cx - nx, cy - ny)
    return min(min(a[2], b[2]) - max(a[0], b[0]), min(a[3], b[3]) - max(a[1], b[1]))


def _polygon(o: Outline) -> tuple[tuple[float, float], ...]:
    return o.corners or ((o.x0, o.y0), (o.x1, o.y0), (o.x1, o.y1), (o.x0, o.y1))


def _across_overlap(a: Outline, b: Outline) -> float:
    """`outline_overlap` with a box lying across the grid (D-418): along each box's sides'
    normals (and, for a circle, the line from its centre to the box's nearest corner) the
    two shapes' shadows overlap by some amount; the least of them (0 or less: apart)."""
    shapes = [o for o in (a, b) if not o.radius]
    axes = []
    for o in shapes:
        pts = _polygon(o)
        for (x0, y0), (x1, y1) in pairwise((*pts, pts[0])):
            n = math.hypot(x1 - x0, y1 - y0)
            axes.append(((y0 - y1) / n, (x1 - x0) / n))
    circle = next((o for o in (a, b) if o.radius), None)
    if circle is not None:
        cx, cy = (circle.x0 + circle.x1) / 2, (circle.y0 + circle.y1) / 2
        px, py = min(_polygon(shapes[0]), key=lambda p: math.hypot(p[0] - cx, p[1] - cy))
        n = math.hypot(px - cx, py - cy)
        if n > 1e-9:
            axes.append(((px - cx) / n, (py - cy) / n))

    def shadow(o: Outline, ax: float, ay: float) -> tuple[float, float]:
        if o.radius:
            c = (o.x0 + o.x1) / 2 * ax + (o.y0 + o.y1) / 2 * ay
            return c - o.radius, c + o.radius
        dots = [x * ax + y * ay for x, y in _polygon(o)]
        return min(dots), max(dots)

    def overlap(ax: float, ay: float) -> float:
        (a0, a1), (b0, b1) = shadow(a, ax, ay), shadow(b, ax, ay)
        return min(a1, b1) - max(a0, b0)

    return min(overlap(ax, ay) for ax, ay in axes)


@cache
def _body_shape(fp: Footprint, legs: frozenset[Hole],
                shift: tuple[float, float] = (0.0, 0.0)) -> frozenset[Hole]:  # fmt: skip
    """A body's holes for legs placed from (0, 0), its middle `shift` holes from theirs
    (slid, D-419): the same wherever the part sits, so worked out once per footprint, leg
    shape and shift (the search asks thousands of times)."""
    xs = [h[0] for h in legs]
    ys = [h[1] for h in legs]
    cx, cy = (min(xs) + max(xs)) / 2 + shift[0], (min(ys) + max(ys)) / 2 + shift[1]
    ux, uy = _along(fp, sorted(legs))  # a DIP's length runs down the columns (D-418: or across)
    reach = math.ceil(max(fp.diameter, fp.length, fp.width) / PITCH) + 1
    covered = set()
    for x in range(math.floor(cx) - reach, math.ceil(cx) + reach + 1):
        for y in range(math.floor(cy) - reach, math.ceil(cy) + reach + 1):
            dx, dy = (x - cx) * PITCH, (y - cy) * PITCH
            if fp.diameter:
                inside = dx * dx + dy * dy < (fp.diameter / 2) ** 2 - 1e-6
            else:
                length = fp.length or (len(fp.order) // 2) * PITCH
                along, across = dx * ux + dy * uy, dy * ux - dx * uy
                inside = abs(along) < length / 2 - 1e-6 and abs(across) < fp.width / 2 - 1e-6
            if inside:
                covered.add((x, y))
    return frozenset(covered - legs)
