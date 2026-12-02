"""Ripple spectrum of the switch-level reference: where the bursts sit."""
import sys, subprocess, tempfile, os
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ref

for vin, iload in ((12.0, 2e-3), (12.0, 10e-3), (9.0, 10e-3)):
    net = ref.netlist(vin, 330e3, iload, tstop=24e-3).replace(
        "run\n", "run\nwrdata /tmp/w.txt v(ht2) v(qn)\nlinearize\n", 1)
    with tempfile.NamedTemporaryFile("w", suffix=".cir", delete=False) as f:
        f.write(net)
    subprocess.run(["ngspice", "-b", f.name], capture_output=True)
    d = np.loadtxt("/tmp/w.txt")
    t, v, q = d[:, 0], d[:, 1], d[:, 3]
    tu = np.arange(4e-3, 24e-3, 0.2e-6)
    vu = np.interp(tu, t, v); qu = np.interp(tu, t, q)
    pulses = np.sum((qu[1:] > 0.5) & (qu[:-1] <= 0.5))
    # bursts: runs of pulses separated by gaps > 3 cycles (43 us)
    on = np.where((qu[1:] > 0.5) & (qu[:-1] <= 0.5))[0] * 0.2e-6
    gaps = np.diff(on); bursts = 1 + np.sum(gaps > 43e-6)
    spec = np.abs(np.fft.rfft((vu - vu.mean()) * np.hanning(len(vu))))
    fr = np.fft.rfftfreq(len(vu), 0.2e-6)
    top = np.argsort(spec)[::-1][:5]
    print(f"Vin {vin} load {iload*1e3} mA: pulses {pulses/20e-3/1e3:.1f} k/s, bursts {bursts/20e-3:.0f} /s, "
          f"ripple pp {1e3*(vu.max()-vu.min()):.0f} mV, strongest lines (Hz): {sorted(fr[top].round(0))}")
