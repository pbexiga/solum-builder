# Troubleshooting

## The Mac app doesn't start

Its window says *Solum Builder couldn't start* and names the log, `~/Library/Logs/Solum Builder/solum.log`. Quit (Cmd-Q) and open it again; if it keeps happening, send that file with your report. If macOS won't open the app at all, the first time or after an update, see [Installing](mac-app.md#installing).

## No new version shows

The line at the bottom right comes only once a day, only with **Check once a day for a newer Solum Builder** on in File → **Settings…**, and only for a release that GitHub has published (a draft doesn't count). Help → **About Solum Builder** → **Check for updates** checks at once and says what went wrong, for example when GitHub can't be reached. If you closed the line with **×**, it comes back for the next version. A build you made yourself has no setting and doesn't check ([Updating](updating.md)).

## The page shows only empty frames after an update

The browser mixed new scripts with old ones from its cache. Reload once with **Ctrl+Shift+R** (Cmd+Shift+R on a Mac).

## "Can't simulate yet: …"

Something in the drawing stops the simulation: a net with no DC path to ground (two capacitors in series with nothing else on the net between them), a chip with no power, a DC source on V+, a model that isn't in the library. The banner says which; click it to select the part or net it names. Problems lists it with the fix. A half-drawn circuit says this until it's wired.

## "The pedal has no power: …"

Every supply is cut off by a plug: the battery by a jack with no cable in (or a TRS one), or the Power menu's supply by the DC jack with no plug in (*The pedal has no power: DC has no plug in.*). Chip models make up a few volts when they have no supply, so the app shows no voltages, curves or render rather than numbers that aren't real. Click the message to select the jack, then set its switch in **Knobs & switches**: *Cable in* (or *TS cable*) for a jack, *Plugged in* or *DC jack* for the DC jack. See [Power](power.md#no-power).

## "Can't simulate: … It got stuck at …"

ngspice couldn't find the circuit's DC voltages, or its time step became too small, and it names where it gave up. Click the message to select that part. It's where to look first, not always the cause: check its value and model, and the parts wired to it (a transistor with a model card that's way off, positive feedback, an extreme value). Undo the last change to see if it caused this.

## The curve is greyed out

The Frequency pane greys its curve when a stage is stuck (an op-amp at a supply, a transistor fully on or off): a small-signal curve means nothing then. Fix the bias first; Problems names the stage, and [Bias & headroom](bias-and-headroom.md) can centre it.

## Nothing happens when I change something

Results are from the last run. With **Auto-run** off, press **▶ Run** (Ctrl+Enter); the line *The circuit changed since these results* says when they're out of date. Turning a knob always runs again.

## A part does nothing

A part joined by only one pin is left out of the simulation; Problems names it (*Part not wired in*). Check that each wire ends on the pin's end: a wire that stops beside a pin doesn't connect. Probe the part: its pins table shows which net each pin is on.

## Two nets I didn't mean to join are one

Every label with the same name is one net, and so is everything on V+, V− or ground. *Two names on one net* in Problems means a wire joins two differently named labels. Probe the net to see its name.

## A dropped block or paste lands somewhere else

A block or a paste that would short something (two of its own nets joined through a sheet wire, a supply on a signal net) moves to a clear spot instead of landing where you clicked. Drag it into place afterwards.

## Runs are slow

Some circuits take seconds to settle: a compressor, a charge pump. The Bias & headroom pane waits for each circuit to settle before measuring and shows its progress. Audio renders simulate every sample and take longer; turn off *Charge pump switching* in the Pedal drawer for renders about ten times faster.

## "The simulator got stuck"

Some circuits make ngspice's DC solve run forever, usually a chip or a model wired the wrong way round. The app stops waiting and says so; after that it can't simulate until it's restarted. Undo the last change, then restart the app (the Mac app: quit and open it again; Docker: `docker compose restart`, or stop and start it).

## An upload is refused

The app says why and what to do:

- **A clip**: it must be a WAV (16-bit, 24-bit or 32-bit float), not silent, and at most 10 s long. Trim it and upload it again.
- **An amp capture**: it must be a `.nam` file. A capture that uses something the app can't play yet says so; try another capture of the same amp.
- **A cab IR**: a WAV under 2 s. A longer one is a room or a reverb.
- Any file over 50 MB is refused.

## "Read-only" in the header

Starters, core blocks and versions marked final can't be changed. File → **Save as…** makes your own copy; a final version can be unlocked in File → **Properties…**.

## A circuit from someone else won't simulate

It may name a model you don't have. A notice says so as it opens, with **Replace with** (our own model of the same part, or one you choose), **Search KiCad-Spice-Library** and **Add a model…**; a card added that way takes the missing model's name, so the circuit simulates with no change to its file. Problems lists each part as *Model not in the library*. See [Models](models.md#a-circuit-naming-a-model-you-don-t-have).

## Where are my files?

In the data folder (in the Mac app `~/Library/Application Support/Solum Builder/` unless you changed it; with Docker `data/` in the app's folder, unless `DATA_DIR` names another): circuits, blocks, models and audio uploads. File → **Settings…** shows where it is ([Settings](settings.md)). The cache folder (`CACHE_DIR`) only holds saved results and the search index and can be deleted at any time; the app rebuilds it.
