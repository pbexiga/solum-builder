// Lists of saved files (circuits and blocks), pure: no DOM (D-076).

/**
 * Saved files as the Open and Blocks dialogs list them: by name (A–Z or Z–A, ignoring
 * case, numbers in order), each name's versions newest major first. With `currentOnly`,
 * only each one's current version (its newest major).
 * @template {{name: string, version?: string, current?: boolean}} E
 * @param {E[]} entries @param {"az" | "za"} order @param {boolean} currentOnly
 * @returns {E[]}
 */
export function listFiles(entries, order, currentOnly) {
  const sign = order === "za" ? -1 : 1;
  const major = (/** @type {E} */ e) => Number(/^v(\d+)/.exec(e.version ?? "")?.[1] ?? 0);
  return entries
    .filter((e) => !currentOnly || e.current !== false)
    .sort((a, b) => sign * a.name.localeCompare(b.name, undefined, { sensitivity: "base", numeric: true }) || major(b) - major(a));
}

/**
 * @typedef {{tag: string, title: string}} Section one kind in `library/sections.json`
 */

/**
 * Entries in sections by kind (D-461): each under the first of its own tags that is a
 * section's tag (case ignored), else its main type when `types` are given (starters,
 * D-530), *Other* when neither is; the types' sections first, then `sections`, each in
 * its list's order, Other last, empty ones left out. Rows keep the order they came in.
 * @template {{tags?: string[], type?: string[]}} E
 * @param {E[]} entries @param {Section[]} sections @param {Section[]} [types]
 * @returns {Array<{tag: string | null, title: string, rows: E[]}>}
 */
export function kindSections(entries, sections, types = []) {
  const known = new Set(sections.map((s) => s.tag));
  const kinds = types.filter((t) => t.tag !== "other"); // its section is the last one
  /** @type {Array<{tag: string | null, title: string, rows: E[]}>} */
  const out = [...[...kinds, ...sections].map((s) => ({ tag: s.tag, title: s.title })), { tag: null, title: "Other" }].map((s) => ({ ...s, rows: [] }));
  for (const e of entries) {
    const tag = (e.tags ?? []).map((t) => t.trim().toLowerCase()).find((t) => known.has(t)) ?? kinds.find((t) => t.tag === e.type?.[0])?.tag ?? null;
    out.find((s) => s.tag === tag)?.rows.push(e);
  }
  return out.filter((s) => s.rows.length);
}

/** How many circuits the Open dialog's Recent section lists. */
export const RECENT_MAX = 3;

/**
 * The Open dialog's list in sections, as the Blocks dialog has them: Recent (the
 * `RECENT_MAX` last saved, newest first; `saved` is the file's time as ISO 8601) and
 * All circuits (`listFiles`). While `searching`, one section with no title: only the
 * matches. Files that can't be opened are never Recent.
 * @template {{name: string, version?: string, current?: boolean, saved?: string, problem?: string | null}} E
 * @param {E[]} entries @param {"az" | "za"} order @param {boolean} currentOnly @param {boolean} searching
 * @returns {Array<{key: "recent" | "all", title: string, rows: E[]}>}
 */
export function openSections(entries, order, currentOnly, searching) {
  const all = listFiles([...entries], order, currentOnly);
  if (searching) return [{ key: "all", title: "", rows: all }];
  const recent = listFiles([...entries], "az", currentOnly)
    .filter((e) => !e.problem && e.saved)
    .sort((a, b) => (a.saved === b.saved ? 0 : /** @type {string} */ (a.saved) < /** @type {string} */ (b.saved) ? 1 : -1))
    .slice(0, RECENT_MAX);
  return [...(recent.length ? [{ key: /** @type {const} */ ("recent"), title: "Recent", rows: recent }] : []), { key: "all", title: "All circuits", rows: all }];
}

/** The search that finds files tagged `tag`, whole (D-462): `tag:fuzz`, quoted when the
 * tag has a space (`tag:"high voltage"`), as the server's `matches` reads it.
 * @param {string} tag @returns {string} */
export const tagQuery = (tag) => (/\s/.test(tag.trim()) ? `tag:"${tag.trim()}"` : `tag:${tag.trim()}`);

/** What a type is called in the lists (`Filter / wah`); one this copy doesn't know, as it is.
 * @param {string} type @param {Section[]} types @returns {string} */
export const typeTitle = (type, types) => types.find((t) => t.tag === type)?.title ?? type;

/** A circuit's `type` from Properties' two lists (D-530): the main type, then the second
 * unless it says the same; none without a main one.
 * @param {string} main @param {string} second @returns {string[]} */
export const typesPicked = (main, second) => (main ? [main, ...(second && second !== main ? [second] : [])] : []);

/** `v1.12` from a circuit's version (v1.0 when the file has none yet). @param {any} c */
export const versionTag = (c) => `v${c.version?.major ?? 1}.${c.version?.minor ?? 0}`;

/** `{major, minor}` from a tag like `v1.12`. @param {string} tag */
export const parseTag = (tag) => {
  const m = /^v(\d+)\.(\d+)$/.exec(tag);
  return m ? { major: Number(m[1]), minor: Number(m[2]) } : undefined;
};

/**
 * A file picked in File → Import…, read as one of Solum Builder's own (D-315): a circuit
 * or block as the app saves it, never a SPICE netlist. The server checks the rest.
 * @param {string} text the file's text @param {string} filename
 * @returns {{circuit: any, name: string, block: boolean} | {error: string}} `name`: the
 *   file's own, to save it under; `block`: it's a block, for My blocks
 */
export function importedFile(text, filename) {
  const not = `${filename} isn't a Solum Builder file. Import takes the .json files Solum Builder saves (a circuit or a block), not a SPICE netlist or another program's schematic.`;
  let data;
  try {
    data = JSON.parse(text);
  } catch {
    return { error: not };
  }
  if (!data || typeof data !== "object" || !Number.isInteger(data.schema) || !Array.isArray(data.parts)) return { error: not };
  return { circuit: data, name: typeof data.name === "string" ? data.name : "", block: data.template === true };
}
