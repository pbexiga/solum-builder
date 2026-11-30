/**
 * Editor hotkeys: a key press → an action name. Pure (no DOM) so it can be tested.
 * Part hotkeys come from the palette (R resistor, C capacitor…). Space rotates (R is the
 * resistor, D-053); L a net label, X a text block (D-091); B inserts a block, Ctrl+C/V copy and paste the selection, Ctrl+A
 * selects everything (D-072), Ctrl+F finds a part by ref. They're shortcuts: drag-and-drop is the main way in, and the keys show
 * only in tooltips (D-057). [ and ] hide or show the left and right side panes in either view
 * (D-408). Keys typed into a form field never reach here.
 *
 * @typedef {{key: string, ctrl?: boolean, meta?: boolean, shift?: boolean, alt?: boolean}} Press
 * @typedef {{action: string, type?: string}} Action
 */

import { PALETTE } from "./edit.js";

/**
 * @param {Press} press
 * @returns {Action | null}
 */
export function actionFor(press) {
  const key = press.key.length === 1 ? press.key.toLowerCase() : press.key;
  const mod = press.ctrl || press.meta;
  // [ and ] hide or show a side pane, in both views (D-408); on some keyboards they're
  // typed with Alt (Option+8 on a Portuguese Mac), so Alt doesn't stop them
  if (!mod && (key === "[" || key === "]")) return { action: key === "[" ? "leftPane" : "rightPane" };
  if (mod && !press.alt) {
    if (key === "z") return { action: press.shift ? "redo" : "undo" };
    if (key === "y") return { action: "redo" };
    if (key === "s") return { action: "save" };
    if (key === "Enter") return { action: "run" };
    if (key === "c") return { action: "copy" };
    if (key === "v") return { action: "paste" };
    if (key === "a") return { action: "selectAll" };
    if (key === "f") return { action: "find" };
    return null;
  }
  if (press.alt) return null;
  switch (key) {
    case "Escape": return { action: "cancel" };
    case "Delete":
    case "Backspace": return { action: "delete" };
    case " ": return { action: "rotate" };
    case "l": return { action: "label" };
    case "x": return { action: "text" };
    case "g": return { action: "ground" };
    case "w": return { action: "wire" };
    case "b": return { action: "insertBlock" };
    case "Enter": return { action: "inspect" };
  }
  const entry = PALETTE.find((e) => e.key === key);
  return entry ? { action: "place", type: entry.tool ?? entry.type } : null;
}

/**
 * The keys of the Board view (D-374), where the schematic's part keys mean nothing: Space
 * turns the part carried or selected, F flips it, S stands it up or lays it flat, + and −
 * lengthen and shorten its legs, Del takes it back to the tray, C and K the cut and link
 * tools on and off (D-406), Esc drops what's carried or turns the tool off; while a body
 * slides, the arrows move it and Enter keeps it (D-419). Ctrl keys stay
 * `actionFor`'s (undo, redo, save, run).
 * @param {Press} press @returns {Action | null}
 */
export function boardActionFor(press) {
  if (press.ctrl || press.meta || press.alt) return null;
  const key = press.key.length === 1 ? press.key.toLowerCase() : press.key;
  switch (key) {
    case "Escape": return { action: "cancel" };
    case "Delete":
    case "Backspace": return { action: "remove" };
    case " ": return { action: "turn" };
    case "f": return { action: "flip" };
    case "s": return { action: "stand" };
    case "+":
    case "=": return { action: "longer" };
    case "-": return { action: "shorter" };
    case "c": return { action: "cuts" };
    case "k": return { action: "links" };
    case "t": return { action: "seeThrough" };
    case "ArrowLeft": return { action: "left" };
    case "ArrowRight": return { action: "right" };
    case "ArrowUp": return { action: "up" };
    case "ArrowDown": return { action: "down" };
    case "Enter": return { action: "keep" };
  }
  return null;
}

/**
 * @typedef {{keys: string, does: string, press?: Press, action?: string}} Hotkey
 *   `press` and `action` tie a row to actionFor (a test checks they agree); rows without
 *   them are the mouse, or keys handled where they apply (a form, a plot, a pane).
 * @typedef {{title: string, rows: Hotkey[]}} HotkeyGroup
 */

/**
 * Every shortcut, grouped for Help → Hot keys. The part keys come from the palette.
 * @returns {HotkeyGroup[]}
 */
export function hotkeyGroups() {
  const parts = PALETTE.filter((e) => e.key).map((e) => ({
    keys: /** @type {string} */ (e.key).toUpperCase(), does: e.name,
    press: { key: /** @type {string} */ (e.key) }, action: "place",
  }));
  return [
    { title: "Drawing", rows: [
      { keys: "W", does: "Wire mode on or off", press: { key: "w" }, action: "wire" },
      { keys: "G", does: "Ground", press: { key: "g" }, action: "ground" },
      { keys: "L", does: "Net label", press: { key: "l" }, action: "label" },
      { keys: "X", does: "Text block", press: { key: "x" }, action: "text" },
      { keys: "B", does: "Insert a block", press: { key: "b" }, action: "insertBlock" },
      { keys: "Space", does: "Rotate the selected part", press: { key: " " }, action: "rotate" },
      { keys: "Enter", does: "Edit the selected part", press: { key: "Enter" }, action: "inspect" },
      { keys: "Del or Backspace", does: "Delete the selection", press: { key: "Delete" }, action: "delete" },
      { keys: "Esc", does: "Stop placing or wiring; close the open window", press: { key: "Escape" }, action: "cancel" },
    ] },
    { title: "Parts (press, then click where it goes)", rows: parts },
    { title: "Editing", rows: [
      { keys: "Ctrl+Z", does: "Undo", press: { key: "z", ctrl: true }, action: "undo" },
      { keys: "Ctrl+Shift+Z or Ctrl+Y", does: "Redo", press: { key: "y", ctrl: true }, action: "redo" },
      { keys: "Ctrl+C", does: "Copy the selection", press: { key: "c", ctrl: true }, action: "copy" },
      { keys: "Ctrl+V", does: "Paste (click where it goes)", press: { key: "v", ctrl: true }, action: "paste" },
      { keys: "Ctrl+A", does: "Select everything", press: { key: "a", ctrl: true }, action: "selectAll" },
      { keys: "Ctrl+F", does: "Find a part by its ref", press: { key: "f", ctrl: true }, action: "find" },
      { keys: "Ctrl+S", does: "Save", press: { key: "s", ctrl: true }, action: "save" },
      { keys: "Ctrl+Enter", does: "Run", press: { key: "Enter", ctrl: true }, action: "run" },
    ] },
    { title: "Side panes (either view)", rows: [
      { keys: "[", does: "Hide or show the left side: the parts, or the board's tray", press: { key: "[" }, action: "leftPane" },
      { keys: "]", does: "Hide or show the right side: the results, or the board's panes", press: { key: "]" }, action: "rightPane" },
    ] },
    { title: "Mouse on the sheet", rows: [
      { keys: "Scroll", does: "Zoom" },
      { keys: "Drag empty space", does: "Pan" },
      { keys: "Shift+drag", does: "Select what's in the box (Ctrl+Shift+drag adds to it)" },
      { keys: "Ctrl+click", does: "Add or remove one thing from the selection (Shift+click too)" },
      { keys: "Double-click a part", does: "Edit it" },
    ] },
    { title: "On the board", rows: [
      { keys: "Drag from the tray", does: "Place a part (or click it, then click the board)" },
      { keys: "Click in the tray", does: "A resistor, diode or capacitor: click the holes for its legs, the marked end first" },
      { keys: "Drag a leg", does: "Move that leg alone, the other kept" },
      { keys: "Space / F / S", does: "Turn, flip, stand up or lay flat the part carried or selected" },
      { keys: "+ / −", does: "Longer or shorter legs (from the second leg, the first kept)" },
      { keys: "Arrows, then Enter", does: "Slide the body along its legs (right-click → Slide the body), then keep it; Esc puts it back" },
      { keys: "Del or Backspace", does: "Take the selected part back to the tray" },
      { keys: "C / K", does: "Make cuts, lay links; again to move parts" },
      { keys: "T", does: "See-through: the parts faint, the holes under them showing" },
      { keys: "Esc", does: "Drop what's carried or stop placing; Cuts or Links off" },
    ] },
    { title: "Elsewhere", rows: [
      { keys: "Enter / Esc", does: "In a part's form: apply / cancel" },
      { keys: "Ctrl+Enter", does: "In a note: done" },
      { keys: "Shift (held)", does: "Frequency plot: name the parts that move each dot up or down" },
      { keys: "Shift+drag", does: "Frequency plot: move a peak or dip up or down" },
      { keys: "← → and Enter", does: "Bias & headroom bars: step the aim, then go" },
      { keys: "↑ ↓", does: "On a pane's ⋮⋮ grip: move the pane" },
    ] },
  ];
}
