"""Fit 1N60, BAT42 (D-156), BYV26 (D-443) and UF4007 (D-454) and write their .lib and .json:
the IDs named on the command line, or all. Measure afterwards with
make run CMD="python .claude/skills/fit-model/tools/add_model.py
    .claude/skills/fit-model/tools/remeasure.py 1N60 BAT42", from the repo root."""

import importlib.util
import json
import math
import sys
from pathlib import Path

spec = importlib.util.spec_from_file_location("fit_models", "scripts/fit_models.py")
fm = importlib.util.module_from_spec(spec)
spec.loader.exec_module(fm)

N60 = [
    (0.2989, 0.7963),
    (0.4454, 2.4508),
    (0.586, 4.5721),
    (0.7192, 7.1121),
    (0.8431, 10.0709),
    (0.9571, 13.3936),
    (1.0595, 17.0595),
    (1.15, 21.0343),
    (1.2272, 25.27),
]
B42 = [
    (0.1399, 0.01065),
    (0.1448, 0.01287),
    (0.1497, 0.01571),
    (0.1554, 0.01899),
    (0.1603, 0.02292),
    (0.1868, 0.06353),
    (0.2136, 0.176),
    (0.2413, 0.4856),
    (0.2705, 1.329),
    (0.2763, 1.605),
    (0.2828, 1.959),
    (0.2893, 2.366),
    (0.3061, 3.774),
    (0.3253, 5.906),
    (0.3475, 9.019),
    (0.3734, 13.37),
    (0.3889, 16.31),
    (0.4061, 19.7),
    (0.471, 33.86),
    (0.5406, 49.86),
    (0.6129, 68.05),
    (0.6861, 93.04),
    (0.7253, 112.4),
    (0.7612, 135.8),
    (0.7955, 165.7),
    (0.8314, 200.2),
]

# Vishay BYV26 Fig. 4 (forward current vs forward voltage; the 25 °C curve), from the vector
# drawing (axes from the tick labels: 0-7 V by 1 mA-10 A, log): volts, mA
BYV = [
    (0.8397, 0.9619),
    (1.075, 11.15),
    (1.406, 79.47),
    (1.829, 344.9),
    (2.343, 903.2),
    (2.779, 1458.0),
    (3.331, 2391.0),
    (3.975, 3844.0),
    (4.687, 5934.0),
    (5.409, 8494.0),
    (5.763, 9832.0),
]
# Fig. 6 (BYV26E diode capacitance, 1 MHz), read the same way: reverse volts, pF
BYV_CAP = [(0.1008, 34.37), (0.2993, 30.35), (0.4961, 27.66), (0.9915, 23.71), (1.981, 19.76),
           (4.735, 15.12), (9.751, 11.85), (19.48, 9.31), (29.26, 8.111)]  # fmt: skip
# Vishay UF4001-UF4007 Fig. 4 (UF4005 thru UF4007, typical instantaneous forward
# characteristics, the TJ = 25 °C curve), from the vector drawing (axes mapped by hand from the
# frame and grid: x 0.2-1.8 V linear, y 10 mA-10 A log; plots.py misreads this sheet's labels):
# volts, mA. The curve is drawn as eight straight segments, so these are all its points.
UF = [
    (0.6055, 10.05),
    (0.663, 20.34),
    (0.7664, 50.13),
    (0.8642, 101.4),
    (0.9849, 199.5),
    (1.1861, 505.8),
    (1.3815, 995.2),
    (1.6114, 2013.0),
    (1.7954, 2988.0),
]
# Fig. 7 (typical junction capacitance, TJ = 25 °C, 1 MHz), read the same way: reverse volts, pF
UF_CAP = [(0.1028, 29.32), (0.3558, 25.41), (2.172, 19.44), (5.883, 14.93), (20.8, 10.07),
          (97.23, 6.01)]  # fmt: skip
VSUF = "Vishay UF4001-UF4007 data sheet, Revision 06-Apr-2020 (doc 88755)"
VS26 = "Vishay BYV26A-E data sheet, Rev. 1.8, 21-Feb-18 (doc 86040)"
XY = "Wuxi Xuyang Electronic 1N60P/1N60 data sheet, rev. b (Point Contact Germanium Diodes)"
VI42 = "Vishay BAT42/BAT43 data sheet, Rev. 2.2, 12-May-2025 (doc 85660)"
HELD = (
    "A point of the typical curve the fit was not given (every other point was held out); "
    "±50 mV, as for the "
    "1N4148's "
    "curve points"
)
_cj, _vj, _m = fm.fit_junction_cap([(v, c * 1e-12) for v, c in BYV_CAP])
_ucj, _uvj, _um = fm.fit_junction_cap([(v, c * 1e-12) for v, c in UF_CAP])
# trr 75 ns max (BYV26E) from IF = 0.5 A, reversed at 1 A, to 0.25 A: a stored charge's
# trr = TT * ln((IF + IR) / (IR - 0.25 A)) = TT * ln 2, so TT = 75 ns / ln 2
_TT = 75e-9 / 0.6931

FITTED = (
    "A point of the typical curve the fit was given (the curve has only six drawn points up "
    "to 1.5 A, so none was held out); ±50 mV, as for the 1N4148's curve points"
)

PARTS = [
    dict(
        id="1N60",
        desc="1N60 point-contact germanium diode: a very soft, low clipper (our fit to Wuxi "
        "Xuyang's sheet)",
        maker="Wuxi Xuyang Electronic",
        url="https://akizukidenshi.com/goodsaffix/1N60P_1N60_point_rev.b.pdf",
        sheet=XY,
        figure="Forward Characteristics (page 2), read from the PDF's vector drawing",
        pts=N60,
        is_max=50e-6,
        extra={"cjo": 1e-12, "eg": 0.67, "bv": 45.0, "ibv": 100e-6},
        extra_note="CJO is the sheet's 1 pF maximum at −1 V; EG 0.67 eV (germanium); BV 45 V, "
        "the peak reverse "
        "voltage",
        is_note="IS held at 50 µA, half the sheet's 100 µA reverse-current limit at 10 V (IS is "
        "the model's reverse "
        "current): "
        "left free it came "
        "out "
        "at "
        "118 "
        "µA, over the limit, "
        "while "
        "held "
        "at 50 µA the held-out "
        "points "
        "stay within 44 mV. "
        "The "
        "sheet's "
        "typical reverse curve "
        "reads "
        "about 5 µA at 10 "
        "V, "
        "so "
        "the "
        "model leaks more "
        "than "
        "a "
        "typical unit",
        note="The figure is linear and starts at 0.8 mA, so below that the fit follows the "
        "diode equation, not "
        "the "
        "sheet. "
        "A crude, soft curve "
        "(N "
        "4.3): "
        "a "
        "point-contact part, "
        "and "
        "the "
        "sheet's own drawing",
        checks=[
            (
                "vf",
                {"if": 4e-3},
                {
                    "max": 1.0,
                    "source": f"{XY}, Characteristics: forward current at least 4 mA at VF = 1 V",
                    "note": "The sheet gives a minimum current at 1 V; the same limit read as "
                    "VF at 4 mA",
                },
            ),
            (
                "ir",
                {"vr": 10.0},
                {
                    "max": 100e-6,
                    "source": f"{XY}, Characteristics: IR at VR = 10 V, 1N60 100 µA max",
                },
            ),
        ],
        ratings={"if_avg": 0.05, "vr_max": 20.0},
        rating_sources={
            "if_avg": f"{XY}, Absolute Maximum Ratings: average rectified output current 50 mA",
            "vr_max": f"{XY}, Absolute Maximum Ratings: reverse voltage dc 20 V",
        },
    ),
    dict(
        id="BAT42",
        desc="BAT42 small-signal Schottky (30 V): a low clipper, between germanium and silicon "
        "(our fit to Vishay's "
        "sheet)",
        maker="Vishay",
        url="https://wwwlegacy.vishay.com/docs/85660/bat42.pdf",
        sheet=VI42,
        figure="Fig. 2 - Typical Forward Characteristics, Tj = 25 °C, read from the PDF's "
        "vector drawing",
        pts=B42,
        is_max=0.5e-6,
        extra={"cjo": 7e-12, "bv": 30.0, "ibv": 100e-6},
        extra_note="CJO is the sheet's 7 pF typical at 1 V; BV 30 V at 100 µA, the sheet's "
        "breakdown test",
        is_note="IS held under the sheet's 0.5 µA reverse-current limit at 25 V (it fits at "
        "0.23 µA)",
        note="The fit takes every other point plus the curve's last (200 mA), so the sheet's "
        "200 mA limit holds. "
        "Held-out "
        "points are within "
        "22 "
        "mV "
        "up "
        "to "
        "20 mA and 63 mV at "
        "93 "
        "mA, "
        "where the sheet's "
        "curve "
        "bends "
        "more sharply than "
        "one "
        "diode "
        "does",
        checks=[
            (
                "vf",
                {"if": 10e-3},
                {
                    "max": 0.4,
                    "source": f"{VI42}, Electrical characteristics: VF at IF = 10 mA, BAT42",
                },
            ),
            (
                "vf",
                {"if": 50e-3},
                {
                    "max": 0.65,
                    "source": f"{VI42}, Electrical characteristics: VF at IF = 50 mA, BAT42",
                },
            ),
            (
                "vf",
                {"if": 0.2},
                {"max": 1.0, "source": f"{VI42}, Electrical characteristics: VF at IF = 200 mA"},
            ),
            (
                "ir",
                {"vr": 25.0},
                {
                    "max": 0.5e-6,
                    "source": f"{VI42}, Electrical characteristics: leakage current at VR = 25 V",
                },
            ),
        ],
        ratings={"if_avg": 0.2, "vr_max": 30.0},
        rating_sources={
            "if_avg": f"{VI42}: Forward continuous current 200 mA",
            "vr_max": f"{VI42}: Repetitive peak reverse voltage 30 V",
        },
    ),
    dict(
        id="BYV26",
        desc="BYV26E ultra-fast avalanche diode, 1000 V 1 A: a high-voltage boost's "
        "rectifier (our fit to Vishay's sheet)",
        maker="Vishay",
        url="https://www.vishay.com/docs/86040/byv26.pdf",
        retrieved="2026-12-02",
        sheet=VS26,
        figure="Fig. 4 - Forward Current vs. Forward Voltage (captioned 'Max. Reverse "
        "Current vs. Junction Temperature' on the sheet, a slip: its axes are IF and VF), "
        "the Tj = 25 °C curve, read from the PDF's vector drawing",
        pts=BYV,
        top=1.5,
        fit_all=True,
        is_max=5e-6,
        extra={"cjo": _cj, "vj": _vj, "m": _m, "tt": _TT, "bv": 1100.0, "ibv": 100e-6},
        extra_note=f"CJO {_cj * 1e12:.3g} pF, VJ {_vj:.3g} V and M {_m:.3g} fitted to Fig. 6 "
        "(BYV26E diode capacitance, 1 MHz, 0.1-30 V); TT 108 ns from the table's trr, 75 ns "
        "max for the BYV26E (IF 0.5 A, IR 1 A, to 0.25 A: trr = TT·ln 2), so a slow unit's; "
        "BV 1100 V at 100 µA, the BYV26E's minimum breakdown",
        is_note="IS held under the sheet's 5 µA reverse-current limit at VRRM",
        note="The BYV26E, the grade a-wai/boost_psu's parts list buys (BYV26E-TAP), for a "
        "300 V output. Fig. 4 runs to 10 A, ten times its 1 A rating: the fit stops at "
        "1.5 A (one diode with a series resistance can't follow it further: fitted to 10 A "
        "it missed by 0.26 V at 0.08 A). The curve is drawn as six straight segments up "
        "to there, so all six points were fitted. "
        "Within 50 mV from 1 mA to 1.5 A; past 2 A the card runs above the curve. A soft "
        "curve (N 4.8): 2.3 V at 0.9 A against the table's 2.5 V maximum at 1 A",
        checks=[
            (
                "vf",
                {"if": 1.0},
                {"max": 2.5, "source": f"{VS26}, Electrical characteristics: VF at IF = 1 A"},
            ),
            (
                "ir",
                {"vr": 1000.0},
                {
                    "max": 5e-6,
                    "source": f"{VS26}, Electrical characteristics: IR at VR = VRRM "
                    "(1000 V, BYV26E)",
                },
            ),
        ],
        package={
            "name": "SOD-57",
            "pins": {"K": 1, "A": 2},
            "source": f"{VS26}: SOD-57 (Package dimensions, page 3; Mechanical data: "
            "'color band denotes cathode end'); pins numbered by KiCad's convention, 1 "
            "cathode, 2 anode: the sheet doesn't number the leads (D-159)",
        },
        ratings={"if_avg": 1.0, "vr_max": 1000.0},
        rating_sources={
            "if_avg": f"{VS26}, Absolute maximum ratings: average forward current 1 A",
            "vr_max": f"{VS26}, Absolute maximum ratings: VRRM 1000 V (BYV26E)",
        },
    ),
    dict(
        id="UF4007",
        desc="UF4007 ultrafast rectifier, 1000 V 1 A: a high-voltage boost's rectifier "
        "(our fit to Vishay's sheet)",
        maker="Vishay",
        url="https://www.vishay.com/docs/88755/uf4001.pdf",
        retrieved="2026-12-03",
        sheet=VSUF,
        figure="Fig. 4 - Typical Instantaneous Forward Characteristics (UF4005 thru UF4007), "
        "the TJ = 25 °C curve, read from the PDF's vector drawing",
        pts=UF,
        top=1.0,
        is_max=5e-6,
        extra={"cjo": _ucj, "vj": _uvj, "m": _um, "tt": _TT},
        extra_note=f"CJO {_ucj * 1e12:.3g} pF, VJ {_uvj:.3g} V and M {_um:.3g} fitted to Fig. 7 "
        "(typical junction capacitance, 1 MHz, 0.1-100 V; the table's 17 pF typical at 4 V "
        "on it); TT 108 ns from the table's trr, 75 ns max for UF4005-UF4007 (IF 0.5 A, IR "
        "1 A, to 0.25 A: trr = TT·ln 2), so a slow unit's; no BV: the sheet gives no "
        "breakdown voltage (not an avalanche part), so the card has none and the 1000 V "
        "rating is held by the rules",
        is_note="IS held at 5 µA, half the sheet's 10 µA reverse-current limit at the rated "
        "1000 V (IS is the model's reverse current; left free it runs to the limit itself, "
        "10.0 µA, and fails the check by a hair); the sheet's typical reverse curve (Fig. 6) "
        "reads about 0.15 µA there, so the model leaks more than a typical unit",
        note="The rectifier Sushi Box FX's and Conspiracy to Commit Electronics' 555 boosts "
        "draw (D2). Fig. 4 runs to 3 A, three times its 1 A rating: the fit stops at "
        "the rating, 1 A (to 3 A, held-out points missed by up to 59 mV at 20 mA and 0.5 A). "
        "Every other point up to 1 A was fitted, the rest held out: all within 42 mV from "
        "10 mA to 1 A; past 1 A the card runs above the curve (+0.22 V at 2 A, +0.45 V "
        "at 3 A). A soft curve (N 3.2)",
        checks=[
            (
                "vf",
                {"if": 1.0},
                {
                    "max": 1.7,
                    "source": f"{VSUF}, Electrical characteristics: maximum instantaneous "
                    "forward voltage at 1.0 A, UF4005-UF4007",
                },
            ),
            (
                "ir",
                {"vr": 1000.0},
                {
                    "max": 10e-6,
                    "source": f"{VSUF}, Electrical characteristics: maximum DC reverse "
                    "current at rated DC blocking voltage (1000 V, UF4007), TA = 25 °C",
                },
            ),
        ],
        package={
            "name": "DO-41",
            "pins": {"K": 1, "A": 2},
            "source": f"{VSUF}: DO-41 (DO-204AL) (Package outline dimensions, page 4; "
            "Mechanical data: 'color band denotes cathode end'); pins numbered by KiCad's "
            "convention, 1 cathode, 2 anode: the sheet doesn't number the leads (D-159)",
        },
        ratings={"if_avg": 1.0, "vr_max": 1000.0},
        rating_sources={
            "if_avg": f"{VSUF}, Maximum ratings: maximum average forward rectified current 1.0 A",
            "vr_max": f"{VSUF}, Maximum ratings: VRRM 1000 V (UF4007)",
        },
    ),
]

WANTED = set(sys.argv[1:])
for d in PARTS:
    if WANTED and d["id"] not in WANTED:
        continue
    pts = [(v, ma / 1000) for v, ma in d["pts"] if ma / 1000 <= d.get("top", math.inf)]
    fitted = pts[0::2] + ([pts[-1]] if len(pts) % 2 == 0 else [])
    held = [p for p in pts if p not in fitted]
    if d.get("fit_all"):  # too few drawn points to hold half out: fit all, check against them
        fitted, held = pts, pts[1::2]
    f = fm.fit_diode(fitted, is_max=d["is_max"])
    card = fm.diode_card(d["id"], f, **d["extra"])
    folder = Path("library/models/diode")
    (folder / f"{d['id']}.lib").write_text(
        f"* {d['desc']}\n* Fitted by Solum Builder to {d['sheet']}, {d['figure']} (D-156)\n{card}"
    )
    pick = sorted({held[0], held[len(held) // 2], held[-1]})
    validation = [
        {"quantity": q, "conditions": c, "simulated": 0.0, "datasheet": ds}
        for q, c, ds in d["checks"]
    ]
    for v, i in pick:
        validation.append(
            {
                "quantity": "vf",
                "conditions": {"if": round(i, 8)},
                "simulated": 0.0,
                "datasheet": {
                    "source": f"{d['sheet']}, {d['figure']}",
                    "typ": round(v, 4),
                    "tol": 0.05,
                    "note": FITTED if d.get("fit_all") else HELD,
                },
            }
        )
    rec = {
        "id": d["id"],
        "type": "diode",
        "description": d["desc"],
        "spice_name": d["id"],
        "kind": "model",
        "pins": [],
        "card": f"{d['id']}.lib",
        "manufacturer": d["maker"],
        "source": {
            "url": d["url"],
            "retrieved": d.get("retrieved", "2026-10-29"),
            "licence": "Our own fit to the maker's datasheet curve (D-156): the values are "
            "Solum Builder's",
            "original": "Solum Builder fit",
        },
        **({"datasheet": d["url"]} if "retrieved" in d else {}),
        "fixes": [],
        "ratings": d["ratings"],
        "rating_sources": d["rating_sources"],
        **({"package": d["package"]} if "package" in d else {}),
        "fit": {
            "sheet": d["sheet"],
            "figure": d["figure"],
            "points": [list(p) for p in fitted],
            "method": "IS, N and RS by least squares on V = N·Vt·ln(I/IS) + RS·I "
            "(scripts/fit_models.py "
            "fit_diode, Vt at "
            "27 "
            "°C) "
            "over "
            + ("every curve point to the stop" if d.get("fit_all") else "every other curve point")
            + "; "
            + d["is_note"]
            + "; "
            + d["extra_note"],
            "note": d["note"],
        },
        "validation": validation,
    }
    (folder / f"{d['id']}.json").write_text(json.dumps(rec, indent=2, ensure_ascii=False) + "\n")
    print(d["id"], card.strip())
