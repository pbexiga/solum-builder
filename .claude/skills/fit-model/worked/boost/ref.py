"""V6 spike: switch-level reference of a-wai/boost_psu (MC34063A boost), run in ngspice batch.

The chip as TI's block diagram (SLLS636N Figure 8): oscillator on CT (35 uA up, 220 uA down,
swing ~0.9 V: TI's ton = CT/4e-5), latch set while charging if FB < 1.25 V, reset when CT
discharges; Ipk (0.3 V across Rsc) ends the charge early. Darlington (pins 1, 8 to PEAK) out
of SwE into the gate through D1; Q1 (PNP) pulls the gate down: idealised as a gate source
following the latch (Vin - 1.7 V on, 0 off) behind 10 ohm.
"""
import subprocess, sys, re

IRF740 = (".model irf740 vdmos(Rd=0.35 Rs=0.03 Vto=3.5 Kp=6 Cgdmax=1.2n Cgdmin=0.03n "
          "Cgs=1.3n Cjo=0.4n Is=1e-9 Rb=0.02 ksubthres=0.1 bv=400)")
BYV26 = ".model byv26 d(Is=5e-9 N=1.8 Rs=0.08 Tt=25n Cjo=35p Bv=650)"

def netlist(vin, r4, iload, tstop=20e-3, rsc=0.22, ct=470e-12, l=100e-6):
    rload = 1.25 * (1 + r4 / 1.8e3) / iload  # resistive load at the target output
    return f"""* boost_psu switch level
Vin in 0 {vin}
R1 in peak {rsc}
C1 in 0 470u IC={vin}
L1 peak lx {l}
Rl lx ht1 0.25
* oscillator: CT up at 35 uA; "dis" on above 1.35 V, off below 0.45 V (switch hysteresis)
Vone one 0 1
Ich 0 ct 35u
Bipk 0 ct I = 2m*min(max((V(in)-V(peak)-0.29)*50,0),1)
Bdis ct 0 I = 255u*V(dis)
Cct ct 0 {ct} IC=0.45
Sdis one dis ct 0 swosc
Rdis dis 0 100k
Cdis dis 0 1p
.model swosc sw(vt=0.9 vh=0.45 ron=1 roff=1e9)
* comparator: fbl on while FB below 1.25 V
Vref ref 0 1.25
Sfb one fbl ref fb swfb
Rfb fbl 0 100k
Cfb fbl 0 1p
.model swfb sw(vt=0 vh=1m ron=1 roff=1e9)
* latch: set while charging with FB low, reset while discharging
Bq 0 qn I = 1m*V(fbl)*max(1-V(dis),0)*max(1-V(qn),0) - 10m*V(dis)*max(V(qn),0)
Cq qn 0 1p
* gate drive (Darlington emitter, D1, Q1 pull-down: idealised)
Bg gx 0 V = min(max(V(qn),0),1)*max(V(peak)-1.7,0)
Rg gx gate 10
M2 ht1 gate 0 0 irf740
D2 ht1 ht2 byv26
C5 ht2 0 10n IC={1.25 * (1 + r4 / 1.8e3)}
C6 ht2 0 4.7u IC={1.25 * (1 + r4 / 1.8e3)}
R4 ht2 fb {r4}
R2 fb 0 1.8k
C4 fb 0 100n IC=1.25
Rload ht2 0 {rload}
{IRF740}
{BYV26}
.options method=gear reltol=1e-3
.tran 20n {tstop} 0 20n uic
.control
run
meas tran vout avg v(ht2) from={tstop/2} to={tstop}
meas tran vmax max v(ht2) from={tstop/2} to={tstop}
meas tran vmin min v(ht2) from={tstop/2} to={tstop}
meas tran iin avg i(vin) from={tstop/2} to={tstop}
meas tran fosc_t1 when v(dis)=0.5 rise=200
meas tran fosc_t2 when v(dis)=0.5 rise=210
meas tran ton when v(qn)=0.5 rise=300
meas tran toff when v(qn)=0.5 fall=300
meas tran t90 when v(ht2)={0.9 * 1.25 * (1 + r4 / 1.8e3)} rise=1
.endc
.end
"""

def run(vin, r4, iload, **kw):
    import tempfile, os
    with tempfile.NamedTemporaryFile("w", suffix=".cir", delete=False) as f:
        f.write(netlist(vin, r4, iload, **kw))
    r = subprocess.run(["ngspice", "-b", f.name], capture_output=True, text=True)
    os.unlink(f.name)
    out = r.stdout + r.stderr
    m = {k: float(v) for k, v in re.findall(r"^(\w+)\s*=\s*([-+0-9.eE]+)", out, re.M)}
    return m, out

if __name__ == "__main__":
    for vin in (12.0, 9.0):
        for r4 in (330e3, 430e3):
            for iload in (2e-3, 10e-3, 25e-3, 35e-3):
                m, out = run(vin, r4, iload)
                if "vout" not in m:
                    print(vin, r4, iload, "FAILED", out[-800:]); continue
                vout = m["vout"]; pout = vout * vout / (1.25 * (1 + r4 / 1.8e3) / iload)
                pin = -m["iin"] * vin
                print(f"Vin {vin:4.1f}  R4 {r4/1e3:3.0f}k  load {iload*1e3:4.1f} mA  "
                      f"Vout {vout:6.1f}  ripple {1e3*(m['vmax']-m['vmin']):6.1f} mV  "
                      f"Iin {-m['iin']*1e3:6.1f} mA  eff {100*pout/pin:5.1f} %  t90 {m.get('t90', float('nan'))*1e3:5.2f} ms", flush=True)
