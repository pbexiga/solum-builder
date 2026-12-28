# How solum-engine works

A guide to what is in the engine and why, for someone who wants to understand it, change it or judge it. The code is described file by file in the [README](../README.md); how to call it is in [Using it in your own application](using-it.md).

## The problem

A SPICE simulator such as ngspice can work out what almost any circuit does, but it takes as long as it needs: it picks its own time steps and tries again when one goes badly. Live audio can't wait. At 48 kHz a sample is due every 21 millionths of a second, whatever the guitar is doing.

Most amp and pedal plugins get there by simplifying one circuit by hand, or by training a neural network on recordings of it. solum-engine does neither. It takes **any circuit made of the parts it knows** and solves the whole of it, every sample. Nothing in it is written or tuned for a particular pedal.

## From a drawing to sound

1. **A list of elements comes in**: resistors, capacitors, transistors, op-amps, each with its nodes and values. Solum Builder makes the list from its netlist; anything else can too.
2. **The linear part becomes one matrix.** Capacitors and inductors are replaced by a resistor and a remembered current (the *trapezoidal rule*), so at each sample the linear circuit is only resistors and sources. That matrix is solved once, when the engine is made.
3. **The nonlinear parts become ports.** A diode is one port, a transistor two. A Big Muff has about ten ports, a Tube Screamer nine, a BD-2 thirty. What each port sees of the rest of the circuit comes from step 2, so the only thing left to solve is how the ports' volts and currents agree.
4. **The operating point is found**: the circuit powered up with no signal, the supply raised in steps, the answer checked on the whole circuit.
5. **Each sample**, the ports are solved, then the capacitors' memories and the output follow by one multiplication.

This is known as nodal state-space or the *DK method*, a known one in the literature on virtual analog modelling.

## The technologies

| What | Why it's here |
|---|---|
| **C++20**, behind a **plain C interface** | Fast, runs everywhere, and any language can call it. |
| **Nodal state-space (DK)** | Works from any drawing. The main alternative, wave digital filters, is cheaper for simple circuits but needs the same matrix and solver for the rest. |
| **Newton's method**, with junction limiting | Solves the ports. Usual playing takes one or two steps a sample. A sample that needs more than three is taken again in finer time steps, and one that still can't be solved in stages. When a port counts as solved goes by how sharply its part bends there. |
| **Eigen 3.4** | Matrix arithmetic when an engine is made or a knob turns. Headers only, so there is nothing to install beside the engine. |
| **SIMD** (AVX2, SSE2, NEON) through the compiler's own vectors | Four numbers at a time from one source, with our own exponential and logarithm. |
| **SPICE's own device equations** | Gummel-Poon transistors, Shichman-Hodges JFETs, ngspice's VDMOS for MOSFETs, Dempwolf triodes, op-amps from their macromodels, OTAs from their input pair's. The same cards ngspice uses. |
| **2x oversampling and a warp filter** | Clipping makes harmonics that would fold back as noise, and a finite rate dulls the treble. |

## Decisions worth knowing

**ngspice is the judge.** The engine isn't tuned by ear or to published figures. It is compared with ngspice playing the same circuit, small signals and loud ones.

**The inverse is carried from sample to sample.** Newton's method normally solves a set of equations at every step. Here the solution's inverse is kept, and only the devices whose behaviour has moved noticeably are put right in it. That halved the cost of the largest pedal. The test for "noticeably" counts the feedback loops around each device: an earlier version that didn't went wrong in high-gain circuits.

**Op-amps split a circuit.** An op-amp's output doesn't feel what it drives, so the engine finds by itself where a pedal falls into separate blocks and solves them in signal order. A maker's macromodel keeps its second stage, compensation capacitor and clamps, so it winds up against a rail and takes as long to come back as it does in ngspice.

**Junctions go straight to their knee.** SPICE's classic way of stopping a diode's exponential from exploding creeps up on the answer. A real-time engine can't afford the steps, so it jumps to the voltage where the junction would start to conduct in that circuit.

**The treble is put back by a small filter, not by a higher rate.** The trapezoidal rule squeezes high frequencies: a Big Muff came out up to 6.6 dB low at 20 kHz. Running faster fixes that at several times the cost. Instead the engine works out its own response at 16 times the rate and makes a 32-tap filter of the difference, which brings the same Big Muff within 0.03 dB. It has to follow the knobs. It is right for a small signal only: a circuit that clips doesn't lose that treble, and there the filter made a clipped wave's corners overshoot, a Big Muff's by half. So the engine watches how far each part's slope is from where it usually stands (`strain`), and the filter lets go while the circuit is driven hard.

**The operating point is polished on the whole circuit.** Behind a supply's protection diode, the short equations used for each sample lose digits, and one fuzz came to rest tens of millivolts off. A last correction on the full equations fixes it. It isn't needed for every sample.

**Hard samples are taken in finer steps.** When a diode opens or an op-amp slews within a sample, the instant matters, and a whole sample can't hold it. A sample Newton can't solve in three steps is taken again in up to eight parts, at about 768 kHz. Only those samples pay for it, and what they may spend is bounded.

**A large transistor's charge moves.** Junction capacitances are taken where the circuit rests. For silicon's few picofarads that is enough. A germanium transistor's hundreds bend a Fuzz Face's treble as they move, so a transistor given its capacitances' own numbers follows them.

**Supply chips are averages, and then straight lines.** See "Charge pumps and other supply chips" below.

**An OTA is its bias current, shared out.** A transconductance amplifier takes a current into its bias pin, and its inputs decide how much of it reaches the output. So it needs two ports, one for the inputs and one for the pin, and every other current it makes is a share of those. The bias current moves freely while playing, which is how a compressor turns itself down.

**A MOSFET stops at its threshold.** Its current bends where either end of its channel crosses the gate's threshold, and it is nearly straight on both sides. In a chain of CMOS inverters with little feedback, Newton's method jumped from one side to the other and back. Now a step that would cross the bend stops on it, as one does at the middle of an op-amp's input curve. The capacitance from its drain to its gate moves with the signal: held still, a small MOSFET behind 470k came out 2.9 dB wrong. A CMOS inverter is two MOSFETs and its input's protection diode.

**Nearly straight parts are solved loosely.** Newton's error after a step goes by the square of that step over the volts a part's curve bends in. A diode bends within 26 millivolts, a triode's plate over many volts. So a plate may still move twenty times as far as a diode when the sample is called solved, and the error left is no larger. Polishing plates as finely as diodes was a large part of what a tube pedal cost.

**A half-solved sample is never played on from.** Newton's method can circle around the answer instead of reaching it: a 3 kHz sine at 5 V does that to a BD-2. The engine used to carry on from wherever the 12th step had got to, each wrong sample spoiling the next, and three volts became thousands. Now it goes back to the last sample it solved and moves the input to the new one in stages, half as long each time one fails. No starter pedal is left with an unsolved sample at 5 V, at any corner of its knobs, and the hardest blocks cost no more than before.

**Capacitors across a junction cost nothing extra.** Every transistor and most diodes carry one or two small capacitors straight across their ports. The solver works out a port's volts anyway, so such a capacitor's next state is one multiplication, and it needs no row or column in the big matrix. On a BD-2 that takes 28 of 57 states out, on the Aion's 26 of 56.

**The small drift is always counted.** The carried inverse follows a slope only when it has moved by a tenth. What the rest has drifted by goes into each step as a correction, however small, and on a sample's last step up to twice more, for what the drift does to its own correction, unless that is worth less than 10 microvolts. Volts and currents are corrected together: put right on one side only, a circuit with much gain amplified the difference and couldn't be solved. Before this, a compressor's faint even harmonics came out up to 1.8 dB wrong at some levels, and a BD-2's note, dying away, was for a moment only 20 dB clear of the error.

**Four at a time, everywhere it counts,** or two on a processor that takes two: a compiler keeps a wider vector in memory, not in registers, which cost the plain build a third. Matrix products keep their sums in registers from the first column to the last, up to eight corrections go into the inverse in one pass, a transistor's four slopes are stored side by side, and a device's two ports always start on an even number so that a pair is never split. A transistor's knee, a power near 1, is a short series and not a logarithm and an exponential. The exponents its cards need are worked out once, when the engine is made.

**It fails safely.** A sample that still can't be solved is skipped: the circuit stands still for it. The work is bounded too, at 24 steps a sample averaged over 128, so a hopeless circuit can't take the processor with it. When more than a millisecond of samples close together went unsolved, **the output is muted**: it fades out in 2 ms, and opens again a quarter of a second after the last trouble. If a value runs away or a NaN comes in, the engine goes back to rest and mutes at once. The mute goes by the solver failing, never by how loud the sound is.

**Rest means rest.** After `solum_engine_rest` the same input gives the same output, to the last bit, whatever was played before. It didn't always: a counter and one of the carried inverses were left as they stood. That is only rounding, but a hard sample can go one way or the other on it, and a tube preamp's note then differed by a thousandth of its peak.

**Any node can be listened to, while it plays.** The volts of every node named when the engine was made are kept as a row of the matrix each, and only the rows of those listened to are worked out. So a scope can move from node to node with no new engine, and the sound isn't interrupted.

**Two builds for PCs.** The AVX2 build costs about a third as much, and an old processor can't run it. So both exist, and the plain one says which to load.

The record of each choice, with its measurements and what was turned down, is in Solum Builder's `docs/DECISIONS.md` (D-1001 to D-1018, D-1020 to D-1022).

## Charge pumps and other supply chips

A charge pump, a boost converter or a 555 driving one switches thousands of times a second. At 96,000 samples a second there are only four samples to a 25 kHz cycle, too few to follow it, and what reaches the sound is nearly all in the average. So the engine never sees the switching. It gets there in two steps, both before it plays.

**1. Solum Builder's netlist has each chip as its average**, a few formulas from the maker's sheet and the parts drawn around it. A charge pump moves a parcel of charge from one capacitor to another each cycle. Over many cycles that is the same as a voltage behind a resistance:

| | Its output, unloaded | The resistance behind it | What it draws |
|---|---|---|---|
| **Doubler** (9 V to 18 V) | 2 x in, less the chip's own drop, through a copy of the drawn diode D1 | the sheet's, corrected for the drawn pump capacitor: `r_out - 1/(f x sheet's C) + 1/(f x drawn C)` | twice its output current, and its own idle current |
| **Inverter** (9 V to -9 V) | -in, plus the drop | the same | its output current, and its own idle current |
| **Both at once** (a Klon) | the two above | one for each path | both, and one idle current |

`f` is the chip's pump frequency, its boosted one when pin 1 is wired for it. So a smaller pump capacitor or a slower chip makes a softer supply, as on a real board. **A regulator** is its rated output, moved a little by its input, never above the input less its dropout, behind its output resistance. **A boost** gives what its inductor can carry each cycle while its feedback pin is under the threshold, and draws that power over its efficiency.

**2. The engine gets the straight line those formulas are where the circuit rests:** fixed currents, resistors, and currents that follow another node's volts (`G`). A pump's formulas are straight already, so nothing is lost there; only its diode bends, and the engine plays that as a diode. A regulator's and a boost's are straight only around that point.

**What this keeps:** the supply's level, its sag when a stage draws more, the way that reaches the other stages, and what the drawn reservoir capacitors do about it. They are ngspice's averaged ones within 0.1 dB from 20 Hz to 20 kHz.

**What it leaves out:** the pump's whine. A slow one (a TC1044S without its boost runs at 5 kHz) can be heard in a real pedal, and a render in Solum Builder with the pump's ripple turned on has it. Also a chip asked for more than it can give, and a regulator that falls into dropout while playing.

**What it costs:** next to nothing, a diode's port for a doubler.

## What it can't do

- **Parts it doesn't know:** 555 timers that oscillate, analog delay chips, MOSFET cards other than VDMOS.
- **A supply chip that runs out.** It is a straight line around where the circuit rests, so it doesn't stop at the most it can give, and a regulator doesn't fall out of regulation while playing.
- **Signals no guitar gives.** A hundred volts into a triode's grid, or 5 V of steady 10 kHz into a high-voltage tube preamp, can need more steps than a sample may have, and the output is muted.
- **An OTA's inputs outside their range** shut a real one off, and not here. Its output resistance, its swing and what its inputs draw are those at its bias current at rest.
- **A pin fed by an ideal current source and nothing else** leaves the solver a node with no resistance to work from, and it can fail there. A transistor's collector in its place is fine.
- **A CMOS inverter's output pushed past its supply** from outside is stopped by its body diodes in a real chip, and not here. Its own transistors can't take it there: a two-stage overdrive's outputs stay within 0.06 V of the supply even with 20 V at its input.
- **An op-amp's input driven past its own supply** conducts in a real chip, and not here. None of the pedals tested gets there, even with 5 V from the guitar.
- **Loud treble is the hardest.** At the rate it plays at, the original Fuzz War is still up to 12 % off ngspice (squared error) at 3 kHz with its knobs up; ngspice itself needs steps of under a microsecond there.
- **Op-amps are simplified:** a second pole near 10 MHz and a supply that sags under the op-amp's own current are left out.
- **Junction capacitances are fixed** at their value at rest, but for large transistors and a MOSFET's drain to gate.
- **At most 64 ports.**
- **A knob rebuilds a matrix**: 4 to 8 microseconds for most pedals, 13 to 15 for a BD-2.
- **The builds agree to rounding, not to the bit.** The two for PCs, a Mac's and the browser's round differently, and now and then a hard sample goes another way: a thousandth or two of the peak on the Black Eye.
- **Only nodes can be listened to**, not the current through a part. A resistor's follows from the volts at its two ends.

## What it costs

Percent of one core of a Ryzen 7 5800X3D, AVX2 build, a hard-picked note of 1 V. **Usual** is the average with the knobs as drawn; **busiest** the dearest block of 64 samples at any of some 60 knob settings. A sound card waits for the busiest block, not the average, so measure with the knobs up before promising anything.

| | Usual | Busiest |
|---|---|---|
| BD-2 (Aion) | 10 | 39 to 40 |
| BD-2 | 10 | 33 |
| Archibald (tube preamp) | 6 | 29 |
| Black Eye (tube preamp) | 9 | 25 |
| DS-1 | 6 | 21 |
| Dyna Comp | 4 to 6 | 13 to 18 |
| Klon | 4 to 5 | 11 to 16 |
| Tube Screamer | 3 | 8 |
| Big Muff | 3 to 4 | 6 to 8 |
| Fuzz Face | 3 | 6 |

Every other starter pedal is at 21 or less. **The plain build**, for PCs without AVX2, costs about three times as much on the same processor: a BD-2 94 in its busiest block, a DS-1 47.

### Listening to more nodes

Each node heard costs about 0.4 % of a core, on any pedal, nearly all of it in the filters on its way out. Naming a node and not listening to it costs nothing that can be measured.

| Percent of one core, knobs as drawn | The output | and two more nodes | every node named, the output heard |
|---|---|---|---|
| Tube Screamer (28 nodes) | 3.0 | 3.8 | 3.0 |
| Big Muff (30) | 3.2 | 4.0 | 3.2 |
| Black Eye (43) | 6.2 | 7.2 | 6.3 |
| BD-2 (Aion, 47) | 8.0 | 9.2 | 8.1 |

Choosing others takes 2 microseconds. With all its nodes named, a BD-2 takes 2 microseconds more for a knob. A node's warp filter takes half a millisecond (Fuzz Face) to 10 (BD-2) to design, on another thread, and that adds up when a knob turns with many nodes heard.

### Several pedals at once

**Pedals add up, and that is all.** In a chain on one core, 64 samples through each in turn, the whole costs what its pedals cost alone, within 1 %: they don't push each other out of the processor's memory. Hard moments tend to fall together, so count on the sum of the busiest blocks.

| Chain on one core | Usual | Busiest |
|---|---|---|
| Tube Screamer, Big Muff, DS-1, Rat | 18 | 42 |
| Klon, Tube Screamer, BD-2 (Aion) | 23 | 58 |
| Two BD-2s (Aion), at their dearest | 25 | 77 |
| Dyna Comp, Tube Screamer, BD-2, Big Muff, Klon, Black Eye | 36 | 92 |

Knobs as drawn but for the third. **A pedal costs more when another drives it harder:** a BD-2 with 2.2 V from the one before takes about 50 in its busiest block, and 39 with the guitar's 1 V. The last chain leaves nothing for an amp and a cab on the same core.

**On cores of their own** they hardly notice each other: eight BD-2s (Aion) on eight cores each take 40 in their busiest block, one alone 38. Engines share nothing, so an app may give each its own thread; a pedal that waits for the one before then adds a block of delay.

### In a browser

The same source built to WebAssembly (`build.sh PREFIX WORKDIR wasm`) costs about twice the AVX2 build on a PC and a third more than the native one on Apple's M4 Pro, and plays a hard-picked note the same, within a millionth of the peak (the Black Eye now and then within two thousandths, as the builds do among themselves). Timed inside the browser's audio thread, playing live, in its own blocks of 128 samples at 48 kHz (2.7 ms to work one out). Percent of one core, the 1 V note: the average with the knobs as drawn, then the busiest block at the dearest knobs found.

| | PC: native | PC: Chromium 158 | PC: Firefox 160 | Mac: native | Mac: Safari 27 |
|---|---|---|---|---|---|
| BD-2 (Aion) | 10, 22 | 21, 47 | 23, 59 | 7, 18 | 10, 26 |
| BD-2 | 9, 20 | 21, 44 | 22, 48 | 7, 16 | 10, 22 |
| Black Eye (tube preamp) | 9, 17 | 19, 35 | 21, 34 | 6, 13 | 9, 19 |
| DS-1 | 5, 15 | 12, 33 | 12, 36 | 4, 12 | 5, 15 |
| Archibald (tube preamp) | 6, 13 | 13, 25 | 15, 30 | 5, 10 | 6, 13 |
| Big Muff | 4, 6 | 9, 15 | 9, 15 | 3, 5 | 3, 5 |
| Tube Screamer | 3, 6 | 7, 12 | 7, 11 | 2, 4 | 3, 5 |
| Fuzz Face | 3, 4 | 7, 10 | 7, 10 | 2, 3 | 3, 4 |

The PC is a Ryzen 7 5800X3D on Linux, the Mac an M4 Pro. The last round of savings (D-1020) took about 40 % off the BD-2s' busiest blocks natively on the Mac, and a quarter to a third in the browsers. No browser was timed on both, so the table compares computers, not browsers. These blocks are twice as long as those above, so a hard moment weighs less in them.

- **No starter is too heavy** for a hard-picked note on either computer, and not one block came late.
- **On the Mac there is room to spare:** the BD-2s take a quarter of a core, every other starter 19 or less. Now and then a block of any pedal took half its time or more (68 at worst), light ones too: the computer's doing, not the pedal's.
- **On the PC the two BD-2s are the ones to watch:** single blocks reached 61, which leaves room for an amp and a cab on the same thread. The rest stay under 45 (55 in Firefox). A computer half as fast would still drop out now and then on the BD-2s in a browser.
- **5 V of steady 3 kHz**, which no guitar gives, was timed before those savings only: too much in Chromium on the PC for both BD-2s (about 210), the Black Eye and the Fuzz War mk1 (about 165), the Aion Dyna Comp and the Zendrive (about 120), with nothing to spare for King Nothing (99). Natively only the Aion BD-2 went over, at 103. On the Mac none does: it took 97 before and takes 72 now. Safari wasn't timed on it.
