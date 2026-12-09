"""Tools → Calculators… (D-319, D-320): the sums a builder does by hand, worked out with
the numbers shown. Pure; values parsed and written by `units`.

- An RC filter: its corner from its parts, or a part from the corner (`filter_view`).
- A voltage divider, and how far a load pulls its middle down (`divider_view`).
- Resistors or capacitors in series and in parallel, and the standard pair that makes a
  value (`combine_view`).
- Decibels and voltage ratios (`db_view`).
- Ohm's law, the power and a ¼ W resistor (`ohms_view`, D-421).
- The LED resistor chart Help shows (`led_chart`, D-421).
- The pot taper charts and swap form Help shows (`pot_taper_chart`, `pot_swap_view`, D-422).
- How long a 9 V battery lasts at the run's draw, for the Power chip (`battery_capacity`,
  `battery_life`, D-423).
- Miller capacitance: a stage's input capacitance from its gain, and the top-end corner it
  makes with what drives it (`miller_parts`, `miller_view`, D-463).
"""

import math
import re
from dataclasses import dataclass
from itertools import pairwise
from typing import Any, Literal

from solum.circuit.pot import pot_resistances
from solum.guides import BatteryGuide
from solum.models import Model, ModelLibrary, ModelType, logical_lines
from solum.units import (
    format_quantity,
    format_value,
    parse_spice_number,
    parse_value,
    series_values,
    signed_db,
    snap_to_series,
)

Kind = Literal["high", "low"]
OHM = "\u03a9"
KINDS: dict[str, str] = {
    "high": "High-pass (bass cut): the capacitor in the signal's path, the resistor to ground",
    "low": "Low-pass (treble cut): the resistor in the signal's path, the capacitor to ground",
}
LOW_E_HZ = 82.0  # a guitar's lowest note (the guide's Formulas page)
SPEAKER_HZ = 5000.0  # a guitar speaker falls off above about 5 kHz (the guide's Audio page)
LEVEL_HZ = (LOW_E_HZ, 1000.0, SPEAKER_HZ)
CLEAR = 4.0  # a corner this many times outside the guitar's range costs under 0.3 dB at its edge


class FilterError(ValueError):
    """A value a calculator can't use (plain-English message)."""


SERIES_CHOICES: dict[str, str] = {
    "E12": "E12 (the usual kit values)",
    "E24": "E24 (5 % resistors)",
    "E6": "E6 (most capacitors)",
}


def corner_hz(ohms: float, farads: float) -> float:
    """A one-pole RC filter's corner, where it is 3 dB down: 1 / (2πRC)."""
    return 1.0 / (2.0 * math.pi * ohms * farads)


def level_db(kind: Kind, corner: float, freq: float) -> float:
    """How far a one-pole filter with this corner turns `freq` down, in dB (0 or below)."""
    ratio = freq / corner if kind == "high" else corner / freq
    return 20.0 * math.log10(ratio / math.hypot(1.0, ratio))


def _level(db: float) -> str:
    """A level against the untouched signal: "0.0 dB", "\u22123.0 dB" (never above 0)."""
    return "0.0 dB" if db > -0.05 else f"\u2212{-db:.1f} dB"


def effect(kind: Kind, corner: float) -> str:
    """What a filter with this corner does to a guitar's signal, in a sentence."""
    at = format_quantity(corner, "Hz")
    low, top = format_quantity(LOW_E_HZ, "Hz"), format_quantity(SPEAKER_HZ, "Hz")
    if kind == "high":
        if corner <= LOW_E_HZ / CLEAR:
            return f"Far below a guitar's lowest note ({low}): the whole guitar passes."
        if corner <= LOW_E_HZ:
            lost = -level_db(kind, corner, LOW_E_HZ)
            return (
                f"Just under a guitar's lowest note ({low}): the lowest notes are down "
                f"{lost:.1f} dB."
            )
        if corner <= SPEAKER_HZ:
            return (
                f"Cuts bass: everything below about {at} is turned down, 6 dB more each "
                "time the frequency halves."
            )
        return f"Above what a guitar speaker puts out (about {top}): nearly all of it is cut."
    if corner >= SPEAKER_HZ * CLEAR:
        return f"Far above what a guitar speaker puts out (about {top}): nothing you'd hear is cut."
    if corner >= SPEAKER_HZ:
        lost = -level_db(kind, corner, SPEAKER_HZ)
        return (
            f"Just above what a guitar speaker puts out (about {top}): the top is down "
            f"{lost:.1f} dB."
        )
    if corner >= LOW_E_HZ:
        return (
            f"Cuts treble: everything above about {at} is turned down, 6 dB more each "
            "time the frequency doubles."
        )
    return f"Below a guitar's lowest note ({low}): nearly all of it is cut."


def _filter(kind: Kind, ohms: float, farads: float) -> dict[str, Any]:
    corner = corner_hz(ohms, farads)
    r, c = format_quantity(ohms, "Ω"), format_quantity(farads, "F")
    return {
        "r": format_value(ohms, 4),
        "c": format_value(farads, 4),
        "corner": corner,
        "corner_text": format_quantity(corner, "Hz"),
        "working": f"1 / (2 × π × {r} × {c}) = {format_quantity(corner, 'Hz')}",
        "levels": [
            {"freq": format_quantity(f, "Hz"), "db": _level(level_db(kind, corner, f))}
            for f in LEVEL_HZ
        ],
        "effect": effect(kind, corner),
    }


def _moved(first: dict[str, Any], second: dict[str, Any]) -> str:
    """What changing the parts did to the corner, in a sentence."""
    ratio = second["corner"] / first["corner"]
    if abs(ratio - 1.0) < 1e-9:
        return "The same corner: R × C hasn't changed."
    times = f"{max(ratio, 1 / ratio):.3g}"
    way = "higher" if ratio > 1 else "lower"
    return (
        f"The corner moves {times} times {way}, from {first['corner_text']} to "
        f"{second['corner_text']}: a bigger R or C lowers it, a smaller one raises it."
    )


def _read(text: str, unit: str, name: str) -> float:
    try:
        value = parse_value(text, unit)
    except ValueError as err:
        raise FilterError(str(err)) from None
    if value <= 0 or not math.isfinite(value):
        raise FilterError(f"The {name} must be above 0.")
    return value


FORMULA = "f = 1 / (2 \u00d7 \u03c0 \u00d7 R \u00d7 C)"
FIND_C = "C = 1 / (2 \u00d7 \u03c0 \u00d7 f \u00d7 R)"
FIND_R = "R = 1 / (2 \u00d7 \u03c0 \u00d7 f \u00d7 C)"
LEAVE_ONE = (
    "Fill in two of the resistor, the capacitor and the corner, "
    "and leave the third blank to find it."
)


def _series(series: str) -> str:
    if series not in SERIES_CHOICES:
        raise FilterError(f"Choose one of {', '.join(SERIES_CHOICES)}.")
    return series


def _off(got: float, wanted: float) -> str:
    """How far a standard value lands from the one asked for: "+2.1 %", "0 %"."""
    pct = (got / wanted - 1.0) * 100.0
    return "0 %" if abs(pct) < 0.05 else f"{pct:+.1f} %".replace("-", "\u2212")


def _found(
    which: Kind, freq: str, r: str, c: str, series: str
) -> tuple[dict[str, Any], float, float]:
    """The blank part of a filter with corner `freq`: its exact value, the nearest standard
    one in `series` and the filter that one makes; and that filter's R and C."""
    corner = _read(freq, "Hz", "corner frequency")
    series = _series(series)
    if r.strip():
        ohms = _read(r, OHM, "resistor")
        exact, unit, name = 1.0 / (2.0 * math.pi * corner * ohms), "F", "capacitor"
        standard = snap_to_series(exact, series)
        farads = standard
    else:
        farads = _read(c, "F", "capacitor")
        exact, unit, name = 1.0 / (2.0 * math.pi * corner * farads), OHM, "resistor"
        standard = snap_to_series(exact, series)
        ohms = standard
    made = _filter(which, ohms, farads)
    found = {
        "name": name,
        "formula": FIND_C if unit == "F" else FIND_R,
        "exact": format_quantity(exact, unit),
        "standard": format_value(standard, 4),
        "series": series,
        "corner_off": _off(made["corner"], corner),
        "filter": made,
    }
    return found, ohms, farads


def filter_view(
    kind: str,
    r: str = "",
    c: str = "",
    freq: str = "",
    r2: str = "",
    c2: str = "",
    series: str = "E12",
) -> dict[str, Any]:
    """The filter calculator's answer from two of `r`, `c` and `freq` as typed (`100k`,
    `1u`, `1k`): from R and C, the corner; from the corner and one part, the other
    (`find`: exact, the nearest standard one in `series`, how far that moves the corner).
    When `r2` or `c2` is given, a second filter to compare (a blank one keeps the
    first's) with what the change did. Each filter: its corner, the sum written out, its
    level at `LEVEL_HZ` and its `effect`."""
    if kind not in KINDS:
        raise FilterError("Choose high-pass or low-pass.")
    which: Kind = "high" if kind == "high" else "low"
    given = [bool(x.strip()) for x in (r, c, freq)]
    if sum(given) != 2:
        raise FilterError(LEAVE_ONE)
    view: dict[str, Any] = {"kind": which, "formula": FORMULA}
    if freq.strip():
        view["find"], ohms, farads = _found(which, freq, r, c, series)
        first = view["find"]["filter"]
    else:
        ohms, farads = _read(r, OHM, "resistor"), _read(c, "F", "capacitor")
        first = _filter(which, ohms, farads)
    filters = [first]
    if r2.strip() or c2.strip():
        other_r = _read(r2, OHM, "resistor") if r2.strip() else ohms
        other_c = _read(c2, "F", "capacitor") if c2.strip() else farads
        filters.append(_filter(which, other_r, other_c))
        view["change"] = _moved(filters[0], filters[1])
    view["filters"] = filters
    return view


# ---- voltage divider -------------------------------------------------------------------


def _parallel(*values: float) -> float:
    return 1.0 / sum(1.0 / v for v in values)


def divider_view(supply: str, r1: str, r2: str, load: str = "") -> dict[str, Any]:
    """A divider from `supply` through `r1` (top) and `r2` (to ground): the middle's voltage,
    the current it draws, what it looks like to what it feeds (R1 ‖ R2), and with a `load`
    from the middle to ground, how far that pulls the middle down."""
    volts = _read(supply, "V", "supply")
    top, bottom = _read(r1, OHM, "top resistor"), _read(r2, OHM, "bottom resistor")
    middle = volts * bottom / (top + bottom)
    source = _parallel(top, bottom)
    view: dict[str, Any] = {
        "middle": format_quantity(middle, "V"),
        "working": (
            f"{format_quantity(volts, 'V')} \u00d7 {format_quantity(bottom, OHM)} / "
            f"({format_quantity(top, OHM)} + {format_quantity(bottom, OHM)}) = "
            f"{format_quantity(middle, 'V')}"
        ),
        "current": format_quantity(volts / (top + bottom), "A"),
        "source": format_quantity(source, OHM),
        # a load 99 times R1 ‖ R2 pulls the middle down 1 %
        "holds": (
            f"It holds within 1 % for anything above {format_quantity(99 * source, OHM)} "
            f"on its middle, and 10 % above {format_quantity(9 * source, OHM)}."
        ),
    }
    if load.strip():
        loaded_r = _read(load, OHM, "load")
        loaded = volts * _parallel(bottom, loaded_r) / (top + _parallel(bottom, loaded_r))
        sag = (1.0 - loaded / middle) * 100.0
        view["loaded"] = format_quantity(loaded, "V")
        view["sag_percent"] = round(sag, 2)
        view["sag"] = (
            f"The load pulls the middle down {sag:.1f} %, from {format_quantity(middle, 'V')} "
            f"to {format_quantity(loaded, 'V')}."
        )
    return view


# ---- parallel and series ---------------------------------------------------------------

PART_UNITS = {"resistor": OHM, "capacitor": "F"}
COMBINE_MAX = 6
PAIR_SPAN = 1000.0  # a pair's smaller part may be this many times smaller than the value


def _values(text: str, unit: str, name: str) -> list[float]:
    items = [t for t in (x.strip() for x in text.replace(";", ",").split(",")) if t]
    if len(items) > COMBINE_MAX:
        raise FilterError(f"Combine at most {COMBINE_MAX} at once (got {len(items)}).")
    return [_read(t, unit, name) for t in items]


def _pair(target: float, add: bool, series: str) -> tuple[float, float, float]:
    """The two standard values whose sum (`add`) or reciprocal sum makes `target` most
    nearly: (a, b, what they make), a ≥ b for a sum, a ≤ b otherwise."""
    if add:  # both parts below the value
        steps = series_values(target / PAIR_SPAN, target, series)
        made = ((a, b, a + b) for a in steps for b in steps if b <= a)
    else:  # both above it
        steps = series_values(target, target * PAIR_SPAN, series)
        made = ((a, b, _parallel(a, b)) for a in steps for b in steps if b >= a)
    return min(made, key=lambda m: abs(math.log(m[2] / target)))


def combine_view(
    kind: str, values: str = "", target: str = "", series: str = "E12"
) -> dict[str, Any]:
    """Resistors or capacitors (`kind`) combined: the `values` listed (`10k, 22k`) in series
    and in parallel; and the value `target` made from standard parts of `series`: the
    nearest single value and the nearest pair each way, with how far each lands from it."""
    if kind not in PART_UNITS:
        raise FilterError("Choose resistors or capacitors.")
    unit, name = PART_UNITS[kind], kind
    resistor = kind == "resistor"
    view: dict[str, Any] = {"kind": kind}
    parts = _values(values, unit, name) if values.strip() else []
    if parts:
        listed = ", ".join(format_value(v, 4) for v in parts)
        added, reciprocal = sum(parts), _parallel(*parts)
        view["totals"] = {
            "listed": listed,
            # resistors add in series, capacitors in parallel
            "series": format_quantity(added if resistor else reciprocal, unit),
            "parallel": format_quantity(reciprocal if resistor else added, unit),
        }
    if target.strip():
        want = _read(target, unit, "value")
        series = _series(series)
        single = snap_to_series(want, series)
        options = [
            {
                "how": f"one {format_value(single, 4)}",
                "makes": format_quantity(single, unit),
                "off": _off(single, want),
            }
        ]
        for add in (True, False):
            a, b, made = _pair(want, add, series)
            together = "in series" if add == resistor else "in parallel"
            options.append(
                {
                    "how": f"{format_value(a, 4)} and {format_value(b, 4)} {together}",
                    "makes": format_quantity(made, unit),
                    "off": _off(made, want),
                }
            )
        view["make"] = {"value": format_quantity(want, unit), "series": series, "options": options}
    if not parts and not target.strip():
        raise FilterError(f"List some {name} values to combine, or a value to make.")
    return view


# ---- decibels --------------------------------------------------------------------------


def _number(text: str, strip: str, name: str) -> float:
    cleaned = text.strip().removesuffix(strip).strip().replace("\u2212", "-")
    try:
        value = float(cleaned)
    except ValueError:
        raise FilterError(
            f"Couldn't read {text.strip()!r} as {name}: type a number, like 6 or -3.5."
        ) from None
    if not math.isfinite(value):
        raise FilterError(f"{name.capitalize()} must be a finite number.")
    return value


def db_view(db: str = "", times: str = "", volts: str = "") -> dict[str, Any]:
    """Decibels and voltage ratios, either way: `db` (`+22`, `-6 dB`) or `times` (`12.6`,
    `0.5x`), and with a signal of `volts` in, what comes out."""
    if bool(db.strip()) == bool(times.strip()):
        raise FilterError("Give a level in dB or a ratio in times, not both.")
    if db.strip():
        level = _number(db.lower(), "db", "decibels")
        ratio = 10.0 ** (level / 20.0)
    else:
        ratio = _number(times.lower().replace("\u00d7", ""), "x", "a ratio")
        if ratio <= 0:
            raise FilterError("A ratio must be above 0 (0.5 is half, 2 is twice).")
        level = 20.0 * math.log10(ratio)
    view: dict[str, Any] = {
        "db": signed_db(level),
        "times": f"{ratio:.3g}",
        "working": f"20 \u00d7 log10({ratio:.3g}) = {signed_db(level)}",
    }
    if volts.strip():
        given = _read(volts, "V", "signal")
        view["out"] = f"{format_quantity(given, 'V')} in, {format_quantity(given * ratio, 'V')} out"
    return view


# ---- Ohm's law -------------------------------------------------------------------------

QUARTER_WATT = 0.25  # the one resistor size the app assumes (D-421)
OHMS_FORMULAS = {"volts": "V = I × R", "amps": "I = V / R", "ohms": "R = V / I"}
LEAVE_ONE_OHM = (
    "Fill in two of the voltage, the current and the resistance, and leave the third blank "
    "to find it."
)


def _watts(watts: float) -> str:
    return format_quantity(watts, "W")


def quarter_watt(watts: float, volts: float | None = None, series: str = "E12") -> str:
    """Whether a ¼ W resistor copes with `watts`, in a sentence; when too much and the
    voltage across it is fixed (`volts`), the least standard resistance that copes."""
    if watts <= QUARTER_WATT:
        return f"{_watts(watts)} in the resistor: fine for a ¼ W resistor."
    advice = f"use a resistor rated above {_watts(watts)}"
    if volts is not None:
        need = volts**2 / QUARTER_WATT
        least = series_values(need, need * 10.0, series)[0]
        advice = (
            f"with {format_quantity(volts, 'V')} across it, use at least "
            f"{format_quantity(least, OHM)}, or a resistor rated above {_watts(watts)}"
        )
    return f"{_watts(watts)} in the resistor: too much for a ¼ W resistor: {advice}."


def _either_side(ohms: float, series: str) -> list[float]:
    """The standard values next to `ohms` in `series`: below and above it (one when it is
    one)."""
    near = series_values(ohms / 2.0, ohms * 2.0, series)
    exact = [v for v in near if abs(v / ohms - 1.0) < 1e-6]
    if exact:
        return exact
    return [max(v for v in near if v < ohms), min(v for v in near if v > ohms)]


def ohms_view(v: str = "", i: str = "", r: str = "", series: str = "E12") -> dict[str, Any]:
    """Ohm's law from two of `v`, `i` and `r` as typed (`9`, `2m`, `4k7`): the third with
    the sum written out, the power in the resistor and whether a ¼ W one copes; a resistance
    found also as the standard values either side in `series`, with the current each
    passes."""
    given = [bool(x.strip()) for x in (v, i, r)]
    if sum(given) != 2:
        raise FilterError(LEAVE_ONE_OHM)
    series = _series(series)
    if not given[0]:
        amps, ohms = _read(i, "A", "current"), _read(r, OHM, "resistance")
        volts, found = amps * ohms, "volts"
        working = f"{format_quantity(amps, 'A')} × {format_quantity(ohms, OHM)}"
    else:
        volts = _read(v, "V", "voltage")
        if not given[1]:
            ohms = _read(r, OHM, "resistance")
            amps, found = volts / ohms, "amps"
            working = f"{format_quantity(volts, 'V')} / {format_quantity(ohms, OHM)}"
        else:
            amps = _read(i, "A", "current")
            ohms, found = volts / amps, "ohms"
            working = f"{format_quantity(volts, 'V')} / {format_quantity(amps, 'A')}"
    answer = {"volts": (volts, "V"), "amps": (amps, "A"), "ohms": (ohms, OHM)}[found]
    watts = volts * amps
    view: dict[str, Any] = {
        "found": found,
        "answer": format_quantity(*answer),
        "working": f"{OHMS_FORMULAS[found]}: {working} = {format_quantity(*answer)}",
        "power": f"P = V × I: {format_quantity(volts, 'V')} × "
        f"{format_quantity(amps, 'A')} = {_watts(watts)}",
        "quarter": quarter_watt(watts, volts if given[0] else None, series),
    }
    if found == "ohms":
        view["standard"] = {
            "series": series,
            "options": [
                {
                    "value": format_value(s, 4),
                    "amps": format_quantity(volts / s, "A"),
                    "power": _watts(volts**2 / s),
                    "off": _off(volts / s, amps),
                }
                for s in _either_side(ohms, series)
            ],
        }
    return view


# ---- the LED resistor chart (Help → LED resistors) --------------------------------------

THERMAL_VOLTS = 1.380649e-23 * 300.15 / 1.602176634e-19  # kT/q at ngspice's 27 °C
CHART_LEDS = (  # one 5 mm LED of each colour (library/models/led)
    ("WP7113SURDK", "Red"),
    ("WP7113GD", "Green"),
    ("WP7113QBC-D", "Blue"),
    ("WP7113QWC-D", "White"),
)
CHART_SUPPLY = 9.0
CHART_AT = 0.002  # the current each LED's voltage is given at


@dataclass(frozen=True)
class Led:
    """An LED's fitted diode card (`is_`, `n`, `rs`: V = n·Vt·ln(I/IS + 1) + RS·I, the SPICE
    diode's forward curve) and its maximum DC current, when its record gives one."""

    name: str
    is_: float
    n: float
    rs: float
    max_amps: float | None = None

    def volts(self, amps: float) -> float:
        """Its forward voltage at `amps`."""
        return self.n * THERMAL_VOLTS * math.log1p(amps / self.is_) + self.rs * amps

    def amps(self, supply: float, ohms: float) -> float:
        """The current through `ohms` and this LED from `supply`: where the resistor's line
        meets the LED's curve, by bisection (log-spaced)."""
        low, high = 1e-12, supply / ohms
        for _ in range(200):
            mid = math.sqrt(low * high)
            low, high = (mid, high) if supply - ohms * mid - self.volts(mid) > 0 else (low, mid)
        return math.sqrt(low * high)


def led_from(model: Model, name: str) -> Led | None:
    """An LED model as an `Led`, or None when its card isn't a diode the curve can be read
    from."""
    is_, n, rs = (model.param(k) for k in ("is", "n", "rs"))
    if is_ is None:
        return None
    max_amps = model.info.ratings.get("if_avg")
    return Led(name=name, is_=is_, n=n or 1.0, rs=rs or 0.0, max_amps=max_amps)  # SPICE defaults


def _milliamps(amps: float) -> str:
    """A current in mA to two figures, whatever its size, so a chart reads in one unit:
    "7.0 mA", "0.73 mA"."""
    ma = amps * 1000
    return f"{ma:.1f} mA" if ma >= 1 else f"{ma:.2f} mA"


def led_chart(models: ModelLibrary) -> dict[str, Any]:
    """Help → LED resistors (D-421): for one LED of each colour (`CHART_LEDS`), its voltage
    at 2 mA, its maximum current, and the current each E6 resistor from 1k to 22k passes
    from 9 V, every figure from the LED's fitted card."""
    leds = [
        led for model_id, name in CHART_LEDS if model_id in models
        if (led := led_from(models.get(model_id), name)) is not None
    ]  # fmt: skip
    resistors = series_values(1e3, 22e3, "E6")
    return {
        "supply": format_quantity(CHART_SUPPLY, "V"),
        "leds": [
            {
                "name": led.name,
                "volts": format_quantity(led.volts(CHART_AT), "V"),
                "max": format_quantity(led.max_amps, "A") if led.max_amps else "",
            }
            for led in leds
        ],
        "rows": [
            {
                "resistor": format_value(r, 4),
                "amps": [_milliamps(led.amps(CHART_SUPPLY, r)) for led in leds],
            }
            for r in resistors
        ],
    }


TAPER_STEPS = 50  # the charts' rotation steps, 0 to 100 %
TAPER_SHARE = 0.25  # the tapering resistor as a share of the pot (R.G. Keen: ¼ to ⅕)
TAPER_POT = 500e3  # the variable-resistor chart: formulas.md's 500k made to act as a 250k
TAPER_FLOOR_DB = -40.0  # the volume chart's floor: quieter is as good as off
POT_SWAPS = (  # (the pot you have, the value you want): common swaps, in pot values
    (1e6, 500e3), (500e3, 250e3), (500e3, 100e3), (250e3, 100e3), (100e3, 50e3),
    (100e3, 25e3), (50e3, 25e3), (25e3, 10e3), (10e3, 5e3),
)  # fmt: skip


def pot_swap(pot: float, wanted: float, series: str = "E12") -> dict[str, Any]:
    """A pot made to act as a smaller one (D-422): the resistor beside it that gives
    `wanted` (R = 1 / (1/wanted - 1/pot)), the nearest standard one and the value it gives,
    and, used as a variable resistor, how far up its range a linear pot then is halfway
    round (a plain one is at 50 %)."""
    if not 0 < wanted < pot:
        raise ValueError("The value wanted must be smaller than the pot's.")
    exact = 1.0 / (1.0 / wanted - 1.0 / pot)
    resistor = snap_to_series(exact, series)
    halfway = rheostat_ohms(pot, 0.5, "B", resistor) / rheostat_ohms(pot, 1.0, "B", resistor)
    return {
        "exact": format_value(exact, 3),
        "pot": format_value(pot, 3),
        "wanted": format_value(wanted, 3),
        "resistor": format_value(resistor, 3),
        "gives": format_value(_parallel(pot, resistor), 3),
        "halfway": f"{round(100 * halfway)} %",
    }


def pot_swap_view(pot: str, wanted: str) -> dict[str, Any]:
    """Help → Pot tapers' swap form (D-422): `pot_swap` from typed values, with its sum
    written out."""
    pot_ohms = _read(pot, OHM, "pot's value")
    wanted_ohms = _read(wanted, OHM, "value you want")
    if wanted_ohms >= pot_ohms:
        raise FilterError(
            "The value you want must be smaller than the pot's: a resistor beside a pot "
            "only lowers it. For a bigger value, use a bigger pot."
        )
    swap = pot_swap(pot_ohms, wanted_ohms)
    working = f"R = 1 / (1/{swap['wanted']} \u2212 1/{swap['pot']}) = {swap['exact']}"
    nearest = (
        f"{swap['resistor']} is a standard value"
        if swap["resistor"] == swap["exact"]
        else f"nearest standard (E12): {swap['resistor']}, which gives {swap['gives']}"
    )
    return {**swap, "working": f"{working}; {nearest}"}


def divider_share(rotation: float, taper: str, across: float | None = None, lug: int = 1) -> float:
    """A pot as a volume control, signal on lug 3 and lug 1 to ground: the share of the
    signal at the wiper. `across` (a share of the pot's value) is a resistor from the
    wiper to `lug`, beside that part of the track (D-422)."""
    low, high = pot_resistances(TAPER_POT, rotation, taper)  # the share is the same at any value
    if across is not None:
        if lug == 1:
            low = _parallel(low, across * TAPER_POT)
        else:
            high = _parallel(high, across * TAPER_POT)
    return low / (low + high)


def rheostat_ohms(total: float, rotation: float, taper: str, across: float | None = None) -> float:
    """A pot as a variable resistor (lug 1 and the wiper): its resistance, with `across`
    ohms beside those two lugs (D-422)."""
    ohms = pot_resistances(total, rotation, taper)[0]
    return _parallel(ohms, across) if across is not None else ohms


def pot_taper_chart() -> dict[str, Any]:
    """Help → Pot tapers (D-422): the curves its two charts draw, from the pot model. As a
    volume control, the level at the wiper in dB (floored at `TAPER_FLOOR_DB`) for a
    linear, audio and reverse audio pot and a linear one with a ¼ resistor from the wiper
    to lug 1 or lug 3; as a variable resistor, a 500k linear with a 500k across it beside a
    250k linear and audio (kΩ)."""
    rotations = [k / TAPER_STEPS for k in range(TAPER_STEPS + 1)]
    share = "\u00bc of the pot"

    def volume(label: str, taper: str, across: float | None = None, lug: int = 1) -> dict[str, Any]:
        shares = [divider_share(r, taper, across, lug) for r in rotations]
        values = [max(20 * math.log10(max(x, 1e-9)), TAPER_FLOOR_DB) for x in shares]
        return {"label": label, "values": [round(v, 2) for v in values]}

    def resistor(
        label: str, total: float, taper: str, across: float | None = None
    ) -> dict[str, Any]:
        values = [rheostat_ohms(total, r, taper, across) / 1e3 for r in rotations]
        return {"label": label, "values": [round(v, 2) for v in values]}

    pot = format_value(TAPER_POT, 3)
    half = format_value(TAPER_POT / 2, 3)
    return {
        "rotation": [round(100 * r) for r in rotations],
        "share": TAPER_SHARE,
        "floor": TAPER_FLOOR_DB,
        "swaps": [pot_swap(pot, wanted) for pot, wanted in POT_SWAPS],
        "volume": [
            volume("Linear", "B"),
            volume("Audio", "A"),
            volume("Reverse audio", "C"),
            volume(f"Linear, {share} from wiper to lug 1", "B", TAPER_SHARE, 1),
            volume(f"Linear, {share} from wiper to lug 3", "B", TAPER_SHARE, 3),
        ],
        "resistor": [
            resistor(f"{pot} linear", TAPER_POT, "B"),
            resistor(f"{pot} linear, {pot} across", TAPER_POT, "B", TAPER_POT),
            resistor(f"{half} linear", TAPER_POT / 2, "B"),
            resistor(f"{half} audio", TAPER_POT / 2, "A"),
        ],
    }


LIFE_MAX_HOURS = 1000.0  # past this a battery's shelf life, not the pedal, ends it (D-423)


def battery_capacity(guide: BatteryGuide) -> float:
    """The battery's capacity in amp-hours, to its last state (nearly flat, D-423): the
    current through the datasheet test's load at each state's voltage, summed over the
    hours between states (trapezoids)."""
    return sum(
        (b.hours - a.hours) * (a.volts + b.volts) / 2 / guide.load_ohms
        for a, b in pairwise(guide.states)
    )


def battery_life(amps: float, capacity: float) -> dict[str, Any] | None:
    """How long a battery of `capacity` amp-hours lasts at `amps` (D-423): capacity over
    current, as rough as that is ("~170 h"); None for no draw."""
    if amps <= 0:
        return None
    hours = capacity / amps
    return {"hours": hours, "text": _hours_text(hours)}


def _hours_text(hours: float) -> str:
    """Rounded so it doesn't look exact: to the hour under 10 h, to 5 h under 100 h, then to
    10 h, and "1000+ h" past `LIFE_MAX_HOURS`."""
    if hours >= LIFE_MAX_HOURS:
        return f"{LIFE_MAX_HOURS:.0f}+ h"
    if hours < 1:
        return "under 1 h"
    step = 1 if hours < 10 else 5 if hours < 100 else 10
    return f"~{max(step, round(hours / step) * step):.0f} h"


# ---- Miller capacitance (D-463) ----------------------------------------------------------

MILLER_TYPES: tuple[ModelType, ...] = ("triode", "bjt", "jfet")
MILLER_NAMES = {
    "triode": ("grid to plate", "grid to cathode"),
    "bjt": ("base to collector", "base to emitter"),
    "jfet": ("gate to drain", "gate to source"),
}
MILLER_CARD = {"bjt": ("cjc", "cje"), "jfet": ("cgd", "cgs")}
MILLER_FORMULA = "C = C(across) \u00d7 (1 + gain) + C(to common)"


def _card_farads(text: str) -> float | None:
    try:
        value = parse_value(text, "F")
    except ValueError:
        return None
    return value if value > 0 else None


_Block = tuple[tuple[str, ...], dict[str, str], list[str]]  # a subcircuit's nodes, params, lines


def _tube_capacitances(card: str) -> tuple[float | None, float | None]:
    """A triode subcircuit's grid-plate and grid-cathode capacitors: ours name the nodes
    (`Cga G P 1.7e-12`); an added card's are inside the user's subcircuit, which its
    wrapper calls on p, g and k (D-481): read by the nodes they join there, a `{CCG}` value
    from that subcircuit's `PARAMS:` or a `.param`. None for one the card doesn't give."""
    blocks = _subcircuits(card)
    if not blocks:
        return None, None
    params = {k.lower(): v for k, v in _PARAM_SET.findall(
        "\n".join(ln for ln in logical_lines(card) if ln.strip().lower().startswith(".param"))
    )}  # fmt: skip
    found: dict[frozenset[str], float | None] = {}
    outer = next(iter(blocks.values()))

    def read(block: _Block, pins: dict[str, str]) -> None:
        _, own, body = block
        values = params | own
        for line in body:
            words = line.split()
            if len(words) >= 4 and words[0][:1].upper() == "C":
                joined = frozenset(pins.get(w, "") for w in words[1:3])
                found.setdefault(joined, _capacitance(words[3], values))
            elif words and words[0][:1].upper() == "X" and words[-1].lower() in blocks:
                inner = blocks[words[-1].lower()]
                wired = zip(inner[0], words[1:-1], strict=False)
                read(inner, {n: pins.get(w, "") for n, w in wired})

    read(outer, {n: n.upper() for n in outer[0]})
    return found.get(frozenset({"G", "P"})), found.get(frozenset({"G", "K"}))


_PARAM_SET = re.compile(r"([A-Za-z_]\w*)\s*=\s*([^\s=]+)")


def _capacitance(text: str, params: dict[str, str]) -> float | None:
    """A card's capacitor value, a SPICE number or `{NAME}` of one; None otherwise."""
    if text.startswith("{") and text.endswith("}"):
        text = params.get(text[1:-1].strip().lower(), "")
    try:
        value = parse_spice_number(text)
    except ValueError:
        return None
    return value if value > 0 else None


def _subcircuits(card: str) -> dict[str, _Block]:
    """Each `.subckt` in a card, nested ones too, by its name in lower case, in the order
    they open: its nodes, its `PARAMS:` (by lower-case name) and its own lines."""
    blocks: dict[str, _Block] = {}
    inside: list[str] = []
    for line in logical_lines(card):
        words = line.split()
        word = words[0].lower() if words else ""
        if word == ".subckt" and len(words) > 1:
            head = re.split(r"(?i)\bparams:", line, maxsplit=1)
            nodes = tuple(w for w in head[0].split()[2:] if "=" not in w)
            own = {k.lower(): v for k, v in _PARAM_SET.findall(head[1])} if len(head) > 1 else {}
            blocks[words[1].lower()] = (nodes, own, [])
            inside.append(words[1].lower())
        elif word == ".ends" and inside:
            inside.pop()
        elif inside and words and not line.lstrip().startswith("*"):
            blocks[inside[-1]][2].append(line)
    return blocks


def miller_parts(models: ModelLibrary) -> list[dict[str, Any]]:
    """The calculator's choices: each triode, transistor and JFET whose card gives its two
    capacitances, from the card itself (a tube's from its sheet; a transistor's or JFET's
    at 0 V, more than at a working bias)."""
    parts = []
    for kind in MILLER_TYPES:
        for model_id in models.ids(kind):
            model = models.get(model_id)
            if kind == "triode":
                across, common = _tube_capacitances(model.card)
                if across is None and model.yours:  # an added card without them: say so
                    note = "not in its card: type them from its data sheet"
                    parts.append({"id": model_id, "type": kind, "across": "", "common": "",
                                  "names": list(MILLER_NAMES[kind]), "note": note})  # fmt: skip
                    continue
            else:
                card = model.statement
                params = card.params if card else {}
                a, c = MILLER_CARD[kind]
                across, common = (_card_farads(params.get(k, "")) for k in (a, c))
            if across is None:
                continue
            names = MILLER_NAMES[kind]
            parts.append(
                {
                    "id": model_id,
                    "type": kind,
                    "across": format_value(across, 3),
                    "common": format_value(common, 3) if common else "",
                    "names": list(names),
                    "note": (
                        "from its card"
                        if kind == "triode" and model.yours
                        else "from its data sheet"
                        if kind == "triode"
                        else "its card's, at 0 V: less at a working bias, so the answer is a "
                        "little high"
                    ),
                }
            )
    return parts


def _gain(text: str) -> float:
    """A stage's voltage gain, in times (`48`, `-48`: the sign is the inversion) or `34 dB`."""
    cleaned = text.strip().lower()
    if cleaned.endswith("db"):
        return float(10.0 ** (_number(cleaned, "db", "a gain in dB") / 20.0))
    gain = abs(_number(cleaned.replace("\u00d7", ""), "x", "a gain"))
    if gain == 0:
        raise FilterError("A gain of 0 has no Miller effect: give the stage's gain, like 48.")
    return gain


def _pf(farads: float) -> str:
    return format_quantity(farads, "F")


def miller_view(gain: str, across: str, common: str = "", source: str = "") -> dict[str, Any]:
    """Miller capacitance: the capacitance `across` the stage (grid to plate, base to
    collector) counts 1 + its inverting gain times at the input, plus what's from the input
    to common (grid to cathode); with the `source` resistance that drives it (a grid stopper
    and the stage before), the low-pass corner that makes."""
    if not gain.strip() or not across.strip():
        raise FilterError("Give the stage's gain and the capacitance across it.")
    times = _gain(gain)
    c_across = _read(across, "F", "capacitance across the stage")
    c_common = _read(common, "F", "capacitance to common") if common.strip() else 0.0
    miller = c_across * (1.0 + times)
    total = miller + c_common
    working = f"{_pf(c_across)} \u00d7 (1 + {times:.3g}) = {_pf(miller)}"
    if c_common:
        working += f", + {_pf(c_common)} = {_pf(total)}"
    view: dict[str, Any] = {
        "formula": MILLER_FORMULA,
        "miller": _pf(miller),
        "total": _pf(total),
        "working": working,
        "times": f"{times:.3g}",
    }
    if source.strip():
        ohms = _read(source, OHM, "source resistance")
        corner = corner_hz(ohms, total)
        view["corner"] = {
            "text": format_quantity(corner, "Hz"),
            "working": f"1 / (2 \u00d7 \u03c0 \u00d7 {format_quantity(ohms, OHM)} \u00d7 "
            f"{_pf(total)}) = {format_quantity(corner, 'Hz')}",
            "effect": effect("low", corner),
        }
    return view
