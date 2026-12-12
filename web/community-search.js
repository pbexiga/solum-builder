/**
 * The search of the downloaded KiCad-Spice-Library (D-498): a Find box, a kind filter and
 * the list, a part's versions grouped under it, ranked by the server (its maker's folder
 * first, as the collection's own search window does), the first *suggested*, a part we
 * have marked. One module for every way in: Add a model's section (and, in K3, the parts
 * list). A pick is handed to the caller; this module never imports.
 */

import { getJson } from "./api.js";
import { h } from "./panels.js";

/** @typedef {{name: string, spice_type: string, kind: string, nodes: number, file: string, folder: string, suggested: boolean, copies: number, added: string | null}} CommunityCard
 *   `added`: the model it was added as already, its copies' too (D-507) */
/** @typedef {{part: string, ours: string | null, yours: string[], cards: CommunityCard[]}} CommunityPart
 *   `yours`: the models of the part you've added, however (D-507) */

/**
 * The line under a search for the cards it hides (D-500).
 * @param {number} n how many unrecognised cards also matched
 * @param {string} query what was typed, when nothing else matched ("" when something did)
 * @returns {string}
 */
export function hiddenText(n, query = "") {
  if (!n) return "";
  const cards = `${n.toLocaleString("en-GB")} ${n === 1 ? "card" : "cards"}`;
  const which = "(triacs, logic, regulators, 555s and the like): choose Unrecognised to see";
  if (query) return `${cards} ${n === 1 ? "is" : "are"} called something like “${query}”, but we can't tell what kind of part ${n === 1 ? "it is" : "they are"} ${which} ${n === 1 ? "it" : "them"}.`;
  return ` Also ${cards} we can't tell the kind of ${which} ${n === 1 ? "it" : "them"}.`;
}

/** The kind filter: the server's kind (`kind_of`), and in words. */
export const KINDS = [
  ["", "Any kind"],
  ["diode", "Diodes and LEDs"],
  ["bjt", "Transistors (BJT)"],
  ["jfet", "JFETs"],
  ["mosfet", "MOSFETs"],
  ["opamp", "Op-amps"],
  ["triode", "Triodes"],
  ["ota", "OTAs"],
  ["inverter", "CMOS inverters"],
  ["other", "Unrecognised"],
];

const CARD_KINDS = /** @type {Record<string, string>} */ ({ D: "diode", NPN: "NPN", PNP: "PNP", NJF: "N-JFET", PJF: "P-JFET", VDMOS: "MOSFET", NMOS: "MOSFET", PMOS: "MOSFET" });
const SUBCKT_KINDS = /** @type {Record<string, string>} */ ({ opamp: "op-amp", mosfet: "MOSFET", triode: "triode", bjt: "transistor", ota: "OTA", inverter: "CMOS inverter" });

/**
 * What a card is, in a few words: `NPN`, `diode`, `op-amp .subckt`, `.subckt, 3 nodes`.
 * @param {CommunityCard} c @returns {string}
 */
export function kindText(c) {
  if (c.spice_type !== "SUBCKT") return CARD_KINDS[c.spice_type] ?? c.spice_type;
  return SUBCKT_KINDS[c.kind] ? `${SUBCKT_KINDS[c.kind]} .subckt` : `.subckt, ${c.nodes} nodes`;
}

/**
 * The search's address.
 * @param {string} query @param {string} kind @returns {string}
 */
export function searchUrl(query, kind) {
  return `api/models/community/search?${new URLSearchParams({ q: query.trim(), kind })}`;
}

/**
 * The search (DOM): `onPick` gets the card picked and its part (Add a model shows its
 * page in place of the search, K2c).
 * @param {(card: CommunityCard, part: CommunityPart) => void} onPick
 * @param {string} [query] what Find starts with
 */
export function communitySearch(onPick, query = "") {
  const find = /** @type {HTMLInputElement} */ (h("input", { id: "community-find", type: "search", autocomplete: "off", spellcheck: "false", placeholder: "e.g. 2N3904, TL072, BS170", value: query }));
  const kind = /** @type {HTMLSelectElement} */ (h("select", { id: "community-kind", "aria-label": "Kind" }));
  kind.replaceChildren(...KINDS.map(([value, text]) => new Option(text, value)));
  const said = h("p", { class: "hint-text", id: "community-said" }, []);
  const list = h("div", { class: "community-list", id: "community-list", role: "list" });
  let asked = 0; // the newest search: an older answer arriving late is dropped
  let timer = 0;
  /** @param {CommunityPart} part @param {CommunityCard} c */
  const row = (part, c) => {
    const b = h("button", { type: "button", class: "community-card", role: "listitem", "data-card": c.name, "data-file": c.file }, [
      h("span", { class: "community-name" }, [c.name]),
      h("span", { class: "community-kind" }, [kindText(c)]),
      h("span", { class: "community-folder", title: c.copies ? `${c.file}, and the same card in ${c.copies} other ${c.copies === 1 ? "file" : "files"}` : c.file }, [c.folder]),
      h("span", { class: c.added ? "community-tag community-added" : "community-tag", title: c.added ? `Already in your models as ${c.added}` : "" }, [c.added ? `added (${c.added})` : c.suggested ? "suggested" : ""]),
    ]);
    b.addEventListener("click", () => onPick(c, part));
    return b;
  };
  const ask = async () => {
    const n = ++asked;
    const q = find.value.trim();
    if (q.length < 2) {
      list.replaceChildren();
      said.textContent = "Type two characters or more of a part's name.";
      return;
    }
    try {
      const got = await getJson(searchUrl(q, kind.value));
      if (n !== asked) return;
      /** @type {CommunityPart[]} */
      const parts = got.parts;
      const cards = parts.reduce((sum, p) => sum + p.cards.length, 0);
      said.textContent = !got.downloaded ? "The collection isn't downloaded." : parts.length ? `${cards.toLocaleString("en-GB")} ${cards === 1 ? "model" : "models"}${got.more ? " (the first; type more to narrow it)" : ""}.${hiddenText(got.hidden)}` : got.hidden ? hiddenText(got.hidden, q) : `No model in the collection is called anything like “${q}”.`;
      list.replaceChildren(
        ...parts.map((p) =>
          h("div", { class: "community-part", "data-part": p.part }, [
            h("h4", {}, [
              p.part,
              ...(p.ours ? [h("span", { class: "community-ours" }, [`we have our own (${p.ours})`])] : []),
              ...(p.yours?.length ? [h("span", { class: "community-ours community-yours" }, [`you've added ${p.yours.join(", ")}`])] : []),
            ]),
            ...p.cards.map((c) => row(p, c)),
          ]),
        ),
      );
      list.hidden = false;
    } catch (err) {
      if (n === asked) said.textContent = /** @type {Error} */ (err).message;
    }
  };
  const soon = () => {
    clearTimeout(timer);
    timer = window.setTimeout(ask, 150);
  };
  find.addEventListener("input", soon);
  find.addEventListener("focus", () => (list.hidden = !list.childElementCount));
  kind.addEventListener("change", ask);
  if (query) ask();
  else said.textContent = "Type two characters or more of a part's name.";
  return {
    el: h("div", { class: "community-search", id: "community-search" }, [h("div", { class: "form-row community-find" }, [h("label", { for: "community-find" }, ["Find"]), find, kind]), said, list]),
    focus: () => find.focus(),
  };
}
