# Library sections and tags — spec

**Changed by D-530** ([PEDAL-TYPE-SPEC.md](PEDAL-TYPE-SPEC.md)): a circuit has a *Type* of its own. A starter sits under Tube by its tag, else under its main type, not its first tag; Open's rows show the type's chips before the tags', and `tag:` finds types too. Blocks are as below.

Asked by the user, 2026-12-03. Questions answered by the user, 2026-12-03 (see *Answered* at the end). Built in two phases, L1 (sections) and L2 (tag chips and `tag:`), on `library-sections` (D-461, D-462). This is what was built; the phases are in the maintainer's `notes/PHASES-library-sections.md`.

## What it's for

There are 25 starters and 40 core blocks, and both lists are flat and sorted by name. *File → New from starter* is one long submenu, so the Tube Screamer sits between the Tone Bender and the Valvecaster. The Blocks dialog has *My blocks* / *Core blocks* and nothing below that. Builders think in kinds of pedal (a fuzz, an overdrive, a tube pedal) and kinds of block (power, a gain stage, a tone stack). The tags to group them by already exist (schema v2, D-052): Properties edits them and Open's search matches them, but no list shows them.

## What the person gets

### Sections in *New from starter*
The submenu is split into sections, each with a heading. A starter sits in one section only. In this order (agreed with the user, 2026-12-03):

```
New from starter ▸
   BOOST
     Dallas Rangemaster (OC44)
   OVERDRIVE
     Boss BD-2 Blues Driver
     Boss BD-2 (Aion Sapphire)
     Ibanez TS808 Tube Screamer
     Klon Centaur
     Klon Centaur (Aion Refractor)
     Klon Centaur (Aion Refractor, with footswitch)
     Marshall Bluesbreaker
     Marshall Bluesbreaker (Aion Cerulean)
   DISTORTION
     Boss DS-1 Distortion
     Boss DS-1 (Aion Comet)
     ProCo Rat
   FUZZ
     Big Muff Pi (Aion Halo)
     Big Muff Pi (V3)
     Fuzz Face (AC128)
     Fuzz War (Bellum MKI)
     Fuzz War (Bellum MKII)
     Tone Bender MkII (germanium)
     Tone Bender MkII (Aion Deimos, Mode switch)
   COMPRESSOR
     MXR Dyna Comp
     MXR Dyna Comp (Aion Aurora)
   TUBE
     Archibald2022 (Tube Driver)
     Black Eye
     King Nothing
     Valvecaster
```

- **The sections, in the order shown:** a fixed list of section tags, `boost`, `overdrive`, `distortion`, `fuzz`, `compressor`, `preamp`, `tube` (Tube at the bottom), then *Other*. An empty section isn't shown, so *Preamp* (kept for a preamp starter coming soon) and *Other* don't show yet.
- **How a starter finds its section: its own first tag** (the user). A file's tags are an ordered list; the first of them that is a section tag sets the section. So a tube pedal lists `tube` first (`tube, overdrive, high voltage`) and sits under *Tube*; the Big Muff lists `fuzz, distortion` and sits under *Fuzz*. Tags that aren't section tags (`germanium`, `high voltage`) are passed over. A starter with no section tag goes under *Other*.
- Within a section, sorted by name, as now. The open starter stays ticked.
- Headings are plain labels in the menu (not clickable, skipped by the arrow keys). `menus.js` gets a heading item: today a menu has only items, submenus and `"-"` separators.

### Tags on the starters (the data)
Each starter gets the tags its section needs, and the tube ones get their kind of tube supply:
- **Untagged today:** Big Muff Pi (V3) → `fuzz`, `distortion` (like its Aion Halo build); Fuzz Face → `fuzz`, `germanium`; ProCo Rat → `distortion`; TS808 → `overdrive`.
- **Dallas Rangemaster:** `booster` → `boost` (the section's tag; `germanium` stays).
- **Tube pedals:** `tube` moves to the front of their tags (Archibald2022, Black Eye, King Nothing, Valvecaster). The high-voltage ones keep `high voltage` (Black Eye, King Nothing), the others `starved plate` (Valvecaster, Archibald2022): already so.
- Properties' Tags hint says so: *Comma-separated; the first kind (fuzz, overdrive, tube…) sets its section.* (`splitValues` keeps their order.)
- A unit test checks that every starter lands in a named section (none in *Other*), so a new starter needs its tag.

### Sections in the Blocks dialog
Inside *My blocks* and *Core blocks*, sub-headings by kind, the same way: a fixed, ordered list of block section tags, a block under its own first section tag, *Other* last, empty ones hidden, sorted A–Z / Z–A within each as the dialog's order says. The list (agreed with the user, 2026-12-03), from the tags the blocks already carry:

```
CORE BLOCKS
  POWER       9 V power · …, charge pumps, 12 V supplies, Vref
  BYPASS      true, buffered, Klon
  BUFFER      transistor, JFET, op-amp
  GAIN        Big Muff, JFET, op-amp, Rangemaster, Rat
  CLIPPING    diodes to ground, Tube Screamer clipper and tone
  TONE        Baxandall ×2, Big Muff, Fender TMB
  TUBE        HV supplies ×4, starved-plate supply, triode stages ×4
```

The Tube Screamer clipper-and-tone block moves `clipping` ahead of `gain` (built in L1, so it sits under Clipping as listed). The HV supplies and the starved-plate supply move `tube` ahead of `power` in their tags, so they sit under *Tube* (the user: where you'd look when building a tube pedal); the triode blocks already list `tube` first. A unit test checks every core block lands in a named section, as for the starters. *My blocks* are the user's own: theirs untagged go under *Other*, and Properties is where they tag them.

### Tag chips on Open's rows
Each row in *File → Open…* shows its circuit's tags as small chips after the name (as the version tag shows now). Today the tags show only in the row's tooltip.

- **Clicking a chip filters by that exact tag** (the user: the better UX): the search box gets `tag:fuzz`, and the list shows only circuits tagged `fuzz` (case ignored, whole tag: not *Fuzz test*, not `fuzzy`). Clearing the search box clears it, as the search clears.
- `tag:` is part of the search itself, so it can be typed by hand too, works in the Blocks dialog's search the same way, and combines with words: `tag:fuzz germanium`. A tag with a space is quoted: `tag:"high voltage"` (a chip quotes it itself). Several `tag:` terms must all hold.
- A row is a button that opens the circuit; a chip inside it is a small `<span role="button">` (a `<button>` can't sit inside a `<button>`): a click on it filters and doesn't open. Chips aren't Tab stops; the keyboard types `tag:` instead.

### Save as from a starter keeps its tags
Checked in the code: `CircuitStore.create` copies the circuit with its tags, so *Save as…* from a starter keeps them, and the copy shows under the same chips in Open. A unit test pins it.

## How it works
- **Server:** `/api/starters` also returns each starter's `tags` (today: id, name, description). The block listing already carries them.
- **Search:** `matches()` in `solum/store.py` (the one owner of search, D-052) learns `tag:<name>` (`TAG_TERM`; quoted when it has a space): each such term must equal one of the entry's tags (case ignored); the rest of the query matches as before, as one phrase. Circuits and blocks both search through it.
- **Browser:** one pure function groups entries by a section list: given entries and an ordered list of `{tag, title}`, it puts each entry under the section of its own first section tag and returns the sections in the list's order with their rows. It goes in a logic module with no DOM access: `kindSections` in `web/editor/files.js`, beside `listFiles` (built in L1 there rather than in `blocks.js`, since the starter menu uses it too; `blockSections` uses it inside each layer). The menu (`app-menus.js`) and the Blocks dialog (`block-dialogs.js`) both call it; it isn't written twice. The two section lists (starters, blocks) are in `library/sections.json` (below), fetched from `GET /api/sections`.
- **Where the lists live:** in the browser, since sections are display only and the server doesn't need them (like `blockSections` today, D-074). The unit tests that every starter and core block lands in a named section are Python tests reading the same list: the lists go in a small JSON file the browser loads and the tests read (`library/sections.json`), so they're written once.
- **Open's chips:** in `file-dialogs.js`'s row; the chip click sets the search box to `tagQuery(tag)` (`web/editor/files.js`) and runs the search the box already runs.
- **Menus:** `menus.js` gets a `{heading: "Fuzz"}` item kind: drawn as a label, no `run`, skipped by the keyboard.

## Out of scope
- Sections in Open (the user's circuits stay Recent / All circuits; only the chips are added).
- Sections or chips in the Parts palette.
- Editing the section lists in the app (they're fixed; a new kind is a change to the list).
- A tag picker or suggestions in Properties (tags stay a comma-separated text field).

## Decisions
- D-461: the section lists, their order, *Other*, a file's own first section tag setting its section, where the lists live (`library/sections.json`), the menu's heading item.
- D-462: `tag:` in the search (exact tag, through the one search, quoted with a space) and Open's chips.

## Guide pages it affects
`first-pedal.md` (New from starter), `blocks.md` (the dialog's sub-headings), `files-and-versions.md` (Open's chips), and their screenshots: left for V8's docs pass (D-298).

## Answered (the user, 2026-12-03)
1. A starter's section is set by **its own first tag** (the first section tag in its list). Tube shows **at the bottom**.
2. Block sections Power, Bypass, Buffer, Gain, Clipping, Tone, Tube, with the HV supplies under **Tube**: agreed.
3. The Klon is an overdrive: it stays under *Overdrive*.
4. A chip **filters by exact tag** (`tag:` in the search), not the plain text search.
5. *Preamp* stays in the list, hidden until a starter carries it (one is coming soon).
