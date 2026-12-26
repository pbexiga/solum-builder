"""Our own triodes from their sheets and Blencowe's low-voltage curves (D-426).

  make run CMD="python .claude/skills/fit-model/tools/fit_triodes.py [ID ...]"
then measure the checks:
  make run CMD="python .claude/skills/fit-model/tools/add_model.py \
    .claude/skills/fit-model/tools/remeasure.py ID"

The data are `worked/triode/data.json` (`digitize.py` and `blencowe.py` there read them):
the maker's plate and transfer characteristics (high voltage) and Blencowe's measured
anode curves at 0-10 V and grid current at Va = 12 V. The model is `fit_models.Triode`
(D-426): a high-voltage cathode law, a low-voltage one handed over to it by plate voltage,
and grid current; twelve numbers fitted together by least squares, each data set
(low-voltage plate curves, the sheet's plate curves, its transfer curves, grid current)
weighted equally, errors relative with a floor (3 % of the sheet chart's full scale, 1 % of
the low-voltage chart's, 2 µA for grid current) so the feet of the curves, where a drawn
line is least exact, don't dominate. A penalty keeps plate current rising with plate
voltage everywhere (grid from the chart's most negative curve to +2 V): where the two laws
meet, a fit left alone can fold back, which no tube does and ngspice may not converge on.
Multi-start: the best of 40 starts.

A tube with no low-voltage curves (Blencowe measured only the ECC81, 82, 83 and 88; search
for others, and use any the user supplies) is fitted to the sheet alone, the high law only,
and its record's `va_min` (param) says from which plate voltage the model holds: a starved
stage on it is warned about (D-426).
Writes library/models/triode/ID.lib and .json (the checks' `simulated` left for add_model).
"""

import importlib.util
import json
import sys
from pathlib import Path

import numpy as np

spec = importlib.util.spec_from_file_location("fm", "scripts/fit_models.py")
fm = importlib.util.module_from_spec(spec)
spec.loader.exec_module(fm)

DATA = json.loads(Path(".claude/skills/fit-model/worked/triode/data.json").read_text())
OUT = Path("library/models/triode")
RETRIEVED = "2026-12-01"
LIC = "Our own model built from the maker's data sheet (D-162): the values are Solum Builder's"
BL = "Merlin Blencowe, Triodes at Low Voltages (valvewizard.co.uk)"
BL_FIG = (
    "Blencowe Fig. 2 (anode curves at 0-10 V, ten samples averaged) and Fig. 3 (grid current "
    "at Va = 12 V)"
)
OURS = "(our model from JJ's sheet and Blencowe's low-voltage curves)"
JJ83 = "JJ Electronic ECC83S data sheet (2 pages, current production)"
JJ81 = "JJ Electronic ECC81 data sheet (2 pages, current production)"
JJ82 = "JJ Electronic ECC82 data sheet (2 pages, current production)"
JJ88 = "JJ Electronic E88CC (ECC88, 6922) data sheet (catalogue pages 12-13)"
PH88 = "Philips ECC88 data sheet (1.1.1958)"
GE = "General Electric 12AX7 data sheet ET-T509B (6-53)"
TAD = "Tube Amp Doctor 12AT7/ECC81 technical data RT002 (Version 1.0, 2011)"
EH = "Electro-Harmonix 12AT7WCEH data sheet"
EI = "Ei-RC ECC81/12AT7 data sheet (Nis)"
PINS = {"b.P": 1, "b.G": 2, "b.K": 3, "F1": 4, "F2": 5, "a.P": 6, "a.G": 7, "a.K": 8, "CT": 9}


RA_NOTE = (
    ": the model is 12 % under; JJ's own plate curves give about 59 kΩ here (6 % under this "
    "typical), and the model is 7 % under them: shown, not checked (the user, 2026-12-01)"
)
IA_NOTE_88 = (
    ": the model is 11 % under; JJ's own charts disagree here (its transfer chart about "
    "14.6 mA, its plate chart about 13.5-14 mA; 15.2 against about 18.6 mA at 121 V, -2 V), "
    "Philips' plate chart sits with the transfer chart, and the fit takes every curve: shown, "
    "not checked (the user, 2026-12-09, D-484)"
)
TEN = 0.1  # the checks' tolerance: 10 % of the sheet's figure


def typical(
    src: str,
    va: float,
    vgk: float,
    ia: float,
    gm: float,
    ra: float,
    mu: float,
    where: str,
    other: bool = False,
    shown: dict[str, str] | None = None,
):
    """A sheet's typical characteristics at one bias: four checks, 10 % each (`tol` is in the
    quantity's own units). `other`: another maker's tube than the one fitted: shown beside
    the model, not checked (makers differ; the user, 2026-12-01, D-426). `shown`: a figure
    of the fitted maker's that the model misses, shown with the reason instead of checked
    (the user, 2026-12-01)."""
    note = f"Typical characteristics, Ua {va:g} V, Ug {vgk:g} V ({where})"
    if other:
        note += ": another maker's tube, shown for comparison, not checked (makers differ)"
    c = {"va": va, "vgk": vgk}
    ten = 0.0 if other else TEN
    shown = shown or {}

    def one(q: str, typ: float):
        tol = None if q in shown else (ten * typ or None)
        return (q, c, {"typ": typ, "tol": tol, "source": src, "note": note + shown.get(q, "")})

    return [one("ia", ia), one("gm", gm), one("ra", ra), one("mu", mu)]


def coupled(src: str, rows: list[tuple[float, float, float, str, float]], where: str):
    """A resistance-coupled amplifier table: the plate current at each B+, Ra, Rk, 10 %."""
    return [
        (
            "ia",
            {"b_plus": ub, "ra": ra, "rk": rk},
            {
                "typ": ia,
                "tol": TEN * ia,
                "source": src,
                "note": f"{where}: Ub {ub:g} V, Ra {ra / 1e3:g} k, Rk {rk / 1e3:g} k ({rg})",
            },
        )
        for ub, ra, rk, rg, ia in rows
    ]


PARTS = {
    "12AX7": dict(
        desc=f"12AX7 (ECC83, 7025) high-mu dual triode {OURS}",
        maker="JJ Electronic",
        url="https://static.mercateo.com/f8/46120173547f4560a0f07fe7c8fbf31a/pdf/ecc83s.pdf",
        sheet=f"{JJ83}; {BL}",
        figure=f"JJ ECC83S page 2, plate characteristics (Ug 0 to -4 V, Ua to 375 V) and transfer "
        f"characteristics (Ua 100-250 V); {BL_FIG}",
        caps=(1.6e-12, 1.7e-12, 0.33e-12),
        caps_source=f"{JJ83}, Capacitances: cg/k 1.6 pF, cg/a 1.7 pF, ca 0.33 pF",
        checks=typical(JJ83, 250, -2, 1.2e-3, 1.6e-3, 62.5e3, 100, "page 1", shown={"ra": RA_NOTE})
        + typical(
            GE, 100, -1, 0.5e-3, 1.25e-3, 80e3, 100, "page 1, class A, each section", other=True
        )
        + coupled(
            JJ83,
            [
                (250, 47e3, 1.2e3, "Rg 150k, the next grid: no DC effect", 1.18e-3),
                (400, 47e3, 0.68e3, "Rg 150k", 2.45e-3),
                (250, 100e3, 1.5e3, "Rg 330k", 0.86e-3),
                (400, 100e3, 0.82e3, "Rg 330k", 1.72e-3),
                (250, 220e3, 2.7e3, "Rg 680k", 0.48e-3),
                (400, 220e3, 1.2e3, "Rg 680k", 1.02e-3),
            ],
            "Resistance-coupled amplifier, cathode grid bias",
        ),
    ),
    "12AT7": dict(
        desc=f"12AT7 (ECC81, 6201) high-mu dual triode {OURS}",
        maker="JJ Electronic",
        url="https://effectrode.com/wp-content/uploads/2018/08/ECC81-Data-Sheet.pdf",
        sheet=f"{JJ81}; {BL}",
        figure=f"JJ ECC81 page 2, plate characteristics (Ug 0 to -6 V, Ua to 400 V) and transfer "
        f"characteristics (Ua 100-250 V); {BL_FIG}",
        caps=(2.2e-12, 1.5e-12, 0.2e-12),
        caps_source=f"{TAD}: direct interelectrode capacitances, grid to cathode 2.2 pF, grid to "
        "plate 1.5 pF, plate to cathode 0.2 pF (JJ's sheet gives none)",
        ratings={
            "va_max": 300.0,
            "pa_max": 2.5,
            "vhk_max": 90.0,
            "heater_v": 6.3,
            "heater_i": 0.3,
            "ik_max": 15e-3,
            "rg_max": 1e6,
        },
        rating_sources={
            "va_max": f"{JJ81}: Limiting Values, Ua 300 V",
            "pa_max": f"{JJ81}: Limiting Values, Wa 2.5 W",
            "vhk_max": f"{JJ81}: Limiting Values, Uk/f 90 V",
            "heater_v": f"{JJ81}: Uf 6.3 / 12.6 V (pins 4 and 5 joined against 9, or 4 to 5)",
            "heater_i": f"{JJ81}: If 300 / 150 mA",
            "ik_max": f"{JJ81}: Limiting Values, Ik 15 mA",
            "rg_max": f"{JJ81}: Limiting Values, Rg 1 MΩ (grid circuit resistance, cathode bias)",
        },
        checks=typical(JJ81, 250, -2, 10e-3, 5.5e-3, 11e3, 60, "page 1")
        + typical(
            EI,
            100,
            -1,
            3.0e-3,
            3.75e-3,
            16.5e3,
            62,
            "page 2, Typical characteristics and operating conditions",
            other=True,
        )
        + [
            (
                "ia",
                {"va": 250.0, "vgk": -2.0},
                {
                    "min": 7e-3,
                    "max": 16e-3,
                    "source": EH,
                    "note": "Plate current at 250 V, -2 V (Electrical parameters)",
                },
            ),
            (
                "gm",
                {"va": 250.0, "vgk": -2.0},
                {
                    "min": 4.1e-3,
                    "max": 6.8e-3,
                    "source": EH,
                    "note": "Slope of characteristic at 250 V, -2 V (Electrical parameters)",
                },
            ),
            (
                "mu",
                {"va": 250.0, "vgk": -2.0},
                {
                    "min": 45.0,
                    "source": EH,
                    "note": "Amplification factor at 250 V, -2 V (Electrical parameters)",
                },
            ),
        ]
        + coupled(
            TAD,
            [
                (250, 47e3, 1.2e3, "page 1's table", 1.9e-3),
                (250, 100e3, 2.2e3, "page 1's table", 1.1e-3),
                (250, 220e3, 3.9e3, "page 1's table", 0.6e-3),
            ],
            "Resistance-coupled stage",
        ),
    ),
    "12AU7": dict(
        desc=f"12AU7 (ECC82) medium-mu dual triode {OURS}",
        maker="JJ Electronic",
        url="https://effectrode.com/wp-content/uploads/2018/08/ECC82-Data-Sheet.pdf",
        sheet=f"{JJ82}; {BL}",
        figure=f"JJ ECC82 page 2, plate characteristics (Ug 0 to -20 V, Ua to 400 V) and transfer "
        f"characteristics (Ua 50-300 V); {BL_FIG}",
        caps=(1.9e-12, 1.63e-12, 1.9e-12),
        caps_source=f"{JJ82}, Capacitances (system I): cg/k 1.9 pF, cg/a 1.63 pF, ca 1.9 pF",
        ratings={
            "va_max": 300.0,
            "pa_max": 2.75,
            "vhk_max": 180.0,
            "heater_v": 6.3,
            "heater_i": 0.3,
            "ik_max": 20e-3,
            "rg_max": 1e6,
        },
        rating_sources={
            "va_max": f"{JJ82}: Limiting Values, Ua 300 V",
            "pa_max": f"{JJ82}: Limiting Values, Wa 2.75 W",
            "vhk_max": f"{JJ82}: Limiting Values, Uk/f 180 V",
            "heater_v": f"{JJ82}: Uf 6.3 / 12.6 V (pins 4 and 5 joined against 9, or 4 to 5)",
            "heater_i": f"{JJ82}: If 300 / 150 mA",
            "ik_max": f"{JJ82}: Limiting Values, Ik 20 mA",
            "rg_max": f"{JJ82}: Limiting Values, Rg 1 MΩ (grid circuit resistance, cathode bias)",
        },
        checks=typical(JJ82, 250, -8.5, 10.5e-3, 2.2e-3, 7.7e3, 17, "page 1"),
    ),
    "ECC88": dict(
        desc=f"ECC88 (E88CC, 6DJ8, 6922) high-gm dual triode {OURS}",
        maker="JJ Electronic",
        url="https://www.audiophonics.fr/images2/6186/E88CC.pdf",
        retrieved="2026-12-09",
        sheet=f"{JJ88}; {BL}",
        figure=f"JJ E88CC page 12, plate characteristics (Ug 0 to -6 V, Ua to 190 V) and "
        f"transfer characteristics (Ua 60-120 V), printed turned a quarter; {BL_FIG}",
        caps=(3.1e-12, 1.4e-12, 0.18e-12),
        caps_source=f"{JJ88}, Capacitances (system I): cg/k 3.1 pF, cg/a 1.4 pF, ca 0.18 pF",
        ratings={
            "va_max": 220.0,
            "pa_max": 1.5,
            "vhk_max": 120.0,
            "heater_v": 6.3,
            "heater_i": 0.365,
            "ik_max": 20e-3,
            "rg_max": 1e6,
        },
        rating_sources={
            "va_max": f"{JJ88}: Limiting values, Ua 220 V (Ua0 550 V cold, Ua(Ia=0) 400 V)",
            "pa_max": f"{JJ88}: Limiting values, PaR 1.5 W",
            "vhk_max": f"{JJ88}: Limiting values, U+k/f- 120 V (cathode above the heater, as a "
            "follower on a grounded heater); U-k/f+ is 60 V, which the one rating doesn't carry",
            "heater_v": f"{JJ88}: Uf 6.3 V; {PH88}, page 1: Vf 6.3 V, A.C. or D.C. parallel "
            "supply (one filament across pins 4 and 5, no centre tap: no 12.6 V wiring)",
            "heater_i": f"{JJ88}: If 365 mA; {PH88}, page 1: If 365 mA",
            "ik_max": f"{JJ88}: Limiting values, Ik 20 mA",
            "rg_max": f"{JJ88}: Limiting values, Rg 1 MΩ",
        },
        package={
            "name": "9-pin noval",
            "pins": PINS,
            "source": f"{JJ88}, page 13's base diagram (noval, bottom view): pins 1-3 plate, "
            "grid and cathode of the primed system, 4 and 5 heater, 6-8 the unprimed system, "
            f"9 the screen between them ({PH88}, page 1, labels it s); unit A the unprimed on "
            "6-8, as the 12AX7 (D-427)",
            "spare": {
                "CT": {
                    "name": "S",
                    "does": "the screen between the two systems, not a heater tap: wire it to "
                    "ground (or leave it open)",
                    "source": f"{PH88}, page 1: pin 9 labelled s, the capacitances given to "
                    f"k+f+s; {JJ88} draws it joined to the screen between the systems (D-482)",
                }
            },
        },
        checks=typical(
            JJ88, 90, -1.3, 15e-3, 12.5e-3, 2.6e3, 33, "page 13", shown={"ia": IA_NOTE_88}
        ),
    ),
}
PKG_SOURCE = {
    tube: f"{sheet}, page 1's base diagram (noval, bottom view): pins 1-3 plate, grid and "
    "cathode of the primed system, 4 and 5 heater, 6-8 the unprimed system, 9 heater centre "
    "tap; unit A the unprimed on 6-8, as the 12AX7 (D-427)"
    for tube, sheet in (("12AT7", JJ81), ("12AU7", JJ82))
}


def thin(pts, n):
    step = max(1, len(pts) // n)
    return pts[::step] + ([pts[-1]] if (len(pts) - 1) % step else [])


SHEET_FLOOR, LOW_FLOOR, GRID_FLOOR = 0.03, 0.01, 2e-6  # of full scale; amps


def datasets(tube: str):
    """[(name, va, vg, i, floor, is_grid)] as arrays; no low-voltage sets without the data."""
    d = DATA[tube]
    fs = max(i for c in d["jj_plate"].values() for _, i in c)
    sets = []
    if "bl_plate" in d:
        rows = [
            (va, float(u), i)
            for u, c in d["bl_plate"].items()
            for va, i in thin([p for p in c if p[0] >= 0.75], 12)
        ]
        sets.append(
            ("low-voltage plate", *np.array(rows).T, LOW_FLOOR * max(r[2] for r in rows), False)
        )
    rows = [(va, float(u), i) for u, c in d["jj_plate"].items() for va, i in c if i >= 0.005 * fs]
    sets.append(("sheet plate", *np.array(rows).T, SHEET_FLOOR * fs, False))
    rows = [
        (float(u), vg, i) for u, c in d["jj_transfer"].items() for vg, i in c if i >= 0.005 * fs
    ]
    sets.append(("sheet transfer", *np.array(rows).T, SHEET_FLOOR * fs, False))
    if "bl_grid" in d:
        g = np.array([(vg, i) for vg, i in thin(d["bl_grid"], 20)])
        sets.append(("grid current", np.full(len(g), 12.0), g[:, 0], g[:, 1], GRID_FLOOR, True))
    return sets


def fold_grid(tube: str):
    """Where plate current must rise with plate voltage: Va 0.3-450 V, grid from the chart's
    most negative curve to +2 V; and the slope that counts as large (full scale per 100 V)."""
    d = DATA[tube]
    ug = min(float(u) for u in d["jj_plate"])
    va = np.geomspace(0.3, 450, 160)
    vg = np.linspace(ug, 2.0, 40)
    fs = max(i for c in d["jj_plate"].values() for _, i in c)
    return np.meshgrid(va, vg), fs / 100


def model_i(t, va, vg, grid):
    return t.ig(vg) if grid else t.ia(va, vg)


FOLD_WEIGHT = 100.0  # and where the tube conducts, a slope of at least 0.1 % of `slope`


def residuals(x, sets, fold):
    t = fm.Triode.from_vector(x)
    r = [
        (model_i(t, va, vg, grid) - i) / (i + floor) / np.sqrt(len(i))
        for _, va, vg, i, floor, grid in sets
    ]
    (va, vg), slope = fold
    ia = t.ia(va, vg)
    rise = np.diff(ia, axis=1) / np.diff(va, axis=1)
    on = ia[:, 1:] > 0.01 * slope * 100  # conducting: above 1 % of full scale
    short = np.where(on, np.minimum(rise - 1e-3 * slope, 0.0), np.minimum(rise, 0.0))
    r.append(FOLD_WEIGHT * short.ravel() / slope)
    return np.concatenate(r)


#         G     mu    gamma C     Gg    xi   Cg    G_lo  mu_lo gam_lo C_lo  Vx
LO = [1e-5, 5.0, 1.0, 0.1, 1e-6, 1.0, 1.0, 1e-5, 2.0, 1.0, 0.1, 2.0]
HI = [1.0, 150.0, 2.5, 30.0, 0.1, 3.0, 50.0, 1.0, 150.0, 2.5, 30.0, 300.0]
LOG = [True, False, False, True, True, False, True, True, False, False, True, True]


def fit(tube: str):
    sets = datasets(tube)
    fold = fold_grid(tube)
    n = 12 if "bl_plate" in DATA[tube] else 7
    lo, hi, lg = LO[:n], HI[:n], LOG[:n]
    if "bl_grid" not in DATA[tube]:
        raise SystemExit(
            f"{tube}: no grid-current curve: find one (a sheet's or a measured one) first"
        )
    rng = np.random.default_rng(3)
    best = None
    for _ in range(40):
        x0 = [
            float(np.exp(np.log(a) + (np.log(b) - np.log(a)) * rng.random()))
            if g
            else a + (b - a) * rng.random()
            for a, b, g in zip(lo, hi, lg, strict=True)
        ]
        x = fm.least_squares(lambda p: list(residuals(p, sets, fold)), x0, lo, hi, steps=250)
        r = residuals(x, sets, fold)
        if best is None or r @ r < best[0]:
            best = (float(r @ r), x)
    t = fm.Triode.from_vector(best[1])
    (va, vg), _ = fold
    folds = int((np.diff(t.ia(va, vg), axis=1) < -1e-12).sum())
    return t, sets, folds


def rms(t, va, vg, i, floor, grid, sel=None):
    sel = np.ones(len(i), bool) if sel is None else sel
    if not sel.any():
        return None
    e = (model_i(t, va[sel], vg[sel], grid) - i[sel]) / (i[sel] + floor)
    worst = 100 * np.max(np.abs(e))
    return f"{100 * np.sqrt(np.mean(e * e)):.1f} % rms ({sel.sum()} pts, worst {worst:.0f} %)"


RANGES = {"low-voltage plate": ((0, 3), (3, 10)), "sheet plate": ((0, 60), (60, 150), (150, 450)),
          "sheet transfer": ((0, 60), (60, 150), (150, 450))}  # fmt: skip


def report(tube, t, sets, folds):
    errors = {}
    names = fm.TRIODE_NAMES[: len(t.vector())]
    numbers = ", ".join(f"{n}={v:.6g}" for n, v in zip(names, t.vector(), strict=True))
    print(f"\n=== {tube}: {numbers}")
    print(f"  plate current falling with plate voltage at {folds} grid points (want 0)")
    for name, va, vg, i, floor, grid in sets:
        for lo, hi in RANGES.get(name, ((0, 1e9),)):
            e = rms(t, va, vg, i, floor, grid, (va >= lo) & (va < hi))
            if e:
                errors[name if name == "grid current" else f"{name} {lo}-{hi} V"] = e
    for k, v in errors.items():
        print(f"  {k:28s} {v}")
    for q, c, d in PARTS[tube]["checks"]:
        if "va" in c:
            point = t.small_signal(c["va"], c["vgk"])
            got = dict(zip(("ia", "gm", "ra", "mu"), point, strict=True))[q]
            if d.get("tol"):
                said = f"sheet {d['typ']:.4g}, {100 * (got / d['typ'] - 1):+.0f} %"
            else:
                said = f"sheet {d.get('min', '—')} to {d.get('max', '—')}"
            print(f"  check {q:2s} at {c['va']:g} V, {c['vgk']:g} V: {got:.4g} ({said})")
    return errors


def card(tube, t, caps):
    names = fm.TRIODE_NAMES[: len(t.vector())]
    head = [
        f"{tube} triode, one section (our model, D-426: {PARTS[tube]['sheet']})",
        "Dempwolf-Holters-Zolzer cathode laws, low-voltage handed over to high by "
        "s = 1/(1+(Va/Vx)^2)",
        ", ".join(f"{n}={v:.6g}" for n, v in zip(names, t.vector(), strict=True)),
    ]
    return fm.triode_card(tube, t, *caps, head)


def va_min(tube: str) -> float:
    """Without low-voltage curves: the sheet curves' lowest plate voltage, to 10 V below."""
    sets = [x for x in datasets(tube) if x[0].startswith("sheet")]
    return float(10 * np.floor(min(float(x[1].min()) for x in sets) / 10))


def write(tube, t, errors):
    p = PARTS[tube]
    (OUT / f"{tube}.lib").write_text(card(tube, t, p["caps"]))
    path = OUT / f"{tube}.json"
    prev = json.loads(path.read_text()) if path.exists() else {}
    rec = {
        "id": tube,
        "type": "triode",
        "description": p["desc"],
        "spice_name": tube,
        "kind": "subckt",
        "pins": ["P", "G", "K"],
        "card": f"{tube}.lib",
        "manufacturer": p["maker"],
        "source": {
            "url": p["url"],
            "retrieved": p.get("retrieved", RETRIEVED),
            "licence": LIC,
            "original": "Solum Builder fit",
        },
        "datasheet": p["url"],
        "fixes": [],
        "ratings": p.get("ratings") or prev["ratings"],
        "rating_sources": p.get("rating_sources") or prev["rating_sources"],
        "channels": 2,
        "package": p.get("package")
        or prev.get("package")
        or {"name": "9-pin noval", "pins": PINS, "source": PKG_SOURCE[tube]},
        "fit": {
            "sheet": p["sheet"],
            "figure": p["figure"],
            "points": [],
            "method": "Twelve numbers (the high-voltage law G, mu, gamma, C; grid current Gg, xi, "
            "Cg, no floor; the low-voltage law G_lo, mu_lo, gamma_lo, C_lo; the hand-over Vx) "
            "fitted together by least squares to the curves in .claude/skills/fit-model/worked/"
            "triode/data.json, each data set weighted equally, errors relative with a floor of "
            "3 % of the sheet chart's full scale (1 % of Blencowe's, 2 µA for grid current), "
            "plate current held rising with plate voltage; the best of 40 starts "
            "(fit_triodes.py, D-426). Capacitances: " + p["caps_source"],
            "note": "Error of the fit: "
            + "; ".join(f"{k} {v.split(' (')[0]}" for k, v in errors.items())
            + ". Tubes vary: Blencowe measured up to ±50 % in plate resistance between samples "
            "at low voltage. 10-60 V rests on the sheet's lowest curves near their foot.",
        },
        "params": fm.triode_params(t, *p["caps"]) | ({} if t.low else {"va_min": va_min(tube)}),
        **(
            {}
            if t.low
            else {
                "param_sources": {
                    "va_min": "The lowest plate voltage of the sheet's curves used in the fit: "
                    "below it the model has no data (no low-voltage curves for this tube, D-426)"
                },
            }
        ),
        "validation": [
            {"quantity": q, "conditions": c, "datasheet": d, "simulated": 0.0}
            for q, c, d in p["checks"]
        ],
    }
    path.write_text(json.dumps(rec, indent=2, ensure_ascii=False) + "\n")


def main() -> None:
    for tube in sys.argv[1:] or list(PARTS):
        t, sets, folds = fit(tube)
        errors = report(tube, t, sets, folds)
        if folds:
            raise SystemExit(
                f"{tube}: plate current falls with plate voltage somewhere: not written"
            )
        write(tube, t, errors)


main()
