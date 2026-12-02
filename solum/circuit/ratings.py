"""Voltage ratings (D-203, D-360, D-429): the capacitor ratings sold by kind, what a supply
calls for, the ratings *Use suggested ratings* fills in, a resistor's working voltage, and
where a voltage stops being safe to touch."""

from collections.abc import Mapping

from solum.circuit.connectivity import Nets
from solum.circuit.schema import RATED, Battery, Capacitor, Circuit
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
# the problems whose rows offer *Use suggested ratings* (D-360)
RATING_RULES = ("cap-no-rating", "cap-over-voltage", "cap-rating-close", "cap-needs-rating")


def cap_rating(volts: float, kind: str | None = None) -> float | None:
    """The smallest rating sold with `volts` inside `CAP_MARGIN` of it (16 V for 9 V, 25 V
    for 18 V), from `kind`'s series (electrolytics' when None or polarised); None past the
    largest."""
    series = _SERIES.get(kind or "", CAP_RATINGS)
    return next((r for r in series if volts <= CAP_MARGIN * r), None)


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


def _across(nets: Nets, part: Capacitor, voltages: Mapping[str, float] | None) -> float | None:
    """The DC across a capacitor, or None without the DC."""
    if voltages is None:
        return None
    a, b = (voltages.get(nets.net_of(part.ref, pin)) for pin in ("1", "2"))
    return None if a is None or b is None else abs(a - b)
