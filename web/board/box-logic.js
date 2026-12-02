/**
 * Box view's words and geometry, no DOM (D-440): how a kept board sits on each standard
 * box's floor, from `GET /api/enclosures` (the server works out the fit, `enclosures.fit`).
 */

/**
 * @typedef {{fits: boolean, turned: boolean, along: number, across: number}} BoxFit
 * @typedef {{name: string, outside: number[], inside: number[], text: string, inside_text: string,
 *   source: string, fit?: BoxFit}} Box one box: `inside` is the floor's length and width and the
 *   body's depth, mm
 */

const mm = (/** @type {number} */ x) => `${Math.round(x)} mm`;

/**
 * What a box's card says about the board on its floor: "Fits: 52 mm spare along, 20 across",
 * "Fits turned: …", or "Too small: the board is 6.9 mm too wide" (too long, or both).
 * @param {BoxFit} fit @returns {{ok: boolean, text: string}}
 */
export function fitWords(fit) {
  if (fit.fits) {
    return { ok: true, text: `Fits${fit.turned ? " turned" : ""}: ${mm(fit.along)} spare along, ${Math.round(fit.across)} across` };
  }
  const short = (/** @type {number} */ x) => `${(-x).toFixed(1)} mm`;
  const along = fit.along < 0, across = fit.across < 0;
  const text = along && across ? `the board is ${short(fit.along)} too long and ${short(fit.across)} too wide`
    : along ? `the board is ${short(fit.along)} too long` : `the board is ${short(fit.across)} too wide`;
  return { ok: false, text: `Too small: ${text}` };
}

/**
 * A box's floor and the board centred on it, in mm (the drawing scales it): the floor at
 * the origin, the board as it sits (turned when that fits better), its strips running along
 * its own length.
 * @param {Box} box @param {[number, number] | null} board the board's length and width, mm
 * @returns {{floor: {w: number, h: number}, board: {x: number, y: number, w: number, h: number, turned: boolean} | null}}
 */
export function boxDrawing(box, board) {
  const [w, h] = box.inside;
  if (!board) return { floor: { w, h }, board: null };
  const turned = Boolean(box.fit?.turned);
  const [bw, bh] = turned ? [board[1], board[0]] : board;
  return { floor: { w, h }, board: { x: (w - bw) / 2, y: (h - bh) / 2, w: bw, h: bh, turned } };
}
