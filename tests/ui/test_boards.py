"""Several boards per circuit in the Board view (S2, D-478): the tabs, their steps in the
board showing's history, the mark to build, a part gone from every board, and *Lay it out
for me* into a new board."""

import zipfile

import pytest
from playwright.sync_api import Page, expect

from solum.yamlio import load_yaml
from tests.ui.conftest import REPO, open_circuit
from tests.ui.test_board import open_with_board, show_board
from tests.ui.test_editor import menu

pytestmark = pytest.mark.ui

BOARD = REPO / "tests/fixtures/stripboard/rangemaster.yaml"


TABS = """() => [...document.querySelectorAll('#board-tabs .board-tab')].map((t) =>
  t.dataset.board + (t.querySelector('.board-build') ? ' Build' : '')
  + (t.classList.contains('shown') ? ' *' : ''))"""


def expect_tabs(page: Page, names: list[str]) -> None:
    """The tabs as `names` ("A Build *": the one to build, showing), once they settle."""
    try:
        same = f"want => JSON.stringify(({TABS})()) === JSON.stringify(want)"
        page.wait_for_function(same, arg=names, timeout=5000)
    except Exception:
        assert page.evaluate(TABS) == names


def add_board(page: Page, copy: bool) -> None:
    plus = page.locator("#board-plus:visible, #board-add:visible").first
    plus.click()
    page.locator(".menu button", has_text="Copy this board" if copy else "Empty board").click()


def test_tabs_are_added_renamed_closed_brought_back_and_marked(
    page: Page, base_url: str, browser_errors: list[str]
) -> None:
    """One board: no tabs, only + Board. A copy and an empty board make three tabs (+
    greyed at three), the new one showing and named the first free letter; a double-click
    renames; × asks and deletes, Ctrl+Z right after brings it back as it was; the mark moves
    from a tab's menu, and deleting the one to build asks which board is built instead."""
    open_with_board(page, base_url, load_yaml(BOARD))
    show_board(page)
    expect(page.locator("#board-tabs")).to_be_hidden()
    expect(page.locator("#board-add")).to_be_visible()
    parts = page.locator("#board .board-part")
    on_a = parts.count()

    add_board(page, copy=True)
    expect(page.locator("#board-tabs")).to_be_visible()
    expect(page.locator("#board-add")).to_be_hidden()
    expect_tabs(page, ["A Build", "B *"])
    expect(parts).to_have_count(on_a)  # a copy

    tab_b = page.locator("#board-tabs .board-tab[data-board='B']")
    before = tab_b.bounding_box()
    tab_b.locator(".board-tab-label").dblclick()
    name = page.locator("#board-tabs input.board-tab-name")
    expect(name).to_be_focused()
    expect(name).to_have_attribute("maxlength", "60")
    during = tab_b.bounding_box()
    assert before and during
    for side in ("x", "y", "width", "height"):  # a box in the label's place: nothing moves
        assert during[side] == pytest.approx(before[side], abs=0.5), side
    name.fill("compact")
    name.press("Enter")
    expect(page.locator("#board-tabs .board-tab[data-board='compact']")).to_be_visible()

    add_board(page, copy=False)
    expect_tabs(page, ["A Build", "compact", "B *"])
    expect(parts).to_have_count(0)  # an empty board
    expect(page.locator("#board-plus")).to_be_disabled()

    page.locator("#board-tabs .board-tab[data-board='compact']").click()
    expect(parts).to_have_count(on_a)
    page.locator("#board-tabs .board-tab[data-board='compact'] .board-tab-close").click()
    page.locator("#close-board button[data-answer='build:']").click()
    expect_tabs(page, ["A Build *", "B"])
    page.keyboard.press("Control+z")
    expect(page.locator("#board-tabs .board-tab[data-board='compact']")).to_be_visible()
    expect_tabs(page, ["A Build *", "compact", "B"])

    page.locator("#board-tabs .board-tab[data-board='B']").click(button="right")
    page.locator(".menu button", has_text="Mark as production build").click()
    expect_tabs(page, ["A *", "compact", "B Build"])  # marked from its menu, A still showing

    page.locator("#board-tabs .board-tab[data-board='B'] .board-tab-close").click()
    ask = page.locator("#close-board")
    expect(ask).to_contain_text("This board is the production build: which board will replace it?")
    ask.locator("button[data-answer='build:compact']").click()
    expect_tabs(page, ["A *", "compact Build"])
    page.keyboard.press("Control+z")
    expect_tabs(page, ["A *", "compact", "B Build"])
    page.keyboard.press("Control+z")  # the mark's own step
    expect_tabs(page, ["A Build *", "compact", "B"])
    assert browser_errors == []


def test_a_part_gone_from_the_schematic_is_cleared_from_every_board(
    page: Page, base_url: str, browser_errors: list[str]
) -> None:
    """D-376 per board: a part deleted from the schematic stays on each board, said there;
    *Clear from every board* takes it off all of them, an undo on each board's own."""
    open_with_board(page, base_url, load_yaml(BOARD))
    show_board(page)
    add_board(page, copy=True)
    page.locator("#board-button").click()  # back to the schematic
    page.locator("#schematic g.part[data-ref='R2']").click()
    page.keyboard.press("Delete")
    expect(page.locator("#schematic g.part[data-ref='R2']")).to_have_count(0)
    page.locator("#board-button").click()
    stale = page.locator(".board-stale")
    expect(stale).to_contain_text("R2 is no longer in the circuit.")
    stale.locator(".clear-every").click()
    expect(page.locator(".board-stale")).to_have_count(0)
    page.locator("#board-tabs .board-tab[data-board='A']").click()
    expect(page.locator(".board-stale")).to_have_count(0)
    page.keyboard.press("Control+z")  # A's own step back: R2 on A again, B still clear
    expect(page.locator(".board-stale")).to_contain_text("R2 is no longer in the circuit.")
    expect(page.locator(".board-stale .clear-every")).to_have_count(0)
    assert browser_errors == []


def test_lay_it_out_into_a_new_board_or_over_this_one(page: Page, base_url: str) -> None:
    """D-478: on a board with parts, *Into a new board* comes first and *Over this board*
    second; with three boards the first is greyed, saying why."""
    open_with_board(page, base_url, load_yaml(BOARD))
    show_board(page)
    page.locator("#board-settings summary").click()
    page.locator("#board-layout").click()
    dialog = page.locator("#layout-dialog")
    expect(dialog.locator("button[data-answer='new']")).to_be_enabled()
    expect(dialog.locator("button[data-answer='new']")).to_have_text("Into a new board")
    expect(dialog.locator("button[data-answer='layout']")).to_have_text("Over this board")
    expect(dialog.locator("input[name='layout-stand'][value='needed']")).to_be_checked()
    dialog.locator("button[data-answer='cancel']").click()
    add_board(page, copy=True)
    expect_tabs(page, ["A Build", "B *"])
    add_board(page, copy=True)
    expect_tabs(page, ["A Build", "B", "C *"])
    page.locator("#board-layout").click()
    expect(dialog.locator("button[data-answer='new']")).to_be_disabled()
    expect(dialog.locator(".layout-full")).to_have_text(
        "Three boards already: delete one, or lay it out over this one."
    )


def test_box_view_s_chips_switch_the_board_in_the_boxes(page: Page, base_url: str) -> None:
    """D-479: with two or more boards, Box view opens on the board showing, chips (the one
    to build marked) switching which sits in the boxes; an empty one says so."""
    open_with_board(page, base_url, load_yaml(BOARD))
    show_board(page)
    page.locator("#board-settings summary").click()
    page.locator("#board-box-view").click()
    expect(page.locator("#box-view .box-card")).to_have_count(6)
    expect(page.locator("#box-view .board-chips")).to_have_count(0)  # one board: no chips
    page.keyboard.press("Escape")
    expect(page.locator("#box-view")).to_have_count(0)
    add_board(page, copy=False)
    expect_tabs(page, ["A Build", "B *"])
    page.locator("#board-box-view").click()
    chips = page.locator("#box-view .board-chip")
    expect(chips).to_have_text(["ABuild", "B"])
    expect(chips.nth(1)).to_have_attribute("aria-pressed", "true")
    expect(page.locator("#box-view .box-lead")).to_contain_text("Board B isn't laid out yet")
    chips.nth(0).click()
    expect(chips.nth(0)).to_have_attribute("aria-pressed", "true")
    expect(page.locator("#box-view .box-lead")).to_contain_text("with board A centred on it")
    expect(page.locator("#box-view .box-board")).to_have_count(6)


VIEWS = """() => Object.fromEntries([...document.querySelectorAll('#board-compare .compare-panel')]
  .map((p) => [p.dataset.board, p.querySelector('svg')?.getAttribute('viewBox') ?? null]))"""


def test_compare_shows_the_boards_at_one_scale_and_opens_one(
    page: Page, base_url: str, browser_errors: list[str]
) -> None:
    """D-479: Compare (two or more boards) shows each with its size and check; zoom moves
    every board together until unlinked; a chip hides one (never the last); a click on a
    board opens it, Esc goes back where you were."""
    open_with_board(page, base_url, load_yaml(BOARD))
    show_board(page)
    expect(page.locator("#board-compare-button")).to_be_hidden()
    add_board(page, copy=True)
    expect_tabs(page, ["A Build", "B *"])
    add_board(page, copy=False)
    expect_tabs(page, ["A Build", "B", "C *"])
    page.locator("#board-compare-button").click()
    sheet = page.locator("#board-compare")
    panels = sheet.locator(".compare-panel")
    expect(panels).to_have_count(3)
    expect(sheet.locator(".compare-panel[data-board='A'] .compare-size")).to_contain_text("holes (")
    expect(sheet.locator(".compare-panel[data-board='C'] .compare-empty")).to_have_text(
        "Empty board"
    )
    for name in "AB":
        check = sheet.locator(f".compare-panel[data-board='{name}'] .compare-check")
        expect(check).not_to_have_text("Checking…")
    expect(sheet.locator(".compare-panel[data-board='A'] .board-part").first).to_be_visible()
    page.wait_for_function(f"(({VIEWS})()).A !== null && (({VIEWS})()).A === (({VIEWS})()).B")
    before = page.evaluate(VIEWS)

    sheet.locator(".compare-panel[data-board='A'] svg").hover()
    page.mouse.wheel(0, -300)
    after = page.evaluate(VIEWS)
    assert after["A"] != before["A"] and after["A"] == after["B"]  # together

    sheet.locator("#compare-lock").click()
    expect(sheet.locator("#compare-lock")).to_have_attribute("aria-pressed", "false")
    sheet.locator(".compare-panel[data-board='A'] svg").hover()
    page.mouse.wheel(0, 300)
    apart = page.evaluate(VIEWS)
    assert apart["A"] != after["A"] and apart["B"] == after["B"]  # each on its own

    chips = sheet.locator(".board-chip")
    chips.nth(1).click()
    expect(panels.nth(1)).to_be_hidden()
    chips.nth(2).click()
    expect(chips.nth(0)).to_be_disabled()  # the last one shown
    chips.nth(1).click()
    expect(panels.nth(1)).to_be_visible()

    box = sheet.locator(".compare-panel[data-board='A'] svg").bounding_box()
    assert box
    page.mouse.move(box["x"] + 100, box["y"] + 100)
    page.mouse.down()
    page.mouse.move(box["x"] + 160, box["y"] + 140, steps=4)
    page.mouse.up()  # a drag: scrolls, opens nothing, keeps the keys in the sheet
    expect(sheet).to_be_visible()
    page.keyboard.press("Control+z")
    expect_tabs(page, ["A Build", "B", "C *"])  # nothing undone behind it
    page.keyboard.press("Escape")
    expect(sheet).to_have_count(0)
    expect_tabs(page, ["A Build", "B", "C *"])  # back where it was
    page.locator("#board-compare-button").click()
    page.locator("#board-compare .compare-panel[data-board='B'] svg").click()
    expect(page.locator("#board-compare")).to_have_count(0)
    expect_tabs(page, ["A Build", "B *", "C"])  # B open to edit
    assert browser_errors == []


def test_the_package_takes_the_other_boards_when_asked(page: Page, base_url: str) -> None:
    """S4 (D-480): with several boards *Include the other boards* shows, off: the one to
    build alone; on, the others after it, each under its own name. (One board: no box,
    `test_the_kept_board_is_exported_drawn_by_the_board_canvas`.)"""
    page.goto(base_url)
    circuit = page.request.get(f"{base_url}api/starters/dallas-rangemaster").json()["circuit"]
    plain = load_yaml(BOARD)
    circuit |= {"boards": [{"name": "A", "layout": plain}, {"name": "B: compact", "layout": plain}],
                "build": "B: compact"}  # fmt: skip
    saved = page.request.post(
        f"{base_url}api/circuits", data={"circuit": circuit, "name": "Two boards"}
    )
    assert saved.ok, saved.text()
    open_circuit(page, base_url, "circuit/" + saved.json()["circuit"]["id"])
    menu(page, "file-menu", "menu-export")
    sheet = page.locator("#export")
    others = sheet.locator("#export-others")
    expect(others).to_be_visible()
    expect(others).not_to_be_checked()
    for ticked, want in (
        (False, ["stripboard.pdf"]),
        (True, ["stripboard.pdf", "stripboard A.pdf"]),
    ):
        others.set_checked(ticked)
        with page.expect_download() as got:
            sheet.locator("#export-package").click()
        with zipfile.ZipFile(got.value.path()) as z:
            assert [n.split("/", 1)[1] for n in z.namelist() if "/stripboard" in n] == want
