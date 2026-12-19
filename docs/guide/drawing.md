# Drawing a circuit

## Placing parts

Drag a tile from the parts palette onto the sheet, or click a tile and then click where the part goes. Each tile's tooltip gives its key: press the key and click to place one (R resistor, C capacitor, P pot, T trimmer, S switch, D diode, E LED, Q transistor, J JFET, U dual op-amp, O single op-amp, I guitar in, A amp out, V DC source, H DC jack, Y battery, K charge pump, X text, W wire, G ground, L net label). Esc puts a part down without placing it.

- **Space** turns the selected part a quarter turn.
- **Drag** a part to move it; its wires follow and keep their bends. A straight wire grows or shrinks along its line, even where it was drawn in pieces; a bend pushed past the wire's far end is routed again, round the other wires.
- A part **dropped on a wire** sits on it in series: the wire is cut and joined to its two pins, even when the wire's ends meet the pins exactly. A wire you drew across a part's pins on purpose (a jumper) stays when you move or turn the part.
- **Del** deletes what's selected. IN and OUT can't be deleted: every circuit has one guitar input and one amp.

Every part gets a ref (designator) of its kind with the next free number: R1, C3, VR2 (pot), TR1 (trimmer), SW1, D1, LED1, Q1 (any transistor), IC1, BAT1, J1 (jack), L1 (inductor), PS1 (high-voltage module). The DC jack is always DC. A dual op-amp is placed as both halves and its power unit (IC1A, IC1B, IC1C), a dual triode (**Dual triode**, under **Tubes**) as its two triodes and its heater (V1A, V1B, V1C), and a switch with several poles as one part per pole (SW1A, SW1B…), all turned by one control.

## Wires

Pick the **Wire** tool (W). Picking a part, ground, a supply, text, **Net label** or **Insert block** puts it down again. Click to start, click again to add a bend, and click a pin, a label or another wire to finish. Wires make square bends, go around parts, and hop over wires they cross without joining them. A dot marks each junction, where wires join.

- **Drag a ball** on a wire's end to move that end.
- **Click a wire** to select all of it, through its bends, to its ends. **Drag a wire**, selected or not, to move the stretch you grabbed; what it connects stays connected. New wires come from the Wire tool, or a press on a pin, as below.
- A press on a pin's end, a label's point or a supply's point starts a new wire from there, whatever tool is picked.

**Loose ends.** A wire's end that meets nothing, and a pin connected to nothing, get a circle. An **open circle** says its net has no name: wire it, or give it a label. A **filled circle** says its net is named, by a label further along its wire or by IN's or OUT's own name (*in*, *out*), and the name is written beside it unless a label already shows it. Either way Problems still warns while it reaches nothing: a name joins only where the same name appears again. A pot's end and a switch's spare position may be left open, so they get no circle, as Problems doesn't warn about them.

### Jacks

IN and OUT each have a **plug point**: IN's in the middle of its circle, OUT's at the tip of its triangle. A jack's **T** plugs in there, so the drawing reads *the guitar plugs in here*: wire from J1's T to the point (the Wire tool's ring snaps to it, and the wire's end gets a dot), or drop J1 with its T on it. A plain click there still selects IN or OUT. It's the same node as the part's pin; nothing else changes electrically.

Only a jack's T may plug in. Any other wire, pin or label on a plug point is refused, and the sheet says *Only a jack's T plugs into the middle of IN. Wire other parts to IN's pin.* What a jack plugged in does when its cable comes out is in [Power](power.md#jacks-and-cables).

## Names for nets: labels, ground and supplies

A *net* is everything joined together. Wires join things you can see; a name joins things anywhere on the sheet.

- **Net label** (L): every label with the same name is one net. Use it for a reference voltage (`VREF`), a filtered supply (`V+F`) or to avoid a long wire. Double-click a label to rename it. Renaming it to a name another net already has asks first, saying which parts would be wired together: **Rename and join** makes them one net.
- **Ground** (G): every ground symbol is the net GND.
- **V+** and **V-**: every V+ bar is the same net, driven by the Power menu (see [Power](power.md)). Placing a V- bar adds a negative supply.

Labels, grounds and supplies drag by their symbol or their name. A V+, V− or ground dropped on a wire, or at its end, turns to point away from it, unless you turned it with Space first.

## Selecting, copying and undoing

- **Shift+drag** on empty space draws a box around what to select; Ctrl+Shift+drag adds to the selection. **Ctrl+click** (or Shift+click) adds or removes one thing. **Ctrl+A** selects everything.
- Dragging any selected part moves the whole selection.
- **Ctrl+C** copies, **Ctrl+V** pastes: the copy follows the pointer until you click where it goes. Pasting works across circuits; pasted parts are renumbered so no ref is used twice.
- An edit the app can't take (a wire on IN's plug point, say) is undone at once, and a bar over the foot of the sheet says why. It goes after a few seconds (not while the pointer is on it) or with its **×**.
- **Ctrl+Z** undoes, **Ctrl+Shift+Z** (or Ctrl+Y) redoes. Undo puts back the selection too, so an undone move leaves the moved things selected.
- **History** (in the header, or Edit → History…) lists every step since the circuit opened, newest first. Click one to go back, or forward, to it.
- **Ctrl+F** (Edit → Find part…) selects a part by its ref and brings it into view.

**Right-click** anything for what can be done to it (Edit, Rotate, Add note…, Delete, Copy, Paste), followed by every header menu.

## Moving around the sheet

Scroll to zoom, drag empty space to pan. The **+**, **−** and **Fit** buttons at the bottom right, and the View menu, do the same; Fit shows the whole circuit.

## Editing a part

Double-click a part, or select it and press **Enter**, to open its form. It opens on the first box after Ref (a resistor's value, a chip's model), its text selected, so you can type the new value straight away and press Enter. **Apply** (or Enter) keeps the changes; **Cancel** (or Esc) leaves it as it was. Every Apply is one step to undo.

- **Value**: type it the way it's written on a schematic: `4k7`, `22n`, `2M2`, `100p`, `4.7k` and `4700` all work, and `u` stands for `µ`. A value the part can't have (`4k7F` on a resistor, `10F` on a capacitor) is refused with the reason. The value is kept in its standard form: `100uf` becomes `100µ`.
- **Slide**: a slider over the standard values pedals use, the same range whatever the part's value: 10 Ω to 10 MΩ for a resistor, 10p to 470µ for a capacitor, 1k to 1M for a pot or trimmer (an inductor's runs from a tenth to ten times its value). The Frequency curve follows as you drag; letting go applies the value and runs again. It works on a sheet that can't be simulated yet, without the live curve.
- **Model**: for diodes, LEDs, transistors, op-amps and chips, the list of models in the library. See [Models](models.md).
- **ⓘ** at the top of a form says how to measure a value, what the datasheet's range is and the background, where a part has any.
- **Try** at the bottom compares several values or models at once. See [Frequency and knobs](frequency.md#trying-several-values).

Some forms have more:

- **Resistor**: its *Rating* in watts and its *Working voltage* in volts, both from its datasheet. Leave them empty for an ordinary pedal resistor: ¼ W is assumed, and the usual 200 V of a small (0204) metal film. On a high-voltage tube supply, every resistor needs one: Problems asks for it on any resistor with more than 60 V at an end, says what to buy, and **Use suggested ratings** fills it in from the voltages; the parts list gives it, or says it isn't set.
- **Capacitor**: its *Kind* (film, ceramic, C0G, electrolytic, bipolar electrolytic, tantalum) and *Rating* in volts. The kind doesn't change the simulation; it's for the build, the voltage check and the advice in Problems. Apply **electrolytic**, **bipolar** or **tantalum** with Rating empty and it's filled for the circuit's supply: the smallest rating sold with 20 % to spare (16 V on 9 V, 25 V on 18 V). A rating you type is kept; with no supply nothing is filled. To fill every capacitor at once, see [Use suggested ratings](problems.md#capacitor-ratings). An electrolytic also has **Leads**: *radial* (both at one end, the usual) or *axial* (one at each end), which only changes how it goes on a stripboard ([Stripboard](stripboard.md)) and its line in the parts list. Help → **Choosing capacitors…** says which kind goes where.
- **Pot and trimmer**: value, taper (A log, B linear, C reverse log, W centre-tap), *Rotation* (where its knob starts when the circuit opens) and a label, which names its knob ("VR1 Volume"). A pot can be *Dual*: two gangs on one shaft, drawn as VR1A and VR1B. A trimmer can hold a voltage instead of a rotation: see [Bias & headroom](bias-and-headroom.md#a-trimmer-with-a-target).
- **Transistor and JFET**: the model's typical gain, or your own unit's measured figures. See [Germanium transistors](germanium.md) for why that matters.
- **Switch**: its *Type*, from the toggles, push buttons, footswitches, DIP switches and rotary selectors that are sold, or **Custom…** for your own poles, throws and what each position joins. *Position* is where it starts; name the positions (Vintage, Thick) and the names show on its buttons in Knobs.
- **Inductor**: a wah inductor as one builder measured it (Fasel, Halo, the stock Cry Baby's…), a maker's power inductor for a boost converter, or **Your own values**. A choice fills the inductance, the **Wire resistance** and, for a power inductor, its **Current rating** and **Working voltage** from its sheet, with a note on the part under the choice. A boost converter's coil needs its current rating: Problems checks the pulses it carries against it ([Power](power.md#high-voltage-for-tubes)).
- **Dual triode** (V1A, V1B) and its **heater** (V1C): the model, one per tube (changing it changes all three), and each pin with its socket number and net. The heater's form says its two wirings (12.6 V across pins 4 and 5, or 6.3 V with 4 and 5 joined against 9) and what it draws. See [Tubes in pedals](tubes.md).
- **34063 boost** and **555 timer**: the model; what it does comes from the parts wired to it, as on the real board, and its **ⓘ** says which to draw (or drop in an *HV supply* block, which has them). **High-voltage module**: its output, **Set to** 100 to 230 V. See [High voltage for tubes](power.md#high-voltage-for-tubes).
- **Op-amps and chips**: the model (one per chip: changing it changes every half), and the pin numbers from the model's datasheet. The power pins are wired with labels like any pin; a single op-amp's offset and NC pins are drawn only when asked.
- **IN**: the pickup that loads the input (or *Buffered*, when nothing does), the guitar's volume pot, and a TS or TRS jack: IN's own, with its cable switch in Knobs, until a jack is drawn into it (then the box says *Drawn as J1*; see [Jacks and cables](power.md#jacks-and-cables)). A pickup is five boxes, **Coil R**, **Coil L**, **Coil C**, **Peak** and **Q**: type any three and the other two are worked out. See [Your own pickup](getting-audio.md#your-own-pickup). **OUT**: the amp's input impedance (1 MΩ to start).
- **Jack**: TS (tip, sleeve) or TRS (tip, ring, sleeve), and a label (*Input*, *Output*), which also names its cable switch in Knobs. See [Jacks and cables](power.md#jacks-and-cables).

View → **Capacitor types** writes each capacitor's kind under its value on the sheet.

## Text on the sheet

The **Text** tile (X) puts a box of text on the sheet: an optional bold title and the text. It's saved with the circuit. For notes about a part or a net, the Notes pane is usually better: see [Notes](notes.md).

## When the circuit can't run yet

A half-drawn circuit often can't be simulated: a net with no DC path to ground, a chip with no power. Run then says *Can't simulate yet:* and why, and Problems lists what to fix. A part joined by only one pin is left out of the simulation and named in Problems, and the rest still runs.
