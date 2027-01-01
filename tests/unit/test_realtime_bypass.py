"""Which footswitch is a pedal's own bypass (D-1038)."""

from pathlib import Path

import pytest

from solum.circuit.io import load_circuit
from solum.circuit.schema import Circuit
from solum.realtime.bypass import Bypass, ask_bypass, called_bypass, chosen_bypass
from tests.conftest import CircuitBuilder

KLON = Path(__file__).parents[2] / "library" / "starters" / "klon-centaur-aion-built.json"


def drawn(*labels: str, names: list[str] | None = None, foot: bool = True) -> Circuit:
    b = CircuitBuilder("a pedal")
    for k, label in enumerate(labels, 1):
        if foot:
            for pole, nets in {"a": ("out", "wet", "in"), "b": (None, None, None)}.items():
                b.part(f"SW{k}{pole.upper()}", "switch", *nets, kind="footswitch-dpdt", pole=pole,
                       label=label, names=names)  # fmt: skip
        else:
            b.part(f"SW{k}", "switch", "out", "wet", "in", kind="spdt", label=label)
    return b.build()


@pytest.mark.parametrize("label", ["Bypass", "BYPASS", " bypass "])
def test_the_footswitch_called_bypass(label: str) -> None:
    assert called_bypass(drawn("Boost", label)) == Bypass("SW2", 1)


def test_a_buffered_one_beside_a_switch_for_its_mode() -> None:
    """The Klon's Bypass mode is a toggle, and called something else."""
    assert called_bypass(load_circuit(KLON)) == Bypass("SW2", 1)


@pytest.mark.parametrize("label", ["", "Stomp", "Bypass mode"])
def test_none_is_called_that(label: str) -> None:
    assert called_bypass(drawn(label)) is None


def test_a_toggle_called_bypass_is_no_footswitch() -> None:
    assert called_bypass(drawn("Bypass", foot=False)) is None


@pytest.mark.parametrize(
    ("names", "position"),
    [(None, 1), (["Bypassed", "On"], 0), (["bypassed", "Effect"], 0), (["A", "B"], 1)],
)
def test_the_position_called_bypassed_else_the_second(
    names: list[str] | None, position: int
) -> None:
    assert called_bypass(drawn("Bypass", names=names)) == Bypass("SW1", position)


def test_one_chosen_by_its_ref_or_none() -> None:
    circuit = drawn("Boost", "Bypass")
    assert chosen_bypass(circuit, "sw1") == Bypass("SW1", 1)
    assert chosen_bypass(circuit, "None") is None
    with pytest.raises(ValueError, match=r"SW9 isn't a footswitch .* Choose SW1, SW2, none"):
        chosen_bypass(circuit, "SW9")


@pytest.mark.parametrize(
    ("labels", "answers", "found"),
    [
        (("Boost", "Bypass"), [""], Bypass("SW2", 1)),
        (("Boost", "Bypass"), ["SW1"], Bypass("SW1", 1)),
        (("Boost", "Bypass"), ["none"], None),
        (("Boost",), [""], None),
        (("Boost",), ["what?", "SW1"], Bypass("SW1", 1)),
    ],
)
def test_asked(labels: tuple[str, ...], answers: list[str], found: Bypass | None) -> None:
    left, said = list(answers), list[str]()
    assert ask_bypass(drawn(*labels), lambda _: left.pop(0), said.append) == found
    assert left == [] and "  SW1: Boost (On / Bypassed)" in said


def test_not_asked_without_a_footswitch() -> None:
    def ask(_: str) -> str:
        raise AssertionError("asked")

    assert ask_bypass(drawn("Bypass", foot=False), ask, ask) is None


def test_a_position_that_says_nothing_goes_by_the_circuit() -> None:
    """Called Bypassed, it's that one whatever the sound."""
    circuit = drawn("Bypass", names=["Off", "On"])
    for guessed, position in ((0, 0), (1, 1), (None, 1)):
        found = Bypass("SW1", position)
        assert called_bypass(circuit, lambda _, its=guessed: its) == found
        assert chosen_bypass(circuit, "SW1", lambda _, its=guessed: its) == found
    assert called_bypass(drawn("Bypass"), lambda _: 0) == Bypass("SW1", 1)


@pytest.mark.parametrize(
    ("answers", "guessed", "position"),
    [
        (["", ""], 0, 0),
        (["", ""], None, 1),
        (["", "2"], 0, 1),
        (["", "maybe", "off"], 1, 0),
    ],
)
def test_asked_where_it_is_bypassed(answers: list[str], guessed: int | None, position: int) -> None:
    left, said = list(answers), list[str]()
    circuit = drawn("Bypass", names=["Off", "On"])
    found = ask_bypass(circuit, lambda _: left.pop(0), said.append, lambda _: guessed)
    assert found == Bypass("SW1", position) and left == []
    assert any("looks like this one" in line for line in said) == (guessed is not None)
