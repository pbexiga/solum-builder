# The sound card and your guitar's level

**Sound card**, at the top right, has everything about your interface. The player remembers it on this computer; none of it is in a preset.

![The Sound card window: the card's delay, Input, Output, Buffer, Rate, and Guitar level](img/sound-card.png)

## Input and output

- **Input** is the interface and the one input your guitar is in.
- **Output** is where you listen: a pair, such as **1 left, 2 right**, or a single output for mono. The player is mono, so both sides of a pair get the same sound. The output can be on another card than the input.
- **Driver** is only on Linux. Choose **JACK** when it's there: it has the shortest delay, and PipeWire provides it on most desktops.

If outputs past the first two are silent, look at your interface's own mixer: on many, it decides what they play.

## Buffer and rate

- **Buffer** is how much sound is worked out at a time. Smaller is a shorter delay and harder work. Use the smallest that doesn't crackle: 64 or 128 for most computers. The large figure at the top is the card's own delay, in and out, and follows your choice.
- **Rate** is best at **48**, and anything from 44.1 kHz up will do. The player always works at 48 kHz inside, so a higher rate doesn't sound better. Another rate is there to match a recording project or other gear, and adds about a tenth of a millisecond.

## Your guitar's level

A pedal clips by how many volts reach it, so the player has to know how many volts your guitar gives. Too low and a distortion sounds too clean; too high and a clean boost breaks up. There are two ways to set it, as two buttons beside **Guitar level**.

**Gain all the way down** is the exact one.

1. Plug into the instrument input (Inst or Hi-Z), and switch Inst on if it's a switch.
2. Turn the input's gain all the way down.
3. Set the knob to the input's maximum level, from the interface's manual or specifications. It's given for the *instrument* input at *minimum gain*, in dBu. If it's in dBV, add 2.2.

12.5 dBu is right within about 1 dB for most interfaces. Among the exceptions, MOTU's M series is 16, and SSL's 2 and 2+ are 15. **In** stays low this way, and that's fine.

**By the meter** needs no manual, and is less exact. Strum as hard as you ever do and turn the gain up to just before **In** clips. The player takes that strum to be about 1.1 V, as an ordinary guitar's is. Do it once, and not again for each guitar: otherwise a weak pickup and a hot one would drive a pedal just the same.

If **Input clips** shows on the guitar in the chain, the interface is cutting off your peaks. Turn its gain down.

## When the cable comes out

Pull the interface out and the player goes silent, says so at the bottom, and *Sound card* turns amber. Plug it back in and it plays again by itself, as it was. It never goes over to another card on its own.

## A laptop's own microphone and speakers

A computer's microphone hears its speakers, and through a pedal with gain the sound goes round and howls. So with that pair the player starts muted and says why. Plug in headphones or an interface, or press **Play anyway** if you're sure.

It can only tell for a microphone and speakers that are both built in. With a separate microphone near separate speakers, keep Volume down.
