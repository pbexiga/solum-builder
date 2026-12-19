"""Pins that connect to nothing: what the *Pin not connected* rule reports and the
schematic marks with a circle at the pin (D-513). One owner, so the warning and the mark
always agree."""

from collections.abc import Set

from solum.circuit.chips import parked, spare_ota
from solum.circuit.connectivity import Nets
from solum.circuit.parts import COMP_PINS, EXTRA_PINS, pin_offsets, switch_contacts
from solum.circuit.pump import SPARE_PINS
from solum.circuit.schema import (
    ChargePump,
    Circuit,
    DcJack,
    Guitar,
    Heater,
    Jack,
    Opamp,
    Ota,
    Part,
    Pot,
    Switch,
    Trimmer,
    Triode,
)


def pins_left_open(part: Part) -> set[str]:
    """Pins that may sensibly connect to nothing: a pot's ends (wired as a variable
    resistor), a switch's throws (a spare position), unused compensation pins, a
    TRS jack's ring, a charge pump's pins 1, 6 and 7 and a heater's centre tap (12.6 V
    wiring, D-427)."""
    if isinstance(part, Pot | Trimmer):
        return {"1", "3"}
    if isinstance(part, Switch):
        return {throw for _, throw in switch_contacts(part)}
    if isinstance(part, DcJack):
        return {"sw"}  # the battery lug: only a battery uses it (D-143)
    if isinstance(part, Guitar):
        return {"ring"}  # a TRS jack's ring: only a battery uses it
    if isinstance(part, Jack):
        return {"R"}  # a TRS jack's ring: a battery's switch, or nothing (D-174)
    if isinstance(part, Heater):  # 12.6 V across F1 and F2 leaves the centre tap open
        return {"CT"}
    if isinstance(part, Ota):  # an LM13700's diodes and buffer are used or not (D-180)
        return {"dbias", "bufin", "bufout"}
    if isinstance(part, ChargePump):  # boost or FB, LV or VREF, OSC (v28)
        return set(SPARE_PINS)
    return {*COMP_PINS, *EXTRA_PINS} if isinstance(part, Opamp) else set()


def open_pins(circuit: Circuit, nets: Nets, part: Part, supplies: Set[str]) -> list[str]:
    """The part's pins that connect to nothing, in pin order: alone on their net, not on a
    supply (`supplies`) or a block's port; the pins that may be left open aside, and a
    spare OTA's output and bias current, and a spare triode's plate."""
    ports = set(circuit.ports.values()) if circuit.template else set()
    found = [
        pin
        for pin in pin_offsets(part)
        if pin not in pins_left_open(part)
        and len(nets.members[net := nets.net_of(part.ref, pin)]) == 1
        and net not in supplies
        and net not in ports
    ]
    if isinstance(part, Ota) and spare_ota(circuit, nets, part):
        found = [pin for pin in found if pin not in ("out", "iabc")]  # off, as datasheets leave it
    if isinstance(part, Triode) and parked(circuit, nets, part):
        found = [pin for pin in found if pin != "P"]  # a spare triode's plate, left open
    return found
