# solum-player

Plays a pedal drawn in Solum Builder live: guitar in, the pedal, a NAM amp, a cab, out. This is the basic player (D-1019): one pedal, plain controls, unreleased. The pedal is played by [solum-engine](../engine/README.md); there's no Python in the player.

## Building it

    make player

puts `solum-player` in `build/player/` (`solum-player.app` on a Mac). On Linux it's built in a container, so nothing is installed on the computer. On a Mac it needs Apple's command-line tools (`xcode-select --install`). It's built for the computer it's built on. The first time it fetches JUCE and NAM's core, pinned in `build.sh`.

## Playing

1. Write the pedal's file, from the app's image or wherever `solum` runs:

       solum live my-pedal.json --player my-pedal.solum

   The file has every position of its drawn switches ([what's in it](docs/solum-file.md)). One written by an earlier player has to be written again.
2. Start `solum-player`. On Linux with PipeWire, `pw-jack build/player/solum-player` gives the shortest delay: then choose *JACK* in **Sound card…**.
3. **Sound card…**: your interface, the input the guitar is in, 48 kHz, and the smallest buffer that doesn't crackle (64 or 128 samples).
4. **Interface input level**: the maximum level of the interface's instrument input, in dBu, from its manual, with the input's gain at minimum. It tells the player how many volts your guitar gives. 12 until you change it.
5. **Pedal…**, **Amp…** (a `.nam`), **Cab…** (an impulse response, WAV). Each is remembered. The pedal's knobs and its switches work while you play: a list under a switch's name has its positions.
6. **Guitar…**, beside the pedal, is for pedals that react to the guitar, fuzzes mostly. You can leave it alone: every pedal starts buffered, with your guitar going in as it comes. A fuzz loads the pickup it's plugged into, which changes its sound, and your interface keeps your real pickup from feeling that, so buffered it's much louder and brighter.
   - **Pickup**: the one in your guitar. The player takes your pickup's own tone out and lets the pedal load a simulated one like it instead, as Solum Builder's renders do. It doesn't make one guitar sound like another.
   - **Volume pot**: your guitar's. It starts at the usual value for the pickup.
   - **Guitar volume**: leave your real one at 10 and turn this one, and a fuzz cleans up as it does with a guitar plugged straight in. Your real one only turns the level down.

   It's remembered for each pedal, and the button says what's set.
7. **Light**, beside the guitar, plays the pedal in the engine's light mode: a bit over half the CPU, and 31 samples less delay, for a slow computer. Loud high notes get more false tones: the harder a circuit clips, the more you may hear, and on a mild overdrive perhaps nothing ([where to listen](../engine/docs/how-it-works.md#light-mode)). It's off until you turn it on, and remembered for each pedal. Changing it starts the pedal again, its knobs where they are.
8. Turn **Volume** up slowly. It starts at -40 dB every time.

Watch *CPU at worst*: near 100 % the sound breaks up. **Measure again** starts that figure over.

## How it works

| File in `src/` | What |
|---|---|
| `rig` | the guitar, the blocks and how they're set: what a window, a preset or a plugin works with (D-1025) |
| `chain` | plays them: the sound card's samples to volts, the blocks in order, each fading as it comes and goes, the volume |
| `block.h` | what a block is |
| `pedal` | solum-engine with its knobs gliding, its switches thrown and its warp filter |
| `pedal_file`, `control`, `json.h` | the `.solum` file ([its shape](docs/solum-file.md)); a knob or a switch and its resistors |
| `guitar` | the guitars offered, from `data/guitar.json` |
| `amp` | a NAM capture, through NAM's own C++ core |
| `cab`, `wav` | an impulse response at unit energy; reading WAVs and changing their rate |
| `eq` | the built-in EQ, a block like the others |
| `levels.h`, `load.h` | volts and dBu, a gain that moves smoothly; what it all costs |
| `window`, `app` | the window and the sound card |
| `render` | `solum-player-render`: a WAV through the same rig, with no sound card, and changes made to it on the way |

Between blocks it's volts. Levels are those of Solum Builder's renders (`solum/audio/render.py`): the capture's `input_level_dbu`, or 12 dBu when it has none, and the amp's Input on top; what comes out of an amp is volts again, full scale being 12 dBu. The player puts the pickup chosen into the pedal's element list and takes your real one out first, with a filter for each volume pot (D-096).

`make player-test` plays the same clip through `solum-player-render` and through Python, and fails when the difference is louder than 80 dB under the sound. It runs on Linux, after `make player`; `make check` never builds or tests the player.

It uses `engine/` only through its C interface, and nothing outside `player/` depends on it.

*Solum* and the logo aren't licensed with the code: see [TRADEMARKS.md](../TRADEMARKS.md).
