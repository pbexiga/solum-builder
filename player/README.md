# solum-player

Plays a pedal drawn in Solum Builder live: guitar in, any chain of pedals, a NAM amp, a cab and EQs, out. It isn't released yet: more is still to come. The pedals are played by [solum-engine](../engine/README.md); there's no Python in the player.

## Building it

    make player

puts `solum-player` in `build/player/` (`solum-player.app` on a Mac). On Linux it's built in a container, so nothing is installed on the computer. On a Mac it needs Apple's command-line tools (`xcode-select --install`). It's built for the computer it's built on. The first time it fetches JUCE and NAM's core, pinned in `build.sh`.

## Playing it

**[Solum Player guide](../docs/solum-player/README.md)**: the sound card, the chain, pedals and the guitar, presets, and what to do when something is wrong. *Advanced* → *About* → *Guide* opens it.

## A pedal's file

    solum live my-pedal.json --player my-pedal.solum

writes it, from the app's image or wherever `solum` runs. What's in it: [solum-file.md](../docs/maintainer/solum-player/solum-file.md).

- **The bypass.** With a footswitch in the circuit it asks which one is the pedal's bypass, and suggests the one called *Bypass*. When neither of its positions is called *Bypassed* it asks in which the pedal is bypassed too, and suggests the one where the circuit lets the sound through unchanged. `--bypass SW2`, or `--bypass none`, answers beforehand, with the position it would have suggested.
- **Its power is on:** cables in, and a battery's switch on and left out of the player. It says so when that changes anything.
- **When a circuit can't be played** it says which part and why. When nothing comes out of it at any setting, or it goes wrong at some, it asks before writing it (`--anyway` answers yes beforehand). One that cuts out only in CPU saver is written, if you say so, for high fidelity: the player then keeps it there.
- **One written by an earlier player** has to be written again.

## How it works

| File in `src/` | What |
|---|---|
| `rig` | the guitar, the blocks and how they're set: what a window, a preset or a plugin works with (D-1025) |
| `preset`, `source.h` | the `.solumpreset` file ([its shape](../docs/maintainer/solum-player/solumpreset-file.md)), and finding the files that aren't in one (D-1028) |
| `library`, `shelf.h` | one shelf of the library, a folder of presets, pedals, amps or cabs: groups, stars, renaming, moving, the trash (D-1031, D-1033); what the four are called |
| `session` | which preset is playing, and whether something in it isn't saved |
| `chain` | plays them: the sound card's samples to volts, the blocks in order, each fading as it comes and goes, the volume; and where pedals in a row are played at twice the rate ([why](../docs/maintainer/solum-player/oversampling.md)) |
| `doubler` | the way up to twice the rate and back, by solum-engine's filters (D-1046) |
| `block.h` | what a block is |
| `pedal` | solum-engine with its knobs gliding, its switches thrown and its warp filter |
| `pedal_file`, `control`, `json.h` | the `.solum` file ([its shape](../docs/maintainer/solum-player/solum-file.md)); a knob or a switch and its resistors |
| `guitar` | the guitars offered, from `data/guitar.json` |
| `amp` | a NAM capture, through NAM's own C++ core |
| `cab`, `wav` | an impulse response at unit energy; reading WAVs and changing their rate |
| `eq` | the built-in EQ, a block like the others; the global EQ is another one, at the chain's end (D-1054) |
| `gate` | the built-in noise gate and its *Listen* (D-1048) |
| `echo` | the built-in delay and its *Tails* (D-1050); `delay` is the window about how late the sound is |
| `adds` | what the delay and the reverb share: Mix, and *Tails* (D-1050) |
| `reverb` | the built-in reverb: its types, their own knobs, one fading into another (D-1051) |
| `tank` | where a reverb's sound goes round and dies away: Decay, Tone, Pre-delay, Swell and Motion |
| `spring` | the spring reverb's own way of doing that |
| `filters` | the bands of any equaliser: that one's, the amp's five sliders and the cab's two cuts (D-1032) |
| `levels.h`, `loudness.h` | volts and dBu, a gain that moves smoothly, the highest peak; how loud a sound is to the ear (D-1052) |
| `team` | the chain's blocks shared between cores within the buffer (D-1035) |
| `load.h` | what it costs, when it's too much, how many cores it needs (D-1036) |
| `trial` | what a chain would cost, before it's played |
| `howls` | whether the sound card's input would hear its output: a computer's own microphone and speakers (D-1080; `howls.mm` on a Mac) |
| `workgroup` | the threads a Mac runs together for the sound card, which the team's have to join (`workgroup.mm`; Linux has none) |
| `computer` | what's asked of the system: real cores, real-time priority, its CPU and memory |
| `delay` | the window behind *Delay*: where it comes from (D-1044) |
| `edge` | the chain at whatever rate the sound card runs: to 48 kHz and back (D-1056) |
| `sound`, `cards`, `sound_card` | the rig at the sound card; the card that was chosen, missed when it goes and picked up when it's back (D-1056); the window to choose it, also the first start's (D-1058) |
| `card_choices`, `jack` | what there is to choose of a card, and choosing it; JACK on Linux, with PipeWire's library found and its buffer asked for (D-1058) |
| `app`, `window` | the program; the window as a whole: what's where, what's remembered, the menus |
| `desk.h` | what the window's parts ask of it. A part shows the rig and changes it only through here |
| `presets` | everything the window does with the library, the presets and the global amp and cab |
| `sheets` | the windows inside the window, one over another: questions, names, what went wrong |
| `glass` | what's behind an open window, blurred and faded (D-1061) |
| `shelf_list` | what's in the library as lists: a row, rows that scroll, a shelf with its groups |
| `preset_list`, `library_window` | the presets under their name; the Library |
| `pick_block` | choosing a block by ear (D-1034) |
| `built_in` | the player's own blocks as a list, and what's said of each (D-1048) |
| `eq_screen` | an EQ as it's seen and dragged: the curve, its points, the bands' figures, *Flat*, Level (D-1054) |
| `global_eq` | the window under *Global EQ*, and what's remembered of it |
| `tuner`, `pitch` | the window under *Tuner*; which note a string plays (D-1055) |
| `gate_card` | the middle of the gate's card: its lamp and *Listen* |
| `delay_card` | the left of the delay's card: Time, Note and *Listen* |
| `learner` | the button *Listen*, the gate's and the delay's |
| `advanced` | the window behind *Advanced* |
| `about` | the window behind *About*, in there: the version, the keys, the licence, *Guide* |
| `newer` | the refusal of a file made with a newer version (D-1087) |
| `links` | the pages it opens in the browser |
| `keys` | what each key does, and the list of them |
| `lost_files` | the window about files that are missing |
| `chain_bar`, `panel`, `boxes` | the chain; the open pedal, EQ or guitar; the amp's and the cab's boxes and Volume |
| `add_block` | the boxes of what can be added: in the window under the +, in an empty player, and the pedal's alone when only that is missing |
| `calm` | whether the system asks for no motion (`calm.mm` on a Mac) |
| `layout` | where any number of knobs and switches stand in a panel |
| `quality.h` | a pedal's own quality, chosen in its menu and in *Advanced* |
| `meters.h` | what the window makes of the levels: how the bars fall, how long a peak stands |
| `in_out`, `out_meter` | the In and Out of a card, lying down or upright; the main out's meter, beside Volume (D-1052), and the guitar's in *Sound card* (D-1057) |
| `views` | the scope and the spectrum: what each shows, their grids, closing to a bar (D-1053) |
| `tape.h`, `spectrum` | the sound as it was a moment ago, copied for them; how loud it is at each frequency, and its held peaks |
| `widgets` | a knob, a fader, the drawn switches, a rotary's stepped knob, a footswitch, the pages' pill, a button that can be held, a part that moves with the sound (`Moving`), the picture of what stands still behind it (`Still`, D-1077) |
| `theme`, `art` | every colour, letter and shape, and how long things take to open: another theme is another one of these, and a part asks the one it's drawn in (D-1063); a type's colour, art and icon |
| `backline` | the second theme: painted boxes with sides, in a dark opening, worn by the road (D-1067); the window's one light (`Light`, `lightOver`); what a theme may add to a box: `worn`, `beam`, `shadow`, `sides`, `swollen` |
| `river` | the third theme: the block in use and its tile are one shape, the boxes pressed into a canvas with the open block's art, buttons as ink, the chain's lines the sound itself (D-1070 to D-1072, D-1074); `passed_on`: how loud it is after each block, for those (D-1075); what a theme may do with the ground: `ground`, `outline`, `hanging`, `clear`, `wires` |
| `passing` | what moves from block to block: Backline's cards, `Passing`, River's shape, `Flowing`, and its colour as a block is switched, `Draining` (D-1076); and what comes out from the top bar, `Drop` (D-1068, D-1071), which fades in Classic, where the rest do nothing; and `Fade`, one theme giving way to another (D-1079) |
| `themes` | the themes there are, and where one is picked, in *Advanced*; `data/themes/` has the picture of each (D-1064) |
| `render` | `solum-player-render`: a WAV through the same rig, with no sound card, and changes made to it on the way |
| `look` | `solum-player-look`: a picture of the window with a rig in it, and what's where, with no screen: for the tests and the guide. `made_up_card.h` is the sound card it can play on |

Between blocks it's volts. Levels are those of Solum Builder's renders (`solum/audio/render.py`): the capture's `input_level_dbu`, or 12 dBu when it has none, and the amp's Input on top; what comes out of an amp is volts again, full scale being 12 dBu. The player puts the pickup chosen into the pedal's element list and takes your real one out first, with a filter for each volume pot (D-096).

`make player-test` plays the same clip through `solum-player-render` and through Python, and fails when the difference is louder than 80 dB under the sound. It also opens the window without a screen, with every starter and with awkward numbers of controls, and presses things. It runs on Linux, after `make player`; `make check` never builds or tests the player.

**[Maintaining solum-player](../docs/maintainer/solum-player/README.md)** has the rest: how the layers and threads fit together, adding a block, a window or a theme, the formats, the tests, and why things are as they are.

It uses `engine/` only through its C interface, and takes its fonts and logo from `web/`. Nothing outside `player/` depends on it.

*Solum* and the logo aren't licensed with the code: see [TRADEMARKS.md](../TRADEMARKS.md).

### The themes' pictures

*Advanced* shows each theme by a picture of the window, `data/themes/NAME.png`, 332 by 202. All have the same chain, so that only the theme differs: a Fuzz Face, a bypassed Klon Centaur, the Aion Bluesbreaker open (it has knobs and switches), an amp, a cab and the EQ, with a chord playing for the scope and the spectrum. To take one, give `solum-player-look` that rig with `--size=1280x780 --sharp --card --any-priority --guitar=CHORD.wav --hard=2`, `--press` the Bluesbreaker, save the preset so that it isn't marked as changed, `--use-card="One card:128" --play=2`, and make the picture smaller. River's has no waves in its chain, as the picker draws them over it (`River::onPicture`): take them out of the large picture, each gap filled from what's above and below. Take them all again when the window's layout changes much.
