"""A 555 timer's wiring (D-455), the one owner: what its drawn parts make it.

The chip (an NE555) has its real pins: GND 1, TRIG 2, OUT 3, RESET 4, CONT 5 (control
voltage), THRES 6, DISCH 7 and VCC 8. It runs only as a boost converter's driver for now,
wired as Sushi Box FX's high-voltage supply (the Black Eye, the King Nothing):
- an astable: RA from VCC to DISCH, RB from DISCH to THRES and TRIG (tied), the timing cap
  from there to GND, RESET tied to VCC;
- OUT straight to a MOSFET's gate;
- that MOSFET's drain on an inductor from the supply and on a diode (its anode) to the
  output;
- what holds the output is drawn too: a transistor pulling CONT down as the output's
  divider turns it on, so the on time shortens (the chip's 5k divider on CONT is in the
  model).
A snubber's cap on the drain (straight to GND, or through a resistor) is charged and
dumped each cycle, so it costs power: `snubber` lists those caps.
A timer missing a part it needs doesn't run: `problems` says what's missing.
"""

from dataclasses import dataclass

from solum.circuit.boost import across, ends
from solum.circuit.connectivity import Nets
from solum.circuit.schema import Capacitor, Circuit, Diode, Inductor, Mosfet, Resistor, Timer

PIN_NUMBERS = {
    "gnd": 1, "trig": 2, "out": 3, "reset": 4, "cont": 5, "thres": 6, "disch": 7, "vcc": 8,
}  # fmt: skip


@dataclass(frozen=True)
class TimerWiring:
    """A timer's drawn parts: `ra` (VCC to DISCH), `rb` (DISCH to THRES), the `timing` cap
    (THRES to GND), the `switch` its output drives, that switch's `inductor` from `supply`
    to `node` (the drain) and `diode` from it to `out`, and the `snubber` caps on the
    drain."""

    ra: Resistor | None
    rb: Resistor | None
    timing: Capacitor | None
    switch: Mosfet | None
    inductor: Inductor | None
    diode: Diode | None
    snubber: tuple[Capacitor, ...]
    supply: str
    node: str
    out: str
    problems: tuple[str, ...]


def _snubber(circuit: Circuit, nets: Nets, node: str, gnd: str) -> tuple[Capacitor, ...]:
    """The caps from `node` to `gnd`, straight or through one resistor whose far end holds
    only that resistor and the cap."""
    caps: list[Capacitor] = []
    for cap in (p for p in circuit.parts if isinstance(p, Capacitor)):
        a, b = ends(nets, cap.ref, "1", "2")
        if gnd not in (a, b):
            continue
        top = b if a == gnd else a
        if top == node or any(
            set(ends(nets, r.ref, "1", "2")) == {node, top} and len(nets.members[top]) == 2
            for r in circuit.parts
            if isinstance(r, Resistor)
        ):
            caps.append(cap)
    return tuple(caps)


def timer_wiring(circuit: Circuit, nets: Nets, timer: Timer) -> TimerWiring:
    """What `timer`'s drawn parts make it (see the module doc)."""
    pin = {name: nets.net_of(timer.ref, name) for name in PIN_NUMBERS}
    ref = timer.ref
    problems: list[str] = []
    if pin["reset"] != pin["vcc"]:
        problems.append(
            f"{ref}'s pin 4 (RESET) needs tying to pin 8 (VCC): held low, the timer stays off."
        )
    if pin["trig"] != pin["thres"]:
        problems.append(
            f"{ref} runs as an astable only: tie pin 2 (TRIG) to pin 6 (THRES), on its timing cap."
        )
    ra = across(circuit, nets, Resistor, pin["vcc"], pin["disch"])
    rb = across(circuit, nets, Resistor, pin["disch"], pin["thres"])
    timing = across(circuit, nets, Capacitor, pin["thres"], pin["gnd"])
    if ra is None or rb is None or timing is None:
        problems.append(
            f"{ref} needs its timing parts: a resistor from pin 8 (VCC) to pin 7 (DISCH), "
            "one from pin 7 to pin 6 (THRES), and a cap from pin 6 to pin 1 (GND) (1k, 10k "
            "and 1.5 nF in the NE555 boost block)."
        )
    switch = next((m for m in circuit.parts if isinstance(m, Mosfet)
                   and nets.net_of(m.ref, "G") == pin["out"]), None)  # fmt: skip
    inductor = diode = None
    supply = node = out = ""
    if switch is None:
        problems.append(
            f"{ref} runs only as a boost converter's driver for now: wire pin 3 (OUT) to a "
            "MOSFET's gate, its source to GND, as the NE555 boost block does."
        )
    else:
        node = nets.net_of(switch.ref, "D")
        for coil in (p for p in circuit.parts if isinstance(p, Inductor)):
            coil_ends = ends(nets, coil.ref, "1", "2")
            if node in coil_ends:
                inductor, supply = coil, coil_ends[1] if coil_ends[0] == node else coil_ends[0]
                break
        diode = next((d for d in circuit.parts if isinstance(d, Diode)
                      and nets.net_of(d.ref, "A") == node), None)  # fmt: skip
        if inductor is None or diode is None:
            problems.append(
                f"{ref} drives {switch.ref}, which needs an inductor from the supply to its "
                "drain and a diode from the drain (its anode) to the output: the NE555 boost "
                "block shows them."
            )
        else:
            out = nets.net_of(diode.ref, "K")
    snubber = _snubber(circuit, nets, node, pin["gnd"]) if node else ()
    return TimerWiring(ra, rb, timing, switch, inductor, diode, snubber, supply, node, out,
                       tuple(problems))  # fmt: skip
