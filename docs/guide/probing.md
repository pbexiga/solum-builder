# Probing

Click any wire or part to probe it. The Probe, Scope, Harmonics and Frequency panes then show that point. Every number comes from a real simulation of the whole circuit (ngspice), run when you press **▶ Run** or, with **Auto-run** on, after every change.

With nothing selected (a circuit just opened, or a click on empty sheet), Probe shows the amp: its input's net and DC voltage, what the pedal hands on. The amp isn't selected then: Space, Delete and Copy leave it alone.

When the circuit has changed since the last run, a line at the top of the panes says so: *The circuit changed since these results*.

## The test signal

The Probe, Scope and Harmonics panes play a steady **200 Hz** sine at the guitar input, at one of three levels, the **pick levels**:

| Pick | Peak at the guitar | Like |
|---|---|---|
| Soft | 0.1 V | a single coil played lightly |
| Medium | 0.3 V | a humbucker played normally |
| Hard | 1 V | picking hard |

Choose the level with the Soft / Medium / Hard buttons in the Scope pane.

## Probing a net

Click a wire (or a row in the DC pane, or a pin in a part's Probe view). Probe shows the net's name and, beside it, the circuit's output for comparison:

![Probe on the TS808's VREF net, beside the output](img/probe-net.png)

- **DC**: its voltage to ground with no signal.
- **Gain vs input**: how much louder than the guitar it is, in dB.
- **Polarity**: *same* or *inverted* against the guitar.
- **Peak +** and **Peak −**: how far the signal swings each way.
- **Clipping**: clean, light, moderate or heavy, and **THD (2nd–8th)**: how much of the signal is harmonics, in %.
- **Asymmetry**: how lopsided the two peaks are.
- **Impedance**: what the net looks like from outside at 1 kHz: low on a supply or an op-amp's output, high on a pot's wiper.

A net with a note (see [Notes](notes.md)) shows it under its name. A net with no name of its own is called after a pin on it: `Q1.B` is the net on Q1's base.

## Probing a part

Click a part's body. Probe shows what matters for that kind of part:

- **Resistor**: the voltage across it, the current, the power, and its rating.
- **Capacitor**: the DC across it and its rating; what it does with the parts around it (a note like *With R4, a high-pass in the feedback leg (about 720 Hz)*). The Frequency pane shows the curve on each side of it.
- **Pot**: its rotation and taper, and the resistance each side of the wiper.
- **Diode**: the DC across it and through it, how far the signal swings across it, and its I-V curve with that swing drawn on it.
- **Transistor**: NPN or PNP, Vbe, Vce, Ic, Ib and β; where it's judged from (the collector, or the emitter for a follower); and its **room up** and **room down**: how far its output can swing each way before it runs out, against how far it swings now. A curve of collector current against Vbe marks its working point.
- **JFET and MOSFET**: Vgs, Vds and Id, judged at the drain (or the source for a follower), its room up and down, and a curve of drain current against Vgs.
- **Op-amp**: its output's DC, its supply, its inputs (and whether they stay inside the datasheet's input range), and its room up and down.
- **Regulator**: its output voltage, the current it delivers, and its **Heat** against what its package sheds in free air (*774 mW of 625 mW (124 %)*), flagged past half: see [Charge pumps and regulators](power.md#charge-pumps-and-regulators).
- **Triode, heater, boost converter, 555 timer, high-voltage module**: see [Tubes and supplies](#tubes-and-supplies), below.

A part with a model (a diode, LED, transistor, JFET, MOSFET, op-amp, OTA, 4049 or triode) has **Characteristics…** in its view: its model's own curves, as its datasheet draws them (see [Characteristics](models.md#characteristics)).

Every part's view ends with its pins: which net each is on and its DC. Click a pin's row to probe that net. A chip's pins are listed by their number on the chip, as you count them on the one in your hand (*3 (+)*, under *Pin, 8-pin DIP*). The list follows the drawing as soon as you change it (a pin drawn or a wire moved), and a pin's DC comes back with the next run.

With [no power](power.md#no-power), Probe says *No readings.* and why, and its pins have no DC.

## Tubes and supplies

**A triode** (V1A or V1B of a dual triode) shows its plate-to-cathode voltage (**Va**), its grid-to-cathode voltage (**Vgk**: below zero in a working stage), the plate current **Ia** and grid current **Ig**, **gm**, **ra** and **μ** (gm × ra) at its working point, its **Load lines** (*DC 221 kΩ, AC 154 kΩ at 1 kHz*), where it's judged from (the plate, or the cathode for a cathode follower), and its room up (*to cut-off*) and down (*to grid current*) against how far it swings now. Under them are its **plate curves**: plate current against plate voltage, one curve per grid voltage (labelled in volts from the cathode), the one at this bias in colour. The solid line is the DC load line, through the working point (the dot); the dashed one is the AC load line at 1 kHz, along which the signal swings, up to cut-off and down to grid current. [Shaping a tube gain stage](tube-stage.md) says how to read them and what each part changes.

![Probe on a 12AX7 triode: Va, Vgk, the currents, gm, ra and μ, its load lines and room, and its plate curves](img/triode-probe.png)

**A heater** (V1C) shows the current it draws, its power, the voltage across each half (**F1 to CT**, **CT to F2**), what it's rated for, and **Under-heated** when it gets less than that. The Power chip's current includes it. See [The heater](tubes.md#the-heater).

**A boost converter** (MC34063A) shows its **Output** against what its divider sets (*301 V (set to 300 V)*), the **Load** it carries against the most it can hold there (*699 µA; holds up to 21.6 mA at 300 V from 12 V*), the **Input current** it draws from the supply, the **Ripple**: the size and rate of the bursts a real board fires in when run lightly (*about 1.2 V at 450 Hz to 1.15 kHz*), and how much of them reaches the pedal's output (**At your output**; with no amp drawn it asks for one). The simulation runs the chip's average, so the output is steady and the bursts are a figure, not a trace. **A 555 timer** run as a boost's driver shows its output and load the same way, its pin 5 (**CV**: pulled below two-thirds of its supply while the feedback holds the output), the input current (and the chip's own), its **Switching** (*on 4.47 µs each cycle at 65.1 kHz; the coil peaks at 511 mA*) and its ripple: steady and above hearing, with no bursts. **A high-voltage module** (NCH6300HV) shows its output against its setting, its load against the most it gives, its input current and whether **SHDN** turns it on. A boost or module wired in a way the app can't simulate says what's wrong in a **Wiring** row instead. See [High voltage for tubes](power.md#high-voltage-for-tubes).

## Scope

The waveform at the probed net, over a few cycles of the 200 Hz tone. The guitar's signal is drawn faintly behind it, scaled to the same height, so you can see the shape change: flattened tops are clipping, a lopsided wave is a stage biased off centre.

**Freeze** keeps a copy of the trace to compare against the next change; **Clear snapshot** removes it.

## Harmonics

The overtones the circuit adds to the 200 Hz tone, at the Scope's pick level, measured at the probed net. Each bar is how far that harmonic sits below the tone itself: 2 is 400 Hz, 3 is 600 Hz, and so on. Even and odd harmonics are coloured apart: even ones (2nd, 4th) come from lopsided clipping and sound warmer; odd ones (3rd, 5th) come from symmetrical clipping and sound harder. A clean circuit has none worth seeing.

## DC

The DC pane lists every net's voltage at the last run, the supplies and the guitar's and amp's nets first. Click a row to probe that net. It starts folded.

## On the sheet: the View menu

- **DC voltages on schematic** writes each net's DC voltage on the drawing.
- **Impedance in and out** shows, at 1 kHz, what the pedal's input looks like to the guitar (Zin) and its output to the amp (Zout), and what that loading does: the level lost (or gained) at the input against the guitar unloaded, the pickup's resonant peak straight into the amp and into the pedal, and the level the amp gets.
- **Capacitor types** writes each capacitor's kind under its value.
- **Problem marks** marks each problem on the drawing, coloured by how serious it is; hover one for its message, click it to open it in Problems. See [Problems](problems.md). On the stripboard it marks where two parts' bodies touch ([Stripboard](stripboard.md#bodies-that-touch)).
- **Grid** shows the dots: one on every point a part or wire snaps to. Zoomed far out, where they'd crowd together, they fade away.

![The TS808 with DC voltages, impedance and capacitor types shown](img/view-overlays.png)

## When a result can't be trusted

A frequency curve is drawn for small signals around the circuit's resting point. If a stage is stuck (an op-amp at a supply, a transistor fully on or off), the curve is meaningless. The Frequency pane then greys it and says so above it: *This curve doesn't show what the circuit does*, which stage is stuck, and to fix the bias first. Problems names the stage.
