# Importing tube models — spec

Asked by the user on 2026-12-01 ("whenever that is") and scheduled on 2026-12-08, with: "we need to start telling the user the types of things we can import already". Built on 2026-12-09 (D-481 to D-485). The tube decisions behind it: D-426 (our own triode model and its blend), D-427 (the dual triode part and its heater), D-429 (the tube's ratings and rules), D-192 / D-195 / D-441 (Add a model for the other kinds).

## What it's for

Tools → Add a model took diodes, LEDs, BJTs, JFETs and MOSFETs (`.model` cards, or a MOSFET `.subckt`) and op-amps (`.subckt`), but no tubes. Only the app's own fitted tubes could be used. Most triode models published for SPICE are Koren's, or built on his equations (Duncan Amps' library, Ayumi Nakabayashi's, forum cards). A builder who has one can now use it, and is told where it can be trusted.

Second: the app didn't say up front what it can import. Now the dialog, the refusal and the guide all say it, from one list.

## What the person gets

### A triode in Add a model (D-481)
1. **Choose the file.** Every top-level `.subckt` with three nodes or more is offered as a triode, as well as a MOSFET and (with five nodes or more) an op-amp. Triode comes **first** when the name or comment says tube (tube, triode, valve, 12A?7, ECC8?, E8?CC, 6N?P, 6DJ8, 6922, 5751, 7025), or when the `.subckt` has three nodes and no transistor inside. A pentode isn't offered (D-485, below).
2. **Name it** (*12AY7-koren*).
3. **Nodes**: plate, grid and cathode, guessed from the node names (P, A, plate, anode; G, grid; K, C, cathode), else from the order the comment names them, else Koren's order (plate, grid, cathode). They're folded into a *Nodes: … (change)* line, as a MOSFET's are. A fourth or fifth node (a heater's) is held at the cathode through 1 TΩ.
4. **Socket and heater** (D-482): *as the 12AX7* (9-pin noval, unit A on pins 6-8, heater 12.6 V or 6.3 V with its centre tap on 9) or *as the ECC88, 6DJ8, 6922* (heater 6.3 V at 365 mA across 4 and 5, pin 9 the screen between the two systems, not a centre tap). Each copies the stock tube's package and heater ratings, so the board, the heater rules, the wire list and the socket page treat it as ours. A card whose name says ECC88, E88CC, 6DJ8, 6922, 7308, 6N23P or 6N11 starts in the ECC88 socket. The ECC88 socket copies our own ECC88 (D-484).
5. **Ratings** from the sheet, all optional: maximum plate voltage, plate dissipation, heater-cathode voltage. The form names the rules that go silent for this tube without each one.
6. **The check**, run apart as every check is (D-195):
   - First at 9 V on the plate and 0 V on the grid, where any triode wired right conducts and amplifies. A card that passes under 1 µA there, or has gm of 0 or less, or μ under 2, is refused as *the node order is probably wrong, or it isn't a triode*.
   - Then plate current, gm, plate resistance and μ at one or two points, beside plausible ranges (Ia 0.05-20 mA, gm 0.3-15 mA/V, ra 1-150 kΩ, μ 5-120).
   - The first point starts at the family's sheet point: 250 V and −8.5 V for a 12AU7, 90 V and −1.3 V for an ECC88, else 250 V and −2 V.
   - The readings at 9 V and 0 V are shown last, apart and not judged: published cards differ by up to 4× there.
7. **The caveat**, in the dialog before Add, naming the lowest point checked: *A published tube model is usually fitted to the sheet's curves, at amp voltages (100–300 V). Below about 100 V real triodes run at half their sheet μ and on a different curve (Blencowe, Triodes at Low Voltages), and this model may not: trust it from {volts} up. For a starved-plate pedal, fit our own model to the tube's data sheet with the fit-model skill.* The card imports anyway, and the caveat becomes the record's note.
8. **Add to my models**: the card appears in the tube's Model list at once (yours first), and in Parts and datasheets as *Yours* with its readings.

An imported card runs its own equations: our blend (D-426) doesn't touch it. The part view's plate curves and load lines work as they are. The Miller calculator reads the wrapped card's grid-plate and grid-cathode capacitors (a `{CGP}` value resolved from its params), or says the card gives none.

### The warning for a plate below where its model holds (D-485)
**`triode-below-model`** (a warning) fires when a tube's working sections have a plate sitting at rest below the model's `va_min`. The plate voltage is measured from the cathode, as a sheet measures it, and a parked section is left out. For an imported card, `va_min` is the lowest plate voltage it was checked at; our own tubes have none (they're fitted to Blencowe's low-voltage curves). There is **one hit per tube**: it highlights both sections and names each one's plate: *V1A's plate sits at 3.13 V and V1B's at 3.5 V, but tube V1's model (…) is only known to hold from 250 V.* The fix points to the fit-model skill (Help → Tubes in pedals) or to the app's own tubes.

### Saying what can be imported (D-485)
- **The dialog** lists each kind on its own line: what the file must hold, and what you'll be asked:
  - Diode, LED, transistor (BJT), JFET: a `.model` card (D, NPN or PNP, NJF or PJF); which part it is.
  - MOSFET: a `.model` card (VDMOS, NMOS or PMOS), or a `.subckt` with drain, gate and source; its package, and for a `.subckt` its channel.
  - Op-amp: a `.subckt` with +, −, V+, V− and out; single, dual or quad.
  - Triode: a `.subckt` with plate, grid and cathode; its socket, its sheet's ratings and where to check it.
  - Not yet: pentodes and beam tetrodes, chips other than op-amps (OTAs, the 4049, regulators, timers), potentiometers, transformers and inductors.
- **A file with nothing usable** is refused, saying which kinds were looked for and what the file holds instead (*a .model NPN card (QX) inside a .subckt only*, *6550, a pentode's 4-node .subckt (Add a model takes triodes only)*, *a .model SW card (S1)*), then what isn't imported yet.
- **A pentode or beam tetrode** isn't offered. It's recognised by:
  - a screen grid among its nodes (G2, G3, SG, screen: Ayumi's `A G2 G1 K`);
  - or *pentode*, *tetrode*, *beam*, or a power or pentode tube's number (EL, EF or KT and two digits, 6V6, 6L6, 6550, 6AQ5, 6BQ5, 6CA7, 5881, 6P…P), in its name, in the comment above it, or after the `;` on its `.subckt` line (Koren's `; P G1 C G2 (PENTODE)`).
- **The guide**: `models.md`'s *Adding a model* opens with the same table, then the step for each kind, and *Bringing your own tube model*. `tubes.md` has a section on it, and `problems.md` lists the warning.
- **Help**: a link in the dialog (*How Add a model works…*) opens `models#adding-a-model` in the app's Documentation window. It replaces the dialog (one sheet at a time), as the resistor guide's link in Tools does, so it sits in the intro, before anything is filled in.

## How it works

- **`model_import`**: `triode` is a subcircuit kind beside MOSFET and op-amp (`TRIODE_PINS = ("P", "G", "K")`, `_triode_guess`). `_wrapper` wraps the card as `.subckt <id> p g k` with the file's definitions inside, and renames the file's own subcircuits `<id>__<name>`, since ngspice keeps a subcircuit's `PARAMS:` by name across the netlist (D-483). The record has type `triode`, `kind` subckt, pins P G K, `channels` 2, the socket's package and heater, the ratings given, `params.va_min`, `validation` with the readings, and origin `user`.
- **PSpice syntax** (D-481): of everything in the published cards, ngspice's default mode lacks only `PWRS(x,y)` and `LIMIT{x,lo,hi}`. `clean_card` rewrites them (`models.pspice_functions`) and says so in the fixes list. `E/G VALUE={…}`, `PARAMS:` on a `+` line, `{NAME}` values, `URAMP` and `U` run as they are. Not `set ngbehavior=ps`: it changes the parse of every netlist. Inline `;` comments are dropped by `models.strip_comment` inside `logical_lines`, the one helper behind `cards_in`, `_nodes`, `clean_card` and the fit skill's `add_model.py`.
- **The check**: `model_checks.triode_point` (the one owner, D-427) at each point; `_triode_checks` and `_triode_wrong` handle the 9 V wrong-order test.
- **The rule**: `triode_below_model` in `rules/checks.py`. Its fixtures use a test-only `TESTTRIODE` (our 12AU7's card with `va_min` 250 V, `tests/fixtures/rule-models/triode/`).
- **What it can import** is said once: `model_import.IMPORT_KINDS` (`ImportKind`: name, what the file holds, what's asked, how a refusal names it) and `NOT_YET`. `GET /api/models/kinds` serves them to the dialog, `refusal(others)` quotes them, and a unit test holds `models.md`'s table to them.
- **The fit-model skill**'s `add_model.py` takes a published triode `.subckt` as a maker's card, with the same comment handling and rewrite.

## Out of scope
- **Pentodes and beam tetrodes** (EL84, 6V6, EF86): power-amp work, for v2.0.
- **Refitting an imported card** to low-voltage data inside the app: that's the `fit-model` skill's job.
- **Other tube packages and sockets** beyond the 12AX7's and the ECC88's.
- **Removing a user model** in the app (still D-192's *Not yet*).
- **Importing chips** other than op-amps (OTAs, the 4049, regulators, timers): listed as *Not yet*, so the user knows.
- **Shipping published cards**: none may ship (Ayumi's all rights reserved, Duncan's SPICE3 educational and non-profit only, Koren's and Piazza's with no licence); our own ECC88 was fitted instead (D-484).

## What the spike found (T1)
- Seven published cards in four forms: Koren's 12AX7, 12AU7 and 6DJ8; Duncan's 12AX7 (SPICE3 and PSpice) and 12AT7; Ayumi's 12AU7. All run, two after the PWRS / LIMIT rewrite.
- **At the sheets' own points they match:** a 12AX7 at 250 V and −2 V reads 0.95-1.26 mA across Koren's, Duncan's and ours.
- **Starved, they don't:** at 9 V and 0 V, up to 4× apart (Koren's 12AX7 0.065 mA, Duncan's 0.455 mA with μ that never falls, ours 0.286 mA). The caveat and the warning are earned.
- **Node order:** at 9 V and 0 V the right order always reads Ia > 0, gm > 0 and μ ≥ 9.7, and each of the 35 wrong orders fails one of these. So a wrong order is refused rather than warned about.

## Answered (the user, 2026-12-09: "everything else is gold")
1. Triode is always in the kind list for a `.subckt` of three nodes or more, and chosen first when the name or comment looks like a tube.
2. Two sockets: *as the 12AX7* and *as the ECC88*. The ECC88's pin 9 is its screen, not a centre tap; the heater part got a no-tap form for it (D-482) rather than a new part.
3. Ratings optional; the form says what goes unchecked without them.
4. A wrong node order is refused, since T1 showed the readings separate it cleanly.
5. `triode-below-model`: one hit per tube, naming both sections' plate voltages; dismissable as any warning (D-181).
6. A guide link in the dialog, opening in the app's Documentation window; no Help menu item.
7. One check point and an optional second; `va_min` is the lowest checked. The starved reading is at 9 V and 0 V, not the draft's 9 V and −0.5 V, which cuts Koren's 12AX7 off.
