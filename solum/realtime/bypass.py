"""Which drawn footswitch is the pedal's bypass, which solum-player's own then works (D-1038): the
one called Bypass, unless whoever writes the `.solum` file says another, or none."""

from collections.abc import Callable
from dataclasses import dataclass

import numpy as np

from solum.analysis.measures import to_db
from solum.audio.render import amp_net
from solum.circuit.connectivity import connect
from solum.circuit.schema import Circuit, Switch
from solum.netlist import Ac
from solum.sim.engine import SimError
from solum.simulate import Simulator

NAME = "bypass"
BYPASSED = "bypassed"  # what a footswitch's second position is called unless it's renamed
NONE = "none"  # typed for: none of them
SECOND = 1  # where it's bypassed when nothing tells
FLAT_AT = Ac(start=100.0, stop=5000.0, per_decade=5)
FLATTER_DB = 0.5  # closer than that, neither position is the flatter

Guess = Callable[[Switch], int | None]  # where a footswitch seems to be bypassed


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


def flatter(sim: Simulator, circuit: Circuit) -> Guess:
    """Guesses by the quiet sound of a `buffered` circuit, its knobs as drawn: bypassed, what
    comes out is nearly what goes in, so that's the position nearer to 0 dB all along (D-1062).
    None when they're about the same, or it can't be worked out."""
    net = connect(circuit).resolve(amp_net(circuit))

    def off(switch: Switch, position: int) -> float:
        there = circuit.with_part(switch.switch, position=position)
        return float(np.sqrt(np.mean(to_db(sim.ac(there, FLAT_AT).responses[net]) ** 2)))

    def guess(switch: Switch) -> int | None:
        try:
            first, second = off(switch, 0), off(switch, 1)
        except SimError:
            return None
        return None if abs(first - second) < FLATTER_DB else int(second < first)

    return guess


def _named(switch: Switch) -> int | None:
    names = [name.lower() for name in switch.position_names]
    return names.index(BYPASSED) if BYPASSED in names else None


def _bypassed(switch: Switch, guess: Guess) -> int:
    """The position called Bypassed, else the one guessed, else the second."""
    named = _named(switch)
    if named is None:
        named = guess(switch)
    return SECOND if named is None else named


def _nothing(_: Switch) -> int | None:
    return None


def called_bypass(circuit: Circuit, guess: Guess = _nothing) -> Bypass | None:
    """The first one labelled Bypass."""
    for ref, switch in two_way_footswitches(circuit).items():
        if (switch.label or "").strip().lower() == NAME:
            return Bypass(ref, _bypassed(switch, guess))
    return None


def chosen_bypass(circuit: Circuit, answer: str, guess: Guess = _nothing) -> Bypass | None:
    """The one of this ref, or none for `none`. ValueError: there's no such footswitch."""
    wanted = answer.strip().lower()
    if wanted == NONE:
        return None
    switches = two_way_footswitches(circuit)
    for ref, switch in switches.items():
        if ref.lower() == wanted:
            return Bypass(ref, _bypassed(switch, guess))
    raise ValueError(
        f"{answer.strip()} isn't a footswitch with two positions in this circuit. "
        f"Choose {', '.join([*switches, NONE])}."
    )


def ask_bypass(
    circuit: Circuit,
    ask: Callable[[str], str],
    say: Callable[[str], None],
    guess: Guess = _nothing,
) -> Bypass | None:
    """What the user answers, Enter for the suggestion (`called_bypass`); asked again until it's
    one of them. Not asked when no footswitch could be it. Then where it's bypassed, when neither
    position is called that, with the one guessed suggested."""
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
            own = chosen_bypass(circuit, ask(f"Its name, or Enter for {default}: ") or default)
            break
        except ValueError as err:
            say(str(err))
    if own is None or _named(switches[own.switch]) is not None:
        return own
    return Bypass(own.switch, _ask_position(switches[own.switch], ask, say, guess))


def _ask_position(
    switch: Switch, ask: Callable[[str], str], say: Callable[[str], None], guess: Guess
) -> int:
    names = switch.position_names
    seems = guess(switch)
    say(f"\nIn which position of {switch.switch} is the pedal bypassed?")
    for k, name in enumerate(names):
        more = " (it looks like this one: the sound goes through unchanged)" if k == seems else ""
        say(f"  {k + 1}: {name}{more}")
    default = SECOND if seems is None else seems
    while True:
        answer = ask(f"1 or 2, or Enter for {default + 1}: ").strip().lower()
        if not answer:
            return default
        if answer in ("1", "2"):
            return int(answer) - 1
        if [name.lower() for name in names].count(answer) == 1:
            return [name.lower() for name in names].index(answer)
        say("Type 1 or 2.")
