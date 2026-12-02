"""The generic wiring page (9d1, D-209): its drawings, their sources, the positive-ground note."""

import xml.etree.ElementTree as ET
from pathlib import Path

import yaml

from solum.circuit.build import CircuitBuilder
from solum.circuit.io import load_circuit
from solum.models import load_models
from solum.wiring import DIAGRAMS, heater_step, positive_ground, wiring_page

LIBRARY = Path(__file__).resolve().parents[2] / "library"
WIRING = LIBRARY / "wiring"
STAGE = LIBRARY.parent / "tests/fixtures/circuits/tube-stage.json"


def test_every_drawing_is_an_svg_with_its_source() -> None:
    listed = {f["file"]: f for f in yaml.safe_load((WIRING / "sources.yaml").read_text())["files"]}
    assert set(listed) == {d.file for d in DIAGRAMS} == {p.name for p in WIRING.glob("*.svg")}
    for d in DIAGRAMS:
        root = ET.parse(WIRING / d.file).getroot()
        assert root.get("viewBox") and root.get("class") == "wiring"
        assert listed[d.file]["sources"] and listed[d.file]["follows"]


def test_the_page_carries_each_drawing_styled_inside_it() -> None:
    text = wiring_page(load_circuit(LIBRARY / "starters" / "ts808.json"), WIRING)
    assert text.count('<svg xmlns="http://www.w3.org/2000/svg"') == 3
    assert text.count("<style>.w-wire") == 3 and "stroke: #1E1E1B" in text
    assert "<?xml" not in text and "positive ground" not in text
    assert "Footswitch: 3PDT true bypass" in text and "Wiring · v1.0" in text


def test_a_positive_ground_circuit_is_warned() -> None:
    tone_bender = load_circuit(LIBRARY / "starters" / "tone-bender-mk2.json")
    assert positive_ground(tone_bender)
    assert "positive ground" in wiring_page(tone_bender, WIRING)
    assert not positive_ground(CircuitBuilder("x").rail("V+", 9.0).build())
    both = CircuitBuilder("x").rail("V+", 9.0).rail("V-", -9.0).build()
    assert not positive_ground(both)  # a bipolar supply isn't positive ground


def test_a_tubes_socket_pinout_is_drawn_from_its_model_with_its_heater_wiring() -> None:
    """V5, D-430: each pin by its number and what it is, counted clockwise from the gap
    seen from the wiring side; the heater's wiring as the circuit draws it."""
    models = load_models([LIBRARY / "models"])
    stage = load_circuit(STAGE)
    text = wiring_page(stage, WIRING, models)
    assert "Tube socket: V1 (12AX7), 9-pin noval" in text
    for words in ("V1A plate", "V1A grid", "V1A cathode", "V1B plate", "V1C heater centre tap"):
        assert f">{words}</text>" in text
    assert text.count("<style>.w-wire") == 4
    assert "first after the gap going clockwise" in text
    assert "Heater at 12.6 V: the supply across pins 4 and 5; pin 9 left open." in text
    assert "Tube socket" not in wiring_page(stage, WIRING)  # no models, no pinout


def test_a_heater_at_6v3_has_its_ends_joined_and_its_centre_tap_the_other_side() -> None:
    c = (
        CircuitBuilder("t").rail("V+", 6.3)
        .part("V1A", "triode", "V+", "0", "0", model="12AX7", half="a")
        .part("V1B", "triode", "V+", "0", "0", model="12AX7", half="b")
        .part("V1C", "heater", "0", "V+", "0", model="12AX7")
        .build()
    )  # fmt: skip
    assert heater_step(c, "V1", {"F1": 4, "F2": 5, "CT": 9}) == (
        "Heater at 6.3 V: pins 4 and 5 joined to one side of the heater supply, pin 9 to the other."
    )
