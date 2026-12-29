---
name: draw-circuit
description: Turn a schematic (a picture, a PDF, a published page) or a circuit worked out with the user into a Solum Builder circuit file that opens as a readable drawing and simulates (parts placed, real wires, checked against the intended netlist, no Problems); then ask whether it's the user's own circuit (put in their circuits folder or imported with File → Import) or a starter shipped with the app (with its acceptance file). Use when the user wants a schematic or a circuit in the app without drawing it by hand, a new starter, or a pedal from the wish list.
---

# Draw a circuit for the app

An agent can't draw in the editor, so it writes the circuit file. A circuit is one JSON
file; the app lists every file in its circuits folder, so "importing" is copying the file
there. This skill is how to make a file that opens as a readable drawing and simulates,
from a schematic or from a design worked out together, and where it goes after: the user's
own circuits, or the app's starters.

The drawing is the same either way. Only the end differs:

- **The user's own circuit** (the default): `"starter"` left out, handed over as in
  *Getting the file into the app*. Nothing in the repo changes.
- **A starter**: a file in `library/starters/` that ships with the app for everyone and is
  an acceptance test (D-019), so it needs a published source and the steps in *As a
  starter*. The app's *Save as* turns a starter the user opens into their own circuit
  (`"starter": false`), so the same drawing serves both.

## Where the truth is

The code wins over this page. Read the part you need:

- `solum/circuit/schema.py`: every part type and its fields, and the file's own fields
  (`Circuit`). `docs/circuit.schema.json` is the same as JSON Schema, generated.
- `solum/circuit/parts.py`: each part's pins and where they are (`PIN_OFFSETS`).
- `solum/circuit/refs.py`: the ref each part type takes (R1, VR1, IC1A, IN, OUT).
- `solum/circuit/switches.py`: the switch types (`KINDS`) and their lugs.
- `library/models/<type>/`: the models that exist, one `.json` each, with each part's
  package pinout (`package.pins`; the user's own models are in their data folder's
  `models/`).
- `solum/circuit/draw.py`: `Drawing`, the helper the script uses.

## Steps

1. **Know the circuit.** From a schematic: read it (*Reading a schematic*) and say where
   it's from. From a design worked out with the user: agree what it does, each stage, the
   knobs and their names, the supply. Say where every value comes from: the schematic, the
   user, or arithmetic you show (a corner is 1/(2πRC), a gain 1 + Rf/Rg). Never pass off a
   remembered value of a published pedal as its real one: fetch the schematic or say it is
   from memory and unchecked.
2. **Check the models.** Every transistor, diode, LED, op-amp and chip needs a model that
   exists (`ls library/models/opamp/`). A missing one: offer the nearest and say so, or
   the `fit-model` skill when the user wants the real part.
3. **Write the netlist meant**: a set of pins per net (`{"C1.2", "R2.2", "IC1.+"}`). This
   is what the drawing is checked against, so write it from the schematic or the design
   before drawing and never change it to make a drawing pass.
4. **Draw by script**, in `scratch/drawn/<id>.py` (git ignores `scratch/`). Copy
   `example_boost.py` here: it shows every step (`make_klon.py` is a bigger one, a starter
   with a bypass board). Lay it out as the schematic draws it, or as schematics are read:
   signal left to right, supply at the top, ground at the bottom; refs as the source
   numbers them.
5. **Run it and look**:
   ```
   make run CMD="python scratch/drawn/<id>.py"
   make run CMD="python .claude/skills/draw-circuit/look.py scratch/drawn/<id>.json"
   ```
   The script stops with each difference from the netlist meant. `look.py` opens the file
   in the real app (temporary folders, nobody's circuits touched), prints its Problems and
   DC voltages, and saves `scratch/drawn/<id>.png`. Read the picture: fix text over
   text, wires through parts and labels on top of each other, then look again. Problems
   should be none; one that is true of the circuit is told to the user, not hidden.
6. **Measure it**: `make run CMD="solum run scratch/drawn/<id>.json --ac out"` gives the
   gain and corners at a net (`--op` the DC voltages, `--tran out` the waveform's figures).
   Compare them with step 1's arithmetic or the source's figures and tell the user both. A
   circuit that's silent or has every transistor saturated is usually a misread schematic:
   read it again before blaming the circuit.
7. **Ask where it goes**, unless the user already said: "Is this your own circuit, or
   should it ship with the app as a starter?" A starter needs a published schematic whose
   terms allow drawing from it (*As a starter*); a circuit of the user's own, or from a
   source that forbids it, can only be their own file.
8. **Hand it over**: their own, as in *Getting the file into the app*; a starter, as in
   *As a starter*. Say what to look at in the app: the drawing, the knobs' names, anything
   judged.

## Reading a schematic

- **A PDF**: render the page as a picture big enough to read pin numbers (`pdftoppm -f 4 -l
  4 -r 300 -png doc.pdf page`), turn it upright, and crop it into pieces: one stage at a
  time, zoomed, rather than the whole page at once. `pdftotext -layout` gives the parts
  list's values as text: take values from the list and the drawing both, and say when they
  differ.
- **Every junction**: a dot joins, a plain crossing doesn't. Follow each net to its ends
  and write it down as you go (step 3's netlist).
- **Pin numbers**: a pot's lug 1, 2 (wiper) and 3, a transistor's 1, 2, 3. Our pot's lug 3
  is the clockwise end, so a knob turns up clockwise as on the pedal.
- **Transistor symbols**: where the arrow is says which leg is the emitter. Check the
  source's pin numbers against the part's package (`package.pins` in its model's `.json`:
  a 2N5088 is TO-92 E, B, C). A transistor drawn reversed (the emitter to the collector
  load) can be on purpose: the Fuzz War MKI's are (D-432), and the `bjt-reversed` warning
  then says so.
- **What isn't drawn**: a bypass footswitch, LED and DC jack are usually left out of a
  starter (the supply is an ideal 9 V into the polarity diode, as the other starters').

## Getting the file into the app
The circuits folder is `circuits/` inside the app's data folder: `data/` beside
`compose.yaml` unless `DATA_DIR` says otherwise (`.env`, or the environment); File →
Settings… in the app shows it (with Docker, the host path is the one to use).

- **By the user, anywhere:** File → Import… in the app takes the file (it asks for a name
  when the file's is taken). Give them the file's full path.
- **Same machine:** copy the file into that folder under any name ending `.json`. The app
  reads the folder each time File → Open… is shown, with no restart, and renames the file
  its own way (`<id>-v1.json`).
- **Another machine** (a NAS): give the user the file to copy there, or, when they ask you
  to, send it to the running app, which saves it as a new circuit and refuses a name
  already taken:
  ```
  curl -sS -X POST http://<host>:8000/api/circuits -H 'Content-Type: application/json' \
    -d "{\"circuit\": $(cat scratch/drawn/<id>.json)}"
  ```

A copied or posted file is opened from File → Open….

**Never write over a circuit the user may have changed.** Before copying, list the folder.
A file with that id already there: if it is the same as the one you last put there (keep
that copy in `scratch/drawn/`), replace it; if it differs, the user has edited it in the
app, so ask whether to replace it or use a new name. Once the user edits in the app, their
file is the circuit: read it back (`solum.circuit.io.load_circuit`) before changing
anything, and don't redraw from the old script.

## As a starter

A starter is a real pedal, opened from File → New from starter, and an acceptance test:
the simulation has to match the source's measured or worked figures (D-019).
`docs/maintain/add-a-starter.md` is the full list of what one needs (source, models,
drawing, notes, parts list, no Problems) and the wish list. Read it first.

Rules:

- Never fill a value from memory: every part value comes from the source's schematic or
  parts list, every expected figure from its text, table or graph, with the link, the
  Wayback snapshot (`https://archive.org/wayback/available?url=…`) and the date read.
- A non-commercial source (ElectroSmash, CC BY-NC) is cited and said in our own words
  (`says`), never quoted (D-292). Aion FX's notes are reworded and credited too (D-213).
- A figure the simulation misses gets `known_gap` with the reason worked by hand. Never a
  wider tolerance after the fact.
- A value read off a graph is `from: image` and waits for the user to confirm it.
- No published figures at all: the starter may ship with no checks, said in `omitted` with
  the simulation's own figures (D-214), once the user agrees.

Steps, after the drawing's:

1. **The file**: the script writes `library/starters/<id>.json` with
   `d.circuit(name, id="<id>", starter=True, …)` (pass the id: the name's own id rarely
   reads well), its description (what the pedal is, its year, the source, any
   substitution), its `type`, any tags and notes on the parts that matter. Run it with
   `make run CMD="python <script>"`; keep the script in `scratch/`.
2. **Parts list**: each capacitor's type, each electrolytic's rating: from
   the source first, else the app's advice (add-a-starter.md, point 5).
3. **The acceptance file**, `tests/fixtures/acceptance/<id>.expected.yaml`: copy one that
   is close; add-a-starter.md's step 3 lists its fields.
4. **The tests that list starters**: `tests/unit/test_api.py` (the starters' ids),
   `docs/guide/whats-included.md` (a line each), `tests/sim/test_starter_knobs.py` (a
   starter with a Fuzz, Drive, Gain, Sustain… knob).
5. **Run the rules and the acceptance tests**: `make test`, then
   `make run CMD="python -m pytest -q -n 8 tests/rules tests/sim"` and the acceptance
   file's own (`tests/acceptance/test_starters.py`). Problems must be empty for the starter
   (a true warning goes in `tests/rules/corpus_warnings.yaml` with its reason); the
   mutation test's unseen breakages go in `tests/rules/mutation_gaps.yaml` with theirs.
   Netlist snapshots are new files to review. `make check` and `make accept` before the
   phase ends.
6. **Record it**: a decision in `docs/DECISIONS.md` (source, substitutions, anything
   judged), the wish list's row in add-a-starter.md, `THIRD-PARTY-NOTICES.md` if the
   source is new.
7. **Tell the user** what to look at in the app: the drawing, the knobs' names, and any
   `from: image` value waiting for them.

## The file

The least a file needs:

```json
{"schema": 31, "id": "my-boost", "name": "My boost", "parts": []}
```

`schema` is the version (`SCHEMA_VERSION` in `schema.py`; `Drawing.circuit()` writes the
current one, and an older file is brought up to date when opened). The rest:

- `parts`: each has `ref`, `type`, `pos` `[x, y]`, `rot` (0, 90, 180, 270) and its type's
  own fields. Values are written as on a schematic: `"4k7"`, `"22n"`, `"1M"`, `"100µ"`.
- `wires`: `{"from": [x, y], "to": [x, y]}`, each one level or upright.
- `labels`: `{"net": "VREF", "pos": [x, y]}` names the net at that point; the same name
  anywhere is the same net. `GND` is ground.
- `power`: `{"rails": {"V+": 9.0}}`. The only rails are `V+` and `V-`; any other supply
  (VREF, a filtered rail) is a net the circuit makes, with a label.
- `probes`: `{"in": "in", "out": "out"}`, the nets the app measures between (else the
  guitar's and the amp's).
- Optional: `description`, `type` (what the pedal is, one or two words from
  `library/sections.json`'s types, the main one first: `["fuzz", "octave"]`), `tags` (free
  words: `germanium`; `tube` puts a starter under *Tube*), `texts` (free text on the sheet), `notes` (general),
  `net_notes` (by net name), a part's own `note`.

To simulate, a circuit needs the guitar (`IN`), the amp (`OUT`), a rail and a ground.

A file with no wires at all is valid: give every pin a label and same-named pins join.
That simulates, but nobody can read it. Draw wires; keep labels for ground, the supplies
and the few nets that would otherwise cross the whole sheet.

## Drawing

`Drawing` (`solum/circuit/draw.py`):

| Call | Does |
|---|---|
| `part("R1", "resistor", (100, 0), rot, value="10k")` | places a part; refuses a wrong ref or field in plain English |
| `wire("R1.2", (140, 0), "C1.1")` | a wire through pins and points, one straight piece between each two |
| `label("GND", "R2.2", "C1.2", rot=0)` | names the net at each place |
| `stub("VR2.1", "GND", dx=40)` | a short wire from a pin ending in a label |
| `text((0, 200), title="…", text="…")` | free text on the sheet |
| `pins("Q1")`, `pin("Q1", "B")` | where a placed part's pins are |
| `circuit("Name", power=…, …)` | the validated circuit; `save_circuit(circuit, path)` writes it |
| `net_differences(circuit, INTENDED)` | each difference from the netlist meant, in words |

How the sheet joins things (D-036):

- Positions are in sheet units; the grid is 10. Put parts on multiples of 20 so pins meet.
- y grows downwards; `rot` turns clockwise. A two-pin part is 40 long: pins at ±20.
  Turned 90, pin 1 is on top; 270, at the bottom.
- **Any point on a wire joins it.** A wire that runs through another part's pin, or ends on
  another wire, is connected there. Wires that only cross are not. So route round pins,
  and never along another wire. The net check finds every slip.
- Two different labels on one net is an error.

Parts (the common ones; `schema.py` has them all, `pins()` lists a placed part's):

| Type | Ref | Pins at rot 0 | Fields |
|---|---|---|---|
| `guitar` | `IN` | `out` right | `volume="250k"` (its volume pot), `source`, `pickup` |
| `amp` | `OUT` | `in` left | `value="1M"` |
| `resistor` | R1 | `1` left, `2` right | `value` |
| `capacitor` | C1 | `1` left (the + of a polarised one), `2` right | `value`, `kind` (film, ceramic, c0g, electrolytic, tantalum), `rating_v` |
| `pot`, `trimmer` | VR1, TR1 | `1` left (counter-clockwise end), `2` wiper on top, `3` right | `value`, `taper` (A log, B linear, C reverse log, W the S-shaped one; `pot.py`), `rotation` 0 to 1, `label` (the knob's name) |
| `diode`, `led` | D1, LED1 | `A` left, `K` right | `model` |
| `bjt`, `jfet`, `mosfet` | Q1 | `B` or `G` left; `C` or `D` top right; `E` or `S` bottom right | `model` (PNP or NPN is the model's) |
| `opamp` | IC1, or IC1A and IC1B | `-` top left, `+` bottom left, `out` right; a single's `V+` top, `V-` bottom | `model`, `half` (a, b) on a dual |
| `powerunit` | IC1C | `V+` top, `V-` bottom | `model`: a dual's supply pins |
| `switch` | SW1, or SW1A… per pole | common left, throws right | `kind`, `pole`, `position`, `label`, `names` |
| `battery`, `dcjack`, `jack`, `vsource`, `inductor`, `regulator`, `chargepump`, `inverter`, `ota` | | see `parts.py` | see `schema.py` |

Rules a file must keep (the loader says which is broken):

- A dual op-amp is three parts: IC1A, IC1B and its power unit IC1C, all of one model, with
  V+ and V- wired or labelled on IC1C. A quad is IC1A to IC1D and IC1E. An unused half
  still has to be there: wire it as a buffer on VREF.
- A multi-pole switch is a part per pole (SW1A, SW1B, SW1C), all of one kind, position and
  label; a dual pot a part per gang (VR1A, VR1B).
- One `IN`, one `OUT`. A knob's name goes in `label`, never in the ref.

Laying it out so it reads:

- The signal along one line, left to right; each stage's feedback above it; parts to
  ground hanging below; the supply and VREF divider in their own group at the top.
- A part's ref and value are drawn beside it: leave 60 or more between neighbours in a
  row, 80 between upright parts side by side.
- Put `GND` and supply labels on the pin itself where the symbol has room (ground hangs
  down, a rail stands up; `rot=180` turns one over for a pin that faces the other way),
  else at the end of a `stub`.
- Pots as on the pedal: clockwise is more. Pin 3 is the clockwise end.
