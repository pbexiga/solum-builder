/**
 * A community card beside our own model of the part, before it's imported (DOM, D-499):
 * our record's datasheet figures measured on their card (the sheet, ours, theirs, which
 * meets it) and the Characteristics with theirs drawn over ours; then **Use ours** (nothing
 * imported) or **Import theirs** (back to the card's page in Add a model, K2c). A sheet over
 * Add a model; the server measures (solum/model_compare.py).
 */

import { postJson } from "./api.js";
import { sheet } from "./editor/form.js";
import { figureKey, figurePanel } from "./model-characteristics.js";
import { h } from "./panels.js";

/** @typedef {{quantity: string, name: string, at: string, sheet: string, ours: string, theirs: string, ours_meets: boolean | null, theirs_meets: boolean | null}} CompareRow */
/** @typedef {{ours: string, theirs: string, rows: CompareRow[], figures: import("./model-characteristics.js").Figure[]}} Compared */

/**
 * How many of the sheet's figures each meets, in words: `Ours meets 12 of the sheet's 12
 * figures; theirs 9.` ("" when the sheet gives none). DOM-free.
 * @param {CompareRow[]} rows @returns {string}
 */
export function compareSummary(rows) {
  const judged = rows.filter((r) => r.ours_meets !== null);
  if (!judged.length) return "";
  const met = (/** @type {"ours_meets" | "theirs_meets"} */ k) => judged.filter((r) => r[k]).length;
  return `Ours meets ${met("ours_meets")} of the sheet's ${judged.length} ${judged.length === 1 ? "figure" : "figures"}; theirs ${met("theirs_meets")}.`;
}

/** @param {boolean | null} ok */
const verdict = (ok) => (ok === null ? "" : ok ? "meets" : "misses");

/**
 * Open the comparison of collection card `card` (in `file`) with our model `ours`.
 * @param {{file: string, card: string, ours: string}} picked
 * @param {() => void} importTheirs on into Add a model with their card
 * @param {() => void} useOurs nothing imported
 * @param {Promise<Compared>} [asked] the comparison already asked for (the card's page asks as it opens)
 */
export function openCompare(picked, importTheirs, useOurs, asked) {
  const status = h("p", { class: "empty", role: "status" }, ["Measuring their card as ours was measured…"]);
  const error = h("p", { class: "error", role: "alert", hidden: "" });
  const summary = h("p", { id: "compare-summary" }, []);
  const table = h("div", { id: "compare-rows" });
  const key = h("span", { class: "characteristics-key" });
  const panel = figurePanel();
  const curves = h("div", { id: "compare-curves", hidden: "" }, [h("div", { class: "characteristics-bar" }, [h("span", {}, ["Characteristics"]), key]), panel.tabs, panel.figure]);
  const ours = h("button", { type: "button", id: "compare-use-ours" }, ["Use ours"]);
  const theirs = h("button", { type: "button", class: "primary", id: "compare-import" }, ["Import theirs"]);
  const view = sheet({
    title: `${picked.card}: theirs beside our ${picked.ours}`,
    id: "community-compare",
    wide: true,
    over: true,
    body: [
      h("p", {}, [`We have our own ${picked.ours}. Our model's datasheet checks, run on their card:`]),
      status,
      error,
      summary,
      table,
      curves,
    ],
    foot: h("div", {}, [ours, theirs]),
  });
  ours.addEventListener("click", () => {
    view.close();
    useOurs();
  });
  theirs.addEventListener("click", () => {
    view.close();
    importTheirs();
  });
  (asked ?? postJson("api/models/community/compare", { collection: picked.file, card: picked.card, ours: picked.ours })).then(
    (/** @type {Compared} */ c) => {
      status.hidden = true;
      summary.textContent = compareSummary(c.rows);
      table.replaceChildren(
        h("table", { class: "compare-table" }, [
          h("thead", {}, [h("tr", {}, ["", "At", "The sheet", `Ours (${c.ours})`, `Theirs (${c.theirs})`].map((t) => h("th", {}, [t])))]),
          h("tbody", {}, c.rows.map((r) =>
            h("tr", { "data-quantity": r.quantity }, [
              h("td", {}, [r.name]),
              h("td", {}, [r.at]),
              h("td", { class: "values" }, [r.sheet]),
              h("td", { class: `values ${verdict(r.ours_meets)}` }, [r.ours, r.ours_meets === null ? "" : ` ${r.ours_meets ? "✓" : "✗"}`]),
              h("td", { class: `values ${verdict(r.theirs_meets)}` }, [r.theirs, r.theirs_meets === null ? "" : ` ${r.theirs_meets ? "✓" : "✗"}`]),
            ]),
          )),
        ]),
      );
      if (c.figures.length) {
        curves.hidden = false;
        key.replaceChildren(...figureKey(c.ours, c.theirs));
        panel.show({ model: c.ours, figures: c.figures });
      }
    },
    (err) => {
      status.hidden = true;
      error.hidden = false;
      error.textContent = /** @type {Error} */ (err).message;
    },
  );
}
