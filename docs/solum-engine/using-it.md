# Using solum-engine in your own application

The engine is a small library with a plain C interface (`solum_engine.h`). Any language that can call C can use it. It reads no files, opens no sound card and starts no threads: your application does that.

**The version** is two numbers, `SOLUM_ENGINE_MAJOR` and `SOLUM_ENGINE_MINOR` in the header, and `solum_engine_version` gives the library's own. If you load the library while running, check that its first number is the header's and its second no lower. What each one promises is in the [README](../../engine/README.md#the-version).

**Licence.** The engine is part of Solum Builder, under the AGPL-3.0 (`LICENSE`). An application you distribute, or offer over a network, with the engine in it has to be available under terms the AGPL allows, with its source. Eigen, compiled into it, is under the MPL 2.0.

## Building it

    engine/build.sh out work

This puts the libraries in `out/lib`. It needs a C++20 compiler, `curl` and `tar`, on Linux or a Mac; `CXX=clang++` picks the compiler. You can also compile `src/*.cpp` into your own program: they need only Eigen's headers.

## An example

An RC low-pass at 1592 Hz with a knob, played through once:

```c
#include <math.h>
#include <stdio.h>
#include "solum_engine.h"

int main(void) {
  const char *elements =
      "V VIN in 0 0 1\n"        /* the guitar: 0 volts, plus 1 times the input */
      "R R1 in out 1000\n"
      "C C1 out 0 1e-07\n";
  solum_engine *engine = solum_engine_create(elements, "out", "R1", 48000, 0);
  if (*solum_engine_error(engine)) {
    fprintf(stderr, "can't play it: %s\n", solum_engine_error(engine));
    solum_engine_destroy(engine);
    return 1;
  }
  if (solum_engine_rest(engine) != 0) fprintf(stderr, "no operating point found\n");

  double in[64], out[64], peak = 0;
  for (int block = 0; block < 100; block++) {
    for (int j = 0; j < 64; j++) in[j] = sin(2 * 3.14159265358979 * 1592 * (block * 64 + j) / 48000);
    solum_engine_process(engine, in, out, 64);
    for (int j = 0; j < 64; j++)
      if (block > 10 && fabs(out[j]) > peak) peak = fabs(out[j]);
  }
  printf("peak %.2f V, %d samples late\n", peak, solum_engine_latency(engine));

  double ohms = 10000; /* the knob turned */
  solum_engine_set_knobs(engine, &ohms);
  solum_engine_destroy(engine);
  return 0;
}
```

It prints `peak 0.71 V, 31 samples late`: 3 dB down at the corner, as it should be.

    cc -Iengine example.c -Lout/lib -lsolum-engine -lm -Wl,-rpath,$PWD/out/lib -o example

## What to get right

1. **Volts, not full scale.** The engine works in real volts. A guitar is around 0.1 to 1 V at its peaks. Decide what 1.0 from your sound card means in volts on the way in, and scale the output back.
2. **Describe what's connected.** A pedal sounds different from a pickup than from a perfect source. Put the pickup, the cable and the load it plays into in the element list.
3. **Rest before playing**, and again after a jump you don't want to hear settle.
4. **Knobs.** Name the resistors that will change when you create the engine; a potentiometer is two of them. `solum_engine_set_knobs` takes all of them each time, in the same order. Resistances must be above 0, so give a pot's end stop about an ohm. The engine doesn't smooth: glide to the new setting over about 10 ms, a step every 16 samples or so, or it will click.
5. **The warp filter** keeps the treble right. Make one designer beside the engine with the same arguments, and use it from another thread:

   ```c
   solum_engine_warp *designer = solum_engine_warp_create(elements, "out", "R1", 48000, 0);
   double taps[SOLUM_ENGINE_WARP_TAPS];
   solum_engine_warp_set_knobs(designer, &ohms);
   solum_engine_warp_design(designer, 0, taps);   /* the first probe's; milliseconds: not the audio thread */
   solum_engine_set_warp(engine, 0, taps);        /* on the audio thread */
   ```

   Each probe has a filter of its own. Handing `taps` from one thread to the other is up to you. A new filter fades in over a block; after `solum_engine_rest` it is simply there.
6. **Listening to more than the output.** Name every node you may want to see when you create the engine: naming one costs next to nothing. Then choose which come out, on the audio thread, while it plays:

   ```c
   /* created with the probes "out base collector" */
   int which[] = {0, 2};                          /* the output, and the collector */
   solum_engine_set_probes(engine, which, 2);     /* `out` now has two volts a sample */
   ```

   The rest plays on undisturbed. A node that is new needs about a millisecond for its filters to fill, which a scope shows and an ear might hear: don't switch the one you listen to. Each node that is heard costs about 0.4 % of a core, and its warp filter a few milliseconds to design each time a knob moves. For a picture on a screen you may leave that filter out: the treble is then low, by less than 1 dB up to 8 kHz on any of Solum's starters.
7. **Threads.** One engine, one thread at a time. Different engines share nothing and can run side by side.
8. **Protect the ears.** The engine mutes its output by itself when it can't solve the circuit (*It fails safely* in [How it works](../maintainer/solum-engine/how-it-works.md)). `solum_engine_muted` says so while it lasts, so tell the player; `solum_engine_read_counts` counts the times, and how many samples were hard. It isn't a limiter: a circuit that is truly loud comes out loud, so keep a limiter of your own before the speakers.
9. **On x86-64, pick the build.** Load `libsolum-engine`, ask `solum_engine_best_build()`, and load `libsolum-engine-v3` instead if it says `x86-64-v3`.

10. **Light mode** costs about 0.6 times as much and adds no delay: pass `SOLUM_ENGINE_LIGHT` as the `oversampling` of the engine **and** of its designer, instead of 0. It can't be changed on an engine that's made: make another. Let the person choose it, for each circuit: how much is lost depends on the circuit and on what is played ([How it works](../maintainer/solum-engine/how-it-works.md#light-mode)). Since 1.1; a 1.0 library refuses it.
11. **For playing live, consider low latency:** `SOLUM_ENGINE_LOW_LATENCY` instead of 0, to the engine **and** its designer, for a tenth of the delay ([How it works](../maintainer/solum-engine/how-it-works.md#low-latency)). `solum_engine_latency` is then a low note's, to the nearest sample: a dry signal mixed in can't be lined up exactly by a plain delay. Since 1.2.

Several circuits in a row are several engines, each one's output the next one's input. Let them share one oversampling with `solum_engine_resampler_create` (since 1.2): make each engine, and its designer, at twice the rate with 0, and go up before the first and down after the last. They don't load each other, so put anything that must (a fuzz straight into a wah) in one list.

## In a browser

    engine/build.sh out work wasm

makes `out/lib/solum-engine.wasm` (490 KB). It needs Emscripten's `em++`: its image, `docker.io/emscripten/emsdk:7.0.5`, has everything. The file is the C interface above plus `malloc` and `free`, with no JavaScript of its own. It runs in the audio thread, an `AudioWorklet`:

1. Compile it on the page and pass the `WebAssembly.Module` in `processorOptions`: the audio thread can't fetch.
2. Make the instance there. The few system functions it imports are never needed: give each one `() => 0`. Then call `_initialize()` once.
3. Copy strings and numbers in and out through `memory`. Make the typed arrays afresh after a call that takes memory (`create`, `rest`, a warp design): the memory may have grown, and the old ones are then empty.
4. `create`, `rest` and the warp design take milliseconds here too. Do them before the sound starts, or in a second instance in a worker.

## From C++

`player/src/pedal.cpp` is solum-player's: knobs that glide, the warp filter designed on a thread of its own, the volts at rest taken off.

## From Python

Solum Builder's binding, `solum/realtime/native.py`, is a complete example of all of this through `ctypes`: `RealtimeEngine(elements, ["out"], 48000)`, then `rest()` and `process(volts)`, with `set_probes([...])` in between by name.

## Making the element list

The format is in the [README](../../engine/README.md#the-element-list). By hand it's practical for small circuits. The numbers for transistors and diodes are those of their SPICE cards, with 1/VAF and the like where the table says so; an op-amp's come from its macromodel.
