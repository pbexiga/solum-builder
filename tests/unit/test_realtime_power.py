"""A circuit with its power on for solum-player (D-1039)."""

from typing import Any

import pytest

from solum.circuit.schema import Circuit, DcJack, Jack, Switch
from solum.circuit.supply import powered_off
from solum.realtime.power import powered
from tests.conftest import CircuitBuilder


def pedal(plus: str = "V+", minus: str = "0", battery: bool = True) -> CircuitBuilder:
    b = CircuitBuilder("a pedal").part("IN", "guitar", "in").part("OUT", "amp", "out")
    b.part("R1", "resistor", "V+", "out", value="10k").part(
        "R2", "resistor", "out", "0", value="1k"
    )
    return b.part("BAT1", "battery", plus, minus) if battery else b


def switch(circuit: Circuit, ref: str = "SW1") -> Switch:
    return next(p for p in circuit.parts if isinstance(p, Switch) and p.switch == ref)


def test_a_powered_one_is_as_drawn() -> None:
    drawn = pedal().build()
    assert powered(drawn).circuit == drawn
    assert (powered(drawn).fixed, powered(drawn).said) == (frozenset(), ())


@pytest.mark.parametrize("plug", ["none", "trs"])
def test_a_battery_through_the_input_jack(plug: str) -> None:
    drawn = pedal(minus="ring").part("J1", "jack", "in", "ring", "0", trs=True, plug=plug).build()
    assert powered_off(drawn)
    ours = powered(drawn)
    jack = ours.circuit.part("J1")
    assert isinstance(jack, Jack) and jack.plug == "ts" and not powered_off(ours.circuit)
    assert ours.said == ("J1 has a cable in it for the player.",)


@pytest.mark.parametrize("at", [0, 1])
@pytest.mark.parametrize("lead", ["ground", "plus"])
def test_a_switch_in_either_of_the_batterys_leads(lead: str, at: int) -> None:
    b = pedal(minus="lead") if lead == "ground" else pedal(plus="lead")
    b.part("SW1", "switch", "lead", "0" if lead == "ground" else "V+", None, kind="spdt",
           label="Power", position=at)  # fmt: skip
    ours = powered(b.build())
    assert ours.fixed == {"SW1"} and switch(ours.circuit).position == 0
    assert "SW1 (Power) switches the power" in ours.said[0]


def test_a_switch_after_the_dc_jack() -> None:
    """The rail feeds nothing but the switch, which feeds the pedal."""
    b = CircuitBuilder("a pedal").part("DC", "dcjack", "V+", "0", None)
    b.part("SW1", "switch", "fed", None, "V+", kind="spdt")
    b.part("R1", "resistor", "fed", "0", value="1k")
    ours = powered(b.build())
    assert ours.fixed == {"SW1"} and switch(ours.circuit).position == 1


def test_one_that_chooses_between_supplies_stays() -> None:
    """On either way: 9 V or 18 V. With an off between them it only starts on."""
    for kind, at, on in (("spdt", 1, 1), ("spdt-on-off-on", 1, 0)):
        b = CircuitBuilder("a pedal").part("BAT1", "battery", "a", "0")
        b.part("DC", "dcjack", "b", "0", None).part("R1", "resistor", "fed", "0", value="1k")
        b.part("SW1", "switch", "fed", "a", "b", kind=kind, position=at)
        ours = powered(b.build())
        assert ours.fixed == frozenset() and switch(ours.circuit).position == on


@pytest.mark.parametrize(
    "nets", [("V+", "out", None), ("0", "in", None), ("in", "out", "0")], ids=str
)
def test_a_switch_in_the_sound_stays(nets: tuple[Any, ...]) -> None:
    """Even on a rail or ground: those have the rest of the pedal on them."""
    drawn = pedal().part("SW1", "switch", *nets, kind="spdt", position=1).build()
    assert powered(drawn).circuit == drawn and not powered(drawn).fixed


def test_a_dc_jack_gets_its_plug_only_without_a_battery() -> None:
    def plugged(b: CircuitBuilder) -> bool:
        b.part("DC", "dcjack", "V+", "0", "lug", plugged=False)
        dc = powered(b.build()).circuit.part("DC")
        assert isinstance(dc, DcJack)
        return dc.plugged

    assert plugged(pedal(battery=False))
    assert not plugged(pedal(plus="lug"))
