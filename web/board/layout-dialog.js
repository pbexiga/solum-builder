/**
 * *Lay it out for me*'s confirmation (DOM, P8 R3; the Layout dialog it replaced offered
 * Start a board, Fill the rest, Tidy up and Thorough too): what it replaces, that it can
 * stop early, that the layout is a draft, and *Standing resistors and diodes* (D-403),
 * asked every run from When needed (D-478). On a board with parts it lays out **Into a new
 * board** (first, greyed with three boards) or **Over this board** (D-478). It waits for
 * nothing, so its words never change once open; the time and the large-circuit line are
 * the running window's. The view does the work; this only asks.
 */

import { ask } from "../editor/form.js";
import { h } from "../panels.js";
import { STAND_UP, layOutWords } from "./board-logic.js";

/**
 * Confirm *Lay it out for me*: null when cancelled; `into` "new" (a new board) or "over"
 * (the board showing).
 * @param {{board: {parts: unknown[], cuts: unknown[], links: unknown[], wires: unknown[]},
 *   canAdd: boolean}} now what's on the board, and whether a new board can be added
 * @returns {Promise<{standUp: import("./board-logic.js").StandUp, into: "new" | "over"} | null>}
 */
export async function confirmLayOut(now) {
  /** @type {import("./board-logic.js").StandUp} */
  let standUp = "needed";
  const first = layOutWords(now.board, now.canAdd);
  const takes = h("p", { class: "ask-text layout-takes" }, [first.takes]);
  const draft = h("p", { class: "ask-text layout-draft" }, [first.draft]);
  const standing = h("div", { class: "layout-standing", role: "radiogroup", "aria-label": "Standing resistors and diodes" }, [
    h("span", { class: "layout-name" }, ["Standing resistors and diodes"]),
    ...STAND_UP.map((s) => {
      const radio = /** @type {HTMLInputElement} */ (h("input", { type: "radio", name: "layout-stand", value: s.value }));
      radio.checked = s.value === standUp;
      radio.addEventListener("change", () => (standUp = s.value));
      return h("label", { class: "layout-stand", title: s.text }, [radio, " ", s.label]);
    }),
  ]);
  const full = first.full ? [h("p", { class: "ask-text layout-full" }, [first.full])] : [];
  const placed = now.board.parts.length > 0;
  /** @type {Array<{label: string, value: "cancel" | "new" | "layout", kind?: "primary", disabled?: boolean, title?: string}>} */
  const go = placed
    ? [
      { label: "Into a new board", value: "new", ...(now.canAdd ? { kind: /** @type {const} */ ("primary") } : { disabled: true, title: first.full }) },
      { label: "Over this board", value: "layout", ...(now.canAdd ? {} : { kind: /** @type {const} */ ("primary") }) },
    ]
    : [{ label: "Lay it out", value: "layout", kind: /** @type {const} */ ("primary") }];
  const answer = await ask({
    id: "layout-dialog",
    title: "Lay it out for me",
    text: first.text,
    cancel: "cancel",
    body: () => [takes, draft, standing, ...full],
    buttons: [{ label: "Cancel", value: "cancel" }, ...go],
  });
  if (answer === "cancel") return null;
  return { standUp, into: answer === "new" ? "new" : "over" };
}
