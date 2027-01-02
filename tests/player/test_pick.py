"""Choosing a pedal, an amp or a cab by ear, and the Library's Pedals, Amps and Cabs (D-1033,
D-1034)."""

import json
import shutil
from pathlib import Path

import numpy as np
import pytest

from solum.audio.render import RATE
from solum.realtime.native import Samples
from solum.simulate import Simulator
from tests.player.playing import CAPTURES, PAF, cab, pedal_file, played
from tests.player.test_chain import amp, held, pedal, rig, speaker
from tests.player.test_preset_window import Player, block, kinds, save_as
from tests.player.test_window import Json

AMP = CAPTURES / "standard-random.nam"
TS, FUZZ, KLON = "Ibanez TS808 Tube Screamer", "Fuzz Face (AC128)", "Klon Centaur"


# ---- what's heard ----


def steps(y: Samples) -> float:
    return float(np.abs(np.diff(y[RATE // 4 :])).max())


def assert_ends_as(ours: Samples, *whole: Samples) -> None:
    """At its end it's the last of `whole`, and on the way there's no step larger than theirs."""
    end = whole[-1]
    assert np.abs(ours[-RATE // 5 :] - end[-RATE // 5 :]).max() < 0.02 * np.abs(end).max()
    assert steps(ours) < 1.15 * max(steps(y) for y in whole)


@pytest.mark.parametrize("pickup", ["", PAF])
@pytest.mark.parametrize("old", [0, 1])
def test_tried_one_after_another_and_given_up_or_kept(
    sim: Simulator, tmp_path: Path, old: int, pickup: str
) -> None:
    """In a new block at the front, or in the place of the first."""
    ts, fuzz, klon = (pedal(sim, n, tmp_path) for n in ("ts808", "fuzz-face", "klon-centaur"))
    ts["controls"] = {"VR2": 0.9}  # Tone
    more: Json = {"guitar": {"pickup": pickup}}

    def play(*blocks: Json, events: list[Json] | None = None) -> Samples:
        return played(tmp_path, held(), rig(tmp_path, *blocks, events=events, **more))

    tries = [
        {"at": 0.5 + 0.2 * k, "do": "try", "to": "pedal", "block": old, "file": each["file"]}
        for k, each in enumerate((fuzz, klon))
    ]
    before = play(ts)
    rest = [] if old else [ts]
    heard = [before, play(fuzz, *rest), play(klon, *rest)]
    assert_ends_as(play(ts, events=[*tries, {"at": 0.9, "do": "keep"}]), *heard)
    back = play(ts, events=[*tries, {"at": 0.9, "do": "give up"}])
    assert_ends_as(back, *heard, before)
    fast = [event | {"at": 0.5 + 0.003 * k} for k, event in enumerate(tries)]
    back = play(ts, events=[*fast, {"at": 0.507, "do": "give up"}])
    assert_ends_as(back, *heard, before)


def test_the_knobs_are_the_first_ones_not_the_last_tried(sim: Simulator, tmp_path: Path) -> None:
    """The one tried in between has no Tone: it's still where it was in the block replaced."""
    ts, fuzz = (pedal(sim, name, tmp_path) for name in ("ts808", "fuzz-face"))
    ts["controls"] = {"VR2": 0.9}
    again = tmp_path / "again.solum"
    again.write_text(Path(ts["file"]).read_text() + "\n")
    events = [
        {"at": 0.3, "do": "try", "to": "pedal", "block": 1, "file": fuzz["file"]},
        {"at": 0.5, "do": "try", "to": "pedal", "block": 1, "file": str(again)},
    ]
    ours = played(tmp_path, held(), rig(tmp_path, ts, events=events))
    as_it_was = played(tmp_path, held(), rig(tmp_path, ts))
    assert np.abs(ours[RATE:] - as_it_was[RATE:]).max() < 0.02 * np.abs(as_it_was).max()


def test_an_amp_and_a_cab_given_up(tmp_path: Path) -> None:
    box, amped = speaker(tmp_path), amp(output=-20)
    events = [
        {"at": 0.5, "do": "try", "to": "amp", "file": str(AMP), "place": 0},
        {"at": 0.7, "do": "give up"},
        {"at": 0.9, "do": "try", "to": "cab", "block": 1, "file": box["file"]},
        {"at": 1.0, "do": "give up"},
    ]
    alone = played(tmp_path, held(), rig(tmp_path, box))
    ours = played(tmp_path, held(), rig(tmp_path, box, events=events))
    assert_ends_as(ours, played(tmp_path, held(), rig(tmp_path, amped, box)), alone)


# ---- the window ----


@pytest.fixture
def files(sim: Simulator, tmp_path: Path) -> dict[str, Path]:
    folder = tmp_path / "files"
    folder.mkdir()
    out = {"ts": pedal_file(sim, "ts808", folder), "fuzz": pedal_file(sim, "fuzz-face", folder),
           "klon": pedal_file(sim, "klon-centaur", folder)}  # fmt: skip
    out["amp"] = Path(shutil.copy(AMP, folder / "Plexi, bright.nam"))
    out["tweed"] = folder / "Tweed.nam"
    capture = json.loads(AMP.read_text())
    capture["sample_rate"] = 48000
    capture["metadata"] |= {"gear_make": "Fender", "gear_model": "Deluxe", "tone_type": "hi_gain"}
    out["tweed"].write_text(json.dumps(capture))
    out["cab"] = folder / "V30.wav"
    out["cab"].write_bytes(cab(RATE))
    return out


class Stocked(Player):
    """Someone with a TS808 playing, and the other pedals, the amps and the cab in the library."""

    def on(self, shelf: str) -> list[str]:
        folder = self.home / "Solum Player" / shelf
        return sorted(str(p.relative_to(folder)) for p in folder.rglob("*.*"))

    def stars(self) -> list[Json]:
        out: list[Json] = json.loads((self.home / "Solum Player" / "stars.json").read_text())
        return out


@pytest.fixture
def me(tmp_path: Path, files: dict[str, Path]) -> Stocked:
    me = Stocked(tmp_path / "me")
    me.start()
    root = me.home / "Solum Player"
    assert sorted(p.name for p in root.iterdir()) == ["Amps", "Cabs", "Pedals", "Presets"]
    (root / "Pedals" / "Mine").mkdir()
    shutil.copy(files["fuzz"], root / "Pedals" / "fuzz.solum")
    shutil.copy(files["klon"], root / "Pedals" / "Mine" / "klon.solum")
    for name in ("amp", "tweed"):
        shutil.copy(files[name], root / "Amps")
    shutil.copy(files["cab"], root / "Cabs")
    return me


@pytest.fixture
def ts(files: dict[str, Path]) -> list[Json]:
    return [block("pedal", files["ts"])]


ADD = ["--press=Add a block", "--press=Pedal: A .solum file from Solum Builder"]


def last(me: Player, name: str) -> Json:
    out: Json = [p for p in me.parts if p["name"] == name][-1]
    return out


def test_what_is_clicked_plays_and_the_next_takes_its_place(me: Stocked, ts: list[Json]) -> None:
    said = me.start(*ADD, blocks=ts)
    assert said["heard"] == [TS] and not me.enabled("Add")
    assert me.start(*ADD, f"--press={FUZZ}", blocks=ts)["heard"] == [TS, FUZZ]
    both = [*ADD, f"--press={FUZZ}", f"--press={KLON}"]
    assert me.start(*both, blocks=ts)["heard"] == [TS, KLON]
    assert me.start(*both, "--press=Cancel", blocks=ts)["heard"] == [TS]
    said = me.start(*both, "--press=Add", blocks=ts)
    assert said["heard"] == [TS, KLON]
    assert "Cancel" not in me.buttons() and last(me, "Save")["enabled"]


def test_cancelled_a_preset_isnt_changed(me: Stocked, ts: list[Json]) -> None:
    me.start(*save_as("Lead"), blocks=ts)
    me.start(*ADD, f"--press={FUZZ}", "--press=Cancel")
    assert not me.enabled("Save")
    said = me.start(*ADD, f"--press={FUZZ}", "--leave")  # closed while choosing: that isn't kept
    assert said["left"] and said["heard"] == [TS]


def test_a_new_one_is_as_its_file_has_it(me: Stocked, files: dict[str, Path]) -> None:
    """Not where a pedal tried before it was put, nor like the block next to it."""
    turned = [block("pedal", files["ts"]) | {"controls": {"VR2": 0.9}}]
    said = me.start(*ADD, f"--press={FUZZ}", f"--file={files['ts']}", "--press=From a file...",
                    "--press=Add", blocks=turned)  # fmt: skip
    controls = [each["controls"]["VR2"] for each in said["rig"]["blocks"]]
    assert controls == pytest.approx([0.9, 0.5])


def test_the_groups_and_the_words_find(me: Stocked, ts: list[Json]) -> None:
    me.start(*ADD, "--press=Mine", blocks=ts)
    assert KLON in me.buttons() and FUZZ not in me.buttons()
    assert "+ New group..." not in me.buttons()
    me.start(*ADD, "--type=Find a pedal:fuzz", blocks=ts)
    assert KLON not in me.buttons() and FUZZ in me.buttons()


def test_one_that_cant_be_played_says_why(me: Stocked, ts: list[Json], tmp_path: Path) -> None:
    (me.home / "Solum Player" / "Pedals" / "Old one.solum").write_text(
        json.dumps({"format": "solum-player pedal", "name": "x"})
    )
    said = me.start(*ADD, f"--press={FUZZ}", "--press=Old one", blocks=ts)
    assert said["heard"] == [TS] and not me.enabled("Add")
    assert me.start(*ADD, "--press=Old one", f"--press={FUZZ}", blocks=ts)["heard"] == [TS, FUZZ]
    assert me.enabled("Add")


@pytest.mark.parametrize("on_global", [False, True])
def test_another_amp_keeps_its_knobs_and_cancel_brings_it_back(
    me: Stocked, ts: list[Json], files: dict[str, Path], on_global: bool
) -> None:
    chain = [*ts, block("amp", files["amp"]) | {"controls": {"output": -5}}]
    if on_global:
        turned = ["--press=Global", "--press=Amp...", "--press=Plexi, bright", "--press=Add",
                  "--turn=Output:-5", *save_as("Lead")]  # fmt: skip
        me.start(*turned, blocks=ts)
        chain = []
    mark = "global " if on_global else ""

    def output() -> float:
        return float(next(p["at"] for p in me.parts if p["name"] == "Output"))

    change = ["--press=Add a block", "--press=Amp: Replaces Plexi, bright", "--press=Tweed"]
    for end, name in ((["--press=Cancel"], "Plexi, bright"), (["--press=Replace"], "Tweed")):
        said = me.start(*change, *end, blocks=chain or None)
        assert said["heard"] == [TS, mark + name]
        assert output() == pytest.approx(-5)
    if on_global:
        assert me.start()["heard"] == [TS, "global Tweed"]  # kept on the computer
        assert not me.enabled("Save")


def test_the_one_there_was_clicked_again_is_no_change(
    me: Stocked, ts: list[Json], files: dict[str, Path]
) -> None:
    change = ["--press=Add a block", "--press=Amp: Replaces Plexi, bright", "--press=Tweed",
              "--press=Plexi, bright"]  # fmt: skip
    said = me.start(*change, blocks=[*ts, block("amp", files["amp"])])
    assert said["heard"] == [TS, "Plexi, bright"] and not me.enabled("Replace")


def test_sixteen_blocks_say_so_at_once(me: Stocked, ts: list[Json]) -> None:
    me.start(*ADD, blocks=[*ts, *[{"kind": "eq"}] * 15])
    assert "the most there can be" in me.words() and "From a file..." not in me.buttons()


# ---- the shelves ----


def shelf(name: str) -> list[str]:
    return ["--press=New preset", "--press=Library...", f"--press={name}"]


def test_import_checks_and_copies_several(me: Stocked, files: dict[str, Path]) -> None:
    bad = files["ts"].with_name("bad.solum")
    bad.write_text("{}")
    several = "|".join(str(p) for p in (files["ts"], bad, files["fuzz"]))
    me.start(*shelf("Pedals"), f"--file={several}", "--press=Import...")
    assert "bad.solum: This isn't a pedal" in me.words()
    # by its name, and one that's there already stays the only one
    assert me.on("Pedals") == ["Ibanez TS808 Tube Screamer.solum", "Mine/klon.solum", "fuzz.solum"]
    slow = files["amp"].with_name("Slow.nam")
    slow.write_text(json.dumps(json.loads(AMP.read_text()) | {"sample_rate": 44100}))
    me.start(*shelf("Amps"), f"--file={slow}", "--press=Import...")
    assert "44.1 kHz" in me.words() and len(me.on("Amps")) == 2


def test_another_of_the_same_name_gets_a_number(me: Stocked, files: dict[str, Path]) -> None:
    file = json.loads(files["fuzz"].read_text())
    file["type"] = ["boost"]
    files["fuzz"].write_text(json.dumps(file))
    me.start(*shelf("Pedals"), f"--file={files['fuzz']}", "--press=Import...")
    assert "Fuzz Face 2 (AC128).solum" in me.on("Pedals")
    assert "Fuzz Face 2 (AC128)" in me.buttons()


def test_a_pedal_renamed_is_the_same_but_for_its_name(me: Stocked, files: dict[str, Path]) -> None:
    name = 'My "fuzz" é'
    me.start(*shelf("Pedals"), f"--press={FUZZ}", "--press=Rename...", f"--type=Name:{name}",
             "--press=Rename")  # fmt: skip
    assert me.on("Pedals") == ["Mine/klon.solum", "My fuzz é.solum"]
    now = (me.home / "Solum Player" / "Pedals" / "My fuzz é.solum").read_text()
    before = files["fuzz"].read_text()
    assert json.loads(now) == json.loads(before) | {"name": name}
    assert now.split('"type"', 1)[1] == before.split('"type"', 1)[1]  # to the last digit
    said = me.start(*shelf("Pedals"), f"--press={name}", "--press=Add")
    assert said["heard"] == [name]


def test_an_amp_renamed_moved_starred_exported(me: Stocked, tmp_path: Path) -> None:
    tweed = [*shelf("Amps"), "--press=Tweed"]
    me.start(*tweed, "--press=Star Tweed", "--press=Rename...", "--type=Name:Deluxe, hot",
             "--press=Rename")  # fmt: skip
    assert me.on("Amps") == ["Deluxe, hot.nam", "Plexi, bright.nam"]
    make = ["--pick=New group...", "--press=Move to group...", "--type=Name:Fender"]
    me.start(*shelf("Amps"), "--press=Deluxe, hot", *make, "--press=Make it")
    assert me.on("Amps") == ["Fender/Deluxe, hot.nam", "Plexi, bright.nam"]
    out = tmp_path / "Hot v1.2.nam"
    me.start(*shelf("Amps"), "--press=Favourites", "--press=Deluxe, hot",
             f"--file={out.with_suffix('')}", "--press=Export...")  # fmt: skip
    assert out.read_bytes() == (me.home / "Solum Player/Amps/Fender/Deluxe, hot.nam").read_bytes()


def test_the_stars_of_each_shelf_leave_the_others_be(me: Stocked) -> None:
    me.start(*shelf("Pedals"), f"--press=Star {FUZZ}", "--press=Amps", "--press=Star Tweed")
    assert sorted(star["file"] for star in me.stars()) == ["Tweed.nam", "fuzz.solum"]
    amps = me.home / "Solum Player" / "Amps"
    (amps / "Old").mkdir()
    (amps / "Tweed.nam").rename(amps / "Old" / "Mine.nam")  # by hand: known by its contents
    me.start(*shelf("Amps"), "--press=Favourites")
    assert "Star Mine" in me.buttons()
    assert sorted(star["file"] for star in me.stars()) == ["Old/Mine.nam", "fuzz.solum"]


def test_deleting_asks_and_says_presets_keep_theirs(me: Stocked) -> None:
    me.start(*shelf("Cabs"), "--press=V30", "--press=Delete")
    assert "Presets saved with it have their own copy." in me.words()
    assert me.on("Cabs") == ["V30.wav"]


def test_use_from_the_library(me: Stocked, ts: list[Json], files: dict[str, Path]) -> None:
    said = me.start(*shelf("Cabs"), "--press=V30", "--press=Use", blocks=ts)
    assert said["heard"] == [TS, "V30"] and "Close" not in me.buttons()
    said = me.start(*shelf("Pedals"), f"--press={KLON}", "--press=Add",
                    blocks=[*ts, block("amp", files["amp"])])  # fmt: skip
    assert said["heard"] == [TS, KLON, "Plexi, bright"]


def test_add_to_library(me: Stocked, ts: list[Json]) -> None:
    said = me.start("--pick=Add to library", "--press=More", "--press=More", blocks=ts)
    assert "Add to library" in said["menus"][0] and "-In your library" in said["menus"][1]
    assert "Ibanez TS808 Tube Screamer.solum" in me.on("Pedals")
    assert kinds(said) == ["pedal"]


@pytest.mark.parametrize("size", [(1100, 670), (1280, 780), (1920, 1080)])
def test_they_fit_at_any_size(me: Stocked, ts: list[Json], size: tuple[int, int]) -> None:
    sized = "--size={}x{}".format(*size)
    for press in (ADD, shelf("Pedals"), shelf("Cabs")):
        me.start(sized, *press, blocks=ts)
        seen = [p for p in me.parts if p["name"] in {"From a file...", "Add", "Cancel", "Import...",
                                                     "Close", "Use", "Show folder"}]  # fmt: skip
        assert len(seen) >= 3
        for part in seen:
            left, top, right, bottom = part["area"]
            assert 0 <= left < right <= size[0] and 0 <= top < bottom <= size[1], part


# ---- where a new one goes ----


@pytest.fixture
def typed(me: Stocked, files: dict[str, Path]) -> dict[str, Path]:
    """A chorus and an analog delay, as their files would say it, in the library."""
    out = {}
    for name, kind in (("Virga", "modulation"), ("Echoes", "delay")):
        out[name] = me.home / "Solum Player" / "Pedals" / f"{name}.solum"
        file = json.loads(files["ts"].read_text())
        file |= {"name": name, "type": [kind], "circuit": {"id": name, "version": [1, 0]}}
        out[name].write_text(json.dumps(file))
    return out


def test_what_belongs_in_a_loop_goes_after_the_amp(
    me: Stocked, ts: list[Json], files: dict[str, Path], typed: dict[str, Path]
) -> None:
    """Modulation, delay, reverb, then the cab, whichever comes first and however it's added."""
    plexi, cab = block("amp", files["amp"]), block("cab", files["cab"])
    virga, echoes = block("pedal", typed["Virga"]), block("pedal", typed["Echoes"])
    space = {"kind": "reverb"}

    def ways(name: str, *chain: Json) -> list[str]:
        said = [
            me.start(*ADD, f"--press={name}", "--press=Add", blocks=list(chain))["heard"],
            me.start(*shelf("Pedals"), f"--press={name}", "--press=Add", blocks=list(chain))[
                "heard"
            ],
        ]
        if name in typed:
            picked = [f"--file={typed[name]}", *ADD, "--press=From a file...", "--press=Add"]
            said.append(me.start(*picked, blocks=list(chain))["heard"])
        assert all(each == said[0] for each in said)
        out: list[str] = said[0]
        return out

    amp, box = "Plexi, bright", "V30"
    assert ways("Virga", *ts, plexi, cab) == [TS, amp, "Virga", box]
    assert ways("Echoes", *ts, plexi, virga, space, cab) == [
        TS,
        amp,
        "Virga",
        "Echoes",
        "Reverb",
        box,
    ]
    assert ways("Virga", *ts, plexi, echoes, space) == [TS, amp, "Virga", "Echoes", "Reverb"]
    assert ways("Virga", *ts) == [TS, "Virga"]
    assert ways(FUZZ, *ts, plexi, virga, cab) == [TS, FUZZ, amp, "Virga", box]
    assert ways(FUZZ, *ts, virga, space) == [TS, FUZZ, "Virga", "Reverb"]  # no amp
    assert ways(FUZZ, virga, *ts, cab) == ["Virga", TS, FUZZ, box]  # put first by hand


def test_an_amp_goes_in_before_the_loop(
    me: Stocked, ts: list[Json], files: dict[str, Path], typed: dict[str, Path]
) -> None:
    chain = [*ts, block("pedal", typed["Virga"]), {"kind": "delay"}, block("cab", files["cab"])]
    add = [f"--file={files['amp']}", "--press=Amp...", "--press=From a file...", "--press=Add"]
    said = me.start(*add, blocks=chain)
    assert said["heard"] == [TS, "Plexi, bright", "Virga", "Delay", "V30"]


def test_another_tried_moves_to_its_own_place_and_a_replacement_stays(
    me: Stocked, ts: list[Json], files: dict[str, Path], typed: dict[str, Path]
) -> None:
    chain = [*ts, block("amp", files["amp"])]
    both = [*ADD, "--press=Virga", f"--press={FUZZ}"]
    assert me.start(*both, blocks=chain)["heard"] == [TS, FUZZ, "Plexi, bright"]
    swap = ["--press=More", "--pick=Replace...", "--press=Virga", "--press=Replace"]
    assert me.start(*swap, blocks=chain)["heard"] == ["Virga", "Plexi, bright"]
