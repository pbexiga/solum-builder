# Why pedals in a row share one oversampling

For whoever changes `chain`, `pedal` or solum-engine's filters. What was decided is in D-1044 and D-1046 (`docs/DECISIONS.md`); this is the reasoning, and how it works.

## The problem

A pedal that clips makes harmonics without end. At 48,000 samples a second there's no room above 24 kHz, so what belongs there folds back as tones that aren't in the note. So solum-engine works a circuit out at 96 kHz. That takes a filter on the way up and one on the way down, both flat to 20 kHz and 78 dB down from 28.

At first each pedal did this by itself, up and down again. In a chain that costs two things:

- **Delay.** The filters hold the sound back 31 samples, 0.65 ms. Six pedals: 3.9 ms, which some players feel.
- **The sound between pedals.** A filter that steep can't follow a sharp edge: it overshoots, then rings for a moment. By itself that's not heard. But a pedal whose bias moves with its peaks takes the overshoot for playing harder. The peak of a Fuzz Face going into a DS-1:

| | Peak | The DS-1 comes out |
|---|---|---|
| The true one (worked out at 384 kHz) | 0.42 V | |
| Up and down between them, every frequency in step | 0.46 V, 10 % over | 0.1 dB louder |
| The same with the filters of *Low latency* | 0.52 V, 24 % over | 1.5 dB louder, rougher |
| Nothing between them | as the true one | as the true one |

So the filters that cure the delay make the second problem worse. Leaving them out between pedals cures both. In a real pedalboard there's nothing between pedals either.

## What it does

The sound goes up to 96 kHz before the first pedal that needs it and down after the last (`Stretch`). Between them pedals hand each other 96 kHz.

- **The engine** is made at 96 kHz, where it doesn't oversample by itself. The filters are the engine's own, by `solum_engine_resampler_*`, so there is one design of them. `Doubler` holds both kinds.
- **What can't play at 96 kHz** (a pedal in CPU saver, an amp, a cab, an EQ), when it stands between two that do, steps down and up again by itself. That is one more delay, and it's why such a block parts a row.
- **A noise gate only turns the level,** so it does it at whichever rate the chain has there, and parts nothing (D-1048).
- **A delay only adds to the sound,** which goes past it at the chain's rate: only its repeats go down and up, and it parts nothing either (D-1050).
- **Only what's heard counts.** A pedal bypassed or taken out neither adds delay nor parts a row.

Error against 384 kHz on played notes, in decibels: lower is better (110, 330 and 880 Hz).

| | Each by itself | Shared, in step | Shared, low latency |
|---|---|---|---|
| Fuzz Face, DS-1 | -32, -22, -15 | -43, -35, -30 | -50, -35, -29 |
| Tone Bender, DS-1 | -33, -28, -24 | -39, -40, -33 | -43, -41, -29 |
| Six pedals | -28, -36, -25 | -42, -47, -31 | -53, -47, -31 |
| Big Muff, DS-1 | -1, -25, -10 | -1, -25, -14 | -1, -25, -14 |

The last pair is where it changes little: the Big Muff's own error is most of it.

## What it costs

- **The busiest buffer is busier in a long chain:** six pedals on one core take 28 % as before, but at worst 60 % and not 50. The attack of a note is the hardest to work out. With 31 samples of delay in each pedal it reached them in different buffers; now it reaches them all in the same one. Put the delays back, with a flat EQ between the pedals, and it's near 50 again. Less delay at a buffer of the same length can't avoid this.
- **Harmonics from 24 to 48 kHz reach the next pedal.** They do in real ones. They could fold back more, so it was measured: in twelve stacks no more false tones than before, and 12 to 15 dB fewer after a Fuzz Face.
- **The chain has two rates in it,** and where one ends moves as you play. That's the next part.

## Changing it while you play

Press the only pedal's footswitch and the filters, with their delay, come or go. To drop them in would be a jump.

- **Two ways at once.** `Chain::Wiring` runs the new way beside the old one: 64 samples for its filters to fill, then 240 to go over to it. Each block is still worked out once: it hears a mix of both ways, and what it gives goes on by both. So a change costs a few filters, not a second chain.
- **Often nothing has to change.** When the stretch's ends only move past blocks that are silent, the sound in it is the same, and it's done at once.
- **One thing at a time.** A pedal that needs 96 kHz waits, silent, until its place has it (`readyFor`). A block that takes over from another waits too, and a new way waits for a block that's halfway. A pedal that's removed goes only once no end of the stretch stands on it.
- **What a buffer does is settled as it begins** (`quiet_`, `comes_`), and a fade counts whole samples. Several cores work in smaller pieces than one does, and the sound has to be the same.

**The pickup.** A pedal that loads the pickup is given the guitar itself (`Block::plugged`, `hear`), never what's in the chain before it. The filter that takes the real guitar's colour out lifts the treble by 24 dB, so it must stay at the player's rate: at 96 kHz it lifted another pedal's harmonics above 24 kHz too, while that pedal was being switched off, and that was a click.

## What was considered

- **Each pedal by itself, with the quick filters:** simplest, 0.37 ms for six pedals. The fuzz above is why not.
- **A second whole chain for each change:** the player has that for presets. It doubles the CPU for 50 ms, just when somebody turns to CPU saver because there's none left.
- **The whole chain at 96 kHz:** captures are made for 48, so the amp couldn't, and it would double what it costs.
- **A gentler filter, which overshoots less:** dull treble, or more false tones.

## Where it's tested

`tests/player/test_chain.py`: a row against the same in Python, on one core and three (`test_pedals_in_a_row_share_one_oversampling`); the delay of eleven chains; every kind of change under a held chord, for gaps and jumps (`test_the_way_changes_under_a_chord`). The filters themselves are tested in `tests/sim/test_realtime_native.py`.
