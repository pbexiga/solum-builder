"""V7b spike: switch-level reference of Sushi Box FX's NE555 boost (Black Eye / King Nothing), ngspice batch.

As drawn: RAW_VIN -> 1N5817 -> VIN (100u). NE555 astable: R7 1k VIN-DIS, R8 10k DIS-THR/TRIG,
C4 1n5; OUT (pin 3) straight to the IRF740's gate; L1 100u VIN to the drain; snubber R4 2k2 +
C3 100p drain to ground; D2 (UF4007, fitted, D-454) to HV, C1 10u; divider R5 220k, R9 4k7,
R10 560R, Q1 2N3904's base at R9/R10, collector on CON (pin 5), emitter to ground.

The 555 as its block diagram: 5k-5k-5k divider from VCC (CON is the top tap, the trigger level
CON/2), comparators on the cap node, an SR latch (trigger wins), output high = VCC - 1.7 V
behind 10 ohm (a bipolar NE555's source drop), discharge transistor on while the output is low.
"""

import os
import re
import subprocess
import sys
import tempfile

LIB = "library/models"


def card(path: str) -> str:
    return "".join(line for line in open(f"{LIB}/{path}") if not line.startswith("*"))


def netlist(vin: float, iload: float, tstop: float = 20e-3, v0: float = 200.0,
            rdiv=(220e3, 4.7e3, 560.0), lohm: float = 0.3) -> str:
    r5, r9, r10 = rdiv
    rload = v0 / iload
    return f"""* NE555 boost switch level
Vraw raw 0 {vin}
D1 raw vin D1N5817
C2 vin 0 100u IC={vin - 0.3}
* NE555
R7 vin dis 1k
R8 dis cap 10k
C4 cap 0 1.5n IC=3
Rd1 vin con 5k
Rd2 con lo 5k
Rd3 lo 0 5k
* the astable is a Schmitt trigger on the cap: reset above CON, set below CON/2 (x = 1, 0)
Bx x 0 V = (V(cap)-V(lo))/max(V(con)-V(lo),0.05)
Vone one 0 1
Rq one q 1k
Sq q 0 x 0 swq
.model swq sw(vt=0.5 vh=0.5 ron=1 roff=1e9)
Bdis dis 0 I = max(1-V(q),0)*V(dis)/20
Bout g1 0 V = min(max(V(q),0),1)*max(V(vin)-1.7,0)
Rg g1 gate 10
* power stage
L1 vin lx1 100u
Rl lx1 lx {lohm}
M1 lx gate 0 0 IRF740
R4 lx sn 2.2k
C3 sn 0 100p
D2 lx hv UF4007
C1 hv 0 10u IC={v0}
R5 hv a {r5}
R9 a b {r9}
R10 b 0 {r10}
Q1 con b 0 2N3904
Rload hv 0 {rload}
{card("diode/1N5817.lib").replace("1N5817", "D1N5817")}
{card("diode/UF4007.lib")}
{card("mosfet/IRF740.lib")}
{card("bjt/2N3904.lib")}
.options method=gear reltol=1e-3
.tran 20n {tstop} 0 50n uic
.control
run
meas tran vout avg v(hv) from={tstop / 2} to={tstop}
meas tran vmax max v(hv) from={tstop / 2} to={tstop}
meas tran vmin min v(hv) from={tstop / 2} to={tstop}
meas tran iin avg i(vraw) from={tstop / 2} to={tstop}
meas tran vcon avg v(con) from={tstop / 2} to={tstop}
meas tran t1 when v(q)=0.5 rise=400
meas tran t2 when v(q)=0.5 fall=400
meas tran t3 when v(q)=0.5 rise=401
meas tran ipk max i(L1) from={tstop / 2} to={tstop}
.endc
.end
"""


def run(vin: float, iload: float, **kw: object) -> tuple[dict[str, float], str]:
    with tempfile.NamedTemporaryFile("w", suffix=".cir", delete=False) as f:
        f.write(netlist(vin, iload, **kw))  # type: ignore[arg-type]
    r = subprocess.run(["ngspice", "-b", f.name], capture_output=True, text=True)
    os.unlink(f.name)
    out = r.stdout + r.stderr
    m = {k: float(v) for k, v in re.findall(r"^(\w+)\s*=\s*([-+0-9.eE]+)", out, re.M)}
    return m, out


if __name__ == "__main__":
    loads = [float(x) * 1e-3 for x in sys.argv[1:]] or [1e-3, 3e-3, 6e-3, 12e-3]
    for vin in (12.0, 9.0):
        for iload in loads:
            m, out = run(vin, iload)
            if "vout" not in m:
                print(vin, iload, "FAILED", out[-1500:])
                continue
            vout = m["vout"]
            pout = vout * vout / (200.0 / iload)
            pin = -m["iin"] * vin
            per = m.get("t3", 0) - m.get("t1", 0)
            ton = m.get("t2", 0) - m.get("t1", 0)
            print(f"Vin {vin:4.1f}  load {iload * 1e3:4.1f} mA  Vout {vout:6.1f}  ripple "
                  f"{(m['vmax'] - m['vmin']) * 1e3:7.1f} mV  Iin {pin / vin * 1e3:6.1f} mA  eff "
                  f"{100 * pout / pin:5.1f} %  Vcon {m['vcon']:5.2f}  f {1e-3 / per if per > 0 else 0:5.1f} kHz  "
                  f"ton {ton * 1e6:5.2f} us  Ipk {m['ipk']:5.2f} A", flush=True)
