"""A boost converter's wiring (D-444), the one owner: what its drawn parts make it.

The chip (an MC34063A) has its real pins: switch collector 1 (`swc`), switch emitter 2
(`swe`), timing cap 3 (`ct`), GND 4, comparator input 5 (`fb`), VCC 6, current sense 7
(`ipk`) and driver collector 8 (`drc`). As on a real board (TI SLLS636N's step-up figure,
a-wai/boost_psu), the drawn parts decide what it does:
- the timing cap from pin 3 to pin 4 sets its on and off times;
- a sense resistor from pin 6 to pin 7 sets its peak current (pins 6 and 7 tied: none,
  the switch's own limit);
- the inductor runs from pin 7's net to the switch node;
- a diode from the switch node (its anode) to the output (its cathode);
- the switch on that node: the chip's own (pin 1 on it) or a MOSFET's drain (pin 2 drives
  its gate, as a-wai's does through a diode, with a PNP to turn it off);
- the divider from the output to pin 5 sets the output: 1.25 V there.
A boost missing a part it needs doesn't run: `problems` says what's missing.
"""

from dataclasses import dataclass

from solum.circuit.connectivity import Nets
from solum.circuit.schema import Capacitor, Circuit, Diode, Inductor, Mc34063, Mosfet, Resistor
from solum.units import parse_value

PIN_NUMBERS = {"swc": 1, "swe": 2, "ct": 3, "gnd": 4, "fb": 5, "vcc": 6, "ipk": 7, "drc": 8}


@dataclass(frozen=True)
class BoostWiring:
    """A boost's drawn parts: `timing` (pin 3 to 4), `sense` (pin 6 to 7; None when they're
    tied), the `inductor` from `supply` (pin 7's net) to `node` (the switch node), the
    `diode` from it to `out`, and the `switch` (a MOSFET; None: the chip's own)."""

    timing: Capacitor | None
    sense: Resistor | None
    inductor: Inductor | None
    diode: Diode | None
    switch: Mosfet | None
    supply: str
    node: str
    out: str
    problems: tuple[str, ...]


def ends(nets: Nets, ref: str, a: str, b: str) -> tuple[str, str]:
    """The nets on part `ref`'s pins `a` and `b`."""
    return nets.net_of(ref, a), nets.net_of(ref, b)


def across[P: (Capacitor, Resistor)](
    circuit: Circuit, nets: Nets, kind: type[P], one: str, two: str
) -> P | None:
    """The first part of `kind` between nets `one` and `two`, either way round."""
    return next((p for p in circuit.parts if isinstance(p, kind)
                 and set(ends(nets, p.ref, "1", "2")) == {one, two}), None)  # fmt: skip


def boost_wiring(circuit: Circuit, nets: Nets, boost: Mc34063) -> BoostWiring:
    """What `boost`'s drawn parts make it (see the module doc)."""
    pin = {name: nets.net_of(boost.ref, name) for name in PIN_NUMBERS}
    ref = boost.ref
    problems: list[str] = []
    timing = across(circuit, nets, Capacitor, pin["ct"], pin["gnd"])
    if timing is None:
        problems.append(
            f"{ref} needs its timing cap from pin 3 (CT) to pin 4 (GND): it sets how long "
            "the switch stays on (470 pF in the high-voltage boost block)."
        )
    sense = None
    if pin["vcc"] != pin["ipk"]:
        sense = across(circuit, nets, Resistor, pin["vcc"], pin["ipk"])
        if sense is None:
            problems.append(
                f"{ref} needs its sense resistor from pin 6 (VCC) to pin 7 (Ipk): the peak "
                "current is 0.3 V over it (0.22 Ω in the block). Or tie pins 6 and 7 for "
                "the switch's own 1.5 A limit."
            )
    supply = pin["ipk"]
    inductor = diode = switch = None
    node = out = ""
    for coil in (p for p in circuit.parts if isinstance(p, Inductor)):
        coil_ends = ends(nets, coil.ref, "1", "2")
        if supply not in coil_ends:
            continue
        other = coil_ends[1] if coil_ends[0] == supply else coil_ends[0]
        rect = next((d for d in circuit.parts if isinstance(d, Diode)
                     and nets.net_of(d.ref, "A") == other), None)  # fmt: skip
        if rect is not None:
            inductor, diode, node, out = coil, rect, other, nets.net_of(rect.ref, "K")
            break
    if inductor is None:
        problems.append(
            f"{ref} needs its inductor from pin 7's side ({supply}) to the switch, and a "
            "diode from there (its anode) to the output: the high-voltage boost block shows "
            "them."
        )
    else:
        switch = next((m for m in circuit.parts if isinstance(m, Mosfet)
                       and nets.net_of(m.ref, "D") == node), None)  # fmt: skip
        if switch is None and pin["swc"] != node:
            problems.append(
                f"{ref} has nothing to switch {inductor.ref}: wire pin 1 (the chip's own "
                f"switch) to {node}, or a MOSFET's drain there with its gate driven from "
                "pin 2."
            )
    if pin["fb"] == pin["gnd"] or not any(
        nets.net_of(r.ref, p) == pin["fb"]
        for r in circuit.parts
        if isinstance(r, Resistor)
        for p in ("1", "2")
    ):
        problems.append(
            f"{ref}'s pin 5 (FB) needs the divider from its output: it holds pin 5 at "
            "1.25 V, so the output is 1.25 V × (1 + top / bottom)."
        )
    return BoostWiring(timing, sense, inductor, diode, switch, supply, node, out,
                       tuple(problems))  # fmt: skip


def _chain(circuit: Circuit, nets: Nets, one: str, two: str) -> float | None:
    """The resistance (ohms) from net `one` to net `two` through one resistor, or several in
    series joined at nets holding only their two ends (a resistor split so each stays under
    its working voltage, D-445); None when there's no such chain."""
    resistors = [p for p in circuit.parts if isinstance(p, Resistor)]

    def far(r: Resistor, net: str) -> str:
        a, b = ends(nets, r.ref, "1", "2")
        return b if a == net else a

    for first in (r for r in resistors if one in ends(nets, r.ref, "1", "2")):
        ohms, net, last = parse_value(first.value), far(first, one), first
        while net != two:
            following = [r for r in resistors
                         if r is not last and net in ends(nets, r.ref, "1", "2")]  # fmt: skip
            if net == one or len(nets.members[net]) != 2 or len(following) != 1:
                break
            last = following[0]
            ohms, net = ohms + parse_value(last.value), far(last, net)
        if net == two:
            return ohms
    return None


def boost_divider(
    circuit: Circuit, nets: Nets, boost: Mc34063, wiring: BoostWiring
) -> tuple[float, float] | None:
    """The divider that sets the output (ohms): the resistance from the output to pin 5 and
    from pin 5 to GND, each one resistor or a series chain; None when it isn't drawn so (a
    trimmer, a tap)."""
    fb, gnd = nets.net_of(boost.ref, "fb"), nets.net_of(boost.ref, "gnd")
    top = _chain(circuit, nets, wiring.out, fb) if wiring.out else None
    bottom = _chain(circuit, nets, fb, gnd)
    if top is None or bottom is None:
        return None
    return top, bottom
