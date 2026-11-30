# Tools and help sheets

Small calculators and reference sheets, from the Tools and Help menus. Each opens over the sheet; Esc or **Close** shuts it.

## Unit converter

Tools → **Unit converter…**. Type a value the way it's written on a schematic (`22n`, `4k7`, `2M2`) or in plain numbers (`0.000000022`, `4700`), and pick the **Quantity**: capacitance, resistance, inductance, frequency, voltage, current or time. It shows the value in every unit (a capacitance in pF, nF and µF) and whether it's a standard value.

For a capacitor it also reads and writes the **code printed on the part**: `223` is 22 nF, `104K` is 100 nF ±10 %, `4p7` is 4.7 pF.

## Resistor colour code

Tools → **Resistor colour code…** works both ways: type a **Value** to see its bands, or pick the bands (**4 bands** or **5 bands**) to read the value and tolerance. It says whether the value is a standard one (E6, E12, E24…), and if not, the nearest standard values each side. Read a resistor from the end where the bands bunch together; the tolerance band (often gold, or brown on 1 % parts) sits apart at the other end.

## Calculators

![The filter calculator: 1µ into 100k, compared with 10µ](img/calculators.png)

Tools → **Calculators…** holds the sums a builder does by hand, each worked out as you type, with the numbers shown. Pick one at the top; the one you used last opens next time. Type values the way they're written on a schematic (`100k`, `47n`, `2M2`).

- **Filter.** A resistor and a capacitor make a filter: pick **High-pass** (the capacitor in the signal's path, the resistor to ground: a bass cut) or **Low-pass** (the resistor in the path, the capacitor to ground: a treble cut). Fill in any two of the resistor, the capacitor and the **Corner**, and leave the third blank to find it.
  - From the two parts, it shows the corner, where the level is 3 dB down, with the sum written out (`1 / (2 × π × 100 kΩ × 1 µF) = 1.59 Hz`).
  - From the corner and one part, it works out the other, the nearest value you can buy (pick **Standard values**: E12, E24 or E6), and where that value really puts the corner: a 100 Hz bass cut into a 1M input wants 1.59 nF, so 1n5, which gives 106 Hz.
  - Either way it shows how far the filter turns down a guitar's lowest note (82 Hz), 1 kHz and 5 kHz, and what that means in a sentence. Fill in **Compare with** (either value; a blank one stays the same) to see a second filter beside the first and how far the corner moved: 1µ into 100k passes the whole guitar, and 10µ puts the corner ten times lower still.
- **Ohm's law and LED resistor.** Fill in two of **Voltage**, **Current** and **Resistance** and leave the third blank: 9 V and `2m` want 4.5 kΩ. It shows the power the resistor turns into heat and whether a ¼ W resistor copes (9 V straight across 100 Ω is 0.81 W: too much, use at least 330 Ω). A resistance it finds comes with the standard values either side and the current each passes: 3k9 gives 2.31 mA, 4k7 1.91 mA.
  - Under **Work out**, pick **An LED's resistor**: the **Supply**, the **LED**, and the **Current** you want or the **Resistor** you have. The LED's own voltage comes from its fitted curve (a red 5 mm drops 1.77 V at 2 mA, so (9 − 1.77) / 2 mA = 3.61 kΩ: a 3k3 or a 3k9). For an LED not in the list, pick **Another** and type its voltage.
  - **mA and mcd.** Current is in milliamps (mA), thousandths of an amp: type `2m` for 2 mA. More current makes an LED brighter and runs the battery down sooner. Brightness is in millicandela (mcd): how bright the LED looks from the front.
  - **How bright is enough.** An LED made for status lights (Kingbright's low-current WP7113LGD) gives about 3 mcd at 2 mA: enough to see it's on. Modern LEDs are far brighter: the red 5 mm gives about 75 mcd at 2 mA, 25 times more than it needs. So the calculator suggests a bigger resistor that still lights it well: for the red, a 6k8, about 1 mA and 40 mcd. It never suggests less than 1 mA, as low as the LED datasheets go. The 20 mA on datasheets is the current they test at, not what a status light needs. A current over the LED's maximum is flagged as a warning.
  - The brightness comes from each LED's sheet: its typical intensity at the sheet's current, scaled by current (every one of these sheets draws intensity as a straight line through zero). It's a guide, not a measurement: LEDs vary (the sheets give ±15 %), an LED with a wide beam spreads the same light over more angle, so it looks dimmer face-on and brighter from the side, and below about 1 mA it's the line carried on further than the sheets draw it.
- **Voltage divider.** The supply and two resistors give the voltage in the middle, the current the pair draws, and what the middle looks like to whatever it feeds (the two resistors in parallel), with the load it holds within 1 % and 10 % for. Give the **Load on the middle** to see how far it pulls the voltage down: 9 V through 10k and 10k is 4.5 V, and a 100k load drops it to 4.29 V.
- **Parallel and series.** List resistors or capacitors (`10k, 22k`) to see them in series and in parallel. Or type a value you need under **Make this value**: it gives the nearest single standard value and the nearest pair each way, with how far each lands. 6k5 isn't a standard value; 4k7 and 1k8 in series make it exactly.
- **Decibels.** Type a level in dB or a ratio in times and the other fills in: +20 dB is ten times, +6 dB twice, −6 dB half. Give a **Signal in** to see what comes out: 300 mV through +20 dB is 3 V.

The sums themselves are on [Formulas](formulas.md).

## Help sheets

- Help → **Documentation…**: this guide, in a large window with a search across every page. The pop-out button beside **Close** (a square with an arrow leaving it) shows the page you're on in its own tab or window.
- Help → **Formulas…**: the sums a pedal builder needs, each with a worked pedal example: [Formulas](formulas.md).
- Help → **Choosing capacitors…**: which kind of capacitor goes where (film, C0G ceramic, other ceramics, electrolytic, tantalum), their usual values and what to watch out for. The kind doesn't change the simulation; it's for the build and the advice in Problems.
- Help → **Resistor colour code and values…**: the colour chart, how values are written (`4k7`, `0R47`, `2M2`, `100p`, `2u2`), and the standard series of values (E12, E24, E96).
- Help → **Hot keys…**: every keyboard and mouse shortcut on one page.
- Help → **About Solum Builder…**: the version, the simulator's, and where the classic circuits come from.

Tools → **Parts and datasheets…** and **Add a model…** are on the [Models](models.md) page.
