"""V0: fit Koren + grid diode and Dempwolf-Holters-Zolzer (DHZ) to the 12AX7.

Data: JJ ECC83S sheet, plate characteristics (vector, read exactly; Ug 0 .. -4 V, Ua to 375 V);
Blencowe, Triodes at Low Voltages, Fig. 2 (ECC83 anode curves, Va 0-10 V, Vgk 0 .. -0.5 V,
average of ten samples) and Fig. 3 (ECC83 grid current at Va = 12 V), read by pixel.
Run in the dev image from the repo top: python scratch/v0/fit.py
"""

import ast
import json
import math
import sys

import numpy as np

sys.path.insert(0, ".")
from scripts.fit_models import least_squares  # noqa: E402

VT = 0.02585

# --- data -------------------------------------------------------------------------------------
SEG_UG = {}
for ug, segs in [
    (0.0, range(256, 261)),
    (-0.5, range(261, 266)),
    (-1.0, range(266, 272)),
    (-1.5, range(272, 277)),
    (-2.0, range(277, 282)),
    (-2.5, range(282, 286)),
    (-3.0, range(286, 290)),
    (-3.5, (291, 292, 293)),
    (-4.0, (295, 296)),
]:
    for s in segs:
        SEG_UG[s] = ug
jj = {}
for line in open("scratch/v0/jj_segments.txt"):
    k, pts = line.split(" ", 1)
    ug = SEG_UG[int(k)]
    jj.setdefault(ug, set()).update(ast.literal_eval(pts))
JJ = []  # (va, vgk, ia[A])
for ug, pts in sorted(jj.items()):
    pts = sorted(p for p in pts if p[1] > 0.02)  # leave out the foot on the axis
    step = max(1, len(pts) // 14)
    for va, ia in pts[::step] + [pts[-1]]:
        JJ.append((va, ug, ia * 1e-3))
JJ = np.array(sorted(set(JJ)))

raw = json.load(open("scratch/v0/blencowe_raw.json"))
BL = []
for k, pts in raw["ECC83_plate"].items():
    vgk = -0.1 * int(k)
    pts = [p for p in pts if p[0] >= 0.75]
    step = max(1, len(pts) // 12)
    for va, ia in pts[::step]:
        BL.append((va, vgk, ia * 1e-6))
BL = np.array(BL)
g = sorted(p for p in raw["ECC83_grid"] if p[1] <= 140)
mono, last = [], -1.0
for vg, ig in g:  # rows go up the plot: keep the monotone ones (a label breaks a few)
    if vg > last:
        mono.append((vg, ig))
        last = vg
step = max(1, len(mono) // 20)
GR = np.array([(vg, ig * 1e-6) for vg, ig in mono[::step]])

# --- models -----------------------------------------------------------------------------------
sp = lambda x: np.logaddexp(0.0, x)  # noqa: E731 softplus


def koren_ia(p, va, vgk):
    mu, ex, kg1, kp, kvb = p[:5]
    e1 = va / kp * sp(kp * (1 / mu + vgk / np.sqrt(kvb + va * va)))
    return 2 * np.maximum(e1, 0) ** ex / kg1


def diode_rs(vgk, is_, n, rs):
    """Current of a diode with series resistance, vectorised bisection on the diode voltage."""
    vgk = np.asarray(vgk, dtype=float)
    lo, hi = np.full_like(vgk, -5.0), np.maximum(vgk, -5.0) + 1e-12
    for _ in range(80):
        mid = (lo + hi) / 2
        f = mid + rs * is_ * np.expm1(np.minimum(mid / (n * VT), 200)) - vgk
        lo, hi = np.where(f < 0, mid, lo), np.where(f < 0, hi, mid)
    vd = (lo + hi) / 2
    return is_ * np.expm1(np.minimum(vd / (n * VT), 200))


def koren_ig(p, vgk):
    return diode_rs(vgk, 10 ** p[5], p[6], p[7])


def dhz_ik(p, va, vgk):
    G, mu, gam, C = p[:4]
    return G * (sp(C * (va / mu + vgk)) / C) ** gam


def dhz_ig(p, vgk):
    Gg, xi, Cg, ig0 = p[4:8]
    return Gg * (sp(Cg * vgk) / Cg) ** xi + ig0


MODELS = {
    "koren": dict(
        ia=koren_ia,
        ig=koren_ig,
        x0=[100, 1.4, 1060, 600, 300, -8, 1.5, 2000],
        lo=[60, 1.0, 100, 10, 0, -14, 1.0, 10],
        hi=[140, 2.0, 5000, 2000, 5000, -4, 6.0, 20000],
        names=["mu", "ex", "kg1", "kp", "kvb", "log10 Is", "n", "Rs"],
    ),
    "dhz": dict(
        ia=lambda p, va, vgk: dhz_ik(p, va, vgk) - dhz_ig(p, vgk),
        ig=dhz_ig,
        x0=[2.2e-3, 100, 1.3, 3.4, 6e-4, 1.3, 10, 1e-10],
        lo=[1e-4, 60, 1.0, 0.3, 1e-6, 1.0, 1, 0],  # Ig0 held near 0: a floor through a grid leak shifts the bias
        hi=[1e-1, 140, 2.0, 30, 1e-1, 3.0, 50, 1e-9],
        names=["G", "mu", "gamma", "C", "Gg", "xi", "Cg", "Ig0"],
    ),
}


def residuals(m, p):
    r = []
    w_bl, w_jj, w_gr = 1 / math.sqrt(len(BL)), 1 / math.sqrt(len(JJ)), 1 / math.sqrt(len(GR))
    r += list(w_bl * (m["ia"](p, BL[:, 0], BL[:, 1]) - BL[:, 2]) / (BL[:, 2] + 3e-6))
    r += list(w_jj * (m["ia"](p, JJ[:, 0], JJ[:, 1]) - JJ[:, 2]) / (JJ[:, 2] + 30e-6))
    r += list(w_gr * (m["ig"](p, GR[:, 0]) - GR[:, 1]) / (GR[:, 1] + 2e-6))
    return r


def rel(model, data, floor):
    e = (model - data) / (data + floor)
    return f"rms {100 * np.sqrt(np.mean(e * e)):5.1f} %  worst {100 * np.max(np.abs(e)):5.1f} %"


def small_signal(m, p, va, vgk):
    h = 1e-3
    ia = m["ia"](p, va, vgk)
    gm = (m["ia"](p, va, vgk + h) - m["ia"](p, va, vgk - h)) / (2 * h)
    ra = 2 * h / (m["ia"](p, va + h, vgk) - m["ia"](p, va - h, vgk))
    return float(ia), float(gm), float(ra), float(gm * ra)


def self_bias(m, p, ub, ra_, rk):
    """Ia of a cathode-biased stage (grid at 0 V through its leak; grid current neglected)."""
    lo, hi = 0.0, ub / (ra_ + rk)
    for _ in range(100):
        ia = (lo + hi) / 2
        f = m["ia"](p, ub - ia * (ra_ + rk), -ia * rk) - ia
        lo, hi = (ia, hi) if f > 0 else (lo, ia)
    return ia


JJ_TABLE = [  # JJ ECC83S, Operating Characteristics, resistance-coupled amplifier, cathode bias
    (250, 47e3, 1.2e3, 1.18e-3),
    (400, 47e3, 0.68e3, 2.45e-3),
    (250, 100e3, 1.5e3, 0.86e-3),
    (400, 100e3, 0.82e3, 1.72e-3),
    (250, 220e3, 2.7e3, 0.48e-3),
    (400, 220e3, 1.2e3, 1.02e-3),
]

out = {}
for name, m in MODELS.items():
    p = least_squares(lambda x, m=m: residuals(m, x), m["x0"], m["lo"], m["hi"], steps=600)
    p = np.array(p)
    out[name] = p.tolist()
    print(f"\n=== {name}: " + ", ".join(f"{n}={v:.5g}" for n, v in zip(m["names"], p)))
    print(
        " Blencowe 0.75-8.3 V plate:", rel(m["ia"](p, BL[:, 0], BL[:, 1]), BL[:, 2], 3e-6)
    )
    for vgk in sorted(set(BL[:, 1]), reverse=True):
        s = BL[:, 1] == vgk
        print(f"   Vgk {vgk:+.1f}:", rel(m["ia"](p, BL[s, 0], BL[s, 1]), BL[s, 2], 3e-6))
    print(" JJ 7-375 V plate:        ", rel(m["ia"](p, JJ[:, 0], JJ[:, 1]), JJ[:, 2], 30e-6))
    for ug in sorted(set(JJ[:, 1]), reverse=True):
        s = JJ[:, 1] == ug
        print(f"   Ug {ug:+.1f}:", rel(m["ia"](p, JJ[s, 0], JJ[s, 1]), JJ[s, 2], 30e-6))
    print(" grid current (Va 12 V):  ", rel(m["ig"](p, GR[:, 0]), GR[:, 1], 2e-6))
    for va, vgk, ref in [(250, -2, "JJ/GE 1.2 mA 1.6 mA/V 62.5k mu100"), (100, -1, "GE 0.5 mA 1.25 mA/V 80k mu100")]:
        ia, gm, ra, mu = small_signal(m, p, va, vgk)
        print(f" {va} V {vgk} V: Ia {ia*1e3:.3f} mA gm {gm*1e3:.3f} mA/V ra {ra/1e3:.1f}k mu {mu:.1f}   [{ref}]")
    errs = []
    for ub, ra_, rk, ia_ref in JJ_TABLE:
        ia = self_bias(m, p, ub, ra_, rk)
        errs.append(f"{ub}/{ra_/1e3:.0f}k/{rk/1e3:g}k {ia*1e3:.2f} ({ia_ref*1e3:.2f})")
    print(" JJ RC table Ia mA (sheet):", "; ".join(errs))
    for va, vgk in [(0, 0), (0, -0.2), (1, 0), (12, 0)]:
        print(f"  Ia({va} V, {vgk} V) = {m['ia'](p, va, vgk)*1e6:.1f} uA", end="")
    print()
json.dump(out, open("scratch/v0/fits.json", "w"), indent=1)
print(f"\npoints: Blencowe {len(BL)}, JJ {len(JJ)}, grid {len(GR)}")
