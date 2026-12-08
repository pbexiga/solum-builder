# Several boards per circuit — spec

Asked by the user on 2026-12-07, after the 1.4.0 release, and built on 2026-12-08 (D-477 to D-480). It replaces D-373's "one board per circuit". The board decisions behind it: D-370 (the Board view and its own undo history), D-372/D-373 (size, auto-grow), D-386 (the kept board in the build package).

## What it's for

A circuit used to have one stripboard. Trying another layout, by hand or with *Lay it out for me* (which replaced the whole board), meant losing the one you had. Now the builder keeps up to three layouts of the same circuit, goes back and forth between them, compares them side by side, and says which one gets built.

## What the person gets

### Up to three boards, as tabs (D-478)
- A circuit starts with one board and shows **no tabs** while it has one: only a small **+ Board** button on the board's bar, beside **Hide parts** and **Flip**.
- With two or more boards, a tab strip runs across the top of the board, as in a browser (mock-up A, chosen by the user on 2026-12-08): the tabs, **+**, **Compare**, then Hide parts and Flip. The needs card sits at the canvas's far right, so they follow the tabs instead of going to the far right.
- **+** offers **Copy this board** or **Empty board**, up to three boards (greyed at three: *Three boards already: delete one to add another.*). A new board takes the first free letter (A, B, C).
- Rename a board with a double-click on its tab or *Rename…* in the tab's menu. A rename is a step in the history: it amends every board's history.
- A tab's **×** deletes the board after asking (*Delete board B? Its layout goes with it. Edit → Undo brings it back.*). **Ctrl+Z right after brings it back**, with its own history.
- Each board keeps **its own undo history** (D-370 extended, D-477). The tabs' own steps (add, rename, delete, move the mark) are steps in the history of the board showing (`withTabsOf`).
- An empty board is a tab whose layout is null. *Clear board* empties the board showing and keeps its tab.

### The board to build (D-478)
- **Exactly one board is always the one to build**, so Export never has to ask. At first it's board A; *Mark as production build* in another tab's menu moves the mark. Its tab carries a **Build** badge.
- Deleting the board to build asks which board takes over, with one button per board.

### Schematic edits reach every board (D-478)
- A part added to the schematic appears in every board's tray. A part deleted from the schematic is named on every board that holds it, with **Clear them** (this board) and **Clear from every board** (`gone_elsewhere`).
- Each board is checked on its own. The Warnings, Nets and Notes panes and the Problems panel's board rows are for the board showing. With several boards a board row names its board (*Board B: …*). *Ready to build* and *Mark as final* check the board to build (*Board A (Build): …*).

### Compare, view only (D-479)
- **Compare**, shown with two or more boards, opens a sheet: each board read-only at one scale, its size line over it (holes, mm, cuts, links, wires, and the Build mark) and its check under it (*Matches the circuit.* or what's left). An empty board says *Empty board*.
- Side by side or one above another, whichever draws the boards larger (`compareArrangement`). The off-board parts are left out.
- Chips at the top hide or show each board; the last board shown can't be hidden.
- Zoom and scroll are **linked** from the top-left corner until **Linked** is clicked (**Unlinked**). **Fit** fits all the boards again.
- A click on a board (not a drag) opens it for editing; Esc goes back. Nothing can be edited behind the sheet.

### Box view (D-479)
- Opens on the board showing. With two or more boards, chips at the top switch which board is in the boxes; an empty board says *Board C isn't laid out yet*.

### Lay it out for me (D-478)
- On a board with parts, it asks where: **Into a new board** (the first choice, while there are fewer than three boards) keeps the board you have beside the new one, and **Over this board** replaces the board showing (Undo puts it back). With three boards, *Into a new board* is greyed with *Three boards already: delete one, or lay it out over this one.*
- *Standing resistors and diodes* opens on When needed every run and isn't kept with the board (D-403 amended).

### Build package (D-480)
- `stripboard.pdf` is the board to build. With several boards each page names its board, and the board to build says so: *Stripboard · Board A, the one to build · v1.2 · …*, *Stripboard · Board B: compact · …*. Names are the user's to make descriptive; the app adds no wording of its own.
- **Include the other boards**, a box under **Build package (zip)** that is off each time and shown only with more than one board, adds every other board after the one to build, in the tabs' order, as `stripboard <name>.pdf`, each with its own row in the index. Each is re-checked against the circuit as saved; an empty one, a stale one or one whose drawing is missing is left out, with a note naming the board.
- **Stripboard (PDF)** in the outputs is always the board to build.

### Versions (D-480)
- **New major version** copies every board and the mark (the whole circuit is copied).
- No starter ships a board (D-391), so no starter changed.

## How it works
- **Schema v52** (D-477): `circuit.stripboard` became `boards` (each a `name` and a `layout`, null for an empty board, at most `BOARDS_MAX` = 3) and `build` (the name of the board to build, always one of them while there are boards). The migration turns the one board into board A, the one to build. Old-file fixture: `schema-v51.json`.
- One helper on each side for each question, so nothing else reads `boards` itself. On the server, `Circuit.production_board` and `Circuit.board(name)` / `shown_name(name)`. The board endpoints take `showing`; the build package, export, the parts list's built-where, the HV strip rule and Ready to build read the board to build. In the browser, `web/board/boards.js` (`productionBoard`, `boardNamed`, `otherBoards`, `withLayout`, the tabs' steps). The root keeps `state.showing`, which isn't saved.
- A part's rename reaches every board (`mapLayouts`).

## Out of scope
- More than three boards.
- **A main board and a daughter board** (later): one build split over two pieces of stripboard joined by wires. It wouldn't be a tab but a layout made of pieces, so a tab could one day be "B: main and daughter". The v52 format leaves room for it.
- Editing two boards at once (Compare is view only).
- A PCB, or export to other layout tools.
