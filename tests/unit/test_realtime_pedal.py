"""The file `solum live --player` writes for solum-player (D-1019): its knobs."""

from pathlib import Path

import pytest

from solum.circuit.pot import TAPERS
from solum.circuit.schema import Circuit
from solum.guides import pickup_guide
from solum.realtime.compile import ElementList
from solum.realtime.pedal import BUFFERED, GUITAR_POTS, TURN_STEPS, GuitarPedal, Pedal, player_file
from tests.conftest import CircuitBuilder


def written(circuit: Circuit) -> dict[str, object]:
    pedal = Pedal(circuit, "out", ElementList("R R1 a 0 1\n", {"out": "n1"}))
    return player_file(
        [
            GuitarPedal(BUFFERED, pedal),
            GuitarPedal("P-90", pedal, "500k", ((1.0,), (0.5,), (0.2,))),
        ],
        "abc",
    )


def pots() -> CircuitBuilder:
    return CircuitBuilder("two knobs").part("IN", "guitar", "in").part("OUT", "amp", "out")


def test_a_knob_is_its_name_its_place_and_its_ohms() -> None:
    b = pots().part("VR1", "pot", "in", "out", "0", value="100k", taper="A", rotation=0.3,
                    label="Gain")  # fmt: skip
    file = written(b.build())
    assert (file["format"], file["draft"], file["engine"]) == ("solum-player pedal", True, "abc")
    assert file["name"] == "two knobs"
    as_wired = {"elements": "R R1 a 0 1\n", "output": "n1"}
    assert file["guitars"] == [
        {"name": "Off (buffered)", "pot": None, "taps": [], **as_wired},
        {"name": "P-90", "pot": "500k", "taps": [[1.0], [0.5], [0.2]], **as_wired},
    ]
    [knob] = file["knobs"]  # type: ignore[misc]
    assert (knob["name"], knob["at"]) == ("Gain", 0.3)
    low, high = (r["ohms"] for r in knob["resistors"])
    assert len(low) == len(high) == TURN_STEPS + 1
    # an audio taper: a tenth of the track at half its turn, and an ohm at the ends
    assert (low[0], low[50], low[100]) == pytest.approx((1.0, 10e3, 100e3))
    assert (high[0], high[50], high[100]) == pytest.approx((100e3, 90e3, 1.0))


def test_the_guitars_volume_pots() -> None:
    pots_offered = written(pots().build())["guitar_pots"]
    assert [p["name"] for p in pots_offered] == ["250k", "500k", "1M"]  # type: ignore[attr-defined]
    low, high = pots_offered[0]["resistors"]  # type: ignore[index]
    assert (low["name"], high["name"]) == ("R_IN_vola", "R_IN_volb")
    # an audio taper: a tenth of the track at half its turn
    assert (low["ohms"][50], high["ohms"][50]) == pytest.approx((25e3, 225e3))
    assert (low["ohms"][100], high["ohms"][100]) == pytest.approx((250e3, 1.0))


def test_every_pickup_in_the_guide_has_its_usual_pot_offered() -> None:
    guide = pickup_guide(Path(__file__).parents[2] / "library")
    assert {p.volume for p in guide.pickups} <= set(GUITAR_POTS)


def test_a_dual_pot_is_one_knob_and_an_unnamed_one_has_its_ref() -> None:
    b = pots()
    for gang in "ab":
        b.part(f"VR1{gang.upper()}", "pot", "in", "out", "0", value="10k", gang=gang)
    b.part("VR2", "pot", "in", "out", "0", value="1k")
    dual, single = written(b.build())["knobs"]  # type: ignore[misc]
    assert (dual["name"], len(dual["resistors"])) == ("VR1", 4)
    assert (single["name"], len(single["resistors"])) == ("VR2", 2)


def test_every_taper_bends_on_a_step_of_the_table() -> None:
    """The player draws straight lines between the steps: exact only then."""
    for points in TAPERS.values():
        for rotation, _ in points:
            assert rotation * TURN_STEPS == pytest.approx(round(rotation * TURN_STEPS))
