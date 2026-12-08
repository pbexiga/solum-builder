/**
 * The Board view's *Box view* (DOM, D-440): a sheet with each standard box's inside floor,
 * to scale, the kept board centred on it, and whether it fits; a click enlarges one box
 * (the ground for a box planner later). Nothing is saved. No board yet: the sizes only.
 * With two or more boards, chips at the top switch which one sits in the boxes (D-479).
 */

import { getJson } from "../api.js";
import { sheet } from "../editor/form.js";
import { h } from "../panels.js";
import { boxDrawing, fitWords } from "./box-logic.js";

const SVG = "http://www.w3.org/2000/svg";
const CARD_PX = 230; // the widest floor's length in a card; every card at the same scale
const BIG_PX = 820; // the enlarged box's floor length

/**
 * @param {string} tag @param {Record<string, string | number>} attrs @param {Element} [parent]
 * @returns {SVGElement}
 */
function el(tag, attrs, parent) {
  const node = /** @type {SVGElement} */ (document.createElementNS(SVG, tag));
  for (const [k, v] of Object.entries(attrs)) node.setAttribute(k, String(v));
  parent?.appendChild(node);
  return node;
}

/**
 * One box's floor and the board on it, at `scale` px per mm, with `pad` px round it.
 * @param {import("./box-logic.js").Box} box @param {[number, number] | null} board mm
 * @param {number} strips the board's strips @param {number} scale @param {boolean} big labels
 */
function drawBox(box, board, strips, scale, big) {
  const pad = big ? 34 : 8;
  const d = boxDrawing(box, board);
  const svg = el("svg", { class: "box-drawing", width: d.floor.w * scale + 2 * pad, height: d.floor.h * scale + 2 * pad });
  el("rect", { class: "box-floor", x: pad, y: pad, width: d.floor.w * scale, height: d.floor.h * scale, rx: 4 }, svg);
  if (d.board) {
    const b = d.board;
    const g = el("g", { class: `box-board${box.fit?.fits ? "" : " short"}` }, svg);
    const [x, y, w, hgt] = [pad + b.x * scale, pad + b.y * scale, b.w * scale, b.h * scale];
    el("rect", { class: "box-board-base", x, y, width: w, height: hgt }, g);
    for (let i = 0; i < strips; i++) { // the copper strips, along the board's length
      const at = (i + 0.12) / strips, size = 0.76 / strips;
      el("rect", b.turned
        ? { class: "box-board-strip", x: x + at * w, y, width: size * w, height: hgt }
        : { class: "box-board-strip", x, y: y + at * hgt, width: w, height: size * hgt }, g);
    }
    el("rect", { class: "box-board-edge", x, y, width: w, height: hgt }, g);
    if (big && box.fit) { // the room each side, to the floor's edge
      const label = (/** @type {number} */ lx, /** @type {number} */ ly, /** @type {string} */ text) =>
        (el("text", { class: "box-gap", x: lx, y: ly, "text-anchor": "middle" }, svg).textContent = text);
      const mm = (/** @type {number} */ v) => `${(v / 2).toFixed(1)} mm`;
      label(pad + (b.x * scale) / 2, y + hgt / 2 + 4, mm(box.fit.along));
      label(x + w / 2, pad + (b.y * scale) / 2 + 4, mm(box.fit.across));
    }
  }
  if (big) {
    el("text", { class: "box-gap", x: pad + (d.floor.w * scale) / 2, y: pad - 12, "text-anchor": "middle" }, svg).textContent = `${box.inside[0]} mm inside`;
  }
  return svg;
}

/**
 * @typedef {{name: string, size: [number, number] | null, build: boolean}} BoxBoard a board
 *   to show in the boxes: its size in holes ([columns, strips]), null when not laid out
 */

/**
 * Open Box view on board `showing` of `boards` (one: no chips).
 * @param {BoxBoard[]} boards @param {string} showing
 */
export async function openBoxView(boards, showing) {
  const body = h("div", { class: "box-view" });
  let on = boards.find((b) => b.name === showing) ?? boards[0];
  const chips = boards.length > 1 ? h("div", { class: "board-chips", role: "group", "aria-label": "Board in the boxes" }) : null;
  const source = "Sizes from the makers' drawings: Hammond's, and Tayda's for the 125B. Inside: at the floor (the walls slope out a little to the rim) and the body's depth under the lid.";
  /** @type {{board: [number, number] | null, boxes: import("./box-logic.js").Box[]}} */
  let got = { board: null, boxes: [] };

  /** The chips, the one in the boxes pressed. */
  const drawChips = () => {
    chips?.replaceChildren(...boards.map((b) => {
      const chip = h("button", { type: "button", class: "board-chip", "data-board": b.name, "aria-pressed": String(b === on), title: `Board ${b.name} in the boxes` }, [
        h("span", { class: "board-chip-name" }, [b.name]), ...(b.build ? [h("span", { class: "board-build" }, ["Build"])] : []),
      ]);
      chip.addEventListener("click", () => {
        if (b === on) return;
        on = b;
        void load(b.name);
      });
      return chip;
    }));
  };

  /** Board `name`'s fit in each box, then the cards. @param {string} [from] the chip pressed, given the focus back */
  const load = async (from) => {
    const size = on.size;
    const query = size && size[0] && size[1] ? `?columns=${size[0]}&strips=${size[1]}` : "";
    got = await getJson(`api/enclosures${query}`);
    drawChips();
    grid();
    if (from) /** @type {HTMLElement | null} */ (chips?.querySelector(`[data-board="${CSS.escape(from)}"]`) ?? null)?.focus();
  };

  /** The cards; `from`: the box just enlarged, given the focus back (Escape still reaches the sheet). @param {string} [from] */
  const grid = (from) => {
    const board = got.board;
    const strips = on.size?.[1] ?? 0;
    const widest = Math.max(...got.boxes.map((b) => b.inside[0]));
    const named = boards.length > 1 ? `board ${on.name}` : "this board";
    const lead = board
      ? `Each box's inside floor, to scale, with ${named} centred on it (${board[0].toFixed(1)} × ${board[1].toFixed(1)} mm). The pots, jacks and footswitch need room too: a board that only just fits on the floor may not fit under them. Click a box to see it larger.`
      : `${boards.length > 1 ? `Board ${on.name} isn't` : "No board"} laid out yet: lay one out to see it in each box. The boxes' inside floors, to scale:`;
    const cards = got.boxes.map((box) => {
      const words = box.fit ? fitWords(box.fit) : null;
      const card = h("button", { type: "button", class: "box-card", "data-box": box.name, title: `See the ${box.name} larger` }, [
        h("span", { class: "box-card-head" }, [h("span", { class: "box-name" }, [box.name]), h("span", { class: "box-dims" }, [`inside ${box.inside_text} · outside ${box.text}`])]),
        h("span", { class: "box-card-drawing" }, [drawBox(box, board, strips, CARD_PX / widest, false)]),
        ...(words ? [h("span", { class: `box-fit ${words.ok ? "ok" : "short"}` }, [words.text])] : []),
      ]);
      card.addEventListener("click", () => enlarge(box));
      return card;
    });
    body.replaceChildren(...(chips ? [chips] : []), h("p", { class: "hint box-lead" }, [lead]), h("div", { class: "box-grid" }, cards), h("p", { class: "hint box-source" }, [source]));
    if (from) /** @type {HTMLElement | undefined} */ (cards.find((c) => c.dataset.box === from))?.focus();
  };

  /** @param {import("./box-logic.js").Box} box */
  const enlarge = (box) => {
    const back = h("button", { type: "button", id: "box-back" }, ["← All boxes"]);
    back.addEventListener("click", () => grid(box.name));
    const words = box.fit ? fitWords(box.fit) : null;
    body.replaceChildren(
      h("div", { class: "box-big-head" }, [back, h("span", { class: "box-name" }, [box.name]), h("span", { class: "box-dims" }, [`inside ${box.inside_text} · outside ${box.text} · ${box.source}`])]),
      h("div", { class: "box-big" }, [drawBox(box, got.board, on.size?.[1] ?? 0, BIG_PX / box.inside[0], true)]),
      ...(words ? [h("p", { class: `box-fit ${words.ok ? "ok" : "short"}` }, [words.text])] : []),
      h("p", { class: "hint" }, [`${boards.length > 1 ? `Board ${on.name}` : "The board"} centred on the floor, seen from the open back. Placing the board and the parts on the lid comes later.`]),
    );
    back.focus();
  };

  await load();
  sheet({ title: "Box view", id: "box-view", body: [body], wide: true });
}
