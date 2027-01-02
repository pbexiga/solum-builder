# How it's put together

## The layers

Each knows only those under it.

```
app                      the program: settings file, system window
window (Main)            what's where, menus, the timer; it is the Desk
  presets, sheets        opening, saving, asking; the windows inside the window
  panel, chain_bar, ...  parts: show the rig, change it only through the Desk
session, library         which preset plays and is it saved; the folders. No windows
sound, cards             the rig at the sound card
rig                      the guitar, the blocks, how they're set. No windows, cards or settings
chain                    plays slots of blocks, fading. No files either
block                    a pedal, an amp, a cab, an EQ...
```

**Why the rig knows nothing of windows, sound cards or settings files:** a plugin comes last, and a DAW opens several at once, in windows of its own, and saves them itself. So there are no globals, the whole state is one value (`Rig::state`, `Rig::load`), and every block and control has an address (D-1025). It also lets `solum-player-render` run the same rig on a WAV, which is how the sound is tested.

**An address** is a block's `id`, never used again in that rig, and a control's `ref`. Presets use the `ref`s now and MIDI can use both. Never keep a pointer to an `Entry` or its place in the list: both change.

## Three programs from the same source

| Program | What |
|---|---|
| `solum-player` | the app |
| `solum-player-render` | a WAV through the rig, with changes made on the way. No window |
| `solum-player-look` | the real window drawn to a PNG with no screen, pressed and turned as it's told. No system windows |

The last two exist for the tests, and for the guide's pictures ([Testing](testing.md)).

## The threads

| Thread | What it does | What it may touch |
|---|---|---|
| The sound card's | `Sound::audioDeviceIOCallback…` → `Edge` → `Chain::process` | atomics, and what the chain was handed |
| Up to two helpers (`team`) | blocks of the same buffer | the same |
| The window's | everything else, `Rig` included | all but the above |
| One in each pedal | designs its warp filter as knobs turn | its own pedal |
| River's | gets the next block's picture ready | its own copies (D-1077) |

- **`Rig` is for one thread,** the window's. Only `rig.chain.process` is the sound's.
- **Things reach the sound's thread in two ways:** a number in an atomic (a knob, a level, mute), or a new list of slots under a spin lock held for a swap.
- **Nothing is freed there.** What's no longer played is handed back, and `Rig::tidy` frees it on the window's thread. `Main` calls it ten times a second; whoever else owns a rig has to as well.
- **What the window shows of the sound** (levels, scope, tuner) is copied by the sound's thread into peaks and rings (`Chain::Heard`, `Tape`), and worked out by the window's. The sound never waits for a picture (D-1053).

## What happens when you...

**turn a knob:** the part calls `Desk::turn` → `Rig::turn` → `Block::set`, an atomic the block glides to. Nothing else in the window is told, as the knob is already where it is.

**add, move, replace or switch a block:** the part calls `Desk::change` with what to do to the rig.
1. `Rig` makes the new block, on the window's thread, while the old sound plays. Up to a tenth of a second.
2. If that throws, nothing has changed and `Main` shows the message.
3. Else `Rig::update` gives the chain its new list, which fades where it differs.
4. `Main::refresh` runs a moment later and every part shows the rig as it has become. Later, because the button that asked may be gone by then.

**Why parts keep no copy of the rig** (D-1026): there's then no way for the window and the sound to disagree, and a new feature can't forget to tell one of them. A part may cache a picture, never a setting.

**open a preset:** `Presets` reads it, finds the files it lacks, times the chain unheard (`Rig::wouldTake`), asks if it's too much, then `Rig::load`. Everything that can be refused is, before the old one stops ([Presets](presets.md)).
