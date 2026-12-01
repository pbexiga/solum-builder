# Calculators: Ohm's law, LED resistors, pot tapers, battery life

What was built in C1–C3 (2026-11-30 to 2026-12-01), from the user's notes in the root `TODO`, and why. The decisions are D-421 (Ohm's law, LED resistors), D-422 (pot tapers) and D-423 (battery life); where one disagrees with this page, the decision wins. The user's guide pages are `docs/guide/tools.md`, `formulas.md` and `power.md`.

## What it's for

Tools → Calculators… had Filter, Voltage divider, Parallel and series, and Decibels; Tools also has the resistor colour code and the unit converter (capacitor codes). The user doesn't want calculators "just because": only the sums a builder still does by hand at the bench. Circuit-specific calculators are out (drawing the circuit does them better).

Chosen: **Ohm's law** (the most common bench sum), **what resistor for an LED**, **making one pot act as another** ("I have a 500k, I want a 250k") and **battery life** shown live from the circuit's own draw. Two of them turned out to be explanations rather than calculators, so they are Help sheets.

Turned down (with the user, 2026-11-30): tolerance spread (interesting, changes nothing you buy), LC resonance (wah only, rare), resistor thermal noise, op-amp gain and GBW (the frequency chart covers it), stage converters (need circuit building), a standalone battery calculator (the live line uses the real circuit).

## Ohm's law (C1, D-421)
- A calculator in Tools → Calculators…, laid out as Filter is: **fill in two of Voltage, Current and Resistance, leave the third blank** to find it. Typed with units at the edges (`9`, `2m`, `4k7`; `parse_value` owns parsing).
- The answer: the third value, the **power** in the resistor, the **nearest standard values** each side (E12 / E24 as Filter offers) with the current each gives, and **whether a ¼ W resistor copes** (the user has one resistor type, ¼ W).
- Server: `ohms_view` in `solum/calculators.py` (one owner of the sums, not the browser); the picker item in `web/tools.js`.

## LED resistors, a Help sheet (C1, D-421)
An LED mode was built in the calculator and dropped after the user tried it: the question is better answered by a chart. Help → *LED resistors*: the current each E6 resistor from 1k to 22k gives a red, green, blue and white LED on 9 V, from the LED models (`led_chart`), suggestions for a status LED, how the resistor changes the LED, and the sum.

## Pot tapers, a Help sheet (C2, D-422)
First proposed as a taper-faker calculator (a pot and added resistors against a target pot, with a "within %" line). The source (R.G. Keen, *The Secret Life of Pots*, GEOFEX) showed that a variable resistor can't be given an audio feel, and our two-segment audio taper would make a % gap mislead, so it became Help → *Pot tapers*:
- what a taper is;
- a 500k as a 250k, with a drawing per wiring: across lugs 1–3 for a volume (taper unchanged), across lug 1 and the wiper for a variable resistor (bent towards reverse audio);
- a swap form (`/api/tools/pot-swap`, `pot_swap_view`) with the common swaps folded under it;
- the volume knob's level in dB for each taper and with a ¼ resistor from the wiper to lug 1 (an audio feel) or lug 3 (`/api/guides/pot-tapers`, `pot_taper_chart`, from the pot model);
- why it works and its catch (the load), as a variable resistor, and the sums.
`formulas.md`'s 500k → 250k section points to it.

## Battery life on the Power chip (C3, D-423)
- While a battery powers the pedal, the header's Power chip has **two lines**: *Battery · 9 V*, and under it the last run's current and about how long a 9 V alkaline lasts at it: *4.2 mA · ~140 h*. The current beside the Power menu is hidden then, so it isn't said twice. On a DC jack, or with the battery cut off, the chip is one line as before. Chosen by the user from mock-ups (in the chip's text on every circuit, in the tooltip, on the battery chip).
- **Live:** it changes after every run and greys with the current when the run is stale. The tooltip gives the sum and its limits.
- **The sum:** capacity ÷ current, rounded so it doesn't look exact (to the hour under 10 h, to 5 h under 100 h, to 10 h above; *1000+ h* past 1000 h, when shelf life ends it first). The capacity comes from `library/guides/batteries.yaml` (Energizer 522, its Clock radio test into 620 Ω, `load_ohms`): the current through the load at each state's voltage, summed over the hours between states, to *Nearly flat* (5.5 V), about 600 mAh (`battery_capacity`). A battery gives a little more at a very small draw and less at a heavy one; that's said in the guide rather than modelled.
- Server: `battery_capacity` and `battery_life` in `solum/calculators.py`; the run's DC results carry `battery_life` when one rail draws it all (`op_data`); the browser (`web/power.js`) only shows it.
- The header's monospace chips (Not saved, the version badge, the Power chip) were centred in their boxes at the same time: the face sits high in its line.

## Out of scope
- The **loading help sheet** (what the next stage does to the one before, and the guitar's own output and load): later, mock-ups first.
- Other battery chemistries (lithium, rechargeable 9 V): only the alkaline we have data for.
- The polarity diode's drop and a regulator's heat, and a standalone pickup and cable loading calculator: noted by the user, not settled.
