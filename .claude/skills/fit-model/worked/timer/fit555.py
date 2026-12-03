import json, sys, itertools
sys.path.insert(0, ".claude/skills/fit-model/worked/timer")
import avg555
from concurrent.futures import ProcessPoolExecutor
ref = json.load(open(".claude/skills/fit-model/worked/timer/refgrid.json"))
def score(args):
    eta, cn = args
    ev, ei = [], []
    for m in ref:
        a, _ = avg555.run(float(m["vin"]), m["r"], eta, cnode=cn)
        ev.append(a["vhv"] / m["vb"] - 1); ei.append(-a["ivraw"] / m["iin"] - 1)
    return eta, cn, max(map(abs, ev)), max(map(abs, ei)), ev, ei
grid = list(itertools.product([0.9, 0.95, 1.0, 1.05], [80e-12, 110e-12, 140e-12, 170e-12]))
with ProcessPoolExecutor(16) as ex:
    for eta, cn, mv, mi, ev, ei in sorted(ex.map(score, grid), key=lambda r: r[2] + r[3] / 4):
        print(f"eta {eta:.2f} c {cn*1e12:4.0f}p  worst Vout {mv*100:4.1f}%  Iin {mi*100:5.1f}%  V " + " ".join(f"{x*100:+.1f}" for x in ev) + "  I " + " ".join(f"{x*100:+.0f}" for x in ei))
