/**
 * A circuit's boards (v52, D-477): up to three layouts, each `{name, layout}` in
 * `circuit.boards`, and `circuit.build`, the name of the one to build. Nothing else digs in
 * `boards`: the build package and export read `productionBoard`, the Board view the board
 * showing (`boardNamed` with the name the root keeps), and edits go through `withLayout`.
 * No DOM here.
 */

/**
 * @typedef {{name: string, layout: any}} Board
 * @typedef {{boards?: Board[], build?: string | null}} WithBoards
 */

/** The name a circuit's first board takes. */
export const FIRST_BOARD = "A";

/**
 * The board to build: its layout (the plain form `layout_data` writes); null with none.
 * @param {WithBoards | null | undefined} circuit
 * @returns {any}
 */
export function productionBoard(circuit) {
  return circuit?.boards?.find((b) => b.name === circuit.build)?.layout ?? null;
}

/**
 * The board of that name (the one showing); null, or a name the circuit hasn't: the
 * production board. As the server's `Circuit.board`.
 * @param {WithBoards | null | undefined} circuit @param {string | null | undefined} name
 * @returns {any}
 */
export function boardNamed(circuit, name) {
  return circuit?.boards?.find((b) => b.name === name)?.layout ?? productionBoard(circuit);
}

/**
 * The name of the board showing: `name` when the circuit has it, else the production
 * board's, else the name a first board takes (an edit on an empty Board view makes it).
 * @param {WithBoards | null | undefined} circuit @param {string | null | undefined} name
 * @returns {string}
 */
export function shownName(circuit, name) {
  const names = (circuit?.boards ?? []).map((b) => b.name);
  if (name && names.includes(name)) return name;
  return circuit?.build && names.includes(circuit.build) ? circuit.build : FIRST_BOARD;
}

/**
 * `circuit` with board `name`'s layout replaced: added when it has none of that name (the
 * first board becomes the one to build); null takes the board away (the build moving to
 * the first left, none with none left). The same object when nothing changes.
 * @template {WithBoards} C
 * @param {C} circuit @param {string} name @param {any} layout
 * @returns {C}
 */
export function withLayout(circuit, name, layout) {
  const boards = circuit.boards ?? [];
  const at = boards.findIndex((b) => b.name === name);
  if ((at < 0 ? null : boards[at].layout) === (layout ?? null)) return circuit;
  const { boards: _b, build: _w, ...rest } = circuit;
  /** @type {Board[]} */
  const now = layout === null || layout === undefined ? boards.filter((b) => b.name !== name)
    : at < 0 ? [...boards, { name, layout }] : boards.map((b, i) => (i === at ? { name, layout } : b));
  if (!now.length) return /** @type {C} */ (rest);
  const build = now.some((b) => b.name === circuit.build) ? circuit.build : now[0].name;
  return /** @type {C} */ ({ ...rest, boards: now, build });
}

/**
 * `circuit` with the boards and the mark of `from`, the rest as it is: how a schematic
 * undo step keeps the boards as they are now (D-370). The same object when they're the same.
 * @template {WithBoards} C
 * @param {C} circuit @param {WithBoards} from
 * @returns {C}
 */
export function withBoardsOf(circuit, from) {
  if ((circuit.boards ?? null) === (from.boards ?? null) && (circuit.build ?? null) === (from.build ?? null)) return circuit;
  const { boards: _b, build: _w, ...rest } = circuit;
  return /** @type {C} */ (from.boards?.length ? { ...rest, boards: from.boards, build: from.build } : rest);
}

/**
 * The layout of board `name` exactly (no fall back to the production board): null when
 * the circuit has no board of that name. For an undo step putting one board back.
 * @param {WithBoards | null | undefined} circuit @param {string} name
 * @returns {any}
 */
export function layoutOf(circuit, name) {
  return circuit?.boards?.find((b) => b.name === name)?.layout ?? null;
}

/**
 * `circuit` with `change` made to every board's layout (a part renamed reaches each);
 * the same object when no layout changes.
 * @template {WithBoards} C
 * @param {C} circuit @param {(layout: any) => any} change
 * @returns {C}
 */
export function mapLayouts(circuit, change) {
  const boards = circuit.boards ?? [];
  const now = boards.map((b) => {
    const layout = change(b.layout);
    return layout === b.layout ? b : { ...b, layout };
  });
  return now.every((b, i) => b === boards[i]) ? circuit : { ...circuit, boards: now };
}
