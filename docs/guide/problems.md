# Problems

The Problems pane checks the circuit against a book of rules, in plain English, every time it runs. Each problem says what's wrong, why it matters and what to do.

![Problems after deleting the TS808's R2](img/problems.png)

## Reading a problem

The pane's title counts them (*Problems · 2 warnings*). Each row has:

- **How serious it is**: an **error** (it won't work, or something will be damaged), a **warning** (it works, but probably not as meant), or a **note** (worth knowing, often for the build).
- **Its title** (*Transistor cut off*) and **where**: the parts and nets it's about.
- Opened: the message (*Q1 is cut off: no collector current flows.*), **Why**, and **Fix**.

Click a row to select the parts it names and probe them. With View → **Problem marks** on, each problem is also marked on the drawing, coloured by how serious it is; hover a mark for its message, click it to open its row.

Notes about the build (a capacitor with no kind, an electrolytic with no rating) gather under **Before you build**, so they don't hide the problems that matter while you design.

## What is checked

- **The drawing**, before any simulation: a net with no DC path to ground, a chip with no power, an op-amp with no feedback or an input with no bias, an LED with no resistor, a supply shorted, two names on one net, a part shorted out or not wired in, the signal path broken, a model not in the library, an electrolytic with no voltage rating, an unused half of a dual op-amp, a switch input with no pull-down (the pop when you stomp), a battery that the DC jack doesn't switch, a triode's grid with no grid leak or too large a one, a spare triode left unwired.
- **The working point**, after the DC simulation: a transistor cut off, saturated or working backwards, a JFET pinched off or in its ohmic region, an op-amp stuck at a supply or with its inputs out of range, DC at the output, a part over its voltage, current or power rating (or close to it), an electrolytic reversed, a supply sagging on its way in, a regulator that can't regulate or runs too hot ([Power](power.md#charge-pumps-and-regulators)); a triode cut off, its grid above its cathode, past its sheet's limits, or its cathode too far from its heater, and a heater over its voltage; high voltage and what it asks for (below); a boost converter's inductor and bursts.
- **The simulation itself**: when ngspice can't find a solution (it says where it got stuck: *It got stuck at Q1.*), or a bias target can't be reached.

Some problems stop the run: ngspice would make up a voltage on a net with no DC path, so nothing is simulated and the banner says *Can't simulate yet:* and why. A part joined by only one pin is left out instead, and the rest runs; click it and Probe says it isn't wired in, with no readings. When a run is refused or fails, Probe names what you have selected and says why there is nothing to show. When the error in the Results column names a part or a net (a model not in the library, a net with no DC path, where ngspice got stuck, a trimmer that can't reach its bias target), click it to select that part or net on the sheet, as clicking its row in Problems does.

## Capacitor ratings

An electrolytic (bipolar too) or tantalum needs a voltage rating to buy: *Electrolytic with no voltage rating* (under **Before you build**) says when one is empty, *Capacitor over its voltage rating* and *Capacitor close to its voltage rating* when the DC across it is over, or within 80 % of, the rating. Their rows have **Use suggested ratings**, which sets them all in one edit:

- an empty rating gets the supply's (16 V on 9 V, 25 V on 18 V: the smallest sold with 20 % to spare);
- a rating that's too low gets the smallest one with room for the DC across it, from the last run;
- a rating that's fine is left alone, and film, ceramic and C0G stay unset (they're bought without one).

One **Undo** puts them all back. Problems update on the next run, like after any edit. A new electrolytic gets its rating when you choose its kind: see [Drawing](drawing.md#editing-a-part).

![Problems with Electrolytic with no voltage rating under Before you build, and its Use suggested ratings button](img/ratings.png)

### Resistors on a high-voltage supply

A resistor's *Working voltage* is left empty in a pedal: the usual 200 V of a small metal film is assumed, far above a pedal's few volts. On a tube's high-voltage supply every resistor with more than 60 V at an end needs one, since a fault can put the whole supply across it: *Resistor needs a working voltage* (under **Before you build**) says which, and *Resistor over its working voltage* when the DC across one is over its own, or the usual 200 V. **Use suggested ratings** fills them too, from the DC across each with 20 % to spare: 200 V (a small 0204 metal film), 350 V (a 0207 metal film) or 1600 V (a high-voltage resistor such as Vishay's VR25, made from 100k up). The parts list gives each resistor's working voltage, and says *working voltage not set* on one that needs it.

## Tubes and high voltage

A tube stage has its own problems ([Tubes in pedals](tubes.md) explains the parts):

- **Triode cut off**: its grid sits so far below its cathode that no current flows, so the stage passes nothing.
- **Triode grid above its cathode**: grid current flows at rest, loading what drives it and leaving no room for the signal's top.
- **Grid with no grid leak**: the grid has no DC path to a set voltage, so it drifts (a 1M to ground is usual); **Grid leak too large**: more than the tube's sheet allows, so the grid's own current shifts the bias.
- **Triode past its ratings**: plate voltage, plate dissipation or cathode current over the sheet's limits.
- **Too much between heater and cathode**: the cathode sits further from the heater than the sheet allows (a cathode follower on a high-voltage supply, its heater at ground), which breaks down the insulation between them.
- **Heater over its voltage**: usually a heater wired for 6.3 V on a 12 V supply. Under-heating isn't a problem (the Valvecaster does it on purpose); the heater's part view shows it.
- **Spare triode**: one half of a tube wired to nothing. The fix says how to park it: grid and cathode to ground, plate open.
- **Tube below where its model holds**: a tube model you added was checked from a plate voltage (often 250 V) and its stage runs below it. Its gain and clipping there may be well off ([Bringing your own tube model](models.md#bringing-your-own-tube-model)). The app's own tubes never get it.

On a supply above 60 V DC, more is checked:

- **High voltage** says the circuit has a voltage that can drive a shock current through you (IEC 62368-1, the safety standard for audio equipment, sets the line at 60 V), and how to work on it safely. While it's found, the same words show in a banner above the results.
- **No bleeder resistor**: a capacitor on the high voltage with nothing to drain it once the power is off, so it stays charged for minutes. The fix gives a resistor that brings it under 60 V within half a minute.
- **Capacitor needs a voltage rating**: a film or ceramic capacitor with more than about 40 V across it and no rating set. Small ones are usually 50 or 63 V, so on a tube's supply the rating has to be said, and bought.
- **Resistor needs a working voltage** and **Resistor over its working voltage**: see *Resistors on a high-voltage supply*, above.
- **High voltage on the next strip**: on the stripboard, two neighbouring strips with more than 150 V between them. The circuit-board standard (IPC-2221B) asks for 1.25 mm of bare board between copper 151 to 300 V apart; stripboard makers don't give their gap, so measure yours, or leave an empty strip between the two with its copper cut away. *Lay it out for me* does that for you ([Stripboard](stripboard.md#high-voltage-kept-apart)). With several boards it's checked on the board showing, and its row names the board (*Board B: …*); Ready to build checks the one to build (*Board A (Build): …*).

A boost converter making the high voltage ([Power](power.md#high-voltage-for-tubes)) adds:

- **Boost converter's inductor needs a current rating**, **… over its rated current** and **… over its working voltage**: the inductor takes the whole input current in pulses, up to the chip's peak each cycle; past its rating it runs hot, and near saturation its current shoots up. Pick a listed power inductor in its form, or give its ratings from its sheet.
- **Boost converter's bursts reach the output**: run lightly, the MC34063A fires in bursts a few hundred times a second, and more than 30 µV peak to peak of them at the pedal's output is a whine you'll hear through a loud amp. The fix gives the filter (10k and 47 µF, 400 V, takes them down about 70 dB).

## Chips that swap for each other

Chips of one family share their main pins, so you can swap one for another: every charge pump here has V+, CAP+, GND, CAP− and OUT on the same pins. Pins 1, 6 and 7 are each chip's own, though: BOOST, LV and OSC on a TC1044S, FB/SD, VREF and OSC on an LT1054. The symbol and the part view name them as the chip you picked does.

- **Chip pin wired as another chip's**: one of those pins is wired in a way that chip's datasheet rules out. Two common cases: LV grounded on a TC1044S or ICL7660 running above 3.5 V (it can latch up and be damaged; a MAX1044 may have LV grounded at any supply, so it gets no warning), and an LT1054 dropped into a circuit drawn for a TC1044S, where the grounded LV pin is now its VREF output, or a grounded pin 1 shuts it down. These pins aren't simulated, so only this warning shows it.

## Dismissing a problem

Sometimes a rule is wrong for your circuit: a starved fuzz runs its transistor nearly cut off on purpose. Open the row and press **Dismiss…**, give a reason if you like (*a starved fuzz, on purpose*), and press **Dismiss**. The problem moves to **Dismissed** at the bottom of the pane, loses its mark on the drawing, and the reason is saved with the circuit. **Bring back** returns it. Dismissing is an edit: Undo takes it back.

## Problems that are easy to misread

- *Op-amp half not used* and *Chip unit not used*: a dual op-amp with one half spare. Left floating, the spare half can swing between the supplies or oscillate; the fix says how to wire it.
- *Pin not in the model*: a pin you wired (an op-amp's offset pins, say) that the model doesn't have. The simulation leaves it open; on the real chip it matters.
- *Custom switch*: a switch with your own contacts may not match any switch sold, so the parts list can't name one to buy.
- *Transistor working backwards*: its emitter sits above its collector (for an NPN), so it amplifies with its reverse gain, a few instead of hundreds. Usually a pinout drawn the wrong way round; a few fuzzes do it on purpose (the Fuzz War MKI, as PedalPCB draws it).
