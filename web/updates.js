/**
 * Check for updates (D-517). Asked once, on the first run of a build that checks (nothing
 * goes online before the answer); then, when the server's daily check found a newer
 * release, a quiet line at the bottom right: *Solum Builder X.Y.Z is out · What's new ·
 * Update…* (× hides it until the next version). *Update…* gives this version's steps
 * (Docker, Podman, from source); the Mac app installs it itself, *Update and restart*
 * (D-518), or says why not and offers the download. About has *Check for
 * updates* (works with the setting off), which becomes the line's *Update…* when there's
 * a newer version (D-525); Settings has the setting. The server owns the
 * check (`solum/updates.py`); `updateSteps` is DOM-free (tested).
 */

import { getJson, postJson, putJson } from "./api.js";
import { desktopApi, desktopHasUnsaved } from "./desktop.js";
import { ask, sheet } from "./editor/form.js";
import { manualSheet } from "./help.js";
import { h } from "./panels.js";

/**
 * @typedef {{version: string, url: string, dmg?: string | null, sha256?: string | null, size?: number | null, notes_html?: string | null}} Release
 *   `dmg`: the Mac app's download, which it installs itself (D-518); `notes_html`: the
 *   release notes' What's new, as the server rendered it (D-525), none if they have none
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

/**
 * What the Mac app's update is doing, in words (DOM-free).
 * @param {import("./desktop.js").UpdateState} state
 * @returns {string}
 */
export function installWords(state) {
  const mb = (/** @type {number} */ bytes) => Math.round(bytes / 1e6);
  if (state.stage === "downloading") return state.total ? `Downloading… ${mb(state.done ?? 0)} of ${mb(state.total)} MB` : `Downloading… ${mb(state.done ?? 0)} MB`;
  if (state.stage === "installing") return "Checked. Putting the new version in place…";
  if (state.stage === "restarting") return "Restarting…";
  return state.problem ?? "";
}

/**
 * The Mac app's part of Update…: *Update and restart* when it can replace itself, else
 * why not and the download (D-518).
 * @param {Release} release
 * @returns {HTMLElement}
 */
function macInstall(release) {
  const box = h("div", { class: "update-install" });
  const download = () => h("p", {}, [outLink(release.url, `Download ${release.version}`), " and drag it to Applications, replacing this one."]);
  const api = desktopApi();
  if (!api?.update_problem) {
    box.append(download());
    return box;
  }
  api.update_problem().then((problem) => {
    if (problem) {
      box.append(h("p", { class: "update-problem" }, [problem]), download());
      return;
    }
    const size = release.size ? ` (about ${Math.round(release.size / 1e6)} MB)` : "";
    const button = h("button", { type: "button", class: "primary", id: "update-install" }, ["Update and restart"]);
    const said = h("p", { class: "update-progress", role: "status" });
    const bar = /** @type {HTMLProgressElement} */ (h("progress", { class: "update-bar", hidden: "" }));
    const fallback = download(); // shown once after a failure, however many tries
    button.addEventListener("click", async () => {
      if (desktopHasUnsaved()) {
        const go = await ask({ id: "update-unsaved", title: "This circuit has unsaved changes.", text: "Solum Builder closes to update. If you update now, they are lost.", cancel: false, buttons: [{ label: "Cancel", value: false }, { label: "Update Anyway", value: true, kind: "primary" }] });
        if (!go) return;
      }
      button.setAttribute("disabled", "");
      bar.hidden = false;
      let state = await api.start_update();
      while (state.stage === "downloading" || state.stage === "installing") {
        said.textContent = installWords(state);
        if (state.total) bar.value = (state.done ?? 0) / state.total;
        else bar.removeAttribute("value"); // moving, with no end known
        await new Promise((r) => setTimeout(r, 400));
        state = await api.update_state();
      }
      said.textContent = installWords(state);
      if (state.stage === "failed") {
        bar.hidden = true;
        button.removeAttribute("disabled");
        said.after(fallback);
      }
    });
    box.append(
      h("p", {}, [`Solum Builder downloads ${release.version}${size}, checks it against GitHub's checksum, puts it in place of this one and opens it again. Your circuits and settings stay as they are.`]),
      h("p", {}, [button]),
      bar,
      said,
    );
  }).catch(() => box.append(download()));
  return box;
}

/**
 * The release notes' What's new, from the server's HTML (no raw HTML in it, links opening
 * outside, D-525); none when the notes have no such section: the link is there either way.
 * @param {Release} release
 * @returns {HTMLElement[]}
 */
function notesBox(release) {
  if (!release.notes_html) return [];
  const box = h("div", { class: "update-notes", id: "update-notes" });
  box.append(...new DOMParser().parseFromString(release.notes_html, "text/html").body.childNodes);
  return [box];
}

/** @param {UpdateView} view @param {Release} release @param {boolean} [over] over the sheet that's open (About's) */
function stepsSheet(view, release, over = false) {
  const ways = updateSteps(view.kind).map((s) => h("div", { class: "update-way" }, [h("h3", {}, [s.label]), h("pre", { class: "update-command" }, [h("code", {}, [s.command])])]));
  const guide = h("button", { type: "button", class: "link-button", id: "update-guide" }, ["Check the guide for full documentation"]);
  guide.addEventListener("click", () => manualSheet("updating", { over: true }));
  sheet({
    title: `Update to ${release.version}`,
    id: "update-steps",
    over,
    body: [
      h("p", { class: "update-installed" }, ["Installed version: ", h("span", { class: "values" }, [view.current])]),
      ...notesBox(release),
      h("p", {}, [outLink(release.url, "What's new")]),
      ...(view.kind === "mac" ? [macInstall(release)] : ways),
      h("p", {}, [guide]),
    ],
  });
}

/**
 * *Update…* (the Mac app installs it, D-518) or *How to update…* (elsewhere it says how):
 * opens the steps for `release`.
 * @param {UpdateView} view @param {Release} release
 * @param {Record<string, string>} attrs @param {boolean} [over] the steps over the sheet that's open
 */
function updateButton(view, release, attrs, over = false) {
  const button = h("button", { type: "button", ...attrs }, [view.kind === "mac" ? "Update…" : "How to update…"]);
  button.addEventListener("click", () => stepsSheet(view, release, over));
  return button;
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
  const update = updateButton(view, release, { class: "link-button", id: "update-steps-open" });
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
 * About's part: *Check for updates* and what it found, and where the setting is. A newer
 * version, found by the check or already known, puts the line's *Update…* in the button's
 * place, its steps over About (D-525).
 * @returns {Promise<HTMLElement[]>}
 */
export async function aboutUpdates() {
  /** @type {UpdateView | null} */
  const view = await getJson("api/updates").catch(() => null);
  if (!view?.available) return [];
  const said = h("span", { id: "about-update-result", role: "status" });
  const button = h("button", { type: "button", id: "about-check-updates" }, ["Check for updates"]);
  /** @param {UpdateView} now @param {Release} release */
  const found = (now, release) => {
    said.replaceChildren(`${release.version} is out now!`, " ", outLink(release.url, "What's new", "about-whats-new"));
    button.replaceWith(updateButton(now, release, { class: "primary", id: "about-update" }, true));
  };
  button.addEventListener("click", async () => {
    button.setAttribute("disabled", "");
    said.textContent = "Checking…";
    try {
      const now = /** @type {UpdateView} */ (await postJson("api/updates/check", {}));
      if (now.newer) {
        found(now, now.newer);
        showLine({ ...now, dismissed: false });
      } else said.textContent = "Up to date";
    } catch (err) {
      said.textContent = /** @type {Error} */ (err).message;
    } finally {
      button.removeAttribute("disabled");
    }
  });
  const row = h("div", { class: "about-updates" }, [button, said]);
  if (view.newer) found(view, view.newer);
  return [
    row,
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
