"""Which drawn footswitch is the pedal's bypass, which solum-player's own then works (D-1038): the
one called Bypass, unless whoever writes the `.solum` file says another, or none."""

from collections.abc import Callable
from dataclasses import dataclass

from solum.circuit.schema import Circuit, Switch

NAME = "bypass"
BYPASSED = "bypassed"  # what a footswitch's second position is called unless it's renamed
NONE = "none"  # typed for: none of them


@dataclass(frozen=True)
class Bypass:
    switch: str  # the footswitch's ref (`Switch.switch`)
    position: int  # where the pedal is bypassed, 0 the first


def two_way_footswitches(circuit: Circuit) -> dict[str, Switch]:
    """Those that could be it, by ref, a pole of each."""
    return {
        p.switch: p
        for p in circuit.parts
        if isinstance(p, Switch)
        and p.switch_kind.group == "Footswitch"
        and len(p.position_names) == 2
    }


def called_bypass(circuit: Circuit) -> Bypass | None:
    """The first one labelled Bypass."""
    for ref, switch in two_way_footswitches(circuit).items():
        if (switch.label or "").strip().lower() == NAME:
            return _bypass(ref, switch)
    return None


def _bypass(ref: str, switch: Switch) -> Bypass:
    names = [name.lower() for name in switch.position_names]
    return Bypass(ref, names.index(BYPASSED) if BYPASSED in names else 1)


def chosen_bypass(circuit: Circuit, answer: str) -> Bypass | None:
    """The one of this ref, or none for `none`. ValueError: there's no such footswitch."""
    wanted = answer.strip().lower()
    if wanted == NONE:
        return None
    switches = two_way_footswitches(circuit)
    for ref, switch in switches.items():
        if ref.lower() == wanted:
            return _bypass(ref, switch)
    raise ValueError(
        f"{answer.strip()} isn't a footswitch with two positions in this circuit. "
        f"Choose {', '.join([*switches, NONE])}."
    )


def ask_bypass(
    circuit: Circuit, ask: Callable[[str], str], say: Callable[[str], None]
) -> Bypass | None:
    """What the user answers, Enter for the suggestion (`called_bypass`); asked again until it's
    one of them. Not asked when no footswitch could be it."""
    switches = two_way_footswitches(circuit)
    if not switches:
        return None
    suggested = called_bypass(circuit)
    say("\nWhich footswitch is the pedal's bypass?")
    for ref, switch in switches.items():
        say(f"  {ref}: {switch.label or 'no label'} ({' / '.join(switch.position_names)})")
    say(f"  {NONE}: the player's own bypass, and these stay switches")
    default = suggested.switch if suggested else NONE
    while True:
        try:
            return chosen_bypass(circuit, ask(f"Its name, or Enter for {default}: ") or default)
        except ValueError as err:
            say(str(err))
