"""V6 spike: the averaged MC34063A boost against the switch-level reference (ref.py).

The chip, from its drawn parts: holds FB at 1.25 V by a current into the diode's cathode
(through a copy of the diode), up to what the inductor can carry per cycle:
  Ipk = min(VIpk/Rsc, Vin*ton/L), ton = dV*CT/Ichg, toff = dV*CT/Idischg,
  f = 1/(L*Ipk/Vin + toff), Pmax = eta * L*Ipk^2/2 * f      (discontinuous: the reference is)
The input draws Vout*I/(eta*Vin) + Iq. The drawn MOSFET stays off (Q1 holds its gate low).
"""
import subprocess, tempfile, os, re, math

ETA, IQ = 0.93, 2.5e-3
ICHG, IDIS, DV, VIPK = 35e-6, 220e-6, 0.9, 0.3

def pmax(vin, rsc=0.22, ct=470e-12, l=100e-6, eta=ETA):
    ton = DV * ct / ICHG; toff = DV * ct / IDIS
    ipk = min(VIPK / rsc, vin * ton / l)
    f = 1 / (l * ipk / vin + toff)
    return eta * l * ipk ** 2 / 2 * f

def netlist(vin, r4, iload, rsc=0.22, ct=470e-12, l=100e-6):
    vset = 1.25 * (1 + r4 / 1.8e3); rload = vset / iload
    # pmax depends on vin; written as an expression of v(in) so the line moves it
    ton = DV * ct / ICHG; toff = DV * ct / IDIS
    ipk = f"min({VIPK/rsc},v(in)*{ton/l})"
    pm = f"({ETA}*{l/2}*({ipk})^2/({l}*({ipk})/v(in)+{toff}))"
    imax = f"({pm}/max(v(ht2),1))"
    drive = f"{imax}*0.5*(1+tanh(400*(1.25-v(fb))))"
    return f"""* averaged boost
Vin in 0 {vin}
R1 in peak {rsc}
C1 in 0 470u
L1 peak lx {l}
Rl lx ht1 0.25
Rg gate 0 1k
M2 ht1 gate 0 0 irf740
D2 ht1 ht2 byv26
Binj 0 sw I = {drive}
Rsw sw 0 1e9
Dcopy sw ht2 byv26
Bin peak 0 I = v(ht2)*({drive})/({ETA}*v(in)) + {IQ}
C5 ht2 0 10n
C6 ht2 0 4.7u
R4 ht2 fb {r4}
R2 fb 0 1.8k
C4 fb 0 100n
Rload ht2 0 {rload}
.model irf740 vdmos(Rd=0.35 Rs=0.03 Vto=3.5 Kp=6 Cgdmax=1.2n Cgdmin=0.03n Cgs=1.3n Cjo=0.4n Is=1e-9 Rb=0.02 ksubthres=0.1 bv=400)
.model byv26 d(Is=5e-9 N=1.8 Rs=0.08 Tt=25n Cjo=35p Bv=650)
.control
op
print v(ht2) i(vin) v(fb)
.endc
.end
"""

def run(vin, r4, iload):
    with tempfile.NamedTemporaryFile("w", suffix=".cir", delete=False) as f:
        f.write(netlist(vin, r4, iload))
    r = subprocess.run(["ngspice", "-b", f.name], capture_output=True, text=True); os.unlink(f.name)
    m = {k: float(v) for k, v in re.findall(r"^(\S+) = ([-+0-9.eE]+)", r.stdout, re.M)}
    return m, r.stdout + r.stderr

if __name__ == "__main__":
    for vin in (12.0, 9.0):
        print(f"Vin {vin}: Pmax {pmax(vin):.2f} W")
        for r4 in (330e3, 430e3):
            for iload in (2e-3, 10e-3, 25e-3, 35e-3):
                m, out = run(vin, r4, iload)
                if "v(ht2)" not in m:
                    print("FAILED", out[-500:]); continue
                print(f"Vin {vin:4.1f}  R4 {r4/1e3:3.0f}k  load {iload*1e3:4.1f} mA  "
                      f"Vout {m['v(ht2)']:6.1f}  Iin {-m['i(vin)']*1e3:6.1f} mA")
