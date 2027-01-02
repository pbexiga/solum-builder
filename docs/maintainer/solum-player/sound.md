# The sound

`guitar → Edge (to 48 kHz) → Chain: volts, slots in order, Volume, global EQ, mute, clip → Edge (back) → sound card`

## Volts between blocks

A real pedalboard passes volts, and that's what lets any order work (D-1025). An amp takes volts by its capture's `input_level_dbu`, 12 when it says nothing, and its output becomes volts again with full scale at 12 dBu (4.4 V peak). A cab keeps the level. At the end 12 dBu is full scale again, then Volume.

- **The capture's own output level isn't used.** It says what came out of the real amp, a speaker's level: 33 V for some. No pedal is ever given that.
- **12 dBu also marks the level bars,** the same on every block so cards compare (D-1052). Nothing is cut there, only at the sound card's full scale.
- **The interface's full scale is 12.5 dBu** unless the person says otherwise, because 24 of the 30 interfaces looked up are between 11.5 and 13 at minimum gain (D-1057).

## Fades

`Slot` is a place in the chain: a block, how much of it is heard, and the slot it's taking over from. `kFade` is 10 ms.

- **A block fades where it stands and the others play on.** Making the whole chain again and crossing over would cost double and start every pedal from rest; a short mute would be a gap.
- **One at a time crosses,** as both cost their full price meanwhile. A new quality for six pedals goes through them in turn.
- **A fade that has begun goes on to its end,** even when something else is asked for. Giving one up halfway was a click (D-1034).
- **Switched off, a block is played silence** for its `tail()`, then costs nothing. So nothing old comes out when it's switched on. One that holds too much for that has `clear()`.
- **A moved block** fades out and in again, the same object, so its capacitors keep their charge.

**From one preset to another** (`Chain::setAll`, D-1029): a 20 ms dip, so only one chain is worked out at a time. *Seamless* plays both for 50 ms and can take twice the CPU, so it's a setting and off at first.

## The guitar

Buffered unless a pickup is chosen. An interface's input keeps the real pickup from feeling the pedal, and a fuzz is made by that loading: buffered, a Fuzz Face has 17 dB more gain at 100 Hz and 29 at 1 kHz (D-1019).

- **With a pickup chosen** the real one's colour is filtered out and the chosen one is simulated into the first pedal that's on. The filter depends on the volume pot, so the pots are a list and not a number to type.
- **Guitar volume is a knob** because the real one can't be told from playing softer. The real one stays at 10.
- **Buffered, that knob does nothing** and is grey: a second volume that only turned the level down looked like the one that cleans up a fuzz (D-1037).
- **A pedal that one footswitch could make the first** is kept ready both ways (`Entry::pedals`), so the press is as quick as any other.
- **The guitar isn't in a pedal's file.** Only the guitar's own lines differ between one and another, so the player puts them in, from `data/guitar.json` (D-1024). `scripts/player_guitar.py` writes that from the builder's pickup guide, and a test fails when they differ.

## Twice the rate

In high fidelity pedals run at 96 kHz and share one way up and one down. What that is, and how it changes while you play: [oversampling.md](oversampling.md). CPU saver is 48 kHz with no filters. A pedal whose file says `cpu_saver: false` always plays in high fidelity: playing can make it cut out otherwise (D-1041).

**Why there are two kinds of filter** (*Low latency*, D-1044): the quick ones take a tenth of the delay, but the highest treble comes a touch late. That matters to somebody blending the sound with a clean track, and to nobody else, so it's on at first. It's about the computer and the fingers, so it isn't in the preset.

## Cores

`Team` cuts the buffer into pieces of 16 samples, and whoever is free takes the next block whose piece is ready (D-1035).

- **Why not a buffer handed from core to core:** a little quicker, but 2.7 ms more delay on three.
- **Why at most three:** two do nearly all the good, and a fourth gains nothing. What's left is the heaviest pedal, which can't be split.
- **A helper without real-time priority isn't used.** The sound would wait for it: on a Mac, with the helper at ordinary priority and outside the card's workgroup, two cores were worse than one (195 % at the busiest, against 86).
- **JUCE can't be asked whether joining a workgroup worked,** so `workgroup.mm` finds the card's group by comparing and joins by itself.
- **The sound must be the same however it's cut,** so what a run does is settled as it begins (`Slot::quiet_`, `comes_`), and fades count whole samples. When you add state to a slot, keep that.

## When it's too much

`load.h` measures the share of a buffer's time the whole chain took, whatever cores did it (D-1036).

- **Two rules mute it:** late buffers adding up to a tenth of a second within two seconds, or three a second for three seconds. Counting late ones in a row doesn't work: they rarely come more than three together. The first rule also keeps clear of the 0.2 s after which Linux may end a program with real-time threads.
- **Muted, the chain isn't worked out at all,** and the core is let go.
- **Before a preset opens** `trial` plays two hard-picked notes through it, unheard. For several cores the time is reckoned from what each block took, with 30 % added. Adding up pedals timed alone was tried: their order can cost more than anything else.
- **A single added pedal isn't timed first.** It would be a wait at every one, and the warnings are there.

## The sound card

- **Inside it's always 48 kHz.** Captures are made for it and every check is done there. `Edge` converts for other rates, and belongs to the chain and not to the card's code, as a plugin needs it too (D-1056). Its filter is a formula, so any two rates will do and no sample waits for a later one.
- **The player never takes another card by itself,** though JUCE would: from a computer's own microphone to its own speakers an amp howls. `Cards` looks every two seconds for the one chosen.
- **A card has gone when it hasn't asked for sound for 1.5 s.** ALSA's thread just ends and JACK stops asking; no message comes.
- **Every new card is silent** until `Cards` has seen that it's the right one (`Sound::allowed`), as JUCE on a Mac changes over by itself.
- **JACK comes first on Linux,** for the shortest delay. `jack` loads PipeWire's library by its path, where only `pw-jack` finds it on Debian, and asks for the buffer by `PIPEWIRE_QUANTUM` (D-1058).
- **`howls`** mutes only a computer's own microphone with its own speakers. Listening for a howl instead would be loud before it was sure, and would stop feedback somebody wants (D-1080).
