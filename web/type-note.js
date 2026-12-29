/**
 * The detected pedal type (D-530), measured by the server (`POST /api/type`) and never
 * written by itself: the small note after saving a circuit that has none, *Detected: fuzz ·
 * Keep · Change*, and the same guess under Properties' Type list. A guess that can't be made
 * (a half-drawn circuit, a clean pedal that isn't louder) says nothing.
 */

import { postJson } from "./api.js";
import { h } from "./panels.js";

/** @param {any} circuit @returns {Promise<string | null>} the type it measures as */
const detect = (circuit) => postJson("api/type", { circuit }).then((r) => r.type, () => null);

/**
 * @param {HTMLElement} host the note's place, over the canvas's foot
 * @param {{circuit: () => any, title: (type: string) => string, keep: (type: string) => Promise<void>, change: () => void}} deps
 *   `title`: what the lists call a type; `keep`: write it to the open file; `change`: open Properties
 * @returns {{offer: () => Promise<void>, opened: () => void, hide: () => void}} `offer`: after a
 *   save, once per opening; `opened`: another circuit is open, so it may be asked again
 */
export function typeNote(host, deps) {
  let asked = false;
  let opening = 0; // an answer for a circuit since left is dropped
  const hide = () => {
    host.hidden = true;
    host.replaceChildren();
  };
  /** @param {string} label @param {string} action @param {() => void} run */
  const button = (label, action, run) => {
    const b = h("button", { type: "button", "data-type-note": action }, [label]);
    b.addEventListener("click", () => {
      hide();
      run();
    });
    return b;
  };
  return {
    async offer() {
      if (asked) return;
      asked = true;
      const mine = opening;
      const type = await detect(deps.circuit());
      if (!type || mine !== opening || deps.circuit().type?.length) return;
      const close = button("\u00d7", "close", () => {});
      close.title = "Not now: asked again the next time it's opened and saved";
      close.setAttribute("aria-label", "Not now");
      close.className = "refusal-close";
      host.replaceChildren(h("span", {}, ["Detected: ", h("strong", {}, [deps.title(type)])]), button("Keep", "keep", () => void deps.keep(type)), button("Change", "change", deps.change), close);
      host.hidden = false;
    },
    opened() {
      asked = false;
      opening += 1;
      hide();
    },
    hide,
  };
}

/**
 * Properties of a circuit with no type: the guess under its Type list, *Detected: fuzz ·
 * Keep*; Keep picks it in the list, applied with the form.
 * @param {HTMLFormElement} form @param {() => any} circuit @param {(type: string) => string} title
 */
export async function detectedType(form, circuit, title) {
  const list = /** @type {HTMLSelectElement} */ (form.querySelector("#field-type"));
  const says = h("span", { class: "hint-text", id: "type-detected", role: "status" }, ["Detecting\u2026"]);
  list.closest(".form-row")?.append(says);
  const type = await detect(circuit());
  if (!type) return says.replaceChildren("Couldn't detect it: choose one.");
  const keep = h("button", { type: "button", class: "link", id: "type-keep" }, ["Keep"]);
  keep.addEventListener("click", () => {
    list.value = type;
    list.dispatchEvent(new Event("change"));
  });
  says.replaceChildren(`Detected: ${title(type)} `, keep);
  list.addEventListener("change", () => (says.hidden = list.value !== ""));
  says.hidden = list.value !== "";
}
