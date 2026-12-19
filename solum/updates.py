"""Whether a newer Solum Builder is out (D-517): one call to GitHub's `releases/latest` for
the repository this build came from, at most once a day and only once the user agreed;
any failure is silent. What it last found, and the user's answer, are kept in
`solum-settings.json` (`settings_file.py`) under `updates`.

Which repository is the builder's, never the code's: the release run writes
`solum/_build.py` (`repo = "<owner>/<name>"`, from `GITHUB_REPOSITORY`) into the image and
the Mac app; a clone checks its own GitHub `origin`; anything else doesn't check, so a fork
is never offered our builds, nor ours a fork's."""

import json
import re
import subprocess
import threading
import urllib.error
from collections.abc import Callable, Mapping
from dataclasses import asdict, dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any, Literal

from solum import __version__
from solum.community_models import Fetch, open_url
from solum.config import Settings
from solum.settings_file import SettingsFile

TIMEOUT = 10.0  # seconds: a check nobody waits for
EVERY = timedelta(days=1)
NOT_AVAILABLE = "This build doesn't check for updates: it wasn't made by a release run."
NO_ANSWER = "Couldn't reach GitHub to check for updates. Try again later."

Kind = Literal["mac", "container", "source"]
Clock = Callable[[], datetime]


class UpdateError(Exception):
    """A check that couldn't be made, in plain English (shown only when asked by hand)."""


@dataclass(frozen=True)
class Release:
    version: str  # X.Y.Z, no leading v
    url: str  # its page on GitHub, for What's new


def version_of(text: str) -> tuple[int, int, int] | None:
    """`v1.8.0` or `1.8.0` as numbers; None for anything else (a prerelease, a name)."""
    found = re.fullmatch(r"v?(\d+)\.(\d+)\.(\d+)", text.strip())
    return (int(found[1]), int(found[2]), int(found[3])) if found else None


def is_newer(version: str, current: str = __version__) -> bool:
    """Whether `version` comes after `current`, by numbers (`1.10.0` after `1.9.0`)."""
    new, now = version_of(version), version_of(current)
    return new is not None and now is not None and new > now


_GITHUB_REMOTE = re.compile(
    r"(?:https://github\.com/|git@github\.com:|ssh://git@github\.com/)"
    r"([A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+?)(?:\.git)?/?"
)


def repo_of_remote(url: str) -> str | None:
    """`owner/name` of a GitHub remote's URL (HTTPS or SSH); None for any other host."""
    found = _GITHUB_REMOTE.fullmatch(url.strip())
    return found[1] if found else None


def built_repo() -> str | None:
    """The repository the release run built in (`solum/_build.py`), if this is its build."""
    try:
        from solum import _build  # type: ignore[attr-defined,unused-ignore]
    except ImportError:
        return None
    repo = getattr(_build, "repo", None)
    return repo if isinstance(repo, str) and repo_of_remote(f"https://github.com/{repo}") else None


def clone_repo(root: Path) -> str | None:
    """A clone's GitHub `origin`, so a fork's clone checks the fork; None without git."""
    if not (root / ".git").exists():
        return None
    try:
        out = subprocess.run(["git", "-C", str(root), "remote", "get-url", "origin"],
                             capture_output=True, text=True, timeout=5, check=False)  # fmt: skip
    except (OSError, subprocess.SubprocessError):
        return None
    return repo_of_remote(out.stdout) if out.returncode == 0 else None


ROOT = Path(__file__).resolve().parent.parent  # a clone's top folder, when run from one


def repository(root: Path = ROOT) -> str | None:
    """The repository this build checks, or None: it doesn't check."""
    return built_repo() or clone_repo(root)


def kind_of(settings: Settings, built: bool = False) -> Kind:
    """Which steps Update… shows: the Mac app (its launcher's setting), a container (a
    release build that isn't the Mac app is the image; compose also sets `HOST_DATA_DIR`),
    or a run from source."""
    if settings.can_move_folders:
        return "mac"
    return "container" if built or settings.host_data_dir else "source"


def latest(api: str, fetch: Fetch = open_url) -> Release | None:
    """The newest published release (`<api>/releases/latest`: never a draft or a
    prerelease); None when there is none (GitHub answers 404). UpdateError otherwise."""
    try:
        with fetch(f"{api}/releases/latest", TIMEOUT) as body:
            answer = json.loads(body.read(2_000_000))
    except urllib.error.HTTPError as err:
        if err.code == 404:
            return None
        raise UpdateError(NO_ANSWER) from err
    except (OSError, ValueError) as err:  # URLError and timeouts are OSErrors
        raise UpdateError(NO_ANSWER) from err
    try:
        tag, url = answer["tag_name"], answer["html_url"]
    except (KeyError, TypeError) as err:
        raise UpdateError(NO_ANSWER) from err
    if not isinstance(tag, str) or not isinstance(url, str) or version_of(tag) is None:
        return None  # a tag that isn't a version: nothing we can offer
    return Release(version=tag.strip().removeprefix("v"), url=url)


def due(checked_at: str | None, now: datetime) -> bool:
    """Whether a day has passed since the last check (or the clock went back)."""
    try:
        then = datetime.fromisoformat(checked_at) if checked_at else None
    except ValueError:
        return True
    return then is None or then.tzinfo is None or not then <= now < then + EVERY


def _release(kept: object) -> Release | None:
    if (
        isinstance(kept, dict)
        and isinstance(kept.get("version"), str)
        and isinstance(kept.get("url"), str)
    ):
        return Release(version=kept["version"], url=kept["url"])
    return None


def _now() -> datetime:
    return datetime.now(UTC)


class Updates:
    """The check for one server: its state for the page, a check when one is due, a check
    by hand, and the user's choices. `repo` None: this build doesn't check."""

    def __init__(
        self,
        settings: Settings,
        kept: SettingsFile,
        repo: str | None,
        env: Mapping[str, str],
        fetch: Fetch | None = None,
        clock: Clock = _now,
    ) -> None:
        self.kind = kind_of(settings, built_repo() is not None)
        self.kept = kept
        self.repo = repo
        self.api = env.get("SOLUM_UPDATE_API") or f"https://api.github.com/repos/{repo}"
        self.fetch = fetch  # None: `open_url`, looked up when it fetches
        self.clock = clock
        self._checking = threading.Lock()

    def _saved(self) -> dict[str, Any]:
        return self.kept.load().updates or {}

    def view(self) -> dict[str, Any]:
        """What the page needs: whether this build checks, the user's answer (None: not
        asked yet), which steps to show, and a newer release unless dismissed."""
        saved = self._saved()
        found = _release(saved.get("latest"))
        newer = found if found and is_newer(found.version) else None
        check = saved.get("check")
        dismissed = newer is not None and saved.get("dismissed") == newer.version
        return {"available": self.repo is not None,
                "check": check if isinstance(check, bool) else None,
                "kind": self.kind, "current": __version__,
                "newer": asdict(newer) if newer else None, "dismissed": dismissed}  # fmt: skip

    def _check(self) -> None:
        found = latest(self.api, self.fetch or open_url)
        self.kept.change(updates={"checked_at": self.clock().isoformat(),
                                  "latest": asdict(found) if found else None})  # fmt: skip

    def when_due(self) -> dict[str, Any]:
        """The state, after a check if the user agreed and a day has passed. Silent on any
        failure: the next try is tomorrow."""
        saved = self._saved()
        wanted = self.repo and saved.get("check") is True
        # a request from another tab may be checking already: this one doesn't wait
        if (
            wanted
            and due(saved.get("checked_at"), self.clock())
            and self._checking.acquire(blocking=False)
        ):
            try:
                self._check()
            except UpdateError:
                self.kept.change(updates={"checked_at": self.clock().isoformat()})
            finally:
                self._checking.release()
        return self.view()

    def now(self) -> dict[str, Any]:
        """A check by hand (About), with the setting on or off. UpdateError says why not."""
        if not self.repo:
            raise UpdateError(NOT_AVAILABLE)
        with self._checking:
            self._check()
        return self.view()

    def choose(self, check: bool | None = None, dismissed: str | None = None) -> dict[str, Any]:
        """The user's answer to *Check for updates*, and/or a version not to show again."""
        changes: dict[str, Any] = {}
        if check is not None:
            changes["check"] = check
        if dismissed is not None:
            if version_of(dismissed) is None:
                raise UpdateError(f"{dismissed!r} isn't a version number like 1.8.0.")
            changes["dismissed"] = dismissed
        if changes:
            self.kept.change(updates=changes)
        return self.view()
