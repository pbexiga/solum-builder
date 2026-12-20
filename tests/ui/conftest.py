"""UI test fixtures: the real app on a free port (real ngspice, temporary cache) and a
headless Chromium page (`UI_BROWSER=firefox` for Firefox, which isn't in the
image). Runs with `make accept`."""

import contextlib
import itertools
import json
import os
import shutil
import time
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

import pytest
from playwright.sync_api import Browser, FloatRect, Locator, Page, expect, sync_playwright
from playwright.sync_api import Error as PlaywrightError

from solum.api.serving import serving
from solum.config import Settings, load_settings
from solum.settings_file import SETTINGS_FILE

REPO = Path(__file__).parents[2]


@pytest.fixture(scope="session")
def ui_settings(tmp_path_factory: pytest.TempPathFactory) -> Settings:
    """Where the test server keeps things: temporary folders."""
    tmp = tmp_path_factory.mktemp("ui")
    # a user model that no circuit using it as a latch can solve (D-345): Add a model's own
    # check refuses it, so it goes in the models folder before the server reads that
    models = tmp / "data" / "models" / "bjt"
    models.mkdir(parents=True)
    for f in (REPO / "tests" / "fixtures" / "rule-models" / "bjt").glob("TESTSTUCK.*"):
        shutil.copy(f, models / f.name)
    return load_settings(
        {
            "CACHE_DIR": str(tmp / "cache"),
            "DATA_DIR": str(tmp / "data"),
            "WEB_DIR": str(REPO / "web"),
            "LIBRARY_DIR": str(REPO / "library"),
        }
    )


@pytest.fixture(autouse=True)
def _no_kept_settings(ui_settings: Settings) -> None:
    """Each test starts as a first visit: the preferences are the server's (D-311), so
    without this one test's theme and pane order would be the next one's. The update
    question is answered No (D-517): it would cover the page wherever a build checks
    (`tests/ui/test_updates.py` gives the page its own answers)."""
    (ui_settings.data_dir / SETTINGS_FILE).write_text('{"updates": {"check": false}}')


@pytest.fixture(scope="session")
def base_url(ui_settings: Settings) -> Iterator[str]:
    with serving(ui_settings) as url:
        yield url


IPV6_ADDRESSES = Path("/proc/net/if_inet6")
TENTATIVE = 0x40  # IFA_F_TENTATIVE: an address Linux hasn't finished checking (DAD)


def settle_network(limit: float = 5.0) -> None:
    """Wait (at most `limit` s) until no IPv6 address is tentative (D-342). A container's
    link-local address settles a second or two after it starts; Chromium takes that for a
    network change and fails every request then in flight (net::ERR_NETWORK_CHANGED), so
    the first page a test worker loads failed about one time in four. No-op off Linux."""
    end = time.monotonic() + limit
    while IPV6_ADDRESSES.exists() and time.monotonic() < end:
        flags = [int(line.split()[4], 16) for line in IPV6_ADDRESSES.read_text().splitlines()]
        if not any(f & TENTATIVE for f in flags):
            return
        time.sleep(0.05)


@pytest.fixture(scope="session")
def browser() -> Iterator[Browser]:
    settle_network()
    with sync_playwright() as p:
        b = getattr(p, os.environ.get("UI_BROWSER", "chromium")).launch()
        yield b
        b.close()


@pytest.fixture
def browser_errors() -> list[str]:
    """Errors the page logged; a test that expects one clears this list."""
    return []


@pytest.fixture
def page(browser: Browser, browser_errors: list[str]) -> Iterator[Page]:
    page = browser.new_page(viewport={"width": 1600, "height": 1000})
    page.on("pageerror", lambda e: browser_errors.append(str(e)))
    page.on("console", lambda m: browser_errors.append(m.text) if m.type == "error" else None)
    yield page
    settle_preferences(page)
    page.close()
    assert browser_errors == [], f"Browser errors: {browser_errors}"


def settle_preferences(page: Page, timeout: float = 5_000) -> None:
    """Wait until no preference is on its way to the server (`<html data-saving>`, D-311)
    before the page closes. Closing sends what's waiting with keepalive, so it could land
    after the next test has deleted the settings file (`_no_kept_settings`) and that test
    would start with this one's Flip, pane folds and Board settings: the Board view tests
    failed so, now and then, under the parallel run."""
    with contextlib.suppress(PlaywrightError):  # closed already, or never one of ours
        page.wait_for_function(
            "!document.documentElement.hasAttribute('data-saving')", timeout=timeout
        )


@pytest.fixture
def half_drawn(page: Page, browser_errors: list[str]) -> Iterator[list[str]]:
    """For tests that draw step by step: a half-drawn circuit can't be simulated, so its
    runs are refused (422, "Can't simulate yet: ...") and the browser logs each one.
    Collects the refusals' messages; at the end checks they are only that, and drops the
    logged 422s."""
    refused: list[str] = []
    page.on("response", lambda r: refused.append(r.json()["message"]) if r.status == 422 else None)
    yield refused
    assert all(m.startswith("Can't simulate yet:") for m in refused), set(refused)
    browser_errors[:] = [e for e in browser_errors if "status of 422" not in e]


def updates(page: Page) -> int:
    return int(page.evaluate("Number(document.body.dataset.updates || 0)"))


def wait_for_update(page: Page, after: int, timeout: float = 15_000) -> None:
    """Wait until the app has finished a run newer than `after`, and the Bias & headroom
    pane its measuring (it fills in after the run, D-106, which moves the panes below)."""
    page.wait_for_function(
        f"Number(document.body.dataset.updates || 0) > {after}"
        " && document.body.dataset.busy === 'false'"
        " && !document.getElementById('stages-body')?.dataset.loading",
        timeout=timeout,
    )


def open_circuit(
    page: Page, base_url: str, circuit_id: str = "ts808", timeout: float = 15_000
) -> None:
    page.goto(f"{base_url}#{circuit_id}")
    wait_for_update(page, 0, timeout)


def reload_kept(page: Page) -> None:
    """Reload once the preferences just changed have reached the server (D-311): the page
    marks `<html data-saving>` while one is on its way."""
    page.wait_for_function("!document.documentElement.hasAttribute('data-saving')")
    page.reload()


_saves = itertools.count(1)


def open_fixture(
    page: Page, base_url: str, name: str, edit: Callable[[dict[str, Any]], None] | None = None
) -> None:
    """Save `tests/fixtures/circuits/<name>.json` as a new circuit and open it; `edit`
    changes the file's data first (a rail's voltage)."""
    page.goto(base_url)
    circuit = json.loads((REPO / "tests" / "fixtures" / "circuits" / f"{name}.json").read_text())
    if edit:
        edit(circuit)
    made = {"circuit": circuit, "name": f"{name} {next(_saves)}"}  # a name is saved once
    saved = page.request.post(f"{base_url}api/circuits", data=made)
    open_circuit(page, base_url, "circuit/" + saved.json()["circuit"]["id"])


def steady_box(page: Page, locator: Locator, tries: int = 50) -> FloatRect:
    """Where `locator` is drawn, once it stays put: after an edit or a run the page may draw
    it again (more than once), so an element found visible can be gone or moved before it's
    measured. Measured every 50 ms until two in a row agree (D-523)."""
    was = None
    for _ in range(tries):
        expect(locator).to_be_visible()
        box = locator.bounding_box()
        if box and box == was:
            return box
        was = box
        page.wait_for_timeout(50)
    raise AssertionError(f"{locator} never stayed drawn long enough to measure")


def to_screen(page: Page, x: float, y: float) -> tuple[float, float]:
    """Page pixels for a schematic point (through the SVG's current pan and zoom)."""
    sx, sy = page.evaluate(
        """([x, y]) => {
          const svg = document.getElementById('schematic');
          const p = new DOMPoint(x, y).matrixTransform(svg.getScreenCTM());
          return [p.x, p.y];
        }""",
        [x, y],
    )
    return float(sx), float(sy)


def part_pos(page: Page, ref: str) -> tuple[float, float]:
    """A part's position (its symbol's centre) in schematic units."""
    transform = page.locator(f'g.part[data-ref="{ref}"]').get_attribute("transform") or ""
    x, y = transform.split("(", 1)[1].split(")", 1)[0].split()
    return float(x), float(y)


def click_part(page: Page, ref: str) -> None:
    """Click a part's body (not a pin) and wait for its view."""
    before = updates(page)
    page.mouse.click(*to_screen(page, *part_pos(page, ref)))
    wait_for_update(page, before)


@pytest.fixture
def js(page: Page, base_url: str) -> Page:
    """The app page, for importing its DOM-free modules."""
    page.goto(base_url)
    return page


def run(page: Page, body: str, arg: Any = None) -> Any:
    """Evaluate an async function body with `m(name)` importing a web module."""
    return page.evaluate(
        f"async (arg) => {{ const m = (name) => import('/' + name); {body} }}", arg
    )


def info_text(page: Page, pane: str) -> str:
    """Open a pane's ⓘ (D-109), read its pop-up and close it again (Esc)."""
    page.locator(f"#{pane} > summary .info-button").click()
    pop = page.locator(".info-pop:not([hidden])")
    expect(pop).to_have_count(1)
    text = pop.inner_text()
    page.keyboard.press("Escape")
    expect(pop).to_have_count(0)
    return text
