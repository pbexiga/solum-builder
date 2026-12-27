"""The update check (D-517): versions, the repository a build checks, once a day, silent
failures, and what the page is told. GitHub is faked; nothing goes online."""

import io
import json
import subprocess
import urllib.error
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import IO

import pytest

import solum
from solum import __version__, updates
from solum.config import load_settings
from solum.settings_file import SettingsFile
from solum.updates import Release, UpdateError, Updates

NOW = datetime(2026, 12, 19, 12, 0, tzinfo=UTC)


def answer(tag: str, url: str = "https://github.com/o/r/releases/tag/x") -> bytes:
    return json.dumps({"tag_name": tag, "html_url": url, "draft": False}).encode()


class Fake:
    """GitHub's answer to every fetch, and the URLs asked."""

    def __init__(self, body: bytes | Exception) -> None:
        self.body = body
        self.asked: list[str] = []

    def __call__(self, url: str, _timeout: float) -> IO[bytes]:
        self.asked.append(url)
        if isinstance(self.body, Exception):
            raise self.body
        return io.BytesIO(self.body)


def http(code: int) -> urllib.error.HTTPError:
    return urllib.error.HTTPError("https://x", code, "no", {}, None)  # type: ignore[arg-type]


class Clock:
    def __init__(self) -> None:
        self.at = NOW

    def __call__(self) -> datetime:
        return self.at


def make(
    tmp_path: Path,
    body: bytes | Exception,
    repo: str | None = "o/r",
    env: dict[str, str] | None = None,
    **settings: str,
) -> tuple[Updates, Fake, Clock]:
    fake, clock = Fake(body), Clock()
    s = load_settings({"DATA_DIR": str(tmp_path), **settings})
    return Updates(s, SettingsFile(tmp_path), repo, env or {}, fake, clock), fake, clock


def newer() -> str:
    major, minor, _patch = updates.version_of(__version__.removesuffix("-dev")) or (0, 0, 0)
    return f"{major}.{minor + 1}.0"


@pytest.mark.parametrize(
    ("text", "parsed"),
    [
        ("1.8.0", (1, 8, 0)),
        ("v1.10.2", (1, 10, 2)),
        (" v2.0.0\n", (2, 0, 0)),
        ("1.8", None),
        ("1.8.0-rc1", None),
        ("latest", None),
        ("", None),
    ],
)
def test_version_of(text: str, parsed: tuple[int, int, int] | None) -> None:
    assert updates.version_of(text) == parsed


def test_is_newer_compares_numbers_not_text() -> None:
    assert updates.is_newer("1.10.0", "1.9.0")
    assert updates.is_newer("v2.0.0", "1.99.99")
    assert not updates.is_newer("1.9.0", "1.10.0")
    assert not updates.is_newer("1.7.0", "1.7.0")
    assert not updates.is_newer("nonsense", "1.7.0")


@pytest.mark.parametrize(
    ("url", "repo"),
    [
        ("https://github.com/pbexiga/solum-builder.git", "pbexiga/solum-builder"),
        ("https://github.com/pbexiga/solum-builder", "pbexiga/solum-builder"),
        ("git@github.com:someone/solum-fork.git\n", "someone/solum-fork"),
        ("ssh://git@github.com/someone/solum.fork/", "someone/solum.fork"),
        ("https://gitlab.com/someone/solum-builder.git", None),
        ("/home/me/solum-builder", None),
        ("", None),
    ],
)
def test_repo_of_remote(url: str, repo: str | None) -> None:
    assert updates.repo_of_remote(url) == repo


def test_a_clone_checks_its_own_origin(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    (tmp_path / ".git").mkdir()
    asked: list[list[str]] = []
    origin = {"code": 0, "out": "git@github.com:someone/solum-fork.git\n"}

    def git(args: list[str], **_: object) -> subprocess.CompletedProcess[str]:
        asked.append(args)
        return subprocess.CompletedProcess(args, origin["code"], origin["out"], "")

    monkeypatch.setattr(subprocess, "run", git)
    assert updates.clone_repo(tmp_path) == "someone/solum-fork"
    assert asked == [["git", "-C", str(tmp_path), "remote", "get-url", "origin"]]
    origin.update(code=2, out="")  # no origin
    assert updates.clone_repo(tmp_path) is None


def test_no_git_no_check(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    (tmp_path / ".git").mkdir()

    def missing(*_: object, **__: object) -> None:
        raise FileNotFoundError("git")

    monkeypatch.setattr(subprocess, "run", missing)
    assert updates.clone_repo(tmp_path) is None


def test_not_a_clone_doesnt_check(tmp_path: Path) -> None:
    assert updates.clone_repo(tmp_path) is None


def test_the_release_run_repo_wins(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    build = type("Build", (), {"repo": "someone/solum-fork"})
    monkeypatch.setitem(__import__("sys").modules, "solum._build", build)
    monkeypatch.setattr(solum, "_build", build, raising=False)
    assert updates.built_repo() == "someone/solum-fork"
    assert updates.repository(tmp_path) == "someone/solum-fork"
    build.repo = "not a repo"  # type: ignore[attr-defined]
    assert updates.built_repo() is None


def test_kind() -> None:
    assert updates.kind_of(load_settings({"CAN_MOVE_FOLDERS": "1"})) == "mac"
    assert updates.kind_of(load_settings({"HOST_DATA_DIR": "/home/me/solum"})) == "container"
    assert updates.kind_of(load_settings({})) == "source"
    assert updates.kind_of(load_settings({}), built=True) == "container"  # `podman run` by hand
    assert updates.kind_of(load_settings({"CAN_MOVE_FOLDERS": "1"}), built=True) == "mac"


def test_latest_reads_the_release() -> None:
    fake = Fake(answer("v1.8.0", "https://github.com/o/r/releases/tag/v1.8.0"))
    found = updates.latest("https://api.github.com/repos/o/r", fake)
    assert found == Release("1.8.0", "https://github.com/o/r/releases/tag/v1.8.0")
    assert fake.asked == ["https://api.github.com/repos/o/r/releases/latest"]


HEX = "ab" * 32


def asset(name: str, digest: str | None = f"sha256:{HEX}", size: int = 123) -> dict[str, object]:
    return {"name": name, "browser_download_url": f"https://github.com/o/r/releases/download/v9.0.0/{name}",
            "size": size, **({"digest": digest} if digest else {})}  # fmt: skip


def test_the_mac_download_and_its_digest() -> None:
    """D-518: the release's `.dmg` by its name, with GitHub's SHA-256."""
    body = json.loads(answer("v9.0.0"))
    body["assets"] = [asset("Solum-Builder-9.0.0.dmg.sha256"), asset("Solum-Builder-9.0.0.dmg")]
    found = updates.latest("https://x", Fake(json.dumps(body).encode()))
    assert found is not None
    assert found.dmg and found.dmg.endswith("/Solum-Builder-9.0.0.dmg")
    assert (found.sha256, found.size) == (HEX, 123)


@pytest.mark.parametrize(
    "assets",
    [
        [],
        [asset("Solum-Builder-8.0.0.dmg")],  # another version's
        [asset("Solum-Builder-9.0.0.dmg", digest=None)],  # older releases have no digest
        [asset("Solum-Builder-9.0.0.dmg", digest="md5:abc")],
        "not a list",
    ],
)
def test_no_mac_download_without_its_digest(assets: object) -> None:
    body = {**json.loads(answer("v9.0.0")), "assets": assets}
    found = updates.latest("https://x", Fake(json.dumps(body).encode()))
    assert found is not None and found.dmg is None and found.sha256 is None


def test_the_download_is_kept_with_the_release(tmp_path: Path) -> None:
    body = {**json.loads(answer(newer())), "assets": [asset(f"Solum-Builder-{newer()}.dmg")]}
    check, _fake, _clock = make(tmp_path, json.dumps(body).encode())
    check.choose(check=True)
    shown = check.when_due()["newer"]
    assert shown["version"] == newer() and shown["sha256"] == HEX
    kept = updates.offered(SettingsFile(tmp_path).load().updates or {})
    assert kept is not None and kept.sha256 == HEX


NOTES = """## What's new

**Before you update**
- Nothing to do.

**Fixed**
- Stray lines. See [the guide](https://github.com/o/r/blob/main/docs/guide/updating.md).

## The Mac app (Apple Silicon, macOS 14 or later)

1. Download it.
"""


@pytest.mark.parametrize(
    ("body", "section"),
    [
        (
            NOTES,
            "**Before you update**\n- Nothing to do.\n\n**Fixed**\n- Stray lines. See [the guide](https://github.com/o/r/blob/main/docs/guide/updating.md).",
        ),
        (
            "# What\u2019s New\nA\n### Small\nB\n# Install\nC",
            "A\n### Small\nB",
        ),  # its level ends it; deeper headings are in it
        ("### What's new ###\r\nA\r\n## Next\r\nB", "A"),
        ("## What's new\n```\n## not a heading\n```\n## Next", "```\n## not a heading\n```"),
        ("Just some words about the release.", None),  # no What's new heading
        ("## Changes\n- A", None),
        ("## What's new\n\n## The Mac app", None),  # an empty section
        ("**What's new**\n- A", None),  # bold, not a heading
        ("", None),
        (None, None),
        ("## What's new\n" + "x" * 20_001, None),  # too long: the link is enough
    ],
)
def test_whats_new_is_the_notes_section(body: object, section: str | None) -> None:
    """D-525: only a section headed What's new; anything written another way, nothing."""
    assert updates.whats_new(body) == section


def test_the_notes_as_html_fetch_nothing_and_open_outside() -> None:
    html = updates.notes_html(
        "- **Fixed** [page](https://x.org/a) [here](#top) [js](javascript:alert(1))\n"
        "- ![a picture](https://x.org/p.png) <script>alert(1)</script>"
    )
    assert "<strong>Fixed</strong>" in html
    assert '<a href="https://x.org/a" target="_blank" rel="noopener noreferrer">page</a>' in html
    assert "<a>here</a>" in html and 'href="javascript' not in html
    assert "<img" not in html and "a picture" in html
    assert "<script>" not in html and "&lt;script&gt;" in html


def test_the_notes_are_kept_and_shown_as_html(tmp_path: Path) -> None:
    body = {**json.loads(answer(newer())), "body": NOTES}
    check, _fake, _clock = make(tmp_path, json.dumps(body).encode())
    check.choose(check=True)
    shown = check.when_due()["newer"]
    assert "notes" not in shown
    assert shown["notes_html"].startswith("<p><strong>Before you update</strong></p>")
    assert "Download it" not in shown["notes_html"]
    kept = updates.offered(SettingsFile(tmp_path).load().updates or {})
    assert kept is not None and kept.notes and kept.notes.startswith("**Before you update**")


def test_no_notes_no_html(tmp_path: Path) -> None:
    check, _fake, _clock = make(tmp_path, answer(newer()))
    check.choose(check=True)
    assert check.when_due()["newer"]["notes_html"] is None


def test_asking_again_replaces_the_kept_release(tmp_path: Path) -> None:
    """D-518: *Update and restart* asks again, so a `.dmg` rebuilt since the last check
    is checked against its new digest, not the kept one."""
    name = f"Solum-Builder-{newer()}.dmg"
    kept = SettingsFile(tmp_path)
    old = {**json.loads(answer(newer())), "assets": [asset(name, f"sha256:{'0' * 64}")]}
    updates.refresh(kept, "http://x", Fake(json.dumps(old).encode()))
    fresh = {**json.loads(answer(newer())), "assets": [asset(name)]}
    updates.refresh(kept, "http://x", Fake(json.dumps(fresh).encode()))
    found = updates.offered(kept.load().updates or {})
    assert found is not None and found.sha256 == HEX


def test_no_answer_keeps_what_was_kept(tmp_path: Path) -> None:
    kept = SettingsFile(tmp_path)
    updates.refresh(kept, "http://x", Fake(answer(newer())))
    with pytest.raises(UpdateError):
        updates.refresh(kept, "http://x", Fake(OSError("down")))
    found = updates.offered(kept.load().updates or {})
    assert found is not None and found.version == newer()


def test_no_release_is_nothing_newer() -> None:
    assert updates.latest("x", Fake(http(404))) is None  # a fork with no releases
    assert updates.latest("x", Fake(answer("nightly"))) is None


@pytest.mark.parametrize(
    "failure",
    [
        http(403),
        http(500),
        urllib.error.URLError("offline"),
        TimeoutError(),
        b"not json",
        b'{"name": "no tag"}',
        b"[1, 2]",
    ],
)
def test_a_failure_says_so(failure: bytes | Exception) -> None:
    with pytest.raises(UpdateError, match="Couldn't reach GitHub"):
        updates.latest("x", Fake(failure))


def test_due_once_a_day() -> None:
    assert updates.due(None, NOW)
    assert not updates.due((NOW - timedelta(hours=23)).isoformat(), NOW)
    assert updates.due((NOW - timedelta(hours=24)).isoformat(), NOW)
    assert updates.due((NOW + timedelta(hours=1)).isoformat(), NOW)  # the clock went back
    assert updates.due("garbled", NOW)
    assert updates.due("2026-12-19T12:00:00", NOW)  # no time zone: not ours


def test_nothing_goes_online_before_the_user_agrees(tmp_path: Path) -> None:
    up, fake, _ = make(tmp_path, answer(newer()))
    view = up.when_due()
    assert fake.asked == []
    assert view == {"available": True, "check": None, "kind": "source", "current": __version__,
                    "newer": None, "dismissed": False}  # fmt: skip
    up.choose(check=False)
    assert up.when_due()["check"] is False
    assert fake.asked == []


def test_checks_once_a_day_when_agreed(tmp_path: Path) -> None:
    up, fake, clock = make(tmp_path, answer(newer()))
    up.choose(check=True)
    view = up.when_due()
    assert view["newer"]["version"] == newer()
    up.when_due()
    assert len(fake.asked) == 1  # kept for the day
    clock.at += timedelta(days=1)
    up.when_due()
    assert len(fake.asked) == 2


def test_a_failed_check_is_silent_and_waits_a_day(tmp_path: Path) -> None:
    up, fake, clock = make(tmp_path, urllib.error.URLError("offline"))
    up.choose(check=True)
    assert up.when_due()["newer"] is None
    up.when_due()
    assert len(fake.asked) == 1
    clock.at += timedelta(days=1, seconds=1)
    up.when_due()
    assert len(fake.asked) == 2


def test_the_running_version_or_older_isnt_offered(tmp_path: Path) -> None:
    up, _, _ = make(tmp_path, answer(__version__))
    up.choose(check=True)
    assert up.when_due()["newer"] is None


def test_dismissed_until_the_next_version(tmp_path: Path) -> None:
    up, fake, clock = make(tmp_path, answer(newer()))
    up.choose(check=True)
    up.when_due()
    assert up.choose(dismissed=newer())["dismissed"] is True
    major, minor, _ = updates.version_of(newer()) or (0, 0, 0)
    fake.body = answer(f"{major}.{minor + 1}.0")
    clock.at += timedelta(days=1)
    view = up.when_due()
    assert view["newer"]["version"] == f"{major}.{minor + 1}.0"
    assert view["dismissed"] is False


def test_a_bad_dismissal_is_refused(tmp_path: Path) -> None:
    up, _, _ = make(tmp_path, answer(newer()))
    with pytest.raises(UpdateError, match="version number"):
        up.choose(dismissed="soon")


def test_check_by_hand_works_with_the_setting_off(tmp_path: Path) -> None:
    up, fake, _ = make(tmp_path, answer(newer()))
    up.choose(check=False)
    assert up.now()["newer"]["version"] == newer()
    fake.body = urllib.error.URLError("offline")
    with pytest.raises(UpdateError, match="Couldn't reach GitHub"):
        up.now()


def test_a_build_without_a_repo_never_checks(tmp_path: Path) -> None:
    up, fake, _ = make(tmp_path, answer(newer()), repo=None)
    up.choose(check=True)
    assert up.when_due()["available"] is False
    with pytest.raises(UpdateError, match="wasn't made by a release run"):
        up.now()
    assert fake.asked == []


def test_the_api_can_be_pointed_elsewhere(tmp_path: Path) -> None:
    up, fake, _ = make(tmp_path, answer(newer()), env={"SOLUM_UPDATE_API": "http://127.0.0.1:9/x"})
    up.now()
    assert fake.asked == ["http://127.0.0.1:9/x/releases/latest"]


def test_the_state_survives_a_restart(tmp_path: Path) -> None:
    up, _, _ = make(tmp_path, answer(newer()), HOST_DATA_DIR="/srv/solum")
    up.choose(check=True)
    up.when_due()
    again, fake, _ = make(tmp_path, answer(newer()), HOST_DATA_DIR="/srv/solum")
    view = again.when_due()
    assert fake.asked == []
    assert view["kind"] == "container"
    assert view["newer"]["version"] == newer()


def test_a_dev_build_is_offered_the_version_it_leads_to_and_no_older() -> None:
    assert updates.is_newer("2.0.0", "2.0.0-dev")
    assert updates.is_newer("v2.0.1", "2.0.0-dev")
    assert not updates.is_newer("1.9.3", "2.0.0-dev")
    assert not updates.is_newer("2.0.0-dev", "2.0.0-dev")
