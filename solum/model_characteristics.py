"""A model's characteristics: its own curves, drawn the way its datasheet draws them (the
Characteristics sheet, opened from Tools → Parts and datasheets, a part view and the
inspector's Model row).

Only the model's curves: no curve from a sheet is stored or shipped here; the sheet is a
link the user opens beside them. Each figure is a few DC sweeps of the model in the jig
its checks use (`model_checks`), through the app's simulator, whose engine caches every
netlist (`solum/cache.py`): a second opening runs nothing. Conditions are fixed per model,
from its record and its type; a triode's plate curves also come at pedal voltages (0 to
`PEDAL_VOLTS`), where our fits and the sheets part ways (D-426).

Types are added a phase at a time (`CHARACTERISTICS_TYPES`); a behavioural part has none:
what it does is a few numbers, already in its part view.
"""

import math
from collections import Counter
from collections.abc import Callable
from dataclasses import asdict, dataclass, field
from typing import Any

import numpy as np

from solum.analysis.triode import TRIODE_GRID_LOW, cutoff_grid, grid_steps, plate_axis
from solum.circuit.build import CircuitBuilder
from solum.model_checks import (
    CURVE_POINTS,
    OTA_LOAD,
    base_fed_jig,
    device_jig,
    diode_jig,
    inverter_jig,
    opamp_aol_jig,
    opamp_swing,
    ota_biased,
    ota_jig,
    polarity_sign,
    triode_jig,
)
from solum.models import Model, ModelLibrary
from solum.netlist import Ac, Dc
from solum.simulate import Simulator
from solum.units import format_quantity

# the model types that have figures
CHARACTERISTICS_TYPES = ("triode", "bjt", "jfet", "mosfet", "diode", "led", "opamp", "ota",
                         "inverter")  # fmt: skip
PEDAL_VOLTS = 30.0  # a triode's plate curves at pedal voltages: 0 to this
VA_DEFAULT = 300.0  # V: a triode's plate axis when its record has no `va_max`
TRANSFER_VA = (100.0, 250.0)  # V: a triode's transfer curves when its record has no point
GRID_CURRENT_VA = 12.0  # V: grid current at Blencowe's plate voltage (his Fig. 3, our fits')
GRID_CURRENT_SPAN = (-1.0, 1.0)  # V: grid to cathode, for its grid current
GRID_CURRENT_FLOOR = 1e-9  # A: its log axis starts here (a cut-off grid draws far less)
TYPICAL = "one typical unit, 25 °C"  # what every figure is


class NoCharacteristics(ValueError):
    """The model has no figures: an unknown id, or a type that has none (yet)."""


@dataclass(frozen=True)
class Axis:
    label: str  # as the sheet labels it: "Ia", "Va"
    unit: str  # the unit the values are in: "mA", "V"
    log: bool = False
    range: tuple[float | None, float | None] | None = None  # None (or an end None): the data's


@dataclass(frozen=True)
class Series:
    label: str  # the curve's own name: "−1.5 V", "Va 250 V"
    model: str  # whose curve it is: the model's id, or the one compared with
    x: list[float]
    y: list[float]
    limit: bool = False  # a rating drawn over the curves (a triode's Pa max), not a curve


@dataclass(frozen=True)
class Bar:
    """The sheet's min–max at its test point, from the record (`DatasheetRange`): a unit
    of the part can be anywhere along it, the curve is one typical unit."""

    x: float
    low: float
    high: float
    text: str  # where it's from, in words


@dataclass(frozen=True)
class Figure:
    id: str
    name: str  # the tab's: "Plate curves"
    x: Axis
    y: Axis
    conditions: str  # in the sheet's terms, to find the matching figure there
    series: list[Series]
    bars: list[Bar] = field(default_factory=list)
    # another view of the figure `of`, behind a toggle named `label` (a triode's pedal
    # voltages): shown in place of it while the toggle is on
    toggle: dict[str, str] | None = None


def has_characteristics(model: Model) -> bool:
    """Whether the model's type has figures."""
    return model.info.type in CHARACTERISTICS_TYPES


def characteristics(
    sim: Simulator, model: Model, compare: Model | None = None
) -> list[Figure]:  # fmt: skip
    """The model's figures, and `compare`'s drawn over them at the same conditions (a model
    of the same type). Raises `NoCharacteristics` for a type with none."""
    if not has_characteristics(model):
        raise NoCharacteristics(f"{model.id} has no characteristics to draw.")
    if compare is not None and compare.info.type != model.info.type:
        raise NoCharacteristics(f"{compare.id} isn't a {model.info.type}: compare like with like.")
    return FIGURES[model.info.type](sim, model, compare)


def figures_json(figures: list[Figure]) -> list[dict[str, Any]]:
    return [asdict(f) for f in figures]


def compare_choices(model: Model, models: ModelLibrary) -> list[str]:
    """The models a model can be compared with: every other model of its type, yours first,
    then stock (as the inspector's Model list)."""
    ids = [i for i in models.ids(model.info.type) if i != model.id]
    return [i for i in ids if models.get(i).yours] + [i for i in ids if not models.get(i).yours]


def stock_twin(model: Model, models: ModelLibrary, socket: str | None = None) -> str | None:
    """The stock model an added one is first compared with: the stock model of its type
    whose id its card's name holds (an added 12AX7A card: our 12AX7; the longest such id),
    else the stock tube of its `socket` (an added 6DJ8 in the ECC88's socket: our ECC88).
    None for a stock model, or when nothing is named."""
    if not model.yours:
        return None
    stock = [i for i in models.ids(model.info.type) if not models.get(i).yours]
    name = f"{model.info.source.card} {model.id}".upper()
    named = sorted((i for i in stock if i.upper() in name), key=len, reverse=True)
    if named:
        return named[0]
    return socket if socket in stock else None


# ---- triodes (D-426, D-427) -------------------------------------------------------------


def _ma(amps: np.ndarray) -> list[float]:
    return [round(float(a) * 1e3, 9) for a in amps]


def _plate(
    sim: Simulator, model: Model, grid: float, top: float
) -> tuple[list[float], list[float]]:
    """Plate current (mA) against plate voltage, 0 to `top`, at `grid` volts from the cathode."""
    sweep = sim.sweep(
        triode_jig(model.id, 0.0, grid).build(), Dc("V1", 0.0, top, top / CURVE_POINTS)
    )
    return [float(v) for v in sweep.sweep], _ma(sweep.currents["V1"])


def _transfer(
    sim: Simulator, model: Model, va: float, low: float
) -> tuple[list[float], list[float]]:
    """Plate current (mA) against grid voltage, `low` to 0 V, at a plate `va` volts."""
    sweep = sim.sweep(
        triode_jig(model.id, va, low).build(), Dc("V2", low, 0.0, -low / CURVE_POINTS)
    )
    return [float(v) for v in sweep.sweep], _ma(sweep.currents["V1"])


def _cutoff(sim: Simulator, model: Model, va: float) -> float:
    """Where the model stops conducting at plate voltage `va` (grid volts from the cathode)."""
    grid, ia = _transfer(sim, model, va, -max(va / TRIODE_GRID_LOW, 2.0))
    return cutoff_grid(grid, ia)


def _volts(v: float) -> str:
    """Volts as a sheet writes them on a chart: "−1.5 V", "250 V"."""
    return f"{v:g} V".replace("-", "\u2212")


def _steps(grids: list[float], name: str = "Vgk") -> str:
    """Grid steps in the sheet's words: "Vgk 0 to −3.5 V in 0.5 V steps"."""
    step = grids[1] - grids[0] if len(grids) > 1 else 0.0
    first = _volts(grids[0]).removesuffix(" V")
    return f"{name} {first} to {_volts(grids[-1])} in {_volts(abs(step))} steps" if step \
        else f"{name} {_volts(grids[0])}"  # fmt: skip


def _plate_figure(sim: Simulator, model: Model, compare: Model | None, top: float,
                  pedal: bool) -> Figure:  # fmt: skip
    """Ia against Va, a curve per grid voltage down to where the model cuts off at `top`;
    at full range, the plate's dissipation limit (`pa_max`) over them and the current axis
    up to the cathode's rating (`ik_max`), as a sheet's chart stops at its top."""
    ratings = model.info.ratings
    grids = grid_steps(_cutoff(sim, model, top), 0.0)
    series = [
        Series(f"{_volts(g)}", m.id, *_plate(sim, m, g, top))
        for m in (model, compare) if m is not None
        for g in grids
    ]  # fmt: skip
    y_top = None if pedal else ratings.get("ik_max", 0.0) * 1e3 or None
    if not pedal and (pa := ratings.get("pa_max")):
        low = pa / (y_top / 1e3) if y_top else top / 20  # where the limit leaves the chart
        va = np.geomspace(max(low, 1.0), top, 60)
        series.append(Series(f"Pa max {format_quantity(pa, 'W')}", model.id,
                             [float(v) for v in va], _ma(pa / va), limit=True))  # fmt: skip
    where = "pedal voltages" if pedal else f"Va to {_volts(top)}"
    return Figure(
        "plate-pedal" if pedal else "plate", "Plate curves",
        Axis("Va (plate to cathode)", "V", range=(0.0, top)),
        Axis("Ia (plate current)", "mA", range=(0.0, y_top) if y_top else None),
        f"{_steps(grids)}, {where}; cathode at 0 V; {TYPICAL}.",
        series,
        toggle={"of": "plate", "label": f"Pedal voltages (0–{PEDAL_VOLTS:g} V)"} if pedal else None,
    )  # fmt: skip


def _transfer_voltages(model: Model, top: float) -> list[float]:
    """The two plate voltages of a triode's transfer curves: where its record's sheet
    checks it (the two highest), with half the one when there's only one; else
    `TRANSFER_VA`. None above `top`."""
    points = sorted({v.conditions["va"] for v in model.info.validation if "va" in v.conditions})
    chosen = points[-2:] or [v for v in TRANSFER_VA if v <= top] or [top]
    if len(chosen) == 1:
        chosen = [round(chosen[0] / 2), chosen[0]]
    return [float(v) for v in chosen if v <= top] or [top]


def _bars(model: Model, voltages: list[float]) -> list[Bar]:
    """The record's sheet ranges of plate current at a point on one of the transfer curves."""
    return [
        Bar(at["vgk"], r["min"] * 1e3, r["max"] * 1e3,
            f"{r['source']}: {format_quantity(r['min'], 'A')} to "
            f"{format_quantity(r['max'], 'A')} at Va {_volts(at['va'])}, Vgk {_volts(at['vgk'])}")
        for r in model.datasheet_ranges("ia")
        if (at := r["at"]).get("va") in voltages and "vgk" in at
    ]  # fmt: skip


def _transfer_figure(sim: Simulator, model: Model, compare: Model | None,
                     top: float) -> Figure:  # fmt: skip
    voltages = _transfer_voltages(model, top)
    low = min(_cutoff(sim, model, max(voltages)), -0.5)
    series = [
        Series(f"Va {_volts(va)}", m.id, *_transfer(sim, m, va, low))
        for m in (model, compare) if m is not None
        for va in voltages
    ]  # fmt: skip
    return Figure(
        "transfer", "Transfer",
        Axis("Vgk (grid to cathode)", "V", range=(low, 0.0)),
        Axis("Ia (plate current)", "mA"),
        f"Va {' and '.join(_volts(v) for v in voltages)}; cathode at 0 V; {TYPICAL}.",
        series, _bars(model, voltages),
    )  # fmt: skip


def _grid_current(sim: Simulator, model: Model) -> tuple[list[float], list[float]]:
    lo, hi = GRID_CURRENT_SPAN
    jig = triode_jig(model.id, GRID_CURRENT_VA, lo).build()
    sweep = sim.sweep(jig, Dc("V2", lo, hi, (hi - lo) / CURVE_POINTS))
    amps = np.maximum(sweep.currents["V2"], GRID_CURRENT_FLOOR / 10)  # a log axis: none at 0
    return [float(v) for v in sweep.sweep], [float(a) for a in amps]


def _grid_figure(sim: Simulator, model: Model, compare: Model | None) -> Figure:
    series = [Series(m.id, m.id, *_grid_current(sim, m)) for m in (model, compare) if m is not None]
    return Figure(
        "grid", "Grid current",
        Axis("Vgk (grid to cathode)", "V", range=GRID_CURRENT_SPAN),
        Axis("Ig (grid current)", "A", log=True, range=(GRID_CURRENT_FLOOR, None)),
        f"Va {_volts(GRID_CURRENT_VA)}, as Blencowe's grid-current figure; cathode at 0 V; "
        f"{TYPICAL}. Grid current starts as the grid nears the cathode: what clamps a "
        "triode driven hard.",
        series,
    )  # fmt: skip


def _triode(sim: Simulator, model: Model, compare: Model | None) -> list[Figure]:
    """A triode's figures (the spec's table): plate curves, at full range and at pedal
    voltages; transfer at two plate voltages, with the sheet's min–max; grid current."""
    top = plate_axis(model.info.ratings.get("va_max", VA_DEFAULT))
    return [
        _plate_figure(sim, model, compare, top, pedal=False),
        _plate_figure(sim, model, compare, PEDAL_VOLTS, pedal=True),
        _transfer_figure(sim, model, compare, top),
        _grid_figure(sim, model, compare),
    ]


# ---- semiconductors: one sweep helper, then each type's figures ------------------------
# Every curve is drawn in N-channel (NPN) terms: a P-channel or PNP part is driven with its
# voltages turned round (`polarity_sign`) and its currents read the same way, as its sheet
# draws them with the signs dropped; the conditions line says so.

BJT_VCE = 5.0  # V: a BJT's gain and VBE curves when its record checks it at no VCE
BJT_VCE_LEAST = 1.0  # V: a check at a lower VCE is near saturation: not a gain curve's
BJT_IC = 0.1  # A: its current axis's top when its record has no `ic` rating
BJT_VBE_TOP = 1.2  # V: its base swept from 0 to this (cut at its rated current)
IC_FLOOR = 1e-6  # A: the gain and VBE curves start here (sheets start at 1 to 10 µA)
LEAKY = 10.0  # a curve that starts this far above `IC_FLOOR` started at the leakage
LEAK_SHARE = 1.0  # and where its base current passes the leakage it carries at VBE 0
OUTPUT_SHARE = 0.5  # the top output curve's base current gives about this share of rated IC
OUTPUT_VCE = 10.0  # V: the output curves' VCE axis (or less, to a lower VCEO)
OUTPUT_CURVES = 8  # at most this many base currents (or gate voltages), at least half
JFET_VDS = 15.0  # V: a JFET's or MOSFET's drain when its record tests IDSS at none
FET_VGS_SPAN = 10.0  # V: a JFET's or depletion MOSFET's gate swept this far to find cut-off
MOSFET_VDS = 10.0  # V: an enhancement MOSFET's transfer and output curves' drain
MOSFET_VGS_TOP = 10.0  # V: its gate swept to this (a sheet's usual 10 V drive)
MOSFET_ID = 0.2  # A: its current axis's top when its record has no `id_max`
RDS_VDS = 0.1  # V: RDS(on) read as this over the drain current (the ohmic region)
RDS_SPAN = 1000.0  # RDS(on) drawn from its lowest to this many times it
DIODE_TOP = {"diode": 3.0, "led": 4.5}  # V: a forward I-V swept from 0 to this
DIODE_IF = 0.1  # A: its current axis's top when its record has no `if_avg`
DIODE_FLOOR = 1e-6  # A: its forward I-V starts here
ZENER_PAST = 1.2  # a zener's reverse knee swept to this many times its VZ
ZENER_IZ = 3.0  # and its current to this many times its test current


def _curve(sim: Simulator, jig: CircuitBuilder, source: str, start: float, stop: float,
           sign: float = 1.0, meter: str = "V1",
           points: int = CURVE_POINTS) -> tuple[np.ndarray, np.ndarray]:  # fmt: skip
    """`meter`'s current against `source`'s volts, `source` swept `start` to `stop`, both
    in N-channel terms (`sign` −1 turns a P-channel or PNP part's round), `source` rising."""
    lo, hi = sorted((sign * start, sign * stop))
    sweep = sim.sweep(jig.build(), Dc(source, lo, hi, (hi - lo) / points))
    x, y = sign * sweep.sweep, sign * sweep.currents[meter]
    order = np.argsort(x)
    return x[order], y[order]


def _floats(a: np.ndarray, scale: float = 1.0) -> list[float]:
    return [round(float(v) * scale, 12) for v in a]


def _round_step(span: float, count: int) -> float:
    """A round step (1, 2, 2.5 or 5 times a power of ten) giving at most `count` steps."""
    decade = 10.0 ** math.floor(math.log10(span / count))
    return next(m * decade for m in (1.0, 2.0, 2.5, 5.0, 10.0) if m * decade * count >= span)


def _turned(model: Model, part: str) -> str:
    """What a P-type part's conditions line adds: its voltages turned round."""
    return f" A {part}: voltages and currents shown with their signs turned round." \
        if polarity_sign(model) < 0 else ""  # fmt: skip


def _checked_at(model: Model, key: str, quantities: tuple[str, ...], default: float,
                least: float = 0.0) -> float:  # fmt: skip
    """The `key` condition its record checks `quantities` at most often (a BJT's VCE, a
    FET's VDS), at `least` or more, else `default`."""
    seen = Counter(
        v.conditions[key] for v in model.info.validation
        if v.quantity in quantities and v.conditions.get(key, -1.0) >= least
    )  # fmt: skip
    return float(seen.most_common(1)[0][0]) if seen else default


def _both(model: Model, compare: Model | None) -> list[Model]:
    return [m for m in (model, compare) if m is not None]


RANGE_WORDS = {"hfe": ("hFE", ""), "vbe": ("VBE", "V"), "idss": ("IDSS", "A"),
               "gm": ("gm", "S")}  # name, unit  # fmt: skip
CONDITION_WORDS = {"supply": "VS ±"}  # a test condition's name in a bar's words, else its own


def _condition(key: str, value: float) -> str:
    """A record's test condition as a sheet writes it: "IC 2 mA", "VS ±15 V"."""
    unit = "A" if key[0] == "i" else "V"
    name = CONDITION_WORDS.get(key)
    return f"{name}{format_quantity(value, unit)}" if name else \
        f"{key.upper()} {format_quantity(value, unit)}"  # fmt: skip


def _range_bars(model: Model, quantity: str, key: str, at: float, x_key: str,
                scale: float = 1.0) -> list[Bar]:  # fmt: skip
    """The record's sheet min–max of `quantity` tested with `key` at `at` (a BJT's hFE at
    its curve's VCE), each a bar at its `x_key` condition (0 when there's none: IDSS)."""

    name, unit = RANGE_WORDS[quantity]

    def value(v: float, u: str) -> str:
        return format_quantity(v, u) if u else f"{v:g}"

    def text(r: dict[str, Any]) -> str:
        where = ", ".join(_condition(k, v) for k, v in r["at"].items())
        spread = f"{value(r['min'], unit)} to {value(r['max'], unit)}"
        return f"{r['source']}: {name} {spread} at {where}"

    return [
        Bar(float(r["at"].get(x_key, 0.0)), r["min"] * scale, r["max"] * scale, text(r))
        for r in model.datasheet_ranges(quantity)  # type: ignore[arg-type]
        if math.isclose(r["at"].get(key, math.nan), at)
    ]  # fmt: skip


# ---- BJTs ------------------------------------------------------------------------------


def _bjt_base(sim: Simulator, model: Model, vce: float) -> tuple[np.ndarray, ...]:
    """(VBE, IC, IB), the base swept with the collector held at `vce`, from `IC_FLOOR` to
    its rated current; only where the base draws `LEAK_SHARE` times the leakage it carries
    at VBE 0 (below, a germanium part's IC/IB is its leakage's), and IC still rises."""
    jig = device_jig(model.id, "bjt", polarity_sign(model) * vce, "gain")
    s = polarity_sign(model)
    lo, hi = sorted((0.0, s * BJT_VBE_TOP))
    sweep = sim.sweep(jig.build(), Dc("V2", lo, hi, (hi - lo) / (2 * CURVE_POINTS)))
    vbe, ic, ib = s * sweep.sweep, s * sweep.currents["V1"], s * sweep.currents["V2"]
    order = np.argsort(vbe)
    vbe, ic, ib = vbe[order], ic[order], ib[order]
    leak = LEAK_SHARE * abs(float(ib[0]))  # at VBE 0 the base carries only its leakage
    rising = np.arange(len(ic)) <= np.argmax(ic)  # past it, the collector saturates
    keep = rising & (ic >= IC_FLOOR) & (ic <= model.info.ratings.get("ic", BJT_IC)) & (ib > leak)
    return vbe[keep], ic[keep], ib[keep], np.array([leak])


def _bjt(sim: Simulator, model: Model, compare: Model | None) -> list[Figure]:
    """A BJT's figures: DC gain and VBE against collector current (log) at the VCE its
    record checks it at, with the sheet's min–max there; output curves (IC against VCE,
    one per base current, the top one near half its rated IC)."""
    vce = _checked_at(model, "vce", ("hfe", "vbe"), BJT_VCE, BJT_VCE_LEAST)
    swept = {m.id: _bjt_base(sim, m, vce) for m in _both(model, compare)}
    where = f"VCE {_volts(vce)}; {TYPICAL}.{_turned(model, 'PNP')}"
    _, ic, _, leak = swept[model.id]
    if len(ic) and ic[0] > LEAKY * IC_FLOOR:  # a germanium part's
        leaks = format_quantity(float(leak[0]), "A")
        where += f" Drawn from where its base current passes its leakage ({leaks}): " \
            "below, IC/IB is the leakage's."  # fmt: skip
    ic_axis = Axis("IC (collector current)", "A", log=True)
    gain = Figure(
        "gain", "DC gain", ic_axis, Axis("hFE (IC / IB)", ""), where,
        [Series(m, m, _floats(ic), _floats(ic / ib)) for m, (_, ic, ib, _) in swept.items()],
        _range_bars(model, "hfe", "vce", vce, "ic"),
    )  # fmt: skip
    vbe = Figure(
        "vbe", "VBE", ic_axis, Axis("VBE (base to emitter)", "V"), where,
        [Series(m, m, _floats(ic), _floats(v)) for m, (v, ic, _, _) in swept.items()],
        _range_bars(model, "vbe", "vce", vce, "ic"),
    )  # fmt: skip
    return [gain, vbe, _bjt_output(sim, model, compare, swept[model.id])]


def _bjt_output(sim: Simulator, model: Model, compare: Model | None,
                base: tuple[np.ndarray, ...]) -> Figure:  # fmt: skip
    _, ic, ib, _ = base
    rated = model.info.ratings.get("ic", BJT_IC)
    top_ic = min(OUTPUT_SHARE * rated, float(ic[-1])) if len(ic) else OUTPUT_SHARE * rated
    top_ib = float(np.interp(np.log(top_ic), np.log(ic), ib)) if len(ic) > 1 else top_ic / 100
    step = _round_step(top_ib, OUTPUT_CURVES)
    currents = [step * k for k in range(1, math.floor(top_ib / step + 1e-9) + 1)] or [step]
    top = min(model.info.ratings.get("vceo", OUTPUT_VCE), OUTPUT_VCE)
    s = polarity_sign(model)
    series = []
    for m in _both(model, compare):
        for i in currents:
            vce, out = _curve(sim, base_fed_jig(m.id, 0.0, i, s), "V1", 0.0, top, s)
            series.append(Series(f"{format_quantity(i, 'A')}", m.id, _floats(vce),
                                 _floats(out, 1e3)))  # fmt: skip
    return Figure(
        "output", "Output curves",
        Axis("VCE (collector to emitter)", "V", range=(0.0, top)),
        Axis("IC (collector current)", "mA", range=(0.0, None)),
        f"IB {format_quantity(currents[0], 'A')} to {format_quantity(currents[-1], 'A')} "
        f"in {format_quantity(step, 'A')} steps; emitter at 0 V; {TYPICAL}."
        f"{_turned(model, 'PNP')}",
        series,
    )  # fmt: skip


# ---- JFETs and MOSFETs -----------------------------------------------------------------


def _fet_cutoff(sim: Simulator, model: Model, vds: float) -> float:
    """Where a JFET or a depletion MOSFET stops conducting (VGS in N-channel terms)."""
    jig = device_jig(model.id, model.info.type, polarity_sign(model) * vds, "cutoff")
    vgs, drain = _curve(sim, jig, "V2", -FET_VGS_SPAN, 0.0, polarity_sign(model))
    return min(cutoff_grid(vgs, drain), -0.1)


def _transfer_series(sim: Simulator, models: list[Model], vds: float, low: float,
                     high: float, cap: float | None = None) -> list[Series]:  # fmt: skip
    """ID (mA) against VGS, `low` to `high`, the drain at `vds`; cut where it passes `cap`."""
    series = []
    for m in models:
        jig = device_jig(m.id, m.info.type, polarity_sign(m) * vds, "transfer")
        vgs, drain = _curve(sim, jig, "V2", low, high, polarity_sign(m), points=2 * CURVE_POINTS)
        keep = drain <= cap if cap else np.ones_like(drain, dtype=bool)
        series.append(Series(m.id, m.id, _floats(vgs[keep]), _floats(drain[keep], 1e3)))
    return series


def _output_series(sim: Simulator, models: list[Model], gates: list[float],
                   top: float) -> list[Series]:  # fmt: skip
    """ID (mA) against VDS, 0 to `top`, a curve per gate voltage in `gates`."""
    series = []
    for m in models:
        s = polarity_sign(m)
        for g in gates:
            jig = device_jig(m.id, m.info.type, 0.0, "output", gate=s * g)
            vds, drain = _curve(sim, jig, "V1", 0.0, top, s)
            series.append(Series(_volts(g), m.id, _floats(vds), _floats(drain, 1e3)))
    return series


def _jfet(sim: Simulator, model: Model, compare: Model | None) -> list[Figure]:
    """A JFET's figures: transfer (ID against VGS, cut-off to 0 V) at the VDS its record
    tests IDSS at, with the sheet's IDSS min–max at 0 V; output curves, a curve per VGS
    from 0 V down to cut-off. The model's own: a measured Idss and Vp are a part's."""
    vds = _checked_at(model, "vds", ("idss",), JFET_VDS)
    low = _fet_cutoff(sim, model, vds) * 1.1
    gates = grid_steps(low / 1.1, 0.0)
    turned = _turned(model, "P-channel part")
    return [
        Figure(
            "transfer", "Transfer",
            Axis("VGS (gate to source)", "V", range=(low, 0.0)),
            Axis("ID (drain current)", "mA", range=(0.0, None)),
            f"VDS {_volts(vds)}; {TYPICAL}.{turned}",
            _transfer_series(sim, _both(model, compare), vds, low, 0.0),
            _range_bars(model, "idss", "vds", vds, "vgs", 1e3),
        ),
        Figure(
            "output", "Output curves",
            Axis("VDS (drain to source)", "V", range=(0.0, vds)),
            Axis("ID (drain current)", "mA", range=(0.0, None)),
            f"{_steps(gates, 'VGS')}; source at 0 V; {TYPICAL}.{turned}",
            _output_series(sim, _both(model, compare), gates, vds),
        ),
    ]  # fmt: skip


def _mosfet_gates(model: Model, transfer: Series, depletion_low: float | None) -> list[float]:
    """The gate voltages of a MOSFET's output curves: a depletion part's 0 V down to
    cut-off (as a JFET's); an enhancement part's in a round step from its threshold to
    where its transfer curve reaches its rated current."""
    if depletion_low is not None:
        return grid_steps(depletion_low, 0.0)
    vto = abs(model.threshold)
    top = transfer.x[-1] if transfer.x else MOSFET_VGS_TOP
    step = _round_step(max(top - vto, 0.1), OUTPUT_CURVES)
    first = math.ceil(vto / step + 1e-9) * step
    count = max(math.floor((top - first) / step + 1e-9), 0)
    return [round(first + k * step, 6) for k in range(count + 1)]


def _mosfet(sim: Simulator, model: Model, compare: Model | None) -> list[Figure]:
    """A MOSFET's figures: transfer (ID against VGS, to its rated current or 10 V of gate);
    output curves; RDS(on) against VGS, read at `RDS_VDS` (log). A depletion part (D-178)
    is drawn from below its cut-off, as a JFET, at the VDS its record tests IDSS at."""
    vds = _checked_at(model, "vds", ("idss",), MOSFET_VDS)
    cap = model.info.ratings.get("id_max", MOSFET_ID)
    cutoff = _fet_cutoff(sim, model, vds) if model.depletion else None
    low = 1.1 * cutoff if cutoff is not None else 0.0
    models = _both(model, compare)
    transfer = _transfer_series(sim, models, vds, low, MOSFET_VGS_TOP, cap)
    gates = _mosfet_gates(model, transfer[0], cutoff)
    turned = _turned(model, "P-channel part")
    return [
        Figure(
            "transfer", "Transfer",
            Axis("VGS (gate to source)", "V"), Axis("ID (drain current)", "mA", range=(0.0, None)),
            f"VDS {_volts(vds)}, to its rated {format_quantity(cap, 'A')}; {TYPICAL}.{turned}",
            transfer, _range_bars(model, "idss", "vds", vds, "vgs", 1e3),
        ),
        Figure(
            "output", "Output curves",
            Axis("VDS (drain to source)", "V", range=(0.0, vds)),
            Axis("ID (drain current)", "mA", range=(0.0, None)),
            f"{_steps(gates, 'VGS')}; source at 0 V; {TYPICAL}.{turned}",
            _output_series(sim, models, gates, vds),
        ),
        Figure(
            "rds", "RDS(on)",
            Axis("VGS (gate to source)", "V"), Axis("RDS(on) (drain to source)", "Ω", log=True),
            f"VDS {_volts(RDS_VDS)} over ID, in the ohmic region where a sheet reads RDS(on); "
            f"{TYPICAL}.{turned}",
            [_rds(sim, m, low) for m in models],
        ),
    ]  # fmt: skip


def _rds(sim: Simulator, model: Model, low: float) -> Series:
    jig = device_jig(model.id, "mosfet", polarity_sign(model) * RDS_VDS, "rds")
    vgs, drain = _curve(sim, jig, "V2", low, MOSFET_VGS_TOP, polarity_sign(model))
    on = drain > 0
    ohms = RDS_VDS / np.where(on, drain, 1.0)
    keep = on & (ohms <= RDS_SPAN * (ohms[on].min() if on.any() else 1.0))
    return Series(model.id, model.id, _floats(vgs[keep]), _floats(ohms[keep]))


# ---- diodes and LEDs -------------------------------------------------------------------


def _forward(sim: Simulator, model: Model, rated: float) -> Series:
    vf, amps = _curve(sim, diode_jig(model.id, model.info.type, "forward"), "V3", 0.0,
                      DIODE_TOP[model.info.type], meter="V3", points=2 * CURVE_POINTS)  # fmt: skip
    keep = (amps >= DIODE_FLOOR) & (amps <= rated)
    return Series(model.id, model.id, _floats(vf[keep]), _floats(amps[keep]))


def _zener(sim: Simulator, model: Model, vz: float, iz: float) -> Series:
    jig = diode_jig(model.id, model.info.type, "reverse")
    vr, amps = _curve(sim, jig, "V3", 0.0, ZENER_PAST * vz, -1.0, meter="V3")
    keep = amps <= ZENER_IZ * iz
    return Series(model.id, model.id, _floats(vr[keep]), _floats(amps[keep], 1e3))


def _diode(sim: Simulator, model: Model, compare: Model | None) -> list[Figure]:
    """A diode's or LED's forward I-V (log current, `DIODE_FLOOR` to its rated current); a
    zener's (a record that checks VZ) also its reverse knee, to past its test current."""
    rated = model.info.ratings.get("if_avg", DIODE_IF)
    models = _both(model, compare)
    figures = [Figure(
        "forward", "Forward",
        Axis("VF (forward voltage)", "V"),
        Axis("IF (forward current)", "A", log=True, range=(DIODE_FLOOR, rated)),
        f"To its rated {format_quantity(rated, 'A')}; {TYPICAL}.",
        [_forward(sim, m, rated) for m in models],
    )]  # fmt: skip
    zener = next((v for v in model.info.validation if v.quantity == "vz"), None)
    if zener is not None:
        iz = zener.conditions["iz"]
        vz = zener.simulated
        figures.append(Figure(
            "zener", "Zener knee",
            Axis("VR (reverse voltage)", "V", range=(0.0, ZENER_PAST * vz)),
            Axis("IR (reverse current)", "mA", range=(0.0, None)),
            f"Reverse; its sheet's VZ is tested at IZ {format_quantity(iz, 'A')}; {TYPICAL}.",
            [_zener(sim, m, vz, iz) for m in models],
        ))  # fmt: skip
    return figures


# ---- op-amps, OTAs and CMOS inverters --------------------------------------------------

OPAMP_SUPPLY = 15.0  # V: an op-amp's ± supply when its record checks it at none
OPAMP_LOAD = 10e3  # Ω: its open-loop figures' load (`opamp_aol_jig`'s, its checks')
OPAMP_AC = Ac(start=1.0, stop=100e6, per_decade=20)  # its open-loop figures' span
OPAMP_GAIN_FLOOR = -20.0  # dB: its gain axis starts here, a sheet's usual floor
SWING_LOADS = (100.0, 100e3, 13)  # Ω: its output swing at these loads, log-spaced
OTA_SUPPLY = 15.0  # V: an OTA's ± supply when its record checks it at none
OTA_BIAS = (50e-6, 100e-6, 200e-6, 500e-6)  # A: its transfer curves' bias currents
OTA_VD = 0.15  # V: across its inputs, swept to either side (it limits by about 0.1 V)
OTA_GM_BIAS = (0.1e-6, 1e-3, 13)  # A: its gm at these bias currents, log-spaced
OTA_GM_VD = 1e-3  # V: gm read from this either side of zero (as `ota_gm`)
INVERTER_SUPPLIES = (5.0, 9.0, 15.0)  # V: a CMOS inverter's transfer curves (to its rating)


def _record_condition(model: Model, key: str, default: float) -> float:
    """The first value of test condition `key` in the model's record, else `default`."""
    return next((float(v.conditions[key]) for v in model.info.validation if key in v.conditions),
                default)  # fmt: skip


def _open_loop(sim: Simulator, model: Model, supply: float) -> tuple[np.ndarray, np.ndarray]:
    """(frequency, response) of the op-amp open loop on ±`supply`, compensated as its record
    checks it (an LM308's capacitor)."""
    jig = opamp_aol_jig(model.id, supply, _record_condition(model, "comp", 0.0))
    ac = sim.ac(jig.build(), OPAMP_AC)
    return ac.freq, ac.responses["out"]


def _unity(freq: np.ndarray, gain_db: np.ndarray, phase: np.ndarray) -> tuple[float, float] | None:
    """(unity-gain frequency, phase margin in degrees), or None if the gain never falls to 1."""
    below = np.nonzero(gain_db < 0.0)[0]
    if not len(below) or below[0] == 0:
        return None
    k = int(below[0])
    lf = np.log(freq[k - 1 : k + 1])
    f = math.exp(np.interp(0.0, -gain_db[k - 1 : k + 1], lf))
    return f, 180.0 + float(np.interp(math.log(f), lf, phase[k - 1 : k + 1]))


def _opamp(sim: Simulator, model: Model, compare: Model | None) -> list[Figure]:
    """An op-amp's figures: open-loop gain and phase against frequency on the supply its
    record checks them at, into its checks' 10 kΩ; peak output swing against load (to
    ground, on the supply it checks swing at)."""
    supply = _checked_at(model, "supply", ("aol_db", "gbw"), OPAMP_SUPPLY)
    gain, phase, notes = [], [], []
    for m in _both(model, compare):
        freq, h = _open_loop(sim, m, supply)
        db = 20 * np.log10(np.maximum(np.abs(h), 1e-12))
        deg = np.degrees(np.unwrap(np.angle(h)))
        keep = db >= OPAMP_GAIN_FLOOR
        gain.append(Series(m.id, m.id, _floats(freq[keep]), _floats(db[keep])))
        phase.append(Series(m.id, m.id, _floats(freq), _floats(deg)))
        if (crossing := _unity(freq, db, deg)) is not None and m is model:
            f, margin = crossing
            notes.append(f" Gain falls to 1 at {format_quantity(f, 'Hz')}, phase margin "
                         f"{margin:.0f}° (180° plus the phase there).")  # fmt: skip
    where = f"VS ±{format_quantity(supply, 'V')}, RL {format_quantity(OPAMP_LOAD, 'Ω')}; {TYPICAL}."
    hz = Axis("f (frequency)", "Hz", log=True, range=(OPAMP_AC.start, OPAMP_AC.stop))
    return [
        Figure("gain", "Open-loop gain", hz, Axis("AVD (open-loop gain)", "dB"),
               where + "".join(notes), gain),
        Figure("phase", "Phase", hz, Axis("Phase (output against input)", "°"),
               where + "".join(notes), phase),
        _swing_figure(sim, model, compare),
    ]  # fmt: skip


def _swing_figure(sim: Simulator, model: Model, compare: Model | None) -> Figure:
    supply = _checked_at(model, "supply", ("swing_pos", "swing_neg"), OPAMP_SUPPLY)
    lo, hi, count = SWING_LOADS
    loads = np.geomspace(lo, hi, count)
    series = []
    for m in _both(model, compare):
        room = np.array([opamp_swing(sim.engine, sim.models, m, supply, r) for r in loads])
        series += [Series("VOM+", m.id, _floats(loads), _floats(supply - room[:, 0])),
                   Series("VOM−", m.id, _floats(loads), _floats(room[:, 1] - supply))]  # fmt: skip
    return Figure(
        "swing", "Output swing",
        Axis("RL (load to ground)", "Ω", log=True, range=(lo, hi)),
        Axis("VOM (peak output)", "V", range=(-supply, supply)),
        f"VS ±{format_quantity(supply, 'V')}, driven hard each way; {TYPICAL}. The gap to "
        "each rail is the headroom a stage loses.",
        series,
    )  # fmt: skip


def _ota_out(sim: Simulator, model: Model, supply: float, iabc: float,
             vd: float) -> tuple[np.ndarray, np.ndarray]:  # fmt: skip
    """(volts across the inputs, output current in A): the inputs swept ±`vd` with the bias
    current set to `iabc`."""
    rabc, _ = ota_biased(sim.engine, sim.models, model, supply, iabc)
    steps = CURVE_POINTS if vd > OTA_GM_VD else 2  # a gm reading: either side and 0
    sweep = sim.sweep(ota_jig(model, supply, rabc, 0.0).build(), Dc("V3", -vd, vd, 2 * vd / steps))
    return sweep.sweep, sweep.voltages["out"] / OTA_LOAD


def _ota(sim: Simulator, model: Model, compare: Model | None) -> list[Figure]:
    """An OTA's figures: output current against the volts across its inputs, a curve per
    bias current; gm against bias current (log), with the sheet's min–max."""
    supply = _checked_at(model, "supply", ("gm", "iout_max"), OTA_SUPPLY)
    models = _both(model, compare)
    transfer = []
    for m in models:
        for i in OTA_BIAS:
            vd, out = _ota_out(sim, m, supply, i, OTA_VD)
            transfer.append(Series(f"IABC {format_quantity(i, 'A')}", m.id, _floats(vd),
                                   _floats(out, 1e6)))  # fmt: skip
    lo, hi, count = OTA_GM_BIAS
    biases = np.geomspace(lo, hi, count)
    gm = []
    for m in models:
        slopes = []
        for i in biases:
            _, out = _ota_out(sim, m, supply, float(i), OTA_GM_VD)
            slopes.append((out[-1] - out[0]) / (2 * OTA_GM_VD))
        gm.append(Series(m.id, m.id, _floats(biases), _floats(np.array(slopes))))
    where = f"VS ±{format_quantity(supply, 'V')}, output into {format_quantity(OTA_LOAD, 'Ω')}"
    return [
        Figure(
            "transfer", "Output current",
            Axis("VID (across the inputs)", "V", range=(-OTA_VD, OTA_VD)),
            Axis("IOUT (output current)", "µA"),
            f"{where}; IABC {format_quantity(OTA_BIAS[0], 'A')} to "
            f"{format_quantity(OTA_BIAS[-1], 'A')}; {TYPICAL}. Linear only within a few "
            "tens of millivolts: the rest is where an OTA's soft clipping comes from.",
            transfer,
        ),
        Figure(
            "gm", "gm",
            Axis("IABC (bias current)", "A", log=True, range=(lo, hi)),
            Axis("gm (transconductance)", "S", log=True),
            f"{where}; read {format_quantity(OTA_GM_VD, 'V')} either side of 0; {TYPICAL}.",
            gm, _range_bars(model, "gm", "supply", supply, "iabc"),
        ),
    ]  # fmt: skip


def _inverter(sim: Simulator, model: Model, compare: Model | None) -> list[Figure]:
    """A CMOS inverter's transfer (output against input, unloaded) at 5, 9 and 15 V (to its
    rated supply): the 4049's figure, the one overdrive builders read."""
    rated = model.info.ratings.get("vs_max", max(INVERTER_SUPPLIES))
    supplies = [v for v in INVERTER_SUPPLIES if v <= rated]
    series = []
    for m in _both(model, compare):
        for v in supplies:
            jig = inverter_jig(m, v, "in", "o").part("V2", "vsource", "in", "0", value=0.0)
            sweep = sim.sweep(jig.build(), Dc("V2", 0.0, v, v / CURVE_POINTS))
            series.append(Series(f"VCC {_volts(v)}", m.id, _floats(sweep.sweep),
                                 _floats(sweep.voltages["o"])))  # fmt: skip
    top = supplies[-1]
    series.append(Series("VO = VI", model.id, [0.0, top], [0.0, top], limit=True))
    return [Figure(
        "transfer", "Transfer",
        Axis("VI (input)", "V", range=(0.0, top)), Axis("VO (output)", "V", range=(0.0, top)),
        f"VCC {', '.join(f'{v:g}' for v in supplies[:-1])} and {_volts(top)}, no load, one "
        f"inverter of the six; {TYPICAL}. Where a curve crosses VO = VI is its switching "
        "point, where an inverter run as an amplifier sits.",
        series,
    )]  # fmt: skip


FIGURES: dict[str, Callable[[Simulator, Model, Model | None], list[Figure]]] = {
    "triode": _triode,
    "bjt": _bjt,
    "jfet": _jfet,
    "mosfet": _mosfet,
    "diode": _diode,
    "led": _diode,
    "opamp": _opamp,
    "ota": _ota,
    "inverter": _inverter,
}
