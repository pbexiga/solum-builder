// The high-voltage banner (D-429): above the Results while the circuit's last check found
// a voltage that isn't safe to touch (the `high-voltage` rule's problem), in its words.

/**
 * Show or hide the banner from a Problems check's result.
 * @param {HTMLElement} el the banner
 * @param {{problems?: {rule: string, message: string, fix: string}[]} | null} result
 */
export function showSafety(el, result) {
  const found = result?.problems?.find((p) => p.rule === "high-voltage");
  el.hidden = !found;
  el.textContent = found ? `${found.message} ${found.fix}` : "";
}
