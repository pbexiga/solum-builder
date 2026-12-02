"""Fit 1N60, BAT42 (D-156) and BYV26 (D-443) and write their .lib and .json: the IDs named
on the command line, or all. Measure afterwards with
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
