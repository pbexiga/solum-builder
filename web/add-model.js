/**
 * Tools → Add a model (9c, DOM): a maker's SPICE file, one of its cards, what part it is
 * (a subcircuit's nodes, an op-amp's channels, a MOSFET's channel and package, a triode's
 * socket, ratings and check points, D-195, D-441, D-442, D-481), the server's check, and
 * Add. The server cleans, wraps and measures (solum/model_import.py); this module only
 * lays out the form and what the server answers.
 */

import { getJson, postJson } from "./api.js";
import { openCompare } from "./community-compare.js";
import { communitySection } from "./community-models.js";
import { sheet } from "./editor/form.js";
import { manualSheet } from "./help.js";
import { h } from "./panels.js";
import { inputRow } from "./tools.js";

/** Part types a card can be added as, in words. */
const ADD_AS = /** @type {Record<string, string>} */ ({ diode: "Diode", led: "LED", bjt: "Transistor (BJT)", jfet: "JFET", mosfet: "MOSFET", opamp: "Op-amp", triode: "Triode", ota: "OTA", inverter: "CMOS inverter" });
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

/** @typedef {{kinds: {name: string, holds: string, asked: string}[], not_yet: string}} Kinds what Add a model takes, as the server says it (D-485) */

/**
 * Tools → Add a model (9c): pick a SPICE file, choose one of its `.model` cards and what
 * part it is, check it (the server cleans it and measures it), then add it to your models.
 * @param {() => Promise<void>} onAdded refreshes the app's model lists
 */
export async function addModelSheet(onAdded) {
  const kinds = /** @type {Kinds} */ (await getJson("api/models/kinds"));
  const community = await communitySection((c, part) => picked(c, part));
  const guide = h("button", { type: "button", class: "link-button", id: "model-guide" }, ["How Add a model works…"]);
  guide.addEventListener("click", () => manualSheet("models#adding-a-model"));
  const file = /** @type {HTMLInputElement} */ (h("input", { type: "file", id: "model-file", accept: ".lib,.mod,.model,.txt,.cir,.sp,.spi" }));
  const card = /** @type {HTMLSelectElement} */ (h("select", { id: "model-card" }));
  const as = /** @type {HTMLSelectElement} */ (h("select", { id: "model-as" }));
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
  const check = h("button", { type: "button", id: "model-check" }, ["Check"]);
  const add = /** @type {HTMLButtonElement} */ (h("button", { type: "button", class: "primary", id: "model-add", disabled: "" }, ["Add to my models"]));
  const error = h("p", { class: "error", id: "model-error", role: "alert", hidden: "" });
  const result = h("div", { class: "tool-result", id: "model-result" });
  const from = h("p", { class: "hint-text", id: "model-from", hidden: "" }, []); // a community card's file (D-498)
  const choose = h("div", { hidden: "" }, [
    from,
    h("div", { class: "form-row" }, [h("label", { for: "model-card" }, ["Card"]), card, h("span", { class: "unit" }, [])]),
    h("div", { class: "form-row" }, [h("label", { for: "model-as" }, ["It's a"]), as, h("span", { class: "unit" }, [])]),
    channelRow,
    polarityRow,
    packRow,
    pinsAt,
    triodeAt,
    name.row,
    link.row,
    h("div", { class: "button-row" }, [check, add]),
  ]);
  /** @type {{text: string, filename: string, collection: string, cards: Array<{name: string, spice_type: string, part_types: string[], nodes: string[], comment: string, guesses: Record<string, string[]>, polarity: string, package: string, package_said: string, point: number[], socket: string, suggested: string}>}} */
  let upload = { text: "", filename: "", collection: "", cards: [] }; // `collection`: a community card's file, read by the server (D-498)
  const fail = (/** @type {unknown} */ err) => {
    error.hidden = false;
    error.textContent = /** @type {Error} */ (err).message;
  };
  const changed = () => {
    add.disabled = true;
    result.replaceChildren();
    error.hidden = true;
  };
  const found = () => upload.cards.find((c) => c.name === card.value);
  /** A subcircuit's rows for the part it's being added as: its pins, and a package or a channel. */
  const pickType = () => {
    const f = found();
    const subckt = f?.spice_type === "SUBCKT";
    const rows = subckt && f ? pinRows(f, as.value, changed) : null;
    pins = rows?.pins ?? null;
    openPins = rows?.open ?? (() => {});
    pinsAt.replaceChildren(...(rows ? [rows.el] : []));
    const sizes = CHANNELS[as.value];
    channelRow.hidden = !subckt || !sizes;
    channels.replaceChildren(...(sizes ?? []).map(([value, text]) => new Option(text, value)));
    channels.value = as.value === "ota" && f?.guesses.ota?.includes("dbias") ? "2" : "1"; // a dual's half when its nine pins were found
    const said = POLARITY[as.value];
    polarityRow.hidden = !subckt || !said;
    if (said) {
      polarityLabel.textContent = said[0];
      polarity.replaceChildren(new Option(said[1], "n"), new Option(said[2], "p"));
      polarity.value = f?.polarity ?? "n"; // as its inner cards say
    }
    packRow.hidden = as.value !== "mosfet";
    triodeAt.hidden = as.value !== "triode";
    if (f && triode && as.value === "triode") triode.fill(f);
    changed();
  };
  const pickCard = () => {
    const f = found();
    as.replaceChildren(...(f?.part_types ?? []).map((t) => new Option(ADD_AS[t] ?? t, t)));
    pack.value = f?.package ?? "";
    packSaid.textContent = f?.package ? `Read from the file: “${f.package_said}”. Check it against the datasheet.` : "The file doesn't say which leg is which: the datasheet's package drawing does. Needed to put it on a board.";
    name.input.value = f?.suggested ?? card.value; // `<card>-mine` when the name's taken
    pickType();
  };
  /**
   * A file's cards, from the server, into Card (`chosen` picked, else the first).
   * @param {{text: string, filename: string, collection: string}} source
   * @param {string} [chosen]
   */
  const load = async (source, chosen) => {
    changed();
    choose.hidden = true;
    try {
      const body = await postJson("api/models/import", source);
      upload = { ...source, cards: body.cards };
      from.hidden = !source.collection;
      from.textContent = source.collection ? `From the KiCad-Spice-Library's ${source.collection.replace(/^Models\//, "")}.` : "";
      triode = triodeRows(body.triode, changed);
      triodeAt.replaceChildren(triode.el);
      card.replaceChildren(...body.cards.map((/** @type {any} */ c) => new Option(c.spice_type === "SUBCKT" ? `${c.name} (.subckt, ${c.nodes.length} nodes)` : `${c.name} (${c.spice_type})`, c.name)));
      if (chosen) card.value = chosen;
      choose.hidden = false;
      pickCard();
    } catch (err) {
      fail(err);
    }
  };
  file.addEventListener("change", async () => {
    const f = file.files?.[0];
    if (f) await load({ text: await f.text(), filename: f.name, collection: "" });
  });
  /** A card picked in the collection's search: its file, read by the server, in Card as a chosen file's (D-498). @param {import("./community-search.js").CommunityCard} c */
  const take = async (c) => {
    file.value = "";
    await load({ text: "", filename: c.file.split("/").pop() ?? c.file, collection: c.file }, c.name);
    choose.scrollIntoView({ block: "nearest" });
  };
  /**
   * A pick: a part we have is shown beside ours first, imported only if asked (D-499).
   * @param {import("./community-search.js").CommunityCard} c @param {import("./community-search.js").CommunityPart} part
   */
  const picked = (c, part) => {
    if (!part.ours) return void take(c);
    const ours = part.ours;
    openCompare({ file: c.file, card: c.name, ours }, () => void take(c), () => {
      changed();
      result.replaceChildren(h("p", { class: "ok", id: "model-use-ours" }, [`Nothing imported: our ${ours} is in every Model list already.`]));
    });
  };
  card.addEventListener("change", pickCard);
  as.addEventListener("change", pickType);
  channels.addEventListener("change", changed);
  polarity.addEventListener("change", changed);
  pack.addEventListener("change", changed);
  name.input.addEventListener("input", changed);
  const ask = (/** @type {boolean} */ save) => postJson("api/models/import", { text: upload.text, filename: upload.filename, collection: upload.collection, card: card.value, part_type: as.value, id: name.input.value, datasheet: link.input.value, save, ...(as.value === "mosfet" && pack.value !== "none" ? { package: pack.value } : {}), ...(pins ? { pins: pins(), ...(POLARITY[as.value] ? { polarity: polarity.value } : {}), ...(CHANNELS[as.value] ? { channels: Number(channels.value) } : {}) } : {}), ...(as.value === "triode" && triode ? triode.asked() : {}) });
  check.addEventListener("click", async () => {
    changed();
    check.setAttribute("aria-busy", "true");
    try {
      const body = await ask(false);
      const judged = body.checks.filter((/** @type {any} */ c) => !c.starved);
      const starved = body.checks.filter((/** @type {any} */ c) => c.starved); // a triode's at 9 V: shown, not judged (D-481)
      const odd = judged.filter((/** @type {any} */ c) => !c.plausible);
      const rows = (/** @type {any[]} */ checks) => h("table", {}, [h("tbody", {}, checks.map((c) => h("tr", { class: c.plausible || c.starved ? "" : "odd" }, [h("td", {}, [c.name]), h("td", { class: "values" }, [c.text]), h("td", {}, [c.at]), h("td", {}, [c.plausible || c.starved ? "" : "looks wrong"])])))]);
      result.replaceChildren(
        rows(judged),
        ...(odd.length ? [h("p", { class: "warning" }, [`${odd.length === 1 ? "One reading looks" : "Some readings look"} wrong for a ${ADD_AS[as.value] ?? as.value}. ${as.value === "triode" ? "Check the point is one its sheet gives (past its cut-off every reading is 0), and the card is the tube you meant." : "Check the card is the part you meant before adding it."}`])] : []),
        ...(starved.length ? [h("p", {}, ["Starved, at 9 V on the plate and 0 V on the grid (not judged: published models differ up to 4× here):"]), h("div", { id: "model-starved" }, [rows(starved)])] : []),
        ...(body.fixes.length ? [h("p", {}, [`Cleaned for the simulator: ${body.fixes.join("; ")}.`])] : []),
      );
      add.disabled = false;
    } catch (err) {
      fail(err);
      if (/pin order|node order/.test(/** @type {Error} */ (err).message)) openPins();
    } finally {
      check.removeAttribute("aria-busy");
    }
  });
  add.addEventListener("click", async () => {
    if (as.value === "mosfet" && !pack.value) {
      fail(new Error("Choose its package from the datasheet's drawing (or None: not on the board)."));
      return;
    }
    add.disabled = true;
    try {
      const body = await ask(true);
      await onAdded();
      result.append(h("p", { class: "ok", id: "model-added" }, [`Added ${body.model.id}. It's in the model lists now, and in Tools → Parts and datasheets.`]));
      /** @type {HTMLElement | null} */ (view.el.querySelector(".sheet-close"))?.focus(); // Add is spent: keep Esc working
    } catch (err) {
      fail(err);
    }
  });
  const view = sheet({
    title: "Add a model",
    id: "new-model",
    body: [
      h("p", { id: "model-kinds" }, [`A maker's SPICE file (.lib, .mod), checked before it's added. Takes: ${kinds.kinds.map((k) => (/^.[a-z]/.test(k.name) ? k.name[0].toLowerCase() + k.name.slice(1) : k.name)).join(", ")}. `, guide]),
      h("div", { class: "form-row" }, [h("label", { for: "model-file" }, ["File"]), file, h("span", { class: "unit" }, [])]),
      error,
      choose,
      result,
      community,
    ],
  });
}
