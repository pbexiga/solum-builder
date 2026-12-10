# Model characteristics — spec

Asked by the user, 2026-12-09, while fitting our own ECC88 (PHASES.md, the ECC88 note): "model curves in the app", reached from Parts and datasheets. Scheduled after tube import and before 1.5.0, tubes first. Draft 2026-12-09; answered by the user the same day (see *Answered* at the end). Built 2026-12-09 in three phases (D-486 to D-489). Named *Characteristics*, not *Curves* (the user: "today it's curves, tomorrow it could be something else").

## What it's for

Each model we ship says where it came from (Parts and datasheets, 9c). It doesn't show what the model actually does. A builder choosing between a 12AX7 and an ECC88 for a starved-plate stage, or a BC549C and a 2N5089 for a fuzz, has to trust a sentence, or draw a test circuit. They should be able to see the model's own curves, drawn the way its datasheet draws them, and hold the sheet beside them.

Second: the record text is written for fitting, not for building. *Error of the fit: low-voltage plate 0-3 V 12.8 % rms; …* tells the fitter the fit is sound. It tells a builder nothing they can act on. A builder needs to know what the model is based on and how it differs from the sheet, in one plain line, with the fitting detail one click away.

## What the person gets

### Characteristics for a model
- **Where**: a **Characteristics** button in each model's entry in Tools → Parts and datasheets. The same view opens from a part's part view (*Characteristics…* beside its device curve) and from the inspector's Model row (a small link beside the dropdown), for every part type that has curves.
- **What**: a sheet (wide, as Help's sheets are) with the model's curves drawn the way datasheets draw them. One tab per figure where a type has several. Each figure states its conditions in a line under it, in the sheet's terms (*VCE = 5 V, 25 °C*), so the user can find the matching figure in the datasheet.
- **Only the model's curves.** No curve from a sheet is stored, digitised into the app or shipped. The datasheet link sits at the top of the sheet so the user can open it beside the curves. The user, 2026-12-09: "not a repository of external sheets". The fit-model skill keeps its digitised points in `.claude/skills/fit-model/worked/`, as now, and the app never reads them.
- **Simulated on request** through ngspice, and cached (`solum/cache.py`, keyed on the card, its parameters and the figure's conditions). The second opening is instant. Deleting the cache only costs a re-run.
- **Compare with**: a *Compare with* dropdown at the top of the sheet lists every other model of the same type (yours first, then stock, as the inspector's Model list does); choosing one draws it over the first, in `--plot-before` as *Before* curves are (D-123), with a legend naming each model. It defaults to nothing. For a model you added, it defaults to the stock model of its socket or part (an imported 12AY7 card drawn over our 12AU7, an added BC549 over our BC549C) where one is named.
- **Your own models** get the same curves: an added card is just a card. Add a model gets an optional *Datasheet link* field so the Characteristics sheet and the parts list can link to it.

### The curves, by type
Each type's figures are the ones its datasheets commonly print. Axis ranges come from the model's ratings where it has them (`ic_max`, `va_max`, `pd`), else from the type's default.

| Type | Figures |
|---|---|
| Triode | Plate curves (Ia vs Va, a curve per grid voltage, 0 to the sheet's range), with a **Pedal voltages** toggle (0–30 V, the range where our fits and the sheets part ways, D-426); transfer (Ia vs Vg at two plate voltages); grid current vs Vg. |
| BJT | DC gain vs IC (log IC, at the VCE of its fit); output curves (IC vs VCE, a curve per base current); VBE vs IC. |
| JFET | Transfer (ID vs VGS at its VDS); output curves (ID vs VDS, a curve per VGS). A measured Idss and Vp aren't the model's, so they don't appear here. |
| MOSFET | Transfer (ID vs VGS); output curves; RDS(on) vs VGS. |
| Diode, LED | Forward I-V (log current, 1 µA to its rated current). A zener also gets its reverse knee. |
| Op-amp | Open-loop gain and phase vs frequency (1 Hz to 100 MHz) on the supply of its checks, into their 10 kΩ, compensated as its record checks it; the conditions line gives where the gain falls to 1 and the phase margin. Peak output swing vs a load to ground, 100 Ω to 100 kΩ. |
| OTA | Output current vs input voltage (±150 mV), at 50, 100, 200 and 500 µA of bias; gm vs bias current (0.1 µA to 1 mA, log-log), with the sheet's gm min–max as a bar. |
| CMOS inverter | Vout vs Vin at 5, 9 and 15 V, unloaded (the 4049's sheet's figure, the one overdrive builders use), with a dashed VO = VI line where each curve's switching point is. |
| Behavioural parts (regulators, charge pumps, 555, 34063, HV module) | None: what they do is a few numbers, already in their part views (question 3). |

### The parts list, said for builders
A model's entry, opened, reads top to bottom:
1. **Modelled on**: whose data it rests on, from the record (`fit.sheet`). For example *JJ Electronic's E88CC sheet, and Merlin Blencowe's measurements at low voltage*. A card we didn't fit says *The maker's own card (Texas Instruments)* or *A library card (KiCad-Spice-Library), checked against Onsemi's sheet*. A model you added says *Added by you from 12ay7.lib*.
2. **How it differs**: one plain line, written by the person who fitted it, for our fits only. For example *Draws about 10 % less current than JJ's typical figure at 90 V; below 10 V it follows Blencowe's average, and real tubes vary up to ±50 % there.* A maker's card has no line (it is the maker's own claim). A model you added shows the readings from its check instead.
3. **Characteristics** (the button) and **Datasheet ↗**.
4. **Fit details** (a fold, closed): the figures it was fitted to, the method, the error percentages, the datasheet checks it meets and the ones it is only compared with. Everything shown today stays, one click away. The user, 2026-12-09: the percentages are a fitting guard, not for builders.

The `differs` line is a new record field (`fit.differs`). The fit-model skill asks for it as a fit's last step, and a unit test fails for a fit without one once its type is done (question 4).

## How it works

- **`solum/model_characteristics.py`** (new): `characteristics(sim, model, compare=None) → [Figure]`. A `Figure` is a name, axes (label, unit, log or linear), a conditions line and its series (label, x, y). Each type's figures are a small table of jigs and sweeps. **The jigs aren't written again.** Today they live in two places: the part views' sweeps (`probe._diode` I-V, `probe._transfer`, `probe._triode_jig` and `_plate_curve`) and the datasheet measures (`model_checks`). The shared part moves into one owner (`model_checks`, already "measuring a model the way its datasheet does"), and the probe and the curves both call it (question 6).
- **Endpoint**: `GET /api/models/{id}/characteristics?compare=<id>` → the figures as JSON, through the simulation cache. A model id that isn't known, or a type with no curves, gets a plain refusal.
- **Browser**: `web/model-characteristics.js` (new, D-284): the sheet, its tabs, the compare picker, the conditions line. It draws with `plots.js`' `figurePlot` (each curve on its own x values, log axes labelled with SI prefixes, the compared model in `--plot-before`, a rating dashed, the sheet's bars). It is opened from `tools.js` (the parts list), `panels.js` (the part view) and `inspector.js` (the Model row), each passing only the model id.
- **Record**: `Fit.differs: str` (in `solum/models.py`). `catalogue_entry` gains `modelled_on` (worded from `fit.sheet` and `card_origin`) and `differs`. `parts.js` words the entry's new order. `ModelInfo.datasheet` is already there for an added model to fill.
- **Timing**: a family of 8 plate curves at 200 points each is 8 DC sweeps, well under a second in ngspice. Nothing is computed ahead of time. If a type turns out slower (an op-amp's AC with a big macro-model), its first opening shows *Simulating…*, as a probe does.

## Datasheet links
All 97 stock records have a `datasheet` URL today. Many point at third-party hosts (audiophonics.fr for JJ's E88CC, alldatasheet, archive copies), and those move or die. The Characteristics sheet makes the link more central, so the sheet beside the curves has to open. Options:
- **(a)** Leave them as they are and fix them when someone notices.
- **(b)** A link check: `scripts/` already downloads every sheet listed in `data/spec-sheets/README.md` (D-149). A `make links` checks every record's `datasheet` answers, and becomes a step in `release.md`. A dead link is replaced by the maker's current page or a Wayback Machine copy.
- **(c)** (b), plus a second field `datasheet_archive` (a Wayback Machine URL for every record, captured once). The app offers it when the first link fails: the browser can't tell it failed, so it would show both links always.

**Chosen: (b)** (the user, 2026-12-09). One link per model, kept alive by a check each release. Prefer the maker's own URL where the maker still publishes the part, and a Wayback copy where they don't (the OC44, AC128, the JJ sheets on reseller sites).

**As built** (D-489): `scripts/check_links.py` (`make links`, step 5 of `release.md`) asks every link for its first kilobyte and holds each record's link to a web address alone (`is_web_link`, as Add a model's field). Sites that refuse any script but open in a browser (alltransistors.com, analog.com) are listed to open by hand, not failed. Where neither the maker nor the Wayback Machine had a copy, a copy elsewhere of the revision the record cites was used (BAT48, CA3080, 2SC1815: the user found them).

## Out of scope
- **Sheet curves in the app**, digitised or traced (the user: not a repository of external sheets).
- **Unit-to-unit spread** drawn as bands (Monte Carlo, min–max cards): the curves are one typical unit, said under each figure (question 5 asks about the sheet's min–max at its test point).
- **Temperature**: every figure at 25 °C (germanium's leakage vs temperature would be its own feature).
- **Editing a model or refitting from the curves**: that's the fit-model skill's job.
- **Curves for behavioural parts** (answered: none).

## Decisions
- D-486: the feature (model curves only, simulated and cached, never sheet curves; compare with one model of the same type; where it opens); the triode's figures.
- D-487: `fit.differs` and the parts list said for builders (Modelled on, How it differs, Fit details folded).
- D-488: the semiconductors' figures, and the jigs in one owner (`model_checks`).
- D-489: the chips' figures, Add a model's *Datasheet link*, and `make links`.

## Phases (as built)
- **M1 — Tubes**: `model_characteristics` with the triode's three figures and the pedal-voltage toggle; the endpoint and cache; `web/model-characteristics.js` with compare; the Characteristics button in the parts list, *Characteristics…* in a triode's part view and the inspector's Model row; `fit.differs` for the four tubes; the parts list's new order for every model (Modelled on, How it differs where written, Fit details folded). *Accept when:* the ECC88's plate curves open from all three places, our 12AU7 draws over an imported tube card, and a second opening comes from the cache.
- **M2 — Semiconductors**: BJT, JFET, MOSFET, diode and LED figures (the jigs moved into one owner first, the part views calling it), and the `differs` lines for their fits (23 BJTs, 8 JFETs, 4 MOSFETs, 13 diodes, 6 LEDs; each written from the fit's record, for the user to read). *Accept when:* every stock model of those types draws, and the probe's device curves are unchanged (their tests and snapshots pass as they are).
- **M3 — Chips, links and the guide**: op-amp, OTA and inverter figures and their `differs` lines; Add a model's datasheet link field; `make links` and its `release.md` step, dead links replaced; the spec to `docs/specs/`. The guide (`models.md`'s Parts and datasheets, a screenshot of the Characteristics sheet) went to the docs pass that followed (the user, 2026-12-09). *Accept when:* every model with a type in the table draws, and `make links` passes on every record.

## Answered (the user, 2026-12-09)
1. **Conditions fixed** per model, from its record and type; the triode's pedal-voltage toggle is the one switch. (Why one might change them: a fuzz runs its BJT at VCE ≈ 1 V where the sheet's figure is at 5 V, an op-amp on 9 V single where the sheet's is ±15 V. The part view already shows the part at its own point in the circuit, so the sheet-style figures stay fixed; fields only if a real use turns up.)
2. **Compare with one other model**, chosen in a dropdown of the same type; none by default, an added model's socket or part stock model where named.
3. **No curves for behavioural parts**: they'd add nothing to a circuit.
4. **`differs` lines type by type**, each read by the user before it's committed; none for library cards (their checks are in Fit details), none for makers' cards.
5. **The sheet's min–max at its test point** (`DatasheetRange`) drawn as a bar on the matching figure.
6. **The jigs move into one owner** in M2; the probe's device curves call it.
7. **Datasheet links: (b)**, a link check each release (`make links`, a `release.md` step); a dead link replaced by the maker's current page, or a Wayback Machine copy where the maker no longer publishes it.
8. **Named *Characteristics*** (button, sheet, module names).
