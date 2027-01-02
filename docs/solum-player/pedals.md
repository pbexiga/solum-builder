# Pedals

![A pedal's panel: King Nothing, with Gain, Tone and Volume, two switches, its footswitch, and In and Out at the bottom](img/pedal.png)

## Knobs and switches

- **Turn a knob** by dragging it up or down, or with the mouse wheel over it.
- **Click its figure** to type one.
- **Double click** to put it back where its file has it.
- **Switches**: click the switch to go one position on, or a position's name to go straight there. One with more than three positions is a stepped knob.
- **Pages**: a pedal with more than ten knobs and switches has two. Change them with the switch above the footswitch, or by dragging sideways between the knobs.

**In** and **Out**, at the bottom, show how loud the sound is to the ear before and after the pedal. With both bars as long, it's as loud on as off. The white mark is the latest peak. Past the line it's hot for whatever comes next: nothing is cut off there, but the next block may distort more.

## The footswitch

The small words under the footswitch say what its bypass does:

- **Own bypass**: the one drawn in the circuit, with whatever its circuit does when bypassed.
- **True bypass**: the sound goes straight past the pedal.
- **Buffered bypass**: the sound goes past it through a buffer.

When no bypass is drawn, true or buffered is yours to choose, under the three dots.

## Your pickup

![The Guitar panel, buffered, with a Fuzz Face first: it says that the Fuzz Face reacts to the guitar](img/guitar-buffered.png)

Click **Guitar**, at the start of the chain. It's for pedals that react to what's plugged into them: mostly old fuzzes, such as a Fuzz Face or a Tone Bender, and a little a Rangemaster. With other pedals you can leave it at **Buffered**.

**Why it's there.** A real Fuzz Face has a very low input impedance. Plugged straight into a guitar, it loads the pickup, which makes the pickup quieter and darker, and the two work as one circuit. That's a large part of the sound. Your interface keeps that from happening: its input hardly loads the pickup at all. So *Buffered*, a Fuzz Face gets a much louder and brighter guitar than it ever would, and sounds too loud, too bright and too fizzy.

**What it does.** Choose the pickup nearest to yours, and the player does two things:

1. It takes your real pickup's own colour out of the sound, as the interface has recorded it once already.
2. It puts a simulated pickup like it in front of the first pedal, with its coil, its volume pot and a cable, worked out as one circuit with the pedal. The pedal loads that one as it would the real one.

So it isn't a pickup changer. Choosing *PAF humbucker* doesn't make a Strat sound like a Les Paul. Choose the one you're really playing:

| Pickup | For |
|---|---|
| **Buffered** | The guitar goes in as it comes. For pedals that don't react, active pickups, and a guitar that goes through a buffer first |
| **Strat single coil** | Strat-style single coils |
| **Tele bridge** | Tele bridge pickups |
| **P-90** | P-90s |
| **PAF humbucker** | Vintage-style humbuckers |
| **Hot humbucker** | High-output humbuckers |

**Volume pot** is the one in your guitar. It's set to the usual value when you choose a pickup: 250k with the Strat and Tele ones, 500k with the others. Change it only if you know yours is different.

**Which pedal feels it.** The first pedal that's on. Bypass it, and the next one does. The line under the knob says which: *Loaded by the Fuzz Face*. When an amp, a cab, an EQ or a pedal with a buffered bypass comes first, it says that nothing does.

A pedal that reacts says so under its name: **Loads the guitar** when it does, or **Buffered input** when it can't, because you chose *Buffered* or something stands between it and the guitar.

**Between pedals there's always a buffer.** Only the first pedal feels what's plugged into it. So a Fuzz Face after another pedal is brighter and louder than the real pair would be. Put it first.

## The guitar's volume knob

![The Guitar panel with a PAF humbucker and the guitar's volume at 7, loaded by the Fuzz Face](img/guitar.png)

**With a pickup chosen: leave your real volume at 10, and turn Guitar volume in the player instead.**

On a real guitar plugged into a fuzz, the volume knob does more than turn the level down. It also puts resistance between the pickup and the pedal, and that's what makes a Fuzz Face clean up so well. Your real knob can't do that here, as its end of the cable goes into the interface: it only makes the guitar quieter. **Guitar volume** is that same pot, simulated, in the circuit with the pedal. So turn it down and the fuzz cleans up.

- It's an audio (log) pot, as most guitars have: at 5 it lets about a tenth of the signal through, not half.
- **It's in the chain too.** With a pickup chosen, the guitar's circle is this knob: drag it up or down, or turn the wheel over it, whichever block is open. Click it to open the panel.
- **Buffered, it does nothing.** It's greyed out and shows 10; use the guitar's own. Where you had it is kept for when you choose a pickup again.
- **With a pickup chosen but nothing loading it,** as with an EQ first, it only turns the level down.

If you turn both down you turn down twice. If a fuzz sounds thin and gated, check that your real volume is at 10.

The pickup, its pot and this volume are saved in the preset.

## Quality

Each pedal is worked out in one of two ways, under **Quality** in its three dots:

- **High fidelity**: as true to the circuit as the player gets.
- **CPU saver**: a bit over half the work, and no added delay. Loud high notes get more false tones. The harder a circuit clips, the more you may hear; on a mild overdrive, perhaps nothing.
- **Default**: whatever the whole chain is set to, in *Advanced*.

A small leaf in the corner of the panel shows that a pedal is playing in CPU saver. A few circuits can only play in high fidelity, and there CPU saver is greyed out.

## When a pedal can't be played

- **File not found**: its file has gone. **Find it...** lets you show the player where it is now.
- **Muted**: the player can't follow the circuit as it's set, so nothing gets through. Turn one of its knobs back, then press **Start again**.

![A block whose file isn't there: Find it... and Remove](img/missing.png)
