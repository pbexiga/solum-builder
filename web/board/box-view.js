/**
 * The Board view's *Box view* (DOM, D-440): a sheet with each standard box's inside floor,
 * to scale, the kept board centred on it, and whether it fits; a click enlarges one box
 * (the ground for a box planner later). Nothing is saved. No board yet: the sizes only.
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
 * Open Box view for a board of `size` holes ([columns, strips]), or none.
 * @param {[number, number] | null} size
 */
export async function openBoxView(size) {
  const query = size && size[0] && size[1] ? `?columns=${size[0]}&strips=${size[1]}` : "";
  /** @type {{board: [number, number] | null, boxes: import("./box-logic.js").Box[]}} */
  const got = await getJson(`api/enclosures${query}`);
  const strips = size?.[1] ?? 0;
  const board = got.board;
  const widest = Math.max(...got.boxes.map((b) => b.inside[0]));
  const body = h("div", { class: "box-view" });
  const lead = board
    ? `Each box's inside floor, to scale, with this board centred on it (${board[0].toFixed(1)} × ${board[1].toFixed(1)} mm). The pots, jacks and footswitch need room too: a board that only just fits on the floor may not fit under them. Click a box to see it larger.`
    : "No board laid out yet: lay one out to see it in each box. The boxes' inside floors, to scale:";
  const source = "Sizes from the makers' drawings: Hammond's, and Tayda's for the 125B. Inside: at the floor (the walls slope out a little to the rim) and the body's depth under the lid.";

  /** The cards; `from`: the box just enlarged, given the focus back (Escape still reaches the sheet). @param {string} [from] */
  const grid = (from) => {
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
    body.replaceChildren(h("p", { class: "hint box-lead" }, [lead]), h("div", { class: "box-grid" }, cards), h("p", { class: "hint box-source" }, [source]));
    if (from) /** @type {HTMLElement | undefined} */ (cards.find((c) => c.dataset.box === from))?.focus();
  };

  /** @param {import("./box-logic.js").Box} box */
  const enlarge = (box) => {
    const back = h("button", { type: "button", id: "box-back" }, ["← All boxes"]);
    back.addEventListener("click", () => grid(box.name));
    const words = box.fit ? fitWords(box.fit) : null;
    body.replaceChildren(
      h("div", { class: "box-big-head" }, [back, h("span", { class: "box-name" }, [box.name]), h("span", { class: "box-dims" }, [`inside ${box.inside_text} · outside ${box.text} · ${box.source}`])]),
      h("div", { class: "box-big" }, [drawBox(box, board, strips, BIG_PX / box.inside[0], true)]),
      ...(words ? [h("p", { class: `box-fit ${words.ok ? "ok" : "short"}` }, [words.text])] : []),
      h("p", { class: "hint" }, ["The board centred on the floor, seen from the open back. Placing the board and the parts on the lid comes later."]),
    );
    back.focus();
  };

  grid();
  sheet({ title: "Box view", id: "box-view", body: [body], wide: true });
}
