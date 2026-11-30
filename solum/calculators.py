"""Tools → Calculators… (D-319, D-320): the sums a builder does by hand, worked out with
the numbers shown. Pure; values parsed and written by `units`.

- An RC filter: its corner from its parts, or a part from the corner (`filter_view`).
- A voltage divider, and how far a load pulls its middle down (`divider_view`).
- Resistors or capacitors in series and in parallel, and the standard pair that makes a
  value (`combine_view`).
- Decibels and voltage ratios (`db_view`).
- Ohm's law, the power and a ¼ W resistor (`ohms_view`); an LED's resistor and how bright
  it is (`led_view`, D-421).
"""

import math
from dataclasses import dataclass
from typing import Any, Literal

from solum.guides import LedBrightness, LedGuide
from solum.models import ModelLibrary
from solum.units import (
    format_quantity,
    format_value,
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


# ---- an LED's resistor -----------------------------------------------------------------

THERMAL_VOLTS = 1.380649e-23 * 300.15 / 1.602176634e-19  # kT/q at ngspice's 27 °C


@dataclass(frozen=True)
class Led:
    """An LED for the calculator: its fitted diode card (`is_`, `n`, `rs`: V = n·Vt·ln(I/IS
    + 1) + RS·I, the SPICE diode's forward curve), its maximum DC current and its sheet's
    brightness, when known."""

    name: str
    is_: float
    n: float
    rs: float
    max_amps: float | None = None
    brightness: LedBrightness | None = None

    def volts(self, amps: float) -> float:
        """Its forward voltage at `amps`."""
        return self.n * THERMAL_VOLTS * math.log1p(amps / self.is_) + self.rs * amps


def calculator_leds(models: ModelLibrary, guide: LedGuide | None) -> dict[str, Led]:
    """Every LED model as the calculator's LED, by id: those in leds.yaml first, in its
    order, named and with their sheet's brightness; any other (one you added) by its id,
    without."""
    listed = {b.model: b for b in guide.leds} if guide else {}
    ids = [m for m in listed if m in models] + [m for m in models.ids("led") if m not in listed]
    out = {}
    for model_id in ids:
        model = models.get(model_id)
        is_, n, rs = (model.param(k) for k in ("is", "n", "rs"))
        if is_ is None:
            continue  # not a diode card the curve can be read from
        shine = listed.get(model_id)
        out[model_id] = Led(
            name=f"{shine.name} ({model_id})" if shine else model_id,
            is_=is_,
            n=n or 1.0,  # SPICE's defaults
            rs=rs or 0.0,
            max_amps=model.info.ratings.get("if_avg"),
            brightness=shine,
        )
    return out


def _led_amps(supply: float, ohms: float, led: Led | None, vf: float) -> float:
    """The current through `ohms` and the LED from `supply`: the LED's curve met by
    bisection (log-spaced), or (supply − vf) / R for a typed voltage."""
    if led is None:
        return (supply - vf) / ohms
    low, high = 1e-12, supply / ohms
    for _ in range(200):
        mid = math.sqrt(low * high)
        low, high = (mid, high) if supply - ohms * mid - led.volts(mid) > 0 else (low, mid)
    return math.sqrt(low * high)


def _mcd(mcd: float) -> str:
    """An intensity to two figures: "450 mcd", "4.6 mcd"."""
    return f"{float(f'{mcd:.2g}'):g} mcd"


LOWEST_SHOWN = 0.001  # amps: the LED sheets' curves can't be read below about 1 mA (D-421)


def brightness_words(led: LedBrightness, amps: float, reference: LedBrightness) -> list[str]:
    """How bright an LED is at `amps`, in short plain lines for someone learning: what it
    gives, then against an LED made for status lights (`reference`, leds.yaml) (D-421)."""
    mcd = led.mcd_at(amps)
    lines = [f"About {_mcd(mcd)} (millicandela: how bright an LED looks from the front)."]
    needs = f"An LED made for status lights gives about {_mcd(reference.mcd)}"
    if mcd < (reference.mcd_min or reference.mcd):
        lines.append(f"Dim: {needs[0].lower()}{needs[1:]}.")
    elif mcd < 2.0 * reference.mcd:
        lines.append(f"{needs}: this is about as bright, enough to see it's on.")
    else:
        lines.append(f"{needs}: this is {mcd / reference.mcd:.0f} times brighter than it needs.")
    return lines


def _dimmer(
    supply: float, led: Led, amps: float, series: str, reference: LedBrightness
) -> str | None:
    """A bigger standard resistor that still lights the LED well: one for the status-light
    brightness, but never below `LOWEST_SHOWN` (no sheet shows less); None when the current
    is already about that low."""
    if led.brightness is None:
        return None
    enough = reference.mcd / led.brightness.mcd * led.brightness.at  # a status light's
    target = max(enough, LOWEST_SHOWN)
    if target >= 0.9 * amps or supply <= led.volts(target):
        return None
    exact = (supply - led.volts(target)) / target
    ohms = max(series_values(exact / 2.0, exact, series))  # at or under: at least `target`
    at = _led_amps(supply, ohms, led, 0.0)
    why = (
        "as bright as a status light needs"
        if enough >= LOWEST_SHOWN * (1 - 1e-9)
        else "still easy to see (1 mA is as low as the LED's datasheet goes)"
    )
    return (
        f"With a {format_value(ohms, 4)} it would take {format_quantity(at, 'A')} and give "
        f"about {_mcd(led.brightness.mcd_at(at))}: {why}, and the battery lasts longer."
    )


def _limit(led: Led | None, amps: float) -> str | None:
    if led is None or led.max_amps is None or amps <= led.max_amps:
        return None
    return (
        f"Over the LED's maximum of {format_quantity(led.max_amps, 'A')} (its sheet): it "
        "will fail. Use a bigger resistor."
    )


def led_view(
    supply: str,
    led: Led | None = None,
    vf: str = "",
    i: str = "",
    r: str = "",
    series: str = "E12",
    reference: LedBrightness | None = None,
) -> dict[str, Any]:
    """An LED's resistor from `supply`: the LED's voltage from its card (`led`) or as typed
    (`vf`), and the current (`i`) or the resistor (`r`), the other found with the sum written
    out. A resistor found comes with the standard values either side in `series` and the
    current each passes. The power in the resistor and the ¼ W check; how bright the LED is
    against `reference` when its sheet's brightness is known; a current over its maximum
    said."""
    volts = _read(supply, "V", "supply")
    if bool(i.strip()) == bool(r.strip()):
        raise FilterError("Fill in the current or the resistor, and leave the other blank.")
    typed = 0.0
    if led is None:
        if not vf.strip():
            raise FilterError("Pick an LED, or type its voltage.")
        typed = _read(vf, "V", "LED's voltage")
    series = _series(series)

    def drop(amps: float) -> float:
        return led.volts(amps) if led else typed

    if i.strip():
        amps = _read(i, "A", "current")
        if volts <= drop(amps):
            raise FilterError(
                f"The supply must be above the LED's voltage ({format_quantity(drop(amps), 'V')} "
                f"at {format_quantity(amps, 'A')})."
            )
        ohms = (volts - drop(amps)) / amps
        found = "ohms"
        working = (
            f"R = (Vsupply − Vled) / I: ({format_quantity(volts, 'V')} − "
            f"{format_quantity(drop(amps), 'V')}) / {format_quantity(amps, 'A')} = "
            f"{format_quantity(ohms, OHM)}"
        )
    else:
        ohms = _read(r, OHM, "resistor")
        if led is None and volts <= typed:
            raise FilterError(
                f"The supply must be above the LED's voltage ({format_quantity(typed, 'V')})."
            )
        amps = _led_amps(volts, ohms, led, typed)
        found = "amps"
        working = (
            f"I = (Vsupply − Vled) / R: ({format_quantity(volts, 'V')} − "
            f"{format_quantity(drop(amps), 'V')}) / {format_quantity(ohms, OHM)} = "
            f"{format_quantity(amps, 'A')}"
        )
    shine = led.brightness if led else None

    bright: list[str] = []
    if led and shine and reference:
        bright = brightness_words(shine, amps, reference)
        over = _limit(led, amps)  # it already says to use a bigger resistor
        dimmer = None if over else _dimmer(volts, led, amps, series, reference)
        bright += [dimmer] if dimmer else []

    view: dict[str, Any] = {
        "found": found,
        "answer": format_quantity(
            ohms if found == "ohms" else amps, OHM if found == "ohms" else "A"
        ),
        "vf": format_quantity(drop(amps), "V"),
        "vf_from": "from its fitted curve" if led else "as typed",
        "working": working,
        "quarter": quarter_watt((volts - drop(amps)) * amps),
        "brightness": bright,
        "limit": _limit(led, amps),
    }
    if found == "ohms":
        options = []
        for s in _either_side(ohms, series):
            at = _led_amps(volts, s, led, typed)
            options.append(
                {
                    "value": format_value(s, 4),
                    "amps": format_quantity(at, "A"),
                    "mcd": _mcd(shine.mcd_at(at)) if shine else "",
                    "limit": bool(_limit(led, at)),
                }
            )
        view["standard"] = {"series": series, "options": options}
    return view
