"""Combined fit (Blencowe + JJ + grid), multi-start, three forms: Koren+diode, DHZ, DHZ with
mu falling at low plate voltage (mu_eff = mu (Va+Vl)/(Va+Vl*mu/mu_lo))."""
import sys, math, json
import numpy as np
src = open("scratch/v0/fit.py").read().split("out = {}")[0]
exec(src)

def dhzm_ik(p, va, vgk):
    G, mu, gam, C, Gg, xi, Cg, ig0, mulo, vl = p
    vam = va * (va + vl * mu / mulo) / (mu * (va + vl))
    return G * (sp(C * (vam + vgk)) / C) ** gam
MODELS["dhz_mu"] = dict(
    ia=lambda p, va, vgk: dhzm_ik(p, va, vgk) - dhz_ig(p, vgk),
    ig=dhz_ig,
    x0=MODELS["dhz"]["x0"] + [40, 20],
    lo=MODELS["dhz"]["lo"] + [5, 0.1],
    hi=MODELS["dhz"]["hi"] + [140, 500],
    names=MODELS["dhz"]["names"] + ["mu_lo", "Vl"],
)
MODELS["koren"]["lo"][1] = 0.8
rng = np.random.default_rng(2)
fits = {}
for name, m in MODELS.items():
    lo, hi = np.array(m["lo"]), np.array(m["hi"])
    best = None
    for k in range(30):
        x0 = m["x0"] if k == 0 else list(lo + (hi - lo) * rng.random(len(lo)))
        p = np.array(least_squares(lambda x: residuals(m, x), x0, m["lo"], m["hi"], steps=300))
        r = np.array(residuals(m, p)); c = float(r @ r)
        if best is None or c < best[0]: best = (c, p)
    p = best[1]; fits[name] = p.tolist()
    print(f"\n=== {name} cost {best[0]:.4f}: " + ", ".join(f"{n}={v:.4g}" for n, v in zip(m["names"], p)))
    print(" Blencowe plate 0.75-8.3 V:", rel(m["ia"](p, BL[:,0], BL[:,1]), BL[:,2], 3e-6))
    print(" JJ plate 7-375 V:         ", rel(m["ia"](p, JJ[:,0], JJ[:,1]), JJ[:,2], 30e-6))
    s = JJ[:,2] > 0.3e-3
    print(" JJ plate, Ia > 0.3 mA:    ", rel(m["ia"](p, JJ[s,0], JJ[s,1]), JJ[s,2], 0))
    print(" grid current at 12 V:     ", rel(m["ig"](p, GR[:,0]), GR[:,1], 2e-6))
    for va, vgk, ref in [(250, -2, "sheet 1.2 mA 1.6 mA/V 62.5k mu 100"), (100, -1, "GE 0.5 mA 1.25 mA/V 80k mu 100"), (6, -0.1, "Blencowe ~0.13 mA, ~0.77 mA/V, ~59k")]:
        ia, gm, ra, mu = small_signal(m, p, va, vgk)
        print(f"  {va} V {vgk} V: Ia {ia*1e3:.3f} mA gm {gm*1e3:.3f} mA/V ra {ra/1e3:.1f}k mu {mu:.1f}  [{ref}]")
    print("  JJ RC table Ia:", " ".join(f"{self_bias(m, p, *row[:3])*1e3:.2f}({row[3]*1e3:.2f})" for row in JJ_TABLE))
    print("  Ia(0 V, 0 V) = %.1f uA, Ia(0 V, -0.3 V) = %.1f uA" % (m["ia"](p, 0.0, 0.0)*1e6, m["ia"](p, 0.0, -0.3)*1e6))
json.dump(fits, open("scratch/v0/fits3.json", "w"), indent=1)
