"""A community card compared with our own model of the part, before it's imported (the
KiCad-Spice-Library's search, D-499): not the cards' text, which says little to a builder,
but what they do. Our record's datasheet checks are run on their card (each figure: the
sheet's limits, ours as our record holds it, theirs measured now, and which meets the
sheet), and the Characteristics figures drawn with theirs over ours. Their card is made as
Add a model would make it (`make_model`, as our part's type), in a process of its own
that's stopped when late: a card can set ngspice's solve spinning (D-195).
"""

import math
import multiprocessing as mp
from dataclasses import dataclass, field
from multiprocessing.connection import Connection
from typing import Any

from solum.model_characteristics import characteristics, figures_json, has_characteristics
from solum.model_checks import measure
from solum.model_import import (
    SINGLE_SUPPLY,
    SUBCKT,
    cards_in,
    conditions_text,
    engine_measure,
    make_model,
)
from solum.models import (
    QUANTITY_NAMES,
    QUANTITY_UNITS,
    DatasheetRange,
    Model,
    ModelError,
    ModelLibrary,
)
from solum.sim.engine import SimError
from solum.simulate import Simulator
from solum.units import format_quantity

COMPARE_TIMEOUT = 120.0  # s: their quick check, our record's figures and the curves


@dataclass(frozen=True)
class Compared:
    """Their card beside our model: `rows`, one per datasheet figure our record checks
    (name, where, the sheet's limits, ours, theirs, and whether each meets the sheet: None
    when the sheet gives no limit, only a value compared); `figures`, the Characteristics
    with theirs over ours ([] for a type with none)."""

    ours: str
    theirs: str
    rows: list[dict[str, Any]] = field(default_factory=list)
    figures: list[dict[str, Any]] = field(default_factory=list)


def meets(sheet: DatasheetRange, value: float | None) -> bool | None:
    """Whether a reading meets a datasheet figure: inside its min and max, or within `tol`
    of its typical; None when the sheet gives no limit; False with no reading."""
    if sheet.min is None and sheet.max is None and (sheet.typ is None or sheet.tol is None):
        return None
    if value is None or not math.isfinite(value):
        return False
    if sheet.min is not None and value < sheet.min:
        return False
    if sheet.max is not None and value > sheet.max:
        return False
    return sheet.typ is None or sheet.tol is None or abs(value - sheet.typ) <= sheet.tol


def _text(value: float | None, unit: str) -> str:
    if value is None or not math.isfinite(value):
        return "no reading"
    return format_quantity(value, unit).strip()


def sheet_text(sheet: DatasheetRange, unit: str) -> str:
    """A datasheet figure's limits in words: `100 to 300`, `at least 100`, `at most
    200 mV`, `620 mV ± 50 mV`, or `typ 620 mV` (compared only)."""
    low, high = sheet.min, sheet.max
    if low is not None and high is not None:
        return f"{_text(low, unit)} to {_text(high, unit)}"
    if low is not None:
        return f"at least {_text(low, unit)}"
    if high is not None:
        return f"at most {_text(high, unit)}"
    if sheet.typ is not None and sheet.tol is not None:
        return f"{_text(sheet.typ, unit)} ± {_text(sheet.tol, unit)}"
    return f"typ {_text(sheet.typ, unit)}" if sheet.typ is not None else "compared"


def compare(
    text: str, card: str, theirs_id: str, ours: Model, models: ModelLibrary, sim: Simulator
) -> Compared:  # fmt: skip
    """Card `card` of `text`, made as our model `ours`'s type and called `theirs_id`, beside
    `ours`: our record's datasheet figures measured on it, and the Characteristics. A
    subcircuit's pins as Add a model first guesses them. Raises `ModelError` in plain words
    when their card can't be made as that part."""
    found = {f.name.lower(): f for f in cards_in(text)}.get(card.lower())
    if found is None:
        raise ModelError(f"There's no card called {card} in that file.")
    kind = ours.info.type
    pins = list((found.guesses or {}).get(kind, ())) if found.spice_type == SUBCKT else None
    if kind not in found.part_types:
        raise ModelError(f"{card} can't be a {kind}, so it can't be compared with our "
                         f"{ours.id}.")  # fmt: skip
    theirs = make_model(text, card, kind, theirs_id, "the KiCad-Spice-Library", models,
                        engine_measure(sim.engine), pins).model  # fmt: skip
    trial = ModelLibrary({**{i: models.get(i) for i in models.ids()}, theirs.id: theirs})
    unit = QUANTITY_UNITS
    rows = []
    for v in ours.info.validation:
        if v.datasheet is None:
            continue
        try:
            got: float | None = measure(sim.engine, trial, theirs, v.quantity, v.conditions)
        except (SimError, ModelError, ValueError, KeyError, ZeroDivisionError):
            got = None
        rows.append({"quantity": v.quantity, "name": QUANTITY_NAMES[v.quantity],
                     "at": conditions_text(v.conditions, single=v.quantity in SINGLE_SUPPLY),
                     "sheet": sheet_text(v.datasheet, unit[v.quantity]),
                     "ours": _text(v.simulated, unit[v.quantity]),
                     "theirs": _text(got, unit[v.quantity]),
                     "ours_meets": meets(v.datasheet, v.simulated),
                     "theirs_meets": meets(v.datasheet, got)})  # fmt: skip
    figures: list[dict[str, Any]] = []
    if has_characteristics(ours):
        figures = figures_json(characteristics(Simulator(sim.engine, trial), ours, theirs))
    return Compared(ours.id, theirs.id, rows, figures)


def compare_apart(
    text: str, card: str, theirs_id: str, ours: str, models: ModelLibrary,
    library: str | None = None, timeout: float = COMPARE_TIMEOUT,
) -> Compared:  # fmt: skip
    """`compare` in a fresh process with an ngspice of its own (`library`: libngspice's
    path), stopped when it's late. Raises `ModelError`."""
    ctx = mp.get_context("spawn")
    receive, send = ctx.Pipe(duplex=False)
    snapshot = {i: models.get(i) for i in models.ids()}
    args = (send, library, text, card, theirs_id, ours, snapshot)
    worker = ctx.Process(target=_compare_in_worker, args=args, daemon=True)
    worker.start()
    send.close()
    try:
        if not receive.poll(timeout):
            raise ModelError(f"The simulator got stuck on {card} and was stopped, so it can't be "
                             f"compared with our {ours}. Check the card is the part you "
                             "meant.")  # fmt: skip
        ok, result = receive.recv()
    except EOFError:
        raise ModelError(f"The simulator stopped unexpectedly comparing {card} with our "
                         f"{ours}.") from None  # fmt: skip
    finally:
        if worker.is_alive():
            worker.kill()
        worker.join()
        receive.close()
    if not ok:
        raise ModelError(result)
    return result  # type: ignore[no-any-return]


def _compare_in_worker(
    send: Connection, library: str | None, text: str, card: str, theirs_id: str, ours: str,
    snapshot: dict[str, Model],
) -> None:  # fmt: skip
    from solum.sim.native import native_engine

    try:
        models = ModelLibrary(snapshot)
        sim = Simulator(native_engine(library), models)
        send.send((True, compare(text, card, theirs_id, models.get(ours), models, sim)))
    except ModelError as err:
        send.send((False, str(err)))
    except SimError:  # ngspice's own words are never shown (AGENTS.md)
        said = (f"The simulator couldn't run {card} beside our {ours}. Check the card is the "
                "part you meant; Import theirs still checks it.")  # fmt: skip
        send.send((False, said))
    finally:
        send.close()
