# solum-player

Plays a pedal drawn in Solum Builder live: guitar in, any chain of pedals, a NAM amp, a cab and EQs, out. It isn't released yet: presets, the scope and spectrum, the tuner and more are still to come. The pedals are played by [solum-engine](../engine/README.md); there's no Python in the player.

## Building it

    make player

puts `solum-player` in `build/player/` (`solum-player.app` on a Mac). On Linux it's built in a container, so nothing is installed on the computer. On a Mac it needs Apple's command-line tools (`xcode-select --install`). It's built for the computer it's built on. The first time it fetches JUCE and NAM's core, pinned in `build.sh`.

## Playing

1. Write the pedal's file, from the app's image or wherever `solum` runs:

       solum live my-pedal.json --player my-pedal.solum

   The file has every position of its drawn switches ([what's in it](docs/solum-file.md)). One written by an earlier player has to be written again.
2. Start `solum-player`. On Linux with PipeWire, `pw-jack build/player/solum-player` gives the shortest delay: then choose *JACK* in **Sound card**.
3. **Sound card**, at the top right: your interface, the input the guitar is in, 48 kHz, and the smallest buffer that doesn't crackle (64 or 128 samples). **Interface input level** is the maximum level of its instrument input, in dBu, from its manual, with the input's gain at minimum: it tells the player how many volts your guitar gives. 12 until you change it.
4. **+** in the chain adds a **pedal** (`.solum`), an **EQ**, an **amp** (`.nam`) or a **cab** (an impulse response, WAV), while you play. Pedals and EQs: as many as you like. One amp and one cab: with one in the chain, its box says which it *Replaces*. By keys: the arrows and Enter, and Esc closes it.
5. Turn **Volume** up slowly.

Everything is as you left it the next time.

**The chain.** Click a block to open it. Drag it to move it. A right click has the rest: *Take out*, *Bypass*, *Replace...*, *Duplicate*, *Remove*; so have the three dots in its panel.

**A pedal's panel.** Drag a knob up or down, turn the wheel over it, click its figure to type one, or double click to put it back. Past ten knobs and switches there are pages, at the top right.
- **The footswitch** is the bypass drawn in the circuit when it has one, and the small words say so. Otherwise it's the player's: *true*, or *buffered*, chosen in the three dots.
- **Take out** takes the pedal out of the chain for a moment, as if it weren't there.
- **Quality:** *CPU saver* takes a bit over half the work, and 31 samples less delay. Loud high notes get more false tones: the harder a circuit clips, the more you may hear, and on a mild overdrive perhaps nothing ([where to listen](../engine/docs/how-it-works.md#light-mode)). *Default* is *High fidelity* for now.

**The guitar**, first in the chain, is for pedals that react to it, fuzzes mostly. You can leave it alone: it starts buffered, going in as it comes. A fuzz loads the pickup it's plugged into, which changes its sound, and your interface keeps your real pickup from feeling that, so buffered it's much louder and brighter.
- **Pickup**: the one in your guitar. The player takes your pickup's own tone out and lets the first pedal that's on load a simulated one like it instead, as Solum Builder's renders do. It doesn't make one guitar sound like another. When an amp, a cab, an EQ or a buffered bypass comes first, nothing loads it.
- **Volume pot**: your guitar's. It starts at the usual value for the pickup.
- **Guitar volume**: leave your real one at 10 and turn this one, and a fuzz cleans up as it does with a guitar plugged straight in. Your real one only turns the level down.

**Along the bottom:** near 100 % *at worst* the sound breaks up. Click the line to count again. A larger buffer, *CPU saver*, or fewer pedals help, and so can another order.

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
| `sound`, `sound_card` | the rig at the sound card; choosing the card |
| `app`, `window` | the program; the window as a whole: what's where, what's remembered, the menus |
| `desk.h` | what the window's parts ask of it. A part shows the rig and changes it only through here |
| `chain_bar`, `panel`, `boxes` | the chain; the open pedal, EQ or guitar; the amp's and the cab's boxes and Volume |
| `add_block` | the boxes of what can be added: in the window under the +, in an empty player, and the pedal's alone when only that is missing |
| `calm` | whether the system asks for no motion (`calm.mm` on a Mac) |
| `layout` | where any number of knobs and switches stand in a panel |
| `widgets` | a knob, the drawn switches, a footswitch |
| `theme`, `art` | every colour, letter and shape (another theme is another one of these); a type's colour, art and icon |
| `render` | `solum-player-render`: a WAV through the same rig, with no sound card, and changes made to it on the way |
| `look` | `solum-player-look`: a picture of the window with a rig in it, and what's where, with no screen: for the tests and the guide |

Between blocks it's volts. Levels are those of Solum Builder's renders (`solum/audio/render.py`): the capture's `input_level_dbu`, or 12 dBu when it has none, and the amp's Input on top; what comes out of an amp is volts again, full scale being 12 dBu. The player puts the pickup chosen into the pedal's element list and takes your real one out first, with a filter for each volume pot (D-096).

`make player-test` plays the same clip through `solum-player-render` and through Python, and fails when the difference is louder than 80 dB under the sound. It also opens the window without a screen, with every starter and with awkward numbers of controls, and presses things. It runs on Linux, after `make player`; `make check` never builds or tests the player.

It uses `engine/` only through its C interface, and takes its fonts and logo from `web/`. Nothing outside `player/` depends on it.

*Solum* and the logo aren't licensed with the code: see [TRADEMARKS.md](../TRADEMARKS.md).
