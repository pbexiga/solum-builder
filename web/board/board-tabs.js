/**
 * The Board view's tabs (DOM, D-478; the spec's mock-up A): a strip across the top of the
 * board, as a browser's, with a tab per board (its name, **Build** on the one to build,
 * × to close it), **+** after them (*Copy this board* / *Empty board*, at most three),
 * **Compare** (D-479), and Hide parts and Flip at the right end. With one board there are no tabs: only **+ Board**
 * beside Hide parts and Flip. A double-click on a tab renames it in place; right-click
 * (or the tab's menu) has Rename, *Mark as production build* and Delete. The root makes every
 * change (one step in the board showing's history, D-478); this only draws and asks.
 */

import { ask } from "../editor/form.js";
import { openMenu } from "../menus.js";
import { h } from "../panels.js";
import { MAX_BOARDS, NAME_MAX, boardNames, nameRefused } from "./boards.js";

/**
 * @typedef {{
 *   circuit: () => any,
 *   showing: () => string,
 *   open: (name: string) => void,
 *   add: (copy: boolean) => void,
 *   rename: (from: string, to: string) => void,
 *   close: (name: string, takeover?: string) => void,
 *   mark: (name: string) => void,
 *   compare: () => void,
 * }} TabsApp
 *   `open`: show that board; `add`: a new board, a copy of the one showing or empty;
 *   `rename`: a name already checked (`nameRefused`); `close`: asked here first, with the
 *   board built instead (`takeover`) when it was the one to build;
 *   `mark`: make it the one to build; `compare`: open Compare (D-479)
 */

const FULL = "Three boards already: delete one to add another.";

/**
 * Ask before deleting board `name`, as a browser does for a tab with work in it; when it's
 * the one to build, which board is built instead. Null when cancelled.
 * @param {any} circuit @param {string} name
 * @returns {Promise<{takeover?: string} | null>}
 */
async function askClose(circuit, name) {
  const others = boardNames(circuit).filter((n) => n !== name);
  const building = circuit?.build === name;
  const answer = await ask({
    id: "close-board",
    title: `Delete board ${name}?`,
    text: building
      ? `This board is the production build: which board will replace it? Its layout goes with it; Edit → Undo brings it back.`
      : "Its layout goes with it. Edit → Undo brings it back.",
    cancel: "cancel",
    buttons: [
      { label: "Cancel", value: "cancel" },
      ...(building
        ? others.map((n, i) => ({ label: `Delete, build ${n}`, value: `build:${n}`, ...(i === 0 ? { kind: /** @type {const} */ ("primary") } : {}) }))
        : [{ label: "Delete board", value: "build:", kind: /** @type {const} */ ("primary") }]),
    ],
  });
  if (!answer.startsWith("build:")) return null;
  return answer.length > 6 ? { takeover: answer.slice(6) } : {};
}

/**
 * @param {HTMLElement} host the Board view's tool row (`#board-tools`): Hide parts, Flip and a divider in it; + Board
 *   goes after them, and the tabs take its place once there are two boards (the user, 2026-12-08)
 * @param {TabsApp} app
 */
export function boardTabs(host, app) {
  const strip = h("div", { id: "board-tabs", class: "board-tabs", role: "tablist", "aria-label": "Boards", hidden: "" });
  const plus = /** @type {HTMLButtonElement} */ (h("button", { type: "button", id: "board-plus", class: "board-plus board-toggle", "aria-haspopup": "menu", "aria-label": "Add a board" }, ["+"]));
  const addOne = /** @type {HTMLButtonElement} */ (h("button", { type: "button", id: "board-add", class: "board-add board-toggle", "aria-haspopup": "menu" }, ["+ Board"]));
  addOne.title = plus.title = "Add a board: a copy of this one, or an empty one, to try another layout beside it";
  // two boards side by side, drawn (not a font's glyph, which falls back unevenly)
  const sideBySide = new DOMParser().parseFromString(
    '<svg xmlns="http://www.w3.org/2000/svg" class="compare-icon" viewBox="0 0 16 12" width="16" height="12" aria-hidden="true"><rect x="0.75" y="0.75" width="6" height="10.5" rx="1"/><rect x="9.25" y="0.75" width="6" height="10.5" rx="1"/></svg>',
    "image/svg+xml").documentElement;
  const compare = h("button", { type: "button", id: "board-compare-button", class: "board-compare board-toggle", "aria-label": "Compare", title: "Compare: the boards side by side, at one scale, each with its size and check" }, [document.importNode(sideBySide, true)]);
  compare.addEventListener("click", () => app.compare());
  const divider = h("span", { class: "sep", "aria-hidden": "true" });
  host.append(addOne, strip, plus, divider, compare);
  /** @type {string | null} the tab being renamed */
  let renaming = null;
  /** The label's size as the rename started: the box takes its place at that size. */
  let renameSize = { width: 0, height: 0 };

  /** *Copy this board* / *Empty board* under the button pressed. @param {HTMLButtonElement} button */
  const addMenu = (button) => {
    const r = button.getBoundingClientRect();
    openMenu(r.left, r.bottom + 4, [
      { label: "Copy this board", hint: "the board showing, to change beside it", run: () => app.add(true) },
      { label: "Empty board", hint: "start another layout from nothing", run: () => app.add(false) },
    ], button);
  };
  for (const b of [plus, addOne]) {
    b.addEventListener("click", (e) => {
      e.stopPropagation();
      if (!b.disabled) addMenu(b);
    });
  }

  /** A tab's menu at (x, y). @param {string} name @param {number} x @param {number} y */
  const tabMenu = (name, x, y) => {
    const isBuild = app.circuit()?.build === name;
    openMenu(x, y, [
      { label: "Rename…", run: () => startRename(name) },
      { label: "Mark as production build", hint: isBuild ? "it's the production build" : "the one Export and Ready to build use", disabled: isBuild, run: () => app.mark(name) },
      "-",
      { label: "Delete board…", run: () => void closeAsked(name) },
    ]);
  };

  /** Delete board `name` once asked. @param {string} name */
  async function closeAsked(name) {
    const answer = await askClose(app.circuit(), name);
    if (answer) app.close(name, answer.takeover);
  }

  /** Rename tab `name` in place: Enter or a click away keeps a good name, Esc puts it back. @param {string} name */
  function startRename(name) {
    const label = [...strip.querySelectorAll(".board-tab")].find((t) => /** @type {HTMLElement} */ (t).dataset.board === name)?.querySelector(".board-tab-label");
    renameSize = label?.getBoundingClientRect() ?? { width: 0, height: 0 };
    renaming = name;
    render();
    const input = /** @type {HTMLInputElement | null} */ (strip.querySelector("input.board-tab-name"));
    input?.focus();
    input?.select();
  }

  /** @param {HTMLInputElement} input @param {string} name @param {boolean} keep */
  function endRename(input, name, keep) {
    if (renaming !== name) return;
    const to = input.value;
    const refused = keep && to.trim() !== name ? nameRefused(app.circuit(), name, to) : "";
    if (refused) {
      input.setCustomValidity(refused);
      input.reportValidity();
      return;
    }
    renaming = null;
    if (keep && to.trim() !== name) app.rename(name, to.trim());
    else render();
  }

  /** One tab. @param {string} name @param {boolean} shown @param {boolean} isBuild */
  function tab(name, shown, isBuild) {
    const close = h("button", { type: "button", class: "board-tab-close", "aria-label": `Delete board ${name}`, title: `Delete board ${name}` }, ["×"]);
    close.addEventListener("click", (e) => {
      e.stopPropagation();
      void closeAsked(name);
    });
    const badge = isBuild ? [h("span", { class: "board-build", title: "The one to build: Export and Ready to build use it" }, ["Build"])] : [];
    /** @type {HTMLElement} */
    let label;
    if (renaming === name) {
      const input = /** @type {HTMLInputElement} */ (h("input", { type: "text", class: "board-tab-name", value: name, maxlength: String(NAME_MAX), "aria-label": `New name for board ${name}`, ...(renameSize.width ? { style: `width: ${renameSize.width}px; height: ${renameSize.height}px` } : {}) }));
      input.addEventListener("keydown", (e) => {
        e.stopPropagation(); // the editor's keys stay out of the name
        input.setCustomValidity("");
        if (e.key === "Enter") endRename(input, name, true);
        else if (e.key === "Escape") endRename(input, name, false);
      });
      input.addEventListener("blur", () => endRename(input, name, true));
      label = input;
    } else {
      label = h("span", { class: "board-tab-label" }, [name]);
    }
    const el = h("div", { class: `board-tab${shown ? " shown" : ""}`, role: "tab", "aria-selected": String(shown), tabindex: shown ? "0" : "-1", "data-board": name, title: shown ? `Board ${name}` : `Show board ${name}` }, [label, ...badge, close]);
    el.addEventListener("click", () => {
      if (renaming !== name) app.open(name);
    });
    el.addEventListener("dblclick", (e) => {
      if (renaming === name) return;
      e.preventDefault();
      startRename(name);
    });
    el.addEventListener("contextmenu", (e) => {
      e.preventDefault();
      tabMenu(name, e.clientX, e.clientY);
    });
    el.addEventListener("keydown", (e) => {
      if (e.target !== el) return;
      if (e.key === "F2") startRename(name);
      else if (e.key === "ContextMenu") {
        const r = el.getBoundingClientRect();
        tabMenu(name, r.left, r.bottom + 4);
      } else return;
      e.preventDefault();
      e.stopPropagation();
    });
    return el;
  }

  /** The tabs as the circuit and the board showing are now. */
  function render() {
    const circuit = app.circuit();
    const names = boardNames(circuit);
    const several = names.length > 1;
    if (renaming && !names.includes(renaming)) renaming = null;
    const shown = app.showing();
    strip.hidden = plus.hidden = divider.hidden = compare.hidden = !several;
    addOne.hidden = several;
    strip.replaceChildren(...(several ? names.map((n) => tab(n, n === shown, n === circuit?.build)) : []));
    const full = names.length >= MAX_BOARDS;
    plus.disabled = full;
    plus.title = full ? FULL : addOne.title;
  }

  return { render };
}
