/**
 * The board canvas (D-368): the stripboard drawn in SVG at real proportions, parts side,
 * parts as outlines with ref and value, shorted copper red (D-374), the off-board parts
 * beside it with their lugs and wires (D-375). Pans (drag the empty
 * board), zooms (wheel, the canvas's buttons), draws the guidance (D-377: the ratsnest,
 * the suggested cuts and links faded, the holes marked for a part being carried), and tells the view what was clicked,
 * pressed, dragged and hovered, as holes; draws the view's ghost (a part being carried, a
 * link being laid, the hole a tool would act on). The shapes come from `board-logic.js`;
 * the board and footprints from the view.
 */

import { fitView, holdView, panBy, revealPoint, viewBoxText, zoomAt, resizeView } from "../schematic/viewport.js";
import { STEP, columnName, holeName, holeXY, inOrder, itemRefs, itemShape, labelAt, labelOf, legLabel, linkTaps, partShapes, routePath, runRects, shownHoles, valueOf, wireHops, wireObstacles, wireRoutes } from "./board-logic.js";

const SVG = "http://www.w3.org/2000/svg";
const FIT_PAD = STEP; // board units round the shown holes when fitting
const MAX_FIT_SCALE = 6; // screen pixels per board unit when fitting a small board
const CLICK_PX = 4; // a press that moves less than this is a click, not a pan
const FLIP_MS = 450; // the board turning over (D-378)

/**
 * @param {string} tag @param {Record<string, string | number>} [attrs] @param {Element} [parent]
 * @returns {SVGElement}
 */
function el(tag, attrs = {}, parent) {
  const node = /** @type {SVGElement} */ (document.createElementNS(SVG, tag));
  for (const [k, v] of Object.entries(attrs)) node.setAttribute(k, String(v));
  parent?.appendChild(node);
  return node;
}

/**
 * A cut drawn as the copper scraped away (D-395): a square of bare board over the strip
 * at the hole, the hole still showing in it. The square is returned (`cls` its class).
 * @param {import("./board-logic.js").Hole} hole @param {string} cls @param {Element} parent
 * @returns {SVGElement}
 */
function scraped(hole, cls, parent) {
  const [x, y] = holeXY(hole);
  const w = STEP * 0.7;
  const square = el("rect", { x: x - w / 2, y: y - STEP / 2, width: w, height: STEP, class: cls }, parent);
  el("circle", { cx: x, cy: y, r: STEP * 0.14, class: "hole cut-hole" }, parent);
  return square;
}

const TAG_SIZE = 2.8; // a leg name's letters, board units (monospaced: 0.6 em wide each)

/**
 * A leg's name as a tag (D-519): slate-blue plate, a steel-blue edge, bone letters. Beside
 * its hole on the side away from the part's middle (`side` −1 left, 1 right), so a chip's
 * names sit outside it, level with their pins; a part standing in one column (`side` 0)
 * has them above and right of each hole. Centred on its own middle, so a turned-over
 * board's mirrored text stays in it.
 * @param {[number, number]} at the hole @param {string} name @param {number} side
 * @returns {SVGElement}
 */
function legTag([x, y], name, side) {
  const w = name.length * TAG_SIZE * 0.6 + 1.6;
  const h = TAG_SIZE + 1.2;
  const cx = side < 0 ? x - STEP * 0.3 - w / 2 : x + STEP * (side ? 0.3 : 0.2) + w / 2;
  const cy = side ? y : y - STEP * 0.42;
  const g = el("g", { class: "leg-name" });
  el("rect", { x: cx - w / 2, y: cy - h / 2, width: w, height: h, rx: 0.8, class: "leg-tag" }, g);
  el("text", { x: cx, y: cy, "text-anchor": "middle", "dominant-baseline": "central" }, g).textContent = name;
  return g;
}

/**
 * One of a part's shapes (`partShapes`), leads aside: a body, a band, a marking.
 * @param {import("./board-logic.js").Shape} s @param {Element} parent
 */
function drawShape(s, parent) {
  if (s.kind === "rect") el("rect", { x: s.x, y: s.y, width: s.w, height: s.h, rx: Math.min(s.h / 3, 3), transform: `rotate(${s.angle} ${s.cx} ${s.cy})`, class: "body" }, parent);
  else if (s.kind === "circle") el("circle", { cx: s.cx, cy: s.cy, r: s.r, class: "body" }, parent);
  else if (s.kind === "band") el("rect", { x: s.x, y: s.y, width: s.w, height: s.h, transform: `rotate(${s.angle} ${s.cx} ${s.cy})`, class: `band band-${s.colour}` }, parent);
  else if (s.kind === "path") el("path", { d: s.d, transform: `translate(${s.cx} ${s.cy}) rotate(${s.angle})`, class: s.cls }, parent);
}

let masks = 0; // each lead mask's id, unique across every board drawn on the page

/**
 * End a part's leads at its body's edge (D-519): what runs under the body is masked off, so
 * See-through's faint bodies show the copper under them, not wire lines through the bands
 * or a trimmer's lugs joined in a V. With solid bodies it looks the same as before.
 * @param {SVGElement} leads the part's leads, in a group @param {SVGElement} part its group
 * @param {SVGElement} defs where the mask goes (apart from the part, which holds only what's drawn)
 */
function cutAtBody(leads, part, defs) {
  const id = `lead-mask-${++masks}`;
  const big = { x: -1e5, y: -1e5, width: 2e5, height: 2e5 };
  const mask = el("mask", { id, maskUnits: "userSpaceOnUse", ...big }, defs);
  el("rect", { ...big, fill: "white" }, mask);
  for (const body of part.querySelectorAll(":scope > .body")) {
    const hole = /** @type {SVGElement} */ (body.cloneNode(false));
    hole.removeAttribute("class");
    hole.setAttribute("fill", "black");
    mask.append(hole);
  }
  leads.setAttribute("mask", `url(#${id})`);
}

/**
 * @typedef {import("./board-logic.js").Hole} Hole
 * @typedef {{ref: string | null, hole: Hole, link: [Hole, Hole] | null, item: string | null,
 *   lug: string | null, wire: {index: number, end: "lug" | "far" | "run", run: number} | null,
 *   suggest: {kind: "cut" | "link", holes: Hole[]} | null, mark: string | null,
 *   point: [number, number]}} Spot
 *   what's under the pointer: a board part's ref, the nearest hole, a link's ends; an
 *   off-board part's ref, a lug's end, a wire's number and which end (D-375) or which of
 *   its middle runs (`end` "run", D-380); a suggested
 *   cut or link (D-377); an overlap's mark, by its key (D-398); the point in board units
 * @typedef {{
 *   onClick: (spot: Spot) => void,
 *   onLine: (axis: "column" | "strip", line: number, x: number, y: number) => void,
 *   onPress: (spot: Spot) => boolean,
 *   onDrag: (hole: Hole, point: [number, number]) => void,
 *   onRelease: (hole: Hole, moved: boolean, spot: Spot) => void,
 *   onHover: (hole: Hole | null, point?: [number, number]) => void,
 *   onMenu: (spot: Spot, x: number, y: number) => boolean,
 *   onView?: (vb: import("../schematic/viewport.js").ViewBox) => void,
 * }} CanvasApp
 *   `onClick`: a press that didn't move (and the view didn't take); `onLine`: a ruler's mark
 *   clicked (a column's letter, a strip's number), at (x, y) in the window; `onPress`: true
 *   when the view takes the press (moving a part, laying a link), so it's dragged through
 *   `onDrag` and ended by `onRelease` (with what's under the pointer there) instead of
 *   panning; `onHover`: the pointer over the board with no button down (null: it left);
 *   `onMenu`: a right-click, true when the view showed a menu for it; `onView`: the view
 *   zoomed, panned or fitted (Compare's boards moving together, D-479)
 * @typedef {{part?: {fp: Footprint, legs: Array<[string, Hole]>, standing: boolean, body?: number | null}, link?: [Hole, Hole], hole?: Hole,
 *   item?: {item: OffItem, at: Hole}, wire?: {x1: number, y1: number, x2: number, y2: number},
 *   route?: Array<[number, number]>, marks?: Hole[], moving?: [Hole, Hole]}} Ghost
 *   what the view is about to do, drawn faint over the board; `moving`: the link whose end
 *   is being dragged, faded under its new place (D-416); `marks`: the holes where a
 *   carried part's legs would join their nets (D-377); `route`: a wire's route as a run of
 *   it is dragged (D-380)
 * @typedef {{rats: Array<{net: string, a: Hole, b: Hole}>, cuts: Hole[], links: Array<[Hole, Hole]>}} Guide
 *   the guidance drawn on the board (D-377): the ratsnest, the suggested cuts and links
 * @typedef {import("./board-logic.js").OffItem} OffItem
 * @typedef {import("./board-logic.js").LugAt} LugAt
 * @typedef {{items: Array<{item: OffItem, at: Hole}>, wires: Array<{index: number,
 *   line: import("./board-logic.js").WireLine, title: string, pad?: boolean}>, lugs?: Record<string, import("./board-logic.js").LugAt>}} OffBoard
 *   the off-board parts beside the board, where, and the wires' ends (D-375), drawn routed
 *   with hops (D-379); `pad`: the wire's far end is in a hole (a solder joint on the copper side)
 * @typedef {import("./board-logic.js").Board} Board
 * @typedef {import("./board-logic.js").Footprint} Footprint
 */

/**
 * @param {SVGSVGElement} svg @param {CanvasApp} app
 */
const FOUND_MS = 1600; // how long Find part rings the part (as the schematic's)

export function boardCanvas(svg, app) {
  /** @type {import("../schematic/viewport.js").ViewBox} */
  let vb = { x: 0, y: 0, w: 100, h: 100 };
  /** @type {{width: number, height: number} | null} */
  let shown = null;
  /** @type {{c0: number, s0: number, c1: number, s1: number} | null} */
  let holes = null;
  /** @type {{minX: number, minY: number, maxX: number, maxY: number} | null} the off-board parts' extent */
  let beside = null;
  /** @type {Record<string, import("./board-logic.js").LugAt>} each tagged wire's tag, where it is (D-510) */
  let tags = {};
  /** @type {string[]} */
  let lit = [];
  /** @type {string[]} */
  let litItems = [];
  /** @type {Set<string>} */
  let litNets = new Set();
  /** @type {Set<number>} the off-board wires lit: the selected net's (D-406) */
  let litWires = new Set();
  /** @type {Ghost | null} */
  let ghosted = null;
  let pressing = false; // a press on the board is being dragged: no hover then
  let copper = false; // the copper side up (Hide parts, D-390)
  let mirrored = false; // either side turned over, as you hold the board to solder (Flip)
  const turned = () => mirrored;
  let flipping = false;
  /** @type {{ref: string, until: number} | null} the part Find part rings, until when (performance.now()) */
  let ringed = null;
  /** @type {[boolean, boolean, ((copper: boolean) => void) | undefined] | null} the side asked for while turning: shown once it lands */
  let queued = null;
  /** @type {Parameters<typeof draw> | null} the last drawing, drawn again when the board turns over */
  let drawn = null;
  /** The board's middle column, in board units: what it turns over about. */
  const middle = () => (holes ? ((holes.c0 + holes.c1) / 2) * STEP : 0);

  const size = () => {
    const r = svg.getBoundingClientRect();
    return { width: r.width || 800, height: r.height || 600 };
  };
  const apply = (/** @type {boolean} */ tell = true) => {
    svg.setAttribute("viewBox", viewBoxText(vb));
    shown = size();
    if (tell) app.onView?.(vb);
  };
  const toBoard = (/** @type {number} */ clientX, /** @type {number} */ clientY) => {
    const r = svg.getBoundingClientRect();
    const x = vb.x + ((clientX - r.left) / (r.width || 1)) * vb.w;
    return [turned() ? 2 * middle() - x : x, vb.y + ((clientY - r.top) / (r.height || 1)) * vb.h];
  };
  new ResizeObserver(() => {
    if (!shown || svg.getBoundingClientRect().width === 0) return; // hidden: keep the view
    const now = size();
    if (now.width !== shown.width || now.height !== shown.height) vb = resizeView(vb, shown, now);
    apply(false);
  }).observe(svg);

  /**
   * Fit the view to the board drawn, or to a board of `holes` columns and strips from the
   * top-left hole (Compare's boards at one scale, D-479).
   * @param {[number, number]} [sized]
   */
  function fit(sized) {
    const at = sized ? { c0: 0, s0: 0, c1: sized[0] - 1, s1: sized[1] - 1 } : holes;
    if (!at) return;
    const { width, height } = size();
    const box = { // the rulers sit a hole outside the margin
      minX: (at.c0 - 1) * STEP - FIT_PAD, minY: (at.s0 - 1) * STEP - FIT_PAD,
      maxX: at.c1 * STEP + FIT_PAD, maxY: at.s1 * STEP + FIT_PAD,
    };
    if (beside && !sized) {
      box.minX = Math.min(box.minX, beside.minX - FIT_PAD);
      box.minY = Math.min(box.minY, beside.minY - FIT_PAD);
      box.maxX = Math.max(box.maxX, beside.maxX + FIT_PAD);
      box.maxY = Math.max(box.maxY, beside.maxY + FIT_PAD);
    }
    vb = fitView(box, width, height);
    const minW = width / MAX_FIT_SCALE;
    if (vb.w < minW) vb = zoomAt(vb, vb.x + vb.w / 2, vb.y + vb.h / 2, vb.w / minW);
    apply();
  }

  /** The hole nearest a point in the window. @param {number} clientX @param {number} clientY @returns {Hole} */
  const holeAt = (clientX, clientY) => {
    const [x, y] = toBoard(clientX, clientY);
    return [Math.round(x / STEP), Math.round(y / STEP)];
  };

  /**
   * Draw a board. `fit`: fit the view to it (the first time it's shown).
   * @param {Board} board @param {Record<string, Footprint>} footprints @param {any} circuit
   * @param {{fit?: boolean, values?: boolean, rulers?: boolean, fixed?: boolean, shorted?: Array<[number, number, number]>, rails?: Record<string, Array<[number, number, number]>>, off?: OffBoard, keepOff?: boolean, guide?: Guide, seeThrough?: boolean, chosen?: Record<string, string>, paper?: boolean,
   *   marks?: Array<{key: string, at: [number, number], title: string}>}} [opts]
   *   `values`: label parts with their values too; `rulers`: the columns' letters and the
   *   strips' numbers, each a menu of size changes (a board that's started); `fixed`: auto-grow
   *   off, the margin greyed (D-372); `shorted`: the copper carrying two nets, red (D-374);
   *   `rails`: the copper carrying only a rail, by net, tinted (Highlight rails, D-381);
   *   `off`: the off-board parts and wires (D-375); `keepOff`: they stay drawn with the
   *   copper side up, landing on their holes (the live view, D-416; the package's copper
   *   pages leave them off); `guide`: the guidance (D-377);
   *   `seeThrough`: the parts' bodies faint, the copper and cuts under them showing (D-378);
   *   `chosen`: the parts moved on or off the board by choice, each its mark's words (D-385);
   *   `paper`: the board's own holes only, no margin round it (the package's drawing, D-386);
   *   `marks`: the overlap warnings marked where the bodies touch, as the schematic's
   *   problem marks (D-398), a click opens the warning
   */
  function draw(board, footprints, circuit, { fit: fitting = false, values = true, rulers = false, fixed = false, shorted = [], rails = {}, off = { items: [], wires: [] }, keepOff = false, guide = { rats: [], cuts: [], links: [] }, seeThrough = false, chosen = {}, paper = false, marks: flagged = [] } = {}) {
    drawn = [board, footprints, circuit, { values, rulers, fixed, shorted, rails, off, keepOff, guide, seeThrough, chosen, paper, marks: flagged }];
    holes = paper ? { c0: 0, s0: 0, c1: board.columns - 1, s1: board.strips - 1 } : shownHoles(board);
    beside = null;
    tags = off.lugs ?? {};
    for (const { item, at } of off.items) {
      // a tagged wire's tags (D-510) where they are, any other part its body and name
      const boxes = item.shape === "flags" ? item.lugs.flatMap((l) => tags[l.end]?.box ?? []) : [itemShape(item, at).body];
      for (const body of boxes) {
        const [minX, minY, maxX, maxY] = [body.x, body.y - STEP, body.x + body.w, body.y + body.h + STEP];
        beside = beside ? { minX: Math.min(beside.minX, minX), minY: Math.min(beside.minY, minY), maxX: Math.max(beside.maxX, maxX), maxY: Math.max(beside.maxY, maxY) } : { minX, minY, maxX, maxY };
      }
    }
    svg.replaceChildren();
    const root = el("g", { class: ["board", fixed ? "board-fixed" : "", seeThrough ? "see-through" : "", copper ? "copper" : "", keepOff ? "keep-off" : ""].filter(Boolean).join(" ") }, svg);
    if (turned()) root.setAttribute("transform", `translate(${2 * middle()} 0) scale(-1 1)`);
    const { c0, s0, c1, s1 } = holes;
    const half = STEP / 2;
    // the margin's holes, faint; the board itself, its strips and holes
    el("rect", { x: c0 * STEP - half, y: s0 * STEP - half, width: (c1 - c0 + 1) * STEP, height: (s1 - s0 + 1) * STEP, class: "board-margin" }, root);
    if (board.columns && board.strips) {
      el("rect", { x: -half, y: -half, width: board.columns * STEP, height: board.strips * STEP, class: "board-base" }, root);
      const strips = el("g", { class: "strips" }, root);
      for (let s = 0; s < board.strips; s++) {
        el("rect", { x: -half + 0.6, y: s * STEP - half + 0.8, width: board.columns * STEP - 1.2, height: STEP - 1.6, rx: 1, class: "strip" }, strips);
      }
      for (const [net, runs] of Object.entries(rails)) {
        const cls = net === "GND" ? "rail-ground" : "rail-supply";
        for (const r of runRects(runs)) el("rect", { x: r.x + 0.6, y: r.y + 0.8, width: r.w - 1.2, height: r.h - 1.6, rx: 1, class: `strip ${cls}`, "data-rail": net }, strips);
      }
      for (const r of runRects(shorted)) el("rect", { x: r.x + 0.6, y: r.y + 0.8, width: r.w - 1.2, height: r.h - 1.6, rx: 1, class: "strip shorted" }, strips);
    }
    const dots = el("g", { class: "holes" }, root);
    for (let s = s0; s <= s1; s++) {
      for (let c = c0; c <= c1; c++) {
        const on = c >= 0 && s >= 0 && c < board.columns && s < board.strips;
        el("circle", { cx: c * STEP, cy: s * STEP, r: STEP * 0.14, class: on ? "hole" : "hole off" }, dots);
      }
    }
    const marks = el("g", { class: "cuts" }, root);
    for (const cut of board.cuts) scraped(cut, "cut", marks).setAttribute("data-hole", holeName(cut));
    const links = el("g", { class: "links" }, root);
    for (const [a, b] of board.links) {
      const [x1, y1] = holeXY(a);
      const [x2, y2] = holeXY(b);
      const g = el("g", { class: "board-link", "data-a": a.join(","), "data-b": b.join(",") }, links);
      el("line", { x1, y1, x2, y2, class: "link-hit" }, g);
      el("line", { x1, y1, x2, y2, class: "link" }, g);
      for (const [x, y] of [[x1, y1], [x2, y2]]) el("circle", { cx: x, cy: y, r: STEP * 0.18, class: "link-end" }, g);
    }
    for (const tap of linkTaps(board.links)) { // two links' ends in one hole: one joint (D-410)
      const [cx, cy] = holeXY(tap);
      el("circle", { cx, cy, r: STEP * 0.28, class: "link-tap", "data-hole": holeName(tap) }, links);
    }
    const items = el("g", { class: "off-items" }, root);
    const itemNames = el("g", { class: "off-labels" }); // a switch's name above it: over the wires, put in after them
    for (const { item, at } of off.items) drawItem(item, at, items, values, chosen[item.ref] ? "off-item chosen" : undefined, chosen[item.ref], itemNames);
    if (rulers) {
      const ruled = el("g", { class: "rulers" }, root);
      const mark = (/** @type {"column" | "strip"} */ axis, /** @type {number} */ line, /** @type {number} */ x, /** @type {number} */ y, /** @type {string} */ text) => {
        const g = el("g", { class: "ruler", "data-axis": axis, "data-line": line }, ruled);
        el("rect", { x: x - half, y: y - half, width: STEP, height: STEP, class: "ruler-hit" }, g);
        const label = el("text", { x, y, "text-anchor": "middle", "dominant-baseline": "central" }, g);
        label.textContent = text;
        el("title", {}, g).textContent = `${axis === "column" ? "Column" : "Strip"} ${text}: insert or remove`;
      };
      for (let c = 0; c < board.columns; c++) mark("column", c, c * STEP, (s0 - 1) * STEP, columnName(c));
      for (let s = 0; s < board.strips; s++) mark("strip", s, (c0 - 1) * STEP, s * STEP, String(s + 1));
    }
    const defs = el("defs", {}, root); // the leads' masks (D-519)
    const parts = el("g", { class: "board-parts" }, root);
    const labels = el("g", { class: "board-labels" }); // the parts' text, over everything but the leg names (D-520)
    const legNames = el("g", { class: "leg-names" }); // the hovered part's leg names, on top of all (D-519)
    for (const placed of board.parts) {
      const fp = footprints[placed.ref];
      const g = el("g", { class: fp ? `board-part kind-${fp.kind}${fp.look?.minus ? " polarised" : ""}${chosen[placed.ref] ? " chosen" : ""}` : "board-part stale", "data-ref": placed.ref }, parts);
      if (chosen[placed.ref]) el("title", {}, g).textContent = `${placed.ref}, ${chosen[placed.ref]}`;
      if (!fp) {
        // no longer in the circuit, or no footprint: its legs only, marked
        for (const [, hole] of placed.legs) el("circle", { cx: holeXY(hole)[0], cy: holeXY(hole)[1], r: STEP * 0.3, class: "leg" }, g);
        continue;
      }
      const legs = inOrder(fp, placed.legs);
      const shapes = partShapes(fp, legs, placed.standing, placed.body);
      const leads = el("g", { class: "leads" }, g);
      for (const s of shapes.filter((s) => s.kind === "lead")) el("line", { x1: s.x1, y1: s.y1, x2: s.x2, y2: s.y2, class: "lead" }, leads);
      for (const s of shapes) drawShape(s, g);
      if (leads.childElementCount) cutAtBody(leads, g, defs);
      for (const [, hole] of legs) el("circle", { cx: holeXY(hole)[0], cy: holeXY(hole)[1], r: STEP * 0.16, class: "leg" }, g);
      const named = el("g", { class: "part-leg-names", "data-ref": placed.ref }, legNames);
      const middle = legs.reduce((sum, [, hole]) => sum + holeXY(hole)[0], 0) / legs.length;
      for (const [leg, hole] of legs) { // named on hover (D-378), over everything, outside the part (D-519)
        const [x] = holeXY(hole);
        named.append(legTag(holeXY(hole), legLabel(fp, leg), Math.abs(x - middle) < STEP / 2 ? 0 : Math.sign(x - middle)));
      }
      const [lx, ly] = labelAt(shapes);
      const text = el("text", { x: lx, y: ly, class: "board-label", "text-anchor": "middle", "data-ref": placed.ref }, labels);
      const value = values ? valueOf(circuit, placed.ref, fp.refs) : "";
      // its label on a line of its own, smaller, between the ref and the value (D-512)
      const label = labelOf(circuit, placed.ref, fp.refs);
      const lines = [label ? "-0.65em" : value ? "-0.15em" : "0.35em", "1.05em", "1.05em"];
      el("tspan", { x: lx, dy: lines[0], class: "ref" }, text).textContent = placed.ref;
      if (label) el("tspan", { x: lx, dy: lines[1], class: "label" }, text).textContent = label;
      if (value) el("tspan", { x: lx, dy: label ? "1.25em" : lines[2], class: "value" }, text).textContent = value;
    }
    const guiding = el("g", { class: "guide" }, root); // over the parts, so a suggestion can be clicked
    for (const { net, a, b } of guide.rats) {
      const [x1, y1] = holeXY(a);
      const [x2, y2] = holeXY(b);
      el("line", { x1, y1, x2, y2, class: "rat", "data-net": net }, guiding);
      for (const [cx, cy] of [[x1, y1], [x2, y2]]) el("circle", { cx, cy, r: 0.9, class: "rat rat-end", "data-net": net }, guiding);
    }
    for (const [a, b] of guide.links) {
      const [x1, y1] = holeXY(a);
      const [x2, y2] = holeXY(b);
      const g = el("g", { class: "suggested", "data-suggest": "link", "data-holes": `${a.join(",")};${b.join(",")}` }, guiding);
      el("line", { x1, y1, x2, y2, class: "link-hit" }, g);
      el("line", { x1, y1, x2, y2, class: "suggested-link" }, g);
      el("title", {}, g).textContent = `Suggested link ${holeName(a)}–${holeName(b)}: click to lay it`;
    }
    for (const cut of guide.cuts) {
      const [x, y] = holeXY(cut);
      const g = el("g", { class: "suggested", "data-suggest": "cut", "data-holes": cut.join(",") }, guiding);
      el("circle", { cx: x, cy: y, r: STEP * 0.45, class: "suggest-hit" }, g);
      scraped(cut, "suggested-cut", g);
      el("title", {}, g).textContent = `Suggested cut at ${holeName(cut)}: click to cut the strip there`;
    }
    const wires = el("g", { class: "off-wires" }, root); // over the parts: a wire lies on top
    const routes = wireRoutes(off.wires.map((w) => w.line), board, wireObstacles(board, footprints, off.items, off.lugs));
    const hops = wireHops(routes);
    const byHand = (/** @type {number} */ i) => Number(Boolean(off.wires[i].line.runs?.length));
    const order = off.wires.map((_, i) => i).sort((a, b) => byHand(a) - byHand(b)); // moved by hand on top: pressed first (D-380)
    for (const i of order) {
      const { index, line, title, pad } = off.wires[i];
      const route = routes[i] ?? [[line.x1, line.y1], [line.x2, line.y2]];
      const g = el("g", { class: ["off-wire", line.loose ? "loose" : "", line.free ? "tagged" : "", pad ? "pad" : "", byHand(i) ? "by-hand" : ""].filter(Boolean).join(" "), "data-wire": index }, wires);
      el("path", { d: routePath(route, hops[i]), class: "wire" }, g);
      el("path", { d: routePath(route, hops[i]), class: "wire-hit" }, g); // the whole wire lights on hover; a press looks through it (spotAt)
      for (let run = 1; run < route.length - 2; run++) { // its middle runs, each moved by dragging (D-380)
        const [[ax, ay], [bx, by]] = [route[run], route[run + 1]];
        el("line", { x1: ax, y1: ay, x2: bx, y2: by, class: `wire-run ${ay === by ? "level" : "upright"}`, "data-end": "run", "data-run": run }, g);
      }
      const [gx, gy] = route[0]; // the lug end: soldered in the lug, as the far end in its hole
      el("circle", { cx: gx, cy: gy, r: STEP * 0.22, class: "wire-end lug-end", "data-end": "lug" }, g);
      el("circle", { cx: line.x2, cy: line.y2, r: STEP * 0.22, class: "wire-end far-end", "data-end": "far" }, g);
      el("title", {}, g).textContent = title;
    }
    root.append(itemNames);
    const warned = el("g", { class: "board-marks" }, root); // over everything, as the schematic's (D-176)
    const r = STEP * 0.3;
    for (const { key, at: [x, y], title } of flagged) {
      const g = el("g", { class: "problem-mark sev-warning", "data-mark": key }, warned);
      el("path", { d: `M${x},${y - r - 1} L${x + r + 1},${y + r} L${x - r - 1},${y + r} Z` }, g);
      el("title", {}, g).textContent = title;
    }
    root.append(labels, legNames);
    el("g", { class: "ghost" }, root);
    // turned over: every name, value and label turned back about where it stands, readable
    if (turned()) for (const t of root.querySelectorAll("text")) t.setAttribute("transform", `translate(${2 * Number(t.getAttribute("x"))} 0) scale(-1 1)`);
    if (fitting || !shown) fit();
    else apply();
    light(lit, litItems);
    lightNets(litNets);
    lightWires(litWires);
    ghost(ghosted);
    if (ringed && performance.now() < ringed.until) ring(ringed.ref); // Find's ring outlives a redraw (a check's answer)
  }

  /** Ring the part `ref` (Find part) where it's drawn now; false when it isn't drawn (still in the tray). @param {string} ref */
  function ring(ref) {
    const found = svg.querySelector(`.board-parts .board-part[data-ref="${CSS.escape(ref)}"]`)
      ?? svg.querySelector(`.off-items .off-item[data-refs~="${CSS.escape(ref)}"]`);
    if (!(found instanceof SVGGraphicsElement)) return null;
    const box = found.getBBox();
    const pad = STEP * 0.4;
    svg.querySelector(".found-ring")?.remove();
    el("rect", { x: box.x - pad, y: box.y - pad, width: box.width + 2 * pad, height: box.height + 2 * pad, rx: STEP * 0.3, class: "found-ring", "data-found": ref }, /** @type {Element} */ (found.parentElement));
    return box;
  }

  /** Light the off-board wires `indexes` (the selected net's, D-406). @param {Set<number>} indexes */
  function lightWires(indexes) {
    litWires = indexes;
    for (const g of svg.querySelectorAll(".off-wire")) g.classList.toggle("lit", indexes.has(Number(g.getAttribute("data-wire"))));
  }

  /** Light the ratsnest lines of `nets` (a selected or carried part's, D-377). @param {Set<string>} nets */
  function lightNets(nets) {
    litNets = nets;
    for (const line of svg.querySelectorAll(".guide .rat")) line.classList.toggle("lit", nets.has(line.getAttribute("data-net") ?? ""));
  }

  /**
   * An off-board part: its body with its name, its lugs labelled. A row of lugs hangs
   * below a box named inside; a switch is drawn as the real one from behind (D-384): a
   * footswitch's rounded square, a toggle's slim box, a rotary's disc, the lugs inside,
   * the name above and each lug's label beside it; a tube's socket a disc too, from the
   * wiring side, its pins numbered clockwise from the gap at the top (D-430).
   * @param {OffItem} item @param {Hole} at @param {Element} parent @param {boolean} values @param {string} [cls]
   * @param {string} [mark] why it's off the board when that's the builder's choice (D-385)
   * @param {Element} [names] where a name drawn above the body goes (a layer over the wires,
   *   so none crosses it); else with the part
   */
  /** The off-board parts that bring a supply in: their ground lug gets the GND tag (D-510). */
  const BRINGS = new Set(["jack", "dcjack", "battery"]);

  function drawItem(item, at, parent, values, cls = "off-item", mark = "", names) {
    const { body, lugs, wall } = itemShape(item, at);
    const g = el("g", { class: `${cls} off-${item.kind} off-shape-${item.shape}`, "data-item": item.ref, "data-refs": itemRefs(item).join(" ") }, parent);
    if (item.shape === "flags") return drawTags(item, g);
    if (item.shape === "rotary" || item.shape === "socket") el("circle", { cx: body.x + body.w / 2, cy: body.y + body.h / 2, r: body.w / 2, class: "off-body" }, g);
    else el("rect", { x: body.x, y: body.y, width: body.w, height: body.h, rx: item.shape === "stomp" ? STEP * 0.8 : 2, class: "off-body" }, g);
    const value = values && item.value ? item.value : "";
    const name = item.kind === "power" ? item.name : item.ref;
    // its label as a part's on the board (D-512): small, after its ref; under it in a box,
    // beside it over one
    const label = item.kind === "power" ? "" : item.label ?? "";
    if (wall) { // the name higher when the lugs' tags take the box's bottom
      const tagged = BRINGS.has(item.kind) && item.lugs.some((x) => x.net === "GND" || (item.role && x.end.endsWith(".T")));
      const x = body.x + body.w / 2;
      const text = el("text", { x, y: body.y + (tagged ? STEP * (label ? 0.6 : 0.5) : body.h / 2), class: "off-label", "text-anchor": "middle" }, g);
      el("tspan", { x, dy: label ? "-0.65em" : value ? "-0.15em" : "0.35em", class: "ref" }, text).textContent = name;
      if (label) el("tspan", { x, dy: "1.05em", class: "label" }, text).textContent = label;
      if (value) el("tspan", { x, dy: label ? "1.25em" : "1.05em", class: "value" }, text).textContent = value;
    } else {
      // over it, in the hole above (`wireObstacles`' labels): the ref and label, the type on a
      // line under them (the user: the type under "SW1 Bypass")
      const x = body.x + body.w / 2;
      const text = el("text", { x, y: body.y - STEP * (value ? 0.66 : 0.3), class: "off-label", "text-anchor": "middle", "data-item": item.ref }, names ?? g);
      el("tspan", { class: "ref" }, text).textContent = name;
      if (label) el("tspan", { dx: "0.5em", class: "label" }, text).textContent = label;
      if (value) el("tspan", { x, dy: "1.1em", class: "value" }, text).textContent = value;
    }
    el("title", {}, g).textContent = mark ? `${item.name}, ${mark}` : item.name;
    for (const lug of lugs) {
      const l = el("g", { class: "lug", "data-lug": lug.end }, g);
      el("circle", { cx: lug.x, cy: lug.y, r: STEP * 0.32, class: "lug-ring" }, l);
      // where ground comes in (a jack's sleeve, a battery's or DC jack's −) a GND tag, and a
      // drawn jack's tip its IN or OUT tag, as the undrawn jacks' (D-510): in the box over the
      // lug's letter (kept: T and S say which lug to solder), pointing down at it; another lug
      // on ground the ground sign
      const net = item.lugs.find((x) => x.end === lug.end)?.net;
      const tag = wall && BRINGS.has(item.kind) && (net === "GND" ? ["GND", "ground"] : item.role && lug.end.endsWith(".T") ? [item.role, "signal"] : null);
      const grounded = net === "GND" && !tag && !wall; // its ground sign goes before the name
      const label = wall ? { x: lug.x, y: lug.y - STEP * 0.6, "text-anchor": "middle" } : { x: lug.x + STEP * (grounded ? 0.8 : 0.42), y: lug.y - STEP * 0.3, "text-anchor": "start" };
      el("text", { ...label, class: "lug-label" }, l).textContent = lug.label;
      if (tag) tagShape(lug.x, lug.y - STEP * 0.88, 2, tag[0], tag[1], l, STEP * 0.26);
      // a lug on ground: a small ground sign just before its name, at its height and its
      // size, on every part (⏚ C1, ⏚ 1), clear of the lug and the box (the user: it sat
      // against a switch's lug); beside a lug the name moves over for it
      if (net === "GND" && !tag) groundSign(wall ? lug.x - STEP * 0.45 : lug.x + STEP * 0.58, label.y - STEP * 0.3, STEP * 0.16, l);
      const words = item.lugs.find((x) => x.end === lug.end)?.words;
      const named = words ? `${item.ref} pin ${lug.label} (${words})` : `${item.ref} ${lug.label}`;
      el("title", {}, l).textContent = `${named}: drag to a hole or another lug to wire it`;
    }
  }

  /**
   * A tag (D-510): its point at (x, y), its body `side` of it (-1 left, 1 right, 0 below,
   * 2 above),
   * `label` in it; `kind` (signal, ground, supply) its colour when it isn't its group's.
   * @param {number} x @param {number} y @param {number} side @param {string} label
   * @param {string | null} kind @param {Element} parent @param {number} [h] its half height
   */
  function tagShape(x, y, side, label, kind, parent, h = STEP * 0.42) {
    const g = el("g", { class: kind ? `tag tag-${kind}` : "tag-shape" }, parent);
    const w = Math.max(h * 2.6, h * (1.1 + label.length));
    const text = (/** @type {number} */ tx, /** @type {number} */ ty) => {
      const t = el("text", { x: tx, y: ty, class: "tag-label", "text-anchor": "middle", style: `font-size: ${(h / (STEP * 0.42)) * 3.6}px` }, g);
      t.textContent = label;
    };
    if (side === 0 || side === 2) { // under its lug pointing up at it, or over it pointing down
      const v = side === 0 ? 1 : -1;
      const [top, bottom, half] = [y + v * h * 0.8, y + v * (h * 0.8 + 2 * h), w / 2];
      el("polygon", { points: [[x, y], [x + half, top], [x + half, bottom], [x - half, bottom], [x - half, top]].map((p) => p.join(",")).join(" "), class: "tag-body" }, g);
      text(x, (top + bottom) / 2 + h * 0.36);
      return;
    }
    const back = x + side * (h * 0.8 + w);
    el("polygon", { points: [[x, y], [x + side * h * 0.8, y - h], [back, y - h], [back, y + h], [x + side * h * 0.8, y + h]].map((p) => p.join(",")).join(" "), class: "tag-body" }, g);
    text(x + side * (h * 0.8 + w / 2), y + h * 0.36);
  }

  /**
   * The ground sign: a short stem from (x, y) down to three bars, each narrower, `half`
   * the widest's half width.
   * @param {number} x @param {number} y @param {number} half @param {Element} parent
   */
  function groundSign(x, y, half, parent) {
    const g = el("g", { class: "ground-sign" }, parent);
    el("line", { x1: x, y1: y, x2: x, y2: y + half }, g);
    [1, 0.62, 0.25].forEach((k, i) => {
      const by = y + half * (1 + 0.55 * i);
      el("line", { x1: x - half * k, y1: by, x2: x + half * k, y2: by }, g);
    });
  }

  /**
   * A tagged wire's tags (no jack drawn, or a supply no drawn part brings, D-510): each
   * lug a tag at its wire's free end, its point where the wire starts, saying what the
   * wire is (IN, OUT, RING, GND, 9V); hollow until it's wired. No box: the tags are where
   * their wires lead, not where the part was put.
   * @param {OffItem} item @param {Element} g
   */
  function drawTags(item, g) {
    for (const lug of item.lugs) {
      const at = tags[lug.end];
      if (!at) continue;
      const kind = lug.net === "GND" ? "ground" : item.kind === "supply" ? "supply" : "signal";
      const l = el("g", { class: `lug tag tag-${kind}${at.wired ? "" : " unwired"}`, "data-lug": lug.end }, g);
      if (at.from) el("line", { x1: at.from[0], y1: at.from[1], x2: at.x, y2: at.y, class: "tag-guide" }, l); // where its wire would go
      tagShape(at.x, at.y, at.side ?? -1, lug.label, null, l);
      const what = kind === "ground" ? "ground" : lug.label;
      el("title", {}, l).textContent = at.wired ? `${item.name}: ${what} (net ${lug.net}): drag its wire's end to move it` : `${item.name}: ${what}, not wired yet: drag it to a hole on its net's strip`;
    }
    el("title", {}, g).textContent = `${item.name}: ${item.details}`;
  }

  /**
   * Show the parts side or the copper side (`up`, Hide parts), either turned over or not
   * (`mirror`: Flip shows the back, the copper side turned over, D-406). A change of mirroring is a
   * short animation turning the board over, none when the system asks for less motion; the
   * rest is at once. Holes are picked through the mirror. Asked again while it turns (Flip
   * pressed twice), the last side asked for is shown once it lands, never dropped.
   * @param {boolean} up @param {boolean} mirror @param {(copper: boolean) => void} [done] told the side now up
   */
  function show(up, mirror, done) {
    if (flipping) return void (queued = [up, mirror, done]);
    const before = turned();
    const land = () => {
      flipping = false;
      copper = up;
      mirrored = mirror;
      if (drawn) draw(...drawn);
      done?.(copper);
      const next = queued;
      queued = null;
      if (next) show(...next);
    };
    const still = window.matchMedia?.("(prefers-reduced-motion: reduce)").matches;
    if (still || !drawn || before === mirror) return land();
    const to = mirror;
    // the drawing may be replaced on the way (edge on, or a fresh check): find it each frame
    const turn = (/** @type {number} */ scale) => svg.querySelector("g.board")?.setAttribute("transform", `translate(${middle() * (1 - scale)} 0) scale(${scale} 1)`);
    flipping = true;
    const start = performance.now();
    let swapped = false;
    const step = (/** @type {number} */ now) => {
      const t = Math.min(1, (now - start) / FLIP_MS);
      const scale = Math.cos(Math.PI * t) * (to ? 1 : -1); // 1 → −1 turning over, −1 → 1 back
      if (!swapped && t >= 0.5) { // edge on: the other side's drawing
        swapped = true;
        copper = up;
        mirrored = mirror;
        if (drawn) draw(...drawn);
      }
      turn(scale);
      if (t < 1) requestAnimationFrame(step);
      else land();
    };
    requestAnimationFrame(step);
  }

  /** Draw what the view is about to do, faint (null: nothing). @param {Ghost | null} what */
  function ghost(what) {
    ghosted = what;
    const layer = svg.querySelector(".ghost");
    if (!layer) return;
    layer.replaceChildren();
    const moving = what?.moving?.map((p) => p.join(",")) ?? [];
    for (const g of svg.querySelectorAll(".board-link")) g.classList.toggle("moving", moving.includes(g.getAttribute("data-a") ?? "") && moving.includes(g.getAttribute("data-b") ?? ""));
    for (const hole of what?.marks ?? []) el("circle", { cx: holeXY(hole)[0], cy: holeXY(hole)[1], r: STEP * 0.3, class: "mark" }, layer);
    if (what?.part) {
      const { fp, legs, standing, body } = what.part;
      for (const s of partShapes(fp, inOrder(fp, legs), standing, body ?? null)) {
        if (s.kind === "lead") el("line", { x1: s.x1, y1: s.y1, x2: s.x2, y2: s.y2, class: "lead" }, layer);
        else drawShape(s, layer);
      }
      for (const [, hole] of legs) el("circle", { cx: holeXY(hole)[0], cy: holeXY(hole)[1], r: STEP * 0.2, class: "leg" }, layer);
    }
    if (what?.link) {
      const [[x1, y1], [x2, y2]] = what.link.map(holeXY);
      el("line", { x1, y1, x2, y2, class: "link" }, layer);
    }
    if (what?.hole) {
      const [x, y] = holeXY(what.hole);
      el("circle", { cx: x, cy: y, r: STEP * 0.36, class: "aim" }, layer);
    }
    if (what?.item) drawItem(what.item.item, what.item.at, layer, false, "off-item");
    if (what?.wire) el("line", { ...what.wire, class: "wire" }, layer);
    if (what?.route) el("path", { d: routePath(what.route), class: "wire" }, layer);
  }

  /**
   * Light the board parts `refs` and the off-board parts `items` (the selection).
   * @param {string[]} refs @param {string[]} [items]
   */
  function light(refs, items = []) {
    lit = refs;
    litItems = items;
    for (const node of svg.querySelectorAll(".board-part.selected, .board-label.selected, .off-items .off-item.selected")) node.classList.remove("selected");
    for (const ref of items) svg.querySelector(`.off-items .off-item[data-item="${CSS.escape(ref)}"]`)?.classList.add("selected");
    for (const ref of refs) {
      svg.querySelector(`.board-part[data-ref="${CSS.escape(ref)}"]`)?.classList.add("selected");
      svg.querySelector(`.board-label[data-ref="${CSS.escape(ref)}"]`)?.classList.add("selected");
    }
  }

  svg.addEventListener("wheel", (e) => {
    e.preventDefault();
    const [x, y] = toBoard(e.clientX, e.clientY);
    vb = zoomAt(vb, x, y, Math.exp(-e.deltaY * 0.001));
    apply();
  }, { passive: false });

  /**
   * The element under a point in the window: `target` (an event's), else the topmost at the
   * point; the ghost aside, and a wire's hover line looked through, so a press reaches what's
   * under it (a hole, a part, a ruler's mark) as before the line was there.
   * @param {number} clientX @param {number} clientY @param {Element | null} [target] @returns {Element}
   */
  const elementAt = (clientX, clientY, target = null) => {
    if (target && !target.classList.contains("wire-hit")) return target;
    return document.elementsFromPoint(clientX, clientY).find((n) => svg.contains(n) && !n.closest(".ghost") && !n.classList.contains("wire-hit")) ?? svg;
  };

  /**
   * What's under a point in the window (`elementAt`).
   * @param {number} clientX @param {number} clientY @param {Element | null} [target] @returns {Spot}
   */
  const spotAt = (clientX, clientY, target = null) => {
    const at = elementAt(clientX, clientY, target);
    const link = at.closest(".board-link");
    const ends = link ? ["data-a", "data-b"].map((k) => /** @type {Hole} */ (String(link.getAttribute(k)).split(",").map(Number))) : null;
    const wire = at.closest(".off-wire");
    const end = at.closest("[data-end]")?.getAttribute("data-end");
    const suggested = at.closest(".suggested");
    const holes = suggested ? String(suggested.getAttribute("data-holes")).split(";").map((h) => /** @type {Hole} */ (h.split(",").map(Number))) : [];
    return {
      ref: at.closest(".board-part")?.getAttribute("data-ref") ?? null,
      hole: holeAt(clientX, clientY),
      link: /** @type {[Hole, Hole] | null} */ (ends),
      item: at.closest(".off-items .off-item")?.getAttribute("data-item") ?? null,
      lug: at.closest(".off-items .lug")?.getAttribute("data-lug") ?? null,
      wire: wire && end ? { index: Number(wire.getAttribute("data-wire")), end: end === "lug" || end === "run" ? end : "far", run: Number(at.closest("[data-run]")?.getAttribute("data-run") ?? -1) } : null,
      suggest: suggested ? { kind: suggested.getAttribute("data-suggest") === "link" ? "link" : "cut", holes } : null,
      mark: at.closest(".board-marks .problem-mark")?.getAttribute("data-mark") ?? null,
      point: /** @type {[number, number]} */ (toBoard(clientX, clientY)),
    };
  };
  /** What's under a pointer event. @param {MouseEvent} e */
  const spotOf = (e) => spotAt(e.clientX, e.clientY, /** @type {Element} */ (e.target));

  svg.addEventListener("pointerdown", (e) => {
    if (e.button !== 0) return;
    const start = { x: e.clientX, y: e.clientY, vb };
    let moved = false;
    const ruler = elementAt(e.clientX, e.clientY, /** @type {Element} */ (e.target)).closest(".ruler");
    const spot = spotOf(e);
    const taken = !ruler && app.onPress(spot);
    pressing = true;
    const onMove = (/** @type {PointerEvent} */ ev) => {
      const dx = ev.clientX - start.x;
      const dy = ev.clientY - start.y;
      if (!moved && Math.hypot(dx, dy) < CLICK_PX) return;
      moved = true;
      if (taken) return app.onDrag(holeAt(ev.clientX, ev.clientY), /** @type {[number, number]} */ (toBoard(ev.clientX, ev.clientY)));
      svg.classList.add("panning");
      vb = panBy(start.vb, dx, dy, size().width);
      apply();
    };
    const onUp = (/** @type {PointerEvent} */ ev) => {
      window.removeEventListener("pointermove", onMove);
      svg.classList.remove("panning");
      pressing = false;
      if (taken) return app.onRelease(holeAt(ev.clientX, ev.clientY), moved, spotAt(ev.clientX, ev.clientY));
      if (moved) return;
      if (ruler) return app.onLine(/** @type {"column" | "strip"} */ (ruler.getAttribute("data-axis")), Number(ruler.getAttribute("data-line")), e.clientX, e.clientY);
      app.onClick(spot);
    };
    window.addEventListener("pointermove", onMove);
    window.addEventListener("pointerup", onUp, { once: true });
  });

  svg.addEventListener("pointermove", (e) => {
    if (!pressing) app.onHover(holeAt(e.clientX, e.clientY), /** @type {[number, number]} */ (toBoard(e.clientX, e.clientY))); // a drag from the tray too
  });
  svg.addEventListener("pointerleave", () => app.onHover(null));
  // a part's leg names show while the pointer is on it: they're drawn in a layer of their own, over
  // the labels and the parts beside it, so CSS's :hover on the part can't reach them (D-519)
  svg.addEventListener("pointerover", (e) => {
    const part = /** @type {Element} */ (e.target).closest?.(".board-part");
    const ref = part?.getAttribute("data-ref") ?? null;
    for (const g of svg.querySelectorAll(".part-leg-names.shown")) if (g.getAttribute("data-ref") !== ref) g.classList.remove("shown");
    if (ref) svg.querySelector(`.part-leg-names[data-ref="${CSS.escape(ref)}"]`)?.classList.add("shown");
  });
  svg.addEventListener("pointerleave", () => { for (const g of svg.querySelectorAll(".part-leg-names.shown")) g.classList.remove("shown"); });
  svg.addEventListener("contextmenu", (e) => {
    if (app.onMenu(spotOf(e), e.clientX, e.clientY)) e.preventDefault();
  });

  return {
    draw,
    show,
    /** Whether the copper side is up (D-378, D-390). */
    copper: () => copper,
    /** Put the copper side up or not, mirrored or not, at once, no animation (the package's drawing, D-386). @param {boolean} up @param {boolean} [mirror] */
    side(up, mirror = false) {
      copper = up;
      mirrored = mirror;
      if (drawn) draw(...drawn);
    },
    light,
    lightNets,
    lightWires,
    fit,
    ghost,
    holeAt,
    /** The view now, in board units. */
    view: () => vb,
    /** Show this view (another board's, Compare's lock), without telling `onView`. @param {import("../schematic/viewport.js").ViewBox} to */
    setView(to) {
      vb = to;
      apply(false);
    },
    /** Every hole moved by (dx, dy) (the board grew or shrank at its top or left): the view follows, so the drawing stays still. @param {Hole} by */
    shift([dx, dy]) {
      vb = { ...vb, x: vb.x + dx * STEP, y: vb.y + dy * STEP };
      apply();
    },
    /**
     * Bring a part into view (centred if it was off screen or near an edge) and ring it for
     * a moment (Find part): a board part by its ref, an off-board part by any of its refs.
     * False when it isn't drawn (still in the tray).
     * @param {string} ref
     * @returns {boolean}
     */
    reveal(ref) {
      const box = ring(ref);
      if (!box) return false;
      const cx = box.x + box.width / 2;
      vb = revealPoint(vb, turned() ? 2 * middle() - cx : cx, box.y + box.height / 2);
      apply();
      const these = { ref, until: performance.now() + FOUND_MS };
      ringed = these;
      setTimeout(() => {
        if (ringed !== these) return; // another part found since: its own ring
        ringed = null;
        svg.querySelector(".found-ring")?.remove();
      }, FOUND_MS);
      return true;
    },
    /** @param {number} factor */
    zoomBy(factor) {
      vb = zoomAt(vb, vb.x + vb.w / 2, vb.y + vb.h / 2, factor);
      apply();
    },
    /**
     * Run `change` (a side pane hidden or shown) with the drawing kept where it is on
     * screen (`holdView`, D-408), not re-centred as a window resize keeps it.
     * @param {() => void} change
     */
    keepPlace(change) {
      const from = svg.getBoundingClientRect();
      change();
      const to = svg.getBoundingClientRect();
      if (!shown || !from.width || !to.width) return;
      vb = holdView(vb, from, to);
      apply();
    },
  };
}
