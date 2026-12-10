"""BC109C and AC127, estimated (D-495, as the OC81D in D-186): neither has a sheet with curves,
so an existing fit's shape is set to the part's own table figures.

BC109C: our BC549C (onsemi's curves) with BF, ISE and IS set to Philips' typicals (hFE 270 at
10 uA and 520 at 2 mA, VBE 620 mV at 2 mA, VCE = 5 V), then BR, ISC, NC and RC to its VCE(sat)
typicals (90 and 200 mV at IC/IB = 20), CJC and CJE to Cc 2.5 pF at 10 V and Ce 9 pF at 0.5 V.
AC127: our AC128 (Valvo's curves) as an NPN, with BF (ISE with it: the shape at low current
kept), IKF and NKF set to Siemens' static table (B 120, 115, 90, 75 at 20, 50, 200, 300 mA,
UCB = 0) and IS to its UBE 0.12 V at 2 mA, UCB = 5 V; CJC to Cb'c 70 pF at 5 V; TF from fT
2.5 MHz at 10 mA, UCE 2 V.

From the repo root: make run CMD="python .claude/skills/fit-model/worked/estimates/estimate.py"
then add_model.py with tools/remeasure.py BC109C AC127 fills the validation."""

import dataclasses
import importlib.util
import json
import math
import re
from pathlib import Path

_s = importlib.util.spec_from_file_location("fm", "scripts/fit_models.py")
fm = importlib.util.module_from_spec(_s)
_s.loader.exec_module(fm)

BJT = Path("library/models/bjt")
PH = "Philips BC107; BC108; BC109 product specification (1997 Sep 03)"
PH_URL = "https://web.iitd.ac.in/~shouri/ell304/labs/datasheets/bc107.pdf"
SI = "Siemens AC 127 data sheet (one page, npn-Transistor)"
SI_URL = "https://alltransistors.com/adv/pdfview.php?doc=ac127.pdf&dire=_siemens"
ICEO = {
    "quantity": "iceo",
    "conditions": {"vcc": 9.0, "rc": 2400.0},
    "simulated": 0.0,
    "note": "Leakage on the Geofex tester (D-130): base open, collector through 2.4 kΩ to 9 V. "
    "The model's own; a measured leakage replaces it.",
}
TESTER = {
    "quantity": "tester_hfe",
    "conditions": {"vcc": 9.0, "rc": 2400.0, "rb": 2200000.0},
    "simulated": 0.0,
    "note": "Gain on the Geofex tester (D-130, D-153): 9 V, collector through 2.4 kΩ, 2.2 MΩ "
    "from base to supply; collector current less the leakage, over the base current. Where a "
    "measured transistor's form starts.",
}


def card(path: Path) -> tuple[fm.GummelPoon, dict[str, float]]:
    """A library card as a GummelPoon, and its parameters the class doesn't hold (EG)."""
    body = re.search(r"\((.*)\)", path.read_text().split(".model")[1]).group(1)
    p = {k: float(v) for k, v in (kv.split("=") for kv in body.split())}
    names = {f.name for f in dataclasses.fields(fm.GummelPoon)}
    kw = {("is_" if k == "is" else k): v for k, v in p.items()}
    held = {k: v for k, v in kw.items() if k in names}
    held.setdefault("vaf", math.inf)
    return fm.GummelPoon(**held), {k: v for k, v in kw.items() if k not in names}


def row(q: str, cond: dict, src: str, **ds: float) -> dict:
    return {"quantity": q, "conditions": cond, "simulated": 0.0, "datasheet": {**ds, "source": src}}


def cap_at(c: float, volts: float, vj: float, m: float) -> float:
    """CJ0 that gives `c` at `volts` reverse, with the grading kept."""
    return c * (1 + volts / vj) ** m


def bc109c() -> tuple[str, dict]:
    bc, _ = card(BJT / "BC549C.lib")
    hfe = [(1e-5, 270.0), (2e-3, 520.0)]

    def made(x: list[float]) -> fm.GummelPoon:
        return dataclasses.replace(bc, bf=10 ** x[0], ise=10 ** x[1], is_=10 ** x[2])

    def res(x: list[float]) -> list[float]:
        f = made(x)
        r = [math.log(f.forward(i, 5.0)[1] / h) / 0.01 for i, h in hfe]
        return [*r, (f.forward(2e-3, 5.0)[0] - 0.620) / 2e-3]

    x0 = [math.log10(bc.bf), math.log10(bc.ise), math.log10(bc.is_)]
    f = made(fm.least_squares(res, x0, [1.0, -20.0, -18.0], [4.0, -8.0, -9.0]))
    f = fm.fit_bjt_saturation(f, [(0.01, 0.09), (0.1, 0.2)], 20.0, hfe, 5.0)
    f = dataclasses.replace(
        f, cjc=cap_at(2.5e-12, 10.0, f.vjc, f.mjc), cje=cap_at(9e-12, 0.5, f.vje, f.mje)
    )
    t = lambda what: f"{PH}, page 4 Characteristics: {what}"  # noqa: E731
    v = [
        row(
            "hfe",
            {"ic": 1e-5, "vce": 5.0},
            t("hFE BC108C; BC109C at IC = 10 µA, VCE = 5 V"),
            min=100.0,
            typ=270.0,
            tol=13.5,
        ),
        row(
            "hfe",
            {"ic": 2e-3, "vce": 5.0},
            t("hFE BC108C; BC109C at IC = 2 mA, VCE = 5 V"),
            min=420.0,
            typ=520.0,
            max=800.0,
            tol=26.0,
        ),
        row(
            "vbe",
            {"ic": 2e-3, "vce": 5.0},
            t("VBE at IC = 2 mA, VCE = 5 V"),
            min=0.55,
            typ=0.62,
            max=0.70,
            tol=0.01,
        ),
        row("vbe", {"ic": 1e-2, "vce": 5.0}, t("VBE at IC = 10 mA, VCE = 5 V"), max=0.77),
        row(
            "vce_sat",
            {"ic": 1e-2, "ib": 5e-4},
            t("VCEsat at IC = 10 mA, IB = 0.5 mA"),
            typ=0.09,
            max=0.25,
            tol=0.005,
        ),
        row(
            "vce_sat",
            {"ic": 0.1, "ib": 5e-3},
            t("VCEsat at IC = 100 mA, IB = 5 mA"),
            typ=0.2,
            max=0.6,
            tol=0.014,
        ),
        row("icbo", {"vcb": 20.0}, t("ICBO at VCB = 20 V"), max=15e-9),
        TESTER,
    ]
    for ic, ib, typ in ((1e-2, 5e-4, 0.70), (0.1, 5e-3, 0.90)):
        v.append(
            {
                "quantity": "vbe_sat",
                "conditions": {"ic": ic, "ib": ib},
                "simulated": 0.0,
                "note": t(f"VBEsat {typ * 1e3:.0f} mV typical at IC = {ic * 1e3:g} mA, ")
                + f"IB = {ib * 1e3:g} mA; compared, not fitted (no limit on the sheet)",
            }
        )
    rec = {
        "id": "BC109C",
        "description": "BC109C low-noise NPN, gain group C (hFE 420-800 at 2 mA; VCEO 20 "
        "V, TO-18), "
        "estimated: our BC549C at Philips' BC109C figures",
        "manufacturer": "Philips",
        "url": PH_URL,
        "sheet": f"no BC109C curve sheet: our BC549C fit (onsemi's curves) set to {PH}'s "
        "typical figures",
        "figure": f"{PH}, page 4 Characteristics: hFE, VBE, VCEsat, Cc and Ce typicals "
        "(BC108C; BC109C)",
        "method": ".claude/skills/fit-model/worked/estimates/estimate.py: the BC549C card "
        "with BF, ISE "
        "and IS by least squares on hFE 270 at 10 µA, 520 at 2 mA and VBE 620 mV at 2 mA (VCE = "
        "5 V); BR, ISC, NC and RC on VCEsat 90 and 200 mV at IC/IB = 20, those hFE held "
        "(scripts/fit_models.py fit_bjt_saturation); CJC set to Cc 2.5 pF at 10 V, CJE to Ce 9 pF "
        "at 0.5 V, the BC549C's grading kept; NF, NE, IKF and TF kept (the sheet gives fT only as "
        "at least 100 MHz)",
        "note": "Estimated, not fitted: no BC109C sheet with curves was found (Philips' and "
        "Central's give tables only), so this is our BC549C's shape set to Philips' typical "
        "figures. Nexperia's BC847 group C curves were not used: their table differs (hFE 420 "
        "against 270 at 10 µA). Give a measured hFE (D-130).",
        "differs": "Not fitted: no BC109C sheet with curves was found, so it is our BC549C set to "
        "Philips' typical figures (gain 270 at 10 µA and 520 at 2 mA, where units run 420 to 800; "
        "VBE 620 mV); between and beyond those points the shape is the BC549C's.",
        "ratings": {"vceo": 20.0, "ic": 0.1},
        "rating_sources": {
            "vceo": f"{PH}, page 3 Limiting values: VCEO 20 V (BC108; BC109)",
            "ic": f"{PH}, page 3 Limiting values: IC 100 mA (DC)",
        },
        "package": {
            "name": "TO-18 (EBC)",
            "pins": {"E": 1, "B": 2, "C": 3},
            "source": f"{PH}, page 2 Pinning: 1 emitter, 2 base, 3 collector (connected to "
            "the case)",
        },
        "validation": v,
    }
    return fm.bjt_card("BC109C", f, "NPN"), rec


def ac127() -> tuple[str, dict]:
    ac, extra = card(BJT / "AC128.lib")
    hfe = [(0.02, 120.0), (0.05, 115.0), (0.2, 90.0), (0.3, 75.0)]

    def made(x: list[float]) -> fm.GummelPoon:
        k = 10 ** x[0]
        return dataclasses.replace(
            ac, bf=ac.bf * k, ise=ac.ise / k, ikf=10 ** x[1], nkf=x[2], is_=10 ** x[3]
        )

    def res(x: list[float]) -> list[float]:
        f = made(x)
        r = [math.log(f.forward(i, None)[1] / h) / 0.01 for i, h in hfe]
        return [*r, (f.forward(2e-3, 5.0)[0] - 0.12) / 2e-3]

    x0 = [0.1, -0.5, 0.9, math.log10(ac.is_)]
    f = made(fm.least_squares(res, x0, [-1.0, -3.0, 0.3, -7.0], [1.0, 1.0, 1.0, -3.0]))
    f = dataclasses.replace(f, cjc=cap_at(70e-12, 5.0, f.vjc, f.mjc))
    f = dataclasses.replace(f, tf=fm.bjt_tf(f, 2.5e6, 0.01, 2.0 - f.forward(0.01, 2.0)[0]))
    t = lambda what: f"{SI}: {what}"  # noqa: E731
    st = "Statische Kenndaten (25 °C)"
    v = [
        row(
            "hfe",
            {"ic": 0.02, "vcb": 0.0},
            t(f"{st}, B = IC/IB 120 at IC = 20 mA, UCBO = 0"),
            typ=120.0,
            tol=6.0,
        ),
        row(
            "hfe",
            {"ic": 0.05, "vcb": 0.0},
            t(f"{st}, B 115 (65 … 200) at IC = 50 mA, UCBO = 0"),
            min=65.0,
            typ=115.0,
            max=200.0,
            tol=5.75,
        ),
        row(
            "hfe",
            {"ic": 0.2, "vcb": 0.0},
            t(f"{st}, B 90 at IC = 200 mA, UCBO = 0"),
            typ=90.0,
            tol=4.5,
        ),
        row(
            "hfe",
            {"ic": 0.3, "vcb": 0.0},
            t(f"{st}, B 75 at IC = 300 mA, UCBO = 0"),
            typ=75.0,
            tol=3.75,
        ),
        row(
            "vbe",
            {"ic": 2e-3, "vcb": 5.0},
            t(f"{st}, UBE 0.12 V at IC = 2 mA, UCBO = 5 V"),
            typ=0.12,
            tol=0.01,
        ),
        row(
            "vbe",
            {"ic": 0.2, "vcb": 0.0},
            t(f"{st}, UBE < 0.6 V at IC = 200 mA, UCBO = 0"),
            max=0.6,
        ),
        row(
            "vbe",
            {"ic": 0.3, "vcb": 0.0},
            t(f"{st}, UBE < 0.8 V at IC = 300 mA, UCBO = 0"),
            max=0.8,
        ),
        row(
            "vce_sat",
            {"ic": 0.2, "ib": 2.22e-3},
            t(f"{st}, UCE sat < 0.45 V at IC = 200 mA, IB = 2.22 mA"),
            max=0.45,
        ),
        row(
            "vce_sat",
            {"ic": 0.3, "ib": 4e-3},
            t(f"{st}, UCE sat < 0.5 V at IC = 300 mA, IB = 4 mA"),
            max=0.5,
        ),
        row("icbo", {"vcb": 0.5}, t("Restströme, ICBO ≤ 10 µA at UCBO = 0.5 V, 25 °C"), max=10e-6),
        row("icbo", {"vcb": 10.0}, t("Restströme, ICBO ≤ 14 µA at UCBO = 10 V, 25 °C"), max=14e-6),
        row(
            "icbo", {"vcb": 32.0}, t("Restströme, ICBO ≤ 500 µA at UCBO = 32 V, 25 °C"), max=500e-6
        ),
        ICEO,
        TESTER,
    ]
    rec = {
        "id": "AC127",
        "description": "AC127 germanium NPN (B 65-200 at 50 mA; the AC128's complement), "
        "estimated: "
        "our AC128 as an NPN at Siemens' AC127 figures",
        "manufacturer": "Siemens",
        "url": SI_URL,
        "sheet": "no AC127 curve sheet: our AC128 fit (Valvo's curves, D-170) as an NPN, "
        f"set to {SI}'s static table",
        "figure": f"{SI}: Statische Kenndaten (B at 20, 50, 200 and 300 mA, UCBO = 0; UBE "
        "at 2 mA), "
        "Dynamische Kenndaten (fT 2.5 MHz at 10 mA, 2 V), Cb'c 70 pF at 5 V",
        "method": ".claude/skills/fit-model/worked/estimates/estimate.py: the AC128 card as an NPN "
        "with BF times k and ISE over k (the low-current shape kept), IKF and NKF by least squares "
        "on B 120, 115, 90 and 75 at 20, 50, 200 and 300 mA (UCB = 0) and IS on UBE 0.12 V at 2 mA "
        "(UCB = 5 V); CJC set to Cb'c 70 pF at 5 V; TF from fT 2.5 MHz at 10 mA "
        "(scripts/fit_models.py bjt_tf); NF, NE, BR, VAF, RB and EG kept",
        "note": "Estimated, not fitted: Siemens' sheet gives the gain from 20 mA up only and no "
        "curves of it, so below 20 mA this is the AC128's shape (Valvo measured it the same "
        "way, at UCB = 0). Germanium units vary widely: give a measured hFE and leakage (D-130).",
        "differs": "Not fitted: Siemens' sheet gives the gain only from 20 mA up, so it is "
        "our AC128 "
        "turned NPN and set to Siemens' figures (about 115 at 50 mA, where units run 65 to 200); "
        "below 20 mA, where a fuzz runs (about 100 at 1 mA), the shape is the AC128's; germanium "
        "units vary widely: enter your own unit's measured gain and leakage.",
        "ratings": {"vceo": 12.0, "ic": 0.3},
        "rating_sources": {
            "vceo": f"{SI}: UCER against RBE, 12 V with the base open (high RBE); UCER 32 V only "
            "with RBE ≤ 50 Ω",
            "ic": f"{SI}: Grenzdaten, IC 300 mA",
        },
        "package": {
            "name": "TO-1 (EBC)",
            "pins": {"E": 1, "B": 2, "C": 3},
            "source": f"{SI}: outline, E B C in a line (Normgehäuse TO-1)",
        },
        "validation": v,
        "extra": extra,
    }
    return fm.bjt_card("AC127", f, "NPN", **extra), rec


def write(card_text: str, d: dict, note: str) -> None:
    d.pop("extra", None)
    (BJT / f"{d['id']}.lib").write_text(f"* {d['description']}\n* {note}\n{card_text}")
    rec = {
        "id": d["id"],
        "type": "bjt",
        "description": d["description"],
        "spice_name": d["id"],
        "kind": "model",
        "pins": [],
        "card": f"{d['id']}.lib",
        "manufacturer": d["manufacturer"],
        "source": {
            "url": d["url"],
            "retrieved": "2026-12-10",
            "licence": "Our own estimate (D-186, D-495): the values are Solum Builder's",
            "original": "Solum Builder estimate",
        },
        "datasheet": d["url"],
        "fixes": [],
        "ratings": d["ratings"],
        "rating_sources": d["rating_sources"],
        "package": d["package"],
        "fit": {
            "sheet": d["sheet"],
            "figure": d["figure"],
            "points": [],
            "method": d["method"],
            "note": d["note"],
            "differs": d["differs"],
        },
        "validation": d["validation"],
    }
    (BJT / f"{d['id']}.json").write_text(json.dumps(rec, indent=2, ensure_ascii=False) + "\n")
    print(card_text.strip())


if __name__ == "__main__":
    c, d = bc109c()
    write(c, d, "Estimated by Solum Builder (D-495): our BC549C at Philips' BC109C typical figures")
    c, d = ac127()
    write(c, d, "Estimated by Solum Builder (D-495): our AC128 as an NPN at Siemens' AC127 figures")
