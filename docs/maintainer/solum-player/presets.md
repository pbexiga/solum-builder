# Presets and the library

| | |
|---|---|
| `Rig::state`, `Rig::load` | all that's a preset's, as JSON and the files it uses (`Package`) |
| `preset` | that in a `.solumpreset` file ([its shape](solumpreset-file.md)), and finding files that aren't inside |
| `library` | one shelf: a folder of presets, pedals, amps or cabs |
| `session` | which preset is playing, and whether something in it isn't saved |
| `presets` | what the window does with all of these: asks first, opens, saves |
| `lost_files` | the window about files that are missing |

The first four know nothing of windows.

## What's in a preset

**The chain and how it's set, the guitar, Volume, the quality, and the files themselves** (D-1028). A `Source` is a file as it was when it was opened: what plays and what's saved is that copy, so nothing on disk changes a preset behind its back.

- **Why the files go inside:** paths break on another computer, and when a folder is tidied.
- **Why not a zip:** it invites editing by hand. The checksum isn't a lock, as the source is open; it finds a file that broke on its way.
- **Exported, amps and cabs stay out** unless their box is ticked, as a capture is often somebody else's. Pedals always go.
- **No user names:** places are written from `~`, and one with the user's name elsewhere in it is left empty (`placeOf`). A missing file is spoken of by its name alone (D-1073).
- **A file of the same name with other contents is never used unasked.** Files are known by SHA-256.

**What's the computer's and not the preset's:** the sound card and its level, cores, *Low latency*, *Seamless*, the theme, the global EQ, the global amp and cab, the tuner's settings, which views are open. The test for a new setting: would it still be right on somebody else's computer, in another room? Then it's the preset's.

## Changed, never saved, not in the library

`Session` compares all that a preset holds (`print`) with what it was when it was saved. Nothing sets a *changed* flag, so nothing can forget to, and a knob put back takes the mark away. **Anything you add to `Rig::state` counts as a change by itself.**

The player opens the last preset as it was *saved*. Keeping what wasn't would leave nobody knowing what the preset holds (D-1031). So whatever would lose changes asks: *Save*, *Don't save*, *Cancel*.

## The library

`Documents/Solum Player`, with `Presets`, `Pedals`, `Amps` and `Cabs`: ordinary files in ordinary folders, so they can be backed up and moved without the player (D-1031, D-1033).

- **A group is a folder.** There's no database to go stale: the folders are read again at the start, when a list opens and when the window comes to the front.
- **Stars are in `stars.json`** by place and checksum, so they follow a renamed file, and wait 30 days for one that's gone.
- **Nothing is deleted for good,** it goes to the trash. When the whole folder is missing, a disk unplugged say, nothing is tidied.
- **Names:** a preset's and a pedal's are inside their files, an amp's and a cab's are the files' own.
- **Nothing is put there unasked.** A preset has its own copies, so deleting from a shelf changes none.

## The global amp and cab

One pair of the computer's own, in place of every preset's, with one switch (D-1030). In `Rig` they're `pair_`, beside the preset's `all_`; `blocks()` is what's heard.
- **Where they stand, and whether they're on, is the preset's;** the files and knobs are the pair's. `Rig::place` and `Rig::entry` are the two sides of that.
- **`state` is as with the pair off,** always, so the switch never marks a preset changed.
- **A preset without an amp doesn't hear the global one** (D-1085). `Rig::waiting` says which of the pair that is, and `makePlace` puts in a *place* for it: a block of kind `amp` with no `file`. That changes the preset.
- **`remove` takes the place out of the preset,** with the preset's own in it. Only `clearGlobal`, *Clear* in *Advanced*, empties the pair's.
- **Places count towards the 16 blocks,** heard or not, so that what's saved always opens.

## Changing the format

**The number (`kFormat`) goes up with every change,** as the builder's `schema` does (D-1087). An older player then refuses the file whole, with `Newer`, and says to update: passing over what it doesn't know, it would play it wrong and lose that when it saved.

**Older files always open,** and are written in the new format when they're saved:
- **A new control:** one that isn't in the file is where it starts, so make that the setting that changes nothing.
- **A control whose meaning or range changes:** better a new `ref`, and the old one read where it's found.

Then:
1. `Rig::state` and `Rig::read` (or `Rig::made` for what isn't a block's), one beside the other.
2. Clamp what's read: a file can hold anything.
3. [solumpreset-file.md](solumpreset-file.md).
4. Tests in `test_preset.py`: there and back; a file without the field; one with nonsense in it. `unpacked` there opens a preset in Python.
5. Keep a preset of the old number under `tests/fixtures/`, and load it in a test.

The `.solum` file goes by the same rule ([solum-file.md](solum-file.md)). Its one writer is `solum/realtime/pedal.py`, and its version (`FORMAT_VERSION` there, `kVersion` in `pedal_file.cpp`) is the same number in two places.

**Nothing has been released yet,** so no old file is owed anything. That ends with 2.0.
