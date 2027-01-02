# Amps and cabs

![The amp's box with its Input, Output and 5-band EQ, the cab's with Level, Low cut and High cut, and Volume](img/amp-cab.png)

## Where to get them

The player has no amps or cabs of its own.

- **An amp** is a NAM capture (Neural Amp Modeler): a `.nam` file that plays as one real amp, at one setting of its knobs. Many are shared for free at [tone3000.com](https://www.tone3000.com/). The player plays mono captures made at 48 kHz, which most are.
- **A cab** is an impulse response: a short `.wav` with the sound of a speaker and a microphone. It can be up to 2 seconds long.

**Amp or full rig?** A capture's page usually says. An *amp* capture has no speaker in it and needs a cab: without one it's harsh and fizzy. A *full rig* has the speaker and the microphone in it already: leave the cab out.

To judge a pedal, a clean capture or one at the edge of breakup shows the most. A high-gain one hides what the pedal does.

**Playing into a real amp?** Leave both out.

## The amp

- **Input** is how hard the amp is driven: more, and it breaks up sooner. The line on **In** is the most the capture was made for. Past it, it may not sound as the amp would.
- **Output** is how loud it comes out.
- **5-band EQ** comes after the capture, with the same five bands as a Mesa/Boogie's: 80, 240, 750, 2200 and 6600 Hz, up to 12 dB either way. The switch beside it plays the amp without it. A capture is the amp at one setting, so this is the quickest way to change its tone.

## The cab

- **Level** is how loud it comes out.
- **Low cut** takes boom away, up to 500 Hz. **High cut** takes fizz away, down to 2 kHz. Both are off at the end of their range. A low cut around 80 to 100 Hz and a high cut around 6 to 8 kHz are a usual start.

A double click puts any knob or slider back.

## Volume and Mute

**Volume** is the last knob before the sound card. The meter beside it shows what goes out, and says **Clips** when it's too much: turn Volume down. **Mute** is silent until you press it again. It isn't saved in a preset.

## One amp and cab for every preset

**Amp and cab**, over Volume, has two ways:

- **Preset** plays the amp and cab saved in each preset.
- **Global** plays your own pair with every preset. Use it if you have one favourite amp and want your presets to change only the pedals.

The global amp plays where the preset has its amp, and the global cab where it has its cab. When you switch to *Global* and the preset has no amp, the player asks whether to add yours. On the next presets the amp's card says **This preset has no amp**, with **Add**.

**To choose or change the global ones,** switch to *Global*. With none set the card is empty, and the amp or the cab you add there is the global one from then on. **Replace...**, in its three dots, changes it for every preset.

**Remove** takes the amp or the cab out of the open preset only, as it does any other block. The global one stays as it is. If the preset has its own behind it, that goes too.

**To have no global one,** press **Clear** beside its name in [*Advanced*](settings-and-keys.md#advanced). Do that with the cab if your capture has the cab in it too: then no preset's cab plays on *Global*.

The global pair stays on this computer. **Use in this preset**, in the three dots of the amp or the cab, copies it into the preset that's open.

If you send a preset that you made on *Global*, its own amp and cab go with it, not the global ones. Saving one that has neither offers to put them in.
