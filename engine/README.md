# solum-engine

Plays a drawn circuit in real time: volts in, volts out, a block at a time. It takes a list of elements, finds the circuit's operating point, and then solves the whole circuit once a sample. ngspice stays Solum Builder's reference; this engine is held to it by tolerance.

It knows nothing of Solum's circuit files, Python, browsers, plugins, sound cards or threads, and depends on nothing else in this repository. NAM amps, cabs and chains belong to the app around it (D-1003).

- [How it works](../docs/maintainer/solum-engine/how-it-works.md): the method, the technologies, the decisions worth knowing, the limits.
- [Using it in your own application](../docs/solum-engine/using-it.md): building, an example, what to get right.
- `solum_engine.h`: the whole interface, plain C.
- `build.sh PREFIX WORKDIR`: builds it (a C++20 compiler, `curl` and `tar`; it fetches Eigen, pinned). The Docker image and `make mac-app` run this script. `build.sh PREFIX WORKDIR wasm` makes `solum-engine.wasm` for browsers instead, and needs Emscripten's `em++`. After a change here run `make dev-image`: a test fails until the library matches the source.
- `src/`, in the order the work goes:

| File | What |
|---|---|
| `circuit` | reads the element list |
| `network` | the linear part, solved once: the matrix a sample is stepped by, and the knobs' correction to it; the polish of the operating point |
| `devices` | the nonlinear parts: currents and slopes from volts, and how far a solver step may go |
| `order` | which devices act on each other; an op-amp's output splits a pedal into blocks |
| `solver` | Newton's method on the ports, with the Jacobian's inverse carried from sample to sample |
| `core` | the circuit at one rate: the operating point, a sample at a time (a hard one in finer steps), and the small signal |
| `mute` | fades the output out when the circuit can't be solved, and back in when it can |
| `strain` | how far from its small signal the circuit is being driven |
| `resample`, `warp` | 2x oversampling, with every frequency in step or with the least delay; and the filter that puts back the treble a finite rate squeezes, for as long as the circuit isn't strained |
| `engine` | the C interface, and the parts above put together |
| `simd.h` | four doubles at a time |

## Using it

Create an engine, call `solum_engine_rest`, then `solum_engine_process` a block at a time. Engines share nothing, so each can have its own thread. `process`, `set_knobs`, `set_probes` and `set_warp` are for the audio thread; `create`, `rest`, `transfer` and everything named `warp_` take milliseconds and are for another. The engine has no locks: don't call two functions on one engine at once.

A knob is one or more resistors named when the engine is made. When a knob has moved, call `set_knobs` with every one's ohms, then design a new warp filter for them off the audio thread and hand it over.

Name every node you may want to listen to when you make the engine, and choose with `solum_engine_set_probes` which of them come out, as often as you like while it plays.

On x86-64 there are two libraries: `libsolum-engine` runs on any processor, `libsolum-engine-v3` needs AVX2 and costs about 0.4 times as much. Load the first, ask `solum_engine_best_build`, and load the other if it says `x86-64-v3`. They play the same.

**Light mode**, for slower computers and long chains, is `SOLUM_ENGINE_LIGHT` as the `oversampling` of both the engine and its warp filter's designer: about 0.6 times the cost, no delay, and more false tones on loud high notes ([what it gives up](../docs/maintainer/solum-engine/how-it-works.md#light-mode)).

**Low latency** is `SOLUM_ENGINE_LOW_LATENCY` in the same place: normal mode with 0.06 ms of delay at 48 kHz instead of 0.65, at the same cost ([what it gives up](../docs/maintainer/solum-engine/how-it-works.md#low-latency)).

**Several circuits in a row** can share one oversampling: go up with `solum_engine_resampler_up`, play engines made at twice the rate, and come down with `solum_engine_resampler_down`. One delay for all of them, and truer after a hard fuzz ([why](../docs/maintainer/solum-engine/how-it-works.md#low-latency)).

When the engine has muted a circuit, `solum_engine_trouble` names the element it gave up on.

## The version

`solum_engine_version` gives two numbers, now **1.2** (`SOLUM_ENGINE_MAJOR` and `SOLUM_ENGINE_MINOR` in the header). They cover the functions in `solum_engine.h` and the element list below.

- **The first goes up** when an application, or an element list, made for the version before would no longer do: a function or a value changed or gone.
- **The second goes up** when something is added, or a circuit plays differently.

So a library does for whatever was made with the same first number, and the same second or an earlier one. Raise it once in each change that is merged, not in every commit. The build's name and the source's checksum are for tests and bug reports: they say nothing about what fits what.

## The element list

Plain text, one element a line: a letter, a name, its nodes, its values, separated by spaces. An empty line is skipped; there are no comments.

- **The letter** is one of those below, a capital.
- **The name** is any word, once for each letter. A resistor's is what `knobs` calls it by.
- **Nodes** are words, made by being used. `0` is ground. Names that start with `_` are the engine's own.
- **Values** are plain numbers in SI units (`4700`, `2.2e-08`), every one of them given, in this order. IS, BETA, resistances and the like must be above 0; a series resistance (RS, RE, RC...) may be 0, and one under a milliohm is a wire.
- **The order of the lines** makes no difference to what's played beyond rounding.

A list the engine can't take is refused as a whole, and `solum_engine_error` says which element and why: `element R1 has too few values`. The text is English, for a person to read; its wording may change.

| Element | Nodes | Values |
|---|---|---|
| `R` resistor | a b | ohms |
| `C` capacitor | a b | farads (0: left out) |
| `L` inductor | a b | henries |
| `V` voltage source | + − | volts, how much of the input it adds (1 for the guitar, else 0) |
| `I` current source | from to | amps |
| `G` current set by volts | from to + − | siemens: amps for each volt from + to − |
| `D` diode | anode cathode | IS, N, RS, farads, 1 if a second one is back to back with it (else 0) |
| `Q` transistor | c b e | 1 for NPN or -1 for PNP, IS, NF, NR, BF, BR, ISE, NE, ISC, NC, 1/VAF, 1/VAR, 1/IKF, 1/IKR, NKF, RE, RC, RB, base-emitter farads, base-collector farads (at rest); then what moves them with the signal: CJE, VJE, MJE, CJC, VJC, MJC, FC, TF (with CJE, CJC and TF at 0 they stay as they rest) |
| `J` JFET | d g s | 1 for N-channel or -1 for P-channel, VTO, BETA, LAMBDA, IS, RD, RS, gate-source farads, gate-drain farads |
| `M` MOSFET (ngspice's VDMOS, without its body diode: add a `D`) | d g s | 1 for N-channel or -1 for P-channel, VTO, KP, LAMBDA, THETA, KSUBTHRES, SUBSHIFT, MTRIODE, RD, RS, RG, gate-source farads, gate-drain farads (at rest); then what moves the last with the signal: CGDMIN, CGDMAX, A (0 0 1: it stays as it rests) |
| `T` triode | plate grid cathode | G, mu, gamma, C, Gg, xi, Cg, then G, mu, gamma, C at low plate volts, the volts between the two, and farads grid-cathode, grid-plate, plate-cathode |
| `O` op-amp, one gain node | + − V+ V− out | input stage: siemens, most amps; gain node: ohms, farads; headroom to V+ and to V−; output ohms; supply amps; input bias amps; ohms across the supply (0: none); half the supply at rest; input pair: knee, tail amps, `bjt` or `jfet` |
| `P` op-amp, a maker's macromodel | + − V+ V− out comp1 comp2 | input stage: siemens, most amps; ohms at comp1, ohms at comp2, siemens from comp1 to comp2; clamps: IS times what they drive the second stage back by, N; then as `O` from the headroom on. Its compensation capacitor is a `C` of its own between comp1 and comp2 |
| `A` OTA | + − V+ V− out bias | the bias pin's junction to V−: IS, N, RS; the share of the bias current each input takes; what V+ gives V− besides the output's, as a share of it too; 1 if the output's half from V+ works (else 0), 1 if the half to V− does; headroom to V+ and to V−; half the supply at rest |

The names are SPICE's. Junction capacitances are given as they are where the circuit rests, and stay there, but for a transistor with a CJE, CJC or TF and a MOSFET with a CGDMAX over its CGDMIN. The input pair's knee is 0 for a plain tanh, the tail current times the emitter resistor for `bjt` (volts), and minus BETA for `jfet`.

*Solum Engine* is a name of ours, and isn't licensed with the code: see [TRADEMARKS.md](../TRADEMARKS.md).
