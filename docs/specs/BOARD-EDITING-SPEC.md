# Board editing: links, legs, diagonals and bodies

What was built in B1–B4 (2026-11-30), from the user's notes in the root `TODO`, and why. The decisions are D-416 to D-420; where one disagrees with this page, the decision wins. The user's guide is `docs/guide/stripboard.md`.

## What it's for

The Board view should place parts the way you'd fit them on a real board, and show the board as close to the real thing as it can. Before this, a link couldn't be shortened or lengthened without lifting it and drawing it again, a tap couldn't be undone except with Undo, a part's legs only grew and shrank with + and − (and you couldn't tell which way), a part dropped from the tray landed at its least span wherever you let go, nothing could go on a diagonal, and every body sat in the middle of its legs. Hide parts also hid the jacks and their wires, the very things soldered on the copper side.

## Links (B1, D-416)
- **A link's end dragged moves that end** along its column (edit `relink`): one link still, in its place in the list. Onto its other end's strip it's refused (*A link runs down a column, from one strip to another.*), a duplicate as before. A click on an end without moving still lifts the link. While dragging, the old link fades under the ghost of its new place.
- **Dragging from a link's end no longer lays a tap** (amends D-410): links run only down a column, so every tap is two links in a line sharing a hole, which **Tap here** on a long link makes. A press along a link (not at an end) still lays a new link from that hole. A new link from a hole where a link ends is drawn from the other hole towards it (the open question: no modifier key; settle if it bites). The server still takes a link ending on another's end.
- **Lift the tap**, on a tap's right-click menu (edit `untap`): the two links ending there, one above and one below, joined into one, end to end, one undo step. Offered only where exactly one link runs up from the hole and one down.

## Off-board parts (B1, D-416)
- **Hide parts hides only the parts on the board** (amends D-390 / D-406): the off-board parts (jacks, pots, the footswitch, Power) and their wires stay drawn, landing on their holes, seen through from the front and on the back (Flip) alike. The build package's copper pages are unchanged.
- **Off-board**, a toggle in the board's Settings pane under *Show*, on by default, remembered per viewer (`BOARD_SETTINGS`' `offBoard`, `solum.board`): off, the off-board parts and wires aren't drawn in any view, the layout review's Before and After too. Not in the app's View menu, which belongs to the schematic.

## Two-click placement and dragging legs (B2, D-417)
- **A click on a two-legged part's tray row** (resistors, diodes, capacitors, an on-board LED; no movement between press and release) starts two-click placement (amends D-374's tray click; parts with three or more legs keep the carry). The row stays lit; the line under the board says *Click the hole for R3's first leg* (*D1's band*, *C4's + leg*), then *its other leg*, with a ghost from the first leg to the pointer. Esc, or the row again, cancels. *Next* at the top of the tray does the same. A drag from the tray drops the part at its least span, as before.
- **The first click is the marked end** (`firstLeg`): a diode's or LED's cathode, an electrolytic's +; else the footprint's first leg.
- **Standing or flat from the span**: an axial part in a row or column closer than its least flat span stands (body over its first leg, D-403); S lays it flat after. Too close is said on the bar as the pointer moves, in the check's words (`spanProblem` says it, the server decides), and refused on the click, the first leg kept.
- **A leg dragged** moves alone, the other kept, on any placed two-legged part where the leg shows (the open question). A leg under its own body (a small capacitor at its least spacing, a standing part's first leg) is the body, so a press there moves the part, unless the part is selected: then either leg's dot drags. A flat axial part dragged too close to lie flat in a row or column stands; closer than standing allows is refused on letting go.
- **A film cap's short legs** (D-420): a capacitor's legs have no most, but placing a box film cap by two clicks the bar adds *Film caps' legs are usually short: best 2 holes apart.* (the user: said, not limited; ceramics' leads are long, so nothing for them).
- **+ and −** grow and shrink a placed two-legged part from its second leg, the first kept still, so the direction is predictable.

## Diagonal parts (B3, D-418)
- **A two-legged part lying flat may go across the grid**: two-click placement and a dragged leg take any hole. **Standing stays square** (*R3 standing needs its legs in one row or one column.*). Across the grid, too close is said and refused, not stood: a standing part couldn't go where it was aimed.
- **The least span is a distance**: legs at least *n* apart means √(dx² + dy²) ≥ *n*, in the check and the browser alike. R3 (least 3) from A1 to D2 (3.16) is fine; to C3 (2.83) it's too close.
- **A tilted body's geometry** (`footprints.py`): the holes under a body whose centres are inside the turned box; `Outline` a NamedTuple keeping the box and radius every caller already read, plus a turned box's `corners` (the open question: neither an angle nor a polygon for every body); overlaps with corners by separating axes. A diagonal ¼ W resistor a strip from a parallel one touches (2.41 mm across against its 2.5 mm width), as the real parts do.
- **The browser**: a pose's `skew`, so a diagonal part is picked up, turned a quarter round its middle, flipped and put back as it was; Stand up makes it square; + and − work along its longer way. The drawing turns the body to its legs; the PDF draws from the same canvas.
- ***Lay it out for me* stays square**: a diagonal joins the same two strips a square part would and only dodges a hole, and the search's moves would multiply. It replaces the whole board (D-413), so it lays diagonal parts out again square.

## Sliding the body (B4, D-419)
- **Which parts:** an axial part lying flat and a radial part. Not a standing part (its body is over a leg already) nor one with three or more legs.
- **In the file (schema v43):** the board's `bodies`, by ref, each the body's middle from the middle of its legs towards its last leg, in **half holes** (the open question: a ¼ W resistor at its usual 4-hole span has half a hole of room each way, so whole holes would let it slide nowhere). Measured from the middle, not from the default, so the migration can write a plain 0 without the part's pitch. Left out, the default; the server drops an offset equal to the default (`settled_body`).
- **Room:** the legs' distance less the part's least span, halved, each way from the middle (`body_room`, the browser's `bodyRoom`). At the least span there's none and *Slide the body* is greyed.
- **Default:** an axial part centred; a radial part **over its first leg** (an electrolytic's +) once its legs are stretched past its pitch, as a part with one lead bent out sits; at its pitch, centred.
- **The migration** (v42 → v43): a radial capacitor or LED with legs more than a hole apart gets `bodies: 0`, so boards saved before are drawn and checked as they were.
- **Editing:** right-click → **Slide the body**: the body follows the pointer along the legs (or a drag), the arrows move it a hole along the legs, a click or Enter keeps it (one undo step), Esc puts it back. **Centre the body** (axial) or **Body over the + leg** / **first leg** (radial) on the menu once it's slid. A leg dragged, or + and −: a slid body stays where it was on the board, within the new legs' room; the part moved, turned or flipped takes its body with it; stood up, none.
- **One owner each side:** `body_holes`, `body_outline` and `_body_shape`'s key on the server for the check; `partShapes` in the browser for the drawing only; both tested with the same hand-worked figures. *Lay it out for me* places every body at its default.

## Out of scope
- Diagonal parts or slid bodies in the automatic layout.
- Diagonal links or diagonal standing parts.
- Moving a three-or-more-legged part's legs (a transistor's legs bent out): later if asked.
- The app's View menu for board settings.

## The guide
`docs/guide/stripboard.md`: *Placing by two clicks* (across the grid), *Dragging a leg*, *Sliding the body*, *Links* (drag an end, Tap here, Lift the tap), Hide parts and **Off-board**; the pictures `board-carrying` (now a drag), `board-copper` (the off-board parts on the back) and the new `board-two-clicks`.

The earlier specs this changes carry a note saying so: `STRIPBOARD-SPEC.md`, `STRIPBOARD-RULES-SPEC.md`.
