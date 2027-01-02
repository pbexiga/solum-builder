"""The player's window without a screen or a sound card: solum-player-look draws it with a rig in
it, presses and turns what it's told to, and says what's where (D-1026)."""

import itertools
import json
import subprocess
from pathlib import Path
from typing import Any

import pytest

from solum.simulate import Simulator
from tests.player.playing import CAPTURES, ROOT, SOMEONE, cab, pedal_file

LOOK = ROOT / "build/player/solum-player-look"
STARTERS = sorted(path.stem for path in (ROOT / "library/starters").glob("*.json"))
OWN_BYPASS = "klon-centaur-aion-built"
Json = dict[str, Any]


def look(folder: Path, blocks: list[Json], *options: str, **more: Any) -> tuple[list[Json], Json]:
    """What's in the window, and the rig as it ends."""
    said = look_at(folder, blocks, *options, **more)
    return said["parts"], said["rig"]


def look_at(folder: Path, blocks: list[Json], *options: str, **more: Any) -> Json:
    """All it says."""
    rig = folder / "rig.json"
    rig.write_text(json.dumps({"blocks": blocks, **more}))
    done = subprocess.run(
        [LOOK, rig, folder / "look.png", *options],
        capture_output=True, text=True, timeout=60, env=SOMEONE,
    )  # fmt: skip
    assert done.returncode == 0, done.stderr
    said: Json = json.loads(done.stdout)
    return said


def pedal(sim: Simulator, name: str, folder: Path, **more: Any) -> Json:
    return {"kind": "pedal", "file": str(pedal_file(sim, name, folder)), **more}


def amp() -> Json:
    return {"kind": "amp", "file": str(CAPTURES / "standard-random.nam")}


def names(parts: list[Json], kind: str) -> list[str]:
    return [part["name"] for part in parts if part["is"] == kind]


def assert_in_place(parts: list[Json], width: int, height: int) -> None:
    """All of it inside the window, and nothing over anything else, but for the chain's tiles:
    the open one is wider than its place when the chain is long; and an EQ band's box, which holds
    its figures."""
    for part in parts:
        left, top, right, bottom = part["area"]
        assert 0 <= left < right <= width and 0 <= top < bottom <= height, part
    below = [part for part in parts if part["area"][1] > 0.21 * height]
    for a, b in itertools.combinations(below, 2):
        left, top, right, bottom = a["area"]
        if a["name"].endswith(" band") and b["is"] == "text":
            x, y, far, foot = b["area"]
            if left <= x and far <= right and top <= y and foot <= bottom:
                continue
        apart = (
            a["area"][2] <= b["area"][0] + 1
            or b["area"][2] <= a["area"][0] + 1
            or a["area"][3] <= b["area"][1] + 1
            or b["area"][3] <= a["area"][1] + 1
        )
        assert apart, (a, b)


@pytest.mark.parametrize("name", STARTERS)
def test_every_starter_has_its_controls_in_place(sim: Simulator, name: str, tmp_path: Path) -> None:
    block = pedal(sim, name, tmp_path)
    file = json.loads(Path(block["file"]).read_text())
    for width, height in ((1280, 780), (1100, 670), (1920, 1080)):
        parts, _ = look(tmp_path, [block, amp()], f"--size={width}x{height}")
        assert_in_place(parts, width, height)
        assert [knob["name"] for knob in file["knobs"]] == names(parts, "knob")[
            : len(file["knobs"])
        ]
        buttons = names(parts, "button")
        for switch in file["switches"]:
            if switch["name"] != "Bypass":
                assert any(button.startswith(switch["name"]) for button in buttons)


def made_up(sim: Simulator, folder: Path, knobs: int, switches: list[tuple[str, int]]) -> Json:
    """A Tube Screamer that says it has these: the ones added turn nothing."""
    file = json.loads(pedal_file(sim, "ts808", folder).read_text())
    file["knobs"] = (file["knobs"] + [
        {"ref": f"VR{k}", "name": f"Knob {k}", "at": 0.5, "resistors": []} for k in range(10, 30)
    ])[:knobs]  # fmt: skip
    file["switches"] = [
        {"ref": f"SW{k}", "name": f"Switch {k}", "kind": kind, "at": 0, "resistors": [],
         "positions": [f"Place {p}" for p in range(places)]}
        for k, (kind, places) in enumerate(switches)
    ]  # fmt: skip
    path = folder / "made-up.solum"
    path.write_text(json.dumps(file))
    return {"kind": "pedal", "file": str(path)}


TOGGLE, SELECTOR, DIP, FOOT = ("toggle", 3), ("selector", 6), ("dip", 8), ("footswitch", 2)


@pytest.mark.parametrize("knobs", [3, 4, 5, 6, 7, 8, 10])
@pytest.mark.parametrize(
    "switches",
    [
        [],
        [TOGGLE],
        [TOGGLE] * 2,
        [SELECTOR],
        [SELECTOR, TOGGLE],
        [DIP, TOGGLE, SELECTOR],
        [FOOT] * 2,
        [TOGGLE, FOOT],
        [TOGGLE] + [FOOT] * 3,
    ],
    ids=lambda kinds: "-".join(kind for kind, _ in kinds) or "none",
)
def test_any_number_of_controls_fits(
    sim: Simulator, knobs: int, switches: list[tuple[str, int]], tmp_path: Path
) -> None:
    if knobs + sum(kind != "footswitch" for kind, _ in switches) > 10:
        pytest.skip("two pages: the next test")
    parts, _ = look(tmp_path, [made_up(sim, tmp_path, knobs, switches)])
    assert_in_place(parts, 1280, 780)
    rotaries = sum(kind == "selector" for kind, _ in switches)  # turned as knobs are
    assert len(names(parts, "knob")) == knobs + rotaries + 1  # and Volume


def test_past_ten_controls_there_are_pages(sim: Simulator, tmp_path: Path) -> None:
    block = made_up(sim, tmp_path, 9, [TOGGLE] * 3 + [FOOT])
    first, _ = look(tmp_path, [block])
    second, _ = look(tmp_path, [block], "--press=Page", "--play=.3")
    again, _ = look(tmp_path, [block], "--press=Page", "--play=.3", "--press=Page", "--play=.3")
    for parts, knobs, switches in (
        (first, 9, ["Switch 0", "Switch 3"]),
        (second, 0, ["Switch 1", "Switch 2", "Switch 3"]),
        (again, 9, ["Switch 0", "Switch 3"]),
    ):
        assert_in_place(parts, 1280, 780)
        assert len(names(parts, "knob")) == knobs + 1
        shown = [n for n in names(parts, "button") if n.startswith("Switch")]
        assert sorted(shown) == switches  # the drawn footswitch is on both
        where = {part["name"]: part["area"] for part in parts}
        assert where["Page"][3] <= where["On"][1] + 12  # over the footswitch's lamp
        assert where["More"] == next(p["area"] for p in first if p["name"] == "More")


def test_pages_are_dragged(sim: Simulator, tmp_path: Path) -> None:
    """From between the knobs, as far as an eighth of the way; the ends give and come back."""
    block = made_up(sim, tmp_path, 9, [TOGGLE] * 3)

    def after(*drags: str) -> tuple[int, bool]:
        parts, rig = look(tmp_path, [block], *drags)
        assert rig["blocks"][0]["controls"] == look(tmp_path, [block])[1]["blocks"][0]["controls"]
        return len(names(parts, "knob")) - 1, "Switch 1" in names(parts, "button")

    first, second = (9, False), (0, True)
    at = "--slide=100,384"  # between the rows
    assert after(f"{at},-300") == second
    assert after(f"{at},-40") == first
    assert after(f"{at},300") == first
    assert after(f"{at},-300", "--slide=400,330,300") == first  # past a switch's names
    assert after("--hold=100,384,-300") == (9, True)  # both, side by side


def test_what_is_pressed_and_turned_reaches_the_rig(sim: Simulator, tmp_path: Path) -> None:
    """A lever goes to its next position, a DIP's switch over, a knob where it's put."""
    blocks = [pedal(sim, "marshall-bluesbreaker-aion", tmp_path), amp()]
    _, rig = look(
        tmp_path, blocks, "--turn=Drive:0.8", "--press=Clipping", "--press=Gain 2", "--press=On",
        "--turn=Output:-6", "--press=Amp on", "--turn=Volume:-20",
    )  # fmt: skip
    ours, theirs = rig["blocks"]
    assert ours["controls"]["VR1"] == pytest.approx(0.8)
    assert ours["controls"]["SW1"] == 1
    assert ours["controls"]["SW3"] == 3  # 1 was on
    assert ours["on"] is False
    assert theirs["on"] is False
    assert theirs["controls"]["output"] == pytest.approx(-6)
    # Volume is the pedal's knob first, being the first of that name
    assert ours["controls"]["VR3"] == 0


def test_the_amps_and_the_cabs_cards(tmp_path: Path) -> None:
    """Every slider in its place and heard; the EQ's switch leaves them where they are; a cut at
    its end says Off, and a preset of before opens flat."""
    wav = tmp_path / "cab.wav"
    wav.write_bytes(cab(48000))
    blocks = [amp(), {"kind": "cab", "file": str(wav)}]
    bands = ["80 Hz", "240 Hz", "750 Hz", "2.2 kHz", "6.6 kHz"]
    for width, height in ((1280, 780), (1100, 670), (1920, 1080)):
        parts, rig = look(tmp_path, blocks, f"--size={width}x{height}")
        assert_in_place(parts, width, height)
        knobs = ["Input", "Output", *bands, "Level", "Low cut", "High cut", "Volume"]
        assert names(parts, "knob") == knobs
        assert names(parts, "text").count("Off") == 2
    theirs = rig["blocks"][0]["controls"]
    assert theirs["eq"] == 0
    assert [theirs[f"eq {hertz}"] for hertz in (80, 240, 750, 2200, 6600)] == [0] * 5
    parts, rig = look(
        tmp_path, blocks, "--turn=750 Hz:-7.2", "--turn=6.6 kHz:20", "--press=5-band EQ",
        "--turn=Low cut:80", "--turn=High cut:12500",
    )  # fmt: skip
    ours, speaker = (block["controls"] for block in rig["blocks"])
    assert (ours["eq 750"], ours["eq 6600"], ours["eq"]) == (pytest.approx(-7.2), 12, 1)
    assert (speaker["low cut"], speaker["high cut"]) == (80, 12500)
    assert {"-7.2", "+12.0", "80 Hz", "12.5 kHz"} <= set(names(parts, "text"))


def test_the_footswitch_works_the_circuits_own_bypass(sim: Simulator, tmp_path: Path) -> None:
    parts, rig = look(tmp_path, [pedal(sim, OWN_BYPASS, tmp_path)], "--press=On")
    assert "Bypass" not in names(parts, "button")
    assert rig["blocks"][0]["on"] is False
    assert rig["blocks"][0]["controls"]["SW2"] == 1


def test_a_pedal_written_while_bypassed_is_added_on(sim: Simulator, tmp_path: Path) -> None:
    """Its lamp and its sound agree, wherever the drawn switch was (D-1062)."""
    path = Path(pedal(sim, OWN_BYPASS, tmp_path)["file"])
    file = json.loads(path.read_text())
    [own] = [each for each in file["switches"] if each["ref"] == "SW2"]
    own["at"] = file["bypass"]["position"]
    path.write_text(json.dumps(file))
    add = [f"--file={path}", "--press=Add a block",
           "--press=Pedal: A .solum file from Solum Builder", "--press=From a file...",
           "--press=Add"]  # fmt: skip
    for press, on in (([], True), (["--press=On"], False)):
        _, rig = look(tmp_path, [], *add, *press)
        assert rig["blocks"][0]["on"] is on
        assert rig["blocks"][0]["controls"]["SW2"] == (0 if on else 1)


def test_the_guitar(sim: Simulator, tmp_path: Path) -> None:
    """Its usual pot comes with a pickup; both, and its volume, are the rig's."""
    blocks = [pedal(sim, "fuzz-face", tmp_path)]
    parts, _ = look(tmp_path, blocks, "--press=Guitar")
    assert_in_place(parts, 1280, 780)
    assert not next(part for part in parts if part["name"] == "500k")["enabled"]
    _, rig = look(tmp_path, blocks, "--press=Guitar", "--press=PAF humbucker",
                  "--turn=Guitar volume:0.7")  # fmt: skip
    assert rig["guitar"] == {"pickup": "PAF humbucker", "pot": "500k", "volume": 0.7}


def test_buffered_the_guitars_volume_is_at_ten_and_its_place_kept(
    sim: Simulator, tmp_path: Path
) -> None:
    blocks, guitar = [pedal(sim, "ts808", tmp_path)], {"volume": 0.4}

    def volume(parts: list[Json]) -> tuple[bool, float]:
        [knob] = [part for part in parts if part["name"] == "Guitar volume"]
        return knob["enabled"], knob["at"]

    parts, rig = look(tmp_path, blocks, "--press=Guitar", guitar=guitar)
    assert volume(parts) == (False, 1) and rig["guitar"]["volume"] == 0.4
    parts, _ = look(tmp_path, blocks, "--press=Guitar", "--press=P-90", guitar=guitar)
    assert volume(parts) == (True, 0.4)


def test_it_says_when_the_first_pedal_reacts_to_the_guitar(sim: Simulator, tmp_path: Path) -> None:
    """As its file has it; one from before files did says nothing."""
    fuzz, muff = pedal(sim, "fuzz-face", tmp_path), pedal(sim, "big-muff-pi-v3", tmp_path)

    def said(*blocks: Json, options: tuple[str, ...] = ()) -> str:
        parts, _ = look(tmp_path, list(blocks), "--press=Guitar", *options)
        return " ".join(text for text in names(parts, "text") if "reacts" in text)

    assert said(fuzz).startswith("The Fuzz Face reacts to the guitar")
    assert said(muff | {"on": False}, fuzz).startswith("The Fuzz Face")
    assert said(pedal(sim, "dallas-rangemaster", tmp_path)).startswith("The Dallas Rangemaster")
    for blocks in ([muff], [muff, fuzz], [{"kind": "eq"}, fuzz], [amp()], []):
        assert said(*blocks) == ""
    assert said(fuzz, options=("--press=PAF humbucker",)) == ""
    old = json.loads(Path(fuzz["file"]).read_text())
    del old["reacts_to_pickup"]
    (tmp_path / "old.solum").write_text(json.dumps(old))
    assert said(fuzz | {"file": str(tmp_path / "old.solum")}) == ""


def test_past_twenty_controls_a_pedal_isnt_opened(sim: Simulator, tmp_path: Path) -> None:
    """Two pages are the most; its footswitches aren't counted."""
    parts, _ = look(tmp_path, [made_up(sim, tmp_path, 18, [TOGGLE] * 2 + [FOOT])])
    assert "Page" in names(parts, "button")
    parts, _ = look(tmp_path, [made_up(sim, tmp_path, 18, [TOGGLE] * 3)])
    assert "Page" not in names(parts, "button")


def test_a_lever_goes_back_and_forth_and_its_names_are_pressed(
    sim: Simulator, tmp_path: Path
) -> None:
    block = pedal(sim, "boss-ds1-aion", tmp_path)
    parts, _ = look(tmp_path, [block])
    ref = next(s["ref"] for s in json.loads(Path(block["file"]).read_text())["switches"]
               if s["name"] == "Mode")  # fmt: skip

    def after(*options: str) -> int:
        _, rig = look(tmp_path, [block], *options)
        return int(rig["blocks"][0]["controls"][ref])

    press = "--press=Mode"
    assert [after(*[press] * times) for times in range(5)] == [0, 1, 2, 1, 0]
    left, top, _, bottom = next(part["area"] for part in parts if part["name"] == "Mode")
    first = (top + bottom - 20 - 69) / 2 + 3 + 10  # the middle of the first name's row
    names_at = [f"--click={left + 40},{round(first + 21 * k)}" for k in range(3)]
    assert [after(press, each) for each in names_at] == [0, 1, 2]
    assert after(f"--click={left + 12},{round(first + 42)}") == 1  # on the lever: a position on
    assert after(f"--click={left + 150},{round(first + 42)}") == 0  # past the words


def test_a_rotary_switch_is_turned(sim: Simulator, tmp_path: Path) -> None:
    """From position to position; under its name the one it's in, which gives them all."""
    block = made_up(sim, tmp_path, 3, [TOGGLE, SELECTOR])
    parts, rig = look(tmp_path, [block], "--turn=Switch 1:3.4")
    assert rig["blocks"][0]["controls"]["SW1"] == 3
    assert "Switch 1, all positions" in names(parts, "button")
    assert_in_place(parts, 1280, 780)
    _, rig = look(tmp_path, [block], "--turn=Switch 1:99")
    assert rig["blocks"][0]["controls"]["SW1"] == 5


def quality(folder: Path, block: Json, *options: str, chain: str) -> tuple[str, list[str], str]:
    """What the pedal has of its own, its menu's four lines, and what its card says of it."""
    said = look_at(folder, [block], *options, "--press=More", quality=chain)
    lines = said["menus"][-1].split("|")
    three = next(k for k, line in enumerate(lines) if "Default (" in line)
    own = said["rig"]["blocks"][0].get("quality", "default")
    return (
        own,
        lines[three : three + 3],
        "CPU saver" if "CPU saver" in names(said["parts"], "text") else "",
    )


def test_the_quality_is_in_the_pedals_menu(sim: Simulator, tmp_path: Path) -> None:
    """All three, the one it has ticked; its card says only that it's in CPU saver."""
    ts = pedal(sim, "ts808", tmp_path)
    to = ("--pick=High fidelity", "--press=More")
    assert quality(tmp_path, ts, chain="cpu saver") == (
        "default", ["Default (CPU saver)*", "High fidelity", "CPU saver"], "CPU saver",
    )  # fmt: skip
    assert quality(tmp_path, ts, *to, chain="cpu saver") == (
        "high fidelity", ["Default (CPU saver)", "High fidelity*", "CPU saver"], "",
    )  # fmt: skip
    back = ("--pick=Default (CPU saver)", "--press=More")
    assert quality(tmp_path, ts, *to, *back, chain="cpu saver")[0] == "default"
    assert quality(tmp_path, ts, chain="high fidelity")[2] == ""


def test_a_pedal_that_cant_take_cpu_saver_isnt_offered_it(sim: Simulator, tmp_path: Path) -> None:
    ts = pedal(sim, "ts808", tmp_path)
    only_high = json.loads(Path(ts["file"]).read_text()) | {"cpu_saver": False}
    (tmp_path / "high.solum").write_text(json.dumps(only_high))
    high = ts | {"file": str(tmp_path / "high.solum")}
    assert quality(tmp_path, high, chain="cpu saver")[1:] == (
        ["-Default (CPU saver)", "High fidelity*", "-CPU saver"], "",
    )  # fmt: skip


def test_a_pedal_that_reacts_says_whether_it_loads_the_guitar(
    sim: Simulator, tmp_path: Path
) -> None:
    fuzz, ts = pedal(sim, "fuzz-face", tmp_path), pedal(sim, "ts808", tmp_path)
    paf = {"pickup": "PAF humbucker"}

    def said(blocks: list[Json], opened: str, **more: Any) -> list[str]:
        parts, _ = look(tmp_path, blocks, f"--press={opened}", **more)
        return [t for t in names(parts, "text") if t in ("Buffered input", "Loads the guitar")]

    face, screamer = "Fuzz Face (AC128)", "Ibanez TS808 Tube Screamer"
    assert said([fuzz], face) == ["Buffered input"]
    assert said([fuzz], face, guitar=paf) == ["Loads the guitar"]
    assert said([ts, fuzz], face, guitar=paf) == ["Buffered input"]
    assert said([ts | {"on": False}, fuzz], face, guitar=paf) == ["Loads the guitar"]
    off = {"on": False}  # by its place, as if it were on
    assert said([fuzz | off], face) == ["Buffered input"]
    assert said([fuzz | off], face, guitar=paf) == ["Loads the guitar"]
    assert said([ts, fuzz | off], face, guitar=paf) == ["Buffered input"]
    assert said([ts], screamer, guitar=paf) == []


def test_the_guitars_volume_in_the_chain(sim: Simulator, tmp_path: Path) -> None:
    """There with a pickup chosen, and the same one as in the guitar's panel."""
    blocks, name = [pedal(sim, "fuzz-face", tmp_path)], "Guitar volume in the chain"
    parts, _ = look(tmp_path, blocks)
    assert name not in names(parts, "knob")
    guitar = {"pickup": "PAF humbucker", "volume": 0.4}
    parts, rig = look(tmp_path, blocks, f"--turn={name}:0.7", "--press=Guitar", guitar=guitar)
    assert rig["guitar"]["volume"] == 0.7
    places = [part["at"] for part in parts if part["name"] in (name, "Guitar volume")]
    assert places == [0.7, 0.7]


def test_a_double_click_is_its_footswitch(sim: Simulator, tmp_path: Path) -> None:
    ts, own = pedal(sim, "ts808", tmp_path), pedal(sim, OWN_BYPASS, tmp_path)
    blocks = [ts, {"kind": "eq"}, own, amp()]
    said = look_at(tmp_path, blocks)
    first, eq, klon, capture = said["heard"]
    for k, name in enumerate((first, eq, klon, capture)):
        _, rig = look(tmp_path, blocks, f"--double={name}")
        assert [each["on"] for each in rig["blocks"]] == [j != k for j in range(4)]
        _, rig = look(tmp_path, blocks, f"--double={name}", f"--double={name}")
        assert all(each["on"] for each in rig["blocks"])
    _, rig = look(tmp_path, blocks, f"--double={klon}")
    assert rig["blocks"][2]["controls"]["SW2"] == 1
    _, rig = look(tmp_path, blocks, "--double=Guitar")
    assert all(each["on"] for each in rig["blocks"])


def test_the_brackets_are_in_a_name_only_to_tell_two_apart(sim: Simulator, tmp_path: Path) -> None:
    fuzz, klon, aion = (
        pedal(sim, name, tmp_path) for name in ("fuzz-face", "klon-centaur", "klon-centaur-aion")
    )
    assert look_at(tmp_path, [fuzz, aion, aion])["called"] == ["Fuzz Face"] + ["Klon Centaur"] * 2
    called = look_at(tmp_path, [fuzz, klon, aion])["called"]
    assert called == ["Fuzz Face", "Klon Centaur", "Klon Centaur (Aion Refractor)"]


def test_a_file_that_is_gone(sim: Simulator, tmp_path: Path) -> None:
    """Said, with what to do; the rest plays, and how it was set is kept for when it's found."""
    gone = {"kind": "pedal", "file": str(tmp_path / "gone.solum"), "controls": {"VR1": 0.25}}
    parts, rig = look(tmp_path, [gone, pedal(sim, "ts808", tmp_path)])
    assert {"Find it...", "Remove"} <= set(names(parts, "button"))
    assert rig["blocks"][0]["controls"] == {"VR1": 0.25}
    _, rig = look(tmp_path, [gone, pedal(sim, "ts808", tmp_path)], "--press=Remove")
    assert len(rig["blocks"]) == 1


PEDAL, OWN = (
    "Pedal: A .solum file from Solum Builder",
    "Built in: EQ, gate, delay, reverb, no file",
)
AMP, CAB = "Amp: A NAM capture, .nam", "Cab: An impulse response, .wav"


def to_add(parts: list[Json]) -> list[str]:
    kinds = ("Pedal: ", "Built in: ", "Amp: ", "Cab: ")
    return [name for name in names(parts, "button") if name.startswith(kinds)]


def test_nothing_in_the_chain(tmp_path: Path) -> None:
    """The four things to add have the room to themselves, at any size."""
    for width, height in ((1280, 780), (1100, 670), (1920, 1080)):
        parts, rig = look(tmp_path, [], f"--size={width}x{height}")
        assert_in_place(parts, width, height)
        assert to_add(parts) == [PEDAL, OWN, AMP, CAB]
        assert names(parts, "knob") == []
        assert rig["blocks"] == []
    parts, _ = look(tmp_path, [], "--press=Add a block")
    assert to_add(parts) == [PEDAL, OWN, AMP, CAB]  # once: no window over the same boxes
    parts, rig = look(tmp_path, [], f"--press={OWN}", "--press=EQ", "--press=Add")
    assert [block["kind"] for block in rig["blocks"]] == ["eq"]
    assert to_add(parts) == []
    assert_in_place(parts, 1280, 780)
    assert "Volume" in names(parts, "knob")


def test_no_pedal_in_the_chain(tmp_path: Path) -> None:
    """With an amp alone only a pedal is offered, and the amp stays in reach."""
    for width, height in ((1280, 780), (1100, 670), (1920, 1080)):
        parts, _ = look(tmp_path, [amp()], f"--size={width}x{height}")
        assert_in_place(parts, width, height)
        assert to_add(parts) == [PEDAL]
        assert {"Input", "Output", "Volume"} <= set(names(parts, "knob"))


def test_the_window_under_the_plus(sim: Simulator, tmp_path: Path) -> None:
    """Pressed again it closes; an EQ picked by it goes in before the amp."""
    blocks = [pedal(sim, "ts808", tmp_path), amp()]
    plus = "--press=Add a block"
    for width, height in ((1280, 780), (1100, 670), (1920, 1080)):
        parts, rig = look(tmp_path, blocks, plus, f"--size={width}x{height}")
        assert to_add(parts) == [PEDAL, OWN, "Amp: Replaces standard-random", CAB]
        assert_in_place([p for p in parts if p["name"] in to_add(parts)], width, height)
        assert len(rig["blocks"]) == 2
    parts, rig = look(tmp_path, blocks, plus, plus)
    assert to_add(parts) == []
    assert len(rig["blocks"]) == 2
    parts, rig = look(tmp_path, blocks, plus, f"--press={OWN}", "--press=EQ", "--press=Add")
    assert to_add(parts) == []
    assert [block["kind"] for block in rig["blocks"]] == ["pedal", "eq", "amp"]


def test_a_long_chain_stays_in_the_window(sim: Simulator, tmp_path: Path) -> None:
    parts, _ = look(tmp_path, [pedal(sim, "ts808", tmp_path)] * 16, "--size=1100x670")
    assert_in_place(parts, 1100, 670)
    tiles = [part for part in parts if part["area"][1] < 100]
    assert sum(name.startswith("Ibanez") for name in names(tiles, "button")) == 16


def test_built_in_blocks_say_what_theyre_set_to_in_the_chain(tmp_path: Path) -> None:
    """As it's turned, too."""
    blocks: list[Json] = [{"kind": kind} for kind in ("eq", "gate", "delay", "reverb")]

    def said(*options: str) -> list[str]:
        parts, _ = look(tmp_path, blocks, *options)
        tiles = [part for part in parts if "says" in part]
        return [tile["says"] for tile in sorted(tiles, key=lambda tile: tile["area"][0])]

    assert said() == ["5-band", "-68 dB", "440 ms, Dotted 1/8", "Plate"]
    turned = said(
        "--press=Delay", "--figure=Time:400", "--press=Noise gate", "--figure=Threshold:-50"
    )
    assert turned == ["5-band", "-50 dB", "300 ms, Dotted 1/8", "Plate"]
