# Maintaining solum-player

For people working on the player's code. How to play it is in [its guide](../../solum-player/README.md); building it in two lines, and what each file in `src/` is, are in [`player/README.md`](../../../player/README.md).

| Page | Read it when |
|---|---|
| [How it's put together](architecture.md) | starting: the layers, the threads, and how a turned knob reaches the sound |
| [The sound](sound.md) | changing `chain`, `rig`, levels, fades, cores, the sound card |
| [Blocks](blocks.md) | adding a built-in block, or changing one |
| [The window](window.md) | adding a window, a control or a theme |
| [Presets and the library](presets.md) | changing what's saved, or where files are kept |
| [Testing](testing.md) | trying a change without a screen or a sound card |
| [Building and releasing](building.md) | adding a file, moving a library to a newer version, making a release |
| [Why it is as it is](why.md) | about to change something that looks odd: the choices that aren't one file's, and what was turned down |

Two formats and one piece of reasoning have pages of their own: [the `.solum` file](solum-file.md), [the `.solumpreset` file](solumpreset-file.md), [why pedals in a row share one oversampling](oversampling.md).

**The reasons are numbered.** D-1046 and the like are in [`docs/DECISIONS.md`](../../DECISIONS.md), each with what was measured and what was turned down. These pages give the short reason and the number. Where the two disagree, DECISIONS.md is right and the page needs mending.

## The rules that hold everywhere

1. **Nothing goes by which pedal is loaded.** No limits, warnings or settings for a particular circuit. What the player says of a pedal it has measured, or its file says.
2. **The player never changes the sound by itself.** It doesn't switch to CPU saver, take a block out or pick another sound card. It says what's wrong and offers a way out. The one thing it does alone is go silent: when the chain can't keep up, and when a computer's own microphone would hear its own speakers.
3. **Nothing in the sound jumps.** Whatever changes fades, in 10 ms as a rule.
4. **The sound's thread never waits:** no locks that can be held long, no memory taken, no files.
5. **All of a change or none.** What can be refused is refused before anything is altered, with a sentence the person can act on.
6. **`engine/` is used only through its C interface,** and nothing outside `player/` depends on the player. So either could be split out.
7. **The reference is Python.** What can be worked out in `solum/` has to match it within 80 dB.
