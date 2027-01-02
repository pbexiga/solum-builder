"""What a click on a card does, and how loud it is: the Out meter, clipping, and the open block's
levels, on the made-up sound card."""

from pathlib import Path
from typing import Any

import pytest

from solum.audio.render import full_scale_volts
from tests.player.playing import cab
from tests.player.test_window import amp, look_at

Json = dict[str, Any]
CARD = full_scale_volts(12.5)  # its full scale, unless it's told otherwise (D-1057)
VOLTS = full_scale_volts(12.0)  # the main out's, and the most between blocks as a rule
PICKED = 0.3  # of full scale: what the made-up card plays


def both(folder: Path) -> list[Json]:
    wav = folder / "cab.wav"
    wav.write_bytes(cab(48000))
    return [{"kind": "eq"}, amp(), {"kind": "cab", "file": str(wav)}]


def lit(said: Json) -> list[str]:
    """The tiles chosen in the chain."""
    return [
        part["name"]
        for part in said["parts"]
        if part["is"] == "button" and part.get("lit") and part["area"][1] < 100 < part["area"][3]
    ]


def middle(said: Json, name: str) -> str:
    part = next(part for part in said["parts"] if part["name"] == name)
    left, top, right, bottom = part["area"]
    return f"{(left + right) // 2},{(top + bottom) // 2}"


AMP, CAB, PANEL = "200,590", "750,590", "400,515"  # where there's nothing on their cards


def test_only_the_chain_chooses(tmp_path: Path) -> None:
    blocks = both(tmp_path)
    before = look_at(tmp_path, blocks)
    eq, capture, speaker = before["heard"]
    assert lit(before) == [eq]
    said = look_at(tmp_path, blocks, f"--click={AMP}", f"--click={CAB}")
    assert said["pointed"] == [2, 3] and lit(said) == [eq]
    # any card but the chosen block's own
    clicks = [f"--click={at}" for at in (AMP, CAB, PANEL)]
    said = look_at(tmp_path, blocks, f"--press={capture}", *clicks)
    assert said["pointed"] == [0, 3, 1] and lit(said) == [capture]
    said = look_at(tmp_path, blocks, "--press=Guitar", f"--press={capture}", f"--click={PANEL}")
    assert said["pointed"] == [-1] and lit(said) == [capture]
    assert look_at(tmp_path, blocks, f"--click={PANEL}")["pointed"] == [0]
    assert lit(look_at(tmp_path, blocks, f"--press={speaker}")) == [speaker]


def test_a_control_on_a_card_points_nothing_out(tmp_path: Path) -> None:
    blocks = both(tmp_path)
    before = look_at(tmp_path, blocks)
    for control in ("Input", "750 Hz", "5-band EQ", "Amp on", "Level", "High cut", "Cab on"):
        said = look_at(tmp_path, blocks, f"--click={middle(before, control)}")
        assert said["pointed"] == [0], control
        assert lit(said) == lit(before)


def test_nor_does_anything_on_the_large_card(tmp_path: Path) -> None:
    """The EQ's graph is a control too, where it has no point as well (D-1054)."""
    graph = ("300,250", "302,328", "400,420")
    for blocks, names in (
        ([{"kind": "eq"}, amp()], ("Mid band", "Flat", "EQ: Peaks")),
        ([{"kind": "gate"}, amp()], ("Threshold",)),
    ):
        before = look_at(tmp_path, blocks)
        there = [middle(before, name) for name in names]
        for at in (*there, *(graph if "Flat" in names else ())):
            said = look_at(tmp_path, blocks, f"--press={before['heard'][1]}", f"--click={at}")
            assert said["pointed"] == [0], (names, at)


def test_a_right_click_on_a_card_is_its_menu(tmp_path: Path) -> None:
    said = look_at(tmp_path, both(tmp_path), f"--right-click={AMP}")
    assert said["pointed"] == [0]
    assert len(said["menus"]) == 1 and "Remove" in said["menus"][0]


def levels(folder: Path, blocks: list[Json], *options: str, **more: Any) -> Json:
    said = look_at(folder, blocks, "--card", *options, "--play=0.6", **more)
    out: Json = said["levels"]
    out["tiles"] = {part["name"]: part.get("says") for part in said["parts"]}
    return out


def test_how_loud_it_is(tmp_path: Path) -> None:
    said = levels(tmp_path, [{"kind": "eq", "controls": {"level": 6}}], volume=-12)
    assert said["guitar"] == pytest.approx(PICKED, rel=0.01)
    assert said["in"] == pytest.approx(PICKED * CARD, rel=0.02)
    assert said["after"] == pytest.approx(said["in"] * 10 ** (6 / 20), rel=0.02)
    assert said["out"] == pytest.approx(PICKED * CARD / VOLTS * 10 ** (-6 / 20), rel=0.02)
    assert said["figure"] == "-16 dB"  # 0.3 is -10.5
    assert not said["guitar clips"] and not said["out clips"]


def test_the_levels_are_those_of_the_block_on_the_card(tmp_path: Path) -> None:
    blocks = [{"kind": "eq", "controls": {"level": 6}}, {"kind": "gate"}]
    said = levels(tmp_path, blocks, "--press=Noise gate")
    assert said["in"] == pytest.approx(PICKED * CARD * 10 ** (6 / 20), rel=0.02)
    # the amp chosen, the card is still the last one opened, and so are its levels
    said = levels(tmp_path, [*blocks, amp()], "--press=Noise gate", "--press=standard-random")
    assert said["in"] == pytest.approx(PICKED * CARD * 10 ** (6 / 20), rel=0.02)
    said = levels(tmp_path, blocks, "--press=Guitar")
    assert (said["in"], said["after"]) == (0, 0)


def test_clipping_is_said_where_it_happens(tmp_path: Path) -> None:
    blocks = [{"kind": "eq"}]
    said = levels(tmp_path, blocks, "--hard=5", volume=-12)
    assert said["guitar clips"] and not said["out clips"]
    assert said["tiles"]["Guitar"] == "Input clips" and said["figure"] == "-12 dB"
    said = levels(tmp_path, blocks, "--hard=1", volume=12)
    assert said["out clips"] and not said["guitar clips"]
    assert said["figure"] == "Clips" and said["tiles"]["Guitar"] is None


def test_muted_the_meter_says_so(tmp_path: Path) -> None:
    said = levels(tmp_path, [{"kind": "eq"}], "--press=Mute")
    assert said["figure"] == "Muted" and said["guitar"] > 0.1


def test_loudness_goes_by_the_ear(tmp_path: Path) -> None:
    """Twice the voltage is twice as much, and less bass hardly less: 82 Hz squares are heard by
    what's over the bass."""
    said = levels(tmp_path, [{"kind": "eq", "controls": {"level": 6}}])
    assert 0.05 < said["in loud"] < said["in"]
    assert said["after loud"] == pytest.approx(said["in loud"] * 10 ** (6 / 20), rel=0.02)


def test_the_amps_and_the_cabs_levels(tmp_path: Path) -> None:
    """The amp's line is what its capture takes as full, and In is after
    Input, as the capture gets it (D-1079)."""
    blocks = both(tmp_path)
    said = levels(tmp_path, blocks)
    assert said["in"] == pytest.approx(said["amp in"], rel=0.02)
    assert said["amp after"] == pytest.approx(said["cab in"], rel=0.02) and said["cab in"] > 0
    assert said["most"] == said["cab most"] == pytest.approx(VOLTS)
    turned = levels(tmp_path, blocks, "--turn=Input:-20")
    assert turned["amp most"] == pytest.approx(said["amp most"])
    assert turned["amp in"] == pytest.approx(said["amp in"] / 10, rel=0.02)
    assert turned["amp in loud"] == pytest.approx(said["amp in loud"] / 10, rel=0.3)  # it moves
    off = [b | {"on": False} if b["kind"] == "amp" else b for b in blocks]
    past = levels(tmp_path, off, "--turn=Input:-20")  # bypassed, Input does nothing
    assert past["amp in"] == pytest.approx(past["amp after"], rel=0.02)
