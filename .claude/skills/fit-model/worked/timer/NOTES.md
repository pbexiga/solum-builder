# The NE555 boost: switch-level reference and averaged model (D-455)

The timer part (`solum/netlist.py` `_timer`) runs an averaged model of Sushi Box FX's NE555
boost (the Black Eye's HV daughter board; the King Nothing has the same one); these files are
the switch-level reference it was checked against, cited by `library/models/timer/NE555.json`.
Run from the repo's top folder in the dev image
(`make run CMD="python .claude/skills/fit-model/worked/timer/refgrid.py"`).

- `ref555.py`: the boost as drawn, switch by switch: the 555 as its block diagram (the 5k-5k-5k
  divider, a Schmitt trigger on the cap between CONT/2 and CONT, the output VCC − 1.7 V
  behind 10 Ω, the discharge switch), the IRF740 and UF4007 cards from the library, the
  2N3904 on CONT from the output's divider. It runs at about 45 kHz, 11.3 µs on, and holds
  the output softly: Vout ≈ 402 × Q1's Vbe.
- `refgrid.py`, `refgrid.json`, `refgrid.txt`: the settled reference (9 and 12 V in, 200k to
  10k loads; each point started near its answer, 60 ms, the last 10 ms averaged): the outputs
  and input currents the sim tests (`tests/sim/test_timer.py`) and the record's validation
  hold the model to. Its 555 draws no supply current of its own.
- `avg555.py`, `fit555.py`: the averaged equations alone, before they went into the netlist;
  the efficiency (0.95) and the drain node's capacitance (110 pF: C3's 100 pF and 10 pF of
  the MOSFET's) were fitted here (written with the BYV26 standing in; the fitted UF4007 moves
  the outputs 0.4 V at most).
- `startup555.py`: start-up from 0 V, averaged against switched: within 1-5 V at every 5 ms.
