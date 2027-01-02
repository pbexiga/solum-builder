# Why it is as it is

The choices that aren't one file's, for whoever is about to change one. The rest are with what they're about: [the sound](sound.md), [blocks](blocks.md), [the window](window.md), [presets](presets.md), [oversampling](oversampling.md).

*(the user)* marks what the person who plays it asked for or chose, mostly from drawings or by ear. Those aren't oversights: ask before undoing one.

## What it is

- **A rig for playing, not a place to draw.** Circuits are drawn in Solum Builder. The player opens a file written from there, so the pot model and the netlist keep their one owner, in Python (D-1019).
- **Why it doesn't open the circuit's own file:** it would need the compiler and ngspice again in C++, two owners of everything. And the file holds no circuit: to share a drawing, send the circuit too (the user).
- **Why a program and not a page in the browser:** the delay. A browser often adds 10 to 40 ms, which is fine for hearing a clip and not for playing.
- **In this repository** because the builder and the player share one engine and one file format. It can still be split out: nothing depends on it.
- **No accounts, no downloads, no shop.** Everything is a file on the person's computer.
- **AGPL, as the builder is.** The names and the logo aren't (D-531).

## The chain

- **One straight line, mono.** No splits. Stereo is the first thing after 2.0, with a spec of its own.
- **At most one amp, one cab and one reverb** (the user), and none needed: some captures have a cab in them, and a real amp needs neither.
- **16 blocks.** They all fit in the smallest window without scrolling.
- **A pedal by itself, with a buffer between each.** In real life a fuzz pulls down the pedal before it. Solving two pedals as one circuit was tried on 1,330 pairs and gets that right, typically within 0.03 dB, but two heavy ones cost nearly double. So it's for later, as a choice. **The chain must not come to assume one circuit per pedal.**
- **No pedal is treated apart.** A warning by type was turned down: some fuzzes hardly react to the guitar, and some boosters do.

## Two words for everything

- **High fidelity and CPU saver** (the user), where the engine and older notes say Normal and Light. The window never does.
- **Bypassed** is the only way to silence a block. There was also *Take out*, until three words for nearly one thing had to be explained (D-1061).
- **Player load is never called CPU.** It's the share of a buffer's time it took, 100 % being where the sound breaks up. The whole computer's CPU is at the other end of the line, under its own name (D-1036).
- **No dBu, LUFS or volts where they don't help.** The level bars have no figures: they're for matching one block with another.

## What's remembered, and what isn't

- **Volume starts at -12 dB** in an empty chain, and is the preset's otherwise.
- **Mute is never remembered.** A player that opens silent for no reason seen looks broken.
- **The first start is silent** until *Start playing* (D-1058): it takes the system's own card, which on a laptop is a microphone beside speakers.
- **A new built-in block does something at once** (the user). A delay at 0 % looks broken too.

## The guide

It's read on GitHub and not in the player, and the button opens `main`, so it shows the released one (the user). Its pictures are the real window, in Classic, made by a script, so they can be taken again when something moves.

## Turned down

| What | Why |
|---|---|
| The player changing quality by itself when it's too much | nobody would know why the sound changed |
| A safeguard on *Seamless* | overkill (the user); the note beside it says what it can cost |
| MIDI by way of the keyboard, 1 to 9 as footswitches | performing is MIDI's, later, straight to a block (D-1081) |
| Tapping the tempo with the mouse | the hands are on the guitar |
| A list of interfaces that sets the level | built, and taken out: too much for what it gains (D-1057) |
| A scrolling chain, scrolling knobs | both hide something; a pedal has two pages at most |
| A pop-up offering the library after saving a preset | nobody asked for it (the user): *Add to library* is in the block's menu (D-1033) |
| A tape or analog delay built in | analog ones are to be drawn as circuits |
| A recorder, backing tracks, a metronome | not what it's for (the user) |
| Resampling captures made at other rates | none seen that needs it; they're refused in words |
| Captures with knobs of their own | NAM has no settled format for them yet |

## Known, and left

- **Strong fuzz into a pedal whose bias moves with its peaks** is a little off when each oversamples by itself. The player no longer does; another host of the engine might (D-1044).
- **After *Seamless*,** pedals that find their level slowly are still finding it when they're heard: a Dyna Comp most of all (D-1029).
- **On very compressed sounds** the gate shortens long notes, as they're loud when the guitar has nearly died.
- **A separate microphone by separate speakers** isn't recognised as a pair that would howl: no system says what's at the end of a cable.
- **The tuner** is at its worst on a string within a few hertz of the mains', once it's as quiet as the hum (D-1055).

## Later

Joined pedals, MIDI, stereo, updates for a pedal inside a preset, Windows, and last a VST3/AU plugin. What's kept ready for the plugin: no globals, one value for the whole state, the rate's conversion outside the sound card's code, a chain that says its delay, any buffer size, a window of any size.
