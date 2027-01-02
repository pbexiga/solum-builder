"""Presets: the file, opened where its files are gone, and one giving way to another while it plays
(D-1028 to D-1030)."""

import hashlib
import json
import os
import re
import struct
import subprocess
import zlib
from pathlib import Path
from typing import Any

import numpy as np
import pytest

from solum.audio.render import RATE
from solum.audio.wav import Audio, read_wav, write_wav
from solum.realtime.native import Samples
from solum.simulate import Simulator
from tests.player.playing import RENDER, assert_same, cab, clip, played, refused, run
from tests.player.test_chain import CAPTURE, amp, held, pedal, rig, speaker

MARK = b"solumpreset\0"
FADE = RATE // 100
Json = dict[str, Any]


def packed(preset: Json, *inside: bytes, version: int = 1, size: int | None = None) -> bytes:
    """A preset's file by solumpreset-file.md, written here and not by the player."""
    words = json.dumps(preset).encode()
    length = len(words) if size is None else size
    rest = zlib.compress(struct.pack("<I", length) + words + b"".join(inside))
    return MARK + struct.pack("<I", version) + hashlib.sha256(rest).digest() + rest


def unpacked(path: Path) -> tuple[Json, list[bytes]]:
    data = path.read_bytes()
    assert data[:12] == MARK
    assert struct.unpack("<I", data[12:16]) == (1,)
    assert hashlib.sha256(data[48:]).digest() == data[16:48]
    rest = zlib.decompress(data[48:])
    size = struct.unpack("<I", rest[:4])[0]
    preset, rest = json.loads(rest[4 : 4 + size]), rest[4 + size :]
    files = []
    for file in preset["files"]:
        if file["inside"]:
            files.append(rest[: file["size"]])
            rest = rest[file["size"] :]
            assert hashlib.sha256(files[-1]).hexdigest() == file["sha256"]
    assert rest == b""
    return preset, files


def save(folder: Path, name: str, *blocks: Json, **more: Any) -> Path:
    """A preset of these blocks, saved by the player. Its files are left where they are."""
    path = folder / f"{name}.solumpreset"
    played(folder, clip()[:64], rig(folder, *blocks, **more), f"--save={path}")
    return path


def without_files(path: Path, to: Path, *kinds: str) -> Path:
    """As it's exported: the files of these kinds aren't in it."""
    preset, files = unpacked(path)
    out = {b["file"] for b in preset["blocks"] if "file" in b and b["kind"] in kinds}
    stay = []
    for k, (file, data) in enumerate(zip(preset["files"], files, strict=True)):
        file["inside"] = k not in out
        stay += [data] if k not in out else []
    to.write_bytes(packed(preset, *stay))
    return to


def said(folder: Path, preset: Path) -> tuple[str, Samples]:
    """What the player says on opening it, and what's heard."""
    source, out = folder / "in.wav", folder / "out.wav"
    source.write_bytes(write_wav(Audio(RATE, clip())))
    done = run(str(source), str(out), f"--rig={preset}")
    assert done.returncode == 0, done.stderr
    lost = [line for line in done.stdout.splitlines() if line.startswith("lost: ")]
    return "\n".join(lost), read_wav(out.read_bytes()).samples


# ---- the file ----


@pytest.fixture
def rig_blocks(sim: Simulator, tmp_path: Path) -> list[Json]:
    """A pedal twice, once turned and bypassed, an amp, a cab and an EQ."""
    ts = pedal(sim, "ts808", tmp_path)
    return [ts, ts | {"on": False, "controls": {"VR1": 0.25}, "quality": "cpu saver"},
            amp(input=-3, output=-6), speaker(tmp_path, level=-2),
            {"kind": "eq", "controls": {"mid db": -4}}]  # fmt: skip


def test_it_holds_everything_and_opens_with_the_first_files_gone(
    rig_blocks: list[Json], tmp_path: Path
) -> None:
    before = played(tmp_path, clip(), rig(tmp_path, *rig_blocks, volume=-3))
    path = save(tmp_path, "Mine", *rig_blocks, volume=-3)
    preset, files = unpacked(path)
    assert [f["name"] for f in preset["files"]] == ["ts808.solum", CAPTURE.name, "cab.wav"]
    assert files == [Path(rig_blocks[k]["file"]).read_bytes() for k in (0, 2, 3)]
    for k in (0, 3):
        Path(rig_blocks[k]["file"]).unlink()
    elsewhere = tmp_path / "other computer"
    elsewhere.mkdir()
    moved = path.rename(elsewhere / "sent.solumpreset")
    assert np.array_equal(played(tmp_path, clip(), f"--rig={moved}"), before)
    again = tmp_path / "again.solumpreset"
    played(tmp_path, clip()[:64], f"--rig={moved}", f"--save={again}")
    ours, theirs = unpacked(again), unpacked(moved)
    assert ours == theirs


def test_no_user_name_in_it(sim: Simulator, tmp_path: Path) -> None:
    """A file under the home folder is written from there; one elsewhere with the name in its path
    has no place at all, but still its name and contents."""
    home = tmp_path / "home" / "ermintrude"
    inside, outside = home / "Amps" / "a.nam", tmp_path / "disk" / "Ermintrude" / "b.wav"
    for file, data in ((inside, CAPTURE.read_bytes()), (outside, cab(RATE))):
        file.parent.mkdir(parents=True)
        file.write_bytes(data)
    path = tmp_path / "x.solumpreset"
    source = tmp_path / "in.wav"
    source.write_bytes(write_wav(Audio(RATE, clip()[:64])))
    chain = rig(
        tmp_path, {"kind": "amp", "file": str(inside)}, {"kind": "cab", "file": str(outside)}
    )
    done = subprocess.run(
        [RENDER, source, tmp_path / "out.wav", chain, f"--save={path}"], timeout=60,
        env=os.environ | {"HOME": str(home), "USER": "ermintrude"}, capture_output=True, text=True,
    )  # fmt: skip
    assert done.returncode == 0, done.stderr
    preset, _ = unpacked(path)
    assert "ermintrude" not in json.dumps(preset).lower()
    assert [f["place"] for f in preset["files"]] == ["~/Amps/a.nam", ""]
    assert [f["name"] for f in preset["files"]] == ["a.nam", "b.wav"]


def test_saving_over_one_swaps_it_whole(rig_blocks: list[Json], tmp_path: Path) -> None:
    path = save(tmp_path, "Mine", *rig_blocks)
    save(tmp_path, "Mine", rig_blocks[0])
    assert len(unpacked(path)[0]["blocks"]) == 1
    assert [p.name for p in tmp_path.glob("*solumpreset*")] == ["Mine.solumpreset"]


def good() -> tuple[Json, bytes]:
    data = CAPTURE.read_bytes()
    file = {"name": "a.nam", "sha256": hashlib.sha256(data).hexdigest(), "size": len(data),
            "place": "", "inside": True}  # fmt: skip
    return {"name": "x", "blocks": [{"kind": "amp", "file": 0}], "files": [file]}, data


def refusals() -> dict[str, tuple[bytes, str]]:
    preset, data = good()
    whole = packed(preset, data)
    lies = json.loads(json.dumps(preset))
    lies["files"][0]["size"] = 1 << 40
    wrong = json.loads(json.dumps(preset))
    wrong["files"][0]["sha256"] = "0" * 64
    minus = json.loads(json.dumps(preset))
    minus["files"][0]["size"] = -1
    many = {"name": "x", "files": [], "blocks": [{"kind": "eq"}] * 17}
    return {
        "nothing in it": (b"", "damaged"),
        "something else": (b"PK\3\4" + bytes(100), "damaged"),
        "a byte changed": (whole[:200] + bytes([whole[200] ^ 1]) + whole[201:], "damaged"),
        "cut short": (whole[:-100], "damaged"),
        "a newer one": (packed(preset, data, version=2), "made with a newer version"),
        "a kind of block it doesn't know": (
            packed({"name": "x", "files": [], "blocks": [{"kind": "eq"}, {"kind": "chorus"}]}),
            "made with a newer version",
        ),
        "files missing at its end": (packed(preset), "damaged"),
        "a size that can't be": (packed(lies, data), "damaged"),
        "a size under nothing": (packed(minus, data), "damaged"),
        "a file that isn't the one it says": (packed(wrong, data), "damaged"),
        "words longer than it is": (packed(preset, size=1 << 31), "damaged"),
        "no words": (packed([]), "damaged"),  # type: ignore[arg-type]
        "too many blocks": (packed(many), "more than 16 blocks"),
    }


@pytest.mark.parametrize("what", refusals())
def test_one_that_is_damaged_is_refused_and_says_so(what: str, tmp_path: Path) -> None:
    data, words = refusals()[what]
    path = tmp_path / "bad.solumpreset"
    path.write_bytes(data)
    assert words in refused(tmp_path, f"--rig={path}")
    # and while one plays, that one plays on
    events = [{"at": 0, "do": "open", "to": path.name}]
    assert words in refused(tmp_path, rig(tmp_path, amp(), events=events))


def test_one_that_unpacks_without_end_is_stopped(tmp_path: Path) -> None:
    """A gigabyte of nothing in a megabyte: refused by what it says, before it's unpacked."""
    preset, _ = good()
    preset["files"][0]["size"] = 1 << 30
    path = tmp_path / "bomb.solumpreset"
    path.write_bytes(packed(preset, bytes(1 << 26)))
    assert "damaged" in refused(tmp_path, f"--rig={path}")


def test_odd_settings_are_held_to_what_can_be(tmp_path: Path) -> None:
    """By hand: a volume that would hurt, a guitar that isn't, a kind that isn't."""
    preset, data = good()
    preset |= {"volume": 400, "guitar": {"pickup": "none such", "volume": 90}, "quality": "best"}
    preset["blocks"].append({"kind": "amp", "file": 7})
    path, again = tmp_path / "odd.solumpreset", tmp_path / "again.solumpreset"
    path.write_bytes(packed(preset, data))
    played(tmp_path, clip()[:64], f"--rig={path}", f"--save={again}")
    state = unpacked(again)[0]
    assert (state["volume"], state["guitar"]["volume"], state["guitar"]["pickup"]) == (12, 1, "")
    assert len(state["blocks"]) == 1


# ---- files that aren't in it ----


@pytest.fixture
def sent(sim: Simulator, tmp_path: Path) -> tuple[Path, Samples, Path]:
    """One exported without its amp and cab, on a computer that has neither: it, how it sounded
    where it was made, and where its cab is now."""
    cab_block = speaker(tmp_path)
    blocks = [pedal(sim, "ts808", tmp_path), amp(input=-3), cab_block]
    before = played(tmp_path, clip(), rig(tmp_path, *blocks))
    capture = tmp_path / "gone.nam"
    capture.write_bytes(CAPTURE.read_bytes())
    path = save(tmp_path, "Mine", blocks[0], blocks[1] | {"file": str(capture)}, cab_block)
    elsewhere = tmp_path / "other"
    elsewhere.mkdir()
    out = without_files(path, elsewhere / "Mine.solumpreset", "amp", "cab")
    capture.unlink()
    return out, before, Path(cab_block["file"]).rename(tmp_path / "moved.wav")


def test_found_where_they_were(sent: tuple[Path, Samples, Path], tmp_path: Path) -> None:
    path, _, there = sent
    there.rename(tmp_path / "cab.wav")
    (tmp_path / "gone.nam").write_bytes(CAPTURE.read_bytes())
    lost, ours = said(tmp_path, path)
    assert lost == ""
    assert_same(ours, before_at_twelve(path, tmp_path))


def before_at_twelve(path: Path, folder: Path) -> Samples:
    """The same chain by its files, at the interface's usual level, which `said` leaves."""
    return said(folder, save(folder, "whole", *[
        {"kind": "pedal", "file": str(folder / "ts808.solum")}, amp(input=-3), speaker(folder),
    ]))[1]  # fmt: skip


@pytest.mark.parametrize("where", ["", "library/Amps/Mine and others"])
def test_found_beside_it_or_in_the_library_under_another_name(
    sent: tuple[Path, Samples, Path], where: str, tmp_path: Path
) -> None:
    path, _, there = sent
    amps = path.parent / where
    amps.mkdir(parents=True, exist_ok=True)
    (amps / "renamed.NAM").write_bytes(CAPTURE.read_bytes())
    there.rename(path.parent / "also renamed.wav")
    lost, ours = said(tmp_path, path)
    assert lost == ""
    assert_same(ours, before_at_twelve(path, tmp_path))


def test_a_changed_one_isnt_taken_for_it(sent: tuple[Path, Samples, Path], tmp_path: Path) -> None:
    """One of the same name with something else in it is only spoken of; the rest plays."""
    path, _, _ = sent
    (tmp_path / "gone.nam").write_bytes(CAPTURE.read_bytes() + b" ")
    lost, ours = said(tmp_path, path)
    assert lost == "lost: amp gone.nam (another has its name)\nlost: cab cab.wav"
    alone = save(tmp_path, "alone", {"kind": "pedal", "file": str(tmp_path / "ts808.solum")})
    assert np.array_equal(ours, said(tmp_path, alone)[1])


def test_saved_again_what_is_missing_is_still_known(
    sent: tuple[Path, Samples, Path], tmp_path: Path
) -> None:
    """Its name, contents and knobs stay, so it's found the day its file is back."""
    path, _, _ = sent
    again = path.parent / "again.solumpreset"
    played(tmp_path, clip()[:64], f"--rig={path}", f"--save={again}")
    ours, theirs = unpacked(again)[0], unpacked(path)[0]
    assert ours["files"] == theirs["files"]
    assert ours["blocks"] == theirs["blocks"]
    (path.parent / "x.nam").write_bytes(CAPTURE.read_bytes())
    assert said(tmp_path, again)[0] == "lost: cab cab.wav"


def test_one_left_out_isnt_asked_for_again(
    sent: tuple[Path, Samples, Path], tmp_path: Path
) -> None:
    path, _, _ = sent
    preset, files = unpacked(path)
    for file in preset["files"][1:]:
        file["left out"] = True
    path.write_bytes(packed(preset, *files))
    assert said(tmp_path, path)[0] == ""


def test_a_name_cant_lead_out_of_the_folder(tmp_path: Path) -> None:
    preset, data = good()
    preset["files"][0] |= {"name": "../../etc/x.nam", "inside": True}
    path, again = tmp_path / "a.solumpreset", tmp_path / "b.solumpreset"
    path.write_bytes(packed(preset, data))
    played(tmp_path, clip()[:64], f"--rig={path}", f"--save={again}")
    assert unpacked(again)[0]["files"][0]["name"] == "x.nam"


# ---- one giving way to another ----


def steps(y: Samples) -> float:
    return float(np.abs(np.diff(y[RATE // 4 :])).max())


@pytest.fixture
def two(sim: Simulator, tmp_path: Path) -> list[Json]:
    save(tmp_path, "next", pedal(sim, "klon-centaur", tmp_path), amp(output=-12), volume=-4)
    return [pedal(sim, "ts808", tmp_path), {"kind": "eq", "controls": {"mid db": -6}}]


@pytest.mark.parametrize("buffer", [64, 37, 480, 1000])
def test_a_dip(two: list[Json], buffer: int, tmp_path: Path) -> None:
    """10 ms down and 10 ms up: the old one as it was until then, the new one as it is after."""
    x, option = held(), f"--buffer={buffer}"
    at = int(np.ceil(RATE / 2 / buffer)) * buffer
    before = played(tmp_path, x, rig(tmp_path, *two), option)
    ours = played(tmp_path, x, rig(tmp_path, *two, events=[
        {"at": 0.5, "do": "open", "to": "next.solumpreset"}]), option)  # fmt: skip
    ended = played(tmp_path, x, f"--rig={tmp_path / 'next.solumpreset'}", option)
    assert np.array_equal(ours[:at], before[:at])
    down = 1 - np.arange(1, FADE + 1) / FADE
    assert np.abs(ours[at : at + FADE] - down * before[at : at + FADE]).max() < 1e-6
    assert np.abs(ours[-RATE // 5 :] - ended[-RATE // 5 :]).max() < 0.02 * np.abs(ended).max()
    assert steps(ours) < 1.15 * max(steps(before), steps(ended))
    up = ours[at + 2 * FADE : at + 4 * FADE]
    assert np.sqrt(np.mean(up**2)) > 0.5 * np.sqrt(np.mean(ended[-RATE // 5 :] ** 2))


@pytest.mark.parametrize("buffer", [64, 37, 1000])
def test_seamless(two: list[Json], buffer: int, tmp_path: Path) -> None:
    """The old one alone for 40 ms, then across in 10: never a gap."""
    x, option = held(), f"--buffer={buffer}"
    at = int(np.ceil(RATE / 2 / buffer)) * buffer
    before = played(tmp_path, x, rig(tmp_path, *two), option)
    ours = played(tmp_path, x, rig(tmp_path, *two, events=[
        {"at": 0.5, "do": "open", "to": "next.solumpreset",
         "seamless": True}]), option)  # fmt: skip
    ended = played(tmp_path, x, f"--rig={tmp_path / 'next.solumpreset'}", option)
    until = at + 4 * FADE
    assert np.array_equal(ours[:until], before[:until])
    assert np.abs(ours[-RATE // 5 :] - ended[-RATE // 5 :]).max() < 0.02 * np.abs(ended).max()
    assert steps(ours) < 1.15 * max(steps(before), steps(ended))

    def quietest(y: Samples) -> float:
        cycles = y[at - RATE // 10 : at + RATE // 5].reshape(-1, RATE // 50)
        return float(np.sqrt((cycles**2).mean(axis=1)).min())

    assert quietest(ours) > 0.7 * min(quietest(before), quietest(ended))


@pytest.mark.parametrize("seamless", [False, True])
def test_quickly_one_after_another(
    sim: Simulator, two: list[Json], seamless: bool, tmp_path: Path
) -> None:
    """Asked for every 5 ms, and the volume turned: no jump, and the last is what plays."""
    x = held()
    save(tmp_path, "first", *two)
    events = [
        {"at": 0.5 + 0.005 * k, "do": "open", "seamless": seamless,
         "to": f"{'first' if k % 2 else 'next'}.solumpreset"} for k in range(7)
    ]  # fmt: skip
    events.append({"at": 0.536, "do": "volume", "to": -10})
    ours = played(tmp_path, x, rig(tmp_path, *two, events=events))
    before = played(tmp_path, x, rig(tmp_path, *two))
    ended = played(tmp_path, x, f"--rig={tmp_path / 'next.solumpreset'}") * 10 ** (-6 / 20)
    assert np.abs(ours[-RATE // 5 :] - ended[-RATE // 5 :]).max() < 0.02 * np.abs(ended).max()
    assert steps(ours) < 1.2 * max(steps(before), steps(ended) * 2)


def test_changed_while_it_is_still_coming(sim: Simulator, two: list[Json], tmp_path: Path) -> None:
    """A block added 3 ms into the change is there in the end."""
    events = [{"at": 0.5, "do": "open", "to": "next.solumpreset", "seamless": True},
              {"at": 0.503, "do": "add pedal", "file": two[0]["file"], "to": 0}]  # fmt: skip
    ours = played(tmp_path, held(), rig(tmp_path, *two, events=events))
    ended = played(tmp_path, held(), rig(tmp_path, two[0], pedal(sim, "klon-centaur", tmp_path),
                                         amp(output=-12), volume=-4))  # fmt: skip
    assert np.abs(ours[RATE:] - ended[RATE:]).max() < 0.02 * np.abs(ended).max()


def test_new_is_empty_at_the_usual_volume(two: list[Json], tmp_path: Path) -> None:
    path = tmp_path / "new.solumpreset"
    guitar = {"pickup": "PAF humbucker", "volume": 0.4}
    played(tmp_path, held(), rig(tmp_path, *two, events=[{"at": 0.5, "do": "new"}],
                                 guitar=guitar, quality="cpu saver"), f"--save={path}")  # fmt: skip
    state = unpacked(path)[0]
    assert (state["blocks"], state["volume"], state["quality"]) == ([], -12, "cpu saver")
    assert state["guitar"] == {"pickup": "PAF humbucker", "pot": "500k", "volume": 1}


def test_mute(tmp_path: Path) -> None:
    """Down in 10 ms, and back; it isn't in the preset."""
    path = tmp_path / "x.solumpreset"
    events = [{"at": 0.5, "do": "mute", "to": True}, {"at": 1, "do": "mute", "to": False}]
    ours = played(tmp_path, held(), rig(tmp_path, amp(), events=events), f"--save={path}")
    before = played(tmp_path, held(), rig(tmp_path, amp()))
    assert np.abs(ours[RATE // 2 + 2 * FADE : RATE]).max() == 0
    assert np.array_equal(ours[RATE + 2 * FADE :], before[RATE + 2 * FADE :])
    assert not re.search("mute", json.dumps(unpacked(path)[0]))


# ---- the global amp and cab ----

EQ_LOW: Json = {"kind": "eq", "controls": {"low db": 6}}
EQ_HIGH: Json = {"kind": "eq", "controls": {"high db": 6}}


@pytest.fixture
def globals_(tmp_path: Path) -> dict[str, Json]:
    """The pair, saved as the player keeps it: other settings than any preset's here."""
    pair = {"amp": amp(input=-9, output=-3), "cab": speaker(tmp_path, level=-7)}
    save(tmp_path, "pair", *pair.values())
    save(tmp_path, "amp alone", pair["amp"])
    return pair


def on(pair: str = "pair") -> list[Json]:
    return [{"at": 0, "do": "pair", "to": f"{pair}.solumpreset"},
            {"at": 0, "do": "global", "to": True}]  # fmt: skip


def rows(folder: Path) -> dict[str, tuple[list[Json], list[Json | str]]]:
    """Each row of the table: the preset's blocks, and what's heard on Global."""
    mine, speaks = amp(input=2), speaker(folder, level=1)
    return {
        "amp and cab": ([mine, EQ_LOW, speaks, EQ_HIGH], ["amp", EQ_LOW, "cab", EQ_HIGH]),
        "cab first": ([speaks, EQ_LOW, mine], ["cab", EQ_LOW, "amp"]),
        "amp only": ([EQ_LOW, mine, EQ_HIGH], [EQ_LOW, "amp", EQ_HIGH]),
        "cab only": ([EQ_LOW, speaks, EQ_HIGH], [EQ_LOW, "cab", EQ_HIGH]),
        "neither": ([EQ_LOW, EQ_HIGH], [EQ_LOW, EQ_HIGH]),
        "nothing": ([], []),
    }


ROWS = ["amp and cab", "cab first", "amp only", "cab only", "neither", "nothing"]


@pytest.mark.parametrize("pair", ["pair", "amp alone"])
@pytest.mark.parametrize("row", ROWS)
def test_the_global_pair_stands_where_the_presets_own_did(
    globals_: dict[str, Json], row: str, pair: str, tmp_path: Path
) -> None:
    """Heard as that chain, so one the preset doesn't have isn't heard; the preset saved on Global
    is the one saved without. With only an amp in the pair the preset's cab goes too."""
    blocks, heard = rows(tmp_path)[row]
    theirs = [globals_[b] if isinstance(b, str) else b for b in heard
              if pair == "pair" or b != "cab"]  # fmt: skip
    path = tmp_path / "on.solumpreset"
    ours = played(tmp_path, clip(), rig(tmp_path, *blocks, events=on(pair)), f"--save={path}")
    after = 2 * FADE + RATE // 10  # past the change itself
    ended = played(tmp_path, clip(), rig(tmp_path, *theirs))
    assert np.abs(ours[after:] - ended[after:]).max() < 0.02 * np.abs(ended).max()
    off = save(tmp_path, "off", *blocks)
    assert unpacked(path)[0]["blocks"] == unpacked(off)[0]["blocks"]
    assert unpacked(path)[1] == unpacked(off)[1]


def test_a_preset_opened_on_global_is_heard_through_the_pair(
    globals_: dict[str, Json], two: list[Json], tmp_path: Path
) -> None:
    klon = pedal_of(tmp_path, "klon-centaur")
    save(tmp_path, "theirs", klon, amp(input=2), speaker(tmp_path, level=1), volume=-4)
    events = [*on(), {"at": 0.5, "do": "open", "to": "theirs.solumpreset"}]
    ours = played(tmp_path, held(), rig(tmp_path, *two, events=events))
    ended = played(
        tmp_path, held(), rig(tmp_path, klon, globals_["amp"], globals_["cab"], volume=-4)
    )
    assert np.abs(ours[RATE:] - ended[RATE:]).max() < 0.02 * np.abs(ended).max()


def pedal_of(folder: Path, name: str) -> Json:
    return {"kind": "pedal", "file": str(folder / f"{name}.solum")}


def ids(*after: Json) -> list[Json]:
    return [{"at": 0} | event for event in after]


def test_moved_or_switched_the_place_is_the_presets(
    globals_: dict[str, Json], tmp_path: Path
) -> None:
    """Of the pair only where it stands and its switch are saved."""
    path = tmp_path / "x.solumpreset"
    # blocks 1 and 2 are the EQs, 3 and 4 the pair's places
    events = [*on(), *ids({"do": "place", "to": "amp"}, {"do": "place", "to": "cab"},
                          {"do": "move", "block": 3, "to": 0},
                          {"do": "on", "block": 4, "to": False},
                          {"do": "turn", "block": 3, "control": 0, "to": 5})]  # fmt: skip
    played(tmp_path, clip()[:64], rig(tmp_path, EQ_LOW, EQ_HIGH, events=events), f"--save={path}")
    preset, files = unpacked(path)
    assert files == []
    assert preset["blocks"][0] == {"kind": "amp", "on": True}
    assert preset["blocks"][-1] == {"kind": "cab", "on": False}
    # opened without Global they aren't there, and the places are kept
    again = tmp_path / "again.solumpreset"
    ours = played(tmp_path, clip(), f"--rig={path}", f"--save={again}")
    assert np.array_equal(ours, played(tmp_path, clip(), rig(tmp_path, EQ_LOW, EQ_HIGH)))
    assert unpacked(again)[0]["blocks"] == preset["blocks"]


@pytest.mark.parametrize("which", ["amp", "cab"])
def test_use_in_this_preset(globals_: dict[str, Json], which: str, tmp_path: Path) -> None:
    path = tmp_path / "x.solumpreset"
    events = [*on(), *ids({"do": "place", "to": which}, {"do": "use", "to": which})]
    played(tmp_path, clip()[:64], rig(tmp_path, EQ_LOW, events=events), f"--save={path}")
    ours = played(tmp_path, clip(), f"--rig={path}")
    assert np.array_equal(ours, played(tmp_path, clip(), rig(tmp_path, EQ_LOW, globals_[which])))


def test_removed_on_global_the_block_leaves_the_preset_and_not_the_pair(
    globals_: dict[str, Json], tmp_path: Path
) -> None:
    """As any block does, the preset's own amp behind the global one too."""
    path = tmp_path / "x.solumpreset"
    gone = [*on(), *ids({"do": "remove", "block": 1})]
    chain = [amp(input=2), EQ_LOW]
    ours = played(tmp_path, clip(), rig(tmp_path, *chain, events=gone), f"--save={path}")
    flat = played(tmp_path, clip(), rig(tmp_path, EQ_LOW))
    assert np.abs(ours[RATE // 4 :] - flat[RATE // 4 :]).max() < 0.02 * np.abs(flat).max()
    assert ([b["kind"] for b in unpacked(path)[0]["blocks"]], unpacked(path)[1]) == (["eq"], [])
    back = [*gone, *ids({"do": "place", "to": "amp"})]
    ours = played(tmp_path, clip(), rig(tmp_path, *chain, events=back))
    theirs = played(tmp_path, clip(), rig(tmp_path, globals_["amp"], EQ_LOW))
    assert np.abs(ours[RATE // 4 :] - theirs[RATE // 4 :]).max() < 0.02 * np.abs(theirs).max()


def test_cleared_or_added_on_global_it_is_the_pairs(
    globals_: dict[str, Json], tmp_path: Path
) -> None:
    """The preset keeps its own, which comes back with Global off."""
    path = tmp_path / "x.solumpreset"
    mine = amp(input=2)
    clear = [*on("amp alone"), *ids({"do": "clear global", "to": "amp"})]
    ours = played(tmp_path, clip(), rig(tmp_path, mine, EQ_LOW, events=clear), f"--save={path}")
    flat = played(tmp_path, clip(), rig(tmp_path, EQ_LOW))
    assert np.abs(ours[RATE // 4 :] - flat[RATE // 4 :]).max() < 0.02 * np.abs(flat).max()
    assert unpacked(path)[1] == [CAPTURE.read_bytes()]
    back = [*clear, *ids({"do": "add cab", "file": globals_["cab"]["file"], "to": 9},
                         {"do": "global", "to": False})]  # fmt: skip
    ours = played(tmp_path, clip(), rig(tmp_path, mine, EQ_LOW, events=back), f"--save={path}")
    theirs = played(tmp_path, clip(), rig(tmp_path, mine, EQ_LOW))
    assert np.abs(ours[RATE // 4 :] - theirs[RATE // 4 :]).max() < 0.02 * np.abs(theirs).max()
    assert [b["kind"] for b in unpacked(path)[0]["blocks"]] == ["amp", "eq", "cab"]


def test_the_places_count_towards_sixteen(globals_: dict[str, Json], tmp_path: Path) -> None:
    """Whether they're heard or not, so what's saved always opens; and none is put in past it."""
    path = tmp_path / "x.solumpreset"
    eqs: list[Json] = [{"kind": "eq"}] * 14
    places = ids({"do": "place", "to": "amp"}, {"do": "place", "to": "cab"})
    moved = {"do": "move", "block": 15, "to": 0}
    full = [*on(), *places, *ids(moved, {"do": "global", "to": False})]
    played(tmp_path, clip()[:64], rig(tmp_path, *eqs, events=full), f"--save={path}")
    assert len(unpacked(path)[0]["blocks"]) == 16
    played(tmp_path, clip()[:64], f"--rig={path}")
    more = ids({"do": "add eq", "to": 0})
    said = refused(tmp_path, rig(tmp_path, *eqs, events=[*full, *more]))
    assert "16 blocks" in said and "places kept for its amp and cab" in said
    assert "16 blocks" in refused(tmp_path, rig(tmp_path, *eqs, *eqs[:2], events=[*on(), *places]))


def test_one_holding_a_newer_pedal_is_refused_whole(two: list[Json], tmp_path: Path) -> None:
    file = json.loads(Path(two[0]["file"]).read_text())
    major, minor = file["engine"].split(".")
    newer = tmp_path / "newer.solum"
    newer.write_text(json.dumps(file | {"engine": f"{major}.{int(minor) + 1}"}))
    data = newer.read_bytes()
    its = {"name": newer.name, "sha256": hashlib.sha256(data).hexdigest(), "size": len(data),
           "place": "", "inside": True}  # fmt: skip
    path = tmp_path / "x.solumpreset"
    path.write_bytes(packed({"name": "x", "blocks": [{"kind": "pedal", "file": 0}],
                             "files": [its]}, data))  # fmt: skip
    assert "A pedal in this preset was made with a newer version" in refused(
        tmp_path, f"--rig={path}"
    )


@pytest.mark.parametrize("seamless", [False, True])
def test_the_switch_makes_no_jump(
    globals_: dict[str, Json], two: list[Json], seamless: bool, tmp_path: Path
) -> None:
    x, chain = held(), [two[0], amp(output=-12), speaker(tmp_path)]
    events = [on()[0], {"at": 0.5, "do": "global", "to": True, "seamless": seamless}]
    ours = played(tmp_path, x, rig(tmp_path, *chain, events=events))
    before = played(tmp_path, x, rig(tmp_path, *chain))
    ended = played(tmp_path, x, rig(tmp_path, two[0], globals_["amp"], globals_["cab"]))
    assert np.array_equal(ours[: RATE // 2], before[: RATE // 2])
    assert np.abs(ours[RATE:] - ended[RATE:]).max() < 0.02 * np.abs(ended).max()
    assert steps(ours) < 1.15 * max(steps(before), steps(ended))


def test_sixteen_blocks_at_most(tmp_path: Path) -> None:
    full = rig(tmp_path, *[{"kind": "eq"}] * 16, events=[{"at": 0, "do": "add eq", "to": 0}])
    assert "16 blocks" in refused(tmp_path, full)
