# The chain

The chain, along the top, is the order your sound goes through: from your guitar at the left to your speakers at the right.

![The chain: Guitar, Klon Centaur, ProCo Rat, Noise gate, an amp, Delay, Reverb and a cab, and the + at the end](img/chain.png)

Click a block to open it in the large panel. The amp and the cab have boxes of their own at the bottom, which work whichever block is open.

## Adding a block

Press the **+**, or **A**.

![The + opened: Pedal, Built in, Amp and Cab](img/add.png)

- **Pedal**: a `.solum` file.
- **Built in**: an [EQ, a noise gate, a delay or a reverb](built-in.md). They need no file.
- **Amp**: a NAM capture, `.nam`.
- **Cab**: an impulse response, `.wav`.

There can be 16 blocks in all, with one amp, one cab and one reverb at most. With an amp or a cab in the chain already, its box says which one it *Replaces*.

**You choose by ear.** Click one in the list and you hear it in the chain, in place, while you play. Click others to compare. **Add** keeps the one that's playing, and **Cancel** brings back what was there.

![Adding a pedal: the list, with the Ibanez TS808 Tube Screamer playing now](img/choose.png)

The list shows what's in [your library](presets.md#the-library). **From a file...** opens one from anywhere else.

## Order

A new block goes where it usually does best: delay and reverb between the amp and the cab, and the rest before the amp. Drag it anywhere afterwards.

- **Old fuzzes go first,** straight after the guitar. See [Your pickup](pedals.md#your-pickup).
- **The gate goes after the pedals with gain,** before a delay or a reverb, or it cuts their tails off.
- **The order changes the load too.** A compressor costs less first than last.

## Bypass, replace, remove

- **Bypass**: press the block's footswitch, or double click it in the chain. With the block chosen, **Space** does it.
- **Replace...**, in the block's three dots or a right click on it, puts another in its place, chosen by ear. Another version of the same circuit keeps your knobs where they are. Any other pedal starts as its file has it.
- **Duplicate** puts a second one in.
- **Remove** takes it out of the chain. Nothing brings it back but adding it again, so if you might want it, bypass it.

**Bypass or Remove?** They can sound different. A bypassed pedal is still in the chain, so one with a buffered bypass goes on buffering your guitar, and a fuzz after it doesn't feel your pickup.

## Two with the same name

Two pedals of the same name show what's in their brackets too, as *Fuzz Face (AC128)*, so you can tell them apart.

## Dragging files in

Drag a file from your files into the window. A pedal goes where you let it go, or takes the place of the one under it; an amp or a cab goes to its place; a preset opens. It asks before it replaces anything.
