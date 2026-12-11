/**
 * Add a model's tab *From the KiCad-Spice-Library* (DOM, K2c): the community collection,
 * downloaded only when the user presses Download (D-497), with its progress; then when and
 * which commit, *Check for a newer copy* and *Remove the download*. The server fetches,
 * unpacks and indexes it (solum/community_models.py); this module shows what it answers.
 */

import { deleteJson, getJson, postProgress } from "./api.js";
import { communitySearch } from "./community-search.js";
import { h } from "./panels.js";

/** @typedef {{commit: string, date: string, fetched: string, bytes: number, files: number, cards: number}} Downloaded */
/** @typedef {{name: string, home: string, licence: string, about: string, downloading: boolean, downloaded: Downloaded | null}} Status */

/**
 * What's kept, in words: `Downloaded 10 Dec 2026 · 52,108 models · 63 MB`.
 * @param {Downloaded} d @returns {string}
 */
export function downloadedText(d) {
  const day = new Date(d.fetched).toLocaleDateString("en-GB", { day: "numeric", month: "short", year: "numeric" });
  return `Downloaded ${day} · ${d.cards.toLocaleString("en-GB")} models · ${Math.round(d.bytes / 1e6)} MB`;
}

/**
 * The section, filled from the server's status; when the collection is kept, it asks
 * GitHub at once whether there's a newer copy (the user, 2026-12-10, D-497); under it, the
 * search (D-498), whose pick goes to `onPick`, its Find starting with `query` (the parts
 * list's way in, K3).
 * @param {(card: import("./community-search.js").CommunityCard, part: import("./community-search.js").CommunityPart) => void} onPick
 * @param {string} [query]
 * @returns {Promise<HTMLElement>}
 */
export async function communitySection(onPick, query = "") {
  const error = h("p", { class: "error", id: "community-error", role: "alert", hidden: "" });
  const body = h("div", { id: "community-body" });
  const fail = (/** @type {unknown} */ err) => {
    error.hidden = false;
    error.textContent = /** @type {Error} */ (err).message;
  };
  /** @param {Status} status */
  const show = (status) => {
    error.hidden = true;
    body.replaceChildren(...(status.downloaded ? after(status.downloaded) : before(status)));
  };
  /**
   * A download (the first, or an update): `row` gives way to its progress bar; when it's
   * done the section shows what's kept.
   * @param {HTMLElement} row
   */
  const downloading = (row) => {
    const bar = /** @type {HTMLProgressElement} */ (h("progress", { id: "community-progress", max: "1", value: "0" }));
    const note = h("span", { class: "hint-text", id: "community-step" }, []);
    const going = h("div", { class: "community-progress", hidden: "" }, [bar, note]);
    const busy = (/** @type {boolean} */ on) => {
      row.hidden = on;
      going.hidden = !on;
    };
    const start = async () => {
      busy(true);
      error.hidden = true;
      try {
        await postProgress("api/models/community/download", {}, (done, of, line) => {
          bar.max = of;
          bar.value = done;
          note.textContent = line.note === "Downloading" ? `Downloading… ${(done / 1e6).toFixed(1)} MB` : `${line.note ?? ""}…`;
        });
        show(await getJson("api/models/community"));
      } catch (err) {
        busy(false);
        fail(err);
      }
    };
    const already = () => {
      busy(true);
      bar.removeAttribute("value"); // its progress is another page's
      note.textContent = "Downloading already…";
    };
    return { going, start, already };
  };
  /** @param {Status} status */
  const before = (status) => {
    const button = /** @type {HTMLButtonElement} */ (h("button", { type: "button", id: "community-download" }, ["Download"]));
    const row = h("div", { class: "button-row" }, [button]);
    const run = downloading(row);
    button.addEventListener("click", run.start);
    if (status.downloading) run.already();
    return [row, run.going];
  };
  /** @param {Downloaded} d */
  const after = (d) => {
    const newer = h("span", { id: "community-newer" }, ["Checking for updates…"]);
    const update = /** @type {HTMLButtonElement} */ (h("button", { type: "button", id: "community-update", hidden: "" }, ["Update"]));
    const remove = h("button", { type: "button", id: "community-remove" }, ["Remove"]);
    const row = h("div", { class: "community-status" }, [h("p", { id: "community-downloaded", class: "hint-text" }, [downloadedText(d), h("br", {}), newer]), h("div", { class: "button-row" }, [update, remove])]);
    const run = downloading(row);
    update.addEventListener("click", run.start);
    remove.addEventListener("click", async () => {
      try {
        show(await deleteJson("api/models/community"));
      } catch (err) {
        fail(err);
      }
    });
    getJson("api/models/community/newer").then(
      (got) => {
        newer.textContent = got.newer ? "An updated library exists" : "Up to date";
        update.hidden = !got.newer;
      },
      () => (newer.textContent = "Couldn't check for updates"), // offline: the kept copy still works
    );
    return [row, run.going, communitySearch(onPick, query).el];
  };
  /** @type {Status} */
  const status = await getJson("api/models/community");
  const home = h("a", { href: status.home, target: "_blank", rel: "noopener" }, [status.name]);
  show(status);
  return h("section", { id: "community-models" }, [
    h("p", {}, ["The ", home, `, a community collection of SPICE models on GitHub (${status.licence}; not part of KiCad; ${status.about}).`]),
    body,
    error,
  ]);
}
