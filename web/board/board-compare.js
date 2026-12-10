/**
 * Compare (DOM, D-479): the circuit's boards side by side in a sheet, at one scale, each
 * with its size (holes and mm, cuts, links) over it and its check under it. Chips at the
 * top hide or show each; zoom and scroll move every board together from the top-left
 * corner until the lock button unlinks them. View only: a click on a board opens it for
 * editing, Esc (or Close) goes back to where you were. Side by side or one above another,
 * whichever draws the boards larger (`compareArrangement`). The off-board parts stay out:
 * the boards themselves compared.
 */

import { postJson } from "../api.js";
import { sheet } from "../editor/form.js";
import { h } from "../panels.js";
import { compareArrangement, compareLine, readBoard, sizeLine } from "./board-logic.js";
import { boardNamed, boardNames } from "./boards.js";
import { boardCanvas } from "./canvas.js";

const SVG = "http://www.w3.org/2000/svg";
const CHROME_PX = 56; // a panel's size line and check line
const LINKED = "Zoom and scroll move every board together: click to move each on its own";
const UNLINKED = "Each board zooms and scrolls on its own: click to move them together again";

/**
 * @typedef {{circuit: () => any, open: (name: string) => void}} CompareApp
 *   `open`: show that board for editing (Compare closed first)
 * @typedef {{name: string, el: HTMLElement, canvas: ReturnType<typeof boardCanvas>,
 *   board: import("./board-logic.js").Board}} Panel
 */

/**
 * Open Compare on the circuit's boards (two or more).
 * @param {CompareApp} app
 */
export function openCompare(app) {
  const circuit = app.circuit();
  const names = boardNames(circuit);
  const shown = new Set(names);
  let linked = true;
  const grid = h("div", { class: "compare-grid" });
  const chips = h("div", { class: "board-chips", role: "group", "aria-label": "Boards compared" });
  const lock = /** @type {HTMLButtonElement} */ (h("button", { type: "button", id: "compare-lock", "aria-pressed": "true", title: LINKED }, ["Linked"]));
  const zoomOut = h("button", { type: "button", id: "compare-zoom-out", "aria-label": "Zoom out", title: "Zoom out" }, ["−"]);
  const zoomIn = h("button", { type: "button", id: "compare-zoom-in", "aria-label": "Zoom in", title: "Zoom in" }, ["+"]);
  const fitButton = h("button", { type: "button", id: "compare-fit", title: "Fit every board shown, at one scale" }, ["Fit"]);
  const bar = h("div", { class: "compare-bar" }, [chips, h("span", { class: "compare-view" }, [lock, zoomOut, zoomIn, fitButton])]);
  const hint = h("p", { class: "hint compare-hint" }, ["View only: click a board to edit it, Esc to go back."]);
  const opened = sheet({ title: "Compare boards", id: "board-compare", body: [bar, grid, hint], wide: true });
  opened.el.tabIndex = -1; // a press on a board keeps the keys in the sheet: Esc closes it, no key edits behind it
  grid.addEventListener("pointerdown", () => opened.el.focus({ preventScroll: true }));

  /** @type {Panel[]} */
  const panels = names.map((name) => {
    const board = readBoard(boardNamed(circuit, name));
    const svg = /** @type {SVGSVGElement} */ (document.createElementNS(SVG, "svg"));
    svg.setAttribute("class", "board-drawing compare-drawing");
    svg.setAttribute("role", "img");
    svg.setAttribute("aria-label", `Board ${name}`);
    const canvas = boardCanvas(svg, {
      onClick() {
        opened.close();
        app.open(name);
      },
      onLine() {}, onPress: () => false, onDrag() {}, onRelease() {}, onHover() {}, onMenu: () => true,
      onView: (vb) => follow(name, vb),
    });
    const build = circuit?.build === name ? [h("span", { class: "board-build" }, ["Build"])] : [];
    const el = h("section", { class: "compare-panel", "data-board": name, title: `Click to edit board ${name}` }, [
      h("div", { class: "compare-head" }, [h("span", { class: "compare-name" }, [name]), ...build, h("span", { class: "compare-size" }, [sizeLine(board)])]),
      board.columns ? svg : h("p", { class: "compare-empty" }, ["Empty board"]),
      h("p", { class: "compare-check" }, [board.columns ? "Checking…" : compareLine(/** @type {any} */ ({}), board).text]),
    ]);
    return { name, el, canvas, board };
  });
  grid.replaceChildren(...panels.map((p) => p.el));

  /** Every other board shown at this view, while linked. @param {string} from @param {import("../schematic/viewport.js").ViewBox} vb */
  function follow(from, vb) {
    if (!linked) return;
    for (const p of panels) if (p.name !== from) p.canvas.setView(vb);
  }

  const showing = () => panels.filter((p) => shown.has(p.name) && p.board.columns);

  /** Every board shown fitted at one scale, from the top-left hole: the biggest columns and strips fit. */
  function fitAll() {
    const drawn = showing();
    if (!drawn.length) return;
    const size = /** @type {[number, number]} */ ([Math.max(...drawn.map((p) => p.board.columns)), Math.max(...drawn.map((p) => p.board.strips))]);
    drawn[0].canvas.fit(size);
    const vb = drawn[0].canvas.view();
    for (const p of drawn.slice(1)) p.canvas.setView(vb);
  }

  /** The panels as the chips say, side by side or stacked, then fitted. */
  function arrange() {
    for (const p of panels) p.el.hidden = !shown.has(p.name);
    const on = panels.filter((p) => shown.has(p.name));
    const size = /** @type {[number, number]} */ ([Math.max(1, ...on.map((p) => p.board.columns)), Math.max(1, ...on.map((p) => p.board.strips))]);
    const r = grid.getBoundingClientRect();
    const rows = compareArrangement(on.length, size, r.width || 900, r.height || 500, CHROME_PX) === "rows";
    grid.dataset.arrange = rows ? "rows" : "columns";
    grid.style.gridTemplateColumns = rows ? "minmax(0, 1fr)" : `repeat(${on.length}, minmax(0, 1fr))`;
    grid.style.gridTemplateRows = rows ? `repeat(${on.length}, minmax(0, 1fr))` : "minmax(0, 1fr)";
    requestAnimationFrame(fitAll); // the panels' sizes settle first
  }

  function drawChips() {
    chips.replaceChildren(...panels.map((p) => {
      const on = shown.has(p.name);
      const last = on && shown.size === 1;
      const chip = /** @type {HTMLButtonElement} */ (h("button", { type: "button", class: "board-chip", "data-board": p.name, "aria-pressed": String(on), title: last ? `Board ${p.name}: the last one shown` : on ? `Hide board ${p.name}` : `Show board ${p.name}` }, [
        h("span", { class: "board-chip-name" }, [p.name]), ...(circuit?.build === p.name ? [h("span", { class: "board-build" }, ["Build"])] : []),
      ]));
      chip.disabled = last;
      chip.addEventListener("click", () => {
        if (on) shown.delete(p.name);
        else shown.add(p.name);
        drawChips();
        arrange();
        /** @type {HTMLElement | null} */ (chips.querySelector(`[data-board="${CSS.escape(p.name)}"]`))?.focus();
      });
      return chip;
    }));
  }

  lock.addEventListener("click", () => {
    linked = !linked;
    lock.setAttribute("aria-pressed", String(linked));
    lock.textContent = linked ? "Linked" : "Unlinked";
    lock.title = linked ? LINKED : UNLINKED;
    const first = showing()[0];
    if (linked && first) follow(first.name, first.canvas.view()); // together again, at the first board's view
  });
  /** @param {number} factor */
  const zoom = (factor) => {
    const drawn = showing();
    for (const p of linked ? drawn.slice(0, 1) : drawn) p.canvas.zoomBy(factor);
  };
  zoomIn.addEventListener("click", () => zoom(1.25));
  zoomOut.addEventListener("click", () => zoom(0.8));
  fitButton.addEventListener("click", fitAll);

  drawChips();
  arrange();
  for (const p of panels) {
    if (!p.board.columns) continue;
    const line = /** @type {HTMLElement} */ (p.el.querySelector(".compare-check"));
    postJson("api/stripboard", { circuit, showing: p.name }).then((/** @type {import("./board-logic.js").Progress} */ progress) => {
      p.canvas.draw(p.board, progress.footprints, circuit, { values: false, rulers: true, paper: true, shorted: progress.shorted }); // at the view fitted, once fitted
      const words = compareLine(progress, p.board);
      line.textContent = words.text;
      line.classList.toggle("ok", words.ok);
    }).catch((/** @type {Error} */ err) => {
      line.textContent = `Couldn't check this board: ${err.message}`;
      line.classList.add("error");
    });
  }
  return opened;
}
