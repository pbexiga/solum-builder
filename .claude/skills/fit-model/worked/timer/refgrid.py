"""Settled reference: each point starts at the averaged form's answer; 60 ms; drift = last two 10 ms windows."""
import json, sys, subprocess, tempfile, os, re
from concurrent.futures import ProcessPoolExecutor
sys.path.insert(0, ".claude/skills/fit-model/worked/timer")
import ref555
T = 60e-3
POINTS = [(12, 200e3, 266), (12, 66.7e3, 262), (12, 33.3e3, 254), (12, 16.7e3, 227), (12, 10e3, 185),
          (9, 200e3, 257), (9, 66.7e3, 247), (9, 33.3e3, 220), (9, 16.7e3, 170), (9, 10e3, 137)]
def one(pt):
    vin, r, v0 = pt
    n = ref555.netlist(float(vin), v0 / r, tstop=T, v0=float(v0))
    n = n.replace(".control\nrun\n", ".control\nrun\n"
        "meas tran va avg v(hv) from=40m to=50m\nmeas tran vb avg v(hv) from=50m to=60m\n"
        "meas tran ib avg i(vraw) from=50m to=60m\nmeas tran cb avg v(con) from=50m to=60m\n")
    with tempfile.NamedTemporaryFile("w", suffix=".cir", delete=False) as f: f.write(n)
    p = subprocess.run(["ngspice", "-b", f.name], capture_output=True, text=True); os.unlink(f.name)
    m = {k: float(v) for k, v in re.findall(r"^(\w+)\s*=\s*([-+0-9.eE]+)", p.stdout, re.M)}
    return {"vin": vin, "r": r, "v0": v0, "va": m.get("va"), "vb": m.get("vb"), "iin": -m.get("ib", 0), "vcon": m.get("cb")}
if __name__ == "__main__":
    with ProcessPoolExecutor(10) as ex: res = list(ex.map(one, POINTS))
    json.dump(res, open(".claude/skills/fit-model/worked/timer/refgrid.json", "w"), indent=1)
    for m in res: print(m)
