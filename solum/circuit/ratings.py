"""Voltage ratings (D-203, D-360, D-429): the capacitor ratings sold by kind, what a supply
calls for, the ratings *Use suggested ratings* fills in, a resistor's working voltage, and
where a voltage stops being safe to touch; a regulator's heat against its package (D-472)."""

from collections.abc import Mapping

from solum.circuit.connectivity import Nets
from solum.circuit.schema import RATED, Battery, Capacitor, Circuit, Regulator, Resistor
from solum.models import Model
from solum.units import parse_value

CAP_MARGIN = 0.8  # a capacitor with more than this share of its rating across it is too close
# volts: electrolytics sold, to the 450 V a tube's high-voltage supply needs (D-429)
CAP_RATINGS = (6.3, 10.0, 16.0, 25.0, 35.0, 50.0, 63.0, 100.0, 160.0, 200.0, 250.0, 350.0,
               400.0, 450.0)  # fmt: skip
# volts: box film (WIMA MKS 2: 50, 63, 100, 250, 400, 630 VDC) and leaded ceramics, C0G
# included (TDK FG18 / FG28: 25, 50, 100, 250 VDC), as sold, the footprints' own (D-429)
FILM_RATINGS = (50.0, 63.0, 100.0, 250.0, 400.0, 630.0)
CERAMIC_RATINGS = (25.0, 50.0, 100.0, 250.0)
# volts: bipolar electrolytics, Nichicon UES (the footprint's own: 16, 25, 35, 50 V; D-435)
BIPOLAR_RATINGS = (16.0, 25.0, 35.0, 50.0)
_UNRATED = {"film": FILM_RATINGS, "ceramic": CERAMIC_RATINGS, "c0g": CERAMIC_RATINGS}
_SERIES = {**_UNRATED, "bipolar": BIPOLAR_RATINGS}
# volts: a film or ceramic with more than this across and no rating gets asked for one: the
# smallest rating sold for it (50 V) with `CAP_MARGIN` spare (D-429)
UNRATED_TOP = CAP_MARGIN * 50.0
# volts DC: above it a voltage isn't safe to touch: IEC 62368-1's ES1 limit, 60 V DC (Table
# 4, steady state; ES2 to 120 V); the high-voltage warning and the bleeder check (D-429)
SAFE_DC = 60.0
# a heater more than this share over its sheet's voltage (6.3 V ± 10 %, RCA Tube Handbook
# HB-3's heater ratings; JJ's sheets give no tolerance); under it is a design choice (D-429)
HEATER_TOLERANCE = 0.1
# volts: the most across a resistor: the user's own, a 0.4 W 0204 metal film (musikding.de,
# "Maximum voltage 200V"); its power rating limits it below √(P·R) (D-429)
RESISTOR_MAX_V = 200.0
# °C around a regulator: its sheet's own 25 °C, where (TJ max - 25) / RθJA is the heat its
# package sheds in free air; the warning at half of it leaves room for a warm box (D-472)
AMBIENT_C = 25.0
# volts: resistor working voltages to suggest, with what gives each (D-446): the 0204's
# (above), the 0207 metal film's (Yageo MF0207, Vishay MRS25, TE LR1, D-429), and a
# high-voltage metal glaze's (Vishay VR25: 1600 V DC, 100k to 22M, its sheet's Table)
RESISTOR_RATINGS = (
    (RESISTOR_MAX_V, "a small (0204) metal film"),
    (350.0, "a 0207 metal film (Vishay MRS25, Yageo MF0207)"),
    (1600.0, "a high-voltage resistor (Vishay VR25, 100k and up)"),
)
# the problems whose rows offer *Use suggested ratings* (D-360)
RATING_RULES = ("cap-no-rating", "cap-over-voltage", "cap-rating-close", "cap-needs-rating",
                "resistor-needs-rating", "resistor-over-voltage")  # fmt: skip


def cap_rating(volts: float, kind: str | None = None) -> float | None:
    """The smallest rating sold with `volts` inside `CAP_MARGIN` of it (16 V for 9 V, 25 V
    for 18 V), from `kind`'s series (electrolytics' when None or polarised); None past the
    largest."""
    series = _SERIES.get(kind or "", CAP_RATINGS)
    return next((r for r in series if volts <= CAP_MARGIN * r), None)


def resistor_rating(across: float) -> tuple[float, str] | None:
    """The smallest working voltage in `RESISTOR_RATINGS` with `across` inside `CAP_MARGIN`
    of it, and what gives it (D-446); None past the largest."""
    return next(((v, what) for v, what in RESISTOR_RATINGS if across <= CAP_MARGIN * v), None)


def on_high_voltage(ends: tuple[float, float]) -> bool:
    """A part with either end past `SAFE_DC` from ground: on a high-voltage supply's side
    (D-446)."""
    return max(abs(ends[0]), abs(ends[1])) > SAFE_DC


def resistor_needs_rating(part: Resistor, ends: tuple[float, float]) -> bool:
    """A resistor with no working voltage on the high-voltage side (D-446): what to buy for
    it has to be said, whatever is across it now."""
    return part.rating_v is None and on_high_voltage(ends)


def needs_rating(part: Capacitor, across: float) -> bool:
    """A film or ceramic with no rating and more across it than `UNRATED_TOP` (D-429): one
    from the drawer may be rated 50 V."""
    return part.kind in _UNRATED and part.rating_v is None and across > UNRATED_TOP


def supply_top(circuit: Circuit) -> float | None:
    """The highest supply the circuit can have, by its size: the Power menu's rails and the
    battery's voltage, whatever the plugs say (a rating is for when it's powered). None
    with neither."""
    found = [abs(v) for v in circuit.power.rails.values()]
    found += [parse_value(p.volts) for p in circuit.parts if isinstance(p, Battery)]
    return max(found, default=None)


def suggested_cap_rating(circuit: Circuit) -> float | None:
    """The rating an electrolytic or tantalum gets on choosing its type: `cap_rating` of
    `supply_top`, or None with no supply (D-360)."""
    top = supply_top(circuit)
    return cap_rating(top) if top else None


def cap_rating_view(circuit: Circuit) -> dict[str, object] | None:
    """The view's `cap_rating`: the rating to fill (`suggested_cap_rating`) and the kinds
    that take one, so the form keeps no list of its own (D-360). None with no supply."""
    volts = suggested_cap_rating(circuit)
    return None if volts is None else {"volts": volts, "kinds": list(RATED)}


def rating_fill(
    circuit: Circuit, nets: Nets, voltages: Mapping[str, float] | None
) -> dict[str, float]:
    """The ratings *Use suggested ratings* sets, by ref (D-360): every electrolytic and
    tantalum with none (`suggested_cap_rating`); with the DC (`voltages`), a film or ceramic
    with none that needs one (`needs_rating`, D-429), and any capacitor whose rating is
    under or too close to the DC across it, each from its kind's series (`cap_rating`). A
    rating that's fine stays, and a film or ceramic with little across it stays unrated."""
    fill: dict[str, float] = {}
    supply = suggested_cap_rating(circuit)
    for p in circuit.parts:
        if isinstance(p, Resistor) and (ends := _ends(nets, p, voltages)) is not None:
            dc = abs(ends[0] - ends[1])
            over = dc > (p.rating_v or RESISTOR_MAX_V)
            if (resistor_needs_rating(p, ends) or over) and (r := resistor_rating(dc)):
                fill[p.ref] = r[0]
            continue
        if not isinstance(p, Capacitor) or p.kind is None:
            continue
        across = _across(nets, p, voltages)
        if p.rating_v is None and p.kind in RATED:
            if supply is not None:
                fill[p.ref] = supply
            continue
        if across is None:
            continue
        unrated = p.rating_v is None and needs_rating(p, across)
        close = p.rating_v is not None and across > CAP_MARGIN * p.rating_v
        if (unrated or close) and (better := cap_rating(across, p.kind)) is not None:
            fill[p.ref] = better
    return fill


def _ends(
    nets: Nets, part: Capacitor | Resistor, voltages: Mapping[str, float] | None
) -> tuple[float, float] | None:
    """The DC at a two-pin part's pins 1 and 2, or None without the DC."""
    if voltages is None:
        return None
    a, b = (voltages.get(nets.net_of(part.ref, pin)) for pin in ("1", "2"))
    return None if a is None or b is None else (a, b)


def _across(nets: Nets, part: Capacitor, voltages: Mapping[str, float] | None) -> float | None:
    """The DC across a capacitor, or None without the DC."""
    ends = _ends(nets, part, voltages)
    return None if ends is None else abs(ends[0] - ends[1])


def resistor_voltages(
    circuit: Circuit, nets: Nets, voltages: Mapping[str, float]
) -> dict[str, float]:
    """The DC across each resistor with no working voltage on the high-voltage side
    (`resistor_needs_rating`), by ref: what the parts list says it has to take (D-446)."""
    found: dict[str, float] = {}
    for p in circuit.parts:
        ends = _ends(nets, p, voltages) if isinstance(p, Resistor) else None
        if isinstance(p, Resistor) and ends is not None and resistor_needs_rating(p, ends):
            found[p.ref] = abs(ends[0] - ends[1])
    return found


def regulator_limit(model: Model) -> float | None:
    """Watts a regulator's package sheds in free air with no heatsink: (its `tj_max` −
    `AMBIENT_C`) / its `rth_ja`, both from its sheet (D-472); None if its record lacks them."""
    ratings = model.info.ratings
    if "tj_max" not in ratings or "rth_ja" not in ratings:
        return None
    return (ratings["tj_max"] - AMBIENT_C) / ratings["rth_ja"]


def regulator_heat(model: Model, vin: float, vgnd: float, vout: float, iout: float) -> float:
    """Watts a linear regulator turns into heat: its output current across the drop from
    input to output, and its bias current (`i_bias`, to its gnd or ADJ pin) across input to
    that pin (D-472). Volts are its pins'; `iout` what it gives at its output."""
    return (vin - vout) * iout + (vin - vgnd) * model.info.params["i_bias"]


def regulator_output(part: Regulator, nets: Nets, currents: Mapping[str, float]) -> float | None:
    """Amps a regulator gives at its output in an `.op` run: its out pin's meter (D-472,
    `"U1.io"`, into the pin), turned round; None if the run didn't meter it."""
    given = currents.get(f"{part.ref}.io")
    return None if given is None else max(-given, 0.0)


def regulator_heat_at(
    part: Regulator,
    model: Model,
    nets: Nets,
    voltages: Mapping[str, float],
    currents: Mapping[str, float],
) -> float | None:
    """`regulator_heat` at an `.op` run's voltages and currents; None without its meter."""
    iout = regulator_output(part, nets, currents)
    if iout is None:
        return None
    vin, vgnd, vout = (voltages[nets.net_of(part.ref, pin)] for pin in ("in", "gnd", "out"))
    return regulator_heat(model, vin, vgnd, vout, iout)
