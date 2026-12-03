import sys, subprocess, tempfile, os, re
sys.path.insert(0, ".claude/skills/fit-model/worked/timer")
import ref555, avg555
which = sys.argv[1]
if which == "ref":
    n = ref555.netlist(12.0, 263 / 88e3, tstop=100e-3, v0=263.0)
    n = n.replace("C1 hv 0 10u IC=263.0", "C1 hv 0 10u IC=0")
else:
    n = avg555.netlist(12.0, 88e3, 0.95, cnode=110e-12, tstop=0.1)
    n = n.replace("op\nprint v(hv) i(vraw) v(con) v(vin)\ntran 0.2m 0.1", "tran 20u 0.1 uic")
    n = n.replace("C1 hv 0 10u", "C1 hv 0 10u IC=0").replace("C2 vin 0 100u", "C2 vin 0 100u IC=11.6")
ms = "".join(f"meas tran w{i} avg v(hv) from={i*5}m to={(i+1)*5}m\n" for i in range(20))
n = re.sub(r"\.control\n(run\n|tran [^\n]*\n)", lambda m: m.group(0) + ms, n, count=1)
with tempfile.NamedTemporaryFile("w", suffix=".cir", delete=False) as f: f.write(n)
p = subprocess.run(["ngspice", "-b", f.name], capture_output=True, text=True)
m = dict(re.findall(r"^(w\d+)\s*=\s*([-+0-9.eE]+)", p.stdout, re.M))
print(which, " ".join(f"{float(m.get(f'w{i}', 'nan')):.0f}" for i in range(20)), p.stderr[-300:] if not m else "")
