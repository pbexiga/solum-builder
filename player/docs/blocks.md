# Blocks

A block is volts in, volts out (`src/block.h`). Pedals, amps and cabs come from files. The EQ, gate, delay and reverb are **built in**: the player's own code, with no file, so nothing to rename, export or lose.

**Why those four are built in and a chorus isn't** (the user): effects with a circuit worth hearing are drawn in Solum Builder and played as pedals. What's built in is what a rig needs whatever pedals it has.

## The ways a block can take the sound

| It says | It's given | Used by | Why |
|---|---|---|---|
| nothing | the sound at 48 kHz, in place (`process`) | amp, cab, EQ, a pedal in CPU saver | the plain way |
| `doubled` | the sound at 96 kHz | a pedal in high fidelity | see [oversampling](oversampling.md) |
| `plugged` | the guitar itself (`hear`), whatever is before it | the pedal that loads the pickup | the pickup's filter has to stay at 48 kHz |
| `turnsOnly` | `weigh` finds the levels, `apply` turns the sound at whatever rate it has | gate | adds no delay and doesn't part a row of pedals |
| `adds` | a copy to add to (`process`), then `apply` turns the dry sound | delay, reverb | the same: your playing goes past at the chain's own rate |

**Pick `turnsOnly` or `adds` whenever it's true of the block.** A plain one between two pedals makes the sound go down to 48 kHz and up again: one more delay, and the overshoot that sharing was made to avoid.

Others, each with a default:
- `tail()`: seconds it can go on sounding; it's played silence for as long once it's off.
- `clear()`: forgets what it holds, for one where that would take too long.
- `ringsOn`, `letIn`, `idle`: *Tails*. Bypassed, it takes in nothing new and rings out, then costs nothing. `Adds` has all three, and Mix, for the delay and the reverb.
- `Listener`: a block with a *Listen* button, which finds where one of its controls belongs by hearing the guitar. `Rig::tidy` puts the answer in the control; `Learner` is the button.

## Adding a built-in block

1. **The block:** `src/thing.h` and `.cpp`, with `static std::vector<Control> controls()` and an enum naming their places. Each control's `ref` is what presets keep, so choose it once. Take all memory in the constructor. Settings cross threads as atomics, and gains glide (`Gain`, `Glide`).
2. **`CMakeLists.txt`:** the last list, which `solum-player-render` shares.
3. **`rig.h`:** `Kind`, and `builtIn`.
4. **`rig.cpp`:** `kKinds`, the word presets use, **in the same order as `Kind`**; `Rig::fill` and `Rig::made` (its block, name and controls); `inLoop`, if it belongs between the amp and the cab.
5. **`built_in.cpp`:** its row in `kBuiltIn` (what it does, where it goes best) and `settingOf` (what its tile says). It's then on the + and in the Library.
6. **`art.cpp`:** a `Look` with its colour, word and icon, and `lookOf`.
7. **`panel.cpp`:** the card: its page of knobs, and a `build…` for anything of its own, as `gate_card` and `delay_card` are.
8. **`passed_on.cpp`,** if it changes how loud the sound is over time: River's lines follow it.
9. **`render.cpp`:** `ownKind`, for the tests.
10. **The docs:** its controls in [solumpreset-file.md](solumpreset-file.md), the file table in `player/README.md`, the guide's page on built-in blocks, and a decision for what you chose.

If there can only be one in a chain, look for every `Kind::reverb`: the rig, the Library's row, the + and the block's menu each have to say so.

**An older player takes a kind it doesn't know for a pedal without a file,** and shows it as missing. Before a release adds a kind, decide whether the preset's format number goes up ([Presets](presets.md#changing-the-format)).

**Test** what it does against the same worked out in Python; on one and three cores; switched, moved and turned under a held chord, for jumps; that it can't grow, with every knob at its ends; its card in place at three sizes. `test_gate.py`, `test_delay.py` and `test_reverb.py` have all of these to copy.

## Why each is as it is

**The gate** (D-1048). *Guitar* goes by the clean guitar wherever the gate stands, as after a lot of gain nothing tells a note from hiss. *Classic* goes by the sound that reaches it. It opens 5 dB above where it closes, so a dying note doesn't flutter. No Attack knob, as nobody wants a slower one. Its constants are together at the top of `gate.cpp`, to be tuned by ear.

**The delay** (`echo`; `delay` is the window about how late the sound is) (D-1050). Nothing in its loop is over 1, so it can't run away: self-oscillation was overkill here. Another Time fades over instead of bending the pitch. *Repeats* counts those within 40 dB, as that's how many are heard. *Listen* takes the tempo from five muted strokes, because the hands are on the guitar, not the mouse.

**The reverb** (D-1051). One design (`tank`), a network of 16 delay lines through a matrix that keeps the energy, with different settings for five types; `spring` is its own. 16 and not 8, as Room and Plate rang with 8. Algorithms and not recorded rooms, which would have no Decay or Tone to turn and need licences. One in a chain.

**The EQ** (D-1054). Ranges narrow enough that no band can take away half the guitar (D-1079). Flat bands and open cuts aren't worked out at all, so a preset from before they existed sounds the same to the last bit. It has a Level, so it's also the volume block: a level on every block isn't how pedals work (D-1049).

**The amp's sliders and the cab's cuts** (D-1032) are `filters` as the EQ is. The five frequencies are a Mesa/Boogie's; the curve is ours, as Mesa's coils aren't documented.

## Pedals

`pedal` is solum-engine with its knobs gliding and its switches thrown.
- **A switch is resistors the engine turns,** 0.01 ohm shut and 1e12 open. So it can be thrown while playing and the file has one element list, not one for each of a Bluesbreaker's 24 combinations (D-1024).
- **The circuit's own bypass** is the footswitch labelled *Bypass*, or the one named when the file was written (D-1038). Finding it by measuring was built and dropped: a buffered bypass lets too much of the effect through to be told apart.
- **Checks belong in `solum live`, not here:** whether it makes a sound, goes wrong, reacts to a pickup or fits CPU saver is found when the file is written, and the file says it. A person playing can do nothing about a circuit.
- **Trimmers aren't shown.** They're inside the box.
