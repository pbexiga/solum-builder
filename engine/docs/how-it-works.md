# How solum-engine works

A guide to what is in the engine and why, for someone who wants to understand it, change it or judge it. The code is described file by file in the [README](../README.md); how to call it is in [Using it in your own application](using-it.md).

## The problem

A SPICE simulator such as ngspice can work out what almost any circuit does, but it takes as long as it needs: it picks its own time steps and tries again when one goes badly. Live audio can't wait. At 48 kHz a sample is due every 21 millionths of a second, whatever the guitar is doing.

Most amp and pedal plugins get there by simplifying one circuit by hand, or by training a neural network on recordings of it. solum-engine does neither. It takes **any circuit made of the parts it knows** and solves the whole of it, every sample. Nothing in it is written or tuned for a particular pedal.

## From a drawing to sound

1. **A list of elements comes in**: resistors, capacitors, transistors, op-amps, each with its nodes and values. Solum Builder makes the list from its netlist; anything else can too.
2. **The linear part becomes one matrix.** Capacitors and inductors are replaced by a resistor and a remembered current (the *trapezoidal rule*), so at each sample the linear circuit is only resistors and sources. That matrix is solved once, when the engine is made.
3. **The nonlinear parts become ports.** A diode is one port, a transistor two. A Big Muff has about ten ports, a Tube Screamer nine, a BD-2 thirty. What each port sees of the rest of the circuit comes from step 2, so the only thing left to solve is how the ports' volts and currents agree.
4. **The operating point is found**: the circuit powered up with no signal, the supply raised in steps.
5. **Each sample**, the ports are solved, then the capacitors' memories and the output follow by one multiplication.

This is known as nodal state-space or the *DK method*, a known one in the literature on virtual analog modelling.

## The technologies

| What | Why it's here |
|---|---|
| **C++20**, behind a **plain C interface** | Fast, runs everywhere, and any language can call it. |
| **Nodal state-space (DK)** | Works from any drawing. The main alternative, wave digital filters, is cheaper for simple circuits but needs the same matrix and solver for the rest. |
| **Newton's method**, with junction limiting | Solves the ports. Usual playing takes one or two steps a sample; there is a cap of 12. |
| **Eigen 3.4** | Matrix arithmetic when an engine is made or a knob turns. Headers only, so there is nothing to install beside the engine. |
| **SIMD** (AVX2, SSE2, NEON) through the compiler's own vectors | Four numbers at a time from one source, with our own exponential and logarithm. |
| **SPICE's own device equations** | Gummel-Poon transistors, Shichman-Hodges JFETs, Dempwolf triodes, op-amps from their macromodels. The same cards ngspice uses. |
| **2x oversampling and a warp filter** | Clipping makes harmonics that would fold back as noise, and a finite rate dulls the treble. |

## Decisions worth knowing

**ngspice is the judge.** The engine isn't tuned by ear or to published figures. It is compared with ngspice playing the same circuit, small signals and loud ones.

**The inverse is carried from sample to sample.** Newton's method normally solves a set of equations at every step. Here the solution's inverse is kept, and only the devices whose behaviour has moved noticeably are put right in it. That halved the cost of the largest pedal. The test for "noticeably" counts the feedback loops around each device: an earlier version that didn't went wrong in high-gain circuits.

**Op-amps split a circuit.** An op-amp's output doesn't feel what it drives, so the engine finds by itself where a pedal falls into separate blocks and solves them in signal order.

**Junctions go straight to their knee.** SPICE's classic way of stopping a diode's exponential from exploding creeps up on the answer. A real-time engine can't afford the steps, so it jumps to the voltage where the junction would start to conduct in that circuit.

**The treble is put back by a small filter, not by a higher rate.** The trapezoidal rule squeezes high frequencies: a Big Muff came out up to 6.6 dB low at 20 kHz. Running faster fixes that at several times the cost. Instead the engine works out its own response at 16 times the rate and makes a 32-tap filter of the difference, which brings the same Big Muff within 0.03 dB. It has to follow the knobs.

**The operating point is polished on the whole circuit.** Behind a supply's protection diode, the short equations used for each sample lose digits, and one fuzz came to rest tens of millivolts off. A last correction on the full equations fixes it. It isn't needed for every sample.

**It fails safely.** If a sample can't be made sense of, the engine goes back to rest and counts it. No NaN comes out, even if one goes in.

**Two builds for PCs.** The AVX2 build costs about 0.4 times as much, and an old processor can't run it. So both exist, and the plain one says which to load.

The record of each choice, with its measurements and what was turned down, is in Solum Builder's `docs/DECISIONS.md` (D-528 to D-530).

## What it can't do

- **Parts it doesn't know:** MOSFETs, charge pumps, 555 timers, OTAs, analog delay chips.
- **Very hard signals into the largest circuits.** With a 5 V, 3 kHz sine and the knobs up, a BD-2 needs more than the 12 steps a sample may have, and the output can come out far too loud. **An application must limit its output for now.**
- **Op-amps are simplified:** a second pole near 10 MHz and a supply that sags under the op-amp's own current are left out.
- **Junction capacitances are fixed** at their value at rest.
- **At most 64 ports.**
- **A knob rebuilds a matrix**: a few microseconds for most pedals, about 16 for a BD-2.

## What it costs

Percent of one core of a Ryzen 7 5800X3D, AVX2 build, a guitar at 0.3 V with the knobs as drawn: a Fuzz Face about 2, a Tube Screamer 3, a Big Muff 4, a DS-1 5, a BD-2 14. Loud playing with the knobs up costs more: the BD-2 has reached 36 to 50 in its worst moments. Measure with the knobs up before promising anything.
