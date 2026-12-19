# Models

Every diode, LED, transistor, JFET, MOSFET, op-amp and chip is simulated from a **model**: a SPICE card that describes how that part number behaves. Pick one in the part's form (**Model**). Resistors, capacitors and pots need none: they're simulated as their values.

## Parts and datasheets

Tools → **Parts and datasheets…** lists every model the app simulates with, grouped by kind (transistors, JFETs, diodes, op-amps…), each with a one-line description and a link to its datasheet (**Datasheet ↗**, the maker's or an archive's copy). Type in **Find** to narrow the list. Open one and it reads, in order:

- what it's **modelled on**: the datasheet our own fit was made from (*Modelled on JJ Electronic E88CC …: our own fit*), the maker's own card, a library card, or the file you added it from;
- **How it differs**: one plain line on where our fit departs from its sheet and what it doesn't model, often with the spread between units beside it (a J201's IDSS from 0.2 to 1 mA), so you can see whether the model's error matters next to the part you'll actually buy. A model you added shows **Its readings when added** instead: what its quick check measured;
- any caveats about the card;
- **Characteristics** (the model's own curves, [below](#characteristics)) and **Datasheet ↗**, to open side by side;
- its package and pin numbers;
- a closed fold, **Fit details** for our fits or **Checks** for a card: the sheet's figures it was fitted to, how, the fit's errors, and the datasheet limits it meets.

Each model is tagged with where its card came from:

- **Our fit**: our own model, fitted to the maker's datasheet.
- **Maker's model**: the maker's own SPICE file.
- **Library card**: the maker's card as published in a SPICE library, checked here against the datasheet.
- **Estimate**: not a fit (no datasheet curves to fit to). Measure your part and enter its figures.
- **Yours**: one you added.

**Yours** and **Stock** show or hide each set. A part that isn't listed can still be used: any SPICE model, such as a part from LTspice's library or a maker's site, can be added with Tools → Add a model. **Not here? Search the KiCad-Spice-Library**, under Find, opens Add a model's [search of that collection](#from-the-kicad-spice-library) with what you typed.

## Characteristics

A model's **Characteristics** are its own curves, simulated the way its datasheet draws them, so you can hold the sheet beside them and see where they agree. Each is one typical unit; real parts vary. The app doesn't store or redraw the sheet's curves: open **Datasheet ↗** at the top of the sheet for those.

Open it from any of three places:

- **Characteristics** on a model's entry in Tools → Parts and datasheets (Escape takes you back to the list where you were);
- **Characteristics…** in a part's view, when you click a part on the schematic;
- **Characteristics…** after the **Model** row in a part's form, for the model picked in the box (saved or not), so you can look before you change it.

![The ECC88's plate curves to 300 V with its dissipation limit dashed, the 12AU7's in grey over them](img/characteristics.png)

Each figure is a tab, with its conditions under it in the sheet's own terms (*VCE 5 V; one typical unit, 25 °C.*) so you can find the matching figure in the datasheet. Where the record holds the sheet's spread at a test point (a transistor's hFE, a JFET's IDSS, a tube's plate current, an OTA's gm), it's drawn as a bar, and said under the plot.

| Part | Figures |
|---|---|
| Triode | **Plate curves** to 300 V with the plate dissipation limit dashed (**Pedal voltages (0–30 V)** shows them at the voltages a pedal runs at), **Transfer**, **Grid current** |
| Transistor (BJT) | **DC gain** and **VBE** against collector current, **Output curves** |
| JFET | **Transfer**, **Output curves** |
| MOSFET | **Transfer**, **Output curves**, **RDS(on)** |
| Diode, LED | **Forward**; a zener also its **Zener knee** |
| Op-amp | **Open-loop gain** and **Phase** against frequency (where gain falls to 1, and the phase margin, said under it), **Output swing** against load |
| OTA | **Output current** against the volts across its inputs, at four bias currents; **gm** against bias |
| CMOS inverter (4049) | **Transfer** at 5, 9 and 15 V |

PNP transistors and P-channel parts are drawn with their signs turned round, as their sheets draw them; the conditions line says so. A germanium transistor's gain starts where its base current passes its leakage (the line names it): below that, a tester reads the leakage, not the gain.

**Compare with** draws another model of the same kind over it in grey, at the first model's conditions, with a key naming both: a 2N5089 over a BC549C, a 12AU7 over an ECC88. A model you added opens compared with ours of the same part (an added 12AX7A with our 12AX7) already.

Parts simulated from a few numbers (charge pumps, regulators, the 34063 boost, the high-voltage module) have no characteristics: their part view already shows what they do.

## A part is more than its model

A model is one typical part. Real ones vary: a J201's Idss runs from 0.2 to 1 mA, a 2N5089's gain from 400 to 1200, a germanium transistor's leakage by several times. The ⓘ on a transistor's or JFET's form gives the datasheet's range.

- **Transistor**: under **Gain**, pick *your unit's (measured)* and enter its hFE (and leakage, for germanium).
- **JFET**: under **Idss and Vp**, pick *your unit's (measured)* and enter what you measured. Better still, give it a **Drain target** and a bias trimmer, and let the app set the trimmer as you would on the bench (see [Bias & headroom](bias-and-headroom.md#a-trimmer-with-a-target)).

[Germanium transistors](germanium.md) shows what this changes on a Fuzz Face and a Tone Bender.

**At rest**, on a transistor's form, can be set to *off by design* for a part that's meant to sit off with no signal (a compressor's envelope rectifier): Problems then doesn't call it cut off.

## Adding a model

Tools → **Add a model…** adds a part from a maker's SPICE file (`.lib`, `.mod`), on the tab **From a file**, or from a community collection of models, on **From the KiCad-Spice-Library** ([below](#from-the-kicad-spice-library)). It takes these kinds (the dialog names them, with a link to this section):

| Kind | The file holds | You say |
|---|---|---|
| Diode, LED, transistor (BJT), JFET | a `.model` card (D, NPN or PNP, NJF or PJF); for a transistor, a `.subckt` with collector, base and emitter too (one or two inside: a Darlington) | which part it is, and for a `.subckt` NPN or PNP |
| MOSFET | a `.model` card (VDMOS, NMOS or PMOS), or a `.subckt` with drain, gate and source | its package, and for a `.subckt` its channel |
| Op-amp | a `.subckt` with +, −, V+, V− and out | single, dual or quad |
| Triode | a `.subckt` with plate, grid and cathode (Koren's and most published tube models) | its socket, its sheet's ratings and where to check it |
| OTA | a `.subckt` with +, −, out, bias current in, V+ and V− (a dual's half: its diode bias and buffer too) | single or dual |
| CMOS inverter | a `.subckt` of one inverter with in, out, V+ and V− (a 4049 or 4069) | nothing more: six to a package |

Not yet: pentodes and beam tetrodes, regulators and 555 timers (ours run from the sheet's figures), logic, optocouplers, potentiometers, transformers and inductors. A file with none of the kinds above is refused, saying what it looked for and what it found instead (*a `.model NPN` card inside a `.subckt` only*, *a pentode's 4-node `.subckt`*).

![Add a model on From a file, a triode card chosen: the kinds it takes, checked as a triode (suggested) and a MOSFET, its nodes, socket, ratings and where to check it](img/add-model.png)

1. On **From a file**, choose the **File**; if it holds several models, pick one. Or, on **From the KiCad-Spice-Library**, find the part and pick one of its cards: it opens on its own page (**Back** returns to the results as you left them). A part we have our own of says so first, with **Compare with ours**.
2. It's checked at once as every kind it could be: a `.model` card as the kind it names, a diode card as a diode and as an LED, a `.subckt` as each kind its nodes and what's inside fit. If only one fits, a line says what it is and whether it passed; if more, each is listed with its result and the one that passed is *suggested*: pick another if you know better. Give it a **Name in Solum Builder** (*2N3904-mine*). If you have the datasheet online, give its address as the **Datasheet link** (optional; it must start with `https://` or `http://`): the parts list and the Characteristics sheet link it as **Datasheet ↗**.
3. For an op-amp, say which pin is on each of its nodes, in the order its `.subckt` line gives them. They start in the usual order (+, −, V+, V−, out); the maker's comment above the line is shown, since makers often say otherwise. The check wires it as a buffer and tells you if the order looks wrong.
   For a MOSFET `.subckt`, the same for drain, gate and source, and say whether it's **N-channel** or **P-channel** (it starts as the file's inner card says). The pins start from the nodes' names or the maker's comment, else drain, gate, source; they're folded into a *Nodes: … (change)* line, which opens if the check says the order is wrong. The check holds the MOSFET off: one that conducts there has its nodes in the wrong order (or is the other channel), and is refused. A node left *not connected*, such as a thermal model's temperature node, is held at 0 V: if the file has a plain three-pin version of the part, pick that.
   For any MOSFET, say its **Package**: TO-92 with legs D G S or S G D, or TO-220 (G D S), as the datasheet's package drawing shows. A model doesn't say which leg is which, so this is what lets it go on a board; if the maker's comment names the package and its legs, it starts filled in (check it). *None* keeps it off the board.
   For a triode (see [Bringing your own tube model](#bringing-your-own-tube-model)), the plate, grid and cathode nodes, folded the same way (from the nodes' names or the comment, else Koren's plate, grid, cathode); its **Socket**, *as the 12AX7* or *as the ECC88* (the tube's pinout and heater are copied from ours); its sheet's **ratings** if you have them (each one left empty leaves the rule that needs it silent for this tube, and the dialog says which); and **where to check it**, the plate and grid voltages of the sheet's typical characteristics (it starts at its family's: 250 V and −2 V for a 12AX7 or 12AT7, 250 V and −8.5 V for a 12AU7, 90 V and −1.3 V for an ECC88), with an optional second, lower point.
4. The app cleans the card for the simulator (it says what it changed) and measures it (when it's picked, and again with **Check again** after you change its pins or another row): a transistor's gain, a diode's forward voltage, a MOSFET's gate threshold and on-resistance, a triode's plate current, gm, plate resistance and μ, and so on. A reading that looks wrong for that kind of part is flagged: check the card is the part you meant.
5. **Add to my models**. It's in the model lists at once, and in Parts and datasheets as *Yours*.

Your models are kept in the data folder with your circuits, on this machine. A model you add (other than a MOSFET given its package, or a triode in its socket) has no package or pin numbers, so the parts list can't say which leg is which (Problems notes it under *Before you build*).

### From the KiCad-Spice-Library

The [KiCad-Spice-Library](https://github.com/kicad-spice-library/KiCad-Spice-Library) is a community collection of about 50,000 SPICE models on GitHub, gathered from makers' sites and older libraries. It isn't part of KiCad, and it's GPL-3.0 as a collection (each card keeps its maker's terms). Solum Builder doesn't ship it: it's fetched only when you ask.

![Add a model's KiCad-Spice-Library tab: the download's date and size, Up to date, and a search for TIP120 with its two versions, the first suggested](img/add-model-kicad.png)

- **Download** fetches it from GitHub (about 13 MB, about 63 MB unpacked in the cache folder), with its progress; it takes a few seconds. This and the daily update check, if you turned it on ([Updating](updating.md)), are the only times the app goes online on your behalf: nothing is sent but the request. Offline, it says so, and **From a file** still works.
- Once it's here, opening the tab asks GitHub whether there's a newer copy: *Up to date*, or *An updated library exists* with **Update**. **Remove** deletes the download and frees the space (so does emptying the cache folder; download it again any time).
- Type two letters or more of a part's name in **Find**, and narrow it by kind if you like. A part's versions are listed together (the collection often has several: `2N3904`, `2N3904-OnSemi`, `2N3904_Cordell`), a maker's own folder first, the first *suggested*; a card the collection holds in several files is listed once. Subcircuits whose kind can't be told (triacs, logic, regulators, 555s) are left out unless you choose **Unrecognised**: the line under Find says how many matched.
- Pick a card and it opens on its own page, checked at once, as a chosen file is ([steps](#adding-a-model) 2 to 5). Its name starts as the card's with `-kicad` (*TIP120-kicad*), so it's told from ours at a glance. **Back** returns to the results as you left them.
- A part we have our own of is marked *we have our own*. Its page says how theirs compares, and **Compare with ours** opens the two side by side: our record's datasheet checks run on their card too (the sheet's figure, ours, theirs, which meets it), and Characteristics draws theirs over ours. Then **Use ours** (nothing is added) or **Import theirs**. The collection's quality varies: a generic germanium card standing in for an AC127 shows up here.

A model added from the collection says where it came from in Parts and datasheets: *Added by you from the KiCad-Spice-Library's Models/…/BJT.lib at 3d7c89f*, with a link to that file on GitHub at that copy.

### Bringing your own tube model

Most tube models published for SPICE are Norman Koren's, or built on his equations (Duncan Amps' library, Ayumi Nakabayashi's). PSpice's `PWRS` and `LIMIT{…}` are rewritten for the simulator as the card is cleaned. The check first runs the triode at 9 V on the plate and 0 V on the grid, where any triode wired right conducts and amplifies: one that doesn't has its nodes in the wrong order (or isn't a triode), and is refused. Then it measures it at your check point, and shows its readings at 9 V apart, not judged: published models differ by up to four times there.

A published tube model is usually fitted to the sheet's curves, at amp voltages (100–300 V). Below about 100 V real triodes run at half their sheet μ and on a different curve, and the model may not follow. So it's trusted from the lowest plate voltage it was checked at: a stage whose plate sits below that gets **Tube below where its model holds** in Problems. For a starved-plate pedal, fit a model to the tube's datasheet instead, with the fit-model skill ([Tubes in pedals](tubes.md#bringing-your-own-tube-model)); the app's own tubes are fitted down to a few volts and have no such floor.

## Deleting a model you added

A model you added (tagged *Yours*) has **Delete…** beside *Characteristics* and *Datasheet ↗* in Parts and datasheets; the app's own models have none. It opens a sheet that says, before anything is deleted, where the model came from (a KiCad-Spice-Library card can be added again from that tab; a file only from that file) and what uses it:

![The Delete sheet for a diode you added: the circuit open now first, two saved circuits ticked, a final version greyed, and Replace with 1N4148](img/delete-model.png)

- every saved circuit and block whose parts name it, each with its version and a tick box, all ticked to start; the circuit open now first, if it names it;
- final versions greyed, with no tick box: they're read-only, so they keep naming it;
- **Replace with**: a model that can take its place with nothing else changed (the same kind and NPN or PNP, as many halves for a chip, a zener for a zener), our own of the same part first.

**Replace and delete** saves each ticked circuit and block with the replacement (an ordinary save: one more on the minor version), then deletes the model for good. The circuit open now is never saved for you: ticked, the swap is an edit in it (**Edit → Undo** takes it back), *Not saved* until you save. With nothing ticked the button says **Delete**: the files keep naming the model, and open as below.

## A circuit naming a model you don't have

A circuit made on another machine, or one naming a model you've deleted, still opens and draws, but won't simulate. A notice over the drawing says so as it opens, one line per missing model with the parts naming it, and offers the ways back:

![A circuit using 1N4148-ana, a model we don't have: the notice over the drawing, with Replace with starting on our 1N4148, Search KiCad-Spice-Library and Add a model…](img/missing-model.png)


- **Replace with**: pick a model (the models those parts' **Model** box offers) and **Use**: every part naming it changes at once, one step for **Edit → Undo**. It starts on our own model of the same part when we have one (1N4148 for a missing `1N4148-kicad`); otherwise you choose. For a transistor, choose NPN or PNP to match: nothing is known of the missing card.
- **Search KiCad-Spice-Library**: Add a model's [KiCad-Spice-Library tab](#from-the-kicad-spice-library), searching for its name (without a `-kicad` ending).
- **Add a model…**: Add a model on *From a file*.

Either way the card you add is named after the missing model, so the circuit (and every other naming it) simulates again with no change to its file. Problems lists each part as *Model not in the library*, with **Find it in the KiCad-Spice-Library** and **Add a model…**; or open the part and choose another in its form.
