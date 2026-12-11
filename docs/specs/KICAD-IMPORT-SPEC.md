# Importing from the community KiCad-Spice-Library — spec

Asked by the user on 2026-12-10, for 1.5.2. Built 2026-12-10 to 2026-12-11 (D-497 to D-503). It builds on Add a model (D-192, D-195, D-441, D-481 to D-485): everything after a card is picked is Add a model as it was.

## What it's for

Adding a model meant hunting for a SPICE file on a maker's site. The [KiCad-Spice-Library](https://github.com/kicad-spice-library/KiCad-Spice-Library) is a community collection of about 52,000 cards in 2,000 files (makers' folders, `uncategorized/spice_complete`, Bordodynovs' and others). Tools → Add a model can now search it and bring a card in as if its file had been chosen.

It isn't KiCad's (a community project, not owned by KiCad): the app names it as the repository does and says whose it is. It is GPL-3.0 as a collection, each card under its maker's terms; it is never shipped, only downloaded when the user asks (THIRD-PARTY-NOTICES).

## What the person gets

1. **Add a model in two tabs** (D-502): *From a file* and *From the KiCad-Spice-Library*. One card form, in both.
2. **The download** (D-497): before it, one line saying what it is and its size (about 13 MB), and **Download**, with progress (about 10 s). It's the app's only fetch on the user's behalf: the request and a generic `User-Agent`, nothing else. Kept in `CACHE_DIR` (safe to delete). After it: *Downloaded 10 Dec 2026 · 52,108 models · 63 MB*; opening the tab asks GitHub (one call) whether there's a newer copy: *Up to date*, or *An updated library exists* with **Update**; **Remove** frees the space. Offline: a plain message, and the file tab still works.
3. **The search** (D-498, D-500, D-501): **Find** (two characters or more) and a kind filter (diodes and LEDs, transistors, JFETs, MOSFETs, op-amps, triodes, OTAs, CMOS inverters, *Unrecognised*). A part's versions grouped under it (`2N3904`, `2N3904-OnSemi`, `2N3904_Cordell`), ranked as the collection's own search window does (a maker's folder first, then `spice_complete`, then the rest), the first *suggested*; the same card in several files listed once. Each row: name, kind, the folder as a hint of its source. Subcircuits whose kind can't be told from their own lines (triacs, logic, regulators, 555s, optocouplers) are hidden unless *Unrecognised* is chosen; a line says how many matched.
4. **A card picked** opens its page in the tab (D-502): its file and kind, then the card form, checked at once as every part type the card fits (D-502); **Back** returns to the results as they were. Named `<part>-kicad` (`-mine` if taken).
5. **A part we have** (D-499): marked *we have our own (2N3904)*; its page says how theirs compares, and **Compare with ours** shows our record's datasheet checks run on their card too (the sheet's figure, ours, theirs, ✓/✗) and the Characteristics with theirs over ours; then **Use ours** (nothing imported) or **Import theirs**.
6. **Where it came from**: the record's source is the file on GitHub at the commit downloaded; the parts list says *Added by you from the KiCad-Spice-Library's Models/…/BJT.lib at 3d7c89f*. An import's refusal ends *(In the KiCad-Spice-Library's Models/….)*.
7. **From the parts list** (D-503): Tools → Parts and datasheets has *Not here? Search the KiCad-Spice-Library* under Find; it opens Add a model on the collection's tab, its Find holding what was typed, the same search (one module, one endpoint).
8. **Subcircuit types** (D-501): besides op-amps, MOSFETs and triodes, a `.subckt` can be added as a transistor (one or two Q elements: Darlingtons like the TIP120), an OTA or a CMOS inverter, with their pins guessed from node names, chip pin numbers or the maker's comment.

## How it works

- **Fetch** (`solum/community_models.py`, D-497): the branch's newest commit from GitHub's API, then that commit's tarball from codeload, one request each. Unpacked by our own code: only text files under `Models/`, no paths outside, no links, size and count caps; written to a temporary folder and renamed to `CACHE_DIR/kicad-spice/<commit>/` when whole. Never git, never the collection's `Supported.pickle` or scripts.
- **Index**: every file through Add a model's parser (`model_import.cards_in`) into the commit folder's own `index.sqlite` (name, type, kind, node count, digest, file), rebuilt when its version is older (D-008).
- **Search**: `GET /api/models/community/search` (`community_models.search`), server-side, first 200 cards in whole parts.
- **Pick**: the request names the file (`collection`); the server reads it from the download (only files its index holds) and runs the existing import. An added `.subckt` carries only the definitions it reaches.
- **Compare**: `POST /api/models/community/compare` (`solum/model_compare.py`).
- **Failures**: one user error, `CommunityError` (in `USER_ERRORS`), each saying what to do: no connection, refused or rate-limited, moved, a broken or oversized download, a full disk; nothing is kept from any of them.
- **Browser**: `web/add-model.js` (the tabs), `web/community-models.js` (the download), `web/community-search.js` (the search, used by both ways in), `web/community-compare.js`, `web/model-card-form.js`.

## Tests

Unit tests fake the fetch (every failure above, unpacking refusing `../` and links, the index from a small tarball, the search and its ranking). The UI tests download a small tarball from a server on this machine (`Source` is read when a fetch starts, D-503), search, pick, compare and remove; no test touches the network.

## Out of scope

- Other libraries (LTspice's, a maker's site); maybe *From a link…* later, sharing the fetch.
- Shipping or bundling any of it; checking the cards against datasheets (that's our own fits' job, `fit-model`).
- Cards Add a model can't take: 555s and regulators (ours run from the sheet's figures, D-501), logic, optocouplers and vactrols (a part type of their own, later), PSpice-only cards ngspice can't run.
