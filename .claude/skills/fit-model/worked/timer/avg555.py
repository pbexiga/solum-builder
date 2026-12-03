"""V7b spike: the averaged NE555 boost. The 555's 5k divider, Q1 and the output divider stay real;
a B source delivers eta * L * Ipk^2 / 2 per cycle from V(con) and V(vin):
  ton  = (R7+R8) C ln((vin - vc/2) / (vin - vc))   (cap charges from CON/2 to CON; output high)
  toff = R8 C ln 2                                  (discharges back to CON/2)
  Ipk  = vin/R (1 - exp(-R ton / L)),  R = coil + Rds(on)
"""
import json, os, re, subprocess, sys, tempfile
sys.path.insert(0, ".claude/skills/fit-model/worked/timer")
from ref555 import card

def netlist(vin, rload, eta, cnode=160e-12, rser=0.65, tstop=0.3, ra=1e3, rb=10e3, c=1.5e-9, l=100e-6, toffx=0.5e-6):
    vc = "max(min(v(con),v(vin)-0.05),0.01)"
    ton = f"({ra + rb}*{c}*ln((v(vin)-{vc}/2)/(v(vin)-{vc})))"
    toff = f"({rb}*{c}*0.6931+{toffx})"
    ipk = f"(max(v(vin),1e-3)/{rser}*(1-exp(-{rser}*{ton}/{l})))"
    f = f"(1/({ton}+{toff}))"
    pc = f"({l}/2*{ipk}^2*{f}*max(v(hv),v(vin)+1)/max(v(hv)-v(vin),1))"
    pout = f"max({eta}*{pc}-{cnode}*v(hv)^2*{f},0)"
    drive = f"min({pout}/max(v(hv),1),{ipk}/2)"
    return f"""* averaged NE555 boost
Vraw raw 0 {vin}
D1 raw vin D1N5817
C2 vin 0 100u
Rd1 vin con 5k
Rd2 con lo 5k
Rd3 lo 0 5k
Bo 0 bst I={{{drive}}}
Rlk bst 0 1e9
D2 bst hv UF4007
Bi vin 0 I={{{pc}/max(v(vin),1e-3)}}
C1 hv 0 10u
R5 hv a 220k
R9 a b 4.7k
R10 b 0 560
Q1 con b 0 2N3904
Rload hv 0 {rload}
{card("diode/1N5817.lib").replace("1N5817", "D1N5817")}
{card("diode/UF4007.lib")}
{card("bjt/2N3904.lib")}
.control
op
print v(hv) i(vraw) v(con) v(vin)
tran 0.2m {tstop}
meas tran t90 when v(hv)=230 rise=1
meas tran vend find v(hv) at={tstop}
.endc
.end
"""

def run(vin, rload, eta, **kw):
    with tempfile.NamedTemporaryFile("w", suffix=".cir", delete=False) as f:
        f.write(netlist(vin, rload, eta, **kw))
    r = subprocess.run(["ngspice", "-b", f.name], capture_output=True, text=True)
    os.unlink(f.name)
    out = r.stdout
    m = {k.replace("(", "").replace(")", ""): float(v) for k, v in re.findall(r"^\s*([\w()]+)\s*=\s*([-+0-9.eE]+)", out, re.M)}
    return m, out

if __name__ == "__main__":
    eta = float(sys.argv[1]) if len(sys.argv) > 1 else 0.95
    cn = float(sys.argv[2]) if len(sys.argv) > 2 else 160e-12
    for vin in (12.0, 9.0):
        for r in [200e3, 66.7e3, 33.3e3, 16.7e3, 10e3]:
            m, out = run(vin, r, eta, cnode=cn)
            print(vin, r, {k: round(v, 4) for k, v in m.items()})
