# Check for updates, and the Mac app updating itself: spec (as built, 1.7.1)

## Goal
Tell the user when a newer Solum Builder is out, and make updating easy: the Mac app installs it with one button; Docker, Podman and from-source copies show the steps. The app never goes online for this unless the user agreed (D-517, D-518).

## What the user gets
- **A question on first run** of a build that checks: *Check GitHub once a day for a newer Solum Builder?* (Yes / No). Nothing goes online before the answer. The answer is the setting **Check once a day for a newer Solum Builder**, in Settings' *Updates* section.
- **A quiet line at the bottom right** when a newer release is out: *Solum Builder X.Y.Z is out. What's new ↗ · Update…* (the Mac app) or *How to update…* (the rest), with × to hide it until the next version.
- **Update… / How to update…** opens a sheet: the installed version, *What's new ↗*, then by how it runs:
  - **The Mac app:** *Update and restart* (below). When it can't replace itself it says why and gives the *Download X.Y.Z ↗* link instead.
  - **Docker and Podman:** `docker compose pull && docker compose up -d`, and Podman's, to copy; circuits stay in the data folder.
  - **From source:** `git pull`, then `pip install -c requirements.txt -e .`.
  - A link to the guide's *Updating* page.
- **Help → About** has *Check for updates*, which works with the setting off and says *Up to date* or *X.Y.Z is out now!*. With a newer version, found by that check or already known when About opens, the button becomes the line's *Update…* (*How to update…* outside the Mac app), its steps opening over About (D-525, after 1.7.2).
- **Update…'s window** shows the release notes' *What's new* section above the steps (any kind), rendered by the server with no raw HTML; notes without such a section show only the *What's new ↗* link (D-525).
- **No automatic updates** for Docker or Podman, in the app or the guide (no Podman auto-update, no Watchtower: the user, overkill, and not for one if not the other).

## The check (`solum/updates.py`, D-517)
- `GET <api>/releases/latest`, `<api>` being `https://api.github.com/repos/<repo>` or `SOLUM_UPDATE_API`. GitHub returns only published releases: never a draft or a prerelease. `tag_name` (`vX.Y.Z` or `X.Y.Z`) is compared with `__version__` as numbers.
- At most once a day, only once the user agreed; the time and the release found are kept in `DATA_DIR/solum-settings.json` under `updates`, with the answer and the version hidden by ×. Any failure is silent, and the next try is a day later.
- What's sent: an HTTPS request with a plain `User-Agent` and nothing about the user.
- **Which steps:** `kind` is `mac` (the launcher's `CAN_MOVE_FOLDERS`), `container` (a release build that isn't the Mac app, or compose's `HOST_DATA_DIR`) or `source`.
- For the Mac app the check also keeps the release's `Solum-Builder-X.Y.Z.dmg` (by that exact name), its download address, size and GitHub's `digest` (`sha256:…`). A release without the file or its digest offers only the download link.

## Which repository: the builder's, not the code's (forks)
- The release run writes `solum/_build.py` (`repo`, from `GITHUB_REPOSITORY`) into the image and the Mac app. A fork's own release run builds its own repository in, with no change to the code: it is never offered our releases, nor ours its.
- From source, a clone checks its own GitHub `origin` (`git remote get-url origin`); not a GitHub remote, no check.
- A build with neither (`docker compose up --build`, a local `make mac-app`, a copy that isn't a clone) doesn't check: no question, no setting, and About says the check isn't available for this build.
- A fork with no releases gets a 404, treated as nothing newer.
- Still changed by hand in a fork: `compose.yaml`'s image, the About box's Source link, the Podman example in the guide.
- The tests run as a build the release run didn't make, whether `_build.py` is there or not (the release run writes it before the Mac build runs the suites).

## The Mac app updates itself (`solum/desktop/install.py`, `Desktop.start_update`, D-518)
1. **Asks GitHub again** for the newest release, so a `.dmg` rebuilt since the daily check is checked against its new digest. Nothing newer offered any more, or no answer: nothing changes.
2. **Downloads** the `.dmg` into the caches folder, over HTTPS (or plain HTTP from 127.0.0.1 only, for testing), hashing it as it comes; kept only if its SHA-256 matches GitHub's digest. A file the app downloads carries no quarantine attribute, so the new app opens with no *Open Anyway* (confirmed on the user's Mac).
3. **Unpacks:** `hdiutil attach -readonly -nobrowse`, the app's version must be the release's, `ditto` to a hidden `.Solum Builder-new.app` beside the running app, detach.
4. **Quits** after writing `update.json` in the caches folder and starting a helper (`/bin/sh`, its own session, logging to `~/Library/Logs/Solum Builder/update.log`). Unsaved changes: the page asks first.
5. **The helper** waits for the app to end, moves it aside to `.Solum Builder-old.app`, moves the new one into its place and opens it. **The old copy is kept until the new one has started:** the new app deletes it and `update.json` once its server answers. Still there after 5 minutes: the new app is stopped and the old one put back and opened.

**Falls back to the download link, saying why,** when it runs from source, is translocated (opened from Downloads), runs from the `.dmg` itself, sits in a folder or bundle the user can't write, the release has no `.dmg` with a digest, the digest doesn't match, or the download stops. Nothing changes in any of them.

The check is GitHub's SHA-256 digest, not a signature of our own (the user): it proves the file is what our GitHub release holds, which is what a browser download trusts too. No new dependency.

## Testing without publishing
`releases/latest` can't see a draft, so the Mac install is tested with two builds (from Actions, or `make mac-app` on the Mac with a hand-written `solum/_build.py`), the newer with only `__version__` raised, and a small local server answering like GitHub (a one-off tool, not kept in the repository). The older app is opened with `open --env SOLUM_UPDATE_API=http://127.0.0.1:<port>`. What to see: a wrong digest refuses; the copy run from its disk image says to drag it to Applications first; the update opens the newer version with no prompt and leaves nothing behind (`docs/maintain/mac-app.md`, *Testing the self-update*). The logic, the helper included, is unit-tested on Linux with stand-ins for `hdiutil`, `ditto` and `open`; the page's side in the UI tests.

## Documentation
- Guide: `updating.md` (Docker, Podman, from source), `settings.md`, `mac-app.md` (*Updating*), `troubleshooting.md`, `models.md` (the app no longer says it never goes online), the README.
- Maintainers: `release.md` (publishing is what tells users; the `.dmg`'s name; forks), `mac-app.md` (*The self-update*, *Testing the self-update*).

## Out of scope
- The container updating itself (it would need the Docker socket: root on the host).
- Sparkle or an update feed of our own: GitHub's releases are the feed.
- Release notes inside the app: *What's new* links to GitHub.
- Beta or prerelease channels.
