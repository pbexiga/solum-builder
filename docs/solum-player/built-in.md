# Built-in blocks

These come with the player and need no file. Press the **+**, then **Built in**.

## Noise gate

![The noise gate: Threshold, Decay, its lamp, Listen and Classic](img/gate.png)

It silences the hiss when you stop playing. Put it after the pedals with gain, and before a delay or a reverb.

**Let it set itself:** turn your guitar's volume up, mute the strings with your hand, press **Listen**, and keep them muted for two seconds. The threshold goes a little above the noise it heard.

- **Threshold** is where it closes. Turn it up if hiss gets through, and down if notes are cut short.
- **Decay** is how long it takes to close.
- **Classic** chooses what it listens to. Off, it's your guitar as it comes into the chain, wherever the gate stands. That's the one to use after a lot of gain, where the hiss is as loud as the notes. On, it's the sound that reaches the gate, as in most gates. Each way keeps its own Threshold and Decay.

With a lot of gain a long note is still loud when the string has nearly died, so the gate may end it sooner than you'd like. A lower Threshold or a longer Decay helps.

## Delay

![The delay: Time, Note, Listen, Repeats, Tone, Mix and Tails](img/delay.png)

- **Time** is one beat, from 20 ms to 2 s. Click its figure to type one: `400`, `1.5 s` or `120 bpm`.
- **Note** is how much of that beat lies between two repeats. Under it is what that comes to. *Dotted 1/8* is the bouncing delay of many a riff.
- **Listen** takes the tempo from your guitar: press it, then strike muted strings five times on the beat.
- **Repeats** is how many you hear.
- **Tone** makes each repeat darker than the one before. At the top they're exact copies.
- **Mix**: up to halfway, your playing stays as it is and the repeats come up to it. Past that, your playing goes down.
- **Tails**: on, the repeats ring out when you bypass it. Off, they stop at once. Opening another preset always stops them.

The light by Time flashes with the repeats. With less than 150 ms between them it stays lit.

## Reverb

![The reverb: its Type, Decay, Tone, Pre-delay, Mix and Tails](img/reverb.png)

There can be one in a chain. Each **Type** keeps its own knobs, so you can go from one to another and back. **Mix** and **Tails** are the same for all, and work as the delay's.

| Type | What it's like |
|---|---|
| **Room** | Small, with close walls |
| **Hall** | Wide, slow to begin |
| **Church** | Vast, stone, long |
| **Plate** | Dense and bright at once |
| **Spring** | The one in an amp |
| **Serein** | A wash with no walls |

- **Decay** is how long it takes to die away.
- **Tone** is how much treble it keeps.
- **Pre-delay** is the time before it begins. A little keeps your notes clear of it.
- **Spring** has two more: how many **Springs** there are, and **Dwell**, how hard they're driven.
- **Serein** comes up behind your notes, and has names of its own. **Swell** is how long it takes to come up. **Motion** is how much it moves. **Light** brightens it above the middle and softens it below. **Linger** is its decay, and **Distance** its pre-delay.

## EQ

![The EQ made wide: the curve with its points, the spectrum behind it, the bands' figures, and Level](img/eq.png)

Five bands and a **Level**. You can have several in a chain. With the bands flat, it's a volume: after a pedal to match its loudness, or before one to drive it.

- **Drag a point** on the curve: sideways for the frequency, up or down for how much. Double click it to put it back to 0 dB. The figures under the curve can be typed.
- **Low cut** and **High cut** only go sideways, and are off at their end.
- **Flat** plays it with every band flat, to compare. Press it again and your curve is back. **Hold it** for a second to reset the EQ, its Level too.
- **Spectrum** shows what comes out of the EQ, behind the curve.
- **The arrows** make it as wide as the window, and small again.

| Band | From | To |
|---|---|---|
| Low cut | off | 500 Hz |
| Low | 40 Hz | 500 Hz |
| Mid | 200 Hz | 5 kHz |
| High | 1 kHz | 15 kHz |
| High cut | 2 kHz | off |

For your room or speakers, and not for one sound, use the [Global EQ](seeing-and-tuning.md#global-eq).
