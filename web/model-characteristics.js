/**
 * The Characteristics sheet (DOM): a model's own curves, drawn the way its datasheet draws
 * them, one tab per figure, its conditions under each so the matching figure can be found
 * in the sheet, and *Compare with* another model of the same type drawn faint over it.
 * Opened from Tools → Parts and datasheets (tools.js), a part view (app.js) and the
 * inspector's Model row (inspector.js), each giving only the model's id. Every figure is
 * the server's (`/api/models/{id}/characteristics`, solum/model_characteristics.py): this
 * lays them out.
 *
 * @typedef {{label: string, unit: string, log: boolean, range: Array<number | null> | null}} Axis
 * @typedef {{label: string, model: string, x: number[], y: number[], limit: boolean}} FigureSeries
 * @typedef {{x: number, low: number, high: number, text: string}} Bar
 * @typedef {{id: string, name: string, x: Axis, y: Axis, conditions: string, series: FigureSeries[], bars: Bar[], toggle: {of: string, label: string} | null}} Figure
 * @typedef {{model: string, compare: string | null, datasheet: string, description: string, choices: string[], figures: Figure[]}} Characteristics
 */

import { getJson } from "./api.js";
import { sheet } from "./editor/form.js";
import { h } from "./panels.js";
import { figurePlot } from "./plots.js";

/**
 * The sheet's tabs: each figure that isn't another view of one, with that view (`alt`,
 * behind its toggle: a triode's plate curves at pedal voltages). DOM-free.
 * @param {Figure[]} figures
 * @returns {Array<{figure: Figure, alt: Figure | null}>}
 */
export function figureTabs(figures) {
  return figures.filter((f) => !f.toggle).map((figure) => ({ figure, alt: figures.find((f) => f.toggle?.of === figure.id) ?? null }));
}

/**
 * The key's items: the model drawn, and the one compared over it (DOM).
 * @param {string} model @param {string | null} other
 */
export function figureKey(model, other) {
  return [h("span", { class: "key-item key-current" }, [model]), ...(other ? [h("span", { class: "key-item key-before" }, [other])] : [])];
}

/**
 * A model's figures (DOM): the tabs, a triode's pedal-voltages toggle, the plot, its
 * conditions and the sheet's bars. Filled by `show` with the server's figures; the
 * Characteristics sheet's and a community card's comparison's (D-499).
 */
export function figurePanel() {
  const tabs = h("span", { class: "segmented", role: "tablist", "aria-label": "Figures" });
  const toggle = h("button", { type: "button", class: "characteristics-toggle", "aria-pressed": "false", hidden: "" });
  const plot = h("div", { class: "plot characteristics-plot", id: "characteristics-plot" });
  const conditions = h("p", { class: "hint-text characteristics-conditions" });
  const bars = h("p", { class: "note characteristics-bars", hidden: "" });
  /** @type {{model: string, figures: Figure[]} | null} */
  let shown = null;
  let tab = 0;
  let pedal = false;
  const draw = () => {
    if (!shown) return;
    const all = figureTabs(shown.figures);
    const { figure, alt } = all[Math.min(tab, all.length - 1)];
    const f = pedal && alt ? alt : figure;
    for (const [i, b] of [...tabs.children].entries()) b.setAttribute("aria-selected", String(i === tab));
    toggle.hidden = !alt;
    toggle.textContent = alt?.toggle?.label ?? "";
    toggle.setAttribute("aria-pressed", String(pedal));
    conditions.textContent = f.conditions;
    bars.hidden = !f.bars.length;
    bars.textContent = f.bars.length ? `The bar is the sheet's spread at its test point: ${f.bars.map((b) => b.text).join("; ")}.` : "";
    figurePlot(plot, f, shown.model);
  };
  toggle.addEventListener("click", () => {
    pedal = !pedal;
    draw();
  });
  return {
    tabs: h("div", { class: "characteristics-tabs" }, [tabs, toggle]),
    figure: h("div", {}, [plot, conditions, bars]),
    /** @param {{model: string, figures: Figure[]}} c */
    show(c) {
      shown = c;
      // the tabs once: another model compared has the same figures, and the tab pressed keeps its focus
      if (!tabs.children.length) tabs.replaceChildren(...figureTabs(c.figures).map(({ figure }, i) => {
        const b = h("button", { type: "button", role: "tab", "data-figure": figure.id }, [figure.name]);
        b.addEventListener("click", () => {
          tab = i;
          draw();
        });
        return b;
      }));
      draw();
    },
  };
}

/**
 * Open a model's Characteristics. `over`: shown over the sheet already open (the parts
 * list), which comes back when this one closes.
 * @param {string} id @param {{over?: boolean}} [opts]
 */
export function openCharacteristics(id, opts = {}) {
  const status = h("p", { class: "empty", role: "status" }, ["Simulating…"]);
  const error = h("p", { class: "error", role: "alert", hidden: "" });
  const compare = /** @type {HTMLSelectElement} */ (h("select", { id: "characteristics-compare" }));
  const key = h("span", { class: "characteristics-key" });
  const panel = figurePanel();
  const link = h("a", { target: "_blank", rel: "noopener noreferrer", class: "part-sheet", hidden: "" }, ["Datasheet ↗"]);
  const about = h("p", {}, []);

  const show = (/** @type {Characteristics} */ c) => {
    status.hidden = true;
    error.hidden = true;
    about.textContent = c.description;
    link.hidden = !c.datasheet;
    link.setAttribute("href", c.datasheet);
    compare.replaceChildren(new Option("Nothing", ""), ...c.choices.map((m) => new Option(m, m)));
    compare.value = c.compare ?? "";
    key.replaceChildren(...figureKey(c.model, c.compare));
    panel.show(c);
  };

  const load = async (/** @type {string | null} */ other) => {
    status.hidden = false;
    status.textContent = "Simulating…";
    const query = other === null ? "" : `?compare=${encodeURIComponent(other)}`;
    try {
      show(await getJson(`api/models/${encodeURIComponent(id)}/characteristics${query}`));
    } catch (err) {
      status.hidden = true;
      error.hidden = false;
      error.textContent = /** @type {Error} */ (err).message;
    }
  };

  compare.addEventListener("change", () => void load(compare.value));
  sheet({
    title: `${id}: characteristics`,
    id: "model-characteristics",
    wide: true,
    over: opts.over,
    head: [link],
    body: [
      about,
      h("p", { class: "hint-text" }, ["The model's own curves, simulated as its datasheet draws them: hold the sheet beside them. Each is one typical unit; real parts vary."]),
      h("div", { class: "form-row characteristics-bar" }, [h("label", { for: "characteristics-compare" }, ["Compare with"]), compare, key]),
      panel.tabs,
      status,
      error,
      panel.figure,
    ],
  });
  void load(null);
}
