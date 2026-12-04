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
- **Ohm's law.** Fill in two of **Voltage**, **Current** and **Resistance** and leave the third blank: 9 V and `2m` want 4.5 kΩ. It shows the power the resistor turns into heat and whether a ¼ W resistor copes (9 V straight across 100 Ω is 0.81 W: too much, use at least 330 Ω). A resistance it finds comes with the standard values either side and the current each passes: 3k9 gives 2.31 mA, 4k7 1.91 mA. **What is Ohm's law?** opens Help → **Ohm's law**. For an LED's resistor, see Help → **LED resistors** below.
- **Voltage divider.** The supply and two resistors give the voltage in the middle, the current the pair draws, and what the middle looks like to whatever it feeds (the two resistors in parallel), with the load it holds within 1 % and 10 % for. Give the **Load on the middle** to see how far it pulls the voltage down: 9 V through 10k and 10k is 4.5 V, and a 100k load drops it to 4.29 V.
- **Parallel and series.** List resistors or capacitors (`10k, 22k`) to see them in series and in parallel. Or type a value you need under **Make this value**: it gives the nearest single standard value and the nearest pair each way, with how far each lands. 6k5 isn't a standard value; 4k7 and 1k8 in series make it exactly.
- **Decibels.** Type a level in dB or a ratio in times and the other fills in: +20 dB is ten times, +6 dB twice, −6 dB half. Give a **Signal in** to see what comes out: 300 mV through +20 dB is 3 V.
- **Miller capacitance.** An inverting stage's capacitance from its input to its output (a tube's grid to plate, a transistor's base to collector, a JFET's gate to drain) counts 1 + its gain times at the input. Pick a **Part** to fill its two capacitances from its model (a tube's from its data sheet; a transistor's or JFET's are its model's at 0 V, a little more than at a working bias), or type your own. Give the **Stage gain** in times or dB (Bias & headroom gives a stage's) and it shows the capacitance at the input: a 12AX7 at a gain of 48 has 1.7 pF × 49 + 1.6 pF = 84.9 pF. Give what drives it (**Driven through**: the grid stopper plus what feeds it) for the treble cut that makes: 705k gives 2.66 kHz. See [Grid stopper and Miller capacitance](tube-stage.md#grid-stopper-and-miller-capacitance).

The sums themselves are on [Formulas](formulas.md).

## Help sheets

- Help → **Documentation…**: this guide, in a large window with a search across every page. The pop-out button beside **Close** (a square with an arrow leaving it) shows the page you're on in its own tab or window.
- Help → **Formulas…**: the sums a pedal builder needs, each with a worked pedal example: [Formulas](formulas.md).
- Help → **Ohm's law…**: a simple explanation for learning: what voltage, current and resistance are, V = I × R and its two other ways round, a worked example, power and the ¼ W resistor, why only the voltage across the resistor counts (an LED in series), and where it shows up in a pedal. The Ohm's law calculator links to it.
- Help → **LED resistors…**: which resistor for a status LED. A chart of the current each common resistor (1k to 22k) gives a red, green, blue and white LED on 9 V, worked out from the LED models; suggestions (start with 4k7, about 1.5 mA; go up for a glaring blue or white, down for daylight; twice the value on 18 V); how the resistor changes the LED (less current, dimmer, longer battery life; the 20 mA on datasheets is a test figure); and the sum, R = (Vsupply − Vled) / I, worked through.
- Help → **Pot tapers…**: linear, audio and reverse audio pots, and changing a pot with a resistor. How to make a 500k act as a 250k (and a form that works out the resistor for any two values, with common swaps folded under it); whether that changes the taper (not as a volume control; as a variable resistor it bends towards reverse audio); a chart of how loud a volume knob is at each setting, in dB, for each taper and for a linear pot with a resistor from the wiper to lug 1, which gives it an audio feel, and why; the same trick as a variable resistor; and the sums.
- Help → **Loading…**: what loading is and why it matters, for someone new: every stage's output impedance and the next one's input impedance make a divider, with a table of how much a load keeps (at least 10 times the source: under 1 dB lost). Then, each worked through the simulator: a 4.5 V bias divider sagging under its load; why a passive tone stack (the Big Muff's) wants about 1 MΩ, with its curve into four loads; a Strat pickup into 1 MΩ, 100k, 10k and the Fuzz Face's low input, its peak shrinking; the guitar's own output impedance as its volume turns down; a pedal's output into 6 m of cable and an amp; and the sums.
- Help → **Tubes in pedals…**: the guide's primer on tubes, [Tubes in pedals](tubes.md), opened as Formulas is.
- Help → **Choosing capacitors…**: which kind of capacitor goes where (film, C0G ceramic, other ceramics, electrolytic, bipolar electrolytic, tantalum), their usual values and what to watch out for. The kind doesn't change the simulation; it's for the build and the advice in Problems.
- Help → **Resistor colour code and values…**: the colour chart, how values are written (`4k7`, `0R47`, `2M2`, `100p`, `2u2`), and the standard series of values (E12, E24, E96).
- Help → **Hot keys…**: every keyboard and mouse shortcut on one page.
- Help → **About Solum Builder…**: the version, the simulator's, and where the classic circuits come from.

Tools → **Parts and datasheets…** and **Add a model…** are on the [Models](models.md) page.
