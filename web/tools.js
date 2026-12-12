/**
 * Tools menu pages (DOM, D-095): the unit converter, the resistor colour-code
 * calculator (its chart is in Help), the Calculators window (D-320) and the parts list
 * (Parts and datasheets, 9c); Add a model is in add-model.js. Every number is read and written by the server
 * (`/api/tools/*`, solum/markings.py, the one SI owner, D-045); this module only lays out
 * what it answers.
 */

import { getJson } from "./api.js";
import { sheet } from "./editor/form.js";
import { ohmsLawSheet, resistorDrawing, resistorGuideSheet } from "./help.js";
import { h } from "./panels.js";
import { openCharacteristics } from "./model-characteristics.js";
import { ORIGIN_TAGS, SHOWS, checksText, foldName, originText, partGroups, readingsText } from "./parts.js";
import { debounce, latestOnly } from "./state.js";
import { remember, remembered } from "./storage.js";

/** @returns {Promise<{colours: any[], quantities: Array<{unit: string, name: string, example: string}>, filters: Record<string, string>, series: Record<string, string>, miller: MillerPart[]}>} */
const tables = () => getJson("api/tools");

/** @typedef {{id: string, type: string, across: string, common: string, names: [string, string], note: string}} MillerPart a model's two capacitances, from its card (D-463) */

/**
 * A labelled input row in a tool sheet.
 * @param {string} id @param {string} label @param {string} placeholder
 */
export function inputRow(id, label, placeholder) {
  const input = /** @type {HTMLInputElement} */ (h("input", { id, type: "text", autocomplete: "off", spellcheck: "false", placeholder }));
  return { input, row: h("div", { class: "form-row" }, [h("label", { for: id }, [label]), input, h("span", { class: "unit" }, [])]) };
}

/**
 * Ask the server, showing its plain-English message on a bad value; only the newest
 * answer is shown.
 * @param {HTMLElement} error @param {() => string} url @param {(body: any) => void} show
 */
export function asker(error, url, show) {
  const latest = latestOnly();
  return debounce(async () => {
    const ticket = latest.next();
    try {
      const body = await getJson(url());
      if (!latest.isCurrent(ticket)) return;
      error.hidden = true;
      show(body);
    } catch (err) {
      if (!latest.isCurrent(ticket)) return;
      error.hidden = false;
      error.textContent = /** @type {Error} */ (err).message;
    }
  }, 150);
}

/** Tools → Unit converter. */
export async function converterSheet() {
  const { quantities } = await tables();
  const quantity = /** @type {HTMLSelectElement} */ (h("select", { id: "tool-quantity" }));
  for (const q of quantities) quantity.append(new Option(`${q.name} (${q.unit})`, q.unit));
  const value = inputRow("tool-value", "Value", "");
  const code = inputRow("tool-code", "Code on the part", "e.g. 223, 104K, 4p7");
  const error = h("p", { class: "error", role: "alert", hidden: "" });
  const result = h("div", { class: "tool-result", id: "tool-result" });
  const ask = asker(error, () => {
    const unit = encodeURIComponent(quantity.value);
    return fromCode ? `api/tools/convert?unit=${unit}&code=${encodeURIComponent(code.input.value)}` : `api/tools/convert?unit=${unit}&value=${encodeURIComponent(value.input.value)}`;
  }, (body) => {
    if (fromCode) value.input.value = body.short;
    else if (quantity.value === "F") code.input.value = body.code ?? "";
    result.replaceChildren(
      h("table", {}, [h("tbody", {}, body.rows.map((/** @type {any} */ r) => h("tr", {}, [h("td", { class: "values" }, [r.number]), h("td", {}, [r.unit])])))]),
      ...(quantity.value === "F" ? [h("p", {}, [body.code ? `Printed on the part as ${body.code}.` : "Too precise for a printed code (it takes two significant figures)."])] : []),
      ...(body.tolerance ? [h("p", {}, [`The letter gives the tolerance: ${body.tolerance}.`])] : []),
      ...(body.series ? [h("p", {}, [body.series.length ? `A standard value (${body.series.join(", ")}).` : "Not a standard E-series value."])] : []),
    );
  });
  let fromCode = false;
  const showCode = () => {
    code.row.hidden = quantity.value !== "F";
    value.input.placeholder = quantities.find((q) => q.unit === quantity.value)?.example ?? "";
  };
  quantity.addEventListener("change", () => {
    showCode();
    fromCode = false;
    if (value.input.value.trim()) ask();
  });
  value.input.addEventListener("input", () => {
    fromCode = false;
    if (value.input.value.trim()) ask();
  });
  code.input.addEventListener("input", () => {
    fromCode = true;
    if (code.input.value.trim()) ask();
  });
  showCode();
  sheet({
    title: "Unit converter",
    id: "unit-converter",
    body: [
      h("p", {}, ["Type a value the way it's written on a schematic (22n, 4k7, 2M2) or in plain numbers (0.000000022, 4700). On a capacitor, you can also type the code printed on it."]),
      h("div", { class: "form-row" }, [h("label", { for: "tool-quantity" }, ["Quantity"]), quantity, h("span", { class: "unit" }, [])]),
      value.row,
      code.row,
      error,
      result,
    ],
  });
  value.input.focus();
}

/**
 * A labelled select in a tool sheet. @param {string} id @param {string} label
 * @param {Record<string, string>} options value → text
 */
function selectRow(id, label, options) {
  const select = /** @type {HTMLSelectElement} */ (h("select", { id }));
  for (const [value, text] of Object.entries(options)) select.append(new Option(text, value));
  return { select, row: h("div", { class: "form-row" }, [h("label", { for: id }, [label]), select, h("span", { class: "unit" }, [])]) };
}

/** @param {{input: HTMLInputElement}} row the row's value for an address */
const typed = (row) => encodeURIComponent(row.input.value.trim());

/**
 * One calculator in the Calculators window (D-320): its rows, and its answer asked of the
 * server whenever a field changes and `ready` says there is enough to ask with.
 * @param {{key: string, intro: string, rows: Node[], fields: Array<HTMLInputElement | HTMLSelectElement>,
 *   url: () => string, ready: () => boolean, show: (body: any) => Node[]}} spec
 */
function calculator({ key, intro, rows, fields, url, ready, show }) {
  const error = h("p", { class: "error", role: "alert", hidden: "" });
  const result = h("div", { class: "tool-result", id: `${key}-result` });
  const ask = asker(error, url, (body) => result.replaceChildren(...show(body)));
  const changed = () => {
    if (ready()) return ask();
    result.replaceChildren();
    error.hidden = true;
  };
  for (const el of fields) el.addEventListener(el.tagName === "SELECT" ? "change" : "input", changed);
  return h("div", { class: "calculator", id: `calc-${key}`, hidden: "" }, [h("p", {}, [intro]), ...rows, error, result]);
}

/** A filter as the server works it out: its parts and corner, the sum, what it does, its levels. @param {any} f */
function filterAnswer(f) {
  return h("div", { class: "filter-answer" }, [
    h("h3", {}, [`${f.r} and ${f.c}: ${f.corner_text}`]),
    h("p", { class: "values" }, [f.working]),
    h("p", {}, [f.effect]),
    h("table", {}, [h("tbody", {}, [h("tr", {}, f.levels.map((/** @type {any} */ lv) => h("th", {}, [`at ${lv.freq}`]))), h("tr", {}, f.levels.map((/** @type {any} */ lv) => h("td", { class: "values" }, [lv.db])))])]),
  ]);
}

/** Rows of a small two-column answer table. @param {Array<[string, string]>} rows */
const answerTable = (rows) => h("table", {}, [h("tbody", {}, rows.map(([a, b]) => h("tr", {}, [h("th", {}, [a]), h("td", { class: "values" }, [b])])))]);

/**
 * Filter (D-319, D-320): two of R, C and the corner, the third worked out (a part as the
 * nearest standard value too), and a second pair to compare.
 * @param {Record<string, string>} kinds @param {Record<string, string>} series
 */
function filterCalculator(kinds, series) {
  const kind = selectRow("filter-kind", "Filter", kinds);
  const r = inputRow("filter-r", "Resistor", "e.g. 100k");
  const c = inputRow("filter-c", "Capacitor", "e.g. 1u, 47n");
  const freq = inputRow("filter-freq", "Corner (Hz)", "blank to find it, e.g. 100, 1k");
  const values = selectRow("filter-series", "Standard values", series);
  const r2 = inputRow("filter-r2", "Compare with R", "the same");
  const c2 = inputRow("filter-c2", "and C", "e.g. 10u");
  const filled = () => [r, c, freq].filter((row) => row.input.value.trim()).length;
  const showSeries = () => (values.row.hidden = !freq.input.value.trim());
  freq.input.addEventListener("input", showSeries);
  showSeries();
  return calculator({
    key: "filter",
    intro: "A resistor and a capacitor make a filter. Fill in any two of the resistor, the capacitor and the corner, the way they're written on a schematic, and leave the third blank: it works out the third, where the filter starts cutting and what that does to a guitar. Fill in Compare with to see what another value would do.",
    rows: [kind.row, r.row, c.row, freq.row, values.row, r2.row, c2.row],
    fields: [kind.select, r.input, c.input, freq.input, values.select, r2.input, c2.input],
    ready: () => filled() >= 2, // all three: the server says to leave one blank
    url: () => `api/tools/filter?kind=${kind.select.value}&r=${typed(r)}&c=${typed(c)}&freq=${typed(freq)}&series=${values.select.value}&r2=${typed(r2)}&c2=${typed(c2)}`,
    show: (body) => [
      ...(body.find
        ? [
            h("p", {}, [`The ${body.find.name}: ${body.find.formula}`]),
            h("h3", { id: "filter-found" }, [`${body.find.exact}: use ${body.find.standard} (${body.find.series})`]),
            h("p", {}, [`With ${body.find.standard} the corner is ${body.find.filter.corner_text}, ${body.find.corner_off} from the one asked for.`]),
          ]
        : [h("p", {}, [`The corner, where the level is 3 dB down: ${body.formula}`])]),
      ...body.filters.map(filterAnswer),
      ...(body.change ? [h("p", { id: "filter-change" }, [body.change])] : []),
    ],
  });
}

/** Voltage divider, and how far a load pulls its middle down (D-320). */
function dividerCalculator() {
  const supply = inputRow("div-supply", "Supply (V)", "e.g. 9");
  supply.input.value = "9";
  const r1 = inputRow("div-r1", "Top resistor", "from the supply, e.g. 10k");
  const r2 = inputRow("div-r2", "Bottom resistor", "to ground, e.g. 10k");
  const load = inputRow("div-load", "Load on the middle", "optional, e.g. 1M");
  return calculator({
    key: "divider",
    intro: "Two resistors from the supply to ground make a lower voltage in the middle: a bias (VREF) or a level. Whatever the middle feeds sits in parallel with the bottom resistor, so give it as the load to see how far the voltage drops.",
    rows: [supply.row, r1.row, r2.row, load.row],
    fields: [supply.input, r1.input, r2.input, load.input],
    ready: () => Boolean(supply.input.value.trim() && r1.input.value.trim() && r2.input.value.trim()),
    url: () => `api/tools/divider?supply=${typed(supply)}&r1=${typed(r1)}&r2=${typed(r2)}&load=${typed(load)}`,
    show: (body) => [
      h("h3", { id: "div-middle" }, [`The middle: ${body.middle}`]),
      h("p", { class: "values" }, [body.working]),
      h("p", {}, [`It draws ${body.current} from the supply, and looks like ${body.source} (R1 ‖ R2) to what it feeds. ${body.holds}`]),
      ...(body.sag ? [h("p", { id: "div-sag" }, [body.sag])] : []),
    ],
  });
}

/** Parallel and series: values combined, and a value made from standard parts (D-320). @param {Record<string, string>} series */
function combineCalculator(series) {
  const kind = selectRow("comb-kind", "Parts", { resistor: "Resistors", capacitor: "Capacitors" });
  const values = inputRow("comb-values", "Combine", "e.g. 10k, 22k");
  const target = inputRow("comb-target", "Make this value", "e.g. 6k5");
  const choice = selectRow("comb-series", "From", series);
  return calculator({
    key: "combine",
    intro: "List values to see them in series and in parallel, or type a value you need to find the standard parts that make it. Resistors add in series; capacitors add in parallel.",
    rows: [kind.row, values.row, target.row, choice.row],
    fields: [kind.select, values.input, target.input, choice.select],
    ready: () => Boolean(values.input.value.trim() || target.input.value.trim()),
    url: () => `api/tools/combine?kind=${kind.select.value}&values=${typed(values)}&target=${typed(target)}&series=${choice.select.value}`,
    show: (body) => [
      ...(body.totals ? [h("h3", {}, [body.totals.listed]), answerTable([["In series", body.totals.series], ["In parallel", body.totals.parallel]])] : []),
      ...(body.make
        ? [
            h("h3", {}, [`To make ${body.make.value} from ${body.make.series} values`]),
            h("table", { id: "comb-make" }, [h("tbody", {}, body.make.options.map((/** @type {any} */ o) => h("tr", {}, [h("th", {}, [o.how]), h("td", { class: "values" }, [o.makes]), h("td", { class: "values" }, [o.off])])))]),
          ]
        : []),
    ],
  });
}

/** Decibels and voltage ratios, either way, and a signal through them (D-320). */
function dbCalculator() {
  const db = inputRow("db-db", "Level (dB)", "e.g. 22, -6");
  const times = inputRow("db-times", "Ratio (times)", "e.g. 12.6, 0.5");
  const volts = inputRow("db-volts", "Signal in", "optional, e.g. 300m");
  let from = "db"; // the box typed in last: the other is filled from the answer
  db.input.addEventListener("input", () => (from = "db"));
  times.input.addEventListener("input", () => (from = "times"));
  return calculator({
    key: "db",
    intro: "Gains in the app are in dB. Type a level in dB or a ratio in times and the other fills in. Every 6 dB doubles the voltage and every 20 dB makes it ten times; minus halves it and divides it. Give a signal to see what comes out.",
    rows: [db.row, times.row, volts.row],
    fields: [db.input, times.input, volts.input],
    ready: () => Boolean((from === "db" ? db : times).input.value.trim()),
    url: () => (from === "db" ? `api/tools/db?db=${typed(db)}` : `api/tools/db?times=${typed(times)}`) + `&volts=${typed(volts)}`,
    show: (body) => {
      if (from === "db") times.input.value = body.times;
      else db.input.value = body.db.replace(" dB", "");
      return [h("p", { class: "values" }, [body.working]), ...(body.out ? [h("p", { id: "db-out" }, [body.out])] : [])];
    },
  });
}

/**
 * Ohm's law (D-421): two of V, I and R, the third found, with the power, the ¼ W check and,
 * for a resistance found, the standard values either side.
 * @param {Record<string, string>} series
 */
function ohmsCalculator(series) {
  const v = inputRow("ohms-v", "Voltage", "e.g. 9");
  const i = inputRow("ohms-i", "Current", "e.g. 2m");
  const r = inputRow("ohms-r", "Resistance", "e.g. 4k7");
  const values = selectRow("ohms-series", "Standard values", series);
  const explain = h("button", { type: "button", id: "open-ohms-law", class: "explain" }, ["What is Ohm's law?…"]);
  explain.addEventListener("click", ohmsLawSheet);
  const showSeries = () => (values.row.hidden = Boolean(r.input.value.trim()));
  r.input.addEventListener("input", showSeries);
  showSeries();
  return calculator({
    key: "ohms",
    intro: "Fill in two of the voltage, the current and the resistance, the way they're written on a schematic (9, 2m, 4k7), and leave the third blank to find it, with the power the resistor turns into heat. For an LED's resistor, Help → LED resistors has a chart.",
    rows: [explain, v.row, i.row, r.row, values.row],
    fields: [v.input, i.input, r.input, values.select],
    ready: () => [v, i, r].filter((row) => row.input.value.trim()).length >= 2,
    url: () => `api/tools/ohms?v=${typed(v)}&i=${typed(i)}&r=${typed(r)}&series=${values.select.value}`,
    show: (body) => [
      h("h3", { id: "ohms-answer" }, [body.answer]),
      h("p", { class: "values" }, [body.working]),
      h("p", { class: "values" }, [body.power]),
      ...(body.standard
        ? [
            h("p", {}, [`The nearest ${body.standard.series} values:`]),
            h("table", { id: "ohms-standard" }, [h("thead", {}, [h("tr", {}, ["Resistor", "Current", "Power", "Current vs asked"].map((t) => h("th", {}, [t])))]), h("tbody", {}, body.standard.options.map((/** @type {any} */ o) => h("tr", {}, [h("th", {}, [o.value]), h("td", { class: "values" }, [o.amps]), h("td", { class: "values" }, [o.power]), h("td", { class: "values" }, [o.off])])))]),
          ]
        : []),
      h("p", { id: "ohms-quarter" }, [body.quarter]),
    ],
  });
}

/**
 * Miller capacitance (D-463): a stage's input capacitance from its gain and the capacitance
 * across it, and the top-end corner that makes with what drives it. A part's choice fills
 * its two capacitances from its model's card.
 * @param {MillerPart[]} parts
 */
function millerCalculator(parts) {
  const kinds = { triode: "Tubes", bjt: "Transistors", jfet: "JFETs" };
  const part = selectRow("miller-part", "Part", { own: "Your own values" });
  for (const [kind, title] of Object.entries(kinds)) {
    const group = h("optgroup", { label: title });
    for (const p of parts.filter((q) => q.type === kind)) group.append(new Option(p.id, p.id));
    if (group.children.length) part.select.append(group);
  }
  const gain = inputRow("miller-gain", "Stage gain", "times or dB, e.g. 48 or 34 dB");
  const across = inputRow("miller-across", "Across the stage", "e.g. 1.7p");
  const common = inputRow("miller-common", "Input to common", "optional, e.g. 1.6p");
  const source = inputRow("miller-source", "Driven through", "optional: grid stopper + source, e.g. 470k");
  const note = h("p", { class: "hint", id: "miller-note" });
  const label = (/** @type {{row: Element}} */ row, /** @type {string} */ text) => {
    const el = row.row.querySelector("label");
    if (el) el.textContent = text;
  };
  const fill = () => {
    const chosen = parts.find((p) => p.id === part.select.value);
    label(across, chosen ? `${chosen.names[0][0].toUpperCase()}${chosen.names[0].slice(1)}` : "Across the stage");
    label(common, chosen ? `${chosen.names[1][0].toUpperCase()}${chosen.names[1].slice(1)}` : "Input to common");
    note.textContent = chosen ? `${chosen.id}'s capacitances, ${chosen.note}.` : "";
    if (chosen) {
      across.input.value = chosen.across;
      common.input.value = chosen.common;
    }
  };
  part.select.addEventListener("change", fill);
  return calculator({
    key: "miller",
    intro: "An inverting stage's capacitance from input to output (a tube's grid to plate, a transistor's base to collector) counts 1 + its gain times at the input: the Miller effect. With what drives the input it makes a treble cut. Pick a part to fill its capacitances, give the stage's gain (Bias & headroom gives it), and what drives it.",
    rows: [part.row, note, gain.row, across.row, common.row, source.row],
    fields: [part.select, gain.input, across.input, common.input, source.input],
    ready: () => Boolean(gain.input.value.trim() && across.input.value.trim()),
    url: () => `api/tools/miller?gain=${typed(gain)}&across=${typed(across)}&common=${typed(common)}&source=${typed(source)}`,
    show: (body) => [
      h("h3", { id: "miller-answer" }, [`At the input: ${body.total}`]),
      h("p", { class: "values" }, [body.formula]),
      h("p", { class: "values" }, [body.working]),
      ...(body.corner
        ? [h("h3", { id: "miller-corner" }, [`Treble cut from ${body.corner.text}`]), h("p", { class: "values" }, [body.corner.working]), h("p", {}, [body.corner.effect])]
        : []),
    ],
  });
}

const CALCULATORS = {
  filter: "Filter (high-pass or low-pass)",
  ohms: "Ohm's law",
  divider: "Voltage divider",
  combine: "Parallel and series",
  db: "Decibels",
  miller: "Miller capacitance",
};

/**
 * Tools → Calculators… (D-319, D-320): one window, a picker at the top; the last one used
 * opens again. The server works every sum out (`solum/calculators.py`).
 */
export async function calculatorsSheet() {
  const { filters, series, miller } = await tables();
  const pick = selectRow("calc-pick", "Calculator", CALCULATORS);
  const sections = [filterCalculator(filters, series), ohmsCalculator(series), dividerCalculator(), combineCalculator(series), dbCalculator(), millerCalculator(miller)];
  const showPicked = () => {
    for (const s of sections) s.hidden = s.id !== `calc-${pick.select.value}`;
    remember("solum.calculator", pick.select.value);
    /** @type {HTMLInputElement | null} */ (sections.find((s) => !s.hidden)?.querySelector("input"))?.focus();
  };
  const last = remembered("solum.calculator");
  if (typeof last === "string" && last in CALCULATORS) pick.select.value = last;
  pick.select.addEventListener("change", showPicked);
  sheet({ title: "Calculators", id: "calculators", body: [pick.row, ...sections] });
  showPicked();
}

/** Tools → Resistor colour code. */
export async function resistorSheet() {
  const { colours } = await tables();
  let count = 4;
  const value = inputRow("tool-ohms", "Value", "e.g. 4k7, 470R, 2M2");
  const error = h("p", { class: "error", role: "alert", hidden: "" });
  const drawing = h("div", { class: "drawing" });
  const result = h("div", { class: "tool-result", id: "tool-result" });
  const picks = h("div", { class: "band-picks" });
  /** @type {HTMLSelectElement[]} */
  let selects = [];
  const option = (/** @type {any} */ c, /** @type {string} */ text) => new Option(`${c.name} · ${text}`, c.name);
  const buildSelects = (/** @type {string[]} */ chosen) => {
    const digits = colours.filter((c) => c.digit !== null);
    const roles = [...Array(count - 2).fill("digit"), "multiplier", "tolerance"];
    selects = roles.map((role, i) => {
      const s = /** @type {HTMLSelectElement} */ (h("select", { "data-role": role, "aria-label": `Band ${i + 1}: ${role}`, id: `band-${i + 1}` }));
      const list = role === "digit" ? digits : role === "multiplier" ? colours : colours.filter((c) => c.tolerance !== null);
      for (const c of list) s.append(option(c, role === "digit" ? String(c.digit) : role === "multiplier" ? c.times : `±${c.tolerance} %`));
      s.value = chosen[i];
      s.addEventListener("change", () => {
        fromBands = true;
        ask();
      });
      return s;
    });
    picks.replaceChildren(...selects.map((s, i) => h("label", { class: "band-pick" }, [h("span", {}, [`Band ${i + 1}`]), s])));
  };
  const draw = () => drawing.replaceChildren(resistorDrawing(selects.map((s) => s.value)));
  let fromBands = false;
  const ask = asker(error, () =>
    fromBands ? `api/tools/resistor?bands=${selects.map((s) => s.value).join(",")}` : `api/tools/resistor?value=${encodeURIComponent(value.input.value)}`,
  (body) => {
    if (fromBands) value.input.value = body.short;
    const bands = count === 4 ? body.bands4 : body.bands5;
    if (!fromBands && bands) {
      const tolerance = selects.at(-1)?.value ?? (count === 4 ? "gold" : "brown");
      buildSelects([...bands, tolerance]);
    }
    if (bands || fromBands) draw();
    else drawing.replaceChildren(); // the bands shown would be another value
    const tol = fromBands ? body.tolerance : Number(colours.find((c) => c.name === selects.at(-1)?.value)?.tolerance);
    const lines = [h("p", { class: "tool-value" }, [`${body.short} \u00b1${tol} %`])];
    if (!bands) lines.push(h("p", { class: "warning" }, [count === 4 ? `${body.short} needs three significant figures: use 5 bands.` : `${body.short} can't be shown with ${count} bands.`]));
    lines.push(h("p", {}, [body.series.length ? `A standard value (${body.series.join(", ")}).` : `Not a standard value. Nearest: ${body.nearest.map((/** @type {any} */ n) => `${n.below} or ${n.above} (${n.series}, ${n.tolerance} %)`).join("; ")}.`]));
    result.replaceChildren(...lines);
  });
  const setCount = (/** @type {number} */ n) => {
    count = n;
    for (const b of toggle) b.setAttribute("aria-pressed", String(Number(b.dataset.bands) === n));
    buildSelects(n === 4 ? ["yellow", "violet", "red", "gold"] : ["yellow", "violet", "black", "brown", "brown"]);
    fromBands = !value.input.value.trim(); // keep the value typed, in the new number of bands
    ask();
  };
  const toggle = [4, 5].map((n) => {
    const b = h("button", { type: "button", "data-bands": String(n), "aria-pressed": String(n === count) }, [`${n} bands`]);
    b.addEventListener("click", () => setCount(n));
    return b;
  });
  value.input.addEventListener("input", () => {
    fromBands = false;
    if (value.input.value.trim()) ask();
  });
  buildSelects(["yellow", "violet", "red", "gold"]);
  value.input.value = "4k7";
  const guideLink = h("button", { type: "button", id: "open-resistor-guide" }, ["Colour chart and how values are written…"]);
  guideLink.addEventListener("click", () => void resistorGuideSheet());
  sheet({
    title: "Resistor colour code",
    id: "resistor-code",
    wide: true,
    body: [
      h("div", { class: "tool-grid" }, [
        h("div", {}, [
          value.row,
          h("div", { class: "form-row" }, [h("span", {}, ["Bands"]), h("span", { class: "segmented" }, toggle), h("span", {}, [])]),
          picks,
          error,
        ]),
        h("div", {}, [drawing, result]),
      ]),
      h("p", { class: "hint-text" }, ["Read from the end where the bands bunch together; the tolerance band (often gold, or brown on 1 % parts) sits apart at the other end."]),
      guideLink,
    ],
  });
  fromBands = false;
  ask();
}

/**
 * One model in the parts list: its id, description, where its card came from and its
 * datasheet link; opened, for builders: what it's modelled on, how it differs from its
 * sheet (or a model you added's readings), its caveats, Characteristics and datasheet,
 * its package; then, folded, the fit's details and the checks.
 * @param {import("./parts.js").PartEntry} e
 * @param {((e: import("./parts.js").PartEntry) => void) | null} remove a model you added's Delete… (D-506)
 */
function partEntry(e, remove) {
  const sheetLink = (cls = "part-sheet") => (e.datasheet ? h("a", { href: e.datasheet, target: "_blank", rel: "noopener noreferrer", class: cls }, ["Datasheet ↗"]) : h("span", {}, []));
  const body = [h("p", { class: "part-modelled" }, [originText(e)])];
  if (e.differs) body.push(h("p", { class: "part-differs" }, [h("strong", {}, ["How it differs: "]), e.differs]));
  if (readingsText(e)) body.push(h("p", { class: "part-readings" }, [readingsText(e)]));
  if (e.note) body.push(h("p", { class: "part-note" }, [e.note]));
  const actions = [];
  if (e.characteristics) {
    const open = h("button", { type: "button", class: "part-characteristics", "data-characteristics": e.id }, ["Characteristics"]);
    open.addEventListener("click", () => openCharacteristics(e.id, { over: true }));
    actions.push(open);
  }
  if (e.datasheet) actions.push(sheetLink("part-sheet part-datasheet")); // beside Characteristics; the row's own stays on top
  if (remove && e.origin === "user") {
    const del = h("button", { type: "button", class: "part-delete", "data-delete": e.id }, ["Delete\u2026"]);
    del.addEventListener("click", () => remove(e));
    actions.push(del);
  }
  if (actions.length) body.push(h("p", { class: "part-actions" }, actions));
  if (e.package) body.push(h("p", { class: "hint-text" }, [`Package and pin numbers: ${e.package}.`]));
  const fold = [];
  if (e.figure) fold.push(h("p", { class: "part-figure" }, [`From the sheet: ${e.figure}.`]));
  if (e.method) fold.push(h("p", { class: "part-method" }, [`How: ${e.method}`]));
  if (e.fit_note) fold.push(h("p", { class: "part-fit-note" }, [e.fit_note]));
  fold.push(h("p", {}, [checksText(e)]));
  if (e.unchecked.length) fold.push(h("ul", { class: "part-unchecked" }, e.unchecked.map((u) => h("li", {}, [h("strong", {}, [`${u.name}: `]), u.note]))));
  body.push(h("details", { class: "part-fit" }, [h("summary", {}, [foldName(e)]), ...fold]));
  const link = sheetLink();
  return h("details", { class: "part-entry", "data-part": e.id }, [
    h("summary", {}, [
      h("span", { class: "part-id" }, [e.id]),
      h("span", { class: "part-desc" }, [e.description]),
      h("span", { class: `part-origin origin-${e.origin}` }, [ORIGIN_TAGS[e.origin]]),
      link,
    ]),
    h("div", { class: "part-body" }, body),
  ]);
}

/**
 * Tools → Parts and datasheets (9c): every model the app knows, by type; *Not here?* opens
 * Add a model's search of the KiCad-Spice-Library with what was typed in Find (K3).
 * A model you added has Delete… (D-506): `deleting` opens its sheet over this one, and
 * calls back once it's gone so its row goes too.
 * @param {(query: string) => void} searchKicad
 * @param {((e: import("./parts.js").PartEntry, gone: () => void) => void) | null} [deleting]
 */
export async function partsSheet(searchKicad, deleting = null) {
  /** @type {import("./parts.js").PartEntry[]} */
  const entries = await getJson("api/models/catalogue");
  const search = /** @type {HTMLInputElement} */ (h("input", { id: "parts-search", type: "search", autocomplete: "off", spellcheck: "false", placeholder: "e.g. 2N5089, germanium, op-amp" }));
  const list = h("div", { class: "parts-list", id: "parts-list" });
  // toggles, all on to start: each shows or hides its kind of part (9c)
  const filters = Object.entries(SHOWS).map(([key, [label]]) => {
    const b = h("button", { type: "button", "data-show": key, "aria-pressed": "true" }, [label]);
    b.addEventListener("click", () => {
      b.setAttribute("aria-pressed", String(b.getAttribute("aria-pressed") !== "true"));
      show();
    });
    return b;
  });
  /** @param {import("./parts.js").PartEntry} e */
  const remove = deleting
    ? (e) =>
        deleting(e, () => {
          entries.splice(entries.indexOf(e), 1);
          show();
          search.focus(); // its row, and the Delete… button focus went back to, are gone
        })
    : null;
  const show = () => {
    const on = filters.filter((b) => b.getAttribute("aria-pressed") === "true").map((b) => /** @type {string} */ (b.dataset.show));
    const groups = partGroups(entries, search.value, on);
    list.replaceChildren(
      ...(groups.length ? [] : [h("p", {}, [on.length ? "No part matches that." : "Turn on Yours or Stock to see parts."])]),
      ...groups.flatMap((g) => [h("h3", {}, [`${g.name} · ${g.entries.length}`]), ...g.entries.map((e) => partEntry(e, remove))]),
    );
  };
  search.addEventListener("input", show);
  show();
  const kicad = h("button", { type: "button", class: "link-button", id: "parts-kicad" }, ["Search the KiCad-Spice-Library"]);
  kicad.addEventListener("click", () => searchKicad(search.value.trim()));
  sheet({
    title: "Parts and datasheets",
    id: "parts-datasheets",
    wide: true,
    body: [
      h("p", {}, ["Every part model Solum Builder simulates with, and where each came from. Open one for what its datasheet covers. Any SPICE model, such as a part from LTspice's library or a maker's site, can be added with Tools → Add a model."]),
      h("div", { class: "form-row parts-find" }, [h("label", { for: "parts-search" }, ["Find"]), search, h("span", { class: "segmented", role: "group", "aria-label": "Show" }, filters)]),
      h("p", { class: "hint-text parts-kicad" }, ["Not here? ", kicad]),
      list,
    ],
  });
  search.focus();
}
