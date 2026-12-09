"""A dual triode in the browser (D-427): placed from the palette as V1A, V1B and its heater
V1C, each pin numbered with its socket pin as KiCad draws an ECC83; a wired 12AX7 stage
runs and its probe lists the pins as numbered on the tube. A spare triode is drawn faded
(D-429)."""

import re
from typing import Any

import pytest
from playwright.sync_api import Page, expect

from tests.ui.conftest import click_part, open_circuit, open_fixture
from tests.ui.test_editor import click_at, drawn_refs, new_circuit, views, wait_for_view

pytestmark = pytest.mark.ui


def _numbers(page: Page, ref: str) -> list[str]:
    found = page.eval_on_selector_all(
        f'g.part-text[data-ref="{ref}"] text.pin-number', "(ts) => ts.map((t) => t.textContent)"
    )
    return sorted(found)


@pytest.mark.usefixtures("half_drawn")  # unwired: refused runs
def test_the_dual_triode_tile_places_a_tube_numbered_as_its_socket(
    page: Page, base_url: str
) -> None:
    new_circuit(page, base_url, "Tube tile")
    before = views(page)
    page.locator('.palette [data-place="triode"]').click()
    click_at(page, 0, 0)
    wait_for_view(page, before)
    assert drawn_refs(page) == ["V1A", "V1B", "V1C"]
    assert _numbers(page, "V1A") == ["6", "7", "8"]
    assert _numbers(page, "V1B") == ["1", "2", "3"]
    assert _numbers(page, "V1C") == ["4", "5", "9"]
    for ref in ("V1A", "V1B"):  # nothing on them yet: spares, not simulated (D-429)
        expect(page.locator(f'g.part[data-ref="{ref}"]')).to_have_class(re.compile(r"\bunused\b"))
    expect(page.locator('g.part[data-ref="V1C"]')).not_to_have_class(re.compile(r"\bunused\b"))


def test_a_12ax7_stage_runs_and_its_probe_numbers_the_pins(page: Page, base_url: str) -> None:
    open_fixture(page, base_url, "tube-stage")
    click_part(page, "V1A")
    table = page.locator("table.pin-table").first
    expect(table.locator("thead th").first).to_have_text("Pin, 9-pin noval")
    expect(table.locator("tbody th")).to_have_text(["6 (P)", "7 (G)", "8 (K)"])
    plate = table.locator("tbody tr").first.locator("td").nth(1).inner_text()
    assert 9.0 < float(plate.split()[0]) < 12.0  # starved: a few µA through 100k from 12 V


def test_a_triodes_part_view_draws_its_plate_curves_and_load_lines(
    page: Page, base_url: str
) -> None:
    """V3 (D-428): the triode's readings (Va, Vgk, Ia, gm, ra, μ, its load lines and its
    room up to cut-off and down to grid current) over its plate curves; the heater's
    current in its own view."""
    open_fixture(page, base_url, "tube-stage")
    click_part(page, "V1A")
    expect(page.locator("#device-plot .uplot")).to_have_count(1)
    expect(page.locator('[data-field="loads"]')).to_contain_text("DC 101")
    expect(page.locator("#probe-body")).to_contain_text("Room up (to cut-off)")
    expect(page.locator("#probe-body")).to_contain_text("Room down (to grid current)")
    expect(page.locator('[data-field="ia"]')).to_contain_text("µA")
    click_part(page, "V1C")
    expect(page.locator('[data-field="current"]')).to_contain_text("143 mA")


def test_a_high_voltage_circuit_shows_the_safety_banner(page: Page, base_url: str) -> None:
    """D-429: above IEC 62368-1's 60 V DC the Results column carries the high-voltage
    rule's words as a banner; at a starved plate's 12 V it's hidden."""
    open_fixture(page, base_url, "tube-stage")
    # checked: the stage has no problems since the enclosure note went (D-439)
    expect(page.locator("#problems-body > p.empty")).to_have_text("No problems found.")
    expect(page.locator("#safety")).to_be_hidden()

    def hv(c: dict[str, Any]) -> None:
        c["power"]["rails"]["V+"] = 250.0

    open_fixture(page, base_url, "tube-stage", hv)
    banner = page.locator("#safety")
    expect(banner).to_be_visible()
    expect(banner).to_contain_text("250 V on V+: dangerous to touch")


def test_a_regulators_part_view_shows_its_heat(page: Page, base_url: str) -> None:
    """D-472: the Archibald's LM317 makes the heaters' 6.3 V from 12 V at about 305 mA:
    1.74 W of the 1.92 W a TO-220 sheds in free air, flagged (over half)."""
    open_circuit(page, base_url, "archibald2022", timeout=60_000)
    click_part(page, "IC3")
    heat = page.locator('[data-field="heat"]')
    expect(heat).to_contain_text("of 1.92 W (90")
    expect(heat).to_have_class(re.compile(r"\bflag-warn\b"))
    expect(page.locator('[data-field="current"]')).to_contain_text("mA")


def test_a_tubes_characteristics_open_from_its_part_view_and_inspector(
    page: Page, base_url: str
) -> None:
    """*Characteristics…* beside a triode's plate curves, and after the inspector's Model
    hint: the model's own curves, the model as picked in the box."""
    open_fixture(page, base_url, "tube-stage")
    click_part(page, "V1A")
    page.locator("#part-characteristics").click()
    chars = page.locator("#model-characteristics")
    expect(chars.locator(".sheet-title")).to_have_text("12AX7: characteristics")
    expect(chars.locator("#characteristics-plot canvas")).to_have_count(1)
    page.keyboard.press("Escape")
    expect(chars).to_have_count(0)
    page.locator('g.part[data-ref="V1A"]').dblclick()
    page.locator("#field-model").select_option("ECC88")
    page.locator('form.popup [data-help="characteristics"]').click()
    expect(chars.locator(".sheet-title")).to_have_text("ECC88: characteristics")


def test_a_jfets_characteristics_open_from_its_part_view_and_inspector(
    page: Page, base_url: str
) -> None:
    """The same for a semiconductor (M2): a JFET's transfer and output curves, and the
    inspector's Model row has the link too."""
    open_fixture(page, base_url, "jfet-drive")
    click_part(page, "Q1")
    page.locator("#part-characteristics").click()
    chars = page.locator("#model-characteristics")
    expect(chars.locator(".sheet-title")).to_have_text("J201: characteristics")
    expect(chars.locator('[role="tablist"] button')).to_have_text(["Transfer", "Output curves"])
    expect(chars.locator(".characteristics-conditions")).to_contain_text("VDS 20 V")
    expect(chars.locator("#characteristics-plot canvas")).to_have_count(1)
    page.keyboard.press("Escape")
    page.locator('g.part[data-ref="Q1"]').dblclick()
    page.locator("#field-model").select_option("2N5457")
    page.locator('form.popup [data-help="characteristics"]').click()
    expect(chars.locator(".sheet-title")).to_have_text("2N5457: characteristics")
