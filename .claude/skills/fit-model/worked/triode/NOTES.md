# Triodes (12AX7, 12AT7, 12AU7): how they were fitted

The method, D-426; the full account with every number, `docs/guide/tube-model-study.md`.

## The model
`fit_models.Triode` (scripts/fit_models.py), written out by `fit_models.triode_card`:
- two Dempwolf–Holters–Zölzer cathode laws, Ik = G·(softplus(C·(Va/μ + Vg))/C)^γ, one fitted
  to low plate voltages and one to high;
- handed over by plate voltage: Ik = s·Ik_low + (1 − s)·Ik_high, s = 1/(1 + (Va/Vx)²);
- grid current Ig = Gg·(softplus(Cg·Vg)/Cg)^ξ, no constant floor;
- Ia = max(Ik − Ig, 0)·(1 − exp(−max(Va, 0)/0.1 V)): never negative, nothing below Va = 0.

Twelve numbers. A sharper hand-over (s with (Va/Vx)⁶ or ¹⁰) was tried and fits worse, and
folds back (plate current falling as plate voltage rises) at ordinary grid voltages.

## The data (`data.json`)
- **The maker's sheet**, plate and transfer characteristics, read exactly from the PDF's
  vector drawing: `digitize.py SHEETS_DIR` (JJ's ECC83S, ECC81, ECC82 in data/spec-sheets).
  Dashed pieces are chained to their solid curves; a curve broken by its label is bridged.
  Each chart's labels are listed in the script, in the order the curves leave the axis.
- **Low voltage**, Blencowe's *Triodes at Low Voltages*, Fig. 2 (0–10 V, ten samples
  averaged) and Fig. 3 (grid current at Va = 12 V), raster, read by pixel: `blencowe.py`
  (frame pixels found by hand and written in the script). Blencowe measured the ECC81, 82,
  83 and 88 only.
- `v0/`: the V0 spike (Koren with a grid diode, DHZ, DHZ with μ falling at low plate
  voltage), kept because D-426 cites it.

## Fitting (`tools/fit_triodes.py`)
Least squares on relative errors with a floor (3 % of the sheet chart's full scale, 1 % of
Blencowe's, 2 µA for grid current), each data set weighted equally, and a penalty keeping
plate current rising with plate voltage (grid from the chart's most negative curve to
+2 V). Best of 40 starts, about a minute per tube. The fitter refuses to write a model that
folds back anywhere on that grid.

## A tube with no low-voltage curves
Search first (Blencowe's paper, valve forums with measured curves, a user's own); use what
the user supplies. Without any, the fitter fits the sheet alone, the high law only, and
writes `params.va_min` (the sheet curves' lowest plate voltage): a starved stage on that
tube is warned about (a rule, V4). Grid current is needed either way (a sheet's or a
measured curve): the fitter stops without it.

## Checks
Every figure the sheets give that `model_checks` can measure: typical characteristics at a
fixed bias (`ia`, `gm`, `ra`, `mu` with `va`, `vgk`), resistance-coupled tables (`ia` with
`b_plus`, `ra`, `rk`), min/max rows. 10 % for typical figures. **`tol` is in the quantity's
own units** (amps, siemens, ohms), not a fraction: the fitter writes 10 % of the figure.
