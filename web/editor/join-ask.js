// Ask before a rename joins nets by name (D-514): a label or IN's/OUT's net renamed to a
// name another net already has makes the two one net, wiring their parts together.

import { ask } from "./form.js";

/** @typedef {Array<{net: string, joined: Array<{net: string, refs: string[]}>}>} Joins */
/** @typedef {{title: string, name: string}} Renaming the question ("Rename the label in to out?") and the name taken */

/** At most `most` refs, then "and N more". @param {string[]} refs @param {number} [most] */
export function someRefs(refs, most = 5) {
  return refs.length > most ? `${refs.slice(0, most).join(", ")} and ${refs.length - most} more` : refs.join(", ");
}

/** "a, b and c". @param {string[]} xs */
const listed = (xs) => (xs.length > 1 ? `${xs.slice(0, -1).join(", ")} and ${xs.at(-1)}` : xs[0] ?? "");

/** "C1 and IN", or past five "C1, C2, C3, C4, C5 and 2 more". @param {string[]} refs */
const parts = (refs) => (refs.length > 5 ? someRefs(refs) : listed(refs));

/**
 * The question's words (the user: say what's being renamed): which net already has the
 * name, with its parts, then what joining wires to them.
 * @param {Joins} joins from `joinedNets` @param {Renaming} renaming
 * @returns {string[]}
 */
export function joinWords(joins, renaming) {
  const nets = joins.flatMap((j) => j.joined);
  const owner = nets.filter((o) => o.net === renaming.name).flatMap((o) => o.refs);
  const others = nets.filter((o) => o.net !== renaming.name).flatMap((o) => o.refs);
  if (!owner.length || !others.length) return [`That joins ${listed(nets.map((o) => `${o.net} (${parts(o.refs)})`))} into one net: their parts get wired together.`];
  return [
    `${renaming.name} is already the name of another net (${parts(owner)}).`,
    `Renaming joins them into one net: ${parts(others)} get${others.length > 1 ? "" : "s"} wired to ${parts(owner)}.`,
  ];
}

/**
 * Whether to go ahead with a rename that joins `joins`. Escape or Cancel says no.
 * @param {Joins} joins @param {Renaming} renaming
 * @returns {Promise<boolean>}
 */
export async function joinAgreed(joins, renaming) {
  const lines = joinWords(joins, renaming);
  const buttons = [{ label: "Cancel", value: "cancel" }, { label: "Rename and join", value: "join", kind: /** @type {const} */ ("primary") }];
  const body = () => lines.map((line) => /** @type {Node} */ (Object.assign(document.createElement("p"), { className: "ask-text", textContent: line })));
  return (await ask({ title: renaming.title, cancel: "cancel", id: "join-ask", buttons, body })) === "join";
}
