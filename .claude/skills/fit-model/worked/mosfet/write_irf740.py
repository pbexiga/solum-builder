"""Write library/models/mosfet/IRF740.{json,lib} from fit_vdmos.py and fit_ac.py's card
(D-443). Run from the repo root: python .claude/skills/fit-model/worked/mosfet/write_irf740.py
then measure: add_model.py remeasure.py IRF740."""

import json
import os
import sys
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import spec_irf740 as s  # noqa: E402

OUT = Path("library/models/mosfet")
CARD = {"vto": 4.2612, "kp": 10.63, "ksubthres": 0.32888, "mtriode": 0.89385,
        "lambda": 0.0028292, "rs": 0.030822, "rd": 0.32065, "cgs": 1.1467e-09,
        "cgdmax": 2.238e-09, "cgdmin": 1e-14, "a": 0.51919, "cjo": 1.3166e-09, "m": 0.82736,
        "vj": 2.4272, "is": 2.1022e-09, "n": 1.3927, "rb": 0.010388}  # fmt: skip
SHEET = "Vishay IRF740 data sheet, S21-0853-Rev. D (16-Aug-2021, document 91054)"
URL = "https://www.vishay.com/docs/91054/irf740.pdf"
DESC = "IRF740 N-channel power MOSFET, 400 V 10 A (TO-220; a high-voltage boost's switch), our model from Vishay's sheet"
T = lambda what: f"{SHEET}, Specifications: {what}"  # noqa: E731


def lib() -> str:
    items = [f"{k}={v:.5g}" for k, v in CARD.items()]
    lines, line = [], ".model IRF740 VDMOS("
    for it in items:
        if len(line) + len(it) > 90:
            lines.append(line.rstrip())
            line = "+ "
        line += it + " "
    lines.append(line.rstrip() + ")")
    return f"* {DESC}\n* Built by Solum Builder from {SHEET} (D-443)\n" + "\n".join(lines) + "\n"


record = {
    "id": "IRF740",
    "type": "mosfet",
    "description": DESC,
    "spice_name": "IRF740",
    "kind": "model",
    "pins": [],
    "card": "IRF740.lib",
    "manufacturer": "Vishay",
    "source": {
        "url": URL,
        "retrieved": "2026-12-02",
        "licence": "Our own model built from the maker's data sheet (D-159, D-161): the "
        "values are Solum Builder's",
        "original": "Solum Builder fit",
    },
    "datasheet": URL,
    "fixes": [],
    "ratings": {"vds_max": 400.0, "id_max": 10.0},
    "rating_sources": {
        "vds_max": f"{SHEET}, Absolute Maximum Ratings: drain-source voltage VDS 400 V",
        "id_max": f"{SHEET}, Absolute Maximum Ratings: continuous drain current 10 A at "
        "VGS 10 V, TC = 25 °C (6.3 A at 100 °C)",
    },
    "package": {
        "name": "TO-220AB (GDS)",
        "pins": {"G": 1, "D": 2, "S": 3},
        "source": f"{SHEET}, page 1: TO-220AB drawing, G D S left to right, the tab the drain",
    },
    "fit": {
        "sheet": SHEET,
        "figure": "Fig. 3 Typical Transfer Characteristics (25 °C, VDS = 50 V); Fig. 1 Typical "
        "Output Characteristics (TC = 25 °C: VGS 4.5, 5.0 and the 5.5 V curve's flat part); "
        "Fig. 5 Typical Capacitance vs. Drain-to-Source Voltage; Fig. 7 Typical "
        "Source-Drain Diode Forward Voltage (25 °C)",
        "points": [list(p) for p in s.SPEC["transfer"]["points"]],
        "method": "ngspice VDMOS fitted through ngspice itself with the project's "
        "Levenberg-Marquardt (scripts/fit_models.py): VTO, KP, KSUBTHRES, MTRIODE, LAMBDA, "
        "RS, RD to Fig. 1 (half weight), Fig. 3 and the middle of the table's VGS(th) range, "
        "3.0 V at 250 µA (the sheet gives 2.0-4.0 V and no typical, D-161); then, with those "
        "held, CGS, CGDMAX, CGDMIN, A, CJO, M, VJ to Fig. 5 (Ciss, Coss, Crss at VGS 0, "
        "1 MHz) and IS, N, RB to Fig. 7. Scripts and data: "
        ".claude/skills/fit-model/worked/mosfet/ (spec_irf740.py, fit_vdmos.py, fit_ac.py, "
        "write_irf740.py); points read off the sheet's vector drawing",
        "note": "Output and transfer curves within 8 %, the body diode within 8 %. Fig. 1's "
        "curves above 5.5 V are drawn thick and overlapping, so they weren't read. Ciss "
        "within 4 % and Coss within 15 % of Fig. 5; Crss falls steeply near 20 V on the "
        "sheet, which VDMOS's gate-drain capacitance can't follow (the card's runs 28 % low "
        "at 10 V and 51 % high at 25 V). The table's typicals at 25 V (Ciss 1400, Coss 330, "
        "Crss 120 pF) are higher than Fig. 5 reads there (1164, 212, 44 pF); the figure was "
        "fitted, as it is the curve the card must follow, and the card gives 1214, 244 and "
        "67 pF. In V6's boost block the averaged chip never switches it (D-443).",
        "curves": {
            **{
                f"output_vgs_{str(k).replace('.', '_')}": [list(p) for p in v]
                for k, v in s.SPEC["output"]["curves"].items()
            },
            **{
                name: [[r[0], r[k] * 1e-12] for r in s.SPEC["caps"]]
                for k, name in ((1, "ciss"), (2, "coss"), (3, "crss"))
            },
            "body_diode": [list(p) for p in s.SPEC["body"]],
        },
    },
    "validation": [
        {
            "quantity": "vgs_th",
            "conditions": {"id": 250e-6},
            "simulated": 0.0,
            "datasheet": {
                "min": 2.0,
                "max": 4.0,
                "source": T("gate-source threshold voltage VGS(th) at VDS = VGS, ID = 250 µA"),
            },
        },
        {
            "quantity": "vds_on",
            "conditions": {"vgs": 10.0, "id": 6.0},
            "simulated": 0.0,
            "datasheet": {
                "max": 3.3,
                "source": T(
                    "drain-source on-state resistance RDS(on) 0.55 Ω max at "
                    "VGS = 10 V, ID = 6.0 A, so VDS(on) 3.3 V max"
                ),
            },
        },
        {
            "quantity": "id_off",
            "conditions": {"vgs": 0.0, "vds": 400.0},
            "simulated": 0.0,
            "datasheet": {
                "max": 25e-6,
                "source": T(
                    "zero gate voltage drain current IDSS 25 µA max at VDS = 400 V, VGS = 0 V"
                ),
            },
        },
    ],  # fmt: skip
}

(OUT / "IRF740.lib").write_text(lib())
(OUT / "IRF740.json").write_text(json.dumps(record, indent=1, ensure_ascii=False) + "\n")
print(lib())
