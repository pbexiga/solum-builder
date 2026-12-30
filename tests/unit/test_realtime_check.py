"""The live check's knob settings and its words; what it measures is in tests/sim."""

import numpy as np
import pytest

from solum import report
from solum.realtime.check import (
    Cost,
    LiveCheck,
    Trouble,
    knob_corners,
    played_inputs,
    switch_settings,
)
from solum.realtime.compile import Refusal
from tests.conftest import CircuitBuilder


def with_pots(count: int) -> CircuitBuilder:
    b = CircuitBuilder()
    for k in range(count):
        b.part(f"VR{k + 1}", "pot", "a", "b", "0", value="100k")
    return b


def test_few_knobs_are_tried_in_the_middle_too() -> None:
    assert knob_corners(with_pots(0).build()) == [{}]
    assert [c["VR1"] for c in knob_corners(with_pots(1).build())] == [0.0, 0.5, 1.0]
    assert len(knob_corners(with_pots(3).build())) == 27
    assert len(knob_corners(with_pots(4).build())) == 16


def test_many_knobs_are_turned_one_at_a_time() -> None:
    corners = knob_corners(with_pots(8).build())
    assert len(corners) == 18
    assert dict.fromkeys((f"VR{k}" for k in range(1, 9)), 1.0) in corners
    assert all(sum(c.values()) in (0.0, 1.0, 7.0, 8.0) for c in corners)


def test_switches_are_tried_where_they_arent_drawn() -> None:
    b = CircuitBuilder().part("SW1", "switch", "a", "b", "c", position=1)
    assert switch_settings(b.build()) == [{"SW1": 0}]
    b.part("SW2", "switch", "a", "b", "c", kind="spdt-on-off-on")
    assert len(switch_settings(b.build())) == 5  # of 2 x 3
    assert switch_settings(with_pots(1).build()) == []


def test_many_switches_are_thrown_one_at_a_time() -> None:
    b = CircuitBuilder()
    for k in range(6):
        b.part(f"SW{k + 1}", "switch", "a", "b", "c")
    settings = switch_settings(b.build())
    assert len(settings) == 6 and all(sum(s.values()) == 1 for s in settings)


def test_it_names_a_switchs_position() -> None:
    b = with_pots(1).part("SW1", "switch", "a", "b", "c", label="Mode", names=["Low", "High"])
    check = LiveCheck(rested=True, dearest_switches={"SW1": 1}, settings=3, positions=1,
                      troubles=(Trouble({}, None, {"SW1": 1}),))  # fmt: skip
    said = report.live_text(check, b.build())
    assert "3 knob settings, 2 switch settings" in said
    assert said.count("with Mode at High") == 2


def test_a_circuit_it_cant_play_says_why() -> None:
    check = LiveCheck(reasons=(Refusal("U3", "U3 is a charge pump."),))
    said = report.live_text(check, with_pots(0).build())
    assert said == "Can it be played live? No.\n  U3 is a charge pump."
    assert report.live_summary(check)["playable"] is False


def test_what_it_says_of_one_it_can() -> None:
    check = LiveCheck(
        rested=True, response_db=0.071, response_hz=20000.0, harmonics_db=1.7,
        drawn=Cost(0.14, 0.17), dearest=Cost(0.2, 0.4), dearest_knobs={"VR1": 1.0}, settings=3,
        troubles=(Trouble({"VR1": 0.5}, "a 3 kHz sine wave", part="Q2"),
                  Trouble({"VR1": 0.0}, None)),
    )  # fmt: skip
    said = report.live_text(check, with_pots(1).build())
    assert "within 0.07 dB from 20 Hz to 20 kHz" in said
    assert "within 1.70 dB (more than our 1 dB)" in said
    assert "Knobs as drawn: 14%, 17% in its busiest moment" in said
    assert "with VR1 at 100%" in said
    assert "a 3 kHz sine wave: the output was muted, with VR1 at 50% (it gave up on Q2)" in said
    assert "no resting voltages found, with VR1 at 0%" in said
    assert report.live_summary(check)["playable"] is True


def test_with_nothing_wrong_it_says_so() -> None:
    said = report.live_text(LiveCheck(rested=True, settings=1), with_pots(0).build())
    assert "Yes: the engine could follow it everywhere." in said
    assert "nothing comes out with the knobs as drawn" in said


def test_it_says_where_cpu_saver_fails() -> None:
    check = LiveCheck(rested=True, settings=3,
                      saver_troubles=(Trouble({"VR1": 0.5}, "an 82 Hz square wave"),))  # fmt: skip
    said = report.live_text(check, with_pots(1).build())
    assert "Yes: the engine could follow it everywhere." in said
    where = said[said.index("CPU saver") :]
    assert "an 82 Hz square wave: the output was muted, with VR1 at 50%" in where
    assert "it can be used" not in where
    extreme = LiveCheck(rested=True, settings=3, saver_extremes=check.saver_troubles)
    said = report.live_text(extreme, with_pots(1).build())
    assert "with VR1 at 50%" in said and "it can be used" in said


def test_a_loud_pedals_wave_is_as_measured() -> None:
    wave = played_inputs(48000)["a loud pedal before it"]
    assert np.abs(wave).max() == pytest.approx(7.2, abs=0.01)
    assert 3 < np.abs(np.diff(wave)).max() < 4
