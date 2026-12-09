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

from dataclasses import asdict, dataclass, field
from typing import Any

import numpy as np

from solum.analysis.triode import TRIODE_GRID_LOW, cutoff_grid, grid_steps, plate_axis
from solum.model_checks import CURVE_POINTS, triode_jig
from solum.models import Model, ModelLibrary
from solum.netlist import Dc
from solum.simulate import Simulator
from solum.units import format_quantity

CHARACTERISTICS_TYPES = ("triode",)  # the model types that have figures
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
    return _triode(sim, model, compare)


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


def _steps(grids: list[float]) -> str:
    """Grid steps in the sheet's words: "Vgk 0 to −3.5 V in 0.5 V steps"."""
    step = grids[1] - grids[0] if len(grids) > 1 else 0.0
    return f"Vgk 0 to {_volts(grids[-1])} in {_volts(abs(step))} steps" if step else "Vgk 0 V"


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
