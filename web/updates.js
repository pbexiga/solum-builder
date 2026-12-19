/**
 * Check for updates (D-517). Asked once, on the first run of a build that checks (nothing
 * goes online before the answer); then, when the server's daily check found a newer
 * release, a quiet line at the bottom right: *Solum Builder X.Y.Z is out · What's new ·
 * Update…* (× hides it until the next version). *Update…* gives this version's steps
 * (Docker, Podman, from source; the Mac app downloads for now). About has *Check for
 * updates* (works with the setting off); Settings has the setting. The server owns the
 * check (`solum/updates.py`); `updateSteps` is DOM-free (tested).
 */

import { getJson, postJson, putJson } from "./api.js";
import { ask, sheet } from "./editor/form.js";
import { manualSheet } from "./help.js";
import { h } from "./panels.js";

/**
 * @typedef {{version: string, url: string}} Release
 * @typedef {{available: boolean, check: boolean | null, kind: "mac" | "container" | "source",
 *   current: string, newer: Release | null, dismissed: boolean}} UpdateView the server's
 *   `/api/updates`: `check` null until asked
 */

/** The line's place, at the bottom right (`index.html`). */
const lineHost = () => /** @type {HTMLElement} */ (document.getElementById("update-line"));

/**
 * How to update this version: a command for each way of running it (none for the Mac app,
 * which downloads the new version for now).
 * @param {UpdateView["kind"]} kind
 * @returns {{label: string, command: string}[]}
 */
export function updateSteps(kind) {
  if (kind === "mac") return [];
  if (kind === "source") return [{ label: "From source", command: "git pull\npip install -c requirements.txt -e .\nsolum serve" }];
  return [
    { label: "Docker", command: "docker compose pull && docker compose up -d" },
    { label: "Podman", command: "podman compose pull && podman compose up -d" },
  ];
}

/**
 * A link to a page outside the app, as the app's others (*Datasheet ↗*): a new tab.
 * @param {string} href @param {string} text @param {string} [id]
 */
function outLink(href, text, id) {
  return h("a", { href, target: "_blank", rel: "noopener noreferrer", class: "out-link", ...(id ? { id } : {}) }, [`${text} ↗`]);
}

/** @param {UpdateView} view @param {Release} release */
function stepsSheet(view, release) {
  const ways = updateSteps(view.kind).map((s) => h("div", { class: "update-way" }, [h("h3", {}, [s.label]), h("pre", { class: "update-command" }, [h("code", {}, [s.command])])]));
  const guide = h("button", { type: "button", class: "link-button", id: "update-guide" }, ["Check the guide for full documentation"]);
  guide.addEventListener("click", () => manualSheet("updating", { over: true }));
  sheet({
    title: `Update to ${release.version}`,
    id: "update-steps",
    body: [
      h("p", { class: "update-installed" }, ["Installed version: ", h("span", { class: "values" }, [view.current])]),
      h("p", {}, [outLink(release.url, "What's new")]),
      ...(view.kind === "mac" ? [h("p", {}, [outLink(release.url, `Download ${release.version}`), " and drag it to Applications, replacing this one."])] : ways),
      h("p", {}, [guide]),
    ],
  });
}

/**
 * The line at the bottom right, or nothing.
 * @param {UpdateView} view
 */
function showLine(view) {
  const host = lineHost();
  const release = view.newer;
  host.replaceChildren();
  host.hidden = !release || view.dismissed;
  if (!release || view.dismissed) return;
  // the Mac app will install it (U2); elsewhere it says how
  const update = h("button", { type: "button", class: "link-button", id: "update-steps-open" }, [view.kind === "mac" ? "Update…" : "How to update…"]);
  update.addEventListener("click", () => stepsSheet(view, release));
  const close = h("button", { type: "button", class: "update-line-close", "aria-label": "Don't show this until the next version" }, ["×"]);
  close.addEventListener("click", async () => {
    host.hidden = true;
    await putJson("api/updates", { dismissed: release.version }).catch(() => {});
  });
  host.append(
    h("span", {}, [`Solum Builder ${release.version} is out.`]),
    outLink(release.url, "What's new"),
    h("span", { class: "update-line-dot", "aria-hidden": "true" }, ["·"]),
    update,
    close,
  );
}

/**
 * At start: ask once, then the line if a newer release was found. Never throws: an update
 * check is never worth an error.
 */
export async function startUpdates() {
  try {
    let view = /** @type {UpdateView} */ (await getJson("api/updates"));
    if (!view.available) return;
    if (view.check === null) {
      const yes = await ask({
        id: "update-question",
        title: "Check for updates?",
        text: "Check GitHub once a day for a newer Solum Builder? You can change this in Settings.",
        cancel: false,
        buttons: [{ label: "No", value: false }, { label: "Yes", value: true, kind: "primary" }],
      });
      await putJson("api/updates", { check: yes });
      if (yes) view = await getJson("api/updates");
    }
    showLine(view);
  } catch {
    // offline, or an older server: say nothing
  }
}

/**
 * About's part: *Check for updates* and what it found, and where the setting is.
 * @returns {Promise<HTMLElement[]>}
 */
export async function aboutUpdates() {
  /** @type {UpdateView | null} */
  const view = await getJson("api/updates").catch(() => null);
  if (!view?.available) return [];
  const said = h("span", { id: "about-update-result", role: "status" });
  const button = h("button", { type: "button", id: "about-check-updates" }, ["Check for updates"]);
  button.addEventListener("click", async () => {
    button.setAttribute("disabled", "");
    said.textContent = "Checking…";
    try {
      const now = /** @type {UpdateView} */ (await postJson("api/updates/check", {}));
      said.replaceChildren();
      if (now.newer) {
        said.append(`${now.newer.version} is out now!`, " ", outLink(now.newer.url, "What's new", "about-whats-new"));
        showLine({ ...now, dismissed: false });
      } else said.textContent = "Up to date";
    } catch (err) {
      said.textContent = /** @type {Error} */ (err).message;
    } finally {
      button.removeAttribute("disabled");
    }
  });
  return [
    h("div", { class: "about-updates" }, [button, said]),
    ...(view.check ? [] : [h("p", { class: "about-update-hint" }, ["To have Solum Builder check by itself, turn on Check for updates in File → Settings…"])]),
  ];
}

/**
 * Settings' part: the setting, for a build that checks.
 * @returns {Promise<HTMLElement[]>}
 */
export async function settingsUpdates() {
  /** @type {UpdateView | null} */
  const view = await getJson("api/updates").catch(() => null);
  if (!view?.available) return [];
  const box = /** @type {HTMLInputElement} */ (h("input", { type: "checkbox", id: "settings-check-updates", ...(view.check ? { checked: "" } : {}) }));
  box.addEventListener("change", () => putJson("api/updates", { check: box.checked }).catch(() => {}));
  return [
    h("h3", {}, ["Updates"]),
    h("label", { class: "settings-check" }, [box, " Check once a day for a newer Solum Builder"]),
  ];
}
