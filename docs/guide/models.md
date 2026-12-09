# Models

Every diode, LED, transistor, JFET, MOSFET, op-amp and chip is simulated from a **model**: a SPICE card that describes how that part number behaves. Pick one in the part's form (**Model**). Resistors, capacitors and pots need none: they're simulated as their values.

## Parts and datasheets

Tools → **Parts and datasheets…** lists every model the app simulates with, grouped by kind (transistors, JFETs, diodes, op-amps…), each with a one-line description and a link to its datasheet (**Datasheet ↗**, the maker's or an archive's copy). Type in **Find** to narrow the list. Open one for where it came from, what its datasheet covers, where the model is a guess, its package and pin numbers, and the checks it passed.

Each model is tagged with where its card came from:

- **Our fit**: our own model, fitted to the maker's datasheet.
- **Maker's model**: the maker's own SPICE file.
- **Library card**: the maker's card as published in a SPICE library, checked here against the datasheet.
- **Estimate**: not a fit (no datasheet curves to fit to). Measure your part and enter its figures.
- **Yours**: one you added.
- **Not included**: a card that can't be shipped with the app (its terms don't allow it). Its ⓘ says whose it is, which file to get and where, and to add it with Tools → Add a model.

**Yours**, **Stock** and **Not included** show or hide each set.

## A part is more than its model

A model is one typical part. Real ones vary: a J201's Idss runs from 0.2 to 1 mA, a 2N5089's gain from 400 to 1200, a germanium transistor's leakage by several times. The ⓘ on a transistor's or JFET's form gives the datasheet's range.

- **Transistor**: under **Gain**, pick *your unit's (measured)* and enter its hFE (and leakage, for germanium).
- **JFET**: under **Idss and Vp**, pick *your unit's (measured)* and enter what you measured. Better still, give it a **Drain target** and a bias trimmer, and let the app set the trimmer as you would on the bench (see [Bias & headroom](bias-and-headroom.md#a-trimmer-with-a-target)).

[Germanium transistors](germanium.md) shows what this changes on a Fuzz Face and a Tone Bender.

**At rest**, on a transistor's form, can be set to *off by design* for a part that's meant to sit off with no signal (a compressor's envelope rectifier): Problems then doesn't call it cut off.

## Adding a model

Tools → **Add a model…** adds a part from a maker's SPICE file (`.lib`, `.mod`). It takes these kinds (the dialog lists them too, with a link to this section):

| Kind | The file holds | You say |
|---|---|---|
| Diode, LED, transistor (BJT), JFET | a `.model` card (D, NPN or PNP, NJF or PJF) | which part it is |
| MOSFET | a `.model` card (VDMOS, NMOS or PMOS), or a `.subckt` with drain, gate and source | its package, and for a `.subckt` its channel |
| Op-amp | a `.subckt` with +, −, V+, V− and out | single, dual or quad |
| Triode | a `.subckt` with plate, grid and cathode (Koren's and most published tube models) | its socket, its sheet's ratings and where to check it |

Not yet: pentodes and beam tetrodes, chips other than op-amps (OTAs, the 4049, regulators, timers), potentiometers, transformers and inductors. A file with none of the kinds above is refused, saying what it looked for and what it found instead (*a `.model NPN` card inside a `.subckt` only*, *a pentode's 4-node `.subckt`*).

![Add a model with a triode card chosen: the kinds it takes, its nodes, socket, ratings, where to check it and the caveat](img/add-model.png)

1. Choose the **File**. If it holds several models, pick one.
2. Say what it is (diode, LED, transistor, JFET, MOSFET, op-amp or triode) and give it a **Name in Solum Builder** (*2N3904-mine*).
3. For an op-amp, say which pin is on each of its nodes, in the order its `.subckt` line gives them. They start in the usual order (+, −, V+, V−, out); the maker's comment above the line is shown, since makers often say otherwise. The check wires it as a buffer and tells you if the order looks wrong.
   For a MOSFET `.subckt`, the same for drain, gate and source, and say whether it's **N-channel** or **P-channel** (it starts as the file's inner card says). The pins start from the nodes' names or the maker's comment, else drain, gate, source; they're folded into a *Nodes: … (change)* line, which opens if the check says the order is wrong. The check holds the MOSFET off: one that conducts there has its nodes in the wrong order (or is the other channel), and is refused. A node left *not connected*, such as a thermal model's temperature node, is held at 0 V: if the file has a plain three-pin version of the part, pick that.
   For any MOSFET, say its **Package**: TO-92 with legs D G S or S G D, or TO-220 (G D S), as the datasheet's package drawing shows. A model doesn't say which leg is which, so this is what lets it go on a board; if the maker's comment names the package and its legs, it starts filled in (check it). *None* keeps it off the board.
   For a triode (see [Bringing your own tube model](#bringing-your-own-tube-model)), the plate, grid and cathode nodes, folded the same way (from the nodes' names or the comment, else Koren's plate, grid, cathode); its **Socket**, *as the 12AX7* or *as the ECC88* (the tube's pinout and heater are copied from ours); its sheet's **ratings** if you have them (each one left empty leaves the rule that needs it silent for this tube, and the dialog says which); and **where to check it**, the plate and grid voltages of the sheet's typical characteristics (it starts at its family's: 250 V and −2 V for a 12AX7 or 12AT7, 250 V and −8.5 V for a 12AU7, 90 V and −1.3 V for an ECC88), with an optional second, lower point.
4. The app cleans the card for the simulator (it says what it changed) and measures it: a transistor's gain, a diode's forward voltage, a MOSFET's gate threshold and on-resistance, a triode's plate current, gm, plate resistance and μ, and so on. A reading that looks wrong for that kind of part is flagged: check the card is the part you meant.
5. **Add to my models**. It's in the model lists at once, and in Parts and datasheets as *Yours*.

Your models are kept in the data folder with your circuits, on this machine. A model you add (other than a MOSFET given its package, or a triode in its socket) has no package or pin numbers, so the parts list can't say which leg is which (Problems notes it under *Before you build*).

### Bringing your own tube model

Most tube models published for SPICE are Norman Koren's, or built on his equations (Duncan Amps' library, Ayumi Nakabayashi's). PSpice's `PWRS` and `LIMIT{…}` are rewritten for the simulator as the card is cleaned. The check first runs the triode at 9 V on the plate and 0 V on the grid, where any triode wired right conducts and amplifies: one that doesn't has its nodes in the wrong order (or isn't a triode), and is refused. Then it measures it at your check point, and shows its readings at 9 V apart, not judged: published models differ by up to four times there.

A published tube model is usually fitted to the sheet's curves, at amp voltages (100–300 V). Below about 100 V real triodes run at half their sheet μ and on a different curve, and the model may not follow. So it's trusted from the lowest plate voltage it was checked at: a stage whose plate sits below that gets **Tube below where its model holds** in Problems. For a starved-plate pedal, fit a model to the tube's datasheet instead, with the fit-model skill ([Tubes in pedals](tubes.md#bringing-your-own-tube-model)); the app's own tubes are fitted down to a few volts and have no such floor.

## A circuit naming a model you don't have

A circuit made on another machine may name a model that isn't in your library. It still opens and draws; Problems says which model to add (*Model not in the library*), and it won't simulate until you add it or pick another in the part's form.
