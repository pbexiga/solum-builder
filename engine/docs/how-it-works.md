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

**Supply chips are straight lines.** A charge pump, a regulator or a boost converter switches far above what a sample can follow, and only its average reaches the sound. Solum Builder already has each as an average; the engine is given that average's straight line where the circuit rests: a voltage behind a resistance that draws from its own input, and for a boost its feedback too. So the supply sags as it should, at no cost to the solver.

**An OTA is its bias current, shared out.** A transconductance amplifier takes a current into its bias pin, and its inputs decide how much of it reaches the output. So it needs two ports, one for the inputs and one for the pin, and every other current it makes is a share of those. The bias current moves freely while playing, which is how a compressor turns itself down.

**A MOSFET stops at its threshold.** Its current bends where either end of its channel crosses the gate's threshold, and it is nearly straight on both sides. In a chain of CMOS inverters with little feedback, Newton's method jumped from one side to the other and back. Now a step that would cross the bend stops on it, as one does at the middle of an op-amp's input curve. The capacitance from its drain to its gate moves with the signal: held still, a small MOSFET behind 470k came out 2.9 dB wrong. A CMOS inverter is two MOSFETs and its input's protection diode.

**Nearly straight parts are solved loosely.** Newton's error after a step goes by the square of that step over the volts a part's curve bends in. A diode bends within 26 millivolts, a triode's plate over many volts. So a plate may still move twenty times as far as a diode when the sample is called solved, and the error left is no larger. Polishing plates as finely as diodes was a large part of what a tube pedal cost.

**A half-solved sample is never played on from.** Newton's method can circle around the answer instead of reaching it: a 3 kHz sine at 5 V does that to a BD-2. The engine used to carry on from wherever the 12th step had got to, each wrong sample spoiling the next, and three volts became thousands. Now it goes back to the last sample it solved and moves the input to the new one in stages, half as long each time one fails. No starter pedal is left with an unsolved sample at 5 V, at any corner of its knobs, and the hardest blocks cost no more than before.

**It fails safely.** A sample that still can't be solved is skipped: the circuit stands still for it. The work is bounded too, at 24 steps a sample averaged over 128, so a hopeless circuit can't take the processor with it. When more than a millisecond of samples close together went unsolved, **the output is muted**: it fades out in 2 ms, and opens again a quarter of a second after the last trouble. If a value runs away or a NaN comes in, the engine goes back to rest and mutes at once. The mute goes by the solver failing, never by how loud the sound is.

**Two builds for PCs.** The AVX2 build costs about 0.4 times as much, and an old processor can't run it. So both exist, and the plain one says which to load.

The record of each choice, with its measurements and what was turned down, is in Solum Builder's `docs/DECISIONS.md` (D-1001 to D-1018).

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
- **A knob rebuilds a matrix**: a few microseconds for most pedals, about 16 for a BD-2.

## What it costs

Percent of one core of a Ryzen 7 5800X3D, AVX2 build, a hard-picked note of 1 V with the knobs as drawn: a Fuzz Face about 4, a Tube Screamer and a Big Muff 5, a Klon 5 to 6, a DS-1 7 to 9, a Dyna Comp 7 to 8, a MOSFET boost 3, a two-stage 4049 overdrive 5, a high-voltage tube preamp 7 to 12, a BD-2 16.

A sound card waits for the busiest block, not the average. At any knobs that is at most about 33 for every starter pedal but the BD-2s, which reach 47 to 57. 5 V of steady treble, which no guitar gives, takes far more: up to about a core at 3 kHz and one and two thirds at 10 kHz. Measure with the knobs up before promising anything.

### In a browser

The same source built to WebAssembly (`build.sh PREFIX WORKDIR wasm`) costs about twice the AVX2 build on a PC, a fifth more than the native one on Apple's M4 Pro, and plays a hard-picked note the same, within a millionth of the peak. Timed inside the browser's audio thread, playing live, in its own blocks of 128 samples at 48 kHz (2.7 ms to work one out). Percent of one core, the 1 V note: the average with the knobs as drawn, then the busiest block at the dearest knobs found.

| | PC: native | PC: Chromium 161 | PC: Firefox 160 | Mac: native | Mac: Safari 27 |
|---|---|---|---|---|---|
| BD-2 (Aion) | 15, 34 | 33, 72 | 37, 77 | 12, 30 | 14, 34 |
| BD-2 | 16, 32 | 31, 65 | 35, 68 | 12, 26 | 14, 31 |
| Black Eye (tube preamp) | 11, 22 | 23, 42 | 27, 44 | 8, 16 | 11, 21 |
| DS-1 | 7, 20 | 17, 41 | 17, 53 | 5, 17 | 6, 19 |
| Archibald (tube preamp) | 8, 16 | 17, 31 | 18, 32 | 6, 11 | 7, 14 |
| Big Muff | 4, 6 | 10, 12 | 11, 13 | 3, 4 | 4, 5 |
| Tube Screamer | 4, 8 | 10, 15 | 9, 15 | 3, 5 | 3, 7 |
| Fuzz Face | 4, 5 | 9, 12 | 9, 14 | 3, 4 | 4, 5 |

The PC is a Ryzen 7 5800X3D on Linux, the Mac an M4 Pro. No browser was timed on both, so the table compares computers, not browsers. These blocks are twice as long as those above, so a hard moment weighs less in them.

- **No starter is too heavy** for a hard-picked note on either computer, and not one block came late.
- **On the Mac there is room to spare**, on battery too: the BD-2s take a third of a core, every other starter 21 or less. Now and then a block of any pedal took half its time, light ones too: the computer's doing, not the pedal's.
- **On the PC the two BD-2s are the ones to watch:** single blocks reached 90, which leaves nothing for an amp and a cab on the same thread. The rest stay under 45 (55 in Firefox). A computer half as fast can't play the BD-2s in a browser.
- **5 V of steady 3 kHz**, which no guitar gives, is too much in Chromium on the PC for both BD-2s (about 210), the Black Eye and the Fuzz War mk1 (about 165), the Aion Dyna Comp and the Zendrive (about 120), and leaves King Nothing nothing to spare (99). Natively only the Aion BD-2 goes over, at 103; on the Mac none does, and it takes 97. Safari wasn't timed on it.
