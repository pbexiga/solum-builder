/**
 * A circuit's boards (v52, D-477): up to three layouts, each `{name, layout}` in
 * `circuit.boards` (layout null: a board not started, an empty tab, D-478), and
 * `circuit.build`, the name of the one to build. Nothing else digs in `boards`: the build
 * package and export read `productionBoard`, the Board view the board showing
 * (`boardNamed` with the name the root keeps), edits go through `withLayout`, and the tabs'
 * own steps (add, rename, close, the mark) through `withBoardAdded`, `withBoardRenamed`,
 * `withBoardClosed`, `withBuild`, undone with `withTabsOf`. A circuit with no boards shows
 * one empty board, A. No DOM here.
 */

/**
 * @typedef {{name: string, layout: any}} Board
 * @typedef {{boards?: Board[], build?: string | null}} WithBoards
 */

/** The name a circuit's first board takes. */
export const FIRST_BOARD = "A";
/** Boards per circuit, as the server's `BOARDS_MAX` (D-477). */
export const MAX_BOARDS = 3;
/** A board's name's longest, as the server's `BOARD_NAME_MAX`. */
export const NAME_MAX = 60;

/**
 * The board to build: its layout (the plain form `layout_data` writes); null with none.
 * @param {WithBoards | null | undefined} circuit
 * @returns {any}
 */
export function productionBoard(circuit) {
  return circuit?.boards?.find((b) => b.name === circuit.build)?.layout ?? null;
}

/**
 * Every board but the one to build, in the tabs' order (*Include the other boards*, D-480).
 * @param {WithBoards | null | undefined} circuit @returns {Board[]}
 */
export function otherBoards(circuit) {
  return (circuit?.boards ?? []).filter((b) => b.name !== circuit?.build);
}

/**
 * The board of that name (the one showing); null, or a name the circuit hasn't: the
 * production board. As the server's `Circuit.board`.
 * @param {WithBoards | null | undefined} circuit @param {string | null | undefined} name
 * @returns {any}
 */
export function boardNamed(circuit, name) {
  const found = circuit?.boards?.find((b) => b.name === name);
  return found ? found.layout ?? null : productionBoard(circuit);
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
 * first board becomes the one to build); null empties it, keeping its tab (D-478), but
 * takes an only board A away (no boards and one empty board A are the same). The same
 * object when nothing changes.
 * @template {WithBoards} C
 * @param {C} circuit @param {string} name @param {any} layout
 * @returns {C}
 */
export function withLayout(circuit, name, layout) {
  const boards = circuit.boards ?? [];
  const at = boards.findIndex((b) => b.name === name);
  if ((at < 0 ? null : boards[at].layout) === (layout ?? null)) return circuit;
  const { boards: _b, build: _w, ...rest } = circuit;
  const gone = (layout ?? null) === null && boards.length <= 1 && name === FIRST_BOARD;
  /** @type {Board[]} */
  const now = gone ? [] : at < 0 ? [...boards, { name, layout: layout ?? null }]
    : boards.map((b, i) => (i === at ? { name, layout: layout ?? null } : b));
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
    const layout = b.layout ? change(b.layout) : b.layout;
    return layout === b.layout ? b : { ...b, layout };
  });
  return now.every((b, i) => b === boards[i]) ? circuit : { ...circuit, boards: now };
}

/**
 * The names of the boards, as the tabs show them: A alone for a circuit with none (its
 * empty board).
 * @param {WithBoards | null | undefined} circuit @returns {string[]}
 */
export function boardNames(circuit) {
  const names = (circuit?.boards ?? []).map((b) => b.name);
  return names.length ? names : [FIRST_BOARD];
}

/**
 * The name a new board takes: the first letter from A not taken.
 * @param {WithBoards | null | undefined} circuit @returns {string}
 */
export function nextName(circuit) {
  const taken = new Set(boardNames(circuit));
  for (let c = 65; c < 91; c++) if (!taken.has(String.fromCharCode(c))) return String.fromCharCode(c);
  return `Board ${taken.size + 1}`;
}

/**
 * `circuit` with a board added at the end, named `name`, with `layout` (null: empty); a
 * circuit with none gets its empty board A first. Unchanged at `MAX_BOARDS`.
 * @template {WithBoards} C
 * @param {C} circuit @param {string} name @param {any} layout
 * @returns {C}
 */
export function withBoardAdded(circuit, name, layout) {
  const boards = circuit.boards?.length ? circuit.boards : [{ name: FIRST_BOARD, layout: null }];
  if (boards.length >= MAX_BOARDS || boards.some((b) => b.name === name)) return circuit;
  return { ...circuit, boards: [...boards, { name, layout: layout ?? null }], build: circuit.build ?? boards[0].name };
}

/**
 * Why `to` can't be board `from`'s new name, or "" when it can: none, too long, or another
 * board's.
 * @param {WithBoards | null | undefined} circuit @param {string} from @param {string} to
 * @returns {string}
 */
export function nameRefused(circuit, from, to) {
  if (!to.trim()) return "A board needs a name.";
  if (to.trim().length > NAME_MAX) return `A board's name is at most ${NAME_MAX} characters.`;
  if (to.trim() !== from && boardNames(circuit).includes(to.trim())) return `There's a board called ${to.trim()} already.`;
  return "";
}

/**
 * `circuit` with board `from` named `to` (trimmed), the mark going with it; a circuit with
 * none gets its board A so named. Unchanged when the name is refused (`nameRefused`).
 * @template {WithBoards} C
 * @param {C} circuit @param {string} from @param {string} to
 * @returns {C}
 */
export function withBoardRenamed(circuit, from, to) {
  const name = to.trim();
  if (name === from || nameRefused(circuit, from, to)) return circuit;
  const boards = circuit.boards?.length ? circuit.boards : [{ name: FIRST_BOARD, layout: null }];
  if (!boards.some((b) => b.name === from)) return circuit;
  const build = circuit.build ?? boards[0].name;
  return { ...circuit, boards: boards.map((b) => (b.name === from ? { ...b, name } : b)), build: build === from ? name : build };
}

/**
 * `circuit` without board `name`; when it was the one to build, `takeover` is (else the
 * first left). The last board stays (a circuit always shows one).
 * @template {WithBoards} C
 * @param {C} circuit @param {string} name @param {string} [takeover]
 * @returns {C}
 */
export function withBoardClosed(circuit, name, takeover) {
  const boards = circuit.boards ?? [];
  if (boards.length < 2 || !boards.some((b) => b.name === name)) return circuit;
  const now = boards.filter((b) => b.name !== name);
  const build = circuit.build !== name ? circuit.build : now.some((b) => b.name === takeover) ? takeover : now[0].name;
  return { ...circuit, boards: now, build };
}

/**
 * `circuit` with board `name` the one to build (unchanged when it has none so named).
 * @template {WithBoards} C
 * @param {C} circuit @param {string} name
 * @returns {C}
 */
export function withBuild(circuit, name) {
  if (circuit.build === name || !circuit.boards?.some((b) => b.name === name)) return circuit;
  return { ...circuit, build: name };
}

/**
 * Undoing or redoing a tab's step (D-478): `circuit` with the boards, their names and
 * order and the mark of `from`, each board that's in both keeping its layout in `circuit`
 * (its latest), a board only in `from` (closed since, or named otherwise) coming back as
 * it was there.
 * @template {WithBoards} C
 * @param {C} circuit @param {WithBoards} from
 * @returns {C}
 */
export function withTabsOf(circuit, from) {
  const now = new Map((circuit.boards ?? []).map((b) => [b.name, b]));
  const boards = (from.boards ?? []).map((b) => now.get(b.name) ?? b);
  const { boards: _b, build: _w, ...rest } = circuit;
  return /** @type {C} */ (boards.length ? { ...rest, boards, build: from.build } : rest);
}

/**
 * The board named otherwise between two circuits: `[old, new]` when exactly one name went
 * and one came (a rename, or its undo), else null.
 * @param {WithBoards} before @param {WithBoards} after
 * @returns {[string, string] | null}
 */
export function renamedIn(before, after) {
  const was = boardNames(before);
  const now = boardNames(after);
  const went = was.filter((n) => !now.includes(n));
  const came = now.filter((n) => !was.includes(n));
  return went.length === 1 && came.length === 1 && was.length === now.length ? [went[0], came[0]] : null;
}
