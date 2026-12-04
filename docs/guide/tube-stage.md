# Shaping a tube gain stage

A how-to for designing or changing a triode gain stage: how to read what the app shows for one, then what each part around it does to the stage and to the pedal's sound, and why. It assumes [Tubes in pedals](tubes.md): what a plate, grid, cathode and grid leak are. The simulation's own details are in [Tube model study](tube-model-study.md).

## The stage used here

Every number on this page is from the app, on one stage: the King Nothing's second stage, which is also the core block **Gain stage · triode (high voltage)**. A 12AX7 triode on a 250 V supply:

- **R5 220k** plate resistor, from the supply to the plate;
- **R18 1k5** cathode resistor, with **C12 150n** across it (the bypass capacitor);
- **R12 470k** grid leak, with R6 470k before it halving the signal, and **R10 470k** grid stopper at the grid;
- **C6 22n** out, into **1M** (what follows: the King Nothing's pots, or the next grid's leak).

As drawn, the plate sits at 110 V with 0.63 mA through the tube, the grid 0.96 V below the cathode. From grid to plate it gains 34 dB at 1 kHz (about 50 times). The plate can swing 97 V up before the tube cuts off, and 64 V down before grid current starts.

To try these yourself, drop the block on a sheet with an **HV supply** block to feed its HT port (or open the King Nothing), click **V1B** and change one part at a time. Each change below is from the drawn stage, the rest left as it is; the gain is from the grid to the plate.

## Reading what the app shows

**Probe on the triode** (click it; see [Probing](probing.md#tubes-and-supplies)) gives the working point: the plate-to-cathode voltage (*Va*), the grid-to-cathode voltage (*Vgk*, below zero for a working stage), the plate and grid currents, gm, ra and μ, and its **Room up (to cut-off)** and **Room down (to grid current)** against how far the signal swings each way now.

![Probe on the King Nothing's V1B: its working point, the room each way, and its plate curves with the DC load line (solid) and the AC load line (dashed) through the working point](img/triode-probe.png)

Below them, the **plate curves**: the tube's plate current against its plate voltage, one curve for each grid voltage, labelled in volts from the cathode. The curve for this stage's bias is in colour, and two lines cross the curves:

- **The DC load line** (solid), from the supply on the voltage axis: every plate voltage and current the plate resistor and cathode resistor allow at DC. Where it meets the bias curve is the working point, the dot. A bigger plate resistor makes it flatter.
- **The AC load line** (dashed), through the dot: the same for the signal, where the plate resistor sits in parallel with whatever the output capacitor feeds. The signal swings along this line, one way to where it meets the bottom curve (cut-off), the other to where it meets the 0 V curve (grid current). Its slope is in the view's **Load lines** row (*DC 221 kΩ, AC 154 kΩ at 1 kHz*).

**Bias & headroom** (see [Triodes](bias-and-headroom.md#triodes)) shows the stage as a block on the chain with its own gain at each test tone, and its card's bar says where the plate sits between the two limits: *Centred at 118 V: 76.5 V of room up (to cut-off), 61.6 V down (to grid current)*. Its top line says which stage clips first and from which pick, which in a tube pedal is often a triode.

**Problems** says when a stage is outside where it can work: cut off, its grid above its cathode, no grid leak, a grid leak too large for the tube, or past its ratings (see [Problems](problems.md#tubes-and-high-voltage)).

## Plate resistor

The plate resistor is the load the tube's current works into. A bigger one turns the same change of current into a bigger change of voltage, so more gain, but drops more of the supply, so the plate sits lower and the current is smaller.

| Plate resistor | Plate at rest | Current | Gain at 1 kHz | Room up / down |
|---|---|---|---|---|
| 100k | 161 V | 0.87 mA | 31.6 dB | 73 V / 74 V |
| 220k (drawn) | 110 V | 0.63 mA | 34.1 dB | 97 V / 64 V |
| 470k | 64 V | 0.40 mA | 35.1 dB | 96 V / 43 V |

The gain grows less than the resistor: a triode's own ra sits in parallel with it, and the gain can't pass μ. On the plate curves a bigger resistor gives a flatter load line. The usual values run from 100k (clean, more current, more headroom) to 220k (more gain); past that the stage gains little more and its room down shrinks, so it reaches grid current sooner. At a starved plate the same rule holds with much smaller numbers.

## Cathode resistor and bias

The cathode resistor sets how far the grid sits below the cathode, so how hard the tube conducts at rest, and so where the plate sits between its two limits:

| Cathode resistor | Grid below cathode | Plate at rest | Room up (to cut-off) | Room down (to grid current) |
|---|---|---|---|---|
| 820 Ω (hotter) | 0.69 V | 91 V | 110 V | 46 V |
| 1k5 (drawn) | 0.96 V | 110 V | 97 V | 64 V |
| 2k7 | 1.36 V | 138 V | 77 V | 89 V |
| 4k7 (colder) | 1.78 V | 165 V | 58 V | 113 V |

**Hotter** (a smaller resistor) means more current and a lower plate: the stage reaches grid current first, as the grid rises to the cathode on the signal's peaks. **Colder** (a bigger resistor) means less current and a higher plate: it reaches cut-off first, on the troughs. Somewhere between, around 2k2 to 2k4 here, the two limits are about equal, the stage is centred, and it clips both ways at once.

What that does to the sound:

- **Off centre, one side clips first.** The wave is flattened on one side only, which adds **even harmonics** (the 2nd, 4th): a thicker, warmer sound, the one tube stages are known for. The Harmonics pane shows them; a stage far off centre is marked *lopsided* in Bias & headroom.
- **Centred, both sides clip together**: a more symmetrical clip, mostly **odd harmonics** (3rd, 5th), harder and more like a transistor fuzz.
- **The two limits don't clip alike.** Grid current comes on gradually and rounds the tops; it also charges the coupling capacitor before the grid, which shifts the bias colder as you play harder, so the stage compresses and recovers (a little *sag*). Cut-off is more abrupt.

Changing the cathode resistor barely changes the gain while it's bypassed (34.5 dB at 820 Ω, 33.6 dB at 4k7): it moves the clipping, not the level.

## Cathode bypass capacitor

Without a bypass capacitor the signal current through the cathode resistor lifts the cathode with the grid, working against it: negative feedback, which lowers the gain but makes the stage cleaner and steadier. The capacitor shorts the cathode resistor for the signal, removing that feedback for every frequency it passes.

| Bypass | 100 Hz | 1 kHz | 10 kHz |
|---|---|---|---|
| none | 31.8 dB | 31.8 dB | 31.8 dB |
| 150n (drawn) | 31.9 dB | 34.1 dB | 36.0 dB |
| 22µ | 36.1 dB | 36.1 dB | 36.1 dB |

A large one (10µ to 25µ, an electrolytic) gives full gain at every frequency. A small one gives full gain only to the treble: the gain rises from the unbypassed level to the full one across a band starting near 1 / (2π × Rk × C), about 700 Hz for 1k5 and 150n. That's a classic tool for a tight, bright stage that doesn't turn bass into mush when it clips, and builders change it to voice a stage: smaller for brighter and tighter, larger for fuller. The DC bias is the same in every case, since the capacitor passes no DC.

## Supply voltage

The supply sets the stage's whole scale: where the plate sits, how much current flows, and the room each way.

| Supply | Plate at rest | Current | μ | Gain at 1 kHz | Room up / down |
|---|---|---|---|---|---|
| 250 V (drawn) | 110 V | 0.63 mA | 96 | 34.1 dB | 97 V / 64 V |
| 150 V | 63 V | 0.39 mA | 92 | 33.3 dB | 60 V / 39 V |
| 24 V | 13 V | 0.05 mA | 33 | 23.7 dB | 7 V / 12 V |
| 12 V | 7.5 V | 0.02 mA | 25 | 19.2 dB | 3 V / 7 V |

Above about 100 V the gain hardly changes and the headroom grows with the supply: a high-voltage stage is clean until it's driven hard. On a starved plate the tube itself changes (its μ falls to a third), so the gain drops and the headroom shrinks to a few volts: the stage overdrives from an ordinary pick, softly and with compression. That's the trade between a starved-plate pedal and a high-voltage one ([Starved plate and high voltage](tubes.md#starved-plate-and-high-voltage)). Starved designs often use the 12AU7, whose low ra suits the small currents, and set the bias with a trimmer, because at those voltages one tube can differ from the next by half again.

## What the stage drives: the next grid leak or the load

The output capacitor joins the plate to whatever follows: the next stage's grid leak, a tone stack, a volume pot. For the signal that sits in parallel with the plate resistor, so the AC load line is steeper than the DC one:

| Load after C6 | AC load line | Gain at 1 kHz | Room up / down |
|---|---|---|---|
| 1M (drawn) | 154 kΩ | 34.1 dB | 97 V / 64 V |
| 220k | 102 kΩ | 32.1 dB | 64 V / 55 V |
| 100k | 70 kΩ | 29.6 dB | 43 V / 47 V |

A heavier load (a smaller resistance) takes gain and, more, headroom: the plate can't swing as far along the steeper line before it reaches a limit. That's why a tube stage feeds the next grid through a 470k or 1M leak, and why a tone stack or a low-value pot goes after a cathode follower (below), not straight on a plate.

## Grid stopper and Miller capacitance

A triode's grid has a little capacitance to its cathode and to its plate. The one to the plate counts many times over, because the plate swings the other way, the stage's gain times larger: the **Miller effect**. A 12AX7's 1.7 pF from grid to plate looks like about 85 pF at this stage's gain. With the grid stopper and whatever drives the grid, it makes a low-pass:

| Grid stopper (fully bypassed stage) | Top end down 3 dB at |
|---|---|
| 10k | above 20 kHz |
| 68k | about 21 kHz |
| 470k (drawn) | about 3.5 kHz |
| 1M | about 2.2 kHz |
| 470k with a 12AU7 | about 12.6 kHz |

Tools → **Calculators…** → **Miller capacitance** works the sum out for any tube, transistor or JFET ([Tools](tools.md#calculators)). A small stopper (1k to 68k) only keeps radio and oscillation out; a large one is a tone control, taking the fizz off a high-gain stage. The 12AU7's lower gain makes its Miller capacitance smaller, so the same stopper rolls off much higher. The Miller capacitance grows with the stage's gain, so a bypassed, high-gain stage is darker through a large stopper than an unbypassed one.

## The tube itself

The same stage with each tube (the model swapped in the triode's form):

| Tube | Plate at rest | Gain at 1 kHz | Room up / down |
|---|---|---|---|
| 12AX7 (drawn) | 110 V | 34.1 dB | 97 V / 64 V |
| 12AT7 | 64 V | 30.6 dB | 128 V / 49 V |
| 12AU7 | 36 V | 23.0 dB | 148 V / 22 V |

The 12AT7 and 12AU7 conduct more at the same bias, so the plate sits lower and grid current comes sooner; their stages are usually drawn with smaller plate resistors and larger cathode resistors to match. Change the resistors with the tube, and check Bias & headroom.

## Cathode follower

A cathode follower takes the signal from its cathode, its plate straight on the supply. It has no voltage gain (a little under one) but a low output impedance, so it can drive what would load a plate: a passive tone stack, which loses 15 to 20 dB and needs a stiff source, a volume pot, a cable. Fender's Bassman puts one between its second gain stage and the tone stack (the core block **Gain stage, cathode follower and tone stack · triode (Fender 5F6-A)**), and Merlin Blencowe's 12 V line stage ends with one (**Gain stage and cathode follower · triode, starved plate (Blencowe)**). Its grid is often joined straight to the gain stage's plate, so its cathode sits a volt or so above that plate: on a high-voltage supply that's far above the heater, which Problems checks (*Too much between heater and cathode*). Its part view and Bias & headroom judge it at the cathode (*Judged at: cathode (cathode follower)*).
