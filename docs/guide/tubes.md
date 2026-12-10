# Tubes in pedals

A tube (a valve, in Britain) amplifies a signal as a transistor does, but with a beam of electrons in a vacuum instead of a piece of silicon. Pedals use small dual triodes: the 12AX7, 12AT7 and 12AU7, two amplifiers in one glass bottle. This page says what a tube's parts are, what the parts around it are for, why a tube on 9 or 12 V sounds different from one on 250 V, and how the app simulates it. [Shaping a tube gain stage](tube-stage.md) goes on from here: what each part does to the stage's gain, headroom and tone, with the numbers the app shows.

## What's inside

- **The heater** is a filament, like a light bulb's, that warms the cathode. A tube does nothing until it's hot: that's the glow, and the few seconds a tube amp takes to come on.
- **The cathode** is a small tube around the heater, coated so that when it's hot electrons boil off it.
- **The plate** (or anode) is the metal box around everything else, held at a positive voltage. It pulls the electrons across the vacuum: that flow is the plate current.
- **The grid** is a fine wire mesh between the cathode and the plate. Its voltage, against the cathode's, controls how many electrons get through: electrons carry a negative charge, so a grid more negative than the cathode pushes them back, and the more negative it is, the fewer slip through its gaps to the plate. A grid a little below the cathode lets a steady current through; a little lower and less gets through, a little higher and more does. A small change on the grid makes a large change in plate current, and the plate resistor turns that into a large change in voltage: the stage amplifies.

The grid works only while it's below the cathode. Once it rises above, it catches electrons itself: **grid current** flows, the grid stops controlling the stage and loads whatever drives it. Push it far enough the other way and no current gets through at all: the tube is **cut off**. Those are a triode's two limits, the edges of its headroom, as a transistor has saturation and cut-off.

A dual triode has two of these (each a **triode**: three working parts) sharing one heater. In the app it's the **Dual triode** tile, under **Tubes** on the palette, placed as three parts: **V1A** and **V1B**, the two triodes, and **V1C**, the heater. One model for all three: change it on one and the others follow. Each triode's pins are its socket's: V1A is pins 6 (plate), 7 (grid) and 8 (cathode), V1B is pins 1, 2 and 3, as KiCad and General Electric's sheet number them (some drawings, Beavis Audio's Valvecaster among them, letter the two the other way round). The heater is pins 4, 5 and 9.

## Three numbers: μ, gm and ra

A triode's part view (click it: see [Probing](probing.md#probing-a-part)) gives three numbers at its working point:

- **gm** (transconductance): how much the plate current changes for a volt on the grid, in mA per volt (shown as siemens). More gm, more gain from the same plate resistor.
- **ra** (plate resistance): how much the plate current changes with the plate's own voltage. It sits in parallel with the plate resistor, so a tube with a low ra (a 12AU7) can't make much gain however big the resistor.
- **μ** (amplification factor), gm × ra: the most gain the triode could ever give, with an infinite plate resistor. A 12AX7's sheet says 100, a 12AT7's 60, a 12AU7's 17. Real stages get a half to two-thirds of it.

At a pedal's low voltages all three change: μ falls to about a third of the sheet's (see below).

## The parts around a triode

A common-cathode gain stage, the usual tube stage, has the same handful of parts in nearly every pedal and amp:

- **Plate resistor** (100k to 470k), from the supply to the plate: the load the plate current works into, so it sets the gain and where the plate sits at rest.
- **Cathode resistor** (820 Ω to a few k), from the cathode to ground: the plate current through it lifts the cathode a volt or so above ground, and since the grid sits at ground, the grid ends up that far below the cathode. That's the stage's **bias**: how hard the tube conducts at rest. It's called *cathode bias*, or *self bias*, because the tube sets it with its own current.
- **Cathode bypass capacitor** (across the cathode resistor): without it, the signal on the cathode works against the grid and cuts the gain; with it, that feedback goes for every frequency the capacitor passes. Its size sets which ones: a small one boosts only the treble.
- **Grid leak** (usually 1M), from the grid to ground: holds the grid at ground for DC, so the bias comes out as above. Without it the grid has nothing to set its voltage, and the stage drifts (see [Leakage](#leakage) below).
- **Grid stopper** (1k to 470k), in series with the grid, right at its pin: with the tube's own input capacitance it makes a low-pass, which stops radio pick-up and oscillation and, when large, rolls off the treble.
- **Coupling capacitors**, in and out: they pass the signal and block the DC, since the plate sits at tens or hundreds of volts and the next grid must sit at ground. On a high-voltage supply they must be rated for it (630 V film is usual).

A **cathode follower** is the other stage you'll see: its plate straight on the supply and the signal taken from its cathode, which follows the grid. It has no voltage gain, but a low output impedance, so it can drive a tone stack, a volume pot or a cable, as an emitter follower does after a transistor. Fender's tone stack sits after one.

## Leakage

*Leakage* means a little current going where it isn't meant to, and it comes up in four ways around a tube:

- **Grid current.** Even with its grid below the cathode, a warm tube's grid catches a few electrons: a tiny current, nanoamps to microamps, more as the tube ages. It has to go somewhere.
- **The grid leak resistor** is that somewhere: the resistor from the grid to ground, named for what it does. The grid current flows through it and lifts or lowers the grid by a little, so it can't be too large: each tube's sheet gives the most the grid may see, and Problems warns past it (*Grid leak too large*). Starved-plate stages sometimes use the grid current on purpose, a large grid leak setting the bias with no cathode resistor (*grid-leak bias*): the Valvecaster's second stage and Blencowe's 12 V stage do.
- **A capacitor's leakage.** A coupling capacitor isn't a perfect insulator: a little DC creeps through it from the plate before it. With the next grid on a 1M leak, a few nanoamps through a leaky capacitor already move that grid, which is why tube circuits use film capacitors there, never electrolytics.
- **The simulation's tiny leaks.** A real tube's grid and plate always have some path to the cathode, however small. The model's equations have none, so a grid or plate left on capacitors alone would have no DC voltage at all and the simulator couldn't solve it. The app adds 1 TΩ (a million megohms) from each triode's grid and plate to its cathode: far too small to change any working circuit, but enough to give a floating pin a voltage, so Problems can name the fault (*Grid with no grid leak*) instead of the run failing.

## The heater

The heater is the part beginners forget, and it draws more current than the rest of a pedal put together. A 12AX7's, 12AT7's or 12AU7's heater is two halves, each made for 6.3 V, wired one of two ways:

- **12.6 V**: across pins 4 and 5, pin 9 left open. About 150 mA. This is the usual way in a pedal, run from a 12 V adapter.
- **6.3 V**: pins 4 and 5 joined, against pin 9. About 300 mA, from a regulator (an LM317 set to 6.3 V or so, as in the Archibald2022).

An **ECC88** (6DJ8, 6922) is different: its heater is one filament, 6.3 V at 365 mA across pins 4 and 5 only, and its pin 9 is the screen between its two triodes, not a centre tap. Its heater's form and part view say so, the wiring page calls pin 9 *screen*, and Problems warns of more than 6.3 V across it. Its two triodes sit on the same pins as a 12AX7's.

The heater's form says how it's wired and what it draws, and its part view gives its current, its power, the voltage on each half and, when it gets less than its rating, how far under it is (*Under-heated*). The Power chip's current and battery life include it: a tube pedal won't run long on a battery. Problems warns of a heater over its voltage (12 V across a heater wired for 6.3 V, say). An under-heated tube still works, with less gain, less headroom and a shorter life: the Valvecaster runs its 12.6 V heater on 9 V on purpose.

The heater also sits right inside the cathode, insulated by a thin coating. On a high-voltage supply a cathode can sit a long way above the heater (a cathode follower's at half the supply), and past the sheet's limit the coating breaks down: hum, then a short. Problems checks it (*Too much between heater and cathode*).

## Starved plate and high voltage

Tubes were made to run their plates at 100 to 300 V. Most tube pedals don't: they run them on 9 to 24 V, so-called **starved plate**, because high voltage needs a converter, careful building and care in handling. A starved tube still amplifies, but it's a different device:

| King Nothing's 12AX7 stage (220k plate, 1k5 cathode) | 250 V | 24 V | 12 V |
|---|---|---|---|
| Plate at rest | 110 V | 13 V | 7.5 V |
| Plate current | 0.63 mA | 0.05 mA | 0.02 mA |
| μ at that point | 96 | 33 | 25 |
| Gain from the grid at 1 kHz | 34 dB | 24 dB | 19 dB |
| Room up / down at the plate | 97 V / 64 V | 7 V / 12 V | 3 V / 7 V |

(From the app, with each supply; see [Shaping a tube gain stage](tube-stage.md) for the stage.)

So a starved tube has far less gain and only a few volts of headroom, its limits close on both sides. It clips from a moderate pick, softly and often unevenly, as its curves bend long before they end, and the grid current that starts as the grid nears the cathode rounds the tops and shifts the bias as you play harder, a compression players hear as *sag*. That's the starved-plate sound: warm, compressed, easily overdriven, and nothing like a 250 V stage's clean headroom, which clips only when pushed hard. Neither is a fake of the other; they're two ways of using the same tube.

**High voltage** in a pedal comes from a boost converter inside it, taking a 9 or 12 V adapter up to 200 to 300 V (the *HV supply* blocks, and the King Nothing and Black Eye starters), or a ready-made module (see [Power](power.md#high-voltage-for-tubes)). It's **dangerous**: above 60 V DC a voltage can drive a shock current through your body, and a tube's supply can stop a heart. Its capacitors stay charged after the power is off. Whenever a circuit has more than 60 V on it, a banner above the results says so and what to do, and Problems checks the bleeder resistors, the parts' voltage ratings and the board's spacing (see [Problems](problems.md#tubes-and-high-voltage)). Build one only if you know how to work on high voltage safely.

![The King Nothing open, its second stage probed: the banner above the results says This circuit has 265 V on HT: dangerous to touch, and what to do](img/tube-probe.png)

## How the app simulates a tube

Each tube's model is a set of equations for its plate and grid current as the grid and plate voltages change, fitted to that tube's datasheet curves at high voltage and to measured curves at low voltage. One set of equations couldn't fit both: tubes behave too differently on 9 V and on 250 V. So each model has two sets and hands over smoothly from one to the other as the plate voltage rises: a starved stage runs on the low-voltage set, a 250 V stage on the high-voltage one, and a stage swinging through both moves from one to the other with no jump.

What to keep in mind:

- **Tubes vary**, more than transistors: two 12AX7s from one box can differ by half again in plate resistance at low voltage. The model is an average tube. Real starved-plate designs set the bias with a trimmer for this reason, by ear or to a plate voltage, and so does the app ([A trimmer with a target](bias-and-headroom.md#a-trimmer-with-a-target)).
- **Between 10 and 60 V** on the plate the model rests on few measured points, so it's least certain there.
- **Grid current** was measured at one plate voltage, and the model keeps it the same at others.
- **The heater** isn't simulated as warming anything: an under-heated tube's lost gain isn't in the model, only the warning.

[Tube model study](tube-model-study.md) has the equations, every fitted number, the data, how far off each tube is and the checks.

## Bringing your own tube model

The app comes with the 12AX7, 12AT7, 12AU7 and ECC88, each fitted down to a few volts. For another tube (a 12AY7, a 5751, a 6N1P) or a published model you trust, Tools → **Add a model** takes a triode `.subckt` (plate, grid, cathode), Koren's and most others: you say its socket, its sheet's ratings and where to check it ([Adding a model](models.md#bringing-your-own-tube-model)).

A published model is usually fitted at amp voltages only, and real triodes behave differently on a starved plate. It's trusted from the plate voltage it was checked at, and a stage below that gets a warning in Problems (*Tube below where its model holds*). For a starved-plate pedal, a model fitted to the tube's datasheet and to low-voltage curves is better: that's what the `fit-model` skill does, with an AI agent, from the tube's datasheet.

## Where to go next

- [Shaping a tube gain stage](tube-stage.md): each part's effect, with numbers.
- [Probing](probing.md#tubes-and-supplies): the triode's plate curves and load lines, and the heater's view.
- [Bias & headroom](bias-and-headroom.md#triodes): a triode's room, up to cut-off and down to grid current.
- [What comes with the app](whats-included.md): the tube starters (Valvecaster, Archibald2022, King Nothing, Black Eye) and blocks.
