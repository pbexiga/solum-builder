# First sounds

You need:

- **A guitar and an audio interface**, with the guitar in its instrument input (marked Inst or Hi-Z).
- **Headphones or speakers** on the interface.
- **A pedal**, as a `.solum` file. See [Getting a pedal](#getting-a-pedal).
- **An amp and a cab**, if you don't play into a real amp: a NAM capture (`.nam`) and an impulse response (`.wav`). None come with the player; [Amps and cabs](amps-and-cabs.md) says where to find them.

## The first start

The first time, the player opens **Plug in your guitar** and stays silent until you press **Start playing**.

![Plug in your guitar: the card's delay, Input and Output, Buffer and Rate, Guitar level with its meter, and Start playing](img/first-start.png)

1. **Input**: choose your interface, and beside it the input your guitar is in.
2. **Output**: the interface again, and the pair your headphones or speakers are on. **Play a test sound** is heard left, then right.
3. Strum. The **In** meter should move.
4. Turn the interface's gain all the way down and leave **Guitar level** at 12.5 dBu. That's close for most interfaces; [Your guitar's level](sound-card.md#your-guitars-level) has the exact way.
5. Press **Start playing**.

## Build a chain

![An empty player: Pedal, Built in, Amp and Cab](img/empty.png)

1. Turn **Volume**, at the bottom right, well down.
2. Click **Cab**, then **From a file...**, and open your impulse response. With a cab in first, an amp is never heard without one, which is harsh. An amp-only capture needs a cab; a full-rig capture has one in it already.
3. Click the **+** in the chain, then **Amp**, and open your capture the same way.
4. Click the **+**, then **Pedal**. You hear the one you click at once. **Add** keeps it.
5. Turn Volume up slowly.

**Save**, at the top, keeps it all as a preset.

If your first pedal is a fuzz, choose your pickup too: click **Guitar**, at the start of the chain. [Pedals](pedals.md#your-pickup) says why.

## Getting a pedal

Pedals are written by Solum Builder, from a circuit you've drawn or one of its starters. For now that takes one command, in a terminal, wherever `solum` runs:

    solum live my-pedal.json --player my-pedal.solum

With Solum Builder in Docker, run it in the container, from the folder with `compose.yaml`. The file lands in your data folder:

    docker compose exec solum-builder solum live /data/circuits/my-pedal.json --player /data/my-pedal.solum

It checks that the circuit can be played live and then writes the file, with all its knobs and switches. It may ask:

- **Which footswitch is the bypass**, when one is drawn. Its suggestion is usually right.
- **Whether to write it anyway**, when nothing comes out of the circuit or it goes wrong at some setting. It says what's wrong, so that you can put it right in Solum Builder first.

Then open it with **+** → **Pedal** → **From a file...**.

If the player says the pedal **was made with a newer version**, press **Get the latest version** and install it.
