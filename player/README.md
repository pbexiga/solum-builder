# solum-player

Plays a pedal drawn in Solum Builder live: guitar in, any chain of pedals, a NAM amp, a cab and EQs, out. It isn't released yet: more is still to come. The pedals are played by [solum-engine](../engine/README.md); there's no Python in the player.

## Building it

    make player

puts `solum-player` in `build/player/` (`solum-player.app` on a Mac). On Linux it's built in a container, so nothing is installed on the computer. On a Mac it needs Apple's command-line tools (`xcode-select --install`). It's built for the computer it's built on. The first time it fetches JUCE and NAM's core, pinned in `build.sh`.

## Playing

1. Write the pedal's file, from the app's image or wherever `solum` runs:

       solum live my-pedal.json --player my-pedal.solum

   With a footswitch in the circuit it asks which one is the pedal's bypass, and suggests the one called *Bypass*. When neither of its positions is called *Bypassed* it asks in which the pedal is bypassed too, and suggests the one where the circuit lets the sound through unchanged. `--bypass SW2`, or `--bypass none`, answers beforehand, with the position it would have suggested.

   The pedal is written with its power on: cables in, and a battery's switch on and left out of the player. It says so when that changes anything. When a circuit can't be played it says which part and why; when nothing comes out of it at any setting, or it goes wrong at some, it asks before writing it (`--anyway` answers yes beforehand). One that cuts out only in CPU saver is written, if you say so, for high fidelity: the player then keeps it there.
   The file has every position of its drawn switches ([what's in it](docs/solum-file.md)). One written by an earlier player has to be written again.
2. Start `solum-player`. The first time, it asks for your sound card and plays nothing until you press *Start playing*. With a laptop's own microphone and speakers it starts muted and says so, as it would howl: plug in headphones or a sound card. On Linux it uses JACK, PipeWire's too, when there is one: the shortest delay.
3. **Sound card**, at the top right, has all that again: the input the guitar is in, the outputs (two, or one for mono), the sample rate, and the smallest buffer that doesn't crackle (64 or 128 samples). At its top is the card's own delay, in and out, without the pedals'. *Play a test sound* is heard left, then right. **Guitar level**, under it, tells the player how many volts your guitar gives: *Your interface*, further down, has the two ways to set it.
   - **Any rate from 44.1 kHz up will do, and 48 is best:** the player itself always works at 48. Another rate sounds no better, and adds a tenth of a millisecond. It's there to match a recording project or other gear.
   - **Pull the card out** and the player goes silent, says so at the bottom, and *Sound card* turns amber; it plays again when the card is back. It never goes over to another one by itself.
4. **+** in the chain adds a **pedal** (`.solum`), a **built-in** block (an EQ, a noise gate, a delay or a reverb, no file needed), an **amp** (`.nam`) or a **cab** (an impulse response, WAV), while you play. A window shows those in your library, and *From a file...* opens one from anywhere. **Click one and you hear it in the chain**; click others to compare, then *Add*, or *Cancel* to have back what was there. A new one goes where it usually does best: modulation, delay and reverb between the amp and the cab, in that order, and everything else before the amp. Drag it anywhere afterwards. Up to 16 blocks in all. One amp and one cab: with one in the chain, its box says which it *Replaces*. By keys: the arrows and Enter, and Esc closes it.
5. Turn **Volume** up slowly.

**Your guitar** is the first circle in the chain. *Buffered*, it goes in as it comes. Choose the pickup you have and the first pedal that's on loads it, as a fuzz does; the circle is then your guitar's volume: drag it, or click it for the pickup. A pedal that reacts to this says so under its name: *Buffered input*, or *Loads the guitar*.

**Presets.** **Save**, at the top, keeps the whole chain under a name: its pedals, amp and cab, how they're set, the guitar and Volume. The name opens your presets; type to find one. *changed* beside it means something isn't saved, and the player asks before you lose it. Ctrl+S (Cmd+S) saves too, and Page Up and Page Down go from one to the next. The last preset opens at the start.
- **Drag a file in** from your files: a preset opens; a pedal goes where you let it go, or takes the place of the one under it.
- **Seamless preset changes**, in *Advanced*, takes away the short dip between two. A compressor or a fuzz may take a moment to find its level.

**The library.** **Library...**, at the foot of the presets' list, has your presets, pedals, amps and cabs, each under its tab: stars, groups, renaming, deleting (to the trash), Import (several files at once) and Export. *Built in* has the player's own blocks, only to add. *Add to library*, in a block's three dots, keeps the one that's playing.
- They're files, in `Presets`, `Pedals`, `Amps` and `Cabs` in `Documents/Solum Player`; a group is a folder. Copy that folder to back them all up. Files put there by hand show up too.
- Presets have their own copies inside, so deleting a pedal or an amp here changes none of them.

**Amp and cab,** over Volume: *Preset* plays the ones saved in it, *Global* your own pair with every preset. The preset isn't changed by it. *Use in this preset*, in the three dots, copies the global ones into it.

**Mute** stops the sound until you press it again.

## Sharing presets

A preset has everything in it, so it opens on any computer with solum-player.
- **To send one, use *Export...* in the Library.** The pedals go with it. The amp's capture and the cab's impulse response only go if you tick the box: many may not be passed on, and that's yours to check. Without them, their names go.
- **A preset copied by hand from the folder has them inside.** So does a backup.
- **Opening one that came without files:** the player looks where they were, beside the preset, and in `Amps`, `Cabs` and `Pedals` in `Documents/Solum Player`, and knows them by their contents, whatever they're called. For one it can't find it asks: **Find it...**, the same file somewhere else, **Replace...** it with another, **Leave out**, or keep the amp and cab you have now. What you were playing goes on until you choose.
- Folders with your user name in them aren't written in a preset.

[What's in the file](docs/solumpreset-file.md).

## The chain and the pedals

**The chain.** Click a block to open it. **Double click to bypass it**, or to switch it on again. Drag it to move it. Two pedals of the same name have what's in their brackets too. A right click has the rest: *Bypass*, *Replace...*, *Duplicate*, *Remove*; so have the three dots in its panel.

**Keys.** Left and right go along the chain, 1 to 8 choose a block by its place (with Ctrl, 9 to 16), 0 the guitar, and Space bypasses the one you chose. M mutes, T is the tuner, A adds a block. *About*, in *Advanced*, has them all. With a window open they do nothing behind it. They only work in the player, and none of them turns a knob: for playing hands-free there will be MIDI.

**A pedal's panel.** Drag a knob up or down, turn the wheel over it, click its figure to type one, or double click to put it back. Past ten knobs and switches there are pages, at the top right. **Esc** lets go of the block you chose, so nothing stands out while you play; the scope and the spectrum stay with it. Click a block to choose it again.
- **The footswitch** is the bypass drawn in the circuit when it has one, and the small words say so. Otherwise it's the player's: *true*, or *buffered*, chosen in the three dots. Which one that is, `solum live` asks you when it writes the file: the footswitch called *Bypass* unless you say another, or none.
- **Bypass or Remove:** *Bypass* is the footswitch. The pedal is still in the chain, so one with a buffered bypass still buffers the guitar; with *true* bypass nothing of it is heard. *Remove* deletes it from the chain. A pedal you add is on, wherever its switch was when its file was written.
- **Replace...** with another pedal, and that one starts as its file has it. With the same circuit, changed in Solum Builder and written again, your knobs stay where they are. It's known by the name of its circuit's file, so a renamed one counts as another pedal.
- **Quality:** *CPU saver* takes a bit over half the work, and adds no delay. Loud high notes get more false tones: the harder a circuit clips, the more you may hear, and on a mild overdrive perhaps nothing ([where to listen](../engine/docs/how-it-works.md#light-mode)). *Default* is what the whole chain is set to, in *Advanced*.

**The amp's and the cab's boxes** work whichever block is open. The amp's *5-band EQ* comes after the capture, with the sliders of a Mesa/Boogie: 12 dB either way at 80, 240, 750, 2200 and 6600 Hz, and a switch to hear it without them. The cab has a *Low cut* and a *High cut*, off at the end of their ranges. A double click puts any slider back.

**The noise gate** silences the hiss when you stop playing. Put it after the pedals with gain, before a delay or a reverb.
- **Listen** sets it: guitar's volume up, strings muted, press it, and keep them muted for two seconds. The threshold goes a little above the noise it heard.
- **Threshold** is where it closes: higher if hiss gets through, lower if notes are cut short. **Decay** is how long it takes to close.
- **Classic**, off at first, is what it goes by. Off, your guitar as it comes into the chain, wherever the gate stands: after a lot of gain, the sound there is as loud with hiss as with notes. On, the sound that reaches it, as most gates do. Each has its own Threshold and Decay.
- After a lot of gain a long note is still loud when the string has nearly died, so the gate may end it sooner than you'd like: a lower Threshold or a longer Decay helps.

**The delay** repeats what you play, cleanly. A new one goes between the amp and the cab, before a reverb there; it can be dragged anywhere.
- **Time** is a beat, 20 ms to 2 s. Click its figure to type one: `400`, `1.5 s` or `120 bpm`. **Note** is how much of the beat lies between two repeats, and under it is what that comes to. The light by Time flashes once for each repeat; with repeats closer than 150 ms it stays lit.
- **Listen** takes the tempo from your guitar: press it, then strike muted strings five times on the beat.
- **Repeats** is how many you hear. **Tone** makes each darker than the one before; at the top they're exact copies. **Mix**: up to halfway your playing stays as it is and the repeats come up to it; past that your playing goes down.
- **Tails**, on at first: bypassed, its repeats ring out. Off, they stop at once. Opening another preset always stops them.

**The reverb** puts a space around what you play. A new one goes between the amp and the cab, and there can be one in a chain.
- **Type**: Room, Hall, Church, Plate, Spring or Serein. Each keeps its own knobs, so you can go from one to another and back; **Mix** and **Tails** are the same for all, and work as the delay's.
- **Decay** is how long it takes to die away. **Tone** is how much treble it keeps. **Pre-delay** is the time before it begins, which keeps your notes clear of it.
- **Spring** has two, three or five **Springs**, and **Dwell**, how hard they're driven.
- **Serein** is a wash that comes up behind your notes. **Swell** is how long that takes, and at 0 it's there at once. **Motion** is how much it moves. **Light** changes nothing in its middle, lifts the upper mids above it and softens them below. **Linger** is its decay, **Distance** its pre-delay.

**The EQ** has five bands and a **Level**, which turns everything up or down after them, and the whole curve with it. With the bands flat it's a volume.
- **Drag a point** on the curve: sideways for its hertz, up or down for its dB. *Low cut* and *High cut* only go sideways, and are off at their end. Each has its range: Low 40 to 500 Hz, Mid 200 Hz to 5 kHz, High 1 to 15 kHz, the cuts up to 500 Hz and down to 2 kHz. Points can pass each other. The figures under the curve can be typed. Far up or down, the graph goes with the line.
- **Flat** makes every band flat, to compare; pressed again, it's as it was. Move a point while it's flat and that's the new setting. Hold it for a second to reset the EQ, its Level too.
- **Spectrum** shows what comes out of the EQ behind the curve, **Peaks** and **Full range** are as on the spectrum at the right. Each EQ keeps its own, in the preset.
- **The arrows** make it as wide as the window, over the scope and the spectrum.

**Global EQ**, in the top bar, is one more, for the room and your speakers. Every preset goes through it, after Volume. It stays on this computer and is in no preset. Its button's lamp says whether it's on.

**Tuner**, in the top bar, names the nearest note and how many cents flat or sharp it is, for any tuning and any number of strings. It hears your guitar before every pedal, and only while it's open. The sound is muted meanwhile, unless you turn *Mute while tuning* off. The 440 in *A is 440 Hz* can be dragged up or down, or clicked and typed, from 400 to 480; *Reset* brings it back. The needle is at the top when it's in tune. **Strobe** shows bars instead, for the last cent: they drift left when the string is flat, right when it's sharp, and stand still when it's exact. All of this stays on this computer.

**The guitar**, first in the chain, is for pedals that react to it, fuzzes mostly. You can leave it alone: it starts buffered, going in as it comes. A fuzz loads the pickup it's plugged into, which changes its sound, and your interface keeps your real pickup from feeling that, so buffered it's much louder and brighter. When the first pedal is one that reacts so, the panel says it.
- **Pickup**: the one in your guitar. The player takes your pickup's own tone out and lets the first pedal that's on load a simulated one like it instead, as Solum Builder's renders do. It doesn't make one guitar sound like another. When an amp, a cab, an EQ or a buffered bypass comes first, nothing loads it.
- **Volume pot**: your guitar's. It starts at the usual value for the pickup.
- **Guitar volume**: leave your real one at 10 and turn this one, and a fuzz cleans up as it does with a guitar plugged straight in. Your real one only turns the level down. *Buffered*, this one does nothing and is greyed out.

**Your interface:** plug the guitar into its instrument input (Inst or Hi-Z), and choose that input in *Sound card*. **Guitar level** there tells the player how many volts your guitar gives, so that a pedal clips as much as the real one would. Two ways to set it, with the *In* meter beside it to go by:
- **Gain all the way down**, the exact one: the interface's, and the knob at the maximum level of its instrument input, from its manual (dBV plus 2.2 is dBu). 12.5 dBu is right for most, give or take 1 dB; it's 16 for MOTU's M series, for one, and 15 for SSL's 2 and 2+. *In* stays low, and that's fine.
- **By the meter**, which sets the level to 0 dBu: strum as hard as you ever do, and turn the gain up to just before *In* clips. That takes your hardest strum for about 1.1 V, as an ordinary guitar's is. Do it once, not for each guitar, or a weak pickup and a hot one will drive a pedal just the same.

**Along the bottom:** the player's load, and at the right how busy the whole computer is. They're different things: at 100 % of the player's the sound breaks up, even if the rest of the computer is idle. Click the line to count again.
- **Delay** is from the guitar to the speakers. Click it to see where it comes from: the sound card, in and out, as its driver says, and the chain. *Details* has each block's. Pedals in a row share one; a pedal in CPU saver, an EQ or an amp between them parts the row ([why](docs/oversampling.md)).
- **Cores** beside the load are those working the sound out now. In amber, with a mark: the system didn't give the player the others (*Advanced* says more).
- **When it's too much:** *Nearly full* in amber, *Breaking up* in red, and if it goes on the player fades the sound out and says so. A larger buffer, *CPU saver*, or fewer pedals help, and so can another order: a compressor costs less first than last. Hold the mouse over a block to see what it takes.
- **A preset that wouldn't keep up here** asks before it opens. The first time a long one is opened takes a moment more, as it's timed.

**Scope and spectrum:** the chosen block or the *Main out*. The scope has what goes into a block (thin) and what comes out, the spectrum what comes out. The scope's scale is written over it, for one square of its grid. In the spectrum, *Peaks* leaves a line where each frequency has just been, and *Full range* shows 20 Hz to 20 kHz, for hum and fizz. The power button closes either to a bar, and then it costs nothing.

**Advanced:** the whole chain's quality, *High fidelity* or *CPU saver*, and each pedal's own, which can be set on the pedal too, all saved with the preset; and what stays with this computer. **Processor cores** is best left at *Automatic*: a heavy chain is shared between two or three, with the same sound and delay. The system has to give them the priority that sound needs. On Linux that's `rtkit`, which desktops with PipeWire have, for a player started from the desktop, not over ssh. A Mac gives it by itself, and only its performance cores count. Without that priority the player uses one core and says so there.
- **Low latency** (on unless you turn it off): pedals in *High fidelity* add 0.06 ms of delay instead of 0.65, however many there are in a row. The very highest treble, above 10 kHz, comes a touch later than the rest. Turn it off if you're recording and will blend the sound with a clean track of the same guitar: every frequency is then delayed exactly the same, so the two can be lined up. It's kept with this computer, not in the preset.

## How it works

| File in `src/` | What |
|---|---|
| `rig` | the guitar, the blocks and how they're set: what a window, a preset or a plugin works with (D-1025) |
| `preset`, `source.h` | the `.solumpreset` file ([its shape](docs/solumpreset-file.md)), and finding the files that aren't in one (D-1028) |
| `library`, `shelf.h` | one shelf of the library, a folder of presets, pedals, amps or cabs: groups, stars, renaming, moving, the trash (D-1031, D-1033); what the four are called |
| `session` | which preset is playing, and whether something in it isn't saved |
| `chain` | plays them: the sound card's samples to volts, the blocks in order, each fading as it comes and goes, the volume; and where pedals in a row are played at twice the rate ([why](docs/oversampling.md)) |
| `doubler` | the way up to twice the rate and back, by solum-engine's filters (D-1046) |
| `block.h` | what a block is |
| `pedal` | solum-engine with its knobs gliding, its switches thrown and its warp filter |
| `pedal_file`, `control`, `json.h` | the `.solum` file ([its shape](docs/solum-file.md)); a knob or a switch and its resistors |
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
| `about` | the window behind *About*, in there: the version, the keys, the licence |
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
