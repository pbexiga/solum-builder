# Releasing a version

The same steps every time, whoever does them. An agent asked to release follows this page
in order, does the steps marked *(agent)*, and stops for the maintainer at the ones that
are theirs: merging, approving and publishing (D-331). The agent tags only when the
maintainer says to (D-490).

1. **Clean tree on `main`,** everything merged that is going in. While `v2` exists `main` is
   version 1; releasing 2.0 has steps of its own before these ([Branches and versions](branches.md#releasing)).
2. **`make full`** green: `make check`, `make accept` and `make layout`, one after the other
   (D-1016). Go through the user's test list for
   anything changed since the last release.
   The Python packages are the ones `requirements.txt` pins (D-469); they were last moved
   in step 14 of the previous release, never this close to one.
3. **Version.** `__version__` in `solum/__init__.py`, the one place it's set (D-305):
   `pyproject.toml`, `/api/health`, Help → About, the exports and the Mac app's `.dmg` read
   it. `X.Y.Z`: Z for fixes and small additions, Y for something new to install or a
   feature users would look for in the release notes, X for a change that breaks
   people's files or setups (D-328). *(agent)* Propose the number from what changed since
   the last tag (`git log <last tag>..main`, the D-entries added since), with a line on
   why, and let the maintainer agree it; then the bump goes in its own release pull
   request, with nothing else in it but the notes it needs.
4. **Format changes.** If the circuit schema changed, its migration and old-version
   fixture are in; `make schema` regenerates `docs/circuit.schema.json`.
5. **Library.** `python3 scripts/models_index.py` leaves no diff; no model is flagged
   *Decide*; `THIRD-PARTY-NOTICES.md` covers anything new. `make links` passes: every
   model's datasheet link answers (open the ones it lists by hand in a browser). A dead link
   is replaced by the maker's current page, else a copy of the revision the record cites
   (D-489).
6. **Docs.** The guide's pages and screenshots match the app; the README's install and
   update steps still work.
7. **Build the image:** `make image`, then run it against an empty data folder and open a
   starter, run it, render audio (`python3 scripts/smoke.py http://127.0.0.1:8000` does all
   but the audio). The image is built on x86-64 and ARM64 alike (D-327); the release run
   builds and smoke-tests it on both ([The Linux check](#the-linux-check)). When anything
   about ngspice or the Dockerfile changed, run `make check` and `make accept` on both
   (an Apple Silicon Mac with Podman is an ARM64 machine).
8. **Build the Mac app** on an Apple Silicon Mac: `make mac-app` (it runs the tests and a
   smoke test itself; [Building the Mac app](mac-app.md)). Quit any copy of the app first.
   Open `dist/Solum-Builder-<version>.dmg`, drag the app to Applications, open it, run a
   starter, export a build package, render a clip, and quit: nothing left in Activity
   Monitor. Once in a while, and when what it bundles changed, on a clean user account.
   To check the runners before tagging: Actions → **Release** → Run workflow on `main`,
   Approve; the Linux check runs too, and the `.dmg` comes back as the run's artifact.
9. **Fresh-clone check** *(optional)*: clone into a new folder, `make dev-image`, `make check`,
   `docker compose up --build`, open the app. The release run's Linux check builds and runs
   the image on a clean machine (D-346); do it by hand when the check is off, or after a
   change to `compose.yaml` or `.env.example`, which it doesn't use.
10. **Tag** *(agent, when the maintainer says; D-490)* `vX.Y.Z` on `main`'s merged commit and push the tag (`git tag vX.Y.Z`,
   `git push origin vX.Y.Z`).
11. **Approve the release build.** The tag starts the **Release** workflow
   (`.github/workflows/release.yml`, D-330, D-346). The Linux check starts at once
   ([The Linux check](#the-linux-check)); the Mac build waits in the `release` environment
   until you click **Review deployments → Approve** on the run. Then GitHub's macOS runner
   checks the tag is `v` + `__version__`, runs the same `make mac-app` (tests, app, smoke
   test, `.dmg`) and attests where the `.dmg` came from (about 20 minutes). When the Mac build
   and both Linux rows are green, the `draft` job makes a **draft release** with the `.dmg`
   and its `.sha256`, and the `image` job checks the two processors' Docker images join into
   one; nothing is named yet ([The published image](#the-published-image)). Any of them red:
   no draft and no image.
12. **Finish the draft.** Download its `.dmg` and open it on your Mac: it must ask for Open
   Anyway (it's the downloaded one now), then run a starter. Paste *What's new* into the
   notes (drafted in step 13; the template, `packaging/mac/release-notes.md`, has the rest: the Open Anyway steps, that
   it's signed by us and not by Apple, `make mac-app`, how to check the download, Docker's
   update). Once the app is signed by a Developer ID, replace the template's "Why macOS asks"
   paragraph. Then **Publish release**: the **Publish** workflow names the Docker image
   `<version>` and `latest` (a minute; check it went green). Then, in an empty folder, the README's Docker steps
   (download `compose.yaml`, `docker compose pull`, `docker compose up -d`): it must pull the
   new version (Help → About) and run a starter. **Publishing is what tells users:** the
   apps that check for updates ask GitHub's `releases/latest`, which never returns a draft
   or a prerelease, so the line *Solum Builder X.Y.Z is out* shows up (within a day) only
   once this release is published (D-517).
13. **What's new** *(agent, while the build runs)*: drafted for the maintainer to edit and
   paste, never published by the agent. From `git log <last tag>..v<new>`, the pull
   requests merged since and the D-entries added since: what a user would look for, in
   the guide's plain words (DESIGN.md), not how it was built. Grouped as **New**,
   **Better**, **Fixed**, a line each, the biggest first; anything that changes what
   people must do (a moved folder, a migration, a new requirement) at the top, said
   plainly. No D-numbers, branch names or test counts. Given to the maintainer as
   Markdown in the conversation, ready to paste under the draft's *What's new* heading.
14. **Newer packages for the next version** *(agent, once the release is published)*: on a
   branch off `main`, `make constraints UPGRADE=1` moves every pin in `requirements.txt` to
   the newest (D-469); then `make dev-image`, `make check` and `make accept`. A package
   that breaks something: fix our code if the fix is small, or hold it back with an upper
   bound in `pyproject.toml` and a line in the pull request on why. The pull request has
   nothing else in it and lists the packages that moved a major version. Done now, the
   new versions get the whole cycle of use before they ship. Between releases, only a
   security fix GitHub flags moves a pin early.

## The Linux check

What a local run misses is the other architecture (Podman on an Apple Silicon Mac is ARM64;
a Linux PC is usually x86-64) and a clean machine. So the release run builds the Docker
image on GitHub's x86-64 and ARM64 runners from a clean checkout of the tag and smoke-tests
it, beside the Mac build (D-346). The test
suites aren't run there: the maintainer and the agent run `make check` and `make accept`
before every pull request.

- **What runs.** The `linux` job, two rows on the run's page at the same time, **Linux image
  (x86-64)** and **Linux image (ARM64)**. Each builds the
  runtime image as `make image` does (its layers kept between releases in GitHub's cache,
  so the ngspice build runs only when the Dockerfile or its recipe changes), starts it on
  empty data and cache folders as compose does, and runs `scripts/smoke.py` against it:
  `/api/health` (the native engine, ngspice 44.2, the version is `__version__`), the page
  and its scripts, four starters (TS808, Rat, Big Muff, Fuzz Face) through DC, frequency,
  transient and stages with no error in Problems, and the build package's four PDFs.
  About 5 minutes (8 when the cache is cold), no secrets, read-only. The same script runs
  against any server: `python3 scripts/smoke.py http://127.0.0.1:8000` checks a local
  `docker compose up` (step 7).
- **A red row** means no draft release: the Mac build may finish, but `draft` doesn't run. GitHub
  emails whoever started the run (pushed the tag). Open the job and read the failed step
  and *The server's log*. A real failure: fix it on a branch, merge, and release a new patch
  version. A runner's hiccup: **Re-run failed jobs** on the run; when they pass, `draft`
  runs. Don't move a published tag; an unpublished one may be deleted and pushed again
  (`git push origin :vX.Y.Z`, then tag the fixed commit).
- **The switch: repository variable `LINUX_CHECKS`** (Settings → Secrets and variables →
  Actions → Variables), no code change: unset or `both` runs both rows; `x64` only x86-64;
  `arm` only ARM64; `off` none (the draft then waits only for the Mac build). Any other
  value runs both.
- **Removing it:** delete the `linux` job, and `linux` from the `draft` job's `needs` and
  its `if` (`needs.linux.result …`); the `image` job goes with it.

## Check for updates, and forks

The apps ask `https://api.github.com/repos/<repo>/releases/latest` once a day, if the user
agreed (D-517). `<repo>` is the one the build came from: the release run writes
`solum/_build.py` (`repo`, from `GITHUB_REPOSITORY`) into the image and the Mac app, and a
clone run from source uses its own GitHub `origin`. A build without `_build.py` (`docker
compose up --build`, a local `make mac-app`, a copy that isn't a clone) doesn't check and
has no setting. The tag must be `vX.Y.Z` (or `X.Y.Z`): anything else isn't offered.

The Mac app installs the new version itself (D-518) from the release's
`Solum-Builder-X.Y.Z.dmg`, found by that exact name, and only once its SHA-256 matches the
`digest` GitHub records for the file. Don't rename or re-upload the `.dmg` by hand after
publishing; a release without it offers only the download link.

- **A fork** needs no change to the code: its own release run builds its own repository in,
  so it is never offered our releases, nor ours its. A fork with no releases gets a 404,
  which counts as nothing newer. What a fork still changes by hand: the image in
  `compose.yaml` (`ghcr.io/pbexiga/...`), the About box's Source link (`web/help.js`), and
  the Podman example in `docs/guide/updating.md`.
- **To try it without publishing,** point `SOLUM_UPDATE_API` at a server that answers like
  GitHub (`<api>/releases/latest` with `tag_name` and `html_url`), and run from source.

## The published image

From a tag, each Linux row pushes the image it has just smoke-tested to GitHub's registry
by its digest, with no name (the same layers, from the build's cache) and no provenance
attestation, so the package page lists only linux/amd64 and linux/arm64. When both rows and
the Mac build are green, the tag's `image` job checks the two join into one and leaves
their digests as the run's `image` artifact (kept 90 days). **Publish release** starts the
**Publish** workflow (`.github/workflows/publish.yml`): it finds the tag's green Release run,
joins the two into one name that serves either processor, `ghcr.io/pbexiga/solum-builder`,
and tags it `<version>` and `latest` (D-473, D-476). A draft that's never published puts
nothing out. This is what `compose.yaml` pulls; it still builds from the Dockerfile when it
can't.

- **Nothing to set up.** A package a workflow pushes with the run's own token takes the
  repository's visibility and is linked to it: 1.4.0's came out public by itself.

- **Not when a row is off.** With `LINUX_CHECKS` set to `x64`, `arm` or `off`, nothing is
  published, and the Publish workflow fails (red, nothing named): an image for one
  processor would replace `latest` for everyone. Re-run the tag's Release run with both
  rows, then re-run the Publish run.
- **The registry keeps its own copy.** Deleting a release or a tag on GitHub leaves its image
  where it was, and `latest` still points at it. **A bad release:** on the repository's
  **Packages → solum-builder → Package settings** (or *Manage versions*), delete the bad
  version, then point `latest` back at the last good one:
  `docker buildx imagetools create -t ghcr.io/pbexiga/solum-builder:latest ghcr.io/pbexiga/solum-builder:<good version>`
  (after `docker login ghcr.io` with a token that may write packages). A re-run of the
  Publish run overwrites both names.
- **Leftovers.** A run that pushed one row and then failed, or a draft deleted unpublished,
  leaves untagged versions on the Packages page; delete them there, or leave them (they are
  never pulled).

## Once, in the repository's settings

- **Environments → New environment `release`**: Required reviewers, yourself; *Prevent
  self-review* off (you are the one who tags). Deployment branches and tags: *Selected*,
  the tag rule `v*` and the branch `main`.
- **Rules → New tag ruleset** for `v*`: restrict creations, updates and deletions, with
  yourself (repository admin) in the bypass list, so only you can push a release tag.
- **Signing, when there's an Apple Developer account** (the workflow signs only when they
  exist): in the `release` environment's secrets, `MACOS_CERT_P12` (the Developer ID
  Application certificate and its key exported as `.p12`, base64: `base64 -i cert.p12 | pbcopy`),
  `MACOS_CERT_PASSWORD`, and for notarising `NOTARY_KEY` (the App Store Connect API key's
  `.p8` text), `NOTARY_KEY_ID`, `NOTARY_ISSUER_ID`. Environment secrets reach only jobs you
  approved; pull requests never run this workflow. A leaked certificate: revoke it in the
  Apple account and make a new one.
