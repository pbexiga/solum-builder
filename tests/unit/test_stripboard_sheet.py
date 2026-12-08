"""The kept board in the build package (P6e, D-386): re-checked before it goes in, its
lists, and its page (each side filled to read, then both at real size)."""

from pathlib import Path
from typing import Any

import pytest

from solum.circuit.io import load_circuit, parse_circuit
from solum.circuit.schema import Circuit
from solum.export import fill_sheet
from solum.guides import footprint_table
from solum.models import load_models
from solum.package import index_page
from solum.stripboard.board import layout_data, layout_from_data
from solum.stripboard.sheet import (
    Drawings,
    board_label,
    lists_for,
    packaged_board,
    real_fit,
    size_text,
    stripboard_page,
)
from solum.yamlio import load_yaml
from tests.jig import one_board

REPO = Path(__file__).resolve().parents[2]
LIBRARY = REPO / "library"
MODELS = load_models([LIBRARY / "models"])
TABLE = footprint_table(LIBRARY)
RANGEMASTER = load_circuit(LIBRARY / "starters" / "dallas-rangemaster.json")
GOOD = load_yaml(REPO / "tests" / "fixtures" / "stripboard" / "rangemaster.yaml")


def with_board(data: dict[str, Any], circuit: Circuit = RANGEMASTER) -> Circuit:
    dumped = circuit.model_dump(mode="json", by_alias=True, exclude_none=True)
    return parse_circuit({**dumped, **one_board(layout_data(layout_from_data(data)))})


def svg(width: float, height: float) -> str:
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="-6 -6 {width} {height}">'
            "<circle cx='0' cy='0' r='1'/></svg>")  # fmt: skip


def test_a_checked_board_goes_in_with_the_nets_it_carries() -> None:
    kept = packaged_board(with_board(GOOD), MODELS, TABLE)
    assert kept.layout is not None and kept.why == ""
    assert kept.nets == 8


def test_no_board_kept_is_a_note_not_a_fault() -> None:
    kept = packaged_board(RANGEMASTER, MODELS, TABLE)
    assert kept.layout is None and kept.why == "No stripboard layout kept."


def test_a_stale_board_is_left_out_saying_what_doesnt_match() -> None:
    """The circuit changed after the board was laid out (R2 gone): never packaged."""
    dumped = RANGEMASTER.model_dump(mode="json", by_alias=True, exclude_none=True)
    dumped["parts"] = [p for p in dumped["parts"] if p["ref"] != "R2"]
    dumped["wires"] = []  # its wires went with it; the check reads the board only
    kept = packaged_board(with_board(GOOD, parse_circuit(dumped)), MODELS, TABLE)
    assert kept.layout is None
    assert kept.why.startswith("The stripboard layout doesn't match the circuit as saved")
    assert "R2" in kept.why and kept.why.endswith("Open the Board view to finish it.")


def test_the_lists_name_each_hole_and_number_the_wires_in_the_parts_order() -> None:
    c = with_board(GOOD)
    assert c.production_board is not None
    lists = lists_for(c.production_board.layout(), c, MODELS, TABLE)
    assert lists.size == (12, 9)
    assert lists.parts == [
        ("C1", "5n", "Capacitor"), ("C2", "10n", "Capacitor"), ("C3", "47µ", "Capacitor"),
        ("C4", "47µ", "Capacitor"), ("IN (Input)", '¼" jack', "Jack"),
        ("OUT (Output)", '¼" jack', "Jack"), ("Q1", "OC44", "Transistor"),
        ("R1", "470k", "Resistor"), ("R2", "68k", "Resistor"), ("R3", "3k9", "Resistor"),
        ("VR1 (Volume)", "A10k", "Pot"),
    ]  # fmt: skip
    assert lists.cuts == ["G8"]
    assert lists.links == ["B1–B8", "K2–K8"]
    assert lists.wires == [
        "VR1 (Volume) lug 1 to D1", "VR1 (Volume) lug 2 to A7", "VR1 (Volume) lug 3 to A5",
        "IN (Input) tip to A6", "IN (Input) sleeve to D2",
        "OUT (Output) tip to A9", "OUT (Output) sleeve to IN (Input) sleeve",
        "Power V- to A1", "Power GND to A2",
    ]  # fmt: skip


def test_size_in_holes_and_mm() -> None:
    assert size_text((12, 9)) == "12 × 9 holes (30 × 23 mm)"


def test_the_two_sides_at_real_size_go_the_way_they_fit() -> None:
    assert real_fit((30, 23), (30, 23)) == (False, True, 1.0)  # side by side, portrait
    assert real_fit((97, 112), (97, 112)) == (True, True, 1.0)  # the TS808's: landscape
    assert real_fit((150, 100), (150, 100)) == (False, False, 1.0)  # one above the other
    *_, scale = real_fit((300, 300), (300, 300))
    assert scale < 1.0  # bigger than any A4 way: shrunk, and the page says so


def test_a_tall_side_is_filled_onto_a_portrait_sheet_readable() -> None:
    """A board 40 × 50 holes (400 × 500 units, labels 3.2 units): A4 can't keep its text
    at 2 mm, A3 portrait fills best."""
    sheet, w, h, scale = fill_sheet(400, 500, 3.2, (False, True), 14)
    assert (sheet, w, h) == ("A3", 297.0, 420.0)
    assert scale * 3.2 >= 2.0


def test_the_page_says_its_checked_and_has_the_lists_and_both_scales() -> None:
    c = with_board(GOOD)
    assert c.production_board is not None
    lists = lists_for(c.production_board.layout(), c, MODELS, TABLE)
    drawn = Drawings(svg(250, 200), svg(130, 100), svg(130, 100))
    text = stripboard_page(c, drawn, lists, 8)
    assert "Every connection on this board matches the circuit (8 nets)." in text
    assert "Stripboard · v1.0 · 12 × 9 holes (30 × 23 mm)" in text
    assert "<li>G8</li>" in text and "<li>B1–B8</li>" in text
    assert "<h2>Parts (" in text and "<li><strong>Q1</strong>" in text
    assert '<ol class="wires"><li>VR1 (Volume) lug 1 to D1</li>' in text
    assert "@page parts { size: 297mm 210mm" in text  # filled onto A4, landscape
    assert "At real size" in text and "this line is 25.4 mm" in text
    assert "width: 33.02mm; height: 25.40mm" in text  # 130 × 100 units at 0.254 mm
    assert "Copper side, mirrored as under the iron" in text
    assert "not mirrored" not in text  # no unmirrored drawing sent (a page from before D-390)


def test_the_unmirrored_copper_side_gets_its_own_labelled_page() -> None:
    """D-390: the copper side as seen from the parts side, its page saying it isn't mirrored."""
    c = with_board(GOOD)
    assert c.production_board is not None
    lists = lists_for(c.production_board.layout(), c, MODELS, TABLE)
    drawn = Drawings(svg(250, 200), svg(130, 100), svg(130, 100), svg(130, 100))
    text = stripboard_page(c, drawn, lists, 8)
    assert "Copper side, not mirrored: as seen through from the parts side" in text
    assert "@page unmirrored {" in text and '<section class="sheet unmirrored">' in text


def test_a_drawing_without_a_view_box_is_refused() -> None:
    c = with_board(GOOD)
    assert c.production_board is not None
    lists = lists_for(c.production_board.layout(), c, MODELS, TABLE)
    with pytest.raises(ValueError):
        stripboard_page(c, Drawings("<svg/>", svg(1, 1), svg(1, 1)), lists, 8)


def test_the_index_lists_the_board_when_it_went_in() -> None:
    text = index_page(RANGEMASTER, ["circuit.json", "stripboard.pdf"], [], 0)
    assert '<a href="stripboard.pdf">' in text


def test_the_builder_s_notes_are_on_the_page_as_written() -> None:
    """D-398: every board note after the parts, its parts first, no out-of-date tags (R9 is
    on no board); none, no heading."""
    c = load_circuit(REPO / "tests/fixtures/circuits/old/schema-v39.json")
    assert c.production_board is not None
    board = layout_data(c.production_board.layout())
    notes = [{"parts": ["TR1", "C1"], "text": "Sleeve the leg.", "overlap": True},
             {"text": "Socket IC1."}, {"parts": ["R9"], "text": "Gone."}]  # fmt: skip
    for written, shown in ((notes, True), ([], False)):
        noted = with_board({**board, "notes": written}, c)
        assert noted.production_board is not None
        lists = lists_for(noted.production_board.layout(), noted, MODELS, TABLE)
        assert lists.notes == (["TR1, C1: Sleeve the leg.", "Socket IC1.", "R9: Gone."]
                               if shown else [])  # fmt: skip
        text = stripboard_page(noted, Drawings(svg(80, 40), svg(80, 40), svg(80, 40)), lists, 2)
        line = '<ul class="notes"><li>TR1, C1: Sleeve the leg.</li><li>Socket IC1.</li>'
        assert (line in text) is shown
        assert ("<h2>Notes (3)</h2>" in text) is shown


def test_each_board_is_packaged_by_name_and_the_one_to_build_by_default() -> None:
    """D-480: a board by name, re-checked like the one to build; an empty one has no layout."""
    good = layout_data(layout_from_data(GOOD))
    dumped = RANGEMASTER.model_dump(mode="json", by_alias=True, exclude_none=True)
    boards = {"boards": [{"name": "A", "layout": None}, {"name": "B", "layout": good}],
              "build": "A"}  # fmt: skip
    c = parse_circuit({**dumped, **boards})
    assert packaged_board(c, MODELS, TABLE).why == "No stripboard layout kept."  # A, empty
    assert packaged_board(c, MODELS, TABLE, "B").nets == 8


def test_with_several_boards_each_page_names_its_board_and_the_one_to_build() -> None:
    """D-480: "Board A, the one to build" or the board's own name; with one, no name."""
    good = layout_data(layout_from_data(GOOD))
    dumped = RANGEMASTER.model_dump(mode="json", by_alias=True, exclude_none=True)
    boards = {"boards": [{"name": "A", "layout": good}, {"name": "B: compact", "layout": good}],
              "build": "A"}  # fmt: skip
    c = parse_circuit({**dumped, **boards})
    assert board_label(c, "A") == "Board A, the one to build"
    assert board_label(c, "B: compact") == "Board B: compact"
    assert board_label(with_board(GOOD), "A") == ""
    lists = lists_for(layout_from_data(GOOD), c, MODELS, TABLE)
    text = stripboard_page(c, Drawings(svg(80, 40), svg(80, 40), svg(80, 40)), lists, 8,
                           board_label(c, "A"))  # fmt: skip
    assert "Stripboard · Board A, the one to build · v1.0 · 12 × 9 holes" in text


def test_the_index_lists_the_other_boards_after_the_one_to_build() -> None:
    contents = [("stripboard.pdf", "The board."), ("stripboard B.pdf", "Board B, laid out too.")]
    names = ["circuit.json", "stripboard.pdf", "stripboard B.pdf"]
    text = index_page(RANGEMASTER, names, [], 0, "", contents)
    assert text.index('href="stripboard.pdf"') < text.index('href="stripboard%20B.pdf"')
    assert ">stripboard B.pdf</a></td><td>Board B, laid out too.</td>" in text
