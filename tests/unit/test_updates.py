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
    major, minor, _patch = updates.version_of(__version__) or (0, 0, 0)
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
