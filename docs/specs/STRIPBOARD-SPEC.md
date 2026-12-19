# Stripboard: a guided editor

What was built in P6 (2026-11-19 to 2026-11-23), and why. The decisions are D-367 to D-394; where one disagrees with this page, the decision wins.

## Goal
A builder plans their stripboard (Veroboard) **in the app, before soldering**, guided by the circuit: every part the board needs, where each leg must connect, mistakes caught as they're made, and a board that is **checked against the circuit** before it goes in the build package. No PCB (the user, 2026-11-19).

## Why an editor (D-368)
Laying out the whole board automatically was tried first. Small circuits laid out well, but a ~40-part circuit didn't: a plain search found no fault-free TS808 or Rat, and a CP-SAT trial (OR-Tools) found a checked TS808 only in minutes on 8 cores, not the same twice. The tools builders use (VeroRoute, VeeCAD, DIY Layout Creator) don't lay out a board either: the builder places the parts and the tool shows what's unconnected, stops shorts and checks at the end. That is the shape here, with what they lack: no netlist import (the circuit is already open), the check free and in plain English, a changed circuit named rather than a broken board, and the board in the build package. Automatic layout is help, one *Lay it out for me* (D-413).

## The parts of it
- **The board model** (`solum/stripboard/board.py`, D-367): holes 0.1" apart, strips along the rows, cuts at holes, links down a column, off-board parts beside the board joined by wires; a board's plain form (`layout_from_data`, `layout_data`) is what the circuit file holds.
- **The footprints table** (`library/guides/footprints.yaml`, `footprints.py`, sourced): each board part's leg spacing and body, from the part's attributes in the schematic (a resistor's rating, a capacitor's kind and value, a transistor's package, a trimmer's style). A trimmer is the triangle kind (Bourns 3362P: legs 1 and 3 two holes apart, the wiper a hole back between them) unless set in line (Bourns 3296W), D-393. A surface-mount transistor goes on the board only on a TO-92 adapter (its *Mounting*; a JFET's legs D-S-G), D-392.
- **The check** (`check.py`, D-367): the board read back into nets and compared with `connect(circuit)`, every fault a sentence; placement faults (two things in a hole, a body over a leg, a leg the footprint doesn't allow, a link under a standing body). The **progress check** (D-368) is the same reading for a board in the making: unplaced parts are *to place*, not faults.
- **Guardrails, not routing rules** (P8, D-410, `STRIPBOARD-RULES-SPEC.md`): each part has a least leg span and no most; faults are what can't be built or isn't the circuit; a few things are warnings (two parts in a hole, a leg between a chip's rows, a link over a leg, touching bodies); a tap, a link under any body and the rest are allowed. The placement limits (D-367's, D-400), quiet links (D-402) and outputs away from inputs (D-404) are gone.
- **A decoupling cap's ground leg** (P6i4, D-400 amended): a single-supply chip's decoupling cap's ground leg within 4 holes of the chip's ground pin (V−) **measured along the copper**: along the strip with no cut between, and through a link by its length, the way the current flows (a cap on a ground strip close by but joined far round fails; the user). A warning only, not followed by the layout help (the search can't see the ground links the wiring puts down); the supply leg's own 2-hole rule is unchanged. A leg not yet joined to the pin isn't warned (the nets' check says so). **Split supplies** (a charge pump's ±9 V: V− isn't ground) are skipped: each supply's cap goes to ground, so the nearest ground copper always passes, and where the returns meet is another rule. On a DIP-8 the supply's cap sits by pin 8 and its ground leg lands on another strip, so the same 2-hole rule for the ground leg would flag nearly every chip: hence the looser reach.

## The circuit is the only source of parts (the user, 2026-11-20)
- The editor shows **only the circuit's parts**: the on-board ones `export.built_where` names (the parts list's split, D-203) go on the board; the off-board ones (pots, switches but DIP, jacks, the DC jack, the battery, the status LED) sit **whole, beside the board**, joined to it by **wires**. **The bypass comes only from the schematic** (D-385): the builder adds the True bypass block in the schematic and wires it in; its footswitch, LED and resistor are circuit parts like any other. No stock footswitch or status LED is offered (it risks a second bypass). **On the board / Off the board, per part** (D-385): right-click a placed part, its tray row or an off-board part to move it to the other side of the board's edge (a part with no footprint greyed, with why), or back to the parts list's place; kept with the board, followed by the parts list.
- **No part is added, removed or changed in the editor**, nor its value. A part's size follows its schematic attributes.
- The edits are placement only: move, turn, flip, stand up or lay down a part; add or remove a cut or a link; place an off-board part; draw, move or delete a wire (D-374, D-375).
- When the schematic changes (D-376): a value only, the board still matches; a new part appears in the tray; a deleted one is said in Warnings ("R7 is no longer in the circuit", one click clears them all); a rewired one shows its legs on the wrong nets, with where they should go.

## The Board view
*Schematic* and *Board* are two views of the same circuit (D-369, D-370).
- **Optional, never in the way**: one fixed **Board** button in the header, just before the circuit's name, starts a board and switches to it: **quiet** when the circuit has no board ("Lay out a stripboard for this circuit"), **marked** once a board is started, **highlighted** in the Board view, where clicking it again goes back. Never greyed. *Tools → Stripboard layout* does the same.
- **Starting a board**: the Board view opens on an empty board, the tray full; nothing is saved until the first thing is placed.
- **Ready means placeable**: the view opens whatever the state, and names each part that can't be placed yet (a capacitor with no type, a model with no package, a surface-mount model off its adapter); those stay in the tray.
- **Removing a board**: *Remove board* at the bottom of the board's Settings pane, one undo step.
- **The board canvas**, 2D, at real proportions, parts side by default.
- **The panes** (D-371): the result panes' column holds the board's own panes instead, through the same pane code under its own key: **Warnings**, **Schematic** (smaller, selection lit on both), **Nets** (each net *done*, *in pieces* or *shorted*; "18 of 24 nets done"), **Settings**; the **Tray** (the parts not yet placed, on-board and off-board; *Show placed (n)* lists those placed) takes the palette's place on the left. Back in the Schematic view the result panes return as they were.
- **Editor settings** (each remembered per viewer): *show values* (on), *what to place next* (on), *allow shorts while editing, shown red* (on; off refuses a move that makes a short), *auto-grow* (on), *see-through* (off), *mirror the copper side* (off, D-390), *ratsnest lines: all* (on), *highlight rails* (off), *off-board* (on, D-416).
- **Editing by hand** has since changed (`BOARD-EDITING-SPEC.md`, D-416 to D-419): a two-legged part is placed by two clicks, its marked end first, and its legs dragged one at a time; one lying flat may go across the grid; a body may be slid along its legs (schema v43); a link's end drags along its column, and a tap is made with *Tap here* and lifted with *Lift the tap*.

### Board size (D-372, D-373)
- **The board is what's on it**: the box around every leg, body, link end and pad. Around it the canvas shows a **margin of free holes** (3 each side) to place into; placing in the margin grows the board, and taking things off shrinks it back (only by the edge lines that edit emptied). The header line gives size in holes and mm, cuts and links ("22 × 14 holes (56 × 36 mm), 18 cuts, 9 links").
- **Auto-grow** on by default; off, the board stays its size and a placement past the edge is refused with a sentence.
- **By hand**: on the rulers, add or insert a column or strip, or remove an empty one; a part straddling the line stretches or squeezes when its footprint allows, else the change is refused naming it. **Trim** takes off the empty edge lines.
- **An empty board** opens at a size worked out from the tray (about two and a half times the holes the parts take, wider than tall).
- **No fixed or stock size**; one board per circuit (up to three since v52, `BOARDS-SPEC.md`, D-477).

### Off-board parts and wires (D-375, D-379, D-380, D-384)
- **Off-board parts are dragged in whole**: a pot with its three lugs, a toggle, a jack (T, S; TRS: T, R, S), the DC jack, the battery clip, the status LED, the footswitch, each drawn by type (a stomp switch as its square of lugs, poles across the top; toggles and rotaries their own shape). Where the schematic draws no jack for the guitar or the amp, there's no jack: a **tagged wire**, IN or OUT, from a strip's end (or the lug its net is on), the tag just past the board's edge; each supply no drawn part brings is a tagged wire too (9V, and one GND for the undrawn jacks' sleeves and the supply's ground), hollow until wired. A drawn jack's tip gets its IN or OUT tag, and the lug that brings ground (a drawn jack's sleeve, a battery's or DC jack's −) its GND tag, each inside the box over the lug's letter, which stays (D-510).
- **Wires** from a lug to a hole (its pad) or lug to lug; either end moved; a wire may be left loose (counted as still to do). Checked like the board: a wire on the wrong net is named at once.
- Wires bend round the board's edge in lanes and hop where they cross, never on top of each other nor right beside one another, never over another part's lug or along the rulers (D-389); a wire's middle runs can be moved by hand (kept), and *Route it for me* puts them back.
- **One click *Wire it for me***: every off-board part at its default spot (pots along the top in knob order, the input jack at the right, the output at the left, the footswitch below near the jacks), each lug wired to the free hole on its net's strip that a wire reaches most cheaply: round the board to the edge beside it, then in (D-389), so a wire crosses the board as little as it can.

### Drawing (D-378, D-390)
- Parts drawn as they look: resistor colour bands, an electrolytic's top with its − stripe, a diode's band, a TO-92's flat face, a chip's notch; each labelled by ref (and value while *show values* is on). Hovering a part names its legs.
- **Hide parts**: the copper side as seen from the parts side, not mirrored: strips, the holes used, cuts (the copper scraped away, D-395) and links. **Mirror** (beside See-through, off by default) turns it over as you hold the board to solder, with a short animation. Links are lavender on both sides. Since D-416 Hide parts and the back keep the off-board parts and their wires drawn (they're soldered on the copper side), and the *Off-board* setting hides them everywhere.

### Guidance as you edit (D-377)
- **A part's needs, leg by leg**: each leg's net and the pins it must reach, joined or not.
- **Marked holes** where a picked-up part's legs would join their nets; **ratsnest lines** from each placed leg to the pins of its net it doesn't reach yet.
- **Suggested cuts and links**, faded, one click to accept; never added behind the builder's back. A join no single link can make is said in Warnings.
- **What to place next**: following the signal, preferring a part whose nets are already on the board.
- **Mistakes named as they're made**: a short, a part the wrong way round (each leg is a named pin), a broken placement limit. Values aren't checked: the parts list carries them.
- **Bodies by their real outlines** (D-394): two touching between holes, or one hanging more than half a hole past the board's edge, is a **warning** saying what to do (move one; standing one taller is possible, but the user would rather not). The board still passes. Letting the builder decide each one (taller, bent, accepted with a note) is a later feature.

### Automatic help
- **Lay it out for me…** (the board's Settings pane, D-413) is the one automatic layout: it lays the whole board out afresh, wired and checked (`COMPACT-SPEC.md`), after a single confirmation that says what it replaces, that it can stop early and that the result is a draft; one undo step; its running window and review. Past 25 board parts it says a layout made for you will likely be larger than one laid out by hand. Start a board survives only as its starting board (D-387).
- **Tidy up, Fill the rest and the Layout dialog were removed** in P8 (D-413): tried on four published boards, Tidy up never made one smaller and scrambled them.

### Undo, saving, staleness (D-370, D-376, D-386)
- **The board is saved in the circuit file** (`Circuit.stripboard`, schema v35; since v52 one of up to three in `Circuit.boards`, D-477; v36 off-board parts and wires, v37 wire runs, v38 On / Off the board; v39 a transistor's adapter and a trimmer's style; v40 the builder's board notes and dismissed overlap warnings, D-398).
- **The board has its own undo history**: board edits change only `circuit.stripboard` (since v52, the board showing, each with its own history, D-477), schematic edits never touch it; Undo, Redo and History follow the view. The circuit is *Not saved* when either has changes; Save keeps both.
- **On every open and export the board is checked against the circuit as it now is.** A board that doesn't match is never packaged; the package index says why.

## In the build package (D-386)
The parts list's Hardware names the kept board: "Stripboard, 13 × 15 holes, cut to 33 × 38 mm, 0.1" pitch" (the board itself stays unsized, D-373; stock sheet sizes later, from makers' listings only).

`stripboard.pdf`: a line saying it's checked ("Every connection on this board matches the circuit (N nets)"); the cut list, the link list, the off-board wires numbered ("VR1 (Gain) lug 1 to F2"); the parts side with the off-board parts and wires, the copper side mirrored with its cuts and the copper side not mirrored, each labelled and filled onto its own sheet (D-390); then both sides of the board alone at real size on one A4 page, with a 25.4 mm line to check the print. Drawn by the browser's board canvas (D-205). No board kept: the package index's Ready to build notes "No stripboard layout kept"; a stale board is left out, the note saying what doesn't match. The generic wiring pages (D-209) stay.

## The starters (D-391)
**The starters ship without boards for now.** A builder lays one out with *Lay it out for me…* or by hand. An offline CP-SAT search tried in P6g made the small and medium starters' boards smaller than the published ones but the big ones larger, and the user chose to ship without them and make a better layout its own feature (in the app, a separate tool or a pure-Python search, decided after a spike). The BD-2 (Aion)'s surface-mount JFETs go on TO-92 adapters, as Aion's kit builds them (D-392), so it can be laid out like the rest; the Bluesbreaker (Aion)'s DIP switch goes on as one DIP part (D-397), so it can too.

**The benchmark** for that feature: published Tagboard Effects layouts, kept with their links in the acceptance files (`stripboard:`); the layouts are copyrighted drawings, so only the link and the counts are kept. Most drawings print their own size, cuts and links; the agent read and counted them, at the user's request (D-391; was a person, D-019).

| Starter | Published layout (Tagboard Effects) | Published: holes, cuts, links |
|---|---|---|
| TS808 | https://tagboardeffects.blogspot.com/2012/02/ibanez-ts808.html | 20 × 15, 17, 7 |
| ProCo Rat | https://tagboardeffects.blogspot.com/2012/01/proco-rat.html | 20 × 11, 15, 4 |
| Boss DS-1 | https://tagboardeffects.blogspot.com/2014/10/boss-ds-1-distortion.html | 22 × 17, 24, 10 |
| MXR Dyna Comp | https://tagboardeffects.blogspot.com/2012/07/mxr-dyna-comp.html | 18 × 15, 17, 8 |
| Marshall Bluesbreaker | https://tagboardeffects.blogspot.com/2012/02/marshall-bluesbreaker.html | 21 × 10, 19, 3 |
| Klon Centaur | https://tagboardeffects.blogspot.com/2012/02/klon-centaur.html ("Smaller") | 21 × 26, 32, 14 |
| Tone Bender MkII | https://tagboardeffects.blogspot.com/2012/02/sola-sound-tone-bender-professional.html ("smallest") | 15 × 9, 4, 1 |
| Dallas Rangemaster | https://tagboardeffects.blogspot.com/2014/02/dallas-rangemaster-pnp-negative-ground.html | 14 × 8, 9, 2 (with an ICL7660 ours doesn't need) |
| Big Muff Pi | https://tagboardeffects.blogspot.com/2012/06/ehx-73-rams-head-big-muff.html ('73 Ram's Head; ours the V3) | 19 × 17, 17, 5 |
| Fuzz Face | https://tagboardeffects.blogspot.com/2010/03/few-veros.html ("Fuzz Face PNP") | 20 × 9, 2, 1 |

## Out of scope
- A PCB, Gerbers, KiCad; perfboard and tagboard; drilling templates.
- Boards that hold the pots, or more than one board (several boards to choose from came in v52, `BOARDS-SPEC.md`; one build over two boards is still out); a check against the enclosure's size.
- Changing a part's footprint per part beyond a trimmer's style and a transistor's adapter (sizes follow the schematic's attributes); tantalums and inductors on the board (no footprint yet; DIP switches have one, D-397).
- **Export to the dedicated tools** (VeroRoute, VeeCAD, DIY Layout Creator): ours is a simple editor, an add-on, not meant to beat them. Later list.
- **A 3D viewer** of the kept board: later, if 2D falls short in use.
- The circuit's own off-board wiring drawing in the package, replacing the generic pages (D-209): the numbered wire list and the parts-side drawing carry it for now (D-386).
