# Files and versions

Your circuits and blocks are plain JSON files in the app's data folder (`DATA_DIR`; see the README). Nothing is saved until you save it: the chip after the name says **Not saved** while there are changes to keep, or **Never saved** for a sheet that has no file yet, and the browser tab's title starts with •. Back the data folder up.

## The File menu

- **New sheet**: an empty sheet with the guitar input and the amp.
- **New from starter**: one of the classic circuits that come with the app (read-only), listed by kind: Boost, Overdrive, Distortion, Fuzz, Compressor, Tube.
- **Open…**: your circuits. See [Opening a circuit](#opening-a-circuit).
- **Save** (Ctrl+S): saves over the open file. A new sheet, a starter or a read-only file asks for a name instead.
- **Save as…**: a copy under a new name, in My circuits.
- **Import…**: a Solum Builder file from somewhere else becomes a new circuit of yours. See [Importing a file](#importing-a-file).
- **Properties…**: the name, type, tags and description, with the file's details.
- **New major version…**: keeps the current version as final and carries on with the next.
- **Export…**: the parts list and build package. See [Export and build](export.md).
- **Delete this circuit…**: removes this version's file, after asking. It can't be undone; other versions stay.

Opening something else, or closing the tab, with unsaved changes asks first: **Save**, **Don't Save** or **Cancel**.

## Renaming

Click the **pencil** after the name in the header. The name becomes a box and the pencil a tick: type the new name, then press Enter or click the tick. Esc, or a click elsewhere, puts the old name back. A name that's empty or already taken is said under the box.

For a saved circuit the file is renamed at once, every version's file with it; changes you haven't saved stay unsaved. A starter, a core block or a final version can't be renamed, and the app says why.

## Importing a file

![File → Import… with a circuit file chosen](img/import-dialog.png)

File → **Import…** takes a Solum Builder file from somewhere else: a circuit or a block someone sent you, or one an AI assistant wrote. **Choose File**, and **Save it as** fills in with the file's own name; type another if you already have one called that. **Import** saves it as a new circuit (or block) of yours and opens it. It takes only the `.json` files Solum Builder saves, not SPICE netlists or other programs' schematics, and says so if you pick one. A file copied straight into the circuits folder shows in Open… too.

## Opening a circuit

![The Open dialog](img/open-dialog.png)

File → **Open…** lists your circuits in two sections: **Recent** (the last three saved) and **All circuits**. Type in **Search** to find one by name, type, tag or part model: only the matches show. Each circuit's type and tags show as chips after its version; click one to list only the circuits of that type or with that tag (it types `type:fuzz` or `tag:germanium` in the search box, and clearing the box clears it). You can type it too: `type:` finds a circuit by either of its types, `tag:` by a whole tag or a type, case ignored, so `tag:fuzz` finds a fuzz but not a circuit named *Fuzz test* or tagged *fuzzy*. Quote a tag with a space, `tag:"high voltage"`; anything else in the box is searched as before, so `type:fuzz germanium` is the type and the word. **Current only** hides older versions (switch it off to see them); **A–Z** and **Z–A** sort All circuits. Click a circuit to open it. **Cancel** (or Esc), beside the search box, closes the dialog.

In the Mac app, the pop-out button beside the dialog's title (*Show the folder in Finder*) opens your circuits folder in the Finder, to back up, copy or send a file. A browser can't open a folder on the server's machine, so it has no such button; File → **Settings…** shows where the folder is.

## Versions

Every file has a version, shown after its name: *v1.0*, *v1.12*.

- Each save that changes something counts the minor number on: v1.0, v1.1, v1.2… A save with no changes leaves the file alone.
- **New major version…** keeps the saved version as **final** (read-only) and carries on in a new file at v2.0, under the same name. Each major version is its own file (`my-boost-v1.json`, `my-boost-v2.json`); older ones show in Open when *Current only* is off. Unsaved changes are asked about first, so what's kept is what's on disk.
- **Mark as final**, in Properties, makes the current version read-only without starting a new one. **Unlock** (asked first) makes it editable again; its version counts on from where it was.
- **Before a version becomes final**, both run the same check as File → [Export](export.md)'s *Ready to build*, on the last save: a circuit that doesn't simulate, and every build check still open in [Problems](problems.md) (an electrolytic with no voltage rating, a part with no package, …). With nothing open, it goes ahead as usual. Otherwise a window lists what's open, in the same order as Export: click a row to close it and go to its part, or choose **Mark as final anyway** or **Cancel** (Enter is Cancel). A problem you dismissed in Problems doesn't count. Blocks aren't checked: they aren't built on their own.

![Mark as final on a circuit with an electrolytic missing its rating](img/final-check.png)

Starters and core blocks are always read-only: Save on one asks for a name and makes your own copy.

## Properties

File → **Properties…** has:

- **Name**, **Type**, **Tags** and **Description**: an edit, saved with Save.
- **Type** says what a circuit's pedal is: boost, overdrive, distortion, fuzz, octave, compressor, preamp, EQ, filter / wah, modulation, delay or other. A combined pedal can have a second, under **and also**: a fuzz with an octave is found under both. It's a label; nothing in the simulation goes by it.
- **Tags** are any words of your own, comma-separated, for search: `germanium, blues`. A block has no type: the first of its tags that is a kind (`power`, `gain`, `tube`…) decides where it's listed in the Blocks dialog, so put the kind first.
- The file's details: its kind, where it is (`<data>/circuits/…`), its version, when it was last saved and whether it can be changed, with **Mark as final** or **Unlock**.

### The detected type

When a circuit has no type, Solum Builder measures one: how loud and how distorted the output is as you play harder, with the knobs where they are. Properties shows it under the list, *Detected: Fuzz*, with **Keep**; and the first time you save such a circuit, a small note offers it: **Keep** writes it to the file, **Change** opens Properties, **×** leaves it for the next time the circuit is opened and saved. Nothing is written until you choose.

It's a guess. Boosts and compressors are told well; overdrive, distortion and fuzz overlap, and a pedal with its gain turned up reads as the next one along. Octaves, EQs, filters, modulation and delays aren't detected: choose those yourself.

## Undo and History

Every edit is a step: Ctrl+Z undoes one, Ctrl+Shift+Z redoes one. **History**, in the header, lists every step since the circuit opened, newest first; click one to go back (or forward) to it. History starts again when you open a circuit, and saving doesn't clear it.

Turning a knob or flipping a switch isn't a step, and doesn't make the circuit *Not saved*. See [Frequency and knobs](frequency.md).
