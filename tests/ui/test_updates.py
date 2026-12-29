"""Check for updates in the browser (D-517): the first-run question, the line at the
bottom right, Update…'s steps for each kind, About's button and Settings' setting. The
server's answers are given by the test (`solum/updates.py` is unit-tested), so nothing
goes online."""

import json
from typing import Any

import pytest
from playwright.sync_api import Page, Route, expect

from tests.ui.conftest import open_circuit, wait_for_update
from tests.ui.test_editor import menu

pytestmark = pytest.mark.ui

NEWER = {"version": "9.0.0", "url": "https://github.com/o/r/releases/tag/v9.0.0"}


def view(**over: Any) -> dict[str, Any]:
    return {"available": True, "check": True, "kind": "container", "current": "1.7.0",
            "newer": None, "dismissed": False, **over}  # fmt: skip


class Server:
    """`/api/updates` as the test says, and what the page sent."""

    def __init__(
        self, page: Page, state: dict[str, Any], checked: dict[str, Any] | None = None
    ) -> None:
        self.state, self.checked = state, checked
        self.sent: list[dict[str, Any]] = []
        page.route("**/api/updates", self.updates)
        page.route("**/api/updates/check", self.check)

    def updates(self, route: Route) -> None:
        if route.request.method == "PUT":
            change = json.loads(route.request.post_data or "{}")
            self.sent.append(change)
            if "check" in change:
                self.state["check"] = change["check"]
            if "dismissed" in change:
                self.state["dismissed"] = True
        route.fulfill(json=self.state)

    def check(self, route: Route) -> None:
        if self.checked is None:
            route.fulfill(
                status=422,
                json={"message": "Couldn't reach GitHub to check for updates. Try again later."},
            )
        else:
            route.fulfill(json=self.checked)


def test_first_run_asks_once(page: Page, base_url: str) -> None:
    server = Server(page, view(check=None, newer=None))
    open_circuit(page, base_url)
    question = page.locator("#update-question")
    expect(question).to_contain_text(
        "Check GitHub once a day for a newer Solum Builder? You can change this in Settings."
    )
    question.locator("[data-answer='true']").click()
    expect(question).to_be_hidden()
    assert server.sent == [{"check": True}]
    page.reload()
    wait_for_update(page, 0)
    page.wait_for_timeout(500)
    expect(page.locator("#update-question")).to_have_count(0)  # answered


def test_no_question_in_a_build_that_doesnt_check(page: Page, base_url: str) -> None:
    Server(page, view(available=False, check=None))
    open_circuit(page, base_url)
    page.wait_for_timeout(500)
    expect(page.locator("#update-question")).to_have_count(0)
    expect(page.locator("#update-line")).to_be_hidden()


@pytest.mark.parametrize(
    ("kind", "commands"),
    [
        (
            "container",
            [
                "docker compose pull && docker compose up -d",
                "podman compose pull && podman compose up -d",
            ],
        ),
        ("source", ["git pull\npip install -c requirements.txt -e .\nsolum serve"]),
        ("mac", []),
    ],
)
def test_the_line_and_the_steps(page: Page, base_url: str, kind: str, commands: list[str]) -> None:
    server = Server(page, view(kind=kind, newer=NEWER))
    open_circuit(page, base_url)
    line = page.locator("#update-line")
    expect(line).to_be_visible()
    expect(line).to_contain_text("Solum Builder 9.0.0 is out.")
    expect(line.get_by_role("link", name="What's new ↗")).to_have_attribute("href", NEWER["url"])
    box = line.bounding_box()
    size = page.viewport_size
    assert (
        box
        and size
        and box["x"] + box["width"] > size["width"] - 20
        and box["y"] + box["height"] > size["height"] - 20
    )
    label = "Update…" if kind == "mac" else "How to update…"  # only the Mac app installs it
    expect(page.locator("#update-steps-open")).to_have_text(label)
    page.locator("#update-steps-open").click()
    steps = page.locator("#update-steps")
    expect(steps).to_contain_text("Update to 9.0.0")
    expect(steps.locator(".update-installed")).to_have_text("Installed version: 1.7.0")
    expect(steps.get_by_role("link", name="What's new ↗")).to_have_attribute("href", NEWER["url"])
    expect(steps.locator(".update-command")).to_have_text(commands)
    if kind == "container":
        expect(steps.locator(".update-way h3")).to_have_text(["Docker", "Podman"])
    if kind == "mac":
        download = steps.get_by_role("link", name="Download 9.0.0 ↗")
        expect(download).to_have_attribute("href", NEWER["url"])
    steps.locator("#update-guide").click()
    expect(page.locator("#manual")).to_be_visible()
    page.locator("#manual .sheet-close").click()
    steps.locator(".sheet-close").click()
    line.locator(".update-line-close").click()
    expect(line).to_be_hidden()
    page.wait_for_timeout(300)  # the PUT is on its way
    page.reload()
    wait_for_update(page, 0)
    page.wait_for_timeout(500)
    expect(line).to_be_hidden()  # until the next version
    assert {"dismissed": "9.0.0"} in server.sent


# The Mac app's launcher as the page sees it (`window.pywebview.api`, D-518): its answers
# set by the test, what the page asked kept in `window.asked`.
LAUNCHER = """
window.asked = [];
window.pywebview = {api: {
  update_problem: async () => { asked.push("problem"); return window.problem ?? null; },
  start_update: async () => { asked.push("start"); window.at = 0; return window.stages[0]; },
  update_state: async () => window.stages[Math.min(++window.at, window.stages.length - 1)],
  set_unsaved: async () => {},
}};
"""
GOING = [
    {"stage": "downloading", "done": 0, "total": 200_000_000},
    {"stage": "downloading", "done": 100_000_000, "total": 200_000_000},
    {"stage": "installing"},
    {"stage": "restarting"},
]


def mac_steps(
    page: Page, base_url: str, stages: list[dict[str, Any]], problem: str | None = None
) -> Any:
    page.add_init_script(
        LAUNCHER + f"window.stages = {json.dumps(stages)}; window.problem = {json.dumps(problem)};"
    )
    Server(page, view(kind="mac", newer={**NEWER, "size": 200_000_000}))
    open_circuit(page, base_url)
    page.locator("#update-steps-open").click()
    return page.locator("#update-steps")


def test_the_mac_app_updates_and_restarts(page: Page, base_url: str) -> None:
    """D-518: *Update and restart*, its progress, then Restarting… (the launcher quits)."""
    steps = mac_steps(page, base_url, GOING)
    expect(steps).to_contain_text(
        "downloads 9.0.0 (about 200 MB), checks it against GitHub's checksum"
    )
    expect(steps.get_by_role("link", name="Download 9.0.0 ↗")).to_have_count(0)
    steps.locator("#update-install").click()
    expect(steps.locator(".update-progress")).to_have_text("Restarting…", timeout=10_000)
    expect(steps.locator("#update-install")).to_be_disabled()
    assert page.evaluate("window.asked") == ["problem", "start"]


def test_the_steps_show_whats_new(page: Page, base_url: str) -> None:
    """D-525: the release notes' What's new, as the server rendered it, above the steps;
    a link in it opens outside the app. Without notes, no box: the link is there either way."""
    link = '<a href="https://x.org/" target="_blank" rel="noopener noreferrer">More</a>'
    notes = f"<p><strong>Fixed</strong></p><ul><li>Lines. {link}</li></ul>"
    server = Server(page, view(newer={**NEWER, "notes_html": notes}))
    open_circuit(page, base_url)
    page.locator("#update-steps-open").click()
    box = page.locator("#update-steps #update-notes")
    expect(box).to_contain_text("Fixed")
    expect(box.locator("li")).to_have_text("Lines. More")
    expect(box.get_by_role("link", name="More")).to_have_attribute("target", "_blank")
    page.locator("#update-steps .sheet-close").click()
    server.state["newer"] = {**NEWER, "notes_html": None}
    page.reload()
    page.locator("#update-steps-open").click()
    expect(page.locator("#update-steps")).to_contain_text("What's new ↗")
    expect(page.locator("#update-notes")).to_have_count(0)


def test_a_refused_download_says_why_and_offers_the_page(page: Page, base_url: str) -> None:
    bad = "The download didn't match the checksum GitHub gives for it, so it wasn't installed."
    steps = mac_steps(page, base_url, [GOING[0], {"stage": "failed", "problem": bad}])
    steps.locator("#update-install").click()
    expect(steps.locator(".update-progress")).to_have_text(bad)
    expect(steps.get_by_role("link", name="Download 9.0.0 ↗")).to_have_attribute(
        "href", NEWER["url"]
    )
    expect(steps.locator("#update-install")).to_be_enabled()  # try again
    steps.locator("#update-install").click()  # fails again: still one Download link
    expect(steps.locator(".update-progress")).to_have_text(bad)
    expect(steps.get_by_role("link", name="Download 9.0.0 ↗")).to_have_count(1)


def test_a_copy_that_cant_replace_itself_offers_the_download(page: Page, base_url: str) -> None:
    why = "Solum Builder is running from its disk image, so it can't replace itself."
    steps = mac_steps(page, base_url, GOING, problem=why)
    expect(steps.locator(".update-problem")).to_have_text(why)
    expect(steps.locator("#update-install")).to_have_count(0)
    expect(steps.get_by_role("link", name="Download 9.0.0 ↗")).to_be_visible()


def test_about_checks_by_hand(page: Page, base_url: str, browser_errors: list[str]) -> None:
    server = Server(page, view(check=False), checked=None)
    open_circuit(page, base_url)
    menu(page, "help-menu", "menu-about")
    about = page.locator("#about")
    expect(about).to_contain_text(
        "To have Solum Builder check by itself, turn on Check for updates in File → Settings…"
    )
    expect(about.locator("#about-copyright")).to_contain_text("Pedro Miguel Bexiga")  # D-531
    about.locator("#about-check-updates").click()
    expect(about.locator("#about-update-result")).to_have_text(
        "Couldn't reach GitHub to check for updates. Try again later."
    )
    browser_errors.clear()  # the refused check's 422, as the page logs it
    server.checked = view(check=False)
    about.locator("#about-check-updates").click()
    expect(about.locator("#about-update-result")).to_have_text("Up to date")
    server.checked = view(check=False, newer=NEWER)
    about.locator("#about-check-updates").click()
    expect(about.locator("#about-update-result")).to_have_text("9.0.0 is out now! What's new ↗")
    expect(about.locator("#about-whats-new")).to_have_attribute("href", NEWER["url"])
    expect(page.locator("#update-line")).to_contain_text("Solum Builder 9.0.0 is out.")
    # D-525: the button is now the line's, its steps over About
    expect(about.locator("#about-check-updates")).to_have_count(0)
    about.locator("#about-update").click()
    expect(page.locator("#update-steps")).to_contain_text("docker compose pull")
    expect(about).to_be_attached()


def test_about_in_the_mac_app_updates(page: Page, base_url: str) -> None:
    """D-525: a newer version already found, About offers *Update…* without a check, and
    it opens *Update and restart* over About."""
    page.add_init_script(LAUNCHER + f"window.stages = {json.dumps(GOING)};")
    Server(page, view(kind="mac", newer={**NEWER, "size": 200_000_000}))
    open_circuit(page, base_url)
    menu(page, "help-menu", "menu-about")
    about = page.locator("#about")
    expect(about.locator("#about-update-result")).to_have_text("9.0.0 is out now! What's new ↗")
    expect(about.locator("#about-check-updates")).to_have_count(0)
    about.locator("#about-update").click()
    steps = page.locator("#update-steps")
    steps.locator("#update-install").click()
    expect(steps.locator(".update-progress")).to_have_text("Restarting…", timeout=10_000)
    expect(about).to_be_attached()


def test_settings_has_the_setting(page: Page, base_url: str) -> None:
    server = Server(page, view(check=True))
    open_circuit(page, base_url)
    menu(page, "file-menu", "menu-settings")
    box = page.locator("#settings-check-updates")
    expect(box).to_be_checked()
    box.uncheck()
    page.wait_for_timeout(300)  # the PUT is on its way
    assert server.sent[-1] == {"check": False}


def test_no_setting_or_button_in_a_build_that_doesnt_check(page: Page, base_url: str) -> None:
    Server(page, view(available=False))
    open_circuit(page, base_url)
    menu(page, "file-menu", "menu-settings")
    expect(page.locator("#settings")).to_be_visible()
    expect(page.locator("#settings-check-updates")).to_have_count(0)
    page.keyboard.press("Escape")
    menu(page, "help-menu", "menu-about")
    expect(page.locator("#about")).to_be_visible()
    expect(page.locator("#about-check-updates")).to_have_count(0)
