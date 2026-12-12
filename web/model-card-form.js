/**
 * Add a model's card form (DOM, D-195, D-441, D-442, D-481, D-501; K2c): one card of a
 * file, yours or the KiCad-Spice-Library's, checked when it's picked as every part type it
 * fits (the server's `part_types`: a `.model` card its own, a `D` card diode and LED, a
 * `.subckt` each type its nodes and contents fit), the one that passes *suggested*; then
 * its rows (a subcircuit's nodes, an op-amp's channels, a MOSFET's channel and package, a
 * triode's socket, ratings and check points), the server's readings, and Add. One form for
 * both tabs of Add a model. The server cleans, wraps and measures
 * (solum/model_import.py); this module lays out the form and what the server answers.
 */

import { postJson } from "./api.js";
import { ask } from "./editor/form.js";
import { h } from "./panels.js";
import { inputRow } from "./tools.js";

/** Part types a card can be added as, in words. */
export const ADD_AS = /** @type {Record<string, string>} */ ({ diode: "Diode", led: "LED", bjt: "Transistor (BJT)", jfet: "JFET", mosfet: "MOSFET", opamp: "Op-amp", triode: "Triode", ota: "OTA", inverter: "CMOS inverter" });
/** A subcircuit part's pins, as the server names them, and in words (op-amps D-195, MOSFETs D-441, transistors, OTAs and inverters D-501). */
const SUBCKT_PINS = /** @type {Record<string, string[][]>} */ ({
  opamp: [["+", "+ (non-inverting in)"], ["-", "− (inverting in)"], ["V+", "V+ (positive supply)"], ["V-", "V− (negative supply)"], ["out", "out"], ["", "not connected"]],
  mosfet: [["D", "D (drain)"], ["G", "G (gate)"], ["S", "S (source)"], ["", "not connected"]],
  triode: [["P", "P (plate)"], ["G", "G (grid)"], ["K", "K (cathode)"], ["", "not connected"]],
  bjt: [["C", "C (collector)"], ["B", "B (base)"], ["E", "E (emitter)"], ["", "not connected"]],
  ota: [["+", "+ (non-inverting in)"], ["-", "− (inverting in)"], ["out", "out"], ["iabc", "bias current in (IABC)"], ["V+", "V+ (positive supply)"], ["V-", "V− (negative supply)"], ["dbias", "diode bias (a dual's)"], ["bufin", "buffer in (a dual's)"], ["bufout", "buffer out (a dual's)"], ["", "not connected"]],
  inverter: [["in", "in"], ["out", "out"], ["V+", "V+ (VDD)"], ["V-", "V− (VSS)"], ["", "not connected"]],
});
/** What the pin rows say about each part's check. */
const PIN_HINT = /** @type {Record<string, string>} */ ({
  opamp: "They start in the usual order (+, −, V+, V−, out); makers' comments often say otherwise. The check wires it as a buffer and tells you if the order looks wrong.",
  mosfet: "They start from the nodes' names or the maker's comment, else drain, gate, source. A node left not connected (a thermal node) is held at 0 V: if the file has a plain three-pin version of the part, pick that one. The check holds it off and tells you if the order looks wrong.",
  triode: "They start from the nodes' names or the maker's comment, else plate, grid, cathode (Koren's order). A fourth or fifth node (a heater's) is held at the cathode. The check runs it at 9 V and tells you if the order looks wrong.",
  bjt: "They start from the nodes' names or the maker's comment (TERMINALS: C B E), else collector, base, emitter. A fourth node (a substrate's) is held at 0 V. The check reads its gain at 1 mA, and again with collector and emitter swapped, and tells you if the order looks wrong.",
  ota: "They start from the nodes' names, or the chip's pin numbers when its nodes are numbered so (an LM13700's), else +, −, out, bias, V+, V−. A dual's half has its diode bias and buffer too: put all nine and choose two to a package. The check runs it at ±15 V with 500 µA bias and tells you if the order looks wrong.",
  inverter: "They start from the nodes' names or the maker's comment (Connections: In Out Vdd Vss), else in, out, V+, V−. It comes six to a package, as a 4049 or 4069. The check ties its input to its output on 9 V, reads its drive at 5 V, and tells you if the order looks wrong.",
});
/** Parts whose guessed pins are folded away, opened to change them (D-442, D-481, D-501). */
const FOLDED = ["mosfet", "triode", "bjt"];
/** How many to a package, per chip that asks (D-501: an inverter is always six). */
const CHANNELS = /** @type {Record<string, string[][]>} */ ({
  opamp: [["1", "one (a single)"], ["2", "two (a dual)"], ["4", "four (a quad)"]],
  ota: [["1", "one (a single)"], ["2", "two (a dual)"]],
});
/** The polarity row per part: its label and its two choices. */
const POLARITY = /** @type {Record<string, string[]>} */ ({ mosfet: ["Channel", "N-channel", "P-channel"], bjt: ["Type", "NPN", "PNP"] });

/**
 * A subcircuit card's pin dropdowns as part `type`, one per node of its `.subckt`,
 * pre-filled with the server's guess, and the maker's comment above the line, which often
 * names them.
 * @param {{name: string, nodes: string[], comment: string, guesses: Record<string, string[]>}} found
 * @param {string} type
 * @param {() => void} changed
 */
function pinRows(found, type, changed) {
  const selects = found.nodes.map((node, i) => {
    const select = /** @type {HTMLSelectElement} */ (h("select", { id: `model-pin-${i}`, "data-node": node }));
    select.replaceChildren(...(SUBCKT_PINS[type] ?? []).map(([value, text]) => new Option(text, value)));
    select.value = found.guesses[type]?.[i] ?? "";
    select.addEventListener("change", changed);
    return select;
  });
  const rows = found.nodes.map((node, i) => h("div", { class: "form-row" }, [h("label", { for: `model-pin-${i}` }, [`Node ${node}`]), selects[i], h("span", { class: "unit" }, [])]));
  const said = found.comment ? [h("p", {}, ["The maker's comment above the .subckt line:"]), h("pre", { class: "model-comment" }, [found.comment])] : [];
  const inner = [h("p", {}, [`Which pin is on each of ${found.name}'s nodes, in the order its .subckt line gives them. ${PIN_HINT[type] ?? ""}`]), ...said, ...rows];
  if (!FOLDED.includes(type)) return { pins: () => selects.map((s) => s.value), open: () => {}, el: h("div", { id: "model-pins" }, inner) };
  // a MOSFET's nodes are nearly always drain, gate, source, a triode's named or Koren's order, a transistor's C B E: folded, opened to change them or when the check refuses the order (D-442, D-481, D-501)
  const summary = h("summary", {}, []);
  const sum = () => (summary.textContent = `Nodes: ${found.nodes.map((n, i) => `${n} ${selects[i].value || "not connected"}`).join(", ")} (change)`);
  sum();
  for (const select of selects) select.addEventListener("change", sum);
  const el = /** @type {HTMLDetailsElement} */ (h("details", { id: "model-pins" }, [summary, ...inner]));
  return { pins: () => selects.map((s) => s.value), open: () => (el.open = true), el };
}

/** @typedef {{sockets: Record<string, string>, ratings: Record<string, string>, caveat: string}} TriodeTerms what the server says a triode is asked (D-481) */

/** A triode's ratings rows: the record's key, the label, the unit. */
const RATING_ROWS = [["va_max", "Max plate voltage", "V"], ["pa_max", "Max plate dissipation", "W"], ["vhk_max", "Max heater–cathode voltage", "V"]];

/** @param {string} id @param {string} label @param {string} unit @param {string} placeholder */
function numberRow(id, label, unit, placeholder) {
  const input = /** @type {HTMLInputElement} */ (h("input", { id, type: "number", step: "any", placeholder }));
  return { input, row: h("div", { class: "form-row" }, [h("label", { for: id }, [label]), input, h("span", { class: "unit" }, [unit])]) };
}

/**
 * A triode's rows (D-481): its socket, its sheet's ratings (optional; the line under them
 * says which rules go silent without them), one check point and an optional second, and
 * the caveat, which names the lowest point checked.
 * @param {TriodeTerms} terms
 * @param {() => void} changed
 */
function triodeRows(terms, changed) {
  const socket = /** @type {HTMLSelectElement} */ (h("select", { id: "model-socket" }));
  socket.replaceChildren(...Object.entries(terms.sockets).map(([value, text]) => new Option(text, value)));
  const ratings = RATING_ROWS.map(([key, label, unit]) => ({ key, ...numberRow(`model-${key.replace("_", "-")}`, label, unit, "from its data sheet") }));
  const unchecked = h("p", { class: "hint-text", id: "model-unchecked" }, []);
  const plate = [numberRow("model-va", "Check at plate", "V", ""), numberRow("model-va2", "and at plate", "V", "optional")];
  const grid = [numberRow("model-vgk", "with grid", "V", ""), numberRow("model-vgk2", "with grid", "V", "optional")];
  const caveat = h("p", { class: "warning", id: "model-caveat" }, []);
  /** @returns {Array<[number, number]>} the check points typed, the second only when both its boxes are */
  const points = () => [0, 1].filter((i) => plate[i].input.value !== "" && grid[i].input.value !== "").map((i) => /** @type {[number, number]} */ ([Number(plate[i].input.value), Number(grid[i].input.value)]));
  const said = () => {
    const missing = ratings.filter((r) => r.input.value === "").map((r) => terms.ratings[r.key]);
    unchecked.textContent = missing.length ? `Optional. Left empty, these say nothing for this tube: ${missing.join("; ")}.` : "All three given: the tube rules check it as they do ours.";
    const low = Math.min(...points().map(([va]) => va));
    caveat.textContent = terms.caveat.replace("{volts}", Number.isFinite(low) ? `${low} V` : "the plate voltage it's checked at");
  };
  for (const input of [...ratings.map((r) => r.input), ...plate.map((r) => r.input), ...grid.map((r) => r.input)]) {
    input.addEventListener("input", () => (said(), changed()));
  }
  socket.addEventListener("change", changed);
  const el = h("div", { id: "model-triode" }, [
    h("div", { class: "form-row" }, [h("label", { for: "model-socket" }, ["Socket and heater"]), socket, h("span", { class: "unit" }, [])]),
    h("p", { class: "hint-text" }, ["Ratings from its data sheet:"]),
    ...ratings.map((r) => r.row),
    unchecked,
    h("p", { class: "hint-text" }, ["Where to check it: the sheet's typical characteristics (cathode at 0 V). The first starts at its family's; add a second for a lower plate voltage the sheet gives."]),
    plate[0].row, grid[0].row, plate[1].row, grid[1].row,
    caveat,
  ]);
  return {
    el,
    /** @param {{point: number[], socket: string}} found */
    fill(found) {
      socket.value = found.socket;
      for (const r of ratings) r.input.value = "";
      [plate[0].input.value, grid[0].input.value] = found.point.map(String);
      plate[1].input.value = grid[1].input.value = "";
      said();
    },
    asked: () => ({ socket: socket.value, points: points(), ratings: Object.fromEntries(ratings.filter((r) => r.input.value !== "").map((r) => [r.key, Number(r.input.value)])) }),
  };
}

/** An added MOSFET's packages (D-442), as the server names them, and in words. */
const PACKAGES = [["", "Choose from its datasheet…"], ["TO-92 (DGS)", "TO-92, legs D G S"], ["TO-92 (SGD)", "TO-92, legs S G D"], ["TO-220 (GDS)", "TO-220, legs G D S"], ["none", "None: not on the board"]];

/** @typedef {{name: string, spice_type: string, part_types: string[], nodes: string[], comment: string, guesses: Record<string, string[]>, polarity: string, package: string, package_said: string, point: number[], socket: string, suggested: string, added: string | null}} FoundCard a card as the server finds it
 *   (`added`: the model it was added as from a file of this name, D-507) */
/** @typedef {{state: "checking"} | {state: "changed"} | {state: "ok", body: any, odd: number} | {state: "refused", message: string}} TypeCheck one part type's check */

/**
 * A type's check in a few words, for its line in the form. DOM-free.
 * @param {TypeCheck | undefined} c @returns {string}
 */
export function verdictText(c) {
  if (!c || c.state === "checking") return "Checking…";
  if (c.state === "changed") return "Changed: check it again";
  if (c.state === "refused") return "✗ Refused";
  return c.odd ? `⚠ ${c.odd === 1 ? "One reading looks" : "Some readings look"} wrong` : "✓ Checks pass";
}

/**
 * A refusal's gist, beside a type not chosen: its first clause (`Wired as a buffer,
 * ca3080's output doesn't follow its input`). DOM-free.
 * @param {string} message @returns {string}
 */
export function refusalGist(message) {
  return message.split(/: |\. | \(/)[0].replace(/\.$/, "");
}

/**
 * The type to suggest: the first (the server's likeliest first) whose check passes with
 * every reading plausible, else the first that passes; none when every one is refused.
 * DOM-free.
 * @param {string[]} types @param {Map<string, TypeCheck>} checks @returns {string | null}
 */
export function suggestedType(types, checks) {
  const passed = types.filter((t) => checks.get(t)?.state === "ok");
  return passed.find((t) => !(/** @type {{odd: number}} */ (checks.get(t)).odd)) ?? passed[0] ?? null;
}

/** @typedef {{text: string, filename: string, collection: string}} CardSource a file (yours, or the collection's, read by the server, D-498) */

/**
 * The form. `load` fills it with a file's cards (`chosen` picked, else the first; a
 * collection's card alone, without the Card row); `goBack`, when given, makes the foot's
 * Back live. The foot's buttons are always there, greyed with no card; Back only where
 * `backShown` says (the KiCad tab, D-504).
 * @param {() => Promise<void>} onAdded refreshes the app's model lists
 * @param {() => void | Promise<void>} spent after Add and its summary's OK: back to where a card is picked (D-507)
 * @param {string} [named] the name a picked card starts with, until one is added: a missing
 *   model's (D-508), so adding it mends every circuit naming it
 */
export function cardForm(onAdded, spent, named = "") {
  const card = /** @type {HTMLSelectElement} */ (h("select", { id: "model-card" }));
  const cardRow = h("div", { class: "form-row" }, [h("label", { for: "model-card" }, ["Card"]), card, h("span", { class: "unit" }, [])]);
  const typesAt = h("div", { id: "model-types" });
  const name = inputRow("model-id", "Name in Solum Builder", "e.g. 2N3904-mine");
  const link = inputRow("model-datasheet", "Datasheet link", "https://… (optional)"); // the parts list's and Characteristics' Datasheet ↗ (D-489)
  link.input.type = "url";
  const channels = /** @type {HTMLSelectElement} */ (h("select", { id: "model-channels" }));
  const channelRow = h("div", { class: "form-row", hidden: "" }, [h("label", { for: "model-channels" }, ["In a package"]), channels, h("span", { class: "unit" }, [])]);
  const polarity = /** @type {HTMLSelectElement} */ (h("select", { id: "model-polarity" }));
  const polarityLabel = h("label", { for: "model-polarity" }, ["Channel"]);
  const polarityRow = h("div", { class: "form-row", hidden: "" }, [polarityLabel, polarity, h("span", { class: "unit" }, [])]);
  const pack = /** @type {HTMLSelectElement} */ (h("select", { id: "model-package" }));
  pack.replaceChildren(...PACKAGES.map(([value, text]) => new Option(text, value)));
  const packSaid = h("p", { class: "hint-text", id: "model-package-said" }, []);
  const packRow = h("div", { hidden: "" }, [h("div", { class: "form-row" }, [h("label", { for: "model-package" }, ["Package"]), pack, h("span", { class: "unit" }, [])]), packSaid]);
  /** @type {ReturnType<typeof triodeRows> | null} */
  let triode = null;
  const triodeAt = h("div", { hidden: "" });
  const pinsAt = h("div", {});
  /** @type {(() => string[]) | null} */
  let pins = null;
  let openPins = () => {};
  const back = /** @type {HTMLButtonElement} */ (h("button", { type: "button", class: "aside", id: "model-back", hidden: "", disabled: "" }, ["Back"]));
  const check = /** @type {HTMLButtonElement} */ (h("button", { type: "button", id: "model-check", disabled: "" }, ["Check again"]));
  const add = /** @type {HTMLButtonElement} */ (h("button", { type: "button", class: "primary", id: "model-add", disabled: "" }, ["Add to my models"]));
  const error = h("p", { class: "error", id: "model-error", role: "alert", hidden: "" });
  const result = h("div", { class: "tool-result", id: "model-result" });
  const choose = h("div", { hidden: "" }, [cardRow, typesAt, channelRow, polarityRow, packRow, pinsAt, triodeAt, name.row, link.row, result]);
  const buttons = h("div", { id: "model-buttons" }, [back, check, add]); // the sheet's foot, always shown: greyed with no card (D-504)
  const shown = (/** @type {boolean} */ on) => {
    choose.hidden = !on;
    check.disabled = !on;
  };
  /** @type {CardSource & {cards: FoundCard[]}} */
  let upload = { text: "", filename: "", collection: "", cards: [] };
  let chosen = ""; // the part type it's being added as
  /** @type {Map<string, TypeCheck>} */
  let checks = new Map();
  let round = 0; // the card's checks: a newer card's drop an older one's late answers
  let edited = false; // the chosen type's rows changed since it was checked
  let picked = false; // the user chose the type: the suggestion doesn't move it
  let own = false; // the chosen type checked by Check again (or added): a late first check doesn't overwrite it
  const fail = (/** @type {unknown} */ err) => {
    error.hidden = false;
    error.textContent = /** @type {Error} */ (err).message;
  };
  const clear = () => {
    add.disabled = true;
    result.replaceChildren();
    error.hidden = true;
  };
  const found = () => upload.cards.find((c) => c.name === card.value);
  /** The chosen type's line, or each type's with its check (a real choice only). */
  const showTypes = () => {
    const types = found()?.part_types ?? [];
    const verdict = (/** @type {string} */ t) => {
      const c = checks.get(t);
      return h("span", { class: `model-verdict ${c?.state ?? "checking"}${c?.state === "ok" && c.odd ? " odd" : ""}` }, [verdictText(c), ...(c?.state === "refused" && t !== chosen ? [`: ${refusalGist(c.message)}`] : [])]);
    };
    if (types.length === 1) {
      typesAt.replaceChildren(h("div", { class: "form-row model-type-line" }, [h("span", { class: "label" }, ["It's a"]), h("span", { id: "model-type" }, [h("b", {}, [ADD_AS[types[0]] ?? types[0]]), " · ", verdict(types[0])]), h("span", { class: "unit" }, [])]));
      return;
    }
    const best = [...checks.values()].some((c) => c.state === "checking") ? null : suggestedType(types, checks);
    typesAt.replaceChildren(
      h("p", {}, [`It's checked as each part it could be:`]),
      h("div", { class: "model-types", role: "radiogroup", "aria-label": "It's a" }, types.map((t) => {
        const radio = /** @type {HTMLInputElement} */ (h("input", { type: "radio", name: "model-as", value: t }));
        radio.checked = t === chosen;
        radio.addEventListener("change", () => {
          picked = true;
          chooseType(t);
        });
        return h("label", { class: `model-type${t === chosen ? " on" : ""}`, "data-type": t }, [radio, h("span", { class: "model-type-name" }, [ADD_AS[t] ?? t, ...(t === best ? [h("span", { class: "model-suggested" }, ["suggested"])] : [])]), verdict(t)]);
      })),
    );
  };
  /** The chosen type's readings, or its refusal (and its rows opened when it's the pins). */
  const showCheck = () => {
    const c = checks.get(chosen);
    clear();
    if (c?.state === "refused") {
      fail(new Error(c.message));
      if (/pin order|node order/.test(c.message)) openPins();
    } else if (c?.state === "ok") {
      readings(c.body);
      add.disabled = false;
    }
  };
  /** @param {any} body the server's check */
  const readings = (body) => {
    const judged = body.checks.filter((/** @type {any} */ c) => !c.starved);
    const starved = body.checks.filter((/** @type {any} */ c) => c.starved); // a triode's at 9 V: shown, not judged (D-481)
    const odd = judged.filter((/** @type {any} */ c) => !c.plausible);
    const rows = (/** @type {any[]} */ cs) => h("table", {}, [h("tbody", {}, cs.map((c) => h("tr", { class: c.plausible || c.starved ? "" : "odd" }, [h("td", {}, [c.name]), h("td", { class: "values" }, [c.text]), h("td", {}, [c.at]), h("td", {}, [c.plausible || c.starved ? "" : "looks wrong"])])))]);
    result.replaceChildren(
      rows(judged),
      ...(odd.length ? [h("p", { class: "warning" }, [`${odd.length === 1 ? "One reading looks" : "Some readings look"} wrong for a ${ADD_AS[chosen] ?? chosen}. ${chosen === "triode" ? "Check the point is one its sheet gives (past its cut-off every reading is 0), and the card is the tube you meant." : "Check the card is the part you meant before adding it."}`])] : []),
      ...(starved.length ? [h("p", {}, ["Starved, at 9 V on the plate and 0 V on the grid (not judged: published models differ up to 4× here):"]), h("div", { id: "model-starved" }, [rows(starved)])] : []),
      ...(body.fixes.length ? [h("p", {}, [`Cleaned for the simulator: ${body.fixes.join("; ")}.`])] : []),
    );
  };
  /** The user changed a row: the chosen type's check no longer says. */
  const changed = () => {
    edited = true;
    if (checks.has(chosen)) checks.set(chosen, { state: "changed" });
    showTypes();
    clear();
  };
  /** A subcircuit's rows for the part it's being added as: its pins, and a package or a channel. */
  const typeRows = () => {
    const f = found();
    const subckt = f?.spice_type === "SUBCKT";
    const rows = subckt && f ? pinRows(f, chosen, changed) : null;
    pins = rows?.pins ?? null;
    openPins = rows?.open ?? (() => {});
    pinsAt.replaceChildren(...(rows ? [rows.el] : []));
    const sizes = CHANNELS[chosen];
    channelRow.hidden = !subckt || !sizes;
    channels.replaceChildren(...(sizes ?? []).map(([value, text]) => new Option(text, value)));
    channels.value = chosen === "ota" && f?.guesses.ota?.includes("dbias") ? "2" : "1"; // a dual's half when its nine pins were found
    const said = POLARITY[chosen];
    polarityRow.hidden = !subckt || !said;
    if (said) {
      polarityLabel.textContent = said[0];
      polarity.replaceChildren(new Option(said[1], "n"), new Option(said[2], "p"));
      polarity.value = f?.polarity ?? "n"; // as its inner cards say
    }
    packRow.hidden = chosen !== "mosfet";
    triodeAt.hidden = chosen !== "triode";
    if (f && triode && chosen === "triode") triode.fill(f);
  };
  /** Add it as `type`: its rows as first found, and its check. @param {string} type */
  const chooseType = (type) => {
    chosen = type;
    edited = false;
    own = false;
    if (checks.get(type)?.state === "changed") checks.delete(type); // its rows are back as checked
    typeRows();
    showTypes();
    showCheck();
  };
  /** The form's values, for a check (`save` false) or Add, as `type`. @param {boolean} save @param {string} type */
  const asked = (save, type) => ({ text: upload.text, filename: upload.filename, collection: upload.collection, card: card.value, part_type: type, id: name.input.value, datasheet: link.input.value, save, ...(type === "mosfet" && pack.value !== "none" ? { package: pack.value } : {}), ...(pins ? { pins: pins(), ...(POLARITY[type] ? { polarity: polarity.value } : {}), ...(CHANNELS[type] ? { channels: Number(channels.value) } : {}) } : {}), ...(type === "triode" && triode ? triode.asked() : {}) });
  /** A type not shown yet, checked as first found: its pins the server's guess. @param {FoundCard} f @param {string} type */
  const firstFound = (f, type) => ({ text: upload.text, filename: upload.filename, collection: upload.collection, card: f.name, part_type: type, id: name.input.value || f.name, save: false, ...(f.spice_type === "SUBCKT" && POLARITY[type] ? { polarity: f.polarity || "n" } : {}), ...(type === "triode" ? { socket: f.socket, points: [f.point] } : {}) });
  /** @param {any} body @returns {TypeCheck} */
  const passed = (body) => ({ state: "ok", body, odd: body.checks.filter((/** @type {any} */ c) => !c.starved && !c.plausible).length });
  /** Every type the card fits, checked in turn (the likeliest first); then the suggestion chosen, unless the user chose. */
  const checkAll = async () => {
    const f = found();
    if (!f) return;
    const n = ++round;
    for (const t of f.part_types) checks.set(t, { state: "checking" });
    showTypes();
    for (const t of f.part_types) {
      /** @type {TypeCheck} */
      let got;
      try {
        got = passed(await postJson("api/models/import", t === chosen ? asked(false, t) : firstFound(f, t)));
      } catch (err) {
        got = { state: "refused", message: /** @type {Error} */ (err).message };
      }
      if (n !== round) return;
      if (t === chosen && (edited || own)) continue; // changed or checked again while it ran
      checks.set(t, got);
      showTypes();
      if (t === chosen) showCheck();
    }
    const best = suggestedType(f.part_types, checks);
    if (best && best !== chosen && !picked && !edited && !own) chooseType(best);
    else showTypes();
  };
  const pickCard = () => {
    const f = found();
    pack.value = f?.package ?? "";
    packSaid.textContent = f?.package ? `Read from the file: “${f.package_said}”. Check it against the datasheet.` : "The file doesn't say which leg is which: the datasheet's package drawing does. Needed to put it on a board.";
    name.input.value = named || (f?.suggested ?? card.value); // `<card>-mine` when the name's taken
    checks = new Map();
    picked = false;
    chosen = f?.part_types[0] ?? "";
    edited = false;
    own = false;
    typeRows();
    clear();
    void checkAll();
  };
  card.addEventListener("change", pickCard);
  channels.addEventListener("change", changed);
  polarity.addEventListener("change", changed);
  pack.addEventListener("change", () => (add.disabled = checks.get(chosen)?.state !== "ok")); // not checked: only the board needs it
  check.addEventListener("click", async () => {
    clear();
    const n = round;
    edited = false;
    own = true;
    checks.set(chosen, { state: "checking" });
    showTypes();
    check.setAttribute("aria-busy", "true");
    try {
      const got = passed(await postJson("api/models/import", asked(false, chosen)));
      if (n === round) checks.set(chosen, got);
    } catch (err) {
      if (n === round) checks.set(chosen, { state: "refused", message: /** @type {Error} */ (err).message });
    } finally {
      check.removeAttribute("aria-busy");
    }
    if (n !== round) return;
    showTypes();
    showCheck();
  });
  add.addEventListener("click", async () => {
    if (chosen === "mosfet" && !pack.value) {
      fail(new Error("Choose its package from the datasheet's drawing (or None: not on the board)."));
      return;
    }
    add.disabled = true;
    own = true;
    try {
      const body = await postJson("api/models/import", asked(true, chosen));
      named = ""; // the missing model's name is spent
      await onAdded();
      // what was added and its readings, in a pop-up over the sheet; then back to the list or the file (D-507)
      const summary = [...result.cloneNode(true).childNodes];
      await ask({
        id: "model-added",
        title: `Added ${body.model.id}`,
        text: `${body.model.id} (${ADD_AS[chosen] ?? chosen}) is in the model lists now, and in Tools → Parts and datasheets.${summary.length ? " Its readings when checked:" : ""}`,
        body: () => (summary.length ? [h("div", { class: "tool-result" }, summary)] : []),
        cancel: "ok",
        buttons: [{ label: "OK", value: "ok", kind: "primary" }],
      });
      await spent();
    } catch (err) {
      fail(err);
    }
  });
  /** @type {(() => void) | null} */
  let onBack = null;
  back.addEventListener("click", () => onBack?.());
  return {
    el: h("div", { id: "model-form" }, [error, choose]),
    buttons,
    /**
     * A file's cards, from the server, into the form.
     * @param {CardSource} source @param {string} [only] a collection's card: it alone, without the Card row
     * @param {() => void} [goBack] the Back button's
     * @returns {Promise<FoundCard[]>} the file's cards (none when it was refused)
     */
    async load(source, only, goBack) {
      round++;
      clear();
      shown(false);
      onBack = goBack ?? null;
      back.disabled = !goBack;
      try {
        const body = await postJson("api/models/import", source);
        upload = { ...source, cards: body.cards };
        triode = triodeRows(body.triode, changed);
        triodeAt.replaceChildren(triode.el);
        card.replaceChildren(...body.cards.map((/** @type {FoundCard} */ c) => new Option(`${c.spice_type === "SUBCKT" ? `${c.name} (.subckt, ${c.nodes.length} nodes)` : `${c.name} (${c.spice_type})`}${c.added ? ` · added as ${c.added}` : ""}`, c.name)));
        // the first card not added yet (D-507)
        card.value = only ?? (body.cards.find((/** @type {FoundCard} */ c) => !c.added) ?? body.cards[0])?.name ?? "";
        cardRow.hidden = Boolean(only);
        shown(true);
        pickCard();
        return upload.cards;
      } catch (err) {
        fail(err);
        return [];
      }
    },
    /** Back in the foot or not (the KiCad tab only, D-504). @param {boolean} on */
    backShown(on) {
      back.hidden = !on;
    },
    /** Empty again (another tab, or Back). */
    reset() {
      round++;
      clear();
      shown(false);
      onBack = null;
      back.disabled = true;
      upload = { text: "", filename: "", collection: "", cards: [] };
    },
  };
}
