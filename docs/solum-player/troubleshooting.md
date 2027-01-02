# Troubleshooting

## No sound

Look for what the player says first: **Muted** by Volume, a message in the bottom line, or *Sound card* in amber.

- **Muted**: press **Mute**, or **M**. The tuner mutes too while it's open.
- **Sound card not found**: plug it in, or choose another in *Sound card*. It plays again by itself once the card is back.
- **Another program may be using the card**: close that program, or choose **JACK** under *Driver* on Linux.
- **In** doesn't move in *Sound card*: it's the wrong input, the guitar's volume is down, or on a Mac the player may not use the microphone. Allow it in System Settings → Privacy & Security → Microphone. An interface counts as one.
- **In** moves but you hear nothing: press **Play a test sound**. If you don't hear that either, it's the wrong output, or the interface's own mixer has it off.
- **The gate is closed**: turn its Threshold down, or bypass it.
- **A block says File not found, Can't be played or Muted**: open it. It says what to do.

## It crackles

- **Break-ups goes up**: the computer can't keep up. See [When the sound breaks up](load-and-delay.md#when-the-sound-breaks-up).
- **Break-ups stays at 0, and the guitar says Input clips**: the interface's input is too loud. Turn its gain down.
- **The meter beside Volume says Clips**: turn Volume down.
- **Only with a fuzz and the guitar turned down**: a fuzz with a lot of gain raises the interface's noise and any scratch in the guitar's pot. Choose your pickup, leave the real volume at 10, and turn the [player's](pedals.md#the-guitars-volume-knob).

## It howls

Your input hears your speakers. Use headphones, turn Volume down, or choose the interface instead of the computer's microphone. See [A laptop's own microphone and speakers](sound-card.md#a-laptops-own-microphone-and-speakers).

## A pedal sounds wrong

- **A fuzz is too loud, bright or fizzy, or doesn't clean up**: choose your pickup, put the fuzz first, and use the player's guitar volume. See [Your pickup](pedals.md#your-pickup).
- **Everything distorts too much, or too little**: set [your guitar's level](sound-card.md#your-guitars-level). Inst has to be on.
- **Harsh and fizzy whatever the pedal**: an amp with no cab. Add one.
- **Dull or boxy**: two cabs. A full-rig capture has one in it already, so remove the other.
- **High notes have odd tones under them**: the pedal is in CPU saver. Set it to high fidelity.

## It's late

Look at **Delay** in the bottom line, then choose a smaller buffer in *Sound card*. On Linux, choose JACK. Bluetooth headphones add far more than the player can show or shorten: use a cable.

## A capture or an impulse response won't open

- **Only 48 kHz ones**: the capture was made at another rate. Look for another capture of that amp.
- **This capture isn't mono**: the same.
- **This WAV is too long**: 2 seconds is the most. A longer one is a room or a reverb, not a cab.
