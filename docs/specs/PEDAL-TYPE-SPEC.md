# Pedal type: spec

Asked for by the user, 2026-12-28; settled with them 2026-12-29; built as D-530. This is what was built.

## What it's for
A circuit says what its pedal is (overdrive, fuzz, compressor…) without the person having to know which tag word to type. **A label only:** nothing in the simulation, the sound or a rule goes by it. solum-player will show it beside the pedal's name.

## What the person gets
- **Properties has a *Type* list**, apart from Tags, and once it's set ***and also*** for a combined pedal. Tags stay for any words (*germanium*, *blues*).
- **The types:** boost, overdrive, distortion, fuzz, octave, compressor, preamp, EQ, filter / wah, modulation, delay, other. No *None*: a circuit without a type hasn't had one chosen yet.
- **A circuit with no type shows the best guess**, *Detected: Fuzz*, to **Keep** or change: under the list in Properties, and in a small note after a save. The save has gone through by then. Ignored, nothing is written, and it's asked again only the next time the circuit is opened and saved.
- **Open** shows the type's chips before the tags'; `type:fuzz` searches by either type, and `tag:fuzz` finds types too.
- **New from starter** goes by the main type; the *Tube* section stays, by the `tube` tag, looked at first.
- **Blocks don't change:** tags and sections of their own.

## How it's kept
- `type` in the circuit file (schema 54): one or two of the words, the main one first, or missing.
- The migration moves the first two type words out of the tags, in their order; a third stays a tag. A type word typed as a tag later is left alone.
- The names and their order are in `library/sections.json` (`types`); the words themselves in `PedalType` (`solum/circuit/schema.py`), held together by a test.

## Detecting
Measured, never by its name or its parts: the gain and harmonics of a 200 Hz note at three levels, the knobs as drawn (`solum/pedal_type.py`). Boosts and compressors are told well; overdrive, distortion and fuzz overlap, so theirs is a guess. Silence, a circuit that won't run, and a clean one that isn't louder have none. The rules, and how all the starters came out, misses included, are in D-530. It takes a few short simulations, so it runs when Properties opens and after a save, never on an edit.

## For solum-player
`.solum` will carry the same `type`. The player only shows it, and a word it doesn't know is shown as it is.

## Out of scope
Detecting octaves, EQs, filters, modulation and delays; a mark for DSP pedals; types for blocks.
