"""The file `solum live --player` writes for solum-player (D-1019, D-1024), and its guitars."""

import json
from pathlib import Path
from typing import Any

import pytest

from solum.circuit.pot import TAPERS
from solum.circuit.schema import Circuit
from solum.guides import pickup_guide
from solum.realtime.bypass import Bypass
from solum.realtime.compile import ElementList
from solum.realtime.pedal import (
    FORMAT_VERSION,
    GUITAR_POTS,
    MOST_CONTROLS,
    TURN_STEPS,
    Pedal,
    player_file,
)
from tests.conftest import CircuitBuilder

ROOT = Path(__file__).parents[2]
LIST = "R R1 a 0 1\nV V_IN a 0 0 1\nR R2 a n1 1\n"


def written(circuit: Circuit, bypass: Bypass | None = None) -> dict[str, Any]:
    return player_file(
        Pedal(circuit, "out", ElementList(LIST, {"out": "n1"})), "1.1", bypass, False
    )


def drawn() -> CircuitBuilder:
    return CircuitBuilder("two knobs").part("IN", "guitar", "in").part("OUT", "amp", "out")


def test_what_it_says_of_the_pedal() -> None:
    circuit = drawn().build().model_copy(update={"type": ["fuzz", "octave"]})
    file = written(circuit)
    assert (file["format"], file["version"]) == ("solum pedal", FORMAT_VERSION)
    assert (file["name"], file["type"], file["engine"]) == ("two knobs", ["fuzz", "octave"], "1.1")
    assert file["circuit"] == {"id": circuit.id, "version": [1, 0], "schema": circuit.schema_}
    assert file["knobs"] == file["switches"] == []


def test_the_guitar_is_left_for_the_player_to_plug_in() -> None:
    file = written(drawn().build())
    assert (file["input"], file["output"]) == ("a", "n1")
    assert file["elements"] == "R R1 a 0 1\nR R2 a n1 1\n"
    alone = CircuitBuilder("no guitar").part("OUT", "amp", "out").build()
    assert written(alone)["input"] is None


def test_a_knob_is_its_name_its_place_and_its_ohms() -> None:
    b = drawn().part("VR1", "pot", "in", "out", "0", value="100k", taper="A", rotation=0.3,
                     label="Gain")  # fmt: skip
    [knob] = written(b.build())["knobs"]
    assert (knob["ref"], knob["name"], knob["at"]) == ("VR1", "Gain", 0.3)
    low, high = (r["ohms"] for r in knob["resistors"])
    assert len(low) == len(high) == TURN_STEPS + 1
    # an audio taper: a tenth of the track at half its turn, and an ohm at the ends
    assert (low[0], low[50], low[100]) == pytest.approx((1.0, 10e3, 100e3))
    assert (high[0], high[50], high[100]) == pytest.approx((100e3, 90e3, 1.0))


def test_a_dual_pot_is_one_knob_and_an_unnamed_one_has_its_ref() -> None:
    b = drawn()
    for gang in "ab":
        b.part(f"VR1{gang.upper()}", "pot", "in", "out", "0", value="10k", gang=gang)
    b.part("VR2", "pot", "in", "out", "0", value="1k")
    dual, single = written(b.build())["knobs"]
    assert (dual["name"], len(dual["resistors"])) == ("VR1", 4)
    assert (single["name"], len(single["resistors"])) == ("VR2", 2)


def test_a_switch_is_its_positions_and_its_contacts_ohms_at_each() -> None:
    """One switch of two poles, the position it's drawn in, and a name of its own."""
    b = drawn()
    for pole in "ab":
        b.part(f"SW1{pole.upper()}", "switch", "in", "out", "0", kind="dpdt-on-off-on",
               pole=pole, position=2, label="Clipping", names=["Soft", "", "Hard"])  # fmt: skip
    [switch] = written(b.build())["switches"]
    assert (switch["ref"], switch["name"], switch["kind"]) == ("SW1", "Clipping", "toggle")
    assert (switch["at"], switch["positions"]) == (2, ["Soft", "Off", "Hard"])
    contacts = {r["name"]: r["ohms"] for r in switch["resistors"]}
    shut, apart = 0.01, 1e12
    assert contacts == {
        f"R_SW1{p}_{p}{lug}": ohms
        for p in "AB"
        for lug, ohms in (("1", [shut, apart, apart]), ("3", [apart, apart, shut]))
    }


def test_a_footswitch_is_told_from_a_toggle() -> None:
    b = drawn()
    for pole in "ab":
        b.part(f"SW1{pole.upper()}", "switch", "in", "out", "0", kind="footswitch-dpdt",
               pole=pole, label="Bypass")  # fmt: skip
    [switch] = written(b.build())["switches"]
    assert (switch["kind"], switch["positions"]) == ("footswitch", ["On", "Bypassed"])


def test_its_own_bypass_or_that_it_has_none() -> None:
    """Said even then, as the player looks for one by its name in a file that says nothing."""
    assert written(drawn().build())["bypass"] is None
    file = written(drawn().build(), Bypass("SW1", 1))
    assert file["bypass"] == {"switch": "SW1", "position": 1}


def test_every_taper_bends_on_a_step_of_the_table() -> None:
    """The player draws straight lines between the steps: exact only then."""
    for points in TAPERS.values():
        for rotation, _ in points:
            assert rotation * TURN_STEPS == pytest.approx(round(rotation * TURN_STEPS))


# ---- the player's own guitars; that they're up to date is in tests/sim ----


def test_the_guitars_volume_pots() -> None:
    offered = json.loads((ROOT / "player" / "data" / "guitar.json").read_text())["pots"]
    assert [p["name"] for p in offered] == ["250k", "500k", "1M"]
    low, high = offered[0]["resistors"]
    assert (low["name"], high["name"]) == ("R_IN_vola", "R_IN_volb")
    # an audio taper: a tenth of the track at half its turn
    assert (low["ohms"][50], high["ohms"][50]) == pytest.approx((25e3, 225e3))
    assert (low["ohms"][100], high["ohms"][100]) == pytest.approx((250e3, 1.0))


def test_every_pickup_in_the_guide_has_its_usual_pot_offered() -> None:
    guide = pickup_guide(ROOT / "library")
    assert {p.volume for p in guide.pickups} <= set(GUITAR_POTS)


def test_past_twenty_knobs_and_switches_it_isnt_written() -> None:
    """The player's card has two pages of ten. Footswitches aren't counted."""
    b = drawn()
    for k in range(MOST_CONTROLS):
        b.part(f"VR{k + 1}", "pot", "in", "out", "0", value="10k")
    b.part("SW1", "switch", "in", "out", kind="footswitch-momentary")
    file = written(b.build())
    assert (len(file["knobs"]), len(file["switches"])) == (MOST_CONTROLS, 1)
    b.part("VR99", "pot", "in", "out", "0", value="10k")
    with pytest.raises(ValueError, match="has 21 knobs and switches"):
        written(b.build())
