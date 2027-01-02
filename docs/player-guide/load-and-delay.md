# Load and delay

![The bottom line: Player load, cores, Delay, Break-ups, the rate and buffer, and This computer](img/bottom.png)

## What the bottom line says

- **Player load** is how much of the time it has the player needs to work out the sound. *At worst* is the highest it's been. At 100 % the sound breaks up.
- **Cores** is how many of the processor's are working the sound out now.
- **Delay** is the time from the guitar to the speakers, as the sound card tells it.
- **Break-ups** counts the times the sound came too late. Click to count again.
- **This computer**, at the right, is the whole computer's processor and memory. It isn't the same thing: it can be nearly idle while the player has no time left.

Hold the mouse over a block in the chain to see how much of the load is its.

## When the sound breaks up

The player says **Nearly full** in amber, then **Breaking up** in red. If it goes on, it fades the sound out and says so, with what to do. Any of these helps, in the order to try them:

1. **A larger buffer**, in *Sound card*. It adds a few milliseconds.
2. **CPU saver**, in *Advanced*, for the whole chain or only the heaviest pedal.
3. **Another order.** A compressor costs less first than last.
4. **Fewer pedals.** A bypassed one costs nothing, unless its bypass has a buffer in its own circuit.

**A preset that wouldn't keep up on your computer** asks before it opens: in CPU saver, anyway, or not at all. The first time, a long one takes a moment more, as the player times it.

## Cores

A heavy chain is shared between two or three cores, with the same sound and the same delay. *Advanced* has the choice; **Automatic** is best.

**Cores in amber** means that the system didn't give the player the others with the priority sound needs, so it stays on one. On Linux, `rtkit` gives it, which desktops with PipeWire have. Start the player from the desktop, not over ssh. A Mac gives it by itself.

## Where the delay comes from

Click **Delay** for its parts, and **Details** for each block's.

![The delay's parts: the sound card in and out, and each block](img/delay-parts.png)

Most of it is the sound card's. A smaller buffer shortens it. The chain adds very little: with **Low latency** on, pedals in a row add 0.06 ms together, however many there are. Amps and cabs add none.

To compare: sound takes about 3 ms to cross a metre of air, so 6 ms is an amp two metres away.
