"""V0 in ngspice: the three fitted forms as behavioural subcircuits. Checks: the operating
point matches numpy; a common-cathode stage's .ac gain matches gm*(ra||Ra||RL) at ngspice's
own bias; the N-port admittance measured as linearise does (D-079) reproduces the full .ac;
transient runtime of a 1 s render-like run against a JFET stage.
Run in the dev image from the repo top: python scratch/v0/spice.py"""

import json
import sys
import time

import numpy as np

sys.path.insert(0, ".")
from solum.sim.native import native_engine  # noqa: E402

src = open("scratch/v0/fit3.py").read().split("rng = ")[0]
exec(src)  # MODELS (koren, dhz, dhz_mu), small_signal
FITS = json.load(open("scratch/v0/fits3.json"))
eng = native_engine()

CAPS = "Cgk G K 1.6p\nCga G P 1.7p\nCak P K 0.33p\n"  # JJ ECC83S, Capacitances


def subckt(name, p):
    if name == "koren":
        mu, ex, kg1, kp, kvb, lis, n, rs = p
        e1 = f"(V(P,K)/{kp}*ln(1+exp({kp}*(1/{mu}+V(G,K)/sqrt({kvb}+V(P,K)*V(P,K))))))"
        return (
            f".subckt TRI_koren P G K\nBp P K I = 2*pwr(max({e1},1e-12),{ex})/{kg1}\n"
            f"Dg G1 K DG\nRg G G1 {rs}\n.model DG D(IS={10 ** lis} N={n})\n{CAPS}.ends\n"
        )
    G, mu, gam, C, Gg, xi, Cg, ig0 = p[:8]
    if name == "dhz":
        vam = f"V(P,K)/{mu}"
    else:
        mulo, vl = p[8:]
        vam = f"(V(P,K)*(V(P,K)+{vl * mu / mulo})/({mu}*(V(P,K)+{vl})))"
    ig = f"({Gg}*pwr(ln(1+exp({Cg}*V(G,K)))/{Cg},{xi})+{ig0})"
    return (
        f".subckt TRI_{name} P G K\n"
        f"Bp P K I = {G}*pwr(ln(1+exp({C}*({vam}+V(G,K))))/{C},{gam}) - {ig}\n"
        f"Bg G K I = {ig}\n{CAPS}.ends\n"
    )


def run(net):
    try:
        return eng.run(net, timeout=120)
    except Exception as e:
        print("\n".join(getattr(e, "log", [])[-15:])); print(net); raise


def vec(plot, name):
    for k, v in plot.vectors.items():
        if k.lower() == name.lower():
            return np.asarray(v.data if hasattr(v, "data") else v)
    raise KeyError(f"{name} not in {list(plot.vectors)[:20]}")


def stage(name, bplus, ra, rk, rg, rsrc, extra=""):
    ck = f"Ck k 0 22u\n" if rk > 0 else ""
    rkl = f"Rk k 0 {rk}\n" if rk > 0 else "Rk k 0 1m\n"
    return (
        f"* stage\n{subckt(name, FITS[name])}Vb b 0 {bplus}\nRa b p {ra}\nX1 p g k TRI_{name}\n"
        f"{rkl}{ck}Rg g 0 {rg}\nVin in 0 DC 0 AC 1 SIN(0 0.2 1k)\nRs in i {rsrc}\nCi i g 100n\n"
        f"Co p o 100n\nRl o 0 1Meg\n{extra}"
    )


print("== DC: ngspice op vs numpy (plate held by a source, grid by a source)")
for name in FITS:
    m, p = MODELS[name], np.array(FITS[name])
    for va, vgk in [(250, -2), (100, -1), (6, -0.1), (12, 0.0)]:
        net = f"* dc\n{subckt(name, p)}Va p 0 {va}\nVg g 0 {vgk}\nX1 p g 0 TRI_{name}\n.op\n.end\n"
        r = run(net).plot("op")
        ia = -float(vec(r, "va#branch")[0])
        ig = -float(vec(r, "vg#branch")[0])
        print(
            f"  {name:7s} {va:4} V {vgk:+.1f} V: Ia {ia * 1e3:.4f} mA (numpy {float(m['ia'](p, va, vgk)) * 1e3:.4f}), "
            f"Ig {ig * 1e6:.3f} uA"
        )

print("\n== Common-cathode stages: .ac gain at 1 kHz vs gm*(ra||Ra||RL) at ngspice's bias")
CASES = [
    ("HV 250 V, Ra 100k, Rk 1k5 bypassed, Rg 1M", 250, 100e3, 1.5e3, 1e6, 0),
    ("starved 12 V, Ra 100k, cathode grounded, Rg 10M grid-leak", 12, 100e3, 0, 10e6, 1e3),
    ("starved 24 V, Ra 100k, Rk 1k5 bypassed, Rg 1M", 24, 100e3, 1.5e3, 1e6, 0),
]
for label, bp, ra, rk, rg, rs in CASES:
    print(" ", label)
    for name in FITS:
        m, p = MODELS[name], np.array(FITS[name])
        op = run(stage(name, bp, ra, rk, rg, rs) + ".op\n.end\n").plot("op")
        vp, vg, vk = (float(vec(op, n)[0]) for n in ("p", "g", "k"))
        ac = run(stage(name, bp, ra, rk, rg, rs) + ".ac dec 10 10 100k\n.end\n").plot("ac")
        f = np.real(vec(ac, "frequency"))
        gain = np.abs(vec(ac, "o"))
        g1k = float(np.interp(1e3, f, gain))
        ia, gm, rp, mu = small_signal(m, p, vp - vk, vg - vk)
        # grid side: source into the grid's own input conductance (the grid-current slope)
        h = 1e-4
        gin = float((m["ig"](p, vg - vk + h) - m["ig"](p, vg - vk - h)) / (2 * h))
        div = (1 / (1 / rg + gin)) / (rs + 1 / (1 / rg + gin))
        rl = 1 / (1 / rp + 1 / ra + 1 / 1e6)
        print(
            f"    {name:7s} Va {vp - vk:6.2f} V Vgk {vg - vk:+.3f} V Ia {ia * 1e3:.3f} mA | .ac {g1k:6.2f}"
            f"  formula {gm * rl * div:6.2f}  (gm {gm * 1e3:.3f} mA/V ra {rp / 1e3:.0f}k)"
        )

print("\n== linearise's way (D-079): the triode as a measured 3-port Y, the stage solved by hand")
name, (label, bp, ra, rk, rg, rs) = "dhz_mu", CASES[0]
op = run(stage(name, bp, ra, rk, rg, rs) + ".op\n.end\n").plot("op")
vp, vg, vk = (float(vec(op, n)[0]) for n in ("p", "g", "k"))
freqs, Y = None, np.zeros((0,))
cols = []
for j, pin in enumerate(["p", "g", "k"]):
    acs = {n: f"AC {1 if n == pin else 0}" for n in "pgk"}
    net = (
        f"* Y\n{subckt(name, FITS[name])}Vp p 0 DC {vp} {acs['p']}\nVg g 0 DC {vg} {acs['g']}\n"
        f"Vk k 0 DC {vk} {acs['k']}\nX1 p g k TRI_{name}\n.ac dec 10 10 100k\n.end\n"
    )
    ac = run(net).plot("ac")
    freqs = np.real(vec(ac, "frequency"))
    cols.append([-vec(ac, f"v{n}#branch") for n in "pgk"])  # current into each pin
Y = np.array(cols).transpose(2, 1, 0)  # (f, i, j)
full = run(stage(name, bp, ra, rk, rg, rs) + ".ac dec 10 10 100k\n.end\n").plot("ac")
vo_full = vec(full, "o")
worst = 0.0
for fi, fr in enumerate(freqs):
    w = 2j * np.pi * fr
    nodes = ["p", "g", "k", "i", "o"]
    ix = {n: k for k, n in enumerate(nodes)}
    A = np.zeros((5, 5), complex)
    b = np.zeros(5, complex)

    def adm(a, c, y):
        for n1, n2, s in ((a, c, 1), (c, a, 1), (a, a, -1), (c, c, -1)):
            pass
        if a in ix:
            A[ix[a], ix[a]] += y
        if c in ix:
            A[ix[c], ix[c]] += y
        if a in ix and c in ix:
            A[ix[a], ix[c]] -= y
            A[ix[c], ix[a]] -= y

    adm("p", "0", 1 / ra)
    adm("k", "0", 1 / rk + w * 22e-6)
    adm("g", "0", 1 / rg)
    adm("i", "g", w * 100e-9)
    adm("p", "o", w * 100e-9)
    adm("o", "0", 1e-6)
    # source: Vin=1 through Rs (0 here: tie node i with a big conductance)
    gs = 1 / max(rs, 1e-6)
    adm("i", "0", gs)
    b[ix["i"]] += gs * 1.0
    for a_, pa in enumerate("pgk"):
        for c_, pc in enumerate("pgk"):
            A[ix[pa], ix[pc]] += Y[fi, a_, c_]
    v = np.linalg.solve(A, b)
    d = abs(20 * np.log10(abs(v[ix["o"]]) / abs(vo_full[fi])))
    worst = max(worst, d)
print(f"  {label}: by-hand solve from the measured Y vs ngspice .ac, worst {worst:.2e} dB")

print("\n== Transient runtime: 1 s, 48 kHz steps, 0.2 V 1 kHz in (each best of 3)")
jfet = open("library/models/jfet/2N5457.lib").read() if False else None
for label, bp, ra, rk, rg, rs in CASES[:2]:
    for name in FITS:
        net = stage(name, bp, ra, rk, rg, rs) + ".tran 20.833u 1 0 20.833u\n.end\n"
        best = 1e9
        for _ in range(3):
            t0 = time.perf_counter()
            run(net)
            best = min(best, time.perf_counter() - t0)
        print(f"  {label[:22]:22s} {name:7s} {best * 1e3:7.0f} ms")
ref = (
    "* jfet ref\nVb b 0 9\nRd b d 6.8k\nJ1 d g s JM\n.model JM NJF(VTO=-1.2 BETA=1.3m LAMBDA=4m)\n"
    "Rs s 0 1.5k\nCs s 0 22u\nRg g 0 1Meg\nVin in 0 SIN(0 0.2 1k)\nCi in g 100n\nCo d o 100n\nRl o 0 1Meg\n"
    ".tran 20.833u 1 0 20.833u\n.end\n"
)
best = 1e9
for _ in range(3):
    t0 = time.perf_counter()
    run(ref)
    best = min(best, time.perf_counter() - t0)
print(f"  JFET common-source reference        {best * 1e3:7.0f} ms")
