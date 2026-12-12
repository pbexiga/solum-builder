/**
 * Parts and datasheets → Delete… on a model you added (D-506): a sheet over the parts
 * list that says where the model came from and which saved circuits and blocks use it,
 * each ticked to start, with a model to put in the ticked ones' place. The ticked files
 * are saved on it (ordinary saves) and then the model is deleted for good. Final versions
 * are listed greyed: read-only, they'll name the missing model when opened. The circuit
 * open in the editor is never saved for you: ticked, the swap is an edit in it (one undo
 * step, Not saved).
 */

import { getJson, postJson } from "./api.js";
import { sheet } from "./editor/form.js";
import { h } from "./panels.js";

/**
 * @typedef {{id: string, name: string, version: string, final: boolean, current: boolean}} Use
 *   a saved file naming the model (`/api/models/{id}/uses`)
 * @typedef {{id: string | null, kind: "circuit" | "block", name: string, uses: boolean, readonly: boolean}} Open
 *   the circuit or block open in the editor: its saved file's id (null when it has none
 *   of the user's), and whether its parts, as edited, name the model
 * @typedef {{kind: "circuit" | "block" | "open", id: string, name: string, version: string, locked: boolean}} Row
 * @typedef {{open: (model: string) => Open | null, swapOpen: (old: string, next: string) => Promise<void>, deleted: () => Promise<void>}} DeleteCallbacks
 */

/**
 * The sheet's rows: the saved files naming the model, current ones first, then the open
 * circuit's own row (as edited: its saved file's row is left out, the editor's copy is
 * what changes). No DOM, so it can be tested.
 * @param {{circuits: Use[], blocks: Use[]}} uses @param {Open | null} open
 * @returns {Row[]}
 */
export function deleteRows(uses, open) {
  const mine = (/** @type {"circuit" | "block"} */ kind, /** @type {Use} */ u) => open?.id === u.id && open.kind === kind;
  /** @param {"circuit" | "block"} kind @param {Use[]} list @returns {Row[]} */
  const rows = (kind, list) => list.filter((u) => !mine(kind, u)).map((u) => ({ kind, id: u.id, name: u.name, version: u.version, locked: u.final }));
  const saved = [...rows("circuit", uses.circuits), ...rows("block", uses.blocks)].sort((a, b) => Number(a.locked) - Number(b.locked));
  const here = open?.uses ? [{ kind: /** @type {const} */ ("open"), id: open.id ?? "", name: open.name, version: "", locked: open.readonly }] : [];
  return [...here, ...saved];
}

/**
 * What a row says beside its name.
 * @param {Row} row
 */
function rowNote(row) {
  if (row.kind === "open") return row.locked ? "open now, read-only: it will name the missing model" : "open now: changed in the editor, saved when you save it";
  const what = row.kind === "block" ? `block ${row.version}` : row.version;
  return row.locked ? `${what}, read-only: it will name the missing model when opened` : what;
}

/**
 * The Delete… sheet for model `entry` (one you added).
 * @param {import("./parts.js").PartEntry} entry @param {DeleteCallbacks} on
 * @param {() => void} gone takes its row out of the parts list
 */
export async function deleteModelSheet(entry, on, gone) {
  const id = entry.id;
  /** @type {{circuits: Use[], blocks: Use[], stand_ins: string[]}} */
  const uses = await getJson(`api/models/${encodeURIComponent(id)}/uses`);
  const rows = deleteRows(uses, on.open(id));
  const boxes = rows.map((row) =>
    /** @type {HTMLInputElement} */ (h("input", { type: "checkbox", "data-use": `${row.kind}:${row.id}`, ...(row.locked ? { disabled: "" } : { checked: "" }) })),
  );
  const standIn = /** @type {HTMLSelectElement} */ (h("select", { id: "delete-stand-in" }, uses.stand_ins.map((m) => h("option", { value: m }, [m]))));
  const again = entry.origin_detail.startsWith("the KiCad-Spice-Library") ? "You can add it again from Add a model's KiCad-Spice-Library tab." : "To add it again you'll need that file.";
  const error = h("p", { class: "error", id: "delete-error", role: "alert", hidden: "" });
  const go = /** @type {HTMLButtonElement} */ (h("button", { type: "button", class: "primary", id: "delete-model" }, ["Delete"]));
  const cancel = h("button", { type: "button", id: "delete-cancel" }, ["Cancel"]);
  const ticked = () => rows.filter((_, i) => boxes[i].checked);
  const update = () => {
    const any = ticked().length > 0;
    standIn.disabled = !any;
    go.textContent = any ? "Replace and delete" : "Delete";
    go.disabled = any && !uses.stand_ins.length;
  };
  boxes.forEach((b) => b.addEventListener("change", update));
  const usesBody = rows.length
    ? [
        h("p", {}, [`Used by ${rows.length === 1 ? "this" : `these ${rows.length}`}. Ticked ones change to the model below; the others keep naming ${id}, and will open but not simulate until you choose another model or add it again under the same name.`]),
        h(
          "ul",
          { class: "delete-uses" },
          rows.map((row, i) => h("li", { class: row.locked ? "locked" : "" }, [h("label", {}, [boxes[i], " ", h("strong", {}, [row.name]), " ", h("span", { class: "hint-text" }, [rowNote(row)])])])),
        ),
        uses.stand_ins.length
          ? h("div", { class: "form-row" }, [h("label", { for: "delete-stand-in" }, ["Replace with"]), standIn])
          : h("p", { class: "hint-text" }, [`No other model can take ${id}'s place as it is, so the ticked ones can't change: untick them, or change their parts' model in each part's form first.`]),
      ]
    : [h("p", {}, ["Not used by any saved circuit or block."])];
  const view = sheet({
    title: `Delete ${id}`,
    id: "delete-model-sheet",
    over: true,
    body: [h("p", {}, [`${id} goes for good. ${entry.origin_detail ? `It was added from ${entry.origin_detail}. ` : ""}${again}`]), ...usesBody, error],
    foot: h("div", { id: "delete-buttons" }, [cancel, go]),
  });
  cancel.addEventListener("click", view.close);
  update();
  go.addEventListener("click", async () => {
    const chosen = ticked();
    const into = chosen.length ? standIn.value : null;
    const files = (/** @type {Row["kind"]} */ kind) => chosen.filter((r) => r.kind === kind).map((r) => r.id);
    go.disabled = true;
    try {
      await postJson(`api/models/${encodeURIComponent(id)}/delete`, { stand_in: into, circuits: files("circuit"), blocks: files("block") });
    } catch (err) {
      error.textContent = /** @type {Error} */ (err).message;
      error.hidden = false;
      go.disabled = false;
      return;
    }
    view.close();
    if (into && chosen.some((r) => r.kind === "open")) await on.swapOpen(id, into);
    gone();
    await on.deleted();
  });
}
