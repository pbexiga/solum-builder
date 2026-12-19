# Frequency and knobs

## The Frequency pane

The curve shows how much louder or quieter each frequency is at the probed point than at the guitar, in dB, with the knobs where they are now. It's the small-signal curve: what the circuit does to a quiet signal, before anything clips (the Scope and the Audio pane show clipping). Below 20 Hz and above 20 kHz, outside hearing, is shaded.

The output is always drawn; the probed point is drawn with it. Under the curve, its readings:

- **At 1 kHz**: the gain there.
- **Peak**: the highest point and its frequency.
- **Low −3 dB** and **High −3 dB**: where the curve has fallen 3 dB below its peak, on each side: the bass and treble corners of a simple band. On a curve with more than one bump these are "3 dB below the peak", not corners.
- **Dip**: the lowest point between two rises, if there is one (a mid scoop).

Probe a capacitor and the curve is drawn on each side of it, so you can see what it filters.

**Freeze** keeps a copy of the curve to compare against the next change; **Clear snapshot** removes it.

## Pinning a curve

**Pin**, on the pane's title, keeps the curve you care about on the plot while you click through other parts. It pins the net the selection's curve shows (the output with nothing selected); or right-click a wire or net label and choose **Pin frequency here**. The pinned net is drawn in copper as well as the rest: the output and the selection's curve stay as they are, and selecting parts, changing values, turning knobs and running again don't move it. The title says what's pinned (*pinned: q1e ×*).

![The TS808's clipping-stage input pinned, C3 selected, zoomed to 100 Hz – 5 kHz](img/frequency-pin.png)

One net is pinned at a time; pinning another moves the pin. The **×** or **Pin** again unpins. Deleting the net (a wire or part removed, its label renamed) unpins it, and a line under the tools says so; Undo brings the wire back but not the pin. Opening another circuit unpins too. Pinning isn't an edit: there's nothing to save or undo.

## Hiding a line

Click a line's name in the key under the plot (the selection's, the output's, the pinned net's or a Freeze snapshot) to hide it; click again to show it. A hidden line stays hidden as you select other parts, and every line comes back when you open another circuit. The level axis fits the lines you can see, and the box that follows the pointer lists them.

The readings under the plot are for the selection's curve; with it hidden, for the pinned net's; with neither showing, for the output's. They start with the net they're for.

## Zooming

Drag across the plot to zoom to that range of frequencies; the level axis fits what's in view. A plain click is still a click (Part influence ranks the parts there). **Reset zoom**, which shows the range (*Reset zoom 100 Hz – 5.01 kHz*), or a double-click on the plot goes back.

The zoom stays while you turn knobs, change values, run again, pin or freeze. It's only the view: the readings are still over 20 Hz – 20 kHz. It's off while Edit curve is on, and the pane and its large view each keep their own.

## Knobs & switches

Every pot and switch in the circuit gets a control here, named by its label ("Distortion", "Bypass mode"; set it in the part's form), with its ref on the right (*VR1 · 50 % · 100k A*), else by its ref alone. The guitar's volume, from the IN part, is a knob too: it comes first, with a line under it setting it apart from the pedal's own knobs and switches. Under its slider, a small line says which guitar is simulated: the pickup and cable (*Strat single coil, 3 m cable*) or *Buffered: no pickup load*. Click it to open the guitar input and change them. Fuzzes and other pedals with a low input start on a Strat, since the pickup is part of their sound; the rest start buffered.

![The Fuzz Face's Knobs & switches: Guitar volume at 100 % · 250k A with Strat single coil, 3 m cable under its slider, a line, then Fuzz, Volume and the Guitar cable switch](img/knobs-guitar.png)

- **Drag a knob**: the Frequency curve follows as you drag, solved in the browser, and the circuit runs again in full as soon as you pause: Probe, Scope and Bias & headroom follow. A take in the Audio pane is marked out of date until you render again.
- **Click a switch position**: the circuit runs again in that position. Hover a position to see what it joins (*1: A2–A1, B2–B1*).

**Trimmers (advanced)**, a closed fold at the bottom of the pane, has a knob for each trimmer, named by its label as a pot is (*Boost*), else its ref. Trimmers are set once inside the pedal, not played, so they're out of the way until you open it; turn one to hear and see what it does, as a knob. A trimmer its bias target sets has no slider, and says so: open it and remove the target to turn it here.

Turning a knob, a trimmer or a switch isn't an edit: there's nothing to save or undo, and the circuit opens next time where it was saved. **Use as opening positions**, under the knobs, makes where they are now the circuit's own, as one edit.

A switch's position names (Vintage, Thick) come from its form. A DC jack adds a **Power** switch (*Plugged in* or *Unplugged*, or *DC jack* or *Battery* with a battery on its lug), and a jack plugged into IN or OUT, or one whose ring switches something, adds a cable switch (*Input cable*: TS cable, TRS cable or Cable out); with no jack drawn into it, IN has its own (*Guitar cable*). Cable switches come after the pedal's own knobs and switches. A cable out doesn't stop the curve; only a pedal with no power has none, and the pane says why. See [Jacks and cables](power.md#jacks-and-cables) and [No power](power.md#no-power).

## The large view

**Expand**, on the pane's title, opens the Frequency pane over the sheet, with room for the layers. **Collapse** puts it back; Esc shrinks it to a bar at the bottom of the sheet.

![The large Frequency view with its layers](img/frequency-large.png)

## Layers

**Layers** adds marks and lists over the curve. The pane and its large view each remember their own.

- **Knees**: a dashed line at each corner frequency.
- **Peaks and dips**: a marker on each, with its frequency and level.
- **Knob ranges**: each knob turned end to end, and where it acts: *Tone: above 773 Hz, +12 / −4.2 dB, shelf*; *Distortion: 19.6 Hz–13.7 kHz, +13 / −5.5 dB, band*; *Level: barely changes this curve*. Turning a knob shades the band it acts on.
- **Part influence**: every part's value raised 10 %, ranked by how much it moves this curve, with what it moves (*moves the high knee (treble roll-off), 1.92 kHz → 1.83 kHz*). Click the curve to rank the parts at one frequency instead. Double-click a part in the list to change it in Edit curve.

Part influence is small-signal only: it shows filtering, not clipping. The live solver holds each stage's bias fixed, so a part tagged **sets bias** shows only its filtering here; for everything it does, use [Try several values](#trying-several-values) from its form, or [Bias & headroom](bias-and-headroom.md).

## Edit curve

In the large view, **Edit curve** lets you change the parts by moving the curve itself.

![Edit curve on the TS808](img/edit-curve.png)

**By curve**: each knee, peak and dip has a dot naming the part that moves it.

- **Drag a dot sideways** to move that knee or peak: it changes the part its row names (*Drag ↔*).
- **Shift+drag** moves a peak or dip up or down instead: it changes the parts in its *Shift-drag ↕* list together, each the way its arrow shows to raise it (the other way to lower it), so the peak keeps its place.
- Letting go applies the values and runs again. The faint line and dots are the curve as it was when you pressed Edit curve.
- A **double ring** is two handles close together (within 1/6 octave) sharing one dot: its label names both; a plain drag takes the one picked in the list, Shift+drag the one that can go up or down.
- A **faint dot** has nothing to move it that way.
- A knee is a handle only while the curve is a simple band. If a second bump appears, that point is a −3 dB point and not a corner, and its row says *not a corner now*. A peak that moves more than 1/3 octave on a curve with two or more peaks can be lost track of; its row says *lost*.
- **Whole curve** marks a part that changes the level an octave or more away about as much as at the peak: it acts like gain, raising everything, rather than making the peak stand out.

**By part**: the parts ranked by how much +10 % moves the curve. Click one to slide its value; letting go applies it.

Knobs and parts that set a bias are left out (Knob ranges and Try several values are for those). Changing the parts around a knob changes what the knob does over its whole turn, not just where it is now. On a drive or fuzz, raising a peak before the clipping means more gain into it: more clipping, not only louder.

Under the rows, **Changed** lists every part you've changed, with what it was; **↺** puts one back. **Keep changes** leaves the new values in (one step in History); **Discard changes** puts every value back. Until you choose, the view stays open.

## Trying several values

Every part form with a value or a model has a box at the bottom: *Compare resistances, overlaid on the plots (up to 5)*. Type up to five values (`22n, 47n, 100n`) or pick models, and press **Try**.

![Three values of C3 compared on the TS808](img/sweep.png)

Each value is a full simulation, bias and all, so this is the way to see what a part that sets a bias really does. The Frequency and Scope panes draw one line per value; the pane's title says what is compared (*C3: 3 values*), **at** picks which net to show (the pinned net, if there is one), and a table gives each value's DC, gain at 1 kHz and peaks. The Probe pane shows the part itself at each value, a column per value: a resistor's current and power, a transistor's voltages. Layers and Edit curve are off while a comparison is shown. **Clear sweep** ends it. The part's own value doesn't change.

Power → Custom… does the same for the supply voltage: *Compare supply voltages, overlaid on the plots (up to 5)*.
