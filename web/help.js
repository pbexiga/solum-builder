/**
 * Help menu pages (DOM, D-095): Documentation (the user guide's pages in a large window,
 * D-290), Choosing capacitors (from the capacitor guide the server
 * serves, the same text as the inspector's hints), Resistor colour code (the chart, from
 * the server's colour table), Ohm's law and LED resistors (D-421), Pot tapers (D-422), Loading (D-424), Hot keys and About. Also the resistor drawing the Tools calculator uses.
 */

import { getJson } from "./api.js";
import { sheet } from "./editor/form.js";
import { hotkeyGroups } from "./editor/keys.js";
import { h } from "./panels.js";
import { linePlot } from "./plots.js";
import { asker, inputRow } from "./tools.js";

const SVG = "http://www.w3.org/2000/svg";

/**
 * Help → Documentation and Help → Formulas (D-290): the user guide in a large window. The
 * pages are the server's (`/manual/<page>`, each with the page list and a search box), so
 * the window only frames them; the pop-out button (an icon: the Mac app has no tabs to
 * name, D-312) shows the page it is on in a tab of its own, or in the Mac app outside
 * its window. Escape closes it from inside the page too.
 * @param {string} [page] the page to open on (the first page when left out)
 * @param {{over?: boolean}} [opts] `over`: opened from another sheet (Add a model's link),
 *   which it opens over and closing goes back to
 */
export function manualSheet(page = "", { over = false } = {}) {
  const frame = /** @type {HTMLIFrameElement} */ (h("iframe", { class: "manual-frame", src: `manual/${page}`, title: "Solum Builder guide" }));
  // shown once its page has drawn: an empty frame is painted white over a dark theme (D-333)
  frame.addEventListener("load", () => frame.classList.add("loaded"), { once: true });
  // a link, not `window.open`: the Mac app's window hands a clicked link to the default
  // browser, and has nowhere to put a window opened by script (D-325)
  const popOut = /** @type {HTMLAnchorElement} */ (h("a", { id: "manual-pop-out", class: "button icon-button", href: frame.src, target: "_blank", rel: "noopener", title: "Open this page in its own tab or window", "aria-label": "Open this page in its own tab or window" }, [popOutIcon()]));
  const onPage = () => (popOut.href = frame.contentWindow?.location.href ?? frame.src); // the page shown now
  for (const type of ["pointerdown", "focus", "click", "auxclick"]) popOut.addEventListener(type, onPage);
  const { close } = sheet({ title: "Documentation", id: "manual", wide: true, over, head: [popOut], body: [frame] });
  const onMessage = (/** @type {MessageEvent} */ e) => {
    if (!frame.isConnected) return window.removeEventListener("message", onMessage);
    if (e.source === frame.contentWindow && e.data === "manual-close") close();
  };
  window.addEventListener("message", onMessage);
}

/** The open-externally mark: a square with an arrow leaving its top right corner. */
export function popOutIcon() {
  const svg = document.createElementNS(SVG, "svg");
  for (const [k, v] of Object.entries({ viewBox: "0 0 16 16", width: "14", height: "14", fill: "none", stroke: "currentColor", "stroke-width": "1.5", "stroke-linecap": "round", "stroke-linejoin": "round", "aria-hidden": "true" })) svg.setAttribute(k, v);
  const path = document.createElementNS(SVG, "path");
  path.setAttribute("d", "M6.5 3.5h-3v9h9v-3M9.5 2.5h4v4M13.5 2.5l-6 6");
  svg.append(path);
  return svg;
}

/** Help → Choosing capacitors. */
export async function capacitorSheet() {
  const guide = await getJson("api/guides/capacitors");
  const rows = guide.kinds.map((/** @type {any} */ k) =>
    h("tr", { "data-kind": k.kind }, [
      h("td", {}, [k.name]),
      h("td", { class: "values" }, [k.values]),
      h("td", {}, [k.use]),
      h("td", {}, [k.watch]),
    ]),
  );
  sheet({
    title: guide.title,
    id: "capacitor-guide",
    wide: true,
    body: [
      h("p", {}, [guide.intro]),
      h("table", {}, [
        h("thead", {}, [h("tr", {}, ["Kind", "Typical values", "Use it for", "Watch out for"].map((t) => h("th", {}, [t])))]),
        h("tbody", {}, rows),
      ]),
    ],
  });
}

/**
 * A resistor drawn with its bands; with `labels`, each band is named above and read out
 * below (the Help chart's examples).
 * @param {string[]} colours left to right, tolerance last
 * @param {Array<[string, string]>} [labels] per band: [what it is, what it says]
 */
export function resistorDrawing(colours, labels) {
  const svg = document.createElementNS(SVG, "svg");
  const top = labels ? 18 : 0;
  svg.setAttribute("viewBox", `0 0 260 ${60 + (labels ? 36 : 0)}`);
  svg.setAttribute("class", "resistor-drawing");
  svg.setAttribute("role", "img");
  svg.setAttribute("aria-label", `Bands: ${colours.join(", ")}`);
  const add = (/** @type {string} */ tag, /** @type {Record<string, string>} */ attrs, /** @type {string} */ text = "") => {
    const el = document.createElementNS(SVG, tag);
    for (const [k, v] of Object.entries(attrs)) el.setAttribute(k, v);
    if (text) el.textContent = text;
    svg.append(el);
    return el;
  };
  add("line", { x1: "0", y1: String(top + 30), x2: "260", y2: String(top + 30), class: "lead" });
  add("rect", { x: "50", y: String(top + 10), width: "160", height: "40", rx: "14", class: "body" });
  // the value bands bunch at the left; the tolerance band sits apart at the right
  const xs = [...colours.slice(0, -1).map((_, i) => 72 + i * 22), 182];
  colours.forEach((c, i) => {
    add("rect", { x: String(xs[i]), y: String(top + 10), width: "11", height: "40", fill: `var(--band-${c})`, "data-band": c });
    if (!labels) return;
    const [role, says] = labels[i];
    const x = String(xs[i] + 5.5);
    add("text", { x, y: "12", class: "band-role" }, role);
    add("text", { x, y: String(top + 68), class: "band-says" }, says);
  });
  return svg;
}

/** One chart row's tolerance: "±1 % (F)", or blank. @param {any} c */
const toleranceText = (c) => (c.tolerance === null ? "" : `±${c.tolerance} %${c.letter ? ` (${c.letter})` : ""}`);

/**
 * An example resistor from the chart, its bands labelled.
 * @param {any} example {bands, short, tolerance} @param {Map<string, any>} byName
 */
function exampleResistor(example, byName) {
  const n = example.bands.length;
  const nth = ["1st", "2nd", "3rd"];
  const labels = /** @type {Array<[string, string]>} */ (example.bands.map((/** @type {string} */ b, /** @type {number} */ i) => {
    const c = byName.get(b);
    if (i < n - 2) return [nth[i], String(c.digit)];
    if (i === n - 2) return ["mult.", c.times];
    return ["tol.", toleranceText(c)];
  }));
  return h("figure", { class: "band-example", "data-bands": String(n) }, [
    h("figcaption", {}, [`${n} bands: ${example.short}Ω ±${example.tolerance} %`]),
    resistorDrawing(example.bands, labels),
  ]);
}

/** The colour chart: one row per colour, painted that colour. @param {any[]} colours */
function colourChart(colours) {
  const heads = ["Colour", "1st band", "2nd band", "3rd band", "Multiplier", "Tolerance"];
  return h("table", { class: "colour-chart" }, [
    h("thead", {}, [h("tr", {}, heads.map((t) => h("th", {}, [t])))]),
    h("tbody", {}, colours.map((c) => {
      const digit = c.digit === null ? "" : String(c.digit);
      return h("tr", { "data-colour": c.name, style: `background: var(--band-${c.name})` }, [
        h("th", {}, [c.name]), h("td", {}, [digit]), h("td", {}, [digit]), h("td", {}, [digit]),
        h("td", {}, [c.times]), h("td", {}, [toleranceText(c)]),
      ]);
    })),
  ]);
}

/** How values are written: R, k and M in place of the decimal point (IEC 60062's RKM code). */
function writingValues() {
  const examples = [
    ["0R47", "0.47 Ω"], ["4R7", "4.7 Ω"], ["470R", "470 Ω (R alone just says ohms)"],
    ["1k", "1 kΩ = 1 000 Ω"], ["4k7", "4.7 kΩ = 4 700 Ω"], ["47k", "47 kΩ"],
    ["4k1", "4.1 kΩ: written correctly, but not a value you can buy (see below)"],
    ["1M", "1 MΩ = 1 000 000 Ω"], ["2M2", "2.2 MΩ"],
    ["100p", "100 pF"], ["4n7", "4.7 nF"], ["2u2", "2.2 µF (u stands in for µ)"],
  ];
  return [
    h("h3", {}, ["Writing values: R, k and M"]),
    h("p", {}, ["On schematics the letter goes where the decimal point would be, and says the multiplier: R is ohms (×1), k is thousands, M is millions. Capacitors do the same with p, n and µ (or u). A printed decimal point can vanish in a photocopy or a small font; a letter can't, so 4k7 can't be misread as 47k. A tolerance letter may follow: 4k7J is 4k7 ±5 %."]),
    h("table", {}, [h("tbody", {}, examples.map(([w, m]) => h("tr", {}, [h("td", {}, [h("code", {}, [w])]), h("td", {}, [m])])))]),
    h("p", {}, ["Upper or lower case k both work (4K7 is 4k7). M and m don't: M is mega and m is milli, so 1M is a million ohms and 1m a thousandth. Solum Builder reads 4k7, 4.7k, 4700 and 4.7 kΩ as the same value."]),
    h("h3", {}, ["Standard values"]),
    h("p", {}, ["Resistors are made in series of preferred values, the same steps in every decade. E12 (±10 %): 10, 12, 15, 18, 22, 27, 33, 39, 47, 56, 68, 82. E24 (±5 %) adds 11, 13, 16, 20, 24, 30, 36, 43, 51, 62, 75, 91. E96 (±1 %, 5-band parts) has 96 steps. A value like 4k1 is in none of them: use 3k9 or 4k3 (E24), or 4k02 or 4k12 (E96). Tools → Resistor colour code shows the nearest standard values of any value."]),
  ];
}

/** Help → Resistor colour code: the chart, two examples, and how values are written. */
export async function resistorGuideSheet() {
  const { colours, examples } = await getJson("api/tools");
  const byName = new Map(colours.map((/** @type {any} */ c) => [c.name, c]));
  sheet({
    title: "Resistor colour code and values",
    id: "resistor-guide",
    wide: true,
    body: [
      h("p", {}, ["Read from the end where the bands bunch together; the tolerance band (often gold, or brown on 1 % parts) sits apart at the other end. 4 bands: two digits, a multiplier, tolerance. 5 bands: three digits, a multiplier, tolerance (the 3rd band column is for 5-band parts). The rarer multipliers and tolerances are real, just seldom seen on pedal parts."]),
      h("div", { class: "band-examples" }, examples.map((/** @type {any} */ e) => exampleResistor(e, byName))),
      colourChart(colours),
      ...writingValues(),
    ],
  });
}

/**
 * Help → Ohm's law (D-421): what voltage, current and resistance are, V = I × R and its
 * two other ways round, power, and where it shows up in a pedal; simple, for learning.
 */
export function ohmsLawSheet() {
  const sum = (/** @type {string} */ text) => h("p", { class: "values" }, [text]);
  sheet({
    title: "Ohm's law",
    id: "ohms-law",
    wide: true,
    body: [
      h("p", {}, ["Ohm's law links the three things in any circuit:"]),
      h("ul", {}, [
        h("li", {}, [h("strong", {}, ["Voltage"]), " (V, in volts): the push. A 9 V battery pushes harder than a 1.5 V one."]),
        h("li", {}, [h("strong", {}, ["Current"]), " (I, in amps): how much electricity flows. In a pedal it's small, so it's counted in milliamps (mA), thousandths of an amp: 2m is 2 mA."]),
        h("li", {}, [h("strong", {}, ["Resistance"]), " (R, in ohms, Ω): how much a part holds the flow back. That's what a resistor does. 4k7 is 4,700 Ω."]),
      ]),
      h("h3", {}, ["The law"]),
      sum("V = I × R"),
      h("p", {}, ["The same sum, turned round to find whichever one you're missing:"]),
      sum("I = V / R    and    R = V / I"),
      h("p", {}, ["More push gives more current; more resistance gives less."]),
      h("h3", {}, ["An example"]),
      h("p", {}, ["A 4k7 resistor across a 9 V battery:"]),
      sum("I = 9 V / 4700 Ω = 0.0019 A = 1.9 mA"),
      h("p", {}, ["Double the resistor to 9k4 and the current halves, to about 0.95 mA. Double the battery to 18 V and the current doubles, to 3.8 mA."]),
      h("h3", {}, ["Power: the heat"]),
      h("p", {}, ["The current through a resistor turns into heat. How much, in watts:"]),
      sum("P = V × I"),
      h("p", {}, ["The 4k7 on 9 V: 9 × 0.0019 = 0.017 W (17 mW). An ordinary resistor is rated ¼ W (0.25 W), so that's nothing. It matters only when the resistance is small: 100 Ω across 9 V passes 90 mA and makes 0.81 W, enough to burn a ¼ W resistor."]),
      h("h3", {}, ["Only the voltage across the resistor counts"]),
      h("p", {}, ["Use the voltage across the resistor itself, not the whole supply. An LED keeps about 1.8 V (red) to 2.7 V (blue) across itself, so with one in series a 4k7 on 9 V gets only 9 − 1.8 = 7.2 V: 7.2 / 4700 = 1.5 mA. Help → LED resistors has a chart."]),
      h("h3", {}, ["Where it shows up in a pedal"]),
      h("ul", {}, [
        h("li", {}, ["Picking an LED's resistor, as above."]),
        h("li", {}, ["A voltage divider: two resistors from 9 V to ground share the current, so each takes part of the voltage: the 4.5 V bias many pedals use (Tools → Calculators → Voltage divider)."]),
        h("li", {}, ["A resistor in the power line drops I × R: 100 Ω with 20 mA through it drops 2 V, so the circuit gets 7 V."]),
        h("li", {}, ["How much a pedal draws from its battery: its current, in mA."]),
      ]),
      h("p", {}, ["Tools → Calculators → Ohm's law works these sums for you, with the power and the nearest standard resistor values."]),
    ],
  });
}

/**
 * Help → LED resistors (D-421): the chart first (the current each resistor gives each LED
 * colour on 9 V, from the server's LED models), then suggestions, how the resistor changes
 * the LED, and the sum.
 */
export async function ledResistorSheet() {
  const chart = await getJson("api/guides/led-resistors");
  const red = chart.leds[0];
  const cell = (/** @type {string} */ text) => h("td", { class: "values" }, [text]);
  sheet({
    title: "LED resistors",
    id: "led-resistors",
    wide: true,
    body: [
      h("p", {}, ["An LED always needs a resistor in series. The resistor sets the current, and the current sets how bright the LED is. Without one, the LED takes all the current the supply can give and burns out."]),
      h("h3", {}, [`The current each resistor gives, on ${chart.supply}`]),
      h("table", { id: "led-chart" }, [
        h("thead", {}, [
          h("tr", {}, [h("th", {}, ["Resistor"]), ...chart.leds.map((/** @type {any} */ l) => h("th", {}, [l.name]))]),
          h("tr", { class: "hint-text" }, [h("th", {}, ["LED drops"]), ...chart.leds.map((/** @type {any} */ l) => cell(l.volts))]),
        ]),
        h("tbody", {}, chart.rows.map((/** @type {any} */ row) => h("tr", {}, [h("th", {}, [row.resistor]), ...row.amps.map(cell)]))),
      ]),
      h("p", { class: "hint-text" }, ["Worked out from Solum Builder's models of Kingbright's 5 mm LEDs, each fitted to its datasheet. mA is milliamps, thousandths of an amp."]),
      h("h3", {}, ["Suggestions"]),
      h("ul", {}, [
        h("li", {}, ["Start with 4k7, about 1.5 mA: a modern LED is clearly lit at that."]),
        h("li", {}, ["Too bright, which blue and white often are in a dim room: go up, to 10k or 22k."]),
        h("li", {}, ["Hard to see in daylight: go down, to 2k2."]),
        h("li", {}, ["On 18 V there's about twice the voltage across the resistor: use about twice the value for the same current."]),
      ]),
      h("h3", {}, ["How the resistor changes the LED"]),
      h("ul", {}, [
        h("li", {}, ["A bigger resistor lets less current through, so the LED is dimmer. LED datasheets show the brightness rising in step with the current: half the current, about half as bright."]),
        h("li", {}, ["Less current also means a longer battery life."]),
        h("li", {}, ["The 20 mA on LED datasheets is the current they're tested at, not what a status light needs: makers sell low-current LEDs for status lights that are specified at 2 mA (Kingbright's WP7113LGD, for one)."]),
        h("li", {}, [`Every current in the chart is far under each LED's maximum (${[...new Set(chart.leds.map((/** @type {any} */ l) => l.max))].join(" or ")}).`]),
      ]),
      h("h3", {}, ["The sum"]),
      h("p", {}, ["An LED keeps about the same voltage across it whatever the current (its forward voltage, the chart's LED drops row). The resistor takes the rest of the supply, so:"]),
      h("p", { class: "values" }, ["I = (Vsupply − Vled) / R    and    R = (Vsupply − Vled) / I"]),
      h("p", {}, [`A red LED on ${chart.supply} with a 4k7: (9 − ${red.volts.replace(" V", "")}) / 4700 = ${chart.rows.find((/** @type {any} */ row) => row.resistor === "4k7").amps[0]}. For 2 mA: (9 − ${red.volts.replace(" V", "")}) / 0.002 = 3.6 kΩ, so a 3k3 or a 3k9. Tools → Calculators → Ohm's law works sums like these.`]),
    ],
  });
}

/**
 * A pot's wiring for Help → Pot tapers (D-422): the track, its lugs and wiper, and the
 * added resistor: from the wiper to lug 1 or lug 3, or across lugs 1 and 3 (a volume
 * control), or across lug 1 and the wiper (a variable resistor, lug 3 unused).
 * @param {"lug1" | "lug3" | "across" | "rheostat"} kind
 */
function potWiring(kind) {
  const svg = document.createElementNS(SVG, "svg");
  svg.setAttribute("viewBox", "0 0 220 150");
  svg.setAttribute("class", "pot-drawing");
  svg.setAttribute("role", "img");
  const add = (/** @type {string} */ tag, /** @type {Record<string, string>} */ attrs, text = "") => {
    const el = document.createElementNS(SVG, tag);
    for (const [k, v] of Object.entries(attrs)) el.setAttribute(k, v);
    if (text) el.textContent = text;
    svg.append(el);
    return el;
  };
  const wire = (/** @type {string} */ d, cls = "wire") => add("path", { d, class: cls });
  const volume = kind !== "rheostat";
  const WIPER = 82; // the wiper's height on the track, a little past half
  add("rect", { x: "52", y: "30", width: "16", height: "90", rx: "2", class: "track" });
  // lug 3 at the top, lug 1 at the bottom, the wiper's arrow from the right
  wire("M60 30 V12");
  wire("M60 120 V138");
  wire(`M112 ${WIPER} H72`);
  add("path", { d: `M70 ${WIPER} l8 -4 v8 z`, class: "arrow" });
  const lugX = kind === "across" ? "76" : "46"; // clear of the resistor drawn on the left
  const anchor = kind === "across" ? "start" : "end";
  add("text", { x: lugX, y: "26", class: "lug", "text-anchor": anchor }, "3");
  add("text", { x: lugX, y: "132", class: "lug", "text-anchor": anchor }, "1");
  add("text", { x: "90", y: String(WIPER - 6), class: "lug" }, "2");
  add("text", { x: "68", y: "10", class: "says" }, volume ? "signal in" : "not used");
  if (volume) {
    wire("M50 138 H70"); // ground
    wire("M54 142 H66");
    wire("M58 146 H62");
    add("text", { x: "74", y: "148", class: "says" }, "ground");
    wire(`M112 ${WIPER} H150`);
    add("text", { x: "154", y: String(WIPER + 4), class: "says" }, "out");
  } else {
    wire("M60 138 H40"); // lug 1 and the wiper go to the circuit
    add("text", { x: "4", y: "134", class: "says" }, "end");
    wire(`M112 ${WIPER} H150`);
    add("text", { x: "154", y: String(WIPER + 4), class: "says" }, "end");
  }
  // the added resistor: on the left from lug 3 to lug 1, else on the right from the wiper
  const x = kind === "across" ? 28 : 112;
  const top = kind === "lug1" || kind === "rheostat" ? WIPER : 12;
  const bottom = kind === "lug3" ? WIPER : 138;
  const mid = (top + bottom) / 2;
  if (kind !== "lug1" && kind !== "rheostat") wire(`M60 12 H${x}`, "wire added");
  if (kind !== "lug3") wire(`M60 138 H${x}`, "wire added");
  wire(`M${x} ${top} V${mid - 14}`, "wire added");
  wire(`M${x} ${mid + 14} V${bottom}`, "wire added");
  add("rect", { x: String(x - 6), y: String(mid - 14), width: "12", height: "28", rx: "1", class: "added-part" });
  if (kind !== "across") add("circle", { cx: "112", cy: String(WIPER), r: "2.5", class: "dot" });
  return svg;
}

/**
 * One of Help → Pot tapers' charts: its curves against rotation, the real pots dashed and
 * the tricks solid (D-422).
 * @param {number[]} rotation @param {Array<{label: string, values: number[]}>} curves
 * @param {string[]} styles one per curve @param {string} yLabel @param {string} unit
 * @param {[number, number]} [yRange]
 */
function taperPlot(rotation, curves, styles, yLabel, unit, yRange) {
  const el = h("div", { class: "taper-plot" });
  const draw = () => linePlot(el, {
    x: rotation,
    series: curves.map((c, i) => ({ label: c.label, style: styles[i], values: c.values })),
  }, {
    xLabel: "how far the knob is turned, %",
    yLabel,
    xRange: [0, 100],
    ...(yRange ? { yRange } : {}),
    height: 240,
    hover: { x: (v) => `${v} % round`, y: (v) => `${v.toFixed(unit === "dB" ? 1 : 0)} ${unit}` },
  });
  return { el, draw };
}

/**
 * Help → Pot tapers (D-422): what a taper is; making a 500k pot act as a 250k, wired
 * either way, common swaps (from the server) and whether dropping the value changes the
 * taper; what a taper does to a volume knob (its level in dB, from the server's pot
 * model) and the resistor that gives a linear pot an audio feel, why it works and its
 * catch; the same for a gain or tone knob; the sums.
 */
export async function potTaperSheet() {
  const chart = await getJson("api/guides/pot-tapers");
  const [linear, audio, , fake, reverse] = chart.volume;
  const across = chart.resistor[1];
  const at = (/** @type {{values: number[]}} */ curve, /** @type {number} */ percent) =>
    curve.values[chart.rotation.indexOf(percent)];
  const dB = (/** @type {{values: number[]}} */ curve, /** @type {number} */ percent) =>
    `${Math.round(at(curve, percent)).toString().replace("-", "−")} dB`;
  const steps = (/** @type {{values: number[]}} */ curve) => [10, 24, 50, 76, 90].map((p) => dB(curve, p)).join(", ");
  const volume = taperPlot(chart.rotation, chart.volume, ["input", "expected", "snapshot", "current", "pinned"], "level, dB", "dB", [chart.floor, 0]);
  const resistor = taperPlot(chart.rotation, chart.resistor, ["input", "current", "snapshot", "expected"], "resistance, kΩ", "kΩ");
  const sum = (/** @type {string} */ text) => h("p", { class: "values" }, [text]);
  const figure = (/** @type {"lug1" | "lug3" | "across" | "rheostat"} */ kind, /** @type {string} */ caption) =>
    h("figure", { class: "pot-wiring" }, [potWiring(kind), h("figcaption", {}, [caption])]);
  const swap = potSwapForm();
  sheet({
    title: "Pot tapers",
    id: "pot-tapers",
    wide: true,
    body: [
      h("p", {}, ["A pot is a strip of resistance (the track) with a contact that slides along it as you turn the knob (the wiper). Lug 1 and lug 3 are the track's two ends, lug 2 is the wiper. Turned fully anticlockwise, the wiper sits at lug 1."]),
      h("p", {}, ["The ", h("strong", {}, ["taper"]), " is how the resistance from lug 1 to the wiper grows as you turn: evenly on a ", h("strong", {}, ["linear"]), " pot (B), slowly at first and then fast on an ", h("strong", {}, ["audio"]), " pot (A, or log), and fast at first then slowly on a ", h("strong", {}, ["reverse audio"]), " pot (C)."]),

      h("h3", {}, ["Making a 500k pot act as a 250k"]),
      h("p", {}, ["Put a 500k resistor beside the pot, not in series with it: in series it would only add. Where it goes depends on how the pot is wired."]),
      h("div", { class: "pot-wirings" }, [
        figure("across", "A volume control: 500k from lug 1 to lug 3"),
        figure("rheostat", "A variable resistor: 500k from lug 1 to the wiper"),
      ]),
      h("p", {}, [h("strong", {}, ["A volume control"]), " (all three lugs used): the resistor goes across the whole track, lug 1 to lug 3. The stage before now sees 500k beside 500k = 250k, as it would a 250k pot, and the knob turns exactly as before: the share of the signal at each setting doesn't depend on the pot's value. So it sounds as a 250k pot does. After a guitar's pickups that's the difference you'd expect: the lower load takes a little treble off, so a 250k sounds slightly darker than a 500k."]),
      h("p", {}, [h("strong", {}, ["A variable resistor"]), " (the wiper and one end, as in a gain or tone control): the resistor goes across the two lugs used. The most it reaches is now 250k, but the knob feels different: halfway round it's at ", `${Math.round(at(across, 50))}k`, ", where a 250k linear pot is at 125k. Most of the change happens in the first half of the turn. See ", h("em", {}, ["As a variable resistor"]), " below."]),

      h("h3", {}, ["Work out the resistor"]),
      swap.form,
      h("details", { class: "pot-swaps" }, [
        h("summary", {}, ["Common swaps"]),
        h("table", { id: "pot-swaps" }, [
          h("thead", {}, [h("tr", {}, ["Pot you have", "Value you want", "Resistor beside it", "Gives", "Halfway round, as a variable resistor"].map((t) => h("th", {}, [t])))]),
          h("tbody", {}, chart.swaps.map((/** @type {any} */ r) => h("tr", {}, [r.pot, r.wanted, r.resistor, r.gives, r.halfway].map((t) => h("td", {}, [t]))))),
        ]),
        h("p", { class: "hint-text" }, ["The nearest standard (E12) resistor to the exact one. The last column is how far up its new range a linear pot is when the knob is halfway round: a plain pot is at 50 %."]),
      ]),

      h("h3", {}, ["Does dropping the value change the taper?"]),
      h("p", {}, [h("strong", {}, ["As a volume control, no."]), " The resistor across lugs 1 and 3 sits beside the whole track, not beside part of it. The wiper still splits the track in the same proportion at every setting, so the share of the signal, and the knob's feel, stay as they were. Only what the stage before sees changes."]),
      h("p", {}, [h("strong", {}, ["As a variable resistor, yes."]), " There the resistor sits beside only the part of the track in use, and how much it pulls that part down depends on how big the part is. Turned a little way, the part is small and the resistor hardly touches it; turned far, the part is large and the resistor pulls it down a lot. So the resistance rises quickly at first and flattens out towards the top: the taper bends towards reverse audio. The further you drop the value, the more it bends. Halving a pot puts the knob at two thirds of its range by halfway round; dropping it to a fifth, at over four fifths. Halving is usually fine; dropping much further makes the top half of the knob do little."]),

      h("h3", {}, ["What the taper does to a volume knob"]),
      h("p", {}, ["The chart shows how loud the signal is at each setting, in dB below full: −6 dB is half the signal, −20 dB a tenth. Our ears judge loudness in steps like these, not in plain fractions, which is why the taper matters."]),
      volume.el,
      h("ul", {}, [
        h("li", {}, [h("strong", {}, ["Linear:"]), ` ${dB(linear, 10)} a tenth of the way round and ${dB(linear, 50)} at halfway, so the whole second half adds only ${Math.round(-at(linear, 50))} dB. The volume jumps up at the start and the top half of the knob seems to do little.`]),
        h("li", {}, [h("strong", {}, ["Audio:"]), ` ${dB(audio, 50)} at halfway, and the second half brings up the rest. The loudness rises through the whole turn.`]),
        h("li", {}, [h("strong", {}, ["Linear with a resistor from the wiper to lug 1"]), ` (a quarter of the pot's value): ${steps(fake)} at 10, 24, 50, 76 and 90 % round. Steady steps all the way: an audio feel from a linear pot.`]),
        h("li", {}, [h("strong", {}, ["Linear with a resistor from the wiper to lug 3:"]), ` already ${dB(reverse, 50)} at halfway, close to full. Rarely wanted for volume; reverse audio pots turn up in some speed and bias controls.`]),
      ]),
      h("p", { class: "hint-text" }, ["The real pots are dashed. The resistor is a quarter of the pot's value: 25k on a 100k, 125k on a 500k."]),
      h("div", { class: "pot-wirings" }, [
        figure("lug1", "Wiper to lug 1: an audio feel"),
        figure("lug3", "Wiper to lug 3: a reverse audio feel"),
      ]),
      h("h3", {}, ["Why the resistor from the wiper to lug 1 works"]),
      h("p", {}, ["It sits beside the part of the track below the wiper, and two resistances side by side make less than either, so it pulls that part down. Turned a little way, that part is small and the resistor hardly changes it. Further round, that part grows, the resistor pulls it down harder, and the level stays well under a plain linear pot's. Near the end the part above the wiper shrinks to nothing, so the level catches up to full at the top. Slow at first, then fast: an audio pot's curve."]),
      h("p", {}, ["A smaller resistor bends the curve more. A quarter to a fifth of the pot's value is close to an audio pot; about half the value gives something between linear and audio."]),
      h("p", {}, [h("strong", {}, ["The catch:"]), " the resistor also loads whatever drives the pot. Turned up full, the stage before sees only a fifth of the pot's value: a 500k with a 125k from the wiper to lug 1 looks like 100k. That's fine after an op-amp or a buffer, but straight after a guitar's pickups it would take off treble, so there use a real audio pot."]),

      h("h3", {}, ["As a variable resistor"]),
      h("p", {}, ["With a resistor across lug 1 and the wiper, as in the 500k → 250k trick above, the resistance rises quickly at first and flattens towards the end, for the same reason: the resistor pulls the larger settings down the most."]),
      resistor.el,
      h("ul", {}, [
        h("li", {}, ["In a gain control, most of the gain comes in the first half of the turn; the top half adds less."]),
        h("li", {}, ["In a tone control, the sweep bunches up at the start of the turn."]),
        h("li", {}, ["Wired this way no resistor gives an audio feel: the curve only ever bends the other way. For that, use an audio pot."]),
        h("li", {}, ["A resistor in series instead adds its value at every setting, so the knob never reaches zero: a minimum, for a gain that should never go fully off."]),
      ]),

      h("h3", {}, ["The sums"]),
      h("p", {}, ["Two resistances side by side (in parallel):"]),
      sum("R = (R1 × R2) / (R1 + R2)"),
      h("p", {}, ["As a volume control, with Rlow the part of the track below the wiper (beside the resistor) and Rhigh the part above:"]),
      sum("share of the signal = Rlow / (Rlow + Rhigh)    level = 20 × log10(share) dB"),
      h("p", {}, ["A linear 100k halfway round, with a 25k from the wiper to lug 1: Rlow is 50k beside 25k = 16.7k, Rhigh is 50k, so the share is 16.7 / 66.7 = 0.25, −12 dB. A plain linear pot gives 0.5, −6 dB."]),
      h("p", { class: "hint-text" }, ["The curves come from Solum Builder's pot model, the one the simulator uses. The tapering resistor is described in R.G. Keen's ", link("http://www.geofex.com/Article_Folders/potsecrets/potscret.htm", "The Secret Life of Pots"), " (GEOFEX)."]),
    ],
  });
  volume.draw();
  resistor.draw();
  swap.ask();
}

/**
 * Help → Pot tapers' swap form (D-422): the pot you have and the value you want, the
 * resistor that makes one act as the other from the server, and where it goes either way.
 */
function potSwapForm() {
  const pot = inputRow("swap-pot", "Pot you have", "e.g. 500k");
  const wanted = inputRow("swap-wanted", "Value you want", "e.g. 250k");
  pot.input.value = "500k";
  wanted.input.value = "250k";
  const error = h("p", { class: "error", role: "alert", hidden: "" });
  const answer = h("div", { class: "tool-result", id: "swap-answer" });
  const typed = (/** @type {HTMLInputElement} */ input) => encodeURIComponent(input.value.trim());
  const ask = asker(error, () => `api/tools/pot-swap?pot=${typed(pot.input)}&wanted=${typed(wanted.input)}`, (body) => {
    answer.replaceChildren(
      h("h3", { id: "swap-resistor" }, [`A ${body.resistor} resistor, giving ${body.gives}`]),
      h("p", { class: "values" }, [body.working]),
      h("ul", {}, [
        h("li", {}, [h("strong", {}, ["As a volume control:"]), " across lugs 1 and 3. The knob turns just as before."]),
        h("li", {}, [h("strong", {}, ["As a variable resistor:"]), ` across lug 1 and the wiper. Halfway round it's at ${body.halfway} of its range, where a plain pot is at 50 %.`]),
      ]),
    );
  });
  for (const input of [pot.input, wanted.input]) input.addEventListener("input", ask);
  return { form: h("div", { class: "pot-swap-form" }, [pot.row, wanted.row, error, answer]), ask };
}

/**
 * Help → Loading's drawing (D-424): the stage before as a source behind its output
 * impedance, the next stage's input impedance to ground, and the voltage between them.
 */
function loadingDrawing() {
  const svg = document.createElementNS(SVG, "svg");
  svg.setAttribute("viewBox", "0 0 360 150");
  svg.setAttribute("class", "loading-drawing");
  svg.setAttribute("role", "img");
  svg.setAttribute("aria-label", "The stage before: a source behind its output impedance, into the next stage's input impedance to ground");
  const add = (/** @type {string} */ tag, /** @type {Record<string, string>} */ attrs, text = "") => {
    const el = document.createElementNS(SVG, tag);
    for (const [k, v] of Object.entries(attrs)) el.setAttribute(k, v);
    if (text) el.textContent = text;
    svg.append(el);
    return el;
  };
  const wire = (/** @type {string} */ d) => add("path", { d, class: "wire" });
  add("rect", { x: "8", y: "18", width: "158", height: "116", rx: "6", class: "stage" });
  add("rect", { x: "214", y: "18", width: "138", height: "116", rx: "6", class: "stage" });
  add("text", { x: "16", y: "34", class: "says" }, "the stage before");
  add("text", { x: "222", y: "34", class: "says" }, "the next stage");
  // the source: a circle with a wave in it, its bottom to ground
  add("circle", { cx: "40", cy: "80", r: "14", class: "part" });
  add("path", { d: "M31 80 q4.5 -8 9 0 t9 0", class: "part" });
  wire("M40 66 V52 H76");
  wire("M40 94 V122");
  // Zout in the line, then out to the next stage
  add("rect", { x: "76", y: "45", width: "40", height: "14", rx: "1", class: "part" });
  add("text", { x: "96", y: "76", class: "name", "text-anchor": "middle" }, "Zout");
  wire("M116 52 H270");
  add("circle", { cx: "190", cy: "52", r: "2.5", class: "dot" });
  add("text", { x: "190", y: "44", class: "says", "text-anchor": "middle" }, "what's left");
  // Zin to ground
  wire("M270 52 V64");
  add("rect", { x: "263", y: "64", width: "14", height: "40", rx: "1", class: "part load" });
  add("text", { x: "286", y: "88", class: "name" }, "Zin");
  wire("M270 104 V122");
  wire("M20 122 H340");
  add("text", { x: "180", y: "144", class: "says", "text-anchor": "middle" }, "ground");
  return svg;
}

/**
 * One of Help → Loading's frequency plots (D-424): its curves in dB on a log axis.
 * @param {{freq: number[], freq_text: string[], curves: Array<{label: string, values: number[]}>}} part
 * @param {[number, number]} yRange
 */
function loadingPlot(part, yRange) {
  const styles = ["input", "current", "snapshot", "expected", "pinned"];
  const el = h("div", { class: "taper-plot" });
  const draw = () => linePlot(el, {
    x: part.freq,
    xText: part.freq_text,
    series: part.curves.map((c, i) => ({ label: c.label, style: styles[i], values: c.values })),
  }, {
    log: true,
    xLabel: "frequency",
    yLabel: "level, dB",
    yRange,
    height: 240,
    hover: { x: (v) => `${v}`, y: (v) => `${v.toFixed(1)} dB` },
  });
  return { el, draw };
}

/**
 * Help → Loading (D-424): what loading is and why it matters, then what the next stage
 * does to the one before: a bias divider, a tone stack's 1 MΩ, a pickup into a Fuzz Face,
 * the guitar's own volume knob, a pedal's output into a cable and an amp; the sums. Every
 * figure from the server (the simulator, and the calculators' sums).
 */
export async function loadingSheet() {
  const g = await getJson("api/guides/loading");
  const dB = (/** @type {number} */ v) => `${Math.round(v).toString().replace("-", "−")} dB`;
  const less = (/** @type {number} */ v) => `${Math.abs(v).toFixed(0)} dB`;
  const [tone1M, ...toneLower] = g.tone.curves;
  const [pick1M, pick100k, pick10k, pickFuzz] = g.pickup.curves;
  const [stiff, light] = g.dividers;
  const outHalf = g.outputs[g.outputs.length - 1];
  const cablePf = Math.round(parseFloat(g.cable_pf) * parseFloat(g.output_cable));
  const sum = (/** @type {string} */ text) => h("p", { class: "values" }, [text]);
  const table = (/** @type {string} */ id, /** @type {string[]} */ heads, /** @type {string[][]} */ rows) =>
    h("table", { id }, [
      h("thead", {}, [h("tr", {}, heads.map((t) => h("th", {}, [t])))]),
      h("tbody", {}, rows.map((r) => h("tr", {}, r.map((t, i) => h(i ? "td" : "th", i ? { class: "values" } : {}, [t]))))),
    ]);
  const tone = loadingPlot(g.tone, [-40, 0]);
  const pickup = loadingPlot(g.pickup, [-50, 10]);
  sheet({
    title: "Loading",
    id: "loading",
    wide: true,
    body: [
      h("p", {}, ["Every stage in a pedal hands its signal to the next one: the guitar to the input, one transistor to the next, the tone control to the output, the output to the amp. ", h("strong", {}, ["Loading"]), " is what the next stage does to the one before it, just by being connected."]),

      h("h3", {}, ["What loading is"]),
      h("p", {}, ["No stage is a perfect source. Each behaves as if it had a resistance in series with its output, its ", h("strong", {}, ["output impedance"]), " (Zout). Each stage it feeds draws a little current, as if it were a resistance to ground, its ", h("strong", {}, ["input impedance"]), " (Zin). Together they make a voltage divider: some of the signal is lost across Zout, and only what's left reaches the next stage."]),
      h("figure", { class: "pot-wiring" }, [loadingDrawing(), h("figcaption", {}, ["The stage before and the next one: a divider made of Zout and Zin"])]),
      h("p", {}, ["What matters is how big Zin is next to Zout. The bigger the load is, compared with the source, the less it takes:"]),
      table("loading-ratios", ["Zin, as times Zout", "Signal kept", "Level"], g.ratios.map((/** @type {any} */ r) => [r.ratio, r.kept, r.db])),
      h("p", {}, [h("strong", {}, ["The rule of thumb:"]), ` make the input at least 10 times the output impedance before it. That keeps ${g.ratios.find((/** @type {any} */ r) => r.ratio === "10×").kept} of the signal, a loss of under 1 dB, too little to hear.`]),
      h("p", {}, ["Impedance is the word for resistance that changes with frequency. Resistors don't change, but capacitors, cables and a pickup's coil do. So the loss isn't the same at every frequency, and loading changes the ", h("em", {}, ["tone"]), ", not just the level. That's why it matters so much in a pedal."]),

      h("h3", {}, ["A bias divider sagging under its load"]),
      h("p", {}, ["Two equal resistors from 9 V to ground give 4.5 V in the middle: the bias many pedals use. Whatever the middle feeds sits beside the bottom resistor and pulls it down. The divider's own output impedance is the two resistors side by side:"]),
      table("loading-dividers", ["Divider", "Its Zout", ...stiff.loads.map((/** @type {any} */ l) => `Into ${l.load}`)],
        g.dividers.map((/** @type {any} */ d) => [`${d.top} + ${d.bottom}`, d.source, ...d.loads.map((/** @type {any} */ l) => `${l.middle} (${l.sag} down)`)])),
      h("p", {}, [`The ${stiff.top} pair holds its ${stiff.middle} into ${stiff.loads[1].load}; the ${light.top} pair sags to ${light.loads[1].middle}. A transistor's base, or an op-amp input through a resistor, is such a load: a divider with too high a Zout biases the stage wrong. A lighter divider draws less from the battery, so the trade is current against stiffness. Many op-amp pedals use a 100k pair with a capacitor across the bottom one, and feed each input through a 1M resistor, which the 100k pair barely notices. Tools → Calculators → Voltage divider works out any divider with a load.`]),

      h("h3", {}, ["Why a tone stack wants about 1 MΩ"]),
      h("p", {}, [`A passive tone stack, such as the Big Muff's, is made only of resistors and capacitors, and its output impedance is high: about ${g.tone.zout} at 1 kHz with the Tone knob at noon. Here it is fed from a stiff source into four loads:`]),
      tone.el,
      h("ul", {}, [
        h("li", {}, [`Into ${tone1M.label.replace("into ", "")}, more than 30 times its output impedance, it's at ${dB(tone1M.mid)} at 1 kHz. That loss is the tone stack's own: it's how it shapes the sound.`]),
        ...toneLower.map((/** @type {any} */ c) => h("li", {}, [`${c.label[0].toUpperCase()}${c.label.slice(1)}: ${dB(c.mid)}, another ${less(c.mid - tone1M.mid)} lost to the load.`])),
      ]),
      h("p", {}, ["Every dB lost here has to be made up by the next stage, and making up level adds noise. So a tone stack wants a load much bigger than its own output impedance: a stage with an input of about 1 MΩ (a JFET, an op-amp, or the Big Muff's own recovery stage, which is built for it). A plain transistor stage, or a 10k volume pot, after it would throw away a lot."]),

      h("h3", {}, ["A pickup into the input"]),
      h("p", {}, [`A passive pickup is a coil of thin wire: it has a lot of inductance, so its output impedance climbs with frequency, to tens of kilohms in the treble. Here is the Strat pickup from the guitar input's list, its volume pot full, on ${g.pickup.cable} of cable, into three plain loads and into the Fuzz Face:`]),
      pickup.el,
      h("ul", {}, [
        h("li", {}, [h("strong", {}, [`Into ${pick1M.label.replace("into ", "")}`]), ` (an amp, or a pedal with a high-impedance input): the pickup's resonant peak shows, ${pick1M.top}. That peak is much of what makes a pickup sound bright and lively.`]),
        h("li", {}, [h("strong", {}, [`Into ${pick100k.label.replace("into ", "")}:`]), ` the peak shrinks to ${pick100k.top}. The sound is darker and flatter.`]),
        h("li", {}, [h("strong", {}, [`Into ${pick10k.label.replace("into ", "")}:`]), ` ${pick10k.top}, and ${dB(pick10k.mid)} at 1 kHz. The treble is gone.`]),
        h("li", {}, [h("strong", {}, ["Into the Fuzz Face:"]), ` its input impedance is very low, ${g.pickup.fuzz_zin} at 1 kHz with the Fuzz knob at noon (between ${g.pickup.fuzz_range[0]} and ${g.pickup.fuzz_range[1]} as it turns). The pickup is at ${dB(pickFuzz.mid)} at 1 kHz.`]),
      ]),
      h("p", {}, ["A Fuzz Face is designed around this. The loss is part of its sound, and it's why it cleans up so well when you roll the guitar's volume back: the pot's resistance in front of the low input takes the drive down. Put a buffer in front of it and that goes: it sounds harsher and no longer cleans up. That's why a Fuzz Face is usually first in the chain, straight after the guitar. On the guitar input, ", h("em", {}, ["No pickup (buffered)"]), " is a guitar with a buffer in front."]),

      h("h3", {}, ["The guitar's own output"]),
      h("p", {}, [`The guitar itself is a source with an output impedance: the pickup and its volume pot. The volume pot changes it. Into an amp's 1 MΩ, the same Strat:`]),
      table("loading-guitar", ["Volume", "Output impedance at 1 kHz", "Top end"], g.guitar.map((/** @type {any} */ r) => [r.volume, r.zout, r.top])),
      h("p", {}, ["Turned part way down, the pot's two halves sit in the signal's path, and the output impedance is at its highest. Against the cable's capacitance (" + g.cable_pf + " a metre) that makes a treble cut: the guitar sounds duller turned down a little. A treble bleed capacitor across the volume pot's lugs keeps the treble as you turn down."]),

      h("h3", {}, ["A pedal's output into a cable and an amp"]),
      h("p", {}, [`The same goes for the end of the pedal. Its output drives the cable to the amp, whose capacitance (${g.output_cable} is about ${cablePf} pF) is a load that grows with frequency, and the amp's input, about 1 MΩ.`]),
      table("loading-outputs", ["Output", "Output impedance at 1 kHz", "Level into 1 MΩ", `Treble 3 dB down, on ${g.output_cable} of cable`], g.outputs.map((/** @type {any} */ r) => [r.label, r.zout, r.level, r.corner])),
      h("p", {}, ["An op-amp's output is so low that no cable or amp loads it. A volume pot at the output is the opposite: halfway round its output impedance is high, and a long cable takes some treble. Anything under a few kilohms drives any cable; above about 50k, a long cable starts to be heard. That's what a buffer at the end of a pedalboard is for."]),

      h("h3", {}, ["The sums"]),
      h("p", {}, ["The level at the load, from the divider:"]),
      sum("Vload = Vsource × Zin / (Zin + Zout)    level = 20 × log10(Zin / (Zin + Zout)) dB"),
      h("p", {}, ["10× gives 10 / 11 = 0.91 of the signal: −0.8 dB. Equal impedances give half: −6 dB."]),
      h("p", {}, ["A cable's treble cut, with C the cable's capacitance (about 100 pF a metre):"]),
      sum("f = 1 / (2 × π × Zout × C)"),
      h("p", {}, [`The Fuzz Face's ${outHalf.zout} at Volume half, on ${g.output_cable} of cable (${cablePf} pF): ${outHalf.corner}.`]),
      h("p", {}, ["In your own circuit, View → Impedance in and out shows the input and output impedance at 1 kHz, what the guitar and the amp do to it, and the pickup's peak into it."]),
      h("p", { class: "hint-text" }, ["Every curve and impedance here is from the simulator: the Big Muff tone stack block, the Strat pickup from the guitar input's list (measured by UIUC Physics 406), and the TS808 and Fuzz Face starters as they open. The cable is 100 pF a metre, as on the guitar input."]),
    ],
  });
  tone.draw();
  pickup.draw();
}

/** Help → Hot keys: every shortcut, from the editor's own list (keys.js). */
export function hotkeysSheet() {
  sheet({
    title: "Hot keys",
    id: "hotkeys",
    wide: true,
    body: [
      h("p", {}, ["On a Mac, ⌘ works wherever Ctrl is shown. Keys typed into a box are the box's, not shortcuts."]),
      h("div", { class: "hotkey-groups" }, hotkeyGroups().map((g) => h("section", {}, [
        h("h3", {}, [g.title]),
        h("table", {}, [h("tbody", {}, g.rows.map((r) => h("tr", {}, [h("td", { class: "values" }, [r.keys]), h("td", {}, [r.does])])))]),
      ]))),
    ],
  });
}

/**
 * A link that opens in a new tab.
 * @param {string} href
 * @param {string} text
 */
function link(href, text) {
  return h("a", { href, target: "_blank", rel: "noopener" }, [text]);
}

/** Help → About Solum Builder; `more` adds what the caller has (the update check, D-517). */
const SITE = "https://solumfx.com";
const REPO = "https://github.com/pbexiga/solum-builder";

export async function aboutSheet(more = async () => /** @type {HTMLElement[]} */ ([])) {
  const [health, extra] = await Promise.all([getJson("api/health"), more()]);
  sheet({
    title: "About Solum Builder",
    id: "about",
    body: [
      h("div", { class: "about-head" }, [
        h("div", { class: "about-brand" }, [
          h("img", { class: "about-logo", src: "assets/brand/solum-logo-outlined.svg", alt: "Solum Builder" }),
          link(SITE, "solumfx.com"),
        ]),
        h("div", {}, [
          h("p", {}, ["A circuit simulator for guitar-pedal builders: draw a circuit, probe any point, turn the knobs, check it against plain-English rules, and hear it through an amp model."]),
          h("table", {}, [
            h("tbody", {}, [
              h("tr", {}, [h("td", {}, ["Version"]), h("td", { class: "values" }, [health.version])]),
              h("tr", {}, [h("td", {}, ["Simulator"]), h("td", { class: "values" }, [health.ngspice ? `ngspice ${health.ngspice}` : "not available"])]),
              h("tr", {}, [h("td", {}, ["Source"]), h("td", {}, [link(REPO, "github.com/pbexiga/solum-builder")])]),
            ]),
          ]),
        ]),
      ]),
      h("p", {}, ["Built on ngspice (simulation), uPlot (plots) and the Fahkwang typeface. The classic circuits follow published analyses (",
        link("https://www.electrosmash.com", "ElectroSmash"), ", ", link("https://aionfx.com", "Aion FX"), " and others), each cited in its file."]),
      h("p", { id: "about-copyright" }, ["Copyright © 2026 Pedro Miguel Bexiga. Free software under the ", link(`${REPO}/blob/main/LICENSE`, "AGPL-3.0"), ", with no warranty. ",
        link(`${REPO}/blob/main/TRADEMARKS.md`, "The names and the logo"), " aren't licensed with it."]),
      ...extra,
    ],
  });
}
