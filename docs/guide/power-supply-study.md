# Study: how the supplies are modelled

How Solum Builder simulates the parts that make a pedal's own supplies: the **boost converters** that make a tube's high voltage (an MC34063A, or a 555 driving a MOSFET), the ready-made **high-voltage module**, and the **charge pumps** that make 18 V or −9 V. They all switch tens of thousands of times a second, and none of them is simulated switching. This page gives the equations each one runs instead, what they were checked against, and what they leave out. The decisions are D-444 (the boost and the module), D-455 (the 555 boost), D-093, D-222 and D-226 (the charge pumps).

## In plain words

A switching supply moves charge in short pulses: a chip turns a switch on and off, and an inductor or a capacitor carries the charge across. Simulating every pulse means steps of a fraction of a microsecond, across the second or more a pedal takes to settle. Every pane would take minutes.

So each supply runs as its **average**: the current it delivers each cycle, spread evenly over the cycle. The output then sits steady and every pane works as quickly as on any other part. The ripple that averaging removes is given separately: a charge pump's can be switched back on for a render, and a boost converter's is measured once on a switch-level model and shown on the part.

## The boost converter (MC34063A)

The **boost** part is TI's MC34063A, as drawn in **a-wai/boost_psu** (Arnaud Ferraris / LEMON Amps, 2019, CERN OHL 1.2): 230 or 300 V for a tube's plates from a 12 V adapter. Like a charge pump, the chip does what the parts drawn around it make it do:

| Drawn part | Where | Sets |
|---|---|---|
| Timing cap CT | pin 3 to GND | the on and off times |
| Sense resistor Rsc | pin 6 to pin 7 (tie them for none) | the peak current: 0.3 V / Rsc (else the switch's own 1.5 A) |
| Inductor L | pin 7's side to the switch node | how much charge each cycle carries |
| Diode | switch node (anode) to the output | where that charge goes |
| Switch | pin 1, or a MOSFET's drain, on the node | (it is never switched: see below) |
| Divider | output to pin 5 to GND | the output: 1.25 V × (1 + top / bottom) |

A part missing stops the run with a message saying what to draw.

### The averaged equations

The chip's oscillator charges CT at 35 µA and discharges it at 220 µA across a 0.915 V swing (the sheet's typical 33 kHz at 1 nF), so

    ton  = 0.915 V · CT / 35 µA          toff = 0.915 V · CT / 220 µA

With a-wai's 470 pF that is 12.3 µs on and 1.95 µs off. While the switch is on, the inductor's current rises at Vin / L, until the cycle ends or the sense resistor's 0.3 V cuts it short:

    Ipk = min(0.3 V / Rsc, Vin · ton / L)

At the high output the inductor empties quickly into the diode, well before the next cycle (it runs *discontinuous*), so each cycle hands over the energy ½ · L · Ipk², and the cycle lasts as long as the rise plus the off time. The most it can deliver, with η its efficiency, is

    Pmax = η · ½ · L · Ipk² / (L · Ipk / Vin + toff)

From 12 V with a-wai's parts, Ipk is the sense limit, 1.36 A, and Pmax is **6.5 W**: about 28 mA at 230 V. From 9 V, 3.9 W.

In the netlist this is a current into a copy of the drawn diode, to the output: Pmax over the output's volts (and never more than Ipk / 2, each cycle's average), while pin 5 is below 1.25 V, falling to nothing just above it (`tanh`, 400 per volt). That is how the real chip holds its output: it stops firing when pin 5 reaches its threshold. The input on pin 7's side draws the output's power over η, and VCC the chip's own 2.5 mA (Figure 4). The drawn MOSFET stays off, its gate held down by its drawn resistor, and the drawn diode sits reverse-biased beside its copy, as a charge pump's D1 does.

### What it was checked against

No measurements of this board are published. a-wai's own table (230 V at 35 mA, 300 V at 25 mA from 12 V) is TI's design sums for a converter running *continuous* (AN920), not a measurement. So the averaged model was checked against a **switch-level reference**: the same board in ngspice, switch by switch, the chip built from its datasheet's block diagram (`.claude/skills/fit-model/worked/boost/ref.py`). η = 0.93 was fitted to it.

| Input | Divider | Load | Reference | Averaged |
|---|---|---|---|---|
| 12 V | 330k / 1.8k | 2 mA | 230.7 V | 230.9 V |
| 12 V | 330k / 1.8k | 10 mA | 230.5 V | 230.5 V |
| 12 V | 330k / 1.8k | 25 mA | 230.1 V | 229.9 V |
| 12 V | 330k / 1.8k | 35 mA | 212.9 V | 205.0 V |
| 12 V | 430k / 1.8k | 10 mA | 299.9 V | 299.9 V |
| 12 V | 430k / 1.8k | 25 mA | 284.6 V | 275.6 V |
| 9 V | 330k / 1.8k | 10 mA | 230.3 V | 230.3 V |
| 9 V | 330k / 1.8k | 25 mA | 202.8 V | 187.7 V |
| 9 V | 430k / 1.8k | 10 mA | 298.7 V | 299.4 V |

Wherever the board holds its setting the two agree within about 1 %, and the input current within 1–6 %. Past what it holds, the average sags 4–8 % further than the reference. Either way, the board holds about 25 mA at 230 V from 12 V, not the table's 35.

From its operating point, a 5 mA load step settles within a few milliseconds, without hunting.

### Bursts: the ripple averaging removes

On the reference the chip doesn't fire every cycle. The 100 nF across the divider's lower resistor delays what pin 5 sees, so the chip fires a burst of cycles, overshoots, stops, and waits for the output to sag: about **1.1–1.3 V on HT at 0.45–1.15 kHz** from 12 V at 2–25 mA (more when overloaded; `burst.py`). That is in the audio band.

The simulation can't show it, so the part view says it: *hunts in bursts: about 1.2 V at 450 Hz to 1.15 kHz (measured on the block as drawn; not simulated)*. On the next line, *at your output*, the app measures how much of a ripple on HT reaches the amp: 1 A AC driven into HT, the amp's input read over HT, at both frequencies, in dB and in volts for a 1.2 V burst. Problems warns (*Boost converter's bursts reach the output*) above **30 µV peak to peak** (about −100 dBV). That is below a quiet pedal's hiss (−90 to −100 dBV across the audio band) on purpose: the ear hears a tone against only the hiss near its own frequency, about 20 dB less than all of it, and a high-gain amp brings it up with nothing playing. The filter that silences it is cheap, so the warning errs early. A resistor and a big cap between HT and the stages it feeds (10k and 47 µF is about −70 dB at 1 kHz) usually silence it.

## The 555 boost (NE555)

The **555 timer** part is an NE555 driving a MOSFET, as in Sushi Box FX's high-voltage supply (the Black Eye's daughter board; Conspiracy to Commit Electronics' King Nothing has the same one): about 260 V for a tube's plates from a 12 V adapter. It runs only as a boost's driver for now, and the parts drawn around it decide what it does:

| Drawn part | Where | Sets |
|---|---|---|
| RA, RB, timing cap C | pin 8 to pin 7, pin 7 to pins 6 and 2 (tied), pins 6 and 2 to GND | the on and off times (1k, 10k, 1.5 nF: about 45 kHz with pin 5 at its highest, nearer 60 kHz as the feedback shortens the on time) |
| RESET | pin 4 on VCC | on (held low it stays off) |
| MOSFET | its gate on pin 3, its source on GND | (it is never switched: see below) |
| Inductor L | the supply to the drain | how much charge each cycle carries |
| Diode | the drain (anode) to the output | where that charge goes |
| Snubber | a cap on the drain, straight or through a resistor, to GND | charge lost each cycle |
| Feedback | a transistor from pin 5 to GND, its base on the output's divider | the output: it pulls pin 5 down as the output rises |

The chip has three 5k resistors inside from VCC to GND, pin 5 on the top tap (ST's block diagram; TI's sheet draws them without values). The cap charges from pin 5's voltage over two to pin 5's voltage, so pulling pin 5 down shortens the on time. That is how this board holds its output: as the output climbs, the divider turns the transistor on, pin 5 drops, and each cycle carries less. It is a soft hold: the output sits at about 400 × the transistor's base-emitter voltage, so it moves a few volts with the load and from one transistor to the next.

### The averaged equations

With VC the voltage on pin 5 (its own divider gives 2/3 VCC; the feedback pulls it lower):

    ton  = (RA + RB) · C · ln((VCC − VC/2) / (VCC − VC))        toff = RB · C · ln 2 + 0.5 µs

With pin 5 free that is TI's 0.693 · (RA + RB) · C: 11.4 µs on and 10.9 µs off with the drawn parts. While the MOSFET is on, the coil's current rises from the supply through the coil's own resistance and the MOSFET's (R, 0.65 Ω here), and it starts each cycle from nothing:

    Ipk = Vin / R · (1 − e^(−R · ton / L))

1.32 A from 12 V with pin 5 free. Each cycle the coil takes ½ · L · Ipk², and while it empties into the output the supply gives Vout / (Vout − Vin) times as much again. The drain node (the snubber's cap and some of the MOSFET's) is charged to the output and dumped every cycle, losing C · Vout² each time; **C is read from the drawing**, the snubber's caps plus 10 pF for the MOSFET, so changing the snubber shows. What reaches the output is the efficiency η times what the coil takes, less that lost charge, at f = 1 / (ton + toff).

In the netlist the chip's three 5k resistors are drawn on pin 5, so the drawn transistor works on them as on the board, and the current goes into a copy of the drawn diode, never more than Ipk / 2. The supply draws the output's power and the lost charge over η; VCC the chip's own current (TI's typicals: about 2.5 mA at 5 V, 9.5 mA at 15 V). As with the MC34063A, the drawn MOSFET stays off and the drawn diode sits reverse-biased beside its copy.

### What it was checked against

Neither drawing prints a measured voltage (they label 200 V and 250 V, which look like targets: the same divider gives about 260 V). So it was checked against a **switch-level reference** of the board in ngspice, the 555 built from its block diagram (`.claude/skills/fit-model/worked/timer/`); η = 0.95 and the MOSFET's 10 pF were fitted to it. Settled outputs:

| Input | Load | Reference | Averaged |
|---|---|---|---|
| 12 V | 200k (1.3 mA) | 266.5 V | 266.8 V |
| 12 V | 33.3k (7.6 mA) | 253.3 V | 253.8 V |
| 12 V | 10k (18 mA) | 184.0 V | 182.5 V |
| 9 V | 66.7k (3.7 mA) | 246.8 V | 247.7 V |
| 9 V | 16.7k (10 mA) | 168.7 V | 168.8 V |

The outputs agree within 0.8 % from 1 to 18 mA, and the input currents within 7 % (the reference's 555 draws nothing; the part adds the chip's own few mA). Past about 8 mA from 12 V the output sags fast: pin 5 can't rise past 2/3 VCC, so the on time stops growing. The part view says which side it's on: pin 5 *pulled below its own* 2/3 VCC (the feedback holding) or *at its highest* (the load takes all it gives).

### No bursts, so no ripple warning

Unlike the MC34063A, this board fires every cycle, steadily, at 45–60 kHz: far above hearing, and no bursts in the audio band. So the part view's ripple line says so and Problems has no ripple warning for it.

## The high-voltage module (NCH6300HV)

The **high-voltage module** part is Omnixie's NCH6300HV, for a builder who'd rather buy the high voltage ready made: 3.7–15 V in, 100–230 V out set by its trimmer, built off the board like a pot. Its sheet gives its typical output power at three inputs, 5.1 W at 3.7 V, 6.8 W at 5 V and 10.2 W at 12 V (60 mA at 170 V); between them the app joins them with straight lines, and holds 10.2 W above 12 V.

It runs as a current into HVOUT holding the part's *Set to* voltage (20 per volt, `tanh`), up to that power over the output's volts, its current bounded as if the output were at least 100 V (its lowest setting). It is on only while SHDN is tied to VIN; its input draws the output's power over its sheet's 86 %. Its sheet gives no ripple, so none is shown. A setting outside 100–230 V is refused.

## Parts rated for the voltage

A tube's high voltage is built with parts **rated for it**, whatever the simulation says they do. The app checks every resistor and capacitor against the DC across it on each run (D-429, D-446):

- **Resistors** have a *Working voltage* as well as a power rating: past it one can arc along its body however little power it takes. Left empty, the usual 200 V of a small (0204) metal film is assumed, plenty for a pedal. On the high-voltage side (more than 60 V at an end) every resistor must say its own: *Resistor needs a working voltage* asks for it, and *Resistor over its working voltage* is an error when the DC across is past it. The boost's R4 has 298 V across it at 300 V, so the block gives it 350 V (a 0207 metal film); a-wai's own part is listed at 250 V. Typical ratings: 200 V (0204), 350 V (0207), 1600 V (a high-voltage type such as Vishay's VR25, made from 100k up). Two or more in series share the voltage.
- **Capacitors** are bought by their voltage rating: *Capacitor over its voltage rating* is an error, *close to its voltage rating* a warning past 80 % of it, and a film or ceramic left unrated is asked for one past 40 V (one from the drawer may be a 50 V part). The boost's C6 is a-wai's 350 V, at 86 % at 300 V, so it warns; a 400 V one leaves the usual spare. Its C5 is a 400 V film.
- **Use suggested ratings**, on those problems' rows, fills them all from the DC across each, with 20 % to spare, in one edit.
- **The parts list** gives each rating, and says *working voltage not set* on a high-voltage resistor without one, so what to buy is on paper before you order.

The reservoir caps hold their charge after the power is off: drain them through a bleeder (the boost's divider does; the module's block asks for one on any cap added at HT) and measure before touching.

## The charge pumps

A **charge pump** chip (ICL7660, LT1054, MAX1044, TC1044S) moves charge with capacitors alone: a flying cap from pin 2 to pin 4 makes −V+ on pin 5; a cap from pin 2 to two diodes makes 2 × V+. As with the boost, the drawn caps and diodes decide what it does (D-226).

It runs as a current into its output of

    g(t) · (target − Vout) / Rout,     g(t) = 1 + tanh(8 · sin(2π · f · t))

with target 2 · Vin − Vdrop for a doubler, −Vin + Vdrop for an inverter, f the chip's pumping rate and Rout its sheet's output resistance, corrected for the cap drawn: Rout − 1/(f · Csheet) + 1/(f · Cdrawn). At the start, g is 1, so the operating point and the frequency response see the average (D-093). A doubler's charge goes in through a copy of the drawn D1, so the drawn one sits reverse-biased. The input draws the output current times the ratio, plus the chip's own current.

**Checked against** a switch-level reference of the datasheet's doubler: ripple 88 mV against 94 mV at 5 kHz, 22 mV against 21 mV at 22.5 kHz; the ICL7660 sheet's own formula gives 94 and 21.

**The ripple**: g(t) switches the current, so the Scope shows the pump's ripple, with the time step capped at 1/20 of a pump cycle. Renders are about ten times slower with it, so a render leaves it off unless *Charge pump switching* is ticked in the Audio pane's Pedal drawer (D-222). Problems warns when a pump switches inside the audio band (a TC1044S at 5 kHz without pin 1, *boost*, wired to V+).

## Limits

- **None of the boosts nor the module switches.** Their output is steady in every pane; the MC34063A's bursts are a measured figure, the same whatever the load, not a simulation of your circuit.
- The 555 boost's hold depends on its **feedback transistor**: about 400 × its base-emitter voltage, so ±10 V from one 2N3904 to the next. Its efficiency is fitted to a simulation too, and its MOSFET's gate charge (2–3 mA from VCC) isn't counted.
- The boost's equations assume it runs **discontinuous**, as it does at a tube's voltages. At a low output (a few times its input) it would run continuous and deliver more than they say.
- The boost's efficiency is **fitted to a simulation**, not a measured board; real losses (the switch's charge, the inductor's core) vary with the parts bought.
- A boost drawn with its **own switch** (pin 1 on the node, no MOSFET) runs the same equations: the chip's switch limit, 1.5 A, is its only check, and its 40 V rating is the input's, not the output's.
- The module's current at a setting comes from its sheet's **typical** power; a unit may hold less.
- A charge pump's drawn D1 is reversed by about V+ all the time (a real one half of each cycle), so a leaky Schottky's reverse current shows; a doubler's pump cap reads about 1.5 × V+ across (D-226).
