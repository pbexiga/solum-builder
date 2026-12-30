"""A drawn circuit with its power on, as solum-player plays it (D-1039): nobody unplugs a pedal
there. Every cable is in, a DC jack has its plug when no battery powers the pedal, and a switch
that only turns the power on and off is on and isn't among the player's.

Which one that is comes from the wiring: it joins a supply's own net to the rest. A supply's own
net is one of a battery's or a DC jack's terminals, or a rail, with nothing on it but supplies,
jacks and switches."""

from dataclasses import dataclass

from solum.circuit.cables import Socket, switching_jacks
from solum.circuit.connectivity import GROUND, Nets, connect
from solum.circuit.parts import closed_contacts
from solum.circuit.schema import SUPPLY_SIGNS, Battery, Circuit, DcJack, Switch
from solum.circuit.supply import on_battery


@dataclass(frozen=True)
class Powered:
    circuit: Circuit
    fixed: frozenset[str] = frozenset()  # switches left on for good (`Switch.switch`)
    said: tuple[str, ...] = ()  # what was changed, a sentence each


def powered(drawn: Circuit) -> Powered:
    circuit, said, fixed = drawn, list[str](), set[str]()
    matter = switching_jacks(drawn)
    for jack in [p for p in drawn.parts if isinstance(p, Socket) and p.plug != "ts"]:
        circuit = circuit.with_part(jack.ref, plug="ts")
        if jack.ref in matter:
            said.append(f"{jack.ref} has a cable in it for the player.")
    nets = connect(circuit)
    supplies = _supply_nets(circuit, nets)
    for ref, switch in _switches(circuit).items():
        places = range(len(switch.position_names))
        on = [k for k in places if _lets_power_in(circuit, nets, supplies, ref, k)]
        if not on or len(on) == len(places):
            continue
        name = f"{ref} ({switch.label})" if switch.label else ref
        if len(on) == 1:
            fixed.add(ref)
            said.append(f"{name} switches the power: it stays on, and the player doesn't show it.")
        elif switch.position not in on:
            said.append(f"{name} switches the power: it starts on.")
        if switch.position not in on:
            circuit = circuit.with_part(ref, position=on[0])
    for dc in [p for p in circuit.parts if isinstance(p, DcJack) and not p.plugged]:
        if on_battery(circuit) is None:
            circuit = circuit.with_part(dc.ref, plugged=True)
            said.append(f"{dc.ref} has its plug in for the player.")
    return Powered(circuit, frozenset(fixed), tuple(said))


def _switches(circuit: Circuit) -> dict[str, Switch]:
    """By ref, a pole of each. Not the footswitches: one that cuts the power too still has the
    guitar go past the pedal."""
    return {
        p.switch: p
        for p in circuit.parts
        if isinstance(p, Switch) and p.switch_kind.group != "Footswitch"
    }


def _supply_nets(circuit: Circuit, nets: Nets) -> set[str]:
    ends = {
        net
        for (ref, _), net in nets.by_pin.items()
        if isinstance(circuit.part(ref), Battery | DcJack)
    }
    return {
        net
        for net in (ends | set(SUPPLY_SIGNS)) - {GROUND}
        if all(
            isinstance(circuit.part(ref), Battery | DcJack | Socket | Switch)
            for ref, _ in nets.members.get(net, ())
        )
    }


def _lets_power_in(
    circuit: Circuit, nets: Nets, supplies: set[str], ref: str, position: int
) -> bool:
    """Whether a contact shut there joins a supply's net to one with something else on it."""
    for unit in circuit.with_part(ref, position=position).parts:
        if not isinstance(unit, Switch) or unit.switch != ref:
            continue
        for pins in closed_contacts(unit):
            ends = [nets.by_pin.get((unit.ref, pin)) for pin in pins]
            for one, other in (ends, ends[::-1]):
                if one in supplies and other is not None and _leads_on(nets, other):
                    return True
    return False


def _leads_on(nets: Nets, net: str) -> bool:
    """An unwired lug has a net of its own."""
    return net == GROUND or net in SUPPLY_SIGNS or len(nets.members.get(net, ())) > 1
