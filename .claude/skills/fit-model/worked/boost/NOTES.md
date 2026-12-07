# The MC34063A boost: switch-level reference and averaged model (D-444)

The boost part (`solum/netlist.py` `_boost`) runs an averaged model; these files are the
switch-level reference it was checked against, cited by `library/models/mc34063/MC34063A.json`.
They were written in a working folder: run from the repo's top folder in the dev image
(`make run CMD="python .claude/skills/fit-model/worked/boost/ref.py"`).

- `ref.py`: a-wai/boost_psu as drawn, switch by switch: the chip as TI's block diagram
  (SLLS636N Figure 8: CT charged at 35 µA and discharged at 220 µA, the comparator's latch,
  the 0.3 V peak-current sense), the IRF740 driven through the 1N4148, the BYV26 to HT.
  Spike cards for the IRF740 and BYV26 (before the fitted ones existed). It sweeps 9 and
  12 V in, 230 and 300 V out, 2-35 mA, and prints `ref_sweep.txt`: output, ripple, input
  current. Its efficiency column runs above 100 % at light and heavy loads: the input
  current is averaged over too short a window against the bursts, so the input currents
  agree with the averaged model only to 1-6 %, the outputs to about 1 %.
- `burst.py`: the reference's ripple spectrum: bursts of about 1.1-1.3 V at 0.45-1.15 kHz
  from 12 V at 2-25 mA (the record's `burst_*` params).
- `avg.py`, `avg_sweep.txt`: the averaged equations alone, before they went into the
  netlist; the efficiency (0.93) was fitted here to the reference's outputs.
