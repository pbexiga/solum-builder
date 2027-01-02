"""Presets in the player's window: the library's folder, saving, asking first, files that are gone,
the global amp and cab, and files dragged in (D-1030, D-1031)."""

import json
import shutil
from pathlib import Path
from typing import Any

import pytest

from solum.audio.render import RATE
from solum.simulate import Simulator
from tests.player.playing import CAPTURES, cab, pedal_file
from tests.player.test_window import Json, assert_in_place, look_at, names

AMP = CAPTURES / "standard-random.nam"


class Player:
    """One person's computer: what the window remembers stays from one start to the next."""

    def __init__(self, folder: Path) -> None:
        self.folder = folder
        self.home = folder / "home"
        self.presets = self.home / "Solum Player" / "Presets"
        folder.mkdir(exist_ok=True)

    def start(self, *options: str, blocks: list[Json] | None = None, **more: Any) -> Json:
        said = look_at(self.folder, blocks or [], f"--home={self.home}", *options, **more)
        self.parts = said["parts"]
        return said

    def words(self) -> str:
        return " ".join(names(self.parts, "text"))

    def buttons(self) -> list[str]:
        return names(self.parts, "button")

    def files(self) -> list[str]:
        return sorted(str(p.relative_to(self.presets)) for p in self.presets.rglob("*.*"))

    def enabled(self, name: str) -> bool:
        return bool([p for p in self.parts if p["name"] == name][-1]["enabled"])

    def line(self, name: str) -> str:
        return str(next(p["at"] for p in self.parts if p["is"] == "line" and p["name"] == name))


@pytest.fixture
def me(tmp_path: Path) -> Player:
    return Player(tmp_path / "me")


@pytest.fixture
def other(tmp_path: Path) -> Path:
    """Another capture than the preset's: it plays, but isn't the same file."""
    path = tmp_path / "Tweed.nam"
    path.write_text(AMP.read_text() + "\n")
    return path


@pytest.fixture
def files(sim: Simulator, tmp_path: Path) -> dict[str, Path]:
    folder = tmp_path / "files"
    folder.mkdir()
    out = {"pedal": pedal_file(sim, "ts808", folder), "fuzz": pedal_file(sim, "fuzz-face", folder)}
    out["amp"] = Path(shutil.copy(AMP, folder / "Plexi.nam"))
    out["cab"] = folder / "V30.wav"
    out["cab"].write_bytes(cab(RATE))
    return out


def block(kind: str, path: Path) -> Json:
    return {"kind": kind, "file": str(path)}


@pytest.fixture
def chain(files: dict[str, Path]) -> list[Json]:
    return [block(kind, files[kind]) for kind in ("pedal", "amp", "cab")]


def save_as(name: str, group: str = "") -> list[str]:
    into = ["--press=Group", f"--pick={group}"] if group else []
    return ["--save", f"--type=Name:{name}", *into, "--press=Save"]


def kinds(said: Json) -> list[str]:
    return [each["kind"] for each in said["rig"]["blocks"]]


# ---- saving ----


def test_saved_it_is_there_at_the_next_start(me: Player, chain: list[Json]) -> None:
    me.start(blocks=chain)
    assert "New preset" in me.buttons() and me.enabled("Save")
    me.start(*save_as("Lead"), "--press=Lead", blocks=chain)
    assert me.files() == ["Lead.solumpreset"]
    said = me.start()
    assert "Lead" in me.buttons() and not me.enabled("Save")
    assert kinds(said) == ["pedal", "amp", "cab"]
    assert_in_place(me.parts, 1280, 780)


def test_with_nothing_saved_the_chain_is_empty_at_the_usual_volume(me: Player) -> None:
    said = me.start()
    assert said["rig"]["blocks"] == [] and said["rig"]["volume"] == -12
    assert not me.enabled("Save")


def test_the_last_ones_file_gone_the_chain_is_empty(me: Player, chain: list[Json]) -> None:
    me.start(*save_as("Lead"), blocks=chain)
    (me.presets / "Lead.solumpreset").unlink()
    assert me.start()["rig"]["blocks"] == []
    assert "New preset" in me.buttons()


def test_a_change_is_marked_and_put_back_it_isnt(me: Player, chain: list[Json]) -> None:
    me.start(*save_as("Lead"), blocks=chain)
    me.start("--turn=Tone:0.8")
    assert me.enabled("Save")
    me.start("--turn=Tone:0.8", "--turn=Tone:0.5")
    assert not me.enabled("Save")
    me.start("--turn=Tone:0.8", "--save")  # no name asked for
    assert not me.enabled("Save")
    said = me.start()
    assert said["rig"]["blocks"][0]["controls"]["VR2"] == pytest.approx(0.8)


def test_save_as_makes_another_and_says_when_a_name_is_taken(me: Player, chain: list[Json]) -> None:
    me.start(*save_as("Lead"), blocks=chain)
    other = ["--turn=Tone:0.8", "--press=Lead", "--press=Save as...", "--type=Name:Rhythm"]
    me.start(*other, "--press=Save")
    assert me.files() == ["Lead.solumpreset", "Rhythm.solumpreset"]
    again = ["--press=Rhythm", "--press=Save as...", "--type=Name:lead"]
    me.start(*again)
    assert "There's a preset called Lead here already" in me.words()
    assert "Replace" in me.buttons()
    said = me.start(*again, "--press=Replace", "--press=lead")
    assert len(me.files()) == 2
    assert said["rig"]["blocks"][0]["controls"]["VR2"] == pytest.approx(0.8)


def test_without_a_name_it_cant_be_saved(me: Player, chain: list[Json]) -> None:
    me.start("--save", "--type=Name:  ", blocks=chain)
    assert not me.enabled("Save")


def test_a_group_made_while_saving(me: Player, chain: list[Json]) -> None:
    made = ["--press=Group", "--pick=New group...", "--type=Name:Doom", "--press=Make it"]
    me.start("--save", "--type=Name:Wall", *made, "--press=Save", blocks=chain)
    assert me.files() == ["Doom/Wall.solumpreset"]


# ---- asking first ----


@pytest.mark.parametrize(
    "how", [["--press=Lead", "--press=New"], ["--leave"], ["--press=Lead", "--press=Rhythm"]]
)
def test_it_asks_before_a_change_is_lost(me: Player, chain: list[Json], how: list[str]) -> None:
    me.start(*save_as("Rhythm"), blocks=chain[:1])
    shutil.rmtree(me.home / "none", ignore_errors=True)
    (me.home / "look.settings").unlink()
    me.start(*save_as("Lead"), blocks=chain)
    turned = ["--turn=Tone:0.8", *how]

    def gone(said: Json) -> bool:
        return bool(said["left"]) or kinds(said) != ["pedal", "amp", "cab"]

    assert not gone(me.start(*turned))
    assert "isn't saved" in me.words()
    assert not gone(me.start(*turned, "--press=Cancel"))
    kept = (me.presets / "Lead.solumpreset").read_bytes()
    assert gone(me.start(*turned, "--press=Don't save"))
    assert (me.presets / "Lead.solumpreset").read_bytes() == kept
    back = [] if how == ["--leave"] else ["--press=New preset", "--press=Lead"]
    if how[-1] == "--press=Rhythm":
        back = ["--press=Rhythm", "--press=Lead"]
    assert gone(me.start(*back, *turned, "--press=Save"))
    assert (me.presets / "Lead.solumpreset").read_bytes() != kept


def test_it_doesnt_ask_when_nothing_is_lost(me: Player, chain: list[Json]) -> None:
    assert me.start("--leave")["left"]
    me.start(*save_as("Lead"), blocks=chain)
    assert me.start("--leave")["left"]


def test_it_asks_once(me: Player, chain: list[Json]) -> None:
    me.start("--leave", "--leave", "--press=Cancel", blocks=chain)
    assert "isn't saved" not in me.words()


def test_never_saved_it_asks_for_a_name_and_then_goes_on(me: Player, chain: list[Json]) -> None:
    said = me.start("--leave", "--press=Save", "--type=Name:Lead", blocks=chain)
    assert not said["left"]
    said = me.start("--leave", "--press=Save", "--type=Name:Lead", "--press=Save", blocks=chain)
    assert said["left"] and me.files() == ["Lead.solumpreset"]


# ---- another computer, and files that are gone ----


def sent(me: Player, chain: list[Json], folder: Path, *ticks: str) -> Path:
    """Saved, and exported from the Library window."""
    out = folder / "sent" / "Lead.solumpreset"
    out.parent.mkdir()
    me.start(*save_as("Lead"), "--press=Lead", "--press=Library...", "--press=Export...",
             *ticks, f"--file={out}", "--press=Export...", blocks=chain)  # fmt: skip
    return out


def opened(path: Path) -> list[str]:
    return [f"--file={path}", "--press=New preset", "--press=Open file..."]


@pytest.fixture
def away(me: Player, chain: list[Json], files: dict[str, Path], tmp_path: Path) -> Path:
    """Exported as it is at first, without the amp and cab; the files moved."""
    out = sent(me, chain, tmp_path)
    (tmp_path / "files").rename(tmp_path / "moved")
    return out


def test_exported_whole_it_opens_anywhere(me: Player, chain: list[Json], tmp_path: Path) -> None:
    out = sent(me, chain, tmp_path, "--press=Include the amp and cab files")
    shutil.rmtree(tmp_path / "files")
    you = Player(tmp_path / "you")
    said = you.start(*opened(out))
    assert said["heard"] == ["Ibanez TS808 Tube Screamer", "Plexi", "V30"]
    assert "aren't in this preset" not in you.words()
    save = ["--save", "--press=Save"]  # it's theirs once it's saved
    you.start("--press=Lead", "--press=New", *opened(out), *save)
    assert you.files() == ["Lead.solumpreset"]
    assert kinds(you.start()) == ["pedal", "amp", "cab"]


def test_nothing_opens_until_each_file_has_an_answer(away: Path, tmp_path: Path) -> None:
    you, moved = Player(tmp_path / "you"), tmp_path / "moved"
    said = you.start(*opened(away))
    assert said["heard"] == []
    assert "Lead was exported without them." in you.words()
    assert not you.enabled("Open")
    locate = [f"--file={moved / 'Plexi.nam'}", "--press=Find it... Plexi.nam"]
    you.start(*opened(away), *locate)
    assert not you.enabled("Open")
    said = you.start(*opened(away), *locate, "--press=Leave out V30.wav", "--press=Open")
    assert said["heard"] == ["Ibanez TS808 Tube Screamer", "Plexi", "V30"]
    assert you.enabled("Save")  # what was found would be lost


def test_found_beside_the_preset_nothing_is_asked(away: Path, tmp_path: Path) -> None:
    for name in ("Plexi.nam", "V30.wav"):
        shutil.copy(tmp_path / "moved" / name, away.parent / name)
    said = Player(tmp_path / "you").start(*opened(away))
    assert said["heard"] == ["Ibanez TS808 Tube Screamer", "Plexi", "V30"]


def test_another_file_isnt_taken_for_it_unless_asked(
    away: Path, other: Path, tmp_path: Path
) -> None:
    you = Player(tmp_path / "you")
    wrong = [f"--file={other}", "--press=Find it... Plexi.nam", "--press=Leave out V30.wav"]
    you.start(*opened(away), *wrong)
    assert "Tweed.nam isn't the same one." in you.words()
    assert not you.enabled("Open")
    said = you.start(*opened(away), *wrong, "--press=Use it anyway Plexi.nam", "--press=Open")
    assert said["heard"][1] == "Tweed"
    swap = [f"--file={other}", "--press=Replace... Plexi.nam", "--press=Leave out V30.wav"]
    said = you.start(*opened(away), *swap, "--press=Open")
    assert said["heard"][1] == "Tweed"


def test_a_file_that_cant_play_is_refused(away: Path, tmp_path: Path) -> None:
    you, bad = Player(tmp_path / "you"), tmp_path / "bad.nam"
    bad.write_text("not a capture")
    you.start(
        *opened(away), f"--file={bad}", "--press=Replace... Plexi.nam", "--press=Leave out V30.wav"
    )
    assert not you.enabled("Open")


def test_cancelled_the_one_that_was_playing_plays_on(
    away: Path, files: dict[str, Path], tmp_path: Path
) -> None:
    you = Player(tmp_path / "you")
    fuzz = [block("pedal", tmp_path / "moved" / files["fuzz"].name)]
    you.start(*save_as("Mine"), blocks=fuzz)
    ask = [f"--file={away}", "--press=Mine", "--press=Open file..."]
    you.start(*ask)
    assert "Your current preset plays on until you choose." in you.words()
    said = you.start(*ask, "--press=Cancel")
    assert kinds(said) == ["pedal"] and "Mine" in you.buttons()


def test_keep_the_amp_and_cab_i_have(away: Path, other: Path, tmp_path: Path) -> None:
    you, moved = Player(tmp_path / "you"), tmp_path / "moved"
    mine = [
        {**block("amp", other), "controls": {"output": -5}},
        block("cab", moved / "V30.wav"),
    ]
    you.start(*save_as("Mine"), blocks=mine)
    keep = [f"--file={away}", "--press=Mine", "--press=Open file...",
            "--press=Keep the amp and cab I have now", "--press=Open"]  # fmt: skip
    said = you.start(*keep)
    assert said["heard"] == ["Ibanez TS808 Tube Screamer", "Tweed", "V30"]
    assert said["rig"]["blocks"][1]["controls"]["output"] == pytest.approx(-5)


def test_one_that_isnt_a_preset_says_so(me: Player, tmp_path: Path) -> None:
    bad = tmp_path / "bad.solumpreset"
    bad.write_bytes(b"nothing of the kind")
    me.start(*opened(bad))
    assert "It can't be opened" in json.dumps(me.parts) or "OK" in me.buttons()
    assert "New preset" in me.buttons()


# ---- the library ----


@pytest.fixture
def stocked(me: Player, chain: list[Json]) -> Player:
    """Three presets: Lead in Rock, Rhythm in none, Wall in Doom, which is open."""
    for folder in ("Rock", "Doom"):
        (me.presets / folder).mkdir(parents=True)
    for name, group in (("Lead", "Rock"), ("Rhythm", ""), ("Wall", "Doom")):
        (me.home / "look.settings").unlink(missing_ok=True)
        me.start(*save_as(name, group), blocks=chain[:1])
    return me


LIBRARY = ["--press=Wall", "--press=Library..."]


def test_the_list_finds_and_opens(stocked: Player) -> None:
    stocked.start("--press=Wall")
    assert {"Lead", "Rhythm", "Wall"} <= set(stocked.buttons())
    stocked.start("--press=Wall", "--type=Find a preset:rock")
    assert "Lead" in stocked.buttons() and "Rhythm" not in stocked.buttons()
    stocked.start("--press=Wall", "--press=Lead")
    assert "Lead" in stocked.buttons() and "Wall" not in stocked.buttons()


def test_a_star_stays_through_a_rename_and_a_move(stocked: Player) -> None:
    def starred() -> list[str]:
        stocked.start("--press=" + open_, "--press=Library...", "--press=Favourites")
        return [n[5:] for n in stocked.buttons() if n.startswith("Star ")]

    open_ = "Wall"
    stocked.start("--press=Wall", "--press=Star Wall")
    assert starred() == ["Wall"]
    stocked.start(*LIBRARY, "--press=Rename...", "--type=Name:Big wall", "--press=Rename")
    open_ = "Big wall"
    assert starred() == ["Big wall"]
    stocked.start(
        "--press=Big wall", "--press=Library...", "--pick=Rock", "--press=Move to group..."
    )
    assert "Rock/Big wall.solumpreset" in stocked.files()
    assert starred() == ["Big wall"]
    stocked.presets.joinpath("Rock/Big wall.solumpreset").rename(
        stocked.presets / "Big wall.solumpreset"
    )
    open_ = "New preset"  # moved by hand while closed: not known to be the last one
    assert starred() == ["Big wall"]


def test_a_name_that_is_taken_is_refused(stocked: Player, chain: list[Json]) -> None:
    (stocked.home / "look.settings").unlink()
    stocked.start(*save_as("Mist", "Doom"), blocks=chain[:1])
    renamed = ["--press=Mist", "--press=Library...", "--press=Rename..."]
    stocked.start(*renamed, "--type=Name:wall", "--press=Rename")
    assert "Cancel" in stocked.buttons()  # still asking
    assert "Doom/Mist.solumpreset" in stocked.files() and len(stocked.files()) == 4
    stocked.start(*renamed, "--type=Name:../../out", "--press=Rename")
    assert len(stocked.files()) == 4  # and no name leads out of the folder


def test_deleted_it_plays_on_and_was_never_saved(stocked: Player) -> None:
    ask = [*LIBRARY, "--press=Delete"]
    stocked.start(*ask)
    assert "It goes to the trash." in stocked.words()
    stocked.start(*ask, "--press=Cancel")
    assert len(stocked.files()) == 3
    said = stocked.start("--delete=" + str(stocked.presets / "Doom/Wall.solumpreset"))
    assert kinds(said) == ["pedal"] and stocked.enabled("Save")
    assert "Wall" in stocked.buttons()  # its name is still offered


def test_the_folder_gone_is_said_and_saving_makes_it_again(stocked: Player) -> None:
    gone = "--delete=" + str(stocked.home / "Solum Player")
    shutil.copytree(stocked.home, stocked.folder / "kept")
    said = stocked.start(gone, "--press=Wall")
    assert kinds(said) == ["pedal"]
    assert "folder isn't there" in stocked.words()
    shutil.copytree(stocked.folder / "kept", stocked.home, dirs_exist_ok=True)
    stocked.start(gone, "--save", "--press=Save")
    assert stocked.files() == ["Doom/Wall.solumpreset"]  # where it was


def test_groups(stocked: Player) -> None:
    make = ["--press=+ New group...", "--type=Name:Blues", "--press=Make it"]
    stocked.start(*LIBRARY, *make)
    assert (stocked.presets / "Blues").is_dir()
    stocked.start(*LIBRARY, "--press=Doom", "--pick=Rename group...", "--press=The group's menu",
                  "--type=Name:Sludge", "--press=Rename")  # fmt: skip
    assert "Sludge/Wall.solumpreset" in stocked.files()
    stocked.start()
    assert "Wall" in stocked.buttons()  # still the last one


def test_deleting_a_group_never_takes_other_files(stocked: Player) -> None:
    (stocked.presets / "Doom" / "notes.txt").write_text("mine")
    stocked.start(*LIBRARY, "--press=Doom", "--pick=Delete group", "--press=The group's menu",
                  "--press=Delete")  # fmt: skip
    assert "There are other files in its folder, so it stays." in stocked.words()
    assert {"Wall.solumpreset", "Doom/notes.txt"} <= set(stocked.files())
    stocked.start()
    assert "Wall" in stocked.buttons()


def test_import_copies_it_in(stocked: Player, tmp_path: Path) -> None:
    out = tmp_path / "From a friend.solumpreset"
    shutil.copy(stocked.presets / "Rhythm.solumpreset", out)
    stocked.start(*LIBRARY, f"--file={out}", "--press=Import...")
    assert len(stocked.files()) == 4 and out.exists()


def test_the_right_click(stocked: Player) -> None:
    said = stocked.start("--press=Wall", "--menu=Lead")
    assert said["menus"] == ["Rename...|Delete|Show in folder"]


# ---- the global amp and cab ----


def from_file(amp: Path) -> list[str]:
    return [f"--file={amp}", "--press=Amp...", "--press=From a file...", "--press=Add"]


def test_the_global_pair_is_kept_and_no_preset_is_changed(
    me: Player, chain: list[Json], other: Path
) -> None:
    me.start(*save_as("Lead"), blocks=chain)
    said = me.start("--press=Global")
    assert said["heard"] == ["Ibanez TS808 Tube Screamer"]
    assert not me.enabled("Save")
    said = me.start(*from_file(other), "--turn=Output:-4")  # still on Global
    assert said["heard"] == ["Ibanez TS808 Tube Screamer", "global Tweed"]
    assert not me.enabled("Save")
    said = me.start()
    assert said["heard"] == ["Ibanez TS808 Tube Screamer", "global Tweed"]
    assert next(p["at"] for p in me.parts if p["name"] == "Output") == pytest.approx(-4)
    said = me.start("--press=Preset")
    assert said["heard"] == ["Ibanez TS808 Tube Screamer", "Plexi", "V30"]
    assert not me.enabled("Save")


def test_on_global_a_preset_without_an_amp_is_asked_about_once(
    me: Player, chain: list[Json], other: Path
) -> None:
    """When it's switched on; the next ones say so in the card. A cab is never asked for when the
    pair has none: the capture may have one in it."""
    me.start("--press=Global", *from_file(other), blocks=chain)
    me.start("--press=Preset", *save_as("Lead"), blocks=chain[:1])
    said = me.start("--press=Global")
    assert "Your global amp plays in the place of the preset's own" in me.words()
    assert {"Add it", "Not now"} <= set(me.buttons())
    assert said["heard"] == ["Ibanez TS808 Tube Screamer"] and not me.enabled("Save")
    said = me.start("--press=Preset", "--press=Global", "--press=Add it")
    assert said["heard"] == ["Ibanez TS808 Tube Screamer", "global Tweed"]
    assert me.enabled("Save") and kinds(said) == ["pedal", "amp"]
    me.start()
    assert "Add it" not in me.buttons() and "Add" in me.buttons()  # the card's
    said = me.start("--press=Add the global amp")
    assert said["heard"] == ["Ibanez TS808 Tube Screamer", "global Tweed"]
    out = ["--pick=Remove", "--menu=Tweed"]
    said = me.start("--press=Add the global amp", *out)
    assert said["heard"] == ["Ibanez TS808 Tube Screamer"] and kinds(said) == ["pedal"]
    said = me.start("--press=Add the global amp")  # it's still the global one
    assert said["heard"] == ["Ibanez TS808 Tube Screamer", "global Tweed"]


def test_the_global_ones_are_named_and_cleared_in_advanced(
    me: Player, chain: list[Json], other: Path
) -> None:
    me.start("--press=Global", *from_file(other), blocks=chain)
    me.start("--press=Preset", "--press=Advanced", blocks=chain)  # on Preset too
    assert {"Amp: Tweed", "Cab: None"} <= set(names(me.parts, "text"))
    clear = ["--press=Advanced", "--press=Clear the global amp"]
    said = me.start("--press=Preset", *clear, blocks=chain)
    assert "Amp: None" in names(me.parts, "text")
    assert said["heard"] == ["Ibanez TS808 Tube Screamer", "Plexi", "V30"]
    said = me.start("--press=Global", blocks=chain)  # for good: and the preset's own is silent
    assert said["heard"] == ["Ibanez TS808 Tube Screamer"]
    # what's added to the empty card is the global one again
    said = me.start(*from_file(other), blocks=chain)
    assert said["heard"] == ["Ibanez TS808 Tube Screamer", "global Tweed"]


def test_a_pedal_thats_too_new_says_where_to_get_the_latest(
    stocked: Player, files: dict[str, Path], tmp_path: Path
) -> None:
    newer = tmp_path / "newer.solum"
    newer.write_text(json.dumps(json.loads(files["pedal"].read_text()) | {"engine": "99.0"}))
    stocked.start(f"--file={newer}", *LIBRARY, "--press=Pedals", "--press=Import...")
    assert "made with a newer version. Update Solum Player" in stocked.words()
    assert "Get the latest version" in stocked.buttons()
    pick = ["--press=Add a block", "--press=Pedal: A .solum file from Solum Builder"]
    stocked.start(f"--file={newer}", *pick, "--press=From a file...")
    assert "Get the latest version" in stocked.buttons() and not stocked.enabled("Add")


def test_use_in_this_preset_offered_when_saving(me: Player, other: Path, chain: list[Json]) -> None:
    me.start("--press=Global", *from_file(other), blocks=chain[:1])
    place = "--press=Add the global amp"
    note = "You're hearing your global amp and cab. They aren't in this preset."
    me.start(place, "--save", blocks=chain[:1])
    assert note in me.words()
    said = me.start(place, "--save", "--pick=This amp", "--press=Use in this preset",
                    blocks=chain[:1])  # fmt: skip
    assert said["menus"] == ["This amp|-This cab|-Both"]
    assert kinds(said) == ["pedal", "amp"]
    me.start("--save", blocks=chain)  # it has its own
    assert note not in me.words()


# ---- the rest ----


def test_mute_isnt_kept(me: Player, chain: list[Json]) -> None:
    me.start(*save_as("Lead"), blocks=chain)
    me.start("--press=Mute")
    assert "Muted" in me.buttons() and not me.enabled("Save")
    me.start()
    assert "Mute" in me.buttons()


def test_seamless_is_remembered(me: Player) -> None:
    def ticked() -> bool:
        me.start("--press=Advanced")
        return any(p["name"] == "Seamless preset changes" and p.get("lit") for p in me.parts)

    assert not ticked()
    me.start("--press=Advanced", "--press=Seamless preset changes")
    assert ticked()


def test_a_pedal_saved_out_of_a_preset_is_the_same_file(
    stocked: Player, files: dict[str, Path], tmp_path: Path
) -> None:
    out = tmp_path / "out.solum"
    stocked.start(f"--file={out}", "--pick=Export pedal...", "--press=More")
    assert out.read_bytes() == files["pedal"].read_bytes()
    # typed without its ending, as the other exports are
    stocked.start(f"--file={tmp_path / 'plain'}", "--pick=Export pedal...", "--press=More")
    assert (tmp_path / "plain.solum").read_bytes() == files["pedal"].read_bytes()


@pytest.mark.parametrize("size", [(1100, 670), (1920, 1080)])
def test_the_windows_fit_at_any_size(stocked: Player, size: tuple[int, int]) -> None:
    sized = "--size={}x{}".format(*size)
    for press in (["--press=Wall"], LIBRARY, ["--press=Wall", "--press=Save as..."]):
        stocked.start(sized, *press)
        for part in stocked.parts:
            left, top, right, bottom = part["area"]
            if part["name"] in {"Library...", "Close", "Open", "Save", "Show folder", "Import..."}:
                assert 0 <= left < right <= size[0] and 0 <= top < bottom <= size[1], part
