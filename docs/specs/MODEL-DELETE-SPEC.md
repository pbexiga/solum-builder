# Deleting an added model, and a circuit whose model is missing — spec

Asked by the user, 2026-12-10; built 2026-12-11 to 12 for 1.6.1 (D-506, D-507, D-508). The guide's pages: `models.md`, *Deleting a model you added* and *A circuit naming a model you don't have*.

## What it's for

Tools → Add a model saves a card to `DATA_DIR/models/<type>/<id>.json` with its card file (D-192), and since 1.6.0 a pick from the KiCad-Spice-Library does the same (D-498). Until this, nothing in the app took one away: a builder who tried three 2N5457 cards kept all three in every Model list, and couldn't tell which of their circuits used one.

The other side: a circuit naming a model this copy doesn't have (from another machine, or after a delete) opened, drew and got the `model-missing` Problem (D-288), which stops the simulation, with no way in from there.

## What the person gets

### Delete… in Parts and datasheets (D-506)
1. A model you added (tagged *Yours*) has **Delete…** beside *Characteristics* and *Datasheet ↗*. Stock models have none, and the server refuses them. Not in a part's form: deleting from a part that uses it is the wrong moment.
2. It opens a sheet over the parts list that says where the model came from (*It was added from acme.lib*; a KiCad-Spice-Library card can be added again from that tab, a file only from that file) and what uses it:
   - *Not used by any saved circuit or block.* → **Delete**.
   - Or every saved circuit and block naming it (each with its version), all ticked to start, the circuit open now first (as edited, saved or not); final versions greyed with no tick box, *read-only: it will name the missing model when opened*.
   - **Replace with**: the models that fit the drawn parts with nothing else changed (same type and polarity, as many halves, a zener for a zener, an adjustable regulator for one, a tube whose heater is wired the same), its stock twin first.
3. **Replace and delete** saves the ticked files with the replacement (ordinary saves, one more on the minor, D-075), then deletes the model for good: its record and card leave `DATA_DIR/models`, and it leaves the running library. With nothing ticked the button says **Delete**. Every ticked file is checked first, so a refusal writes nothing.
4. The open circuit, ticked, gets the swap as an edit (one undo step, *Use 1N4148 for D-acme*, *Not saved*), never saved for you. Its Problems are checked again afterwards.

### Add a model after Add (D-507)
A pop-up, *Added <name>*, with its type and readings; **OK** goes back to the search's list (searched again) or the file's next card not added. The KiCad-Spice-Library search marks a card already added (and its copies in other files) *added (<name>)*, and a part's heading names every model of it you have.

### A circuit whose model is missing (D-508)
1. **The notice on open**: when the first check after a circuit opens finds a missing model, a notice over the top of the canvas, a line per model with the parts naming it. After that it follows the checks (a mended model's line goes) until it's closed.
2. **Replace with** in it (the user's *Use another model*): a list (what those parts' Model box offers; a D only plain diodes and a Z only zeners, so no ref changes; yours first), starting on our own model of the same part (1N4148 for `1N4148-kicad`) or else on *Choose a model…* with Use greyed, and **Use**: every part naming it changes, one undo step. Nothing is known of the missing card, so a transistor's NPN or PNP is the user's to match.
3. **Search KiCad-Spice-Library** and **Add a model…** in the notice, **Find it in the KiCad-Spice-Library** and **Add a model…** as the Problem's links: Add a model on that tab (Find filled with the name less a `-kicad` tail; before the download the tab offers it) or on *From a file*. Each card picked starts named after the missing model until one is added, so adding it mends every circuit naming it, with no edit to them.
4. After a model is added or deleted, the open circuit is drawn and checked again, as after an edit.
5. The Problem stays one per part. Its fix: *Find it in the KiCad-Spice-Library or add its card with Add a model, under the name {model}, so every circuit naming it works again; or open {ref} and choose another model.*

## How it works

- **Who uses a model**: `CircuitStore.using(model_id)`, from the index's `models` column (`part_models`, kept in step by file time and size, so only changed files are read), for circuits and My blocks, every version.
- **API**: `GET /api/models/{id}/uses` (the files, each with version and whether it's final, and the stand-ins); `POST /api/models/{id}/delete` with the stand-in and the ticked circuits and blocks (`replace_model`, then `model_import.delete_model` beside `save_model`, then `ModelLibrary.remove`, which moves the fingerprint on). Stand-ins: `ModelLibrary.stand_ins`, its stock twin first (`stock_twin`, D-486).
- **The browser**: `web/model-delete.js` (the sheet; `deleteRows` its rows, no DOM), `web/missing-notice.js` (the notice), `web/problems.js`'s `missingModels`, `missingChoices` and `kicadQuery` (no DOM), `GET /api/models/same-part` (`community_models.same_part`, where Use another model starts), `web/editor/fields.js`'s `modelChoices` (the Model box's list, one owner), the Problem's buttons in `web/panels.js`'s `renderProblems`, `addModelSheet`'s and `cardForm`'s `named`; the root's `swapModel` (both swaps) and `refreshModels`.

## Out of scope
- Renaming an added model, or updating it from a newer card in place.
- An undo for the delete.
- Deleting stock models.
- Replacing a model in saved files without deleting it (a possible later addition).

## Answered (the user, 2026-12-11)
1. Deleted for good, after the confirm.
2. A model in use can be deleted, after the sheet names what uses it.
3. A notice on open as well as the Problem, with **Use another model** in it (9).
4. The sheet lists what uses it, each ticked, with **Replace in the ticked ones** ("I may want to replace two of five").
5. One Problem per part, as before.
6. The Find button shows before the collection is downloaded.
7. Delete only in Parts and datasheets.
8. Released as 1.6.1, as part of 1.6.0's import that was missed (an exception to D-328).
10. Final versions are listed greyed and left alone.
11. The open circuit is never saved for the user: the swap is an edit in it.
