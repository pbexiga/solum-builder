# ruff: noqa: E501  (JavaScript inside strings)
"""Tools and Help menus in the browser (D-095): the unit converter, the resistor colour
code, Parts and datasheets (9c), and About. Every number comes from the server; these
check the pages show it."""

import re
import shutil
import threading
from collections.abc import Iterator
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

import pytest
from playwright.sync_api import Page, Route, expect

from solum import community_models
from solum.config import Settings
from solum.settings_file import SETTINGS_FILE
from tests.ui.conftest import open_circuit, reload_kept, run, wait_for_update
from tests.ui.test_editor import menu
from tests.unit.test_community_models import COMMIT, GOOD, commit_json, github, quiet, tarball

SIM_WAIT = 15_000  # ms: a step that waits on the simulator: about a second alone, several under load (D-523)


def test_unit_converter(page: Page, base_url: str, browser_errors: list[str]) -> None:
    open_circuit(page, base_url)
    menu(page, "tools-menu", "menu-converter")
    expect(page.locator("#tool-value")).to_have_attribute("placeholder", "e.g. 22n, 0.022u, 22000p")
    page.locator("#tool-value").fill("22n")
    result = page.locator("#tool-result")
    expect(result).to_contain_text("22 000pF")
    expect(result).to_contain_text("0.022µF")
    expect(page.locator("#tool-code")).to_have_value("223")
    page.locator("#tool-code").fill("104K")
    expect(page.locator("#tool-value")).to_have_value("100n")
    expect(result).to_contain_text("±10 %")
    page.locator("#tool-quantity").select_option("Ω")
    expect(page.locator("#tool-code")).to_be_hidden()
    # the examples follow the quantity (the user, D-095)
    expect(page.locator("#tool-value")).to_have_attribute("placeholder", "e.g. 4k7, 4700, 2M2")
    page.locator("#tool-value").fill("4k7k")
    expect(page.locator("#unit-converter .error")).to_contain_text("Couldn't read the value")
    assert all("422" in e for e in browser_errors)
    browser_errors.clear()
    page.keyboard.press("Escape")
    expect(page.locator("#unit-converter")).to_have_count(0)


def test_resistor_colour_code(page: Page, base_url: str) -> None:
    open_circuit(page, base_url)
    menu(page, "tools-menu", "menu-resistor")
    result = page.locator("#resistor-code #tool-result")
    expect(result).to_contain_text("4k7 ±5 %")
    bands = page.locator("#resistor-code .resistor-drawing rect[data-band]")
    expect(bands).to_have_count(4)
    assert bands.evaluate_all("rs => rs.map(r => r.dataset.band)") == [
        "yellow", "violet", "red", "gold",
    ]  # fmt: skip
    page.locator("#tool-ohms").fill("4k1")
    expect(result).to_contain_text("Not a standard value. Nearest: 3k9 or 4k3 (E24, 5 %)")
    expect(result).to_contain_text("4k02 or 4k12 (E96, 1 %)")
    page.locator("#tool-ohms").fill("4k12")
    expect(result).to_contain_text("needs three significant figures: use 5 bands")
    page.locator('[data-bands="5"]').click()
    expect(bands).to_have_count(5)
    assert bands.evaluate_all("rs => rs.map(r => r.dataset.band)")[:4] == [
        "yellow", "brown", "red", "brown",
    ]  # fmt: skip
    # pick the bands: brown black black red brown is 10k ±1 %
    for i, colour in enumerate(["brown", "black", "black", "red", "brown"], start=1):
        page.locator(f"#band-{i}").select_option(colour)
    expect(page.locator("#tool-ohms")).to_have_value("10k")
    expect(result).to_contain_text("10k ±1 %")
    # the chart is in Help; the calculator links to it
    page.locator("#open-resistor-guide").click()
    expect(page.locator("#resistor-guide")).to_be_visible()
    expect(page.locator("#resistor-code")).to_have_count(0)


def test_ohms_law_explained(page: Page, base_url: str) -> None:
    """Help → Ohm's law (D-421): the simple explanation, opened from the Help menu and from
    the calculator's link."""
    open_circuit(page, base_url)
    menu(page, "help-menu", "menu-ohms-law")
    sheet = page.locator("#ohms-law")
    expect(sheet).to_contain_text("I = 9 V / 4700 Ω = 0.0019 A = 1.9 mA")
    expect(sheet.locator("h3").first).to_have_text("The law")
    page.keyboard.press("Escape")
    menu(page, "tools-menu", "menu-calculators")
    page.locator("#calc-pick").select_option("ohms")
    page.locator("#open-ohms-law").click()
    expect(page.locator("#ohms-law")).to_be_visible()
    expect(page.locator("#calculators")).to_have_count(0)


def test_led_resistor_chart(page: Page, base_url: str, browser_errors: list[str]) -> None:
    """Help → LED resistors (D-421): the chart of currents on 9 V by LED colour, with the
    suggestions and the sum worked from the same numbers."""
    open_circuit(page, base_url)
    menu(page, "help-menu", "menu-led-resistors")
    sheet = page.locator("#led-resistors")
    expect(sheet.locator("#led-chart thead tr").first).to_have_text("ResistorRedGreenBlueWhite")
    expect(sheet.locator("#led-chart tbody tr")).to_have_count(9)
    expect(sheet.locator("#led-chart tbody tr").nth(4)).to_have_text("4k71.5 mA1.5 mA1.4 mA1.4 mA")
    expect(sheet).to_contain_text("Start with 4k7")
    expect(sheet).to_contain_text("(9 − 1.77) / 4700 = 1.5 mA")
    expect(sheet).to_contain_text("far under each LED's maximum (30 mA or 25 mA)")
    assert browser_errors == []


def test_resistor_colour_chart(page: Page, base_url: str) -> None:
    """Help → Resistor colour code (D-095): the chart like the paper card, every colour
    painted, every multiplier, the tolerance letters, and two labelled examples."""
    open_circuit(page, base_url)
    menu(page, "help-menu", "menu-resistor-guide")
    guide = page.locator("#resistor-guide")
    rows = guide.locator(".colour-chart tbody tr")
    expect(rows).to_have_count(12)
    blue = guide.locator('.colour-chart tr[data-colour="blue"]')
    expect(blue).to_contain_text("\u00d71M")
    expect(blue).to_contain_text("±0.25 % (C)")
    expect(guide.locator('.colour-chart tr[data-colour="white"]')).to_contain_text("\u00d71G")
    expect(guide.locator('.colour-chart tr[data-colour="silver"]')).to_contain_text("\u00d70.01")
    painted = blue.evaluate("(r) => getComputedStyle(r).backgroundColor")
    assert painted == "rgb(47, 109, 181)"  # --band-blue
    four = guide.locator('.band-example[data-bands="4"]')
    expect(four.locator("figcaption")).to_have_text("4 bands: 560kΩ ±5 %")
    says = four.locator(".band-says").evaluate_all("(ts) => ts.map((t) => t.textContent)")
    assert says == ["5", "6", "\u00d710k", "±5 % (J)"]
    five = guide.locator('.band-example[data-bands="5"]')
    expect(five.locator("figcaption")).to_have_text("5 bands: 237Ω ±1 %")
    roles = five.locator(".band-role").evaluate_all("(ts) => ts.map((t) => t.textContent)")
    assert roles == ["1st", "2nd", "3rd", "mult.", "tol."]
    expect(guide).to_contain_text("4.7 kΩ = 4 700 Ω")


def test_hot_keys(page: Page, base_url: str) -> None:
    open_circuit(page, base_url)
    menu(page, "help-menu", "menu-hotkeys")
    keys = page.locator("#hotkeys")
    expect(keys.locator("h3")).to_have_count(7)
    expect(keys.locator("tr", has_text="Hide or show the left side")).to_contain_text("[")  # D-408
    expect(keys).to_contain_text("Ctrl+Shift+Z or Ctrl+Y")
    expect(keys.locator("tr", has_text="Make cuts")).to_contain_text("C / K")  # D-374, no P (D-406)
    expect(keys.get_by_role("row", name="R Resistor", exact=True)).to_have_count(1)  # palette
    page.keyboard.press("Escape")
    expect(keys).to_have_count(0)


def test_about(page: Page, base_url: str) -> None:
    open_circuit(page, base_url)
    menu(page, "help-menu", "menu-about")
    about = page.locator("#about")
    expect(about).to_contain_text("ngspice")
    expect(about.locator("img.about-logo")).to_have_attribute(
        "src", "assets/brand/solum-logo-outlined.svg"
    )
    expect(about).not_to_contain_text("runs on this computer")
    expect(about.locator('a[href="https://www.electrosmash.com"]')).to_have_text("ElectroSmash")
    expect(about.locator('a[href="https://aionfx.com"]')).to_have_text("Aion FX")
    expect(about.locator('a[href="https://solumfx.com"]')).to_have_text("solumfx.com")
    expect(about.locator('a[href="https://github.com/pbexiga/solum-builder"]')).to_be_visible()
    assert about.locator("a").evaluate_all(
        "(as) => as.every((a) => a.target === '_blank' && a.rel === 'noopener')"
    )
    page.locator("#about .sheet-close").click()
    expect(page.locator("#about")).to_have_count(0)


def test_parts_and_datasheets(page: Page, base_url: str, browser_errors: list[str]) -> None:
    """9c: every model by type, its datasheet link, and opened, its caveats from its record."""
    open_circuit(page, base_url)
    menu(page, "tools-menu", "menu-parts")
    sheet = page.locator("#parts-datasheets")
    expect(sheet.locator("h3").first).to_contain_text("Transistors (BJT)")
    n404 = sheet.locator('[data-part="2N404"]')
    expect(n404.locator(".part-origin")).to_have_text("Our fit")
    expect(n404.locator("summary a.part-sheet")).to_have_attribute(
        "href", re.compile(r"^https://bitsavers")
    )
    n404.locator(".part-desc").click()
    expect(n404.locator(".part-modelled")).to_contain_text("Modelled on RCA 2N404")
    # the fitting detail is folded, closed (for the fitter, not for builders)
    expect(n404.locator(".part-fit-note")).to_be_hidden()
    n404.locator(".part-fit > summary").click()
    expect(n404.locator(".part-fit-note")).to_contain_text("held flat below 12 mA")
    expect(n404.locator(".part-unchecked li").first).to_contain_text("VBE(sat):")
    page.locator("#parts-search").fill("germanium diode")
    expect(sheet.locator(".part-entry")).not_to_have_count(0)
    expect(sheet.locator('[data-part="2N404"]')).to_have_count(0)
    # our own 1N34A (D-253), listed once: no *Not included* cards any more (D-494)
    expect(sheet.locator('[data-part="1N34A"]')).to_have_count(1)
    expect(sheet.locator('[data-part="1N34A"] .part-origin')).to_have_text("Our fit")
    expect(sheet.locator(".info-button")).to_have_count(0)
    expect(sheet).to_contain_text("Tools → Add a model")
    page.locator("#parts-search").fill("zzz")
    expect(sheet).to_contain_text("No part matches that.")
    assert not browser_errors
    page.keyboard.press("Escape")
    expect(sheet).to_have_count(0)


def test_the_parts_list_holds_its_height_as_find_narrows(page: Page, base_url: str) -> None:
    """D-504: Parts and datasheets is full height, so the list changes inside a still
    frame as Find narrows it."""
    page.set_viewport_size({"width": 1280, "height": 900})
    open_circuit(page, base_url)
    menu(page, "tools-menu", "menu-parts")
    box = page.locator("#parts-datasheets")
    expect(box).to_be_visible()
    full = box.bounding_box()
    page.locator("#parts-search").fill("2n5089")
    expect(page.locator("#parts-datasheets .part-entry")).not_to_have_count(0)
    narrowed = box.bounding_box()
    assert full and narrowed and full == narrowed
    assert full["height"] == pytest.approx(900 - 32, abs=1)


def test_a_tubes_characteristics_open_over_the_parts_list(
    page: Page, base_url: str, browser_errors: list[str]
) -> None:
    """A model's entry, for builders: modelled on, how it differs, then Characteristics:
    its own curves over the parts list, a tab per figure, the pedal-voltage toggle, and
    another tube drawn faint over them; closing it leaves the list as it was."""
    open_circuit(page, base_url)
    menu(page, "tools-menu", "menu-parts")
    ecc88 = page.locator('#parts-datasheets [data-part="ECC88"]')
    ecc88.locator(".part-desc").click()
    expect(ecc88.locator(".part-differs")).to_contain_text("How it differs: Draws about 11 %")
    ecc88.locator(".part-characteristics").click()
    chars = page.locator("#model-characteristics")
    expect(chars.locator(".sheet-title")).to_have_text("ECC88: characteristics")
    expect(chars.locator('[role="tab"]')).to_have_text(["Plate curves", "Transfer", "Grid current"])
    expect(chars.locator(".characteristics-conditions")).to_contain_text("Va to 300 V")
    expect(chars.locator("#characteristics-plot canvas")).to_have_count(1)
    chars.locator(".characteristics-toggle").click()
    expect(chars.locator(".characteristics-conditions")).to_contain_text("pedal voltages")
    chars.locator('[role="tab"][data-figure="transfer"]').click()
    expect(chars.locator(".characteristics-toggle")).to_be_hidden()
    expect(chars.locator(".characteristics-conditions")).to_contain_text("Va 45 V and 90 V")
    chars.locator("#characteristics-compare").select_option("12AU7")
    expect(chars.locator(".key-before")).to_have_text("12AU7")
    expect(chars.locator('[role="tab"][aria-selected="true"]')).to_have_text("Transfer")
    page.keyboard.press("Escape")
    expect(chars).to_have_count(0)
    expect(page.locator("#parts-datasheets")).to_be_visible()  # the list under it, as it was
    assert not browser_errors


def test_parts_list_words(js: Page) -> None:
    """The list's logic (web/parts.js): types in order, search over id, description and
    maker, and the origin and checks in words."""
    r = run(
        js,
        """
        const p = await m('parts.js');
        const e = (id, type, origin, extra = {}) => ({ id, type, description: id + ' part', maker: 'Philips', origin,
          origin_detail: 'BJT.lib', datasheet: '', package: '', sheet: '', figure: '', note: '', checks: 3, unchecked: [], ...extra });
        const all = [e('1N34A', 'diode', 'library'), e('BC109C', 'bjt', 'library'), e('X1', 'widget', 'maker'),
          e('ECC88', 'triode', 'ours')];
        return {
          order: p.partGroups(all, '').map((g) => g.name),
          search: p.partGroups(all, 'philips bc1').flatMap((g) => g.entries.map((x) => x.id)),
          library: p.originText(all[1]),
          unnamed: p.originText({ ...all[1], maker: '' }),
          checks: p.checksText(e('A', 'bjt', 'ours', { checks: 1, unchecked: [{ quantity: 'gbw', name: 'Gain-bandwidth', note: 'n' }] })),
          none: p.checksText(e('A', 'bjt', 'ours', { checks: 0 })),
          yoursFirst: p.partGroups([...all, e('ZZ-mine', 'bjt', 'user')], '').map((g) => g.entries.map((x) => x.id)),
          yours: p.partGroups([...all, e('ZZ-mine', 'bjt', 'user')], '', ['yours']).map((g) => g.entries.map((x) => x.id)),
          stock: p.partGroups([...all, e('ZZ-mine', 'bjt', 'user')], 'bc', ['stock']).map((g) => g.entries.map((x) => x.id)),
          nothing: p.partGroups(all, '', []).length,
          ours: p.originText(e('ECC88', 'triode', 'ours', { origin_detail: "JJ's E88CC sheet" })),
          readings: p.readingsText(e('K', 'triode', 'user', { readings: [{ name: 'Plate current', text: '1.2 mA', at: 'plate 250 V, grid -2 V' }, { name: 'μ', text: '96', at: 'plate 250 V, grid -2 V' }] })),
          noReadings: p.readingsText(all[0]),
          folds: [p.foldName(all[3]), p.foldName(all[0])],
          tabs: (await m('model-characteristics.js')).figureTabs([{ id: 'plate' }, { id: 'plate-pedal', toggle: { of: 'plate' } }, { id: 'grid' }])
            .map((t) => [t.figure.id, t.alt?.id ?? null]),
        };
        """,
    )
    assert r["order"] == ["Transistors (BJT)", "Diodes", "Tubes", "widget"]  # tubes had no heading
    assert r["search"] == ["BC109C"]
    assert r["library"].startswith(
        "Philips' card, as published in a SPICE library (KiCad-Spice-Library, BJT.lib)"
    )
    assert r["unnamed"].startswith("A card with no maker named")
    assert r["checks"] == ("Meets the 1 datasheet limit it's checked against. Compared with 1 more "
                           "figure the sheet gives no limit for:")  # fmt: skip
    assert r["none"] == "No datasheet limits to check it against."
    # 9c: within a type, yours first; the filter buttons keep yours or the stock ones
    assert r["yoursFirst"] == [["ZZ-mine", "BC109C"], ["1N34A"], ["ECC88"], ["X1"]]
    assert r["yours"] == [["ZZ-mine"]]
    assert r["stock"] == [["BC109C"]]
    assert r["nothing"] == 0
    # an entry reads for builders first: what it's modelled on, a model you added's readings
    assert r["ours"] == "Modelled on JJ's E88CC sheet: our own fit."
    assert r["readings"] == ("Its readings when added: Plate current 1.2 mA (plate 250 V, grid -2 V); "
                             "μ 96 (plate 250 V, grid -2 V).")  # fmt: skip
    assert r["noReadings"] == ""
    assert r["folds"] == ["Fit details", "Checks"]
    # the Characteristics sheet's tabs: a toggled view rides on its figure's tab
    assert r["tabs"] == [["plate", "plate-pedal"], ["grid", None]]


def test_add_a_model(page: Page, base_url: str, browser_errors: list[str]) -> None:
    """9c: a maker's file uploaded, a card checked, then added: it's in the parts list."""
    open_circuit(page, base_url)
    menu(page, "tools-menu", "menu-add-model")
    text = (
        "* acme\n.model Q2N3904X NPN(IS=1E-14 VAF=100 BF=300 IKF=0.4 mfg=Acme vceo=40)\n"
        ".model D1N4148X D(IS=2.52n RS=.568 N=1.752 Iave=200m Vpk=75)\n"
    )
    page.locator("#model-file").set_input_files(
        {"name": "acme.lib", "mimeType": "text/plain", "buffer": text.encode()}
    )
    expect(page.locator("#model-card option")).to_have_count(2)
    page.locator("#model-card").select_option("D1N4148X")
    # K2c: checked as both at once; an LED's forward voltage isn't a 1N4148's
    expect(page.locator("#model-types .model-type-name")).to_have_text(
        ["Diode", "LED"], timeout=SIM_WAIT
    )
    expect(page.locator('#model-types [data-type="diode"] .model-verdict')).to_have_text(
        "✓ Checks pass"
    )
    expect(page.locator('#model-types [data-type="led"] .model-verdict')).to_contain_text("wrong")
    expect(page.locator(".model-suggested")).to_have_count(1)
    expect(page.locator('#model-types [data-type="diode"] .model-suggested')).to_be_visible()
    expect(page.locator('#model-types input[value="diode"]')).to_be_checked()
    expect(page.locator("#model-id")).to_have_value("D1N4148X")
    page.locator("#model-id").fill("D-ui-acme")
    page.locator("#model-datasheet").fill("https://example.com/d1n4148x.pdf")  # D-489
    result = page.locator("#model-result")
    expect(result).to_contain_text("Forward voltage")
    expect(result).to_contain_text("Cleaned for the simulator: moved iave=200m")
    page.locator("#model-add").click()
    expect(page.locator("#model-added")).to_contain_text("Added D-ui-acme", timeout=SIM_WAIT)
    page.locator('#model-added [data-answer="ok"]').click()  # the summary (D-507)
    expect(page.locator("#model-card")).to_have_value("Q2N3904X")  # the one not added (D-507)
    page.keyboard.press("Escape")
    # a diode's model dropdown: yours first, then the stock ones (9c)
    page.locator('g.part[data-ref="D1"]').dblclick()
    model = page.locator("form.popup #field-model")
    expect(model.locator("optgroup")).to_have_count(2)
    assert model.locator("optgroup").evaluate_all("gs => gs.map((g) => g.label)") == [
        "Added by you",
        "Stock",
    ]
    expect(model.locator('optgroup[label="Added by you"] option')).to_contain_text(["D-ui-acme"])
    expect(model).to_have_value("1N4148")
    page.keyboard.press("Escape")
    menu(page, "tools-menu", "menu-parts")
    added = page.locator('[data-part="D-ui-acme"]')
    expect(added.locator(".part-origin")).to_have_text("Yours")
    expect(added.locator("a.part-datasheet")).to_have_attribute(
        "href", "https://example.com/d1n4148x.pdf"
    )
    # toggles, all on to start: Stock off leaves yours; Yours off too, none
    stock_toggle = page.locator('#parts-datasheets [data-show="stock"]')
    expect(stock_toggle).to_have_attribute("aria-pressed", "true")
    stock_toggle.click()
    expect(stock_toggle).to_have_attribute("aria-pressed", "false")
    expect(page.locator("#parts-datasheets .part-origin:not(.origin-user)")).to_have_count(0)
    expect(added).to_have_count(1)
    page.locator('#parts-datasheets [data-show="yours"]').click()
    expect(added).to_have_count(0)
    expect(page.locator("#parts-list")).to_contain_text("Turn on Yours or Stock")
    page.keyboard.press("Escape")
    # its name is taken now: the same card starts as D1N4148X, a different id, but a
    # stock name starts as <card>-mine (a stock model is never replaced)
    menu(page, "tools-menu", "menu-add-model")
    stock = ".model 1N4148 D(IS=2.52n RS=.568 N=1.752)\n"
    page.locator("#model-file").set_input_files(
        {"name": "x.lib", "mimeType": "text/plain", "buffer": stock.encode()}
    )
    expect(page.locator("#model-id")).to_have_value("1N4148-mine")
    # its only card added: back to an empty file box (D-507)
    page.locator("#model-id").fill("1N4148-ui-only")
    expect(page.locator("#model-add")).to_be_enabled()
    page.locator("#model-add").click()
    page.locator('#model-added [data-answer="ok"]').click()
    expect(page.locator("#model-id")).to_be_hidden()
    expect(page.locator("#model-file")).to_have_value("")
    expect(page.locator("#model-file")).to_be_focused()
    browser_errors[:] = [
        e for e in browser_errors if "status of 422" not in e
    ]  # refused types (K2c)


def test_delete_a_model_you_added(page: Page, base_url: str, browser_errors: list[str]) -> None:
    """D-506: Delete… on a model you added lists what uses it (the open circuit first, a
    final version greyed); the ticked ones move to the stand-in, the open circuit as an
    edit only (one undo step, not saved), the unticked one untouched; then it's gone and
    the open circuit, undone, names a model that isn't there."""
    card = ".model D1N4148X D(IS=2.52n RS=.568 N=1.752)\n"
    added = page.request.post(f"{base_url}api/models/import", data={
        "text": card, "filename": "acme.lib", "card": "D1N4148X", "part_type": "diode",
        "id": "D-del-acme", "save": True})  # fmt: skip
    assert added.ok, added.text()
    ts808 = page.request.get(f"{base_url}api/starters/ts808").json()["circuit"]
    parts = [{**p, "model": "D-del-acme"} if p["type"] == "diode" else p for p in ts808["parts"]]
    for name in ("Del one", "Del two", "Del three"):
        made = page.request.post(f"{base_url}api/circuits",
                                 data={"circuit": {**ts808, "parts": parts}, "name": name})  # fmt: skip
        assert made.ok, made.text()
    assert page.request.post(f"{base_url}api/circuits/del-three/major").ok
    open_circuit(page, base_url, "circuit/del-one")
    menu(page, "tools-menu", "menu-parts")
    entry = page.locator('[data-part="D-del-acme"]')
    entry.locator("> summary").click()
    expect(page.locator('[data-part="1N4148"] .part-delete')).to_have_count(0)  # stock: none
    entry.locator(".part-delete").click()
    sheet = page.locator("#delete-model-sheet")
    expect(sheet).to_contain_text("It was added from acme.lib")
    uses = sheet.locator(".delete-uses input")
    assert uses.evaluate_all("bs => bs.map((b) => [b.dataset.use, b.checked, b.disabled])") == [
        ["open:del-one-v1", True, False], ["circuit:del-three-v2", True, False],
        ["circuit:del-two-v1", True, False], ["circuit:del-three-v1", False, True]]  # fmt: skip
    expect(sheet.locator(".delete-uses li.locked")).to_contain_text("read-only")
    expect(sheet.locator("#delete-stand-in option").first).to_have_text("1N4148")
    expect(sheet.locator("#delete-model")).to_have_text("Replace and delete")
    sheet.locator('[data-use="circuit:del-two-v1"]').uncheck()
    sheet.locator("#delete-model").click()
    expect(sheet).to_have_count(0)
    expect(entry).to_have_count(0)  # its row gone from the parts list
    expect(page.locator("#parts-search")).to_be_focused()
    page.keyboard.press("Escape")
    expect(page.locator("#dirty")).to_have_text("Not saved")

    def diodes(cid: str) -> set[str]:
        c = page.request.get(f"{base_url}api/circuits/{cid}").json()["circuit"]
        return {p["model"] for p in c["parts"] if p["type"] == "diode"}

    assert [diodes(c) for c in ("del-one", "del-two", "del-three", "del-three-v1")] == [
        {"D-del-acme"}, {"D-del-acme"}, {"1N4148"}, {"D-del-acme"}]  # fmt: skip
    assert "D-del-acme" not in page.request.get(f"{base_url}api/models").json()["diode"]
    page.locator("#edit-menu").click()
    expect(page.locator("#menu-undo .menu-label")).to_have_text("Undo Use 1N4148 for D-del-acme")
    page.locator("#menu-undo").click()
    page.locator("#run").click()  # Problems are checked again on a run (Auto-run is off)
    expect(page.locator('#problems-body [data-rule="model-missing"]')).to_have_count(2)  # D1, D2
    browser_errors[:] = [e for e in browser_errors if "status of 422" not in e]


def test_delete_sheet_rows(js: Page) -> None:
    """D-506 (web/model-delete.js): the open circuit's row first, as edited (its saved
    file's row left out); then current files, circuits before blocks; finals last."""
    r = run(
        js,
        """
        const d = await m('model-delete.js');
        const u = (id, final = false) => ({ id, name: id, version: 'v1.0', final, current: !final });
        const uses = { circuits: [u('a-v1'), u('b-v1', true), u('c-v2')], blocks: [u('k-v1')] };
        const open = (id, uses = true) => ({ id, kind: 'circuit', name: 'Open', uses, readonly: false });
        const ids = (rows) => rows.map((x) => `${x.kind}:${x.id}:${x.locked}`);
        return {
          saved: ids(d.deleteRows(uses, open('a-v1'))),
          unsaved: ids(d.deleteRows(uses, open(null))),
          edited: ids(d.deleteRows(uses, open('a-v1', false))),
          none: ids(d.deleteRows(uses, null)),
          block: ids(d.deleteRows(uses, { ...open('k-v1'), kind: 'block' })),
        };
        """,
    )
    assert r["saved"] == ["open:a-v1:false", "circuit:c-v2:false", "block:k-v1:false",
                          "circuit:b-v1:true"]  # fmt: skip
    assert r["unsaved"] == ["open::false", "circuit:a-v1:false", "circuit:c-v2:false",
                            "block:k-v1:false", "circuit:b-v1:true"]  # fmt: skip
    assert r["edited"] == ["circuit:c-v2:false", "block:k-v1:false", "circuit:b-v1:true"]
    assert r["none"] == ["circuit:a-v1:false", "circuit:c-v2:false", "block:k-v1:false",
                         "circuit:b-v1:true"]  # fmt: skip
    assert r["block"][0] == "open:k-v1:false" and "block:k-v1:false" not in r["block"]


def test_missing_model_logic(js: Page) -> None:
    """D-508 (web/problems.js): the missing models from the problems, with the parts naming
    each in the circuit's order; what can stand in (a D only plain diodes, a Z only zeners,
    yours first); the KiCad search's name."""
    r = run(
        js,
        """
        const p = await m('problems.js');
        const circuit = { parts: [
          { ref: 'D2', type: 'diode', model: 'D-gone' }, { ref: 'Q1', type: 'bjt', model: 'Q-gone' },
          { ref: 'D1', type: 'diode', model: 'D-gone' }, { ref: 'Z1', type: 'diode', model: 'Z-gone' },
          { ref: 'R1', type: 'resistor' } ] };
        const miss = (ref) => ({ rule: 'model-missing', refs: [ref], nets: [] });
        const problems = [miss('D1'), miss('D2'), miss('Z1'), { rule: 'no-dc-path', refs: ['Q1'], nets: [] }];
        const models = { diode: ['1N4148', '1N4742A', 'D-mine', 'D-gone'], zeners: ['1N4742A'], yours: ['D-mine'] };
        const found = p.missingModels(problems, circuit);
        const ctx = { circuit, models };
        return {
          found,
          plain: p.missingChoices(found[0], ctx),
          zener: p.missingChoices(found[1], ctx),
          none: p.missingModels([], circuit),
          queries: ['BC109C-kicad', 'J201-mine', 'X'].map(p.kicadQuery),
        };
        """,
    )
    assert r["found"] == [
        {"model": "D-gone", "refs": ["D2", "D1"]},
        {"model": "Z-gone", "refs": ["Z1"]},
    ]
    assert r["plain"] == ["D-mine", "1N4148"]
    assert r["zener"] == ["1N4742A"]
    assert r["none"] == []
    assert r["queries"] == ["BC109C", "J201-mine", "X"]


def test_a_missing_models_way_back(page: Page, base_url: str, browser_errors: list[str]) -> None:
    """D-508: a circuit naming a model this copy hasn't got opens with the notice; Use
    another model swaps every part naming it as one undo step; undone, the Problem's Add a
    model… names the card after the missing model, and adding it mends the circuit with no
    edit. Find it opens the KiCad-Spice-Library tab, searched without the -kicad tail."""
    ts808 = page.request.get(f"{base_url}api/starters/ts808").json()["circuit"]
    parts = [{**p, "model": "D-gone-kicad"} if p["type"] == "diode" else p for p in ts808["parts"]]
    made = page.request.post(f"{base_url}api/circuits",
                             data={"circuit": {**ts808, "parts": parts}, "name": "Gone one"})  # fmt: skip
    assert made.ok, made.text()
    ours = [{**p, "model": "1N4148-kicad"} if p["type"] == "diode" else p for p in parts]
    made = page.request.post(f"{base_url}api/circuits",
                             data={"circuit": {**ts808, "parts": ours}, "name": "Gone two"})  # fmt: skip
    assert made.ok, made.text()
    open_circuit(page, base_url, "circuit/gone-two")
    notice = page.locator("#missing-notice")
    expect(notice.locator(".missing-choice")).to_have_value("1N4148")  # ours of the same part
    expect(notice.locator(".missing-use")).to_be_enabled()
    open_circuit(page, base_url, "circuit/gone-one")
    expect(notice).to_contain_text(
        "This circuit uses a model we don't have: D-gone-kicad (D1, D2)."
    )
    expect(notice.locator(".missing-choice")).to_have_value("")  # nothing of that part: Choose…
    expect(notice.locator(".missing-use")).to_be_disabled()
    notice.locator(".missing-choice").select_option("1N4148")
    notice.locator(".missing-use").click()
    expect(notice).to_be_hidden()
    expect(page.locator("#dirty")).to_have_text("Not saved")
    page.locator("#edit-menu").click()
    expect(page.locator("#menu-undo .menu-label")).to_have_text("Undo Use 1N4148 for D-gone-kicad")
    page.locator("#menu-undo").click()
    page.locator("#run").click()  # Problems are checked again on a run (Auto-run is off)
    problem = page.locator('#problems-body [data-rule="model-missing"]').first
    expect(problem).to_be_visible()
    expect(problem).to_contain_text("under the name D-gone-kicad")
    problem.locator("summary").click()
    problem.locator(".problem-find-model").click()
    expect(page.locator("#model-tab-kicad")).to_have_attribute("aria-selected", "true")
    expect(page.locator("#model-named")).to_contain_text("named D-gone-kicad")
    page.keyboard.press("Escape")
    problem.locator(".problem-add-model").click()
    expect(page.locator("#model-tab-file")).to_have_attribute("aria-selected", "true")
    page.locator("#model-file").set_input_files({"name": "gone.lib", "mimeType": "text/plain",
        "buffer": b".model D1N4148X D(IS=2.52n RS=.568 N=1.752)\n"})  # fmt: skip
    expect(page.locator("#model-id")).to_have_value("D-gone-kicad")
    page.locator("#model-check").click()
    expect(page.locator("#model-result")).not_to_be_empty()
    page.locator("#model-add").click()
    page.locator('#model-added [data-answer="ok"]').click()
    page.keyboard.press("Escape")
    expect(page.locator('#problems-body [data-rule="model-missing"]')).to_have_count(0)
    saved = page.request.get(f"{base_url}api/circuits/gone-one").json()["circuit"]
    assert {p["model"] for p in saved["parts"] if p["type"] == "diode"} == {"D-gone-kicad"}
    browser_errors[:] = [e for e in browser_errors if "status of 422" not in e]  # refused types


def test_add_an_op_amp(page: Page, base_url: str, browser_errors: list[str]) -> None:
    """9c: an op-amp .subckt: its pins pre-filled in the usual order beside the maker's
    comment; swapped inputs refused as a wrong pin order; put right, it's added as a dual."""
    lib = Path(__file__).parents[1] / "fixtures" / "models" / "TL072_TI_1989.lib"  # TI's file
    open_circuit(page, base_url)
    menu(page, "tools-menu", "menu-add-model")
    page.locator("#model-file").set_input_files(
        {"name": "tl072.lib", "mimeType": "text/plain", "buffer": lib.read_bytes()}
    )
    expect(page.locator("#model-card option")).to_have_text(["TL072 (.subckt, 5 nodes)"])
    expect(page.locator("#model-types .model-type-name")).to_have_text(["Op-amp", "MOSFET"])
    expect(page.locator('#model-types [data-type="mosfet"] .model-verdict')).to_contain_text(
        "✗ Refused: Held off"
    )  # checked as a MOSFET too (K2c)
    expect(page.locator("#model-polarity")).to_be_hidden()
    expect(page.locator(".model-comment")).to_contain_text("NON-INVERTING INPUT")
    expect(page.locator("#model-pin-0")).to_have_value("+")
    expect(page.locator("#model-pin-4")).to_have_value("out")
    page.locator("#model-id").fill("TL072-ui")
    page.locator("#model-pin-0").select_option("-")
    page.locator("#model-pin-1").select_option("+")
    page.locator("#model-check").click()
    expect(page.locator("#model-error")).to_contain_text("pin order is probably wrong")
    browser_errors[:] = [e for e in browser_errors if "status of 422" not in e]  # the refusal
    page.locator("#model-pin-0").select_option("+")
    page.locator("#model-pin-1").select_option("-")
    page.locator("#model-channels").select_option("2")
    page.locator("#model-check").click()
    expect(page.locator("#model-result")).to_contain_text("Output as a buffer")
    page.locator("#model-add").click()
    expect(page.locator("#model-added")).to_contain_text("Added TL072-ui")
    page.locator('#model-added [data-answer="ok"]').click()  # the summary (D-507)
    browser_errors[:] = [
        e for e in browser_errors if "status of 422" not in e
    ]  # refused types (K2c)


def test_add_a_mosfet_subcircuit(page: Page, base_url: str, browser_errors: list[str]) -> None:
    """D-441, D-442: a MOSFET .subckt: its nodes folded under a line (drain, gate, source
    from the maker's comment), its channel from its inner card, its package read from the
    comment; a wrong order refused and the rows opened; put right, it's added. A thermal
    five-node one starts as a P-channel MOSFET with its extra nodes not connected, and with
    no package said, Add asks for one."""
    lib = Path(__file__).parents[1] / "fixtures" / "models" / "mosfets_own.lib"
    open_circuit(page, base_url)
    menu(page, "tools-menu", "menu-add-model")
    page.locator("#model-file").set_input_files(
        {"name": "m.lib", "mimeType": "text/plain", "buffer": lib.read_bytes()}
    )
    expect(page.locator("#model-card option")).to_have_text(
        [
            "NFET1 (NMOS)",
            "PFET1 (PMOS)",
            "ACME7000 (.subckt, 3 nodes)",
            "ACME250 (.subckt, 5 nodes)",
        ]
    )
    expect(page.locator("#model-package")).to_have_value("")  # NFET1's file doesn't say
    page.locator("#model-card").select_option("ACME250")
    expect(page.locator("#model-types .model-type-name")).to_have_text(["MOSFET", "Op-amp"])
    expect(page.locator("#model-polarity")).to_have_value("p")
    expect(page.locator("#model-channels")).to_be_hidden()
    expect(page.locator("#model-pins summary")).to_have_text(
        "Nodes: d D, g G, s S, tj not connected, tcase not connected (change)"
    )
    page.locator("#model-check").click()
    expect(page.locator("#model-result")).to_contain_text("On-resistance")
    page.locator("#model-add").click()  # no package said: asked for one
    expect(page.locator("#model-error")).to_contain_text("Choose its package")
    page.locator('#model-types input[value="opamp"]').check()  # the rows follow it, unfolded
    expect(page.locator("#model-pin-4")).to_have_value("out")
    expect(page.locator("#model-polarity")).to_be_hidden()
    expect(page.locator("#model-package")).to_be_hidden()
    page.locator("#model-card").select_option("ACME7000")
    expect(page.locator("#model-polarity")).to_have_value("n")
    expect(page.locator("#model-package")).to_have_value("TO-92 (SGD)")
    expect(page.locator("#model-package-said")).to_contain_text("TO-92 (SGD)")
    page.locator("#model-pins summary").click()
    expect(page.locator("#model-pin-0")).to_have_value("D")
    page.locator("#model-pin-0").select_option("S")
    page.locator("#model-pin-2").select_option("D")
    page.locator("#model-pins summary").click()  # folded again: a refusal opens it
    page.locator("#model-check").click()
    expect(page.locator("#model-error")).to_contain_text("pin order is probably wrong")
    expect(page.locator("#model-pin-0")).to_be_visible()
    browser_errors[:] = [e for e in browser_errors if "status of 422" not in e]  # the refusal
    page.locator("#model-pin-0").select_option("D")
    page.locator("#model-pin-2").select_option("S")
    page.locator("#model-check").click()
    expect(page.locator("#model-result")).to_contain_text("On-resistance")
    page.locator("#model-add").click()
    expect(page.locator("#model-added")).to_contain_text("Added ACME7000")
    page.locator('#model-added [data-answer="ok"]').click()  # the summary (D-507)
    browser_errors[:] = [
        e for e in browser_errors if "status of 422" not in e
    ]  # refused types (K2c)


def test_add_a_transistor_ota_and_inverter_subcircuit(
    page: Page, base_url: str, browser_errors: list[str]
) -> None:
    """D-501: a wrapped transistor offered only as one, NPN or PNP from its inner card, its
    nodes folded as its TERMINALS line says; checked and added. An OTA numbered by its
    chip's pins starts as a dual; a CMOS inverter asks neither type nor package size."""
    lib = Path(__file__).parents[1] / "fixtures" / "models" / "subckts_own.lib"
    open_circuit(page, base_url)
    menu(page, "tools-menu", "menu-add-model")
    page.locator("#model-file").set_input_files(
        {"name": "s.lib", "mimeType": "text/plain", "buffer": lib.read_bytes()}
    )
    page.locator("#model-card").select_option("ACME125")
    expect(page.locator("#model-type")).to_contain_text("Transistor (BJT)")  # one: no choice
    expect(page.locator("#model-polarity option")).to_have_text(["NPN", "PNP"])
    expect(page.locator("#model-polarity")).to_have_value("p")
    expect(page.locator("#model-pins summary")).to_have_text("Nodes: 1 E, 2 B, 3 C (change)")
    expect(page.locator("#model-channels")).to_be_hidden()
    page.locator("#model-card").select_option("AC109_ZX")
    expect(page.locator("#model-polarity")).to_have_value("n")
    page.locator("#model-check").click()
    expect(page.locator("#model-result")).to_contain_text("VBE(on)")
    page.locator("#model-add").click()
    expect(page.locator("#model-added")).to_contain_text("Added AC109_ZX")
    page.locator('#model-added [data-answer="ok"]').click()  # the summary (D-507)
    # back to the file's cards: the added one marked, the next not added picked (D-507)
    expect(page.locator('#model-card option[value="AC109_ZX"]')).to_contain_text(
        "added as AC109_ZX"
    )
    expect(page.locator("#model-card")).not_to_have_value("AC109_ZX")
    page.locator("#model-card").select_option("LM13700/ACME")
    expect(page.locator("#model-types .model-type-name").first).to_contain_text("OTA")
    expect(page.locator("#model-channels option")).to_have_text(["one (a single)", "two (a dual)"])
    expect(page.locator("#model-channels")).to_have_value("2")
    expect(page.locator("#model-pin-1")).to_have_value("dbias")
    page.locator("#model-card").select_option("CD4069UBX")
    expect(page.locator("#model-types .model-type-name").first).to_contain_text("CMOS inverter")
    expect(page.locator("#model-channels")).to_be_hidden()
    expect(page.locator("#model-polarity")).to_be_hidden()
    expect(page.locator("#model-pin-3")).to_have_value("V-")
    browser_errors[:] = [
        e for e in browser_errors if "status of 422" not in e
    ]  # refused types (K2c)


def test_add_a_triode(page: Page, base_url: str, browser_errors: list[str]) -> None:
    """D-481: a triode .subckt offered as a triode first, its nodes folded, its socket, its
    family's check point and the caveat naming it; empty ratings say which rules go
    silent; a wrong order refused and the rows opened; the starved readings shown apart;
    added, it's in the tube's model list."""
    lib = Path(__file__).parents[1] / "fixtures" / "models" / "triodes_own.lib"
    open_circuit(page, base_url)
    menu(page, "tools-menu", "menu-add-model")
    page.locator("#model-file").set_input_files(
        {"name": "t.lib", "mimeType": "text/plain", "buffer": lib.read_bytes()}
    )
    page.locator("#model-card").select_option("A12AU7")
    expect(page.locator("#model-types .model-type-name").nth(0)).to_contain_text("Triode")
    expect(page.locator("#model-types .model-type-name").nth(1)).to_have_text("MOSFET")
    expect(page.locator("#model-pins summary")).to_have_text("Nodes: A P, G G, K K (change)")
    expect(page.locator("#model-va")).to_have_value("250")
    expect(page.locator("#model-vgk")).to_have_value("-8.5")  # a 12AU7's sheet point
    expect(page.locator("#model-caveat")).to_contain_text("trust it from 250 V up")
    expect(page.locator("#model-unchecked")).to_contain_text("triode-heater-cathode")
    page.locator("#model-va-max").fill("330")
    expect(page.locator("#model-unchecked")).not_to_contain_text("plate voltage)")
    page.locator("#model-va2").fill("100")
    page.locator("#model-vgk2").fill("0")
    expect(page.locator("#model-caveat")).to_contain_text("trust it from 100 V up")
    page.locator("#model-pins summary").click()
    page.locator("#model-pin-0").select_option("K")
    page.locator("#model-pin-2").select_option("P")
    page.locator("#model-pins summary").click()  # folded again: a refusal opens it
    page.locator("#model-check").click()
    expect(page.locator("#model-error")).to_contain_text("node order is probably wrong")
    expect(page.locator("#model-pin-0")).to_be_visible()
    browser_errors[:] = [e for e in browser_errors if "status of 422" not in e]  # the refusal
    page.locator("#model-pin-0").select_option("P")
    page.locator("#model-pin-2").select_option("K")
    page.locator("#model-check").click()
    expect(page.locator("#model-result")).to_contain_text("Amplification factor")
    expect(page.locator("#model-result")).to_contain_text("plate 100 V, grid 0 V")
    expect(page.locator("#model-starved")).to_contain_text("plate 9 V, grid 0 V")
    page.locator("#model-add").click()
    expect(page.locator("#model-added")).to_contain_text("Added A12AU7")
    page.locator('#model-added [data-answer="ok"]').click()  # the summary (D-507)
    models = page.evaluate("fetch('api/models').then((r) => r.json())")
    assert "A12AU7" in models["triode"]
    browser_errors[:] = [
        e for e in browser_errors if "status of 422" not in e
    ]  # refused types (K2c)


def test_add_a_model_says_what_it_takes(
    page: Page, base_url: str, browser_errors: list[str]
) -> None:
    """D-485: the dialog names the kinds it takes (what each needs is in the guide); a file of
    only a pentode is refused saying so; the guide link opens Adding a model."""
    open_circuit(page, base_url)
    menu(page, "tools-menu", "menu-add-model")
    expect(page.locator("#model-kinds")).to_contain_text(
        "Takes: diode, LED, transistor (BJT), JFET, MOSFET, op-amp, triode, OTA, CMOS inverter."
    )
    pentode = ".SUBCKT 6550 1 2 3 4 ; P G1 C G2 (PENTODE)\nR1 1 3 1G\n.ENDS\n"
    page.locator("#model-file").set_input_files(
        {"name": "6550.lib", "mimeType": "text/plain", "buffer": pentode.encode()}
    )
    expect(page.locator("#model-error")).to_contain_text(
        "6550, a pentode's 4-node .subckt (Add a model takes triodes only)"
    )
    browser_errors[:] = [e for e in browser_errors if "status of 422" not in e]  # the refusal
    page.locator("#model-guide").click()
    frame = page.frame_locator("#manual .manual-frame")
    expect(frame.locator("h2#adding-a-model")).to_be_visible()
    # the guide opens over Add a model, and closing it goes back there (the user, 2026-12-11)
    page.locator("#manual .sheet-close").click()
    expect(page.locator("#manual")).to_have_count(0)
    expect(page.locator("#new-model")).to_be_visible()
    expect(page.locator("#model-error")).to_contain_text("6550")


@pytest.fixture
def collection(ui_settings: Settings) -> Iterator[None]:
    """A small KiCad-Spice-Library kept, as if downloaded (D-497): a transistor card we
    don't have and one we do; gone again after the test."""
    top = f"KiCad-Spice-Library-{COMMIT}"
    lib = (".model 2N3904 NPN(IS=1E-14 VAF=100 BF=300 IKF=0.4)\n"
           ".model BC109C NPN(IS=1E-14 VAF=100 BF=400 IKF=0.2)\n")  # fmt: skip
    community_models.download(ui_settings.cache_dir, quiet, github(body=tarball(
        {f"{top}/Models/Transistor/BJT/BJT.lib": lib.encode()})))  # fmt: skip
    yield
    shutil.rmtree(community_models.root(ui_settings.cache_dir))


def test_add_a_model_from_the_kicad_spice_library(
    page: Page, base_url: str, collection: None, browser_errors: list[str]
) -> None:
    """K2c: the collection is a tab of its own; a card picked opens its page in the tab,
    checked as the one type its card names (no choice); Back returns to the results as
    they were. A part we have says so, and Compare with ours opens the comparison (D-499);
    Use ours goes back saying nothing was imported."""
    page.route("**/api/models/community/newer", lambda r: r.fulfill(json={"newer": False}))
    open_circuit(page, base_url)
    menu(page, "tools-menu", "menu-add-model")
    expect(page.locator("#model-tab-file")).to_have_attribute("aria-selected", "true")
    expect(page.locator("#community-find")).to_be_hidden()
    page.locator("#model-tab-kicad").click()
    expect(page.locator("#model-file")).to_be_hidden()
    page.locator("#community-find").fill("bc109")
    page.locator('.community-card[data-card="BC109C"]').click()
    expect(page.locator("#community-find")).to_be_hidden()
    expect(page.locator("#community-card-head")).to_contain_text("Transistor/BJT/BJT.lib · NPN")
    expect(page.locator("#model-card")).to_be_hidden()  # the card picked, alone
    expect(page.locator("#model-type")).to_contain_text(
        "Transistor (BJT) · ✓ Checks pass", timeout=SIM_WAIT
    )
    expect(page.locator("#model-types [type=radio]")).to_have_count(0)
    expect(page.locator("#model-result")).to_contain_text("hFE")
    expect(page.locator("#model-add")).to_be_enabled()
    expect(page.locator("#model-id")).to_have_value("BC109C-kicad")
    page.locator("#model-back").click()
    expect(page.locator("#community-find")).to_have_value("bc109")
    expect(page.locator('.community-card[data-card="BC109C"]')).to_be_visible()
    expect(page.locator("#model-form")).to_be_hidden()
    page.locator("#community-find").fill("2n3904")
    page.locator('.community-card[data-card="2N3904"]').click()
    expect(page.locator("#community-ours-said")).to_contain_text("We have our own 2N3904")
    page.locator("#community-compare-open").click()
    expect(page.locator("#community-compare #compare-rows table")).to_be_visible(timeout=60_000)
    page.locator("#compare-use-ours").click()
    expect(page.locator("#model-use-ours")).to_have_text(
        "Nothing imported: our 2N3904 is in every Model list already."
    )
    expect(page.locator("#community-find")).to_be_visible()
    # D-507: added, its summary over the sheet; OK goes back to the list, the card marked
    page.locator("#community-find").fill("bc109")
    page.locator('.community-card[data-card="BC109C"]').click()
    expect(page.locator("#model-add")).to_be_enabled(timeout=SIM_WAIT)
    page.locator("#model-id").fill("BC109C-ui-added")
    page.locator("#model-add").click()
    added = page.locator("#model-added")
    expect(added).to_contain_text("Added BC109C-ui-added", timeout=SIM_WAIT)
    expect(added).to_contain_text("Transistor (BJT)")
    expect(added.locator("table")).to_contain_text("hFE")
    added.locator('[data-answer="ok"]').click()
    expect(added).to_have_count(0)
    expect(page.locator("#community-find")).to_be_focused()
    tag = page.locator('.community-card[data-card="BC109C"] .community-added')
    expect(tag).to_have_text("added (BC109C-ui-added)")
    page.locator("#model-tab-file").click()  # the other tab: the form empty again
    expect(page.locator("#model-from-file #model-form")).to_have_count(1)
    expect(page.locator("#model-card")).to_be_hidden()
    browser_errors[:] = [e for e in browser_errors if "status of 422" not in e]


def test_parts_and_datasheets_searches_the_kicad_spice_library(
    page: Page, base_url: str, collection: None
) -> None:
    """K3: the parts list's *Not here?* opens Add a model's own search of the collection
    (one module, D-498), on its tab, with what was typed in Find."""
    page.route("**/api/models/community/newer", lambda r: r.fulfill(json={"newer": False}))
    open_circuit(page, base_url)
    menu(page, "tools-menu", "menu-parts")
    page.locator("#parts-search").fill("bc109")
    page.locator("#parts-kicad").click()
    expect(page.locator("#parts-datasheets")).to_have_count(0)
    expect(page.locator("#model-tab-kicad")).to_have_attribute("aria-selected", "true")
    expect(page.locator("#community-find")).to_have_value("bc109")
    expect(page.locator("#community-find")).to_be_focused()
    page.locator('.community-card[data-card="BC109C"]').click()
    expect(page.locator("#model-id")).to_have_value("BC109C-kicad")


@pytest.fixture
def local_github(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    """GitHub's two addresses served from this machine (D-497): the commit and the small
    tarball the unit tests use; nothing touches the network."""
    answers = {"/commit": commit_json(COMMIT), f"/tarball/{COMMIT}": GOOD}

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            body = answers.get(self.path)
            self.send_response(200 if body else 404)
            self.end_headers()
            self.wfile.write(body or b"")

        def log_message(self, *_: Any) -> None:
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    at = f"http://127.0.0.1:{server.server_port}"
    monkeypatch.setattr(community_models, "GITHUB", community_models.Source(
        commit_url=f"{at}/commit", tarball_url=at + "/tarball/{commit}"))  # fmt: skip
    yield
    server.shutdown()


def test_the_kicad_spice_library_downloads_and_is_removed(
    page: Page, base_url: str, ui_settings: Settings, local_github: None
) -> None:
    """K1, through the browser (D-497): Download fetches, unpacks and indexes the
    collection with its progress, *Up to date* against the commit served; the search then
    finds its cards; Remove gives the Download button back."""
    open_circuit(page, base_url)
    menu(page, "tools-menu", "menu-add-model")
    page.locator("#model-tab-kicad").click()
    page.locator("#community-download").click()
    expect(page.locator("#community-downloaded")).to_contain_text("3 models", timeout=30000)
    expect(page.locator("#community-newer")).to_have_text("Up to date")
    expect(page.locator("#community-update")).to_be_hidden()
    page.locator("#community-find").fill("1n41")
    expect(page.locator('.community-card[data-card="1N4148"]')).to_be_visible()
    page.locator("#community-remove").click()
    expect(page.locator("#community-download")).to_be_visible()
    expect(page.locator("#community-find")).to_have_count(0)
    assert community_models.downloaded(ui_settings.cache_dir) is None


def test_add_a_model_is_one_height_with_its_buttons_at_the_foot(
    page: Page, base_url: str, collection: None
) -> None:
    """D-504: Add a model keeps one height on both tabs, empty, with a list and with a
    card, its buttons always at the foot: Check again and Add greyed with no card, Back on
    the KiCad tab only (greyed on the list, live on a card's page)."""
    page.route("**/api/models/community/newer", lambda r: r.fulfill(json={"newer": False}))
    page.set_viewport_size({"width": 1280, "height": 1000})
    open_circuit(page, base_url)
    menu(page, "tools-menu", "menu-add-model")
    box, foot = page.locator("#new-model"), page.locator("#new-model > .sheet-foot")
    check, add, back = (page.locator(f"#model-{b}") for b in ("check", "add", "back"))
    boxes = {}

    def seen(name: str) -> None:
        boxes[name] = box.bounding_box()
        sheet, under = boxes[name], foot.bounding_box()
        assert (
            sheet
            and under
            and under["y"] + under["height"] == pytest.approx(sheet["y"] + sheet["height"], abs=1.5)
        ), name  # the foot at the bottom

    expect(check).to_be_disabled()
    expect(add).to_be_disabled()
    expect(back).to_be_hidden()  # not on From a file at all
    seen("file, empty")
    lib = Path(__file__).parents[1] / "fixtures" / "models" / "subckts_own.lib"
    page.locator("#model-file").set_input_files(
        {"name": "s.lib", "mimeType": "text/plain", "buffer": lib.read_bytes()}
    )
    expect(page.locator("#model-card")).to_be_visible()
    expect(check).to_be_enabled()
    expect(back).to_be_hidden()
    seen("file, a card")
    page.locator("#model-tab-kicad").click()
    expect(back).to_be_visible()
    expect(back).to_be_disabled()
    expect(check).to_be_disabled()
    expect(add).to_be_disabled()
    seen("kicad, empty")
    page.locator("#community-find").fill("bc")
    expect(page.locator(".community-card")).not_to_have_count(0)
    seen("kicad, a list")
    page.locator('.community-card[data-card="BC109C"]').click()
    expect(page.locator("#model-add")).to_be_enabled(timeout=SIM_WAIT)
    expect(back).to_be_enabled()
    expect(check).to_be_enabled()
    seen("kicad, a card")
    back.click()
    expect(back).to_be_disabled()
    expect(add).to_be_disabled()
    assert len({(round(b["y"]), round(b["height"])) for b in boxes.values() if b}) == 1, boxes
    assert boxes["file, empty"] and boxes["file, empty"]["height"] == pytest.approx(636, abs=1)


def test_action_buttons_stay_in_view_as_a_form_scrolls(page: Page, base_url: str) -> None:
    """A short window: Add a model's buttons sit in the sheet's foot, under the scrolling
    body, and a part form's Cancel and Apply stick to its foot as it scrolls."""
    page.set_viewport_size({"width": 1280, "height": 420})
    open_circuit(page, base_url)
    page.locator('g.part[data-ref="IC1A"]').dblclick()  # the TS808's op-amp: a long form
    form = page.locator("form.popup")
    assert form.evaluate("f => f.scrollHeight > f.clientHeight")  # it scrolls here
    buttons = form.locator(".popup-buttons")
    for scrolled in (0, 40):
        form.evaluate(f"f => f.scrollTop = {scrolled}")
        box, inside = buttons.bounding_box(), form.bounding_box()
        assert box and inside and box["y"] + box["height"] <= inside["y"] + inside["height"] + 1
    page.keyboard.press("Escape")
    menu(page, "tools-menu", "menu-add-model")
    lib = Path(__file__).parents[1] / "fixtures" / "models" / "TL072_TI_1989.lib"
    page.locator("#model-file").set_input_files(
        {"name": "tl072.lib", "mimeType": "text/plain", "buffer": lib.read_bytes()}
    )
    expect(page.locator("#new-model > .sheet-foot #model-add")).to_be_in_viewport()
    body = page.locator("#new-model .sheet-body")
    assert body.evaluate("b => b.scrollHeight > b.clientHeight")


def test_guide_pages_change_without_reloading(page: Page, base_url: str) -> None:
    """D-300: a page picked in the guide's list replaces only the page and the list, so the
    guide doesn't flash; the picked link stays where it was on screen (the first page's
    sections above it fold away); its own page's link goes to the top without reloading; and
    Back and Forward still work."""
    page.set_viewport_size({"width": 1200, "height": 400})
    page.goto(f"{base_url}manual/")
    page.evaluate("window.stayed = true")
    link = page.locator("#manual-pages a", has_text="Formulas")
    link.scroll_into_view_if_needed()
    top = link.evaluate("a => a.getBoundingClientRect().top")
    link.click()
    expect(page.locator("main h1")).to_have_text("Formulas")
    expect(page).to_have_url(re.compile(r"/manual/formulas$"))
    expect(page).to_have_title(re.compile(r"^Formulas"))
    expect(page.locator("#manual-pages a[aria-current='page']")).to_have_text("Formulas")
    expect(page.locator("#manual-pages a.part", has_text="Voltage divider")).to_be_visible()
    assert page.evaluate("window.stayed") is True
    current = page.locator("#manual-pages a[aria-current='page']")
    assert current.evaluate("a => a.getBoundingClientRect().top") == pytest.approx(top, abs=1)
    page.locator("#manual-pages a.part", has_text="Voltage divider").click()
    expect(page.locator("#voltage-divider")).to_be_in_viewport()
    current.click()  # the page it's on: back to its top, still no reload
    expect(page.locator("main h1")).to_be_in_viewport()
    assert page.evaluate("window.stayed") is True
    page.go_back()  # the top of Formulas, then its Voltage divider
    expect(page.locator("#voltage-divider")).to_be_in_viewport()
    page.go_back()
    page.go_back()
    expect(page.locator("main h1")).to_have_text("Solum Builder guide")
    page.go_forward()
    expect(page.locator("main h1")).to_have_text("Formulas")
    assert page.evaluate("window.stayed") is True


def test_help_documentation_shows_no_blank_frame_while_the_guide_loads(
    page: Page, base_url: str
) -> None:
    """Until the guide's page has drawn, its frame is hidden: an empty frame is painted
    white over a dark theme, a flash on every opening (D-333)."""
    held: list[Route] = []
    page.route("**/manual/", lambda route: held.append(route))
    page.goto(base_url)
    page.locator("#help-menu").click()
    page.locator("#menu-documentation").click()
    frame = page.locator("#manual iframe")
    expect(frame).to_be_attached()
    page.wait_for_timeout(300)  # the frame is there, its page not yet
    assert held
    assert frame.evaluate("f => getComputedStyle(f).visibility") == "hidden"
    held[0].continue_()
    expect(page.frame_locator("#manual iframe").locator("main h1")).to_have_text(
        "Solum Builder guide"
    )
    expect(frame).to_be_visible()


def test_help_documentation_opens_the_guide_with_search(page: Page, base_url: str) -> None:
    """D-290: Help → Documentation shows the guide's pages in a large window: the page
    list, a search by section, links between pages; Help → Formulas opens on that page;
    Escape closes it, from inside the page too."""
    page.goto(base_url)
    page.locator("#help-menu").click()
    page.locator("#menu-documentation").click()
    guide = page.frame_locator("#manual iframe")
    expect(guide.locator("main h1")).to_have_text("Solum Builder guide")
    expect(guide.locator("#manual-pages a[aria-current='page']")).to_have_text(
        "Solum Builder guide"
    )
    guide.locator("#manual-search").fill("divider")
    # the Formulas section (Tools' Calculators section names it too, D-320)
    result = guide.locator("#manual-results a", has_text="Formulas \u203a Voltage divider")
    expect(result.locator(".where")).to_have_text("Formulas \u203a Voltage divider")
    expect(guide.locator("#manual-pages")).to_be_hidden()
    result.click()
    expect(guide.locator("main h1")).to_have_text("Formulas")
    expect(guide.locator("#voltage-divider")).to_be_in_viewport()
    expect(guide.locator("#manual-pages a.part", has_text="LED resistor")).to_be_visible()
    guide.locator("#manual-search").fill("zzzz")
    expect(guide.locator("#manual-results .empty")).to_have_text(
        "Nothing in the guide matches that."
    )
    # the page it is on, in a tab of its own: an icon with a tooltip, no "tab" in words (D-312)
    pop_out = page.locator("#manual-pop-out")
    expect(pop_out).to_have_text("")
    expect(pop_out.locator("svg")).to_be_visible()
    expect(pop_out).to_have_attribute("title", "Open this page in its own tab or window")
    expect(pop_out).to_have_attribute("aria-label", "Open this page in its own tab or window")
    with page.context.expect_page() as tab:
        page.locator("#manual-pop-out").click()
    assert tab.value.url.endswith("/manual/formulas#voltage-divider")
    tab.value.close()
    guide.locator("main h1").click()
    page.keyboard.press("Escape")  # pressed inside the guide's page
    expect(page.locator("#manual")).to_have_count(0)
    page.locator("#help-menu").click()
    page.locator("#menu-formulas").click()
    expect(page.frame_locator("#manual iframe").locator("main h1")).to_have_text("Formulas")
    page.locator("#manual .sheet-close").click()
    expect(page.locator("#manual")).to_have_count(0)
    page.locator("#help-menu").click()
    page.locator("#menu-tubes").click()  # D-463: the tubes primer, as Formulas
    expect(page.frame_locator("#manual iframe").locator("main h1")).to_have_text("Tubes in pedals")
    page.locator("#manual .sheet-close").click()


def kept_settings(page: Page, base_url: str) -> Any:
    return page.request.get(f"{base_url}api/settings").json()


def test_settings_theme(page: Page, base_url: str) -> None:
    """D-303, D-310, D-311: File → Settings… puts a theme on at once; the server keeps it
    and sends the next visit's page with it on (the app's and the guide's), for any
    browser; View no longer has Theme…."""
    open_circuit(page, base_url)
    background = "() => getComputedStyle(document.body).backgroundColor"
    solum = page.evaluate(background)
    page.locator("#view-menu").click()
    expect(page.locator("#menu-reset-panes")).to_be_visible()
    expect(page.locator("#menu-theme")).to_have_count(0)
    page.keyboard.press("Escape")
    menu(page, "file-menu", "menu-settings")
    theme = page.locator("#settings")
    expect(theme.locator(".theme-option")).to_have_count(3)
    expect(theme.locator('[data-theme-id="solum"]')).to_have_attribute("aria-pressed", "true")
    with page.expect_response(lambda r: r.url.endswith("api/settings") and r.request.method == "PUT"):  # fmt: skip
        theme.locator('[data-theme-id="light"]').click()
    expect(page.locator("html")).to_have_attribute("data-theme", "light")
    assert page.evaluate(background) == "rgb(244, 245, 247)"  # --surface-0, light
    expect(page.locator("header img.logo")).to_have_css(
        "content",
        'url("http://'
        + base_url.split("//")[1]
        + 'assets/brand/solum-logo-currentcolor-outlined.svg")',
    )
    page.keyboard.press("Escape")
    expect(theme).to_have_count(0)
    assert kept_settings(page, base_url)["preferences"]["solum.theme"] == "light"
    # the next visit arrives light, from the server: nothing of it is in this browser
    assert page.evaluate("localStorage.getItem('solum.theme')") is None
    assert '<html data-theme="light"' in page.request.get(base_url).text()
    reload_kept(page)
    assert page.evaluate("document.documentElement.dataset.theme") == "light"
    page.goto(base_url + "manual/")
    expect(page.locator("html")).to_have_attribute("data-theme", "light")
    # back to Solum: the attribute goes and nothing is kept
    open_circuit(page, base_url)
    menu(page, "file-menu", "menu-settings")
    with page.expect_response(lambda r: r.url.endswith("api/settings") and r.request.method == "PUT"):  # fmt: skip
        page.locator('#settings [data-theme-id="solum"]').click()
    expect(page.locator("html")).not_to_have_attribute("data-theme", "light")
    assert page.evaluate(background) == solum
    assert "solum.theme" not in kept_settings(page, base_url)["preferences"]


def test_settings_folders_and_cache_size(page: Page, base_url: str, ui_settings: Settings) -> None:
    """D-310: Settings shows the two folders (changed in `.env` here: only the Mac app's
    launcher lets them move) and the cache; a new largest size holds at once, is still
    there after a reload, and a bad one is refused in plain English."""
    open_circuit(page, base_url)
    menu(page, "file-menu", "menu-settings")
    sheet = page.locator("#settings")
    expect(sheet.locator("#settings-data-dir .settings-path")).to_have_text(
        str(ui_settings.data_dir.resolve())
    )
    expect(sheet.locator("#settings-data-dir .settings-how")).to_have_text(
        "To change it, set DATA_DIR (in .env or the environment), then restart."
    )
    expect(sheet.locator(".settings-host")).to_have_count(0)  # not in a container
    expect(sheet.locator("#settings-cache-dir .settings-path")).to_have_text(
        str(ui_settings.cache_dir.resolve())
    )
    expect(sheet.locator("#settings-cache-dir .settings-how")).to_contain_text("CACHE_DIR")
    size = sheet.locator("#settings-cache-size")
    expect(size).to_have_value("2")
    expect(sheet.locator("#settings-cache-used")).to_have_text(
        re.compile(r"^Using \d+ MB of 2\.0 GB now\.$")
    )
    size.fill("0")
    size.press("Enter")
    expect(sheet.locator(".error")).to_have_text("The largest cache size must be more than 0.")
    assert kept_settings(page, base_url)["cache_max_gb"] == 2
    size.fill("1.5")
    size.press("Enter")
    expect(sheet.locator("#settings-cache-used")).to_contain_text("of 1.5 GB now.")
    expect(sheet.locator(".error")).to_be_hidden()
    assert kept_settings(page, base_url)["cache_max_gb"] == 1.5  # no restart
    page.reload()
    wait_for_update(page, 0)
    menu(page, "file-menu", "menu-settings")
    expect(page.locator("#settings-cache-size")).to_have_value("1.5")


def test_a_browsers_old_preferences_are_carried_over_once(
    page: Page, base_url: str, ui_settings: Settings
) -> None:
    """D-311: a browser that chose a theme and a pane order before they moved to the
    server keeps them: the first visit starts in its theme (no flash) and hands them over;
    what stays in the browser is left alone."""
    page.goto(base_url)  # the page's origin, to fill its storage as an older version left it
    page.evaluate(
        """() => {
          localStorage.setItem("solum.theme", '"dark"');
          localStorage.setItem("solum.autorun", "1");
          localStorage.setItem("solum.panes.open", '{"panel-scope": false}');
          localStorage.setItem("solum.capTypes", "1");
        }"""
    )
    (ui_settings.data_dir / SETTINGS_FILE).unlink()
    with page.expect_response(lambda r: r.url.endswith("api/settings") and r.request.method == "PUT"):  # fmt: skip
        page.reload()
    # on from the first paint: the early script ran before any module
    expect(page.locator("html")).to_have_attribute("data-theme", "dark")
    expect(page.locator("#autorun")).to_be_checked()
    assert page.eval_on_selector("#panel-scope", "(d) => d.open") is False
    page.wait_for_function("!document.documentElement.hasAttribute('data-saving')")
    kept = kept_settings(page, base_url)["preferences"]
    assert (kept["solum.theme"], kept["solum.autorun"]) == ("dark", 1)
    assert kept["solum.panes.open"]["panel-scope"] is False
    page.wait_for_function("localStorage.getItem('solum.theme') === null")
    assert '<html data-theme="dark"' in page.request.get(base_url).text()
    left = page.evaluate("Object.keys(localStorage)")
    assert "solum.capTypes" in left  # the browser's own: stays
    assert not {"solum.theme", "solum.autorun", "solum.panes", "solum.panes.open"} & set(left)
    # from now on they are the server's: a browser's stale copy changes nothing
    page.evaluate("localStorage.setItem('solum.theme', '\"light\"')")
    page.reload()
    assert page.evaluate("document.documentElement.dataset.theme") == "dark"
    assert page.evaluate("localStorage.getItem('solum.theme')") is None


def test_calculators(page: Page, base_url: str, browser_errors: list[str]) -> None:
    """Tools → Calculators… (D-319, D-320): one window, a picker, each calculator asked of
    the server as you type, the last one used opening again."""
    open_circuit(page, base_url)
    menu(page, "tools-menu", "menu-calculators")
    pick = page.locator("#calc-pick")
    expect(pick).to_have_value("filter")

    # Filter, with the user's example: 1 µF into 100 kΩ, then 10 µF
    page.locator("#filter-r").fill("100k")
    page.locator("#filter-c").fill("1u")
    result = page.locator("#filter-result")
    expect(result.locator(".filter-answer h3")).to_have_text(["100k and 1µ: 1.59 Hz"])
    expect(result).to_contain_text("1 / (2 × π × 100 kΩ × 1 µF) = 1.59 Hz")
    expect(result).to_contain_text("the whole guitar passes")
    page.locator("#filter-c2").fill("10u")
    expect(page.locator("#filter-change")).to_contain_text("The corner moves 10 times lower")
    page.locator("#filter-c").fill("47x")
    expect(page.locator("#calc-filter .error")).to_contain_text("Couldn't read the value")

    # the same calculator from the corner: 100 Hz into 1M wants 1.59 nF, so 1n5
    page.locator("#filter-c2").fill("")
    expect(page.locator("#filter-series")).to_be_hidden()
    page.locator("#filter-freq").fill("100")
    expect(page.locator("#calc-filter .error")).to_contain_text("leave the third blank")
    expect(page.locator("#filter-series")).to_be_visible()
    page.locator("#filter-r").fill("1M")
    page.locator("#filter-c").fill("")
    expect(page.locator("#filter-found")).to_have_text("1.59 nF: use 1n5 (E12)")
    expect(result).to_contain_text("106 Hz, +6.1 %")

    # Ohm's law (D-421): 9 V and 2 mA want 4k5, between 3k9 and 4k7
    pick.select_option("ohms")
    page.locator("#ohms-v").fill("9")
    page.locator("#ohms-i").fill("2m")
    expect(page.locator("#ohms-answer")).to_have_text("4.5 kΩ")
    expect(page.locator("#ohms-standard tbody tr").nth(0)).to_contain_text("3k9")
    expect(page.locator("#ohms-standard thead")).to_have_text(
        "ResistorCurrentPowerCurrent vs asked"
    )
    expect(page.locator("#ohms-quarter")).to_have_text(
        "18 mW in the resistor: fine for a ¼ W resistor."
    )
    page.locator("#ohms-r").fill("4k7")
    expect(page.locator("#calc-ohms .error")).to_contain_text("leave the third blank")
    expect(page.locator("#ohms-series")).to_be_hidden()

    # Voltage divider: 9 V, 10k and 10k, then a 100k load
    pick.select_option("divider")
    expect(page.locator("#div-supply")).to_have_value("9")
    page.locator("#div-r1").fill("10k")
    page.locator("#div-r2").fill("10k")
    expect(page.locator("#div-middle")).to_have_text("The middle: 4.5 V")
    page.locator("#div-load").fill("100k")
    expect(page.locator("#div-sag")).to_have_text(
        "The load pulls the middle down 4.8 %, from 4.5 V to 4.29 V."
    )

    # Parallel and series: 10k and 22k; 6k5 from E12 parts
    pick.select_option("combine")
    page.locator("#comb-values").fill("10k, 22k")
    expect(page.locator("#combine-result")).to_contain_text("6.88 kΩ")
    page.locator("#comb-target").fill("6k5")
    expect(page.locator("#comb-make tr").nth(1)).to_contain_text("4k7 and 1k8 in series")

    # Decibels, either way
    pick.select_option("db")
    page.locator("#db-db").fill("20")
    expect(page.locator("#db-times")).to_have_value("10")
    page.locator("#db-volts").fill("300m")
    expect(page.locator("#db-out")).to_have_text("300 mV in, 3 V out")
    page.locator("#db-times").fill("2")
    expect(page.locator("#db-db")).to_have_value("+6.0")

    # Miller capacitance: the 12AX7's capacitances filled from its card (D-463)
    pick.select_option("miller")
    page.locator("#miller-part").select_option("12AX7")
    expect(page.locator("#miller-across")).to_have_value("1p7")
    expect(page.locator("#miller-common")).to_have_value("1p6")
    page.locator("#miller-gain").fill("48")
    expect(page.locator("#miller-answer")).to_have_text("At the input: 84.9 pF")
    page.locator("#miller-source").fill("705k")
    expect(page.locator("#miller-corner")).to_have_text("Treble cut from 2.66 kHz")

    assert all("422" in e for e in browser_errors)
    browser_errors.clear()
    # the last calculator used opens again
    page.keyboard.press("Escape")
    menu(page, "tools-menu", "menu-calculators")
    expect(pick).to_have_value("miller")


FILL_THE_LARGEST = (
    ("#filter-c", "22n"),
    ("#filter-freq", "720"),
    ("#filter-r2", "10k"),
    ("#filter-c2", "1u"),
)
MEASURE_CALCULATORS = """() => { const b = document.querySelector('#calculators .sheet-body');
  const r = document.querySelector('#calculators').getBoundingClientRect();
  return {top: r.top, bottom: r.bottom, height: r.height,
          wider: b.scrollWidth - b.clientWidth, taller: b.scrollHeight - b.clientHeight}; }"""


def test_the_calculators_window_grows_downwards(page: Page, base_url: str) -> None:
    """Tools → Calculators… (D-361): the window is as tall as the calculator picked, its top
    staying put as it grows; the largest, the filter worked from its corner with Compare
    with filled in, fits without a scroll on a tall enough screen, and nothing scrolls
    sideways."""
    page.set_viewport_size({"width": 1280, "height": 1000})
    open_circuit(page, base_url)
    menu(page, "tools-menu", "menu-calculators")
    for field, value in FILL_THE_LARGEST:
        page.locator(field).fill(value)
    expect(page.locator("#filter-change")).to_be_visible()
    seen = {}
    for name in ("filter", "ohms", "divider", "combine", "db"):
        page.locator("#calc-pick").select_option(name)
        seen[name] = page.evaluate(MEASURE_CALCULATORS)
        assert (seen[name]["wider"], seen[name]["taller"]) == (0, 0), name
    assert len({round(m["top"]) for m in seen.values()}) == 1  # anchored at the top
    assert seen["db"]["height"] < seen["divider"]["height"] < seen["filter"]["height"]


def test_the_calculators_window_scrolls_only_on_a_short_screen(page: Page, base_url: str) -> None:
    """D-361: on a screen too short for the largest calculator the window fills it, and
    only then scrolls."""
    page.set_viewport_size({"width": 1280, "height": 700})
    open_circuit(page, base_url)
    menu(page, "tools-menu", "menu-calculators")
    for field, value in FILL_THE_LARGEST:
        page.locator(field).fill(value)
    expect(page.locator("#filter-change")).to_be_attached()
    m = page.evaluate(MEASURE_CALCULATORS)
    assert m["taller"] > 0 and m["wider"] == 0
    assert m["top"] == pytest.approx(16, abs=1) and m["bottom"] == pytest.approx(700 - 16, abs=1)


def test_a_calculator_taller_than_the_largest_scrolls(page: Page, base_url: str) -> None:
    """D-361: a calculator taller than today's largest stops at its height and scrolls,
    even on a screen with room for more."""
    page.set_viewport_size({"width": 1280, "height": 1200})
    open_circuit(page, base_url)
    menu(page, "tools-menu", "menu-calculators")
    expect(page.locator("#calc-filter")).to_be_visible()
    page.evaluate(
        "document.querySelector('#calc-filter').append(Object.assign(document.createElement('div'), {style: 'height: 900px'}))"
    )
    m = page.evaluate(MEASURE_CALCULATORS)
    assert m["height"] == pytest.approx(770, abs=1)
    assert m["taller"] > 0 and m["wider"] == 0


def test_pot_taper_sheet(page: Page, base_url: str, browser_errors: list[str]) -> None:
    """Help → Pot tapers (D-422): the swap form answers as typed, the swaps table starts
    folded, and both charts draw."""
    open_circuit(page, base_url)
    menu(page, "help-menu", "menu-pot-tapers")
    sheet = page.locator("#pot-tapers")
    expect(sheet.locator("#swap-resistor")).to_have_text("A 470k resistor, giving 242k")
    page.fill("#swap-wanted", "50k")
    expect(sheet.locator("#swap-answer")).to_contain_text("R = 1 / (1/50k − 1/500k) = 55k6")
    page.fill("#swap-wanted", "1M")
    expect(sheet.locator(".error")).to_contain_text("must be smaller than the pot's")
    browser_errors.clear()  # the refused value's 422, expected
    expect(sheet.locator("#pot-swaps")).not_to_be_visible()
    sheet.locator(".pot-swaps > summary").click()
    expect(sheet.locator("#pot-swaps tbody tr")).to_have_count(9)
    expect(sheet.locator(".taper-plot canvas")).to_have_count(2)


def test_loading_sheet(page: Page, base_url: str) -> None:
    """Help → Loading (D-424): its tables filled from the server and both charts drawn."""
    open_circuit(page, base_url)
    menu(page, "help-menu", "menu-loading")
    sheet = page.locator("#loading")
    expect(sheet.locator("#loading-ratios tbody tr")).to_have_count(5)
    expect(sheet.locator("#loading-dividers")).to_contain_text("4.29 V (5 % down)")
    expect(sheet.locator("#loading-outputs tbody tr")).to_have_count(3)
    expect(sheet.locator("#loading-guitar tbody tr")).to_have_count(3)
    expect(sheet.locator(".taper-plot canvas")).to_have_count(2)
    expect(sheet).to_contain_text("into the Fuzz Face")
