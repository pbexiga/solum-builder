"""The sections of New from starter and the Blocks dialog (D-461): every starter and core
block sits under a named section, by its type (a starter, D-530) or its own first section
tag, and a copy keeps its type and tags."""

import json
from pathlib import Path
from typing import get_args

import pytest

from solum.circuit.io import load_circuit
from solum.circuit.schema import PedalType
from solum.store import CircuitStore

LIBRARY = Path(__file__).parents[2] / "library"
SECTIONS = json.loads((LIBRARY / "sections.json").read_text(encoding="utf-8"))


def section(tags: list[str], kind: str, types: list[PedalType] | None = None) -> str | None:
    """The first of `tags` that is one of `kind`'s section tags, else the main type, as the
    browser picks it."""
    known = {s["tag"] for s in SECTIONS[kind]}
    return next((t.strip().lower() for t in tags if t.strip().lower() in known),
                types[0] if types else None)  # fmt: skip


def placed(kind: str) -> dict[str, str | None]:
    folder = LIBRARY / kind
    files = {p.stem: load_circuit(p) for p in sorted(folder.glob("*.json"))}
    return {name: section(c.tags, kind, c.type) for name, c in files.items()}


def test_the_lists_are_in_the_agreed_order() -> None:
    assert [s["tag"] for s in SECTIONS["types"]] == list(get_args(PedalType))
    assert [s["tag"] for s in SECTIONS["starters"]] == ["tube"]
    assert [s["tag"] for s in SECTIONS["blocks"]] == [
        "power", "bypass", "buffer", "gain", "clipping", "tone", "tube"]  # fmt: skip
    for kind in ("starters", "blocks"):
        assert all(s["title"] == s["tag"].capitalize() for s in SECTIONS[kind])


@pytest.mark.parametrize("kind", ["starters", "blocks"])
def test_every_starter_and_core_block_has_a_section(kind: str) -> None:
    """A new starter or core block needs its kind's tag, or it lands under Other."""
    assert [name for name, s in placed(kind).items() if s is None] == []


def test_starters_sit_under_tube_or_their_main_type() -> None:
    by = placed("starters")
    assert {n for n, s in by.items() if s == "tube"} == {
        "archibald2022", "black-eye", "king-nothing", "valvecaster"}  # fmt: skip
    assert by["klon-centaur"] == by["klon-centaur-aion"] == "overdrive"
    three = (by["dallas-rangemaster"], by["ts808"], by["proco-rat"])
    assert three == ("boost", "overdrive", "distortion")
    assert by["big-muff-pi-v3"] == by["fuzz-face"] == "fuzz"  # Big Muff: fuzz, then distortion
    assert "preamp" not in by.values()  # hidden until a preamp starter carries it


def test_blocks_sit_under_their_own_first_section_tag() -> None:
    by = placed("blocks")
    assert {n for n, s in by.items() if s == "tube"} == {
        "hv-supply-555-v1", "hv-supply-boost-v1", "hv-supply-boost-wurth-v1",
        "hv-supply-module-v1", "starved-plate-supply-12v-v1", "triode-hv-follower-v1",
        "triode-hv-stage-v1", "triode-starved-follower-v1", "triode-starved-stage-v1"}  # fmt: skip
    assert by["ts808-clipper-tone-v1"] == by["diode-clipper-gnd-v1"] == "clipping"
    assert by["rat-gain-filter-v1"] == "gain"
    assert section(["fuzz", "gain"], "blocks") == "gain"
    assert section(["Fuzz", " GAIN "], "blocks") == "gain"  # case and spaces ignored
    assert section([], "blocks") is None


def test_save_as_from_a_starter_keeps_its_type_and_tags(tmp_path: Path) -> None:
    store = CircuitStore(tmp_path / "data", tmp_path / "cache")
    starter = load_circuit(LIBRARY / "starters" / "valvecaster.json")
    copy = store.create(starter, "My Valvecaster")
    assert copy.tags == starter.tags == ["tube", "starved plate"]
    assert copy.type == starter.type == ["overdrive", "boost"]
    assert store.load(copy.id) == copy
