/**
 * The notice when a circuit opens naming a model this copy hasn't got (D-508): over the
 * top of the canvas, one line per missing model, the parts naming it, and the ways back:
 * **Replace with** a model (every part naming it at once, one undo step), **Search
 * KiCad-Spice-Library** and **Add a model…** (as the Problem's buttons, so the card added
 * under that name mends the circuit with no edit). Shown when the first check after an
 * open finds one (Replace with starting on our own model of the same part, else on
 * *Choose a model…*); after that it only follows the checks (a mended model leaves it) until
 * it's closed. A model deleted while the circuit is open is the Problem's to say.
 */

import { getJson } from "./api.js";
import { h } from "./panels.js";
import { missingChoices } from "./problems.js";

/**
 * @typedef {{
 *   ctx: () => {circuit: any, models: Record<string, string[]>, chips?: Record<string, any>},
 *   use: (old: string, next: string) => Promise<boolean>,
 *   find: (model: string) => void,
 *   add: (model: string) => void,
 * }} MissingDeps the circuit and model lists (as the part form has them), and what the buttons do
 *   (`use`: true once the swap is made)
 */

/**
 * @param {HTMLElement} host the notice's place, over the canvas
 * @param {MissingDeps} deps
 * @returns {{opened: () => void, checked: (missing: import("./problems.js").Missing[]) => void, hide: () => void}}
 */
export function missingNotice(host, deps) {
  let armed = false; // a circuit just opened: its first check decides
  /** @type {Map<string, Promise<string | null>>} our own model of each missing one's part, asked once */
  const twins = new Map();
  /** @param {string} model */
  const twinOf = (model) => {
    if (!twins.has(model)) {
      twins.set(model, getJson(`api/models/same-part?name=${encodeURIComponent(model)}`).then((r) => r.model ?? null, () => null));
    }
    return /** @type {Promise<string | null>} */ (twins.get(model));
  };
  const hide = () => {
    host.hidden = true;
    host.replaceChildren();
  };

  /** @param {import("./problems.js").Missing} m */
  const line = (m) => {
    const choices = missingChoices(m, deps.ctx());
    // it starts on our own model of the same part (1N4148 for 1N4148-kicad), else on a
    // Choose line with Use greyed: the first by name would be a guess (a germanium 1N34A)
    const choose = h("option", { value: "", disabled: "" }, ["Choose a model\u2026"]);
    const pick = /** @type {HTMLSelectElement} */ (h("select", { class: "missing-choice", "aria-label": `A model for ${m.refs.join(", ")}` }, [choose, ...choices.map((id) => h("option", { value: id }, [id]))]));
    const use = /** @type {HTMLButtonElement} */ (h("button", { type: "button", class: "missing-use" }, ["Use"]));
    pick.value = "";
    use.disabled = true;
    pick.addEventListener("change", () => (use.disabled = !pick.value));
    void twinOf(m.model).then((twin) => {
      if (twin && choices.includes(twin) && !pick.value) {
        pick.value = twin;
        use.disabled = false;
      }
    });
    use.addEventListener("click", async () => {
      use.disabled = true;
      const swapped = await deps.use(m.model, pick.value);
      use.disabled = !pick.value;
      if (!swapped) return;
      item.remove(); // with Auto-run off no check follows the edit: its line goes now
      if (!host.querySelector("li")) hide();
    });
    /** @param {string} label @param {string} cls @param {() => void} run */
    const button = (label, cls, run) => {
      const b = h("button", { type: "button", class: cls }, [label]);
      b.addEventListener("click", run);
      return b;
    };
    const item = h("li", { "data-model": m.model }, [
      h("p", {}, ["This circuit uses a model we don't have: ", h("strong", {}, [m.model]), ` (${m.refs.join(", ")}). It won't simulate until you replace it or add it.`]),
      h("p", { class: "missing-ways" }, [
        ...(choices.length
          ? [h("span", { class: "missing-pick" }, ["Replace with ", pick, " ", use])]
          : [h("span", { class: "hint-text" }, ["No model in the library fits these parts."])]),
        button("Search KiCad-Spice-Library", "missing-find", () => deps.find(m.model)),
        button("Add a model…", "missing-add", () => deps.add(m.model)),
      ]),
    ]);
    return item;
  };

  return {
    /** A circuit opened: the next check's missing models are shown. */
    opened() {
      armed = true;
      hide();
    },
    /** What a check found. @param {import("./problems.js").Missing[]} missing */
    checked(missing) {
      const first = armed;
      armed = false;
      if (!first && host.hidden) return; // not shown, or closed: the Problems say it
      if (!missing.length) return hide();
      const close = h("button", { type: "button", class: "refusal-close", title: "Close", "aria-label": "Close" }, ["×"]);
      close.addEventListener("click", hide);
      host.replaceChildren(h("ul", { class: "missing-models" }, missing.map(line)), close);
      host.hidden = false;
    },
    hide,
  };
}
