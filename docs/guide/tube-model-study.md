# Tube model study

How Solum Builder simulates a triode (12AX7, 12AT7, 12AU7): the equations, every fitted number, the data they were fitted to, how far off they are, and the alternatives turned down. The decision is D-426; the fits were made on 2026-12-01 with the `fit-model` skill's triode form (`.claude/skills/fit-model/tools/fit_triodes.py`; the data and method in `worked/triode/`).

## In plain words

A tube behaves differently at the 9–24 V of a starved-plate pedal and at the 150–300 V of an amp. At low voltage its gain factor (μ) is about half what the datasheet says and its curves are shaped differently. No single set of equations fitted both well: either the starved-plate curves or the high-voltage gain came out wrong by a third.

So each tube has **two sets of the same equations**, one fitted to measured low-voltage curves and one fitted to the maker's datasheet curves, and the simulation **hands over smoothly** from one to the other as the plate voltage rises. A plate at 5 V runs almost entirely on the low-voltage set, a plate at 250 V almost entirely on the high-voltage one, and a plate swinging between them (a starved stage clipping, a high-voltage stage driven hard) moves through the hand-over with no jump. Each tube's hand-over point is in the table below.

## The equations

With Va the plate-to-cathode voltage, Vg the grid-to-cathode voltage and softplus(x) = ln(1 + eˣ) (a smooth version of max(x, 0)):

**Cathode current, one law** (Dempwolf, Holters and Zölzer, *A physically-motivated triode model for circuit simulations*, DAFx-11, 2011):

    Ik = G · ( softplus(C · (Va/μ + Vg)) / C )^γ

G sets the current, μ the amplification factor, γ how fast the current rises, C how soft the knee is near cut-off.

**Two laws, handed over by plate voltage:**

    s  = 1 / (1 + (Va/Vx)²)          (Va taken as 0 when it is negative)
    Ik = s · Ik_low + (1 − s) · Ik_high

At Va = 0 the low law carries all the current; at Va = Vx each carries half; at 3·Vx the low law is down to 10 %, at 10·Vx to 1 %.

**Grid current** (no constant floor, D-426):

    Ig = Gg · ( softplus(Cg · Vg) / Cg )^ξ

**Plate current:**

    Ia = max(Ik − Ig, 0) · (1 − exp(−max(Va, 0) / 0.1 V))

Two guards: the plate current is never negative (with a positive grid near Va = 0 the grid would otherwise take more than the cathode gives), and it closes off at and below Va = 0, so a tube can't pull its own plate below its cathode. The 0.1 V gate changes nothing measurable: 0.06 % at 0.75 V, the lowest voltage in the data.

**Capacitances** from the sheets: grid–cathode, grid–plate (the one Miller capacitance multiplies) and plate–cathode.

In ngspice the subcircuit is two behavioural current sources (plate and grid) and the three capacitors. Each card is checked against the fitter's own sums at six bias points from 1 V to 250 V (within 0.01 %, `tests/sim/test_triode.py`).

## The numbers

| | 12AX7 | 12AT7 | 12AU7 |
|---|---|---|---|
| **High-voltage law** G | 0.00179643 | 0.00080348 | 3.62059e-05 |
| μ | 93.7641 | 50.2078 | 15.4155 |
| γ | 1.13968 | 1.97206 | 2.46097 |
| C | 2.93112 | 0.712159 | 0.150435 |
| **Low-voltage law** G_lo | 0.00206889 | 0.00628624 | 0.00139744 |
| μ_lo | 54.0994 | 41.3433 | 16.7524 |
| γ_lo | 1.26671 | 1.83407 | 1.28368 |
| C_lo | 6.20646 | 4.07173 | 3.8827 |
| **Hand-over** Vx | 22.27 V | 43.07 V | 122.6 V |
| **Grid current** Gg | 0.000533909 | 0.0056021 | 0.000430668 |
| ξ | 1.24626 | 2.97961 | 1.32674 |
| Cg | 7.10973 | 2.9384 | 6.40272 |
| **Capacitances** g–k / g–p / p–k | 1.6 / 1.7 / 0.33 pF | 2.2 / 1.5 / 0.2 pF | 1.9 / 1.63 / 1.9 pF |

The numbers are fitted, not physical constants: the low law's μ_lo is not "the tube's μ at low voltage" on its own, because near Vx both laws contribute. The 12AU7's hand-over sits higher (122.6 V) than the others', so a 12AU7 stage with its plate at 100–200 V runs on a mix of both laws; its fit there is in the error table.

## The data

| Tube | High voltage (the maker's sheet) | Low voltage |
|---|---|---|
| 12AX7 | JJ Electronic ECC83S, page 2: plate curves Ug 0 to −4 V up to 375 V, transfer curves at 100–250 V | Blencowe, *Triodes at Low Voltages* (valvewizard.co.uk): Fig. 2 plate curves 0–10 V at Vg 0 to −0.5 V, ten samples averaged; Fig. 3 grid current at Va = 12 V |
| 12AT7 | JJ Electronic ECC81, page 2: plate curves Ug 0 to −6 V up to 400 V, transfer curves at 100–250 V | Blencowe, the same figures (ECC81) |
| 12AU7 | JJ Electronic ECC82, page 2: plate curves Ug 0 to −20 V up to 400 V, transfer curves at 50–300 V | Blencowe, the same figures (ECC82) |

JJ's charts are vector drawings and are read exactly from the PDF. Blencowe's figures are pictures, read by pixel. Capacitances: JJ's sheets (12AX7, 12AU7) and Tube Amp Doctor's 12AT7/ECC81 sheet RT002 (JJ's ECC81 sheet gives none). Every sheet is listed in `data/spec-sheets/README.md`.

**The gap.** Between about 10 V (Blencowe's highest) and 60 V (the sheets' lowest useful curves) there are few measured points: the sheets' lowest curves near their foot, and the 12AU7's transfer curve at 50 V. No published 12AX7 curves for 20–60 V were found (2026-12-01), and none were measured. In that range the hand-over is shaped by the fit, constrained to keep the current rising smoothly, not by data.

## How it was fitted

All twelve numbers together, by least squares on relative error. Each data set (low-voltage plate curves, the sheet's plate curves, its transfer curves, grid current) counts equally, however many points it has. Relative errors have a floor so the feet of the curves, where a drawn line is least exact, don't dominate: 3 % of the sheet chart's full scale, 1 % of Blencowe's, 2 µA for grid current. A penalty keeps the plate current rising with plate voltage everywhere from 0.3 to 450 V, grid from the chart's most negative curve to +2 V; the fitter refuses to write a model that folds back anywhere on that grid. The best of 40 random starts.

## How far off it is

Root-mean-square error of plate current (grid current for the last row) against the data it was fitted to:

| Range | 12AX7 | 12AT7 | 12AU7 |
|---|---|---|---|
| Low voltage, 0–3 V | 11.0 % | 7.3 % | (no points: Blencowe's curves touch below 3 V) |
| Low voltage, 3–10 V | 6.2 % | 4.3 % | 7.0 % |
| Sheet plate curves, below 60 V | 10.7 % (11 points) | 20.0 % (1 point) | 4.7 % (3 points) |
| Sheet plate curves, 60–150 V | 5.8 % | 6.0 % | 9.7 % |
| Sheet plate curves, 150–450 V | 6.6 % | 8.6 % | 6.9 % |
| Sheet transfer curves, 60–150 V | 4.9 % | 9.5 % | 10.1 % |
| Sheet transfer curves, 150–450 V | 6.0 % | 7.2 % | 6.7 % |
| Grid current | 0.6 % | 2.8 % | 1.3 % |

JJ's own plate and transfer charts disagree with each other by several percent in places; the 12AX7's typical figures and its chart differ by up to 6 %.

## The checks

Each model is measured in ngspice against every figure its sheets give that the app can measure (`tests/sim/test_models.py` re-measures them all). Typical figures from the fitted maker's sheets within 10 %; other makers' figures are shown beside the model for comparison, not checked.

**12AX7**

| Figure | Sheet | Model | |
|---|---|---|---|
| JJ typical, 250 V, −2 V: Ia / gm / ra / μ | 1.2 mA / 1.6 mA/V / 62.5 kΩ / 100 | 1.26 / 1.72 / 54.9 / 94.6 | +5 / +8 / −12 (shown, not checked) / −5 % |
| JJ resistance-coupled table, six stages at 250 and 400 V | 0.48–2.45 mA | | +1 to +5 % |
| GE ET-T509B typical, 100 V, −1 V: Ia / gm / ra / μ (another maker: shown, not checked) | 0.5 mA / 1.25 mA/V / 80 kΩ / 100 | 0.47 / 1.01 / 94.9 / 95.8 | −7 / −19 / +19 / −4 % |

JJ's chart itself gives about 59 kΩ at 250 V, −2 V (its typical says 62.5 kΩ); the model is 7 % under the chart there, so that one figure is shown with this note, not checked. What it changes: a 250 V 12AX7 stage with a 100k plate resistor has about 5 % (0.4 dB) more gain than JJ's typical ra would give, far less than the spread between two real 12AX7s. GE's 100 V figures are another maker's tube, shown for comparison and not checked: the model follows JJ's chart, and makers differ (tubes of one type vary by up to ±50 % between samples).

**12AT7**

| Figure | Sheet | Model | |
|---|---|---|---|
| JJ typical, 250 V, −2 V: Ia / gm / ra / μ | 10 mA / 5.5 mA/V / 11 kΩ / 60 | 9.80 / 5.24 / 10.8 / 56.7 | −2 / −5 / −2 / −5 % |
| Electro-Harmonix 12AT7WC, 250 V, −2 V: Ia / gm / μ | 7–16 mA / 4.1–6.8 mA/V / ≥ 45 | within | |
| Tube Amp Doctor resistance-coupled table, three stages at 250 V | 0.6–1.9 mA | | +4 to +6 % |
| Ei-RC typical, 100 V, −1 V: Ia / gm / ra / μ (another maker: shown, not checked) | 3.0 mA / 3.75 mA/V / 16.5 kΩ / 62 | 3.49 / 3.78 / 16.9 / 64.0 | +16 / +1 / +2 / +3 % |

**12AU7**

| Figure | Sheet | Model | |
|---|---|---|---|
| JJ typical, 250 V, −8.5 V: Ia / gm / ra / μ | 10.5 mA / 2.2 mA/V / 7.7 kΩ / 17 | 10.4 / 2.06 / 8.11 / 16.7 | −1 / −6 / +5 / −2 % |

Every checked figure is within 10 %.

## Alternatives turned down

| Form | Low voltage | Sheet curves | At 250 V | Why not |
|---|---|---|---|---|
| One DHZ law with μ falling at low plate voltage (D-426 as first agreed, V0) | 12–15 % | 23–26 % | 12AT7 gm −33 %, 12AU7 gm −34 % | one exponent γ can't serve both: the low-voltage curves want about 1.2, the sheets about 1.7 |
| The same, fitted to the sheets only | off by hundreds of % | 15–17 % | within 10 % | useless for starved plate |
| The same plus an exponent changing with plate voltage | 5–14 % | 15–35 % | 12AT7 gm −27 % | doesn't remove the conflict |
| Two laws with a sharp hand-over ((Va/Vx)⁶ or ¹⁰) | 5–11 % | 10–18 % | 12AT7 gm −25 % | worse fit; the current falls as plate voltage rises at ordinary grid voltages (no tube does that, and ngspice may not converge) |
| A hard switch between the laws at a voltage | | | | the current or its slope jumps: ngspice needs both smooth, and a starved plate crosses the switch every cycle |
| A starved-plate model chosen per circuit | | | | a plate's voltage isn't its supply's (a starved plate swings through the whole low range; a high-voltage stage clipping swings down into it); one circuit can have both kinds of stage |
| Koren's triode with a grid diode (the usual SPICE tube model) | 24 % | 13 % | | its grid diode leaks at a negative grid and moves a high-voltage stage's bias by volts; its exponent fitted below 1, which ngspice can't converge on without a guard (V0) |

## Limits

- **Tubes vary.** Blencowe measured up to ±50 % in plate resistance between samples of one type at low voltage. The model is an average; the bias is set with a trimmer, as for a JFET.
- **10–60 V** rests on few points (above).
- **Grid current** was measured at Va = 12 V only; the model's grid current doesn't change with plate voltage (Blencowe: "negligible for anode voltages between about 3 V and 15 V"; it rises at lower plate voltages, which the model leaves out).
- **Below about 0.3 V** on the plate the gate closes the current off; real tubes pass a little there (Blencowe's curves start at tens of µA at 0 V).
- **Cost.** A 1 s transient of a 250 V common-cathode stage takes about 3.6 s in ngspice at 10 µs steps, 2.25 times V1's single-law card: both laws and the gate are worked out at every step.

## A tube without low-voltage curves, or a model from elsewhere

The fit needs both kinds of data. Blencowe measured four types (ECC81, ECC82, ECC83, ECC88). For another tube, the `fit-model` skill searches for measured low-voltage curves and uses any you supply; without them it fits the sheet's curves with the high-voltage law alone, and the model holds only from the sheet's lowest plate voltage. A stage with its plate below that is warned about.

**A tube model from elsewhere** (a SPICE card found online, most of them Koren's) is usually fitted at amp voltages only, with no low-voltage data behind it. Such a card can be trusted only at the voltages it was made and checked for: at starved plate it may be far off, however good it is at 250 V (the single law above, fitted to the sheets alone, was off by hundreds of percent at 5 V). For a model that holds at starved plate, have the `fit-model` skill fit one from the tube's datasheet and measured low-voltage curves. (Importing a tube card through Tools → Add a model is planned; it will carry this caveat and the same warning.)
