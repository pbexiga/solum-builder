/**
 * Tools → Add a model (9c, DOM; K2c): two tabs, *From a file* (a maker's SPICE file of
 * yours) and *From the KiCad-Spice-Library* (the collection's download and search, D-497,
 * D-498; a card picked opens its page in the tab, with Back to the results). Both fill the
 * one card form (`model-card-form.js`): checked as every part type the card fits, then
 * added. A part we have shows *Compare with ours* first (D-499). One fixed height on both
 * tabs, the buttons always at its foot (D-504).
 */

import { getJson, postJson } from "./api.js";
import { compareSummary, openCompare } from "./community-compare.js";
import { communitySection } from "./community-models.js";
import { kindText } from "./community-search.js";
import { sheet } from "./editor/form.js";
import { manualSheet } from "./help.js";
import { cardForm } from "./model-card-form.js";
import { h } from "./panels.js";

/** @typedef {{kinds: {name: string, holds: string, asked: string}[], not_yet: string}} Kinds what Add a model takes, as the server says it (D-485) */

/**
 * Tools → Add a model (9c): a card from a file or the collection, checked, then added to
 * your models.
 * @param {() => Promise<void>} onAdded refreshes the app's model lists
 * @param {string | null} [kicad] open on *From the KiCad-Spice-Library*, its Find starting
 *   with this (the parts list's *Not here?*, K3); null opens on *From a file*
 * @param {string} [named] a missing model's name: a card picked starts with it as its name,
 *   until one is added (the Problem's buttons, D-508)
 */
export async function addModelSheet(onAdded, kicad = null, named = "") {
  const kinds = /** @type {Kinds} */ (await getJson("api/models/kinds"));
  // added: back to the search's list, its rows saying what's added now; or to the file's
  // cards with the next one not added picked, or an empty file box when none is left (D-507)
  const form = cardForm(onAdded, async () => {
    if (kicadPane.hidden) {
      const f = file.files?.[0];
      const cards = f ? await form.load({ text: await f.text(), filename: f.name, collection: "" }) : [];
      if (cards.every((c) => c.added)) {
        file.value = "";
        form.reset();
      }
      file.focus();
      return;
    }
    results();
    const find = /** @type {HTMLInputElement | null} */ (list.querySelector("#community-find"));
    find?.dispatchEvent(new Event("input")); // the same search again
    find?.focus();
  }, named);
  const guide = h("button", { type: "button", class: "link-button", id: "model-guide" }, ["How Add a model works…"]);
  guide.addEventListener("click", () => manualSheet("models#adding-a-model", { over: true }));
  // From a file
  const file = /** @type {HTMLInputElement} */ (h("input", { type: "file", id: "model-file", accept: ".lib,.mod,.model,.txt,.cir,.sp,.spi" }));
  const fileSlot = h("div", {});
  const filePane = h("div", { id: "model-from-file", role: "tabpanel" }, [
    h("p", { id: "model-kinds" }, [`A maker's SPICE file (.lib, .mod), checked before it's added. Takes: ${kinds.kinds.map((k) => (/^.[a-z]/.test(k.name) ? k.name[0].toLowerCase() + k.name.slice(1) : k.name)).join(", ")}. `, guide]),
    h("div", { class: "form-row" }, [h("label", { for: "model-file" }, ["File"]), file, h("span", { class: "unit" }, [])]),
    fileSlot,
  ]);
  file.addEventListener("change", async () => {
    const f = file.files?.[0];
    if (f) await form.load({ text: await f.text(), filename: f.name, collection: "" });
  });
  // From the KiCad-Spice-Library: the list, or a card's page
  const usedOurs = h("p", { class: "ok", id: "model-use-ours", hidden: "" }, []);
  const list = await communitySection((c, part) => open(c, part), kicad ?? "");
  const head = h("div", { id: "community-card-head" });
  const ours = h("div", { id: "community-ours", hidden: "" });
  const kicadSlot = h("div", {});
  const page = h("div", { id: "community-card", hidden: "" }, [head, ours, kicadSlot]);
  const kicadPane = h("div", { id: "model-from-kicad", role: "tabpanel", hidden: "" }, [usedOurs, list, page]);
  const top = () => view.el.querySelector(".sheet-body")?.scrollTo(0, 0);
  const results = () => {
    form.reset();
    page.hidden = true;
    list.hidden = false;
    top();
  };
  /**
   * A card picked in the search: its page, the form filled with its card (D-498); a part we
   * have says so and offers the comparison (D-499).
   * @param {import("./community-search.js").CommunityCard} c @param {import("./community-search.js").CommunityPart} part
   */
  const open = (c, part) => {
    usedOurs.hidden = true;
    list.hidden = true;
    page.hidden = false;
    head.replaceChildren(
      h("h3", {}, [c.name]),
      h("p", { class: "hint-text" }, [`${c.file.replace(/^Models\//, "")} · ${kindText(c)}${c.copies ? ` · the same card in ${c.copies} other ${c.copies === 1 ? "file" : "files"}` : ""}`]),
    );
    ours.hidden = !part.ours;
    if (part.ours) {
      const mine = part.ours;
      const said = h("span", { id: "community-ours-said" }, [`We have our own ${mine}; it's in every Model list already.`]);
      const compare = h("button", { type: "button", id: "community-compare-open" }, ["Compare with ours"]);
      const compared = postJson("api/models/community/compare", { collection: c.file, card: c.name, ours: mine });
      compared.then((got) => (said.textContent = `We have our own ${mine}. ${compareSummary(got.rows)}`), () => {});
      compare.addEventListener("click", () => openCompare({ file: c.file, card: c.name, ours: mine }, () => {}, () => {
        results();
        usedOurs.hidden = false;
        usedOurs.textContent = `Nothing imported: our ${mine} is in every Model list already.`;
      }, compared));
      ours.replaceChildren(said, compare);
    }
    kicadSlot.append(form.el);
    top();
    void form.load({ text: "", filename: c.file.split("/").pop() ?? c.file, collection: c.file }, c.name, results);
  };
  // the tabs
  const tab = (/** @type {string} */ id, /** @type {string} */ text) => h("button", { type: "button", role: "tab", id, "aria-selected": "false" }, [text]);
  const fileTab = tab("model-tab-file", "From a file");
  const kicadTab = tab("model-tab-kicad", "From the KiCad-Spice-Library");
  /** @param {boolean} kicad */
  const show = (kicad) => {
    fileTab.setAttribute("aria-selected", String(!kicad));
    kicadTab.setAttribute("aria-selected", String(kicad));
    filePane.hidden = kicad;
    kicadPane.hidden = !kicad;
    file.value = "";
    usedOurs.hidden = true;
    results();
    form.backShown(kicad);
    (kicad ? kicadSlot : fileSlot).append(form.el);
  };
  fileTab.addEventListener("click", () => show(false));
  kicadTab.addEventListener("click", () => show(true));
  const view = sheet({
    title: "Add a model",
    id: "new-model",
    body: [
      ...(named ? [h("p", { class: "hint-text", id: "model-named" }, [`For ${named}, which a circuit names: the card you add is named ${named}, so every circuit naming it simulates again.`])] : []),
      h("div", { class: "segmented model-tabs", role: "tablist", "aria-label": "Where from" }, [fileTab, kicadTab]), filePane, kicadPane],
    foot: form.buttons,
  });
  show(kicad !== null);
  if (kicad !== null) /** @type {HTMLElement | null} */ (kicadPane.querySelector("#community-find, #community-download"))?.focus();
}
