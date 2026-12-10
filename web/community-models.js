/**
 * Add a model's section *From the KiCad-Spice-Library…* (DOM): the community collection,
 * downloaded only when the user presses Download (D-497), with its progress; then when and
 * which commit, *Check for a newer copy* and *Remove the download*. The server fetches,
 * unpacks and indexes it (solum/community_models.py); this module shows what it answers.
 */

import { deleteJson, getJson, postProgress } from "./api.js";
import { h } from "./panels.js";

/** @typedef {{commit: string, date: string, fetched: string, bytes: number, files: number, cards: number}} Downloaded */
/** @typedef {{name: string, home: string, licence: string, about: string, downloading: boolean, downloaded: Downloaded | null}} Status */

/**
 * What's kept, in words: `Downloaded 10 Dec 2026 (3d7c89f), 51,792 cards in 2,056 files, 66 MB`.
 * @param {Downloaded} d @returns {string}
 */
export function downloadedText(d) {
  const day = new Date(d.fetched).toLocaleDateString("en-GB", { day: "numeric", month: "short", year: "numeric" });
  const mb = Math.round(d.bytes / 1e6);
  return `Downloaded ${day} (${d.commit.slice(0, 7)}): ${d.cards.toLocaleString("en-GB")} cards in ${d.files.toLocaleString("en-GB")} files, ${mb} MB.`;
}

/**
 * The section, filled from the server's status.
 * @returns {Promise<HTMLElement>}
 */
export async function communitySection() {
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
  /** @param {Status} status */
  const before = (status) => {
    const button = /** @type {HTMLButtonElement} */ (h("button", { type: "button", id: "community-download" }, [`Download the collection (${status.about}, from GitHub)`]));
    const bar = /** @type {HTMLProgressElement} */ (h("progress", { id: "community-progress", max: "1", value: "0" }));
    const note = h("span", { class: "hint-text", id: "community-step" }, []);
    const row = h("div", { class: "button-row" }, [button]);
    const going = h("div", { class: "community-progress", hidden: "" }, [bar, note]);
    const busy = (/** @type {boolean} */ on) => {
      row.hidden = on;
      going.hidden = !on;
    };
    button.addEventListener("click", async () => {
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
        note.textContent = "";
        fail(err);
      }
    });
    if (status.downloading) {
      busy(true);
      bar.removeAttribute("value"); // its progress is another page's
      note.textContent = "Downloading already…";
    }
    return [row, going];
  };
  /** @param {Downloaded} d */
  const after = (d) => {
    const newer = h("span", { class: "hint-text", id: "community-newer" }, []);
    const check = h("button", { type: "button", class: "link-button", id: "community-check" }, ["Check for a newer copy"]);
    const remove = h("button", { type: "button", class: "link-button", id: "community-remove" }, ["Remove the download"]);
    check.addEventListener("click", async () => {
      newer.textContent = "Asking GitHub…";
      try {
        const got = await getJson("api/models/community/newer");
        newer.textContent = got.newer ? `A newer copy is there (${got.commit.slice(0, 7)}). Remove this one and download again to use it.` : "This is the newest copy.";
      } catch (err) {
        newer.textContent = "";
        fail(err);
      }
    });
    remove.addEventListener("click", async () => {
      try {
        show(await deleteJson("api/models/community"));
      } catch (err) {
        fail(err);
      }
    });
    return [h("p", { id: "community-downloaded" }, [downloadedText(d)]), h("p", {}, [check, " · ", remove, " ", newer])];
  };
  /** @type {Status} */
  const status = await getJson("api/models/community");
  const home = h("a", { href: status.home, target: "_blank", rel: "noopener" }, [status.name]);
  show(status);
  return h("section", { id: "community-models" }, [
    h("h3", {}, ["From the KiCad-Spice-Library…"]),
    h("p", {}, ["The ", home, ` is a community collection of about 2,000 SPICE model files on GitHub (${status.licence} as a collection; each model keeps its maker's terms). It isn't part of KiCad or of Solum Builder. Solum Builder downloads it only when you ask, into its cache folder; choosing a file above works without it.`]),
    body,
    error,
  ]);
}
