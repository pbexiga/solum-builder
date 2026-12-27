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

from markdown_it import MarkdownIt

from solum import __version__
from solum.community_models import Fetch, open_url
from solum.config import Settings
from solum.desktop.folders import APP_NAME
from solum.settings_file import SettingsFile

TIMEOUT = 10.0  # seconds: a check nobody waits for
EVERY = timedelta(days=1)
NOT_AVAILABLE = "This build doesn't check for updates: it wasn't made by a release run."
NO_ANSWER = "Couldn't reach GitHub to check for updates. Try again later."
NOTES_MAX = 20_000  # characters of What's new shown in the app; longer, only the link

Kind = Literal["mac", "container", "source"]
Clock = Callable[[], datetime]


class UpdateError(Exception):
    """A check that couldn't be made, in plain English (shown only when asked by hand)."""


@dataclass(frozen=True)
class Release:
    version: str  # X.Y.Z, no leading v
    url: str  # its page on GitHub, for What's new
    # the Mac app's download, for it to install itself (D-518): None if the release has none
    dmg: str | None = None  # its address
    sha256: str | None = None  # GitHub's digest of it, hex
    size: int | None = None  # bytes
    notes: str | None = None  # the release notes' What's new section, Markdown (D-525)


def dmg_name(version: str) -> str:
    """The Mac app's file in a release (D-330: no space, as GitHub would rename it)."""
    return f"{APP_NAME.replace(' ', '-')}-{version}.dmg"


def mac_download(assets: object, version: str) -> tuple[str, str, int | None] | None:
    """The release's `.dmg` for `version`: its address, GitHub's SHA-256 of it (`digest`,
    `sha256:<hex>`) and its size; None unless it is there with a digest."""
    if not isinstance(assets, list):
        return None
    for asset in assets:
        if not isinstance(asset, dict) or asset.get("name") != dmg_name(version):
            continue
        url, digest, size = (asset.get(k) for k in ("browser_download_url", "digest", "size"))
        found = re.fullmatch(r"sha256:([0-9a-fA-F]{64})", digest if isinstance(digest, str) else "")
        if isinstance(url, str) and found:
            return url, found[1].lower(), size if isinstance(size, int) else None
    return None


_WHATS_NEW = re.compile(r"(#{1,6})\s+what[\u2019']s new\s*#*\s*", re.IGNORECASE)
_HEADING = re.compile(r"(#{1,6})\s")
_FENCE = re.compile(r"\s{0,3}(```|~~~)")


def whats_new(body: object) -> str | None:
    """The release notes' *What's new* section (D-525): what follows a heading of that
    name, at any level, up to the next heading at its level or above. None when the notes
    have no such heading, it's empty, or it's longer than `NOTES_MAX` (the page's link is
    enough): the app never guesses at notes written another way."""
    if not isinstance(body, str):
        return None
    lines = body.replace("\r\n", "\n").split("\n")
    level, kept, fenced = 0, [], False
    for line in lines:
        if _FENCE.match(line):
            fenced = not fenced
        heading = None if fenced else _HEADING.match(line)
        if level:
            if heading and len(heading[1]) <= level:
                break
            kept.append(line)
        elif not fenced and (found := _WHATS_NEW.fullmatch(line.strip())):
            level = len(found[1])
    text = "\n".join(kept).strip()
    return text if text and len(text) <= NOTES_MAX else None


_NOTES_MD = MarkdownIt("commonmark", {"html": False})
_WEB = re.compile(r"https?://", re.IGNORECASE)


def notes_html(notes: str) -> str:
    """What's new as HTML for the update's window: no raw HTML (it's text from the
    internet), links only to web pages and opening in a new tab (the page may be the Mac
    app's window), and pictures as their words (nothing is fetched)."""
    tokens = _NOTES_MD.parse(notes)
    for token in tokens:
        for child in token.children or []:
            if child.type == "link_open":
                href = str(child.attrGet("href") or "")
                child.attrs = (
                    {"href": href, "target": "_blank", "rel": "noopener noreferrer"}
                    if _WEB.match(href)
                    else {}
                )
            elif child.type == "image":
                child.type, child.tag, child.attrs = "text", "", {}
                child.content = "".join(c.content for c in child.children or [])
                child.children = None
    return str(_NOTES_MD.renderer.render(tokens, _NOTES_MD.options, {}))


def version_of(text: str) -> tuple[int, int, int] | None:
    """`v1.8.0` or `1.8.0` as numbers; None for anything else (a prerelease, a name)."""
    found = re.fullmatch(r"v?(\d+)\.(\d+)\.(\d+)", text.strip())
    return (int(found[1]), int(found[2]), int(found[3])) if found else None


def is_newer(version: str, current: str = __version__) -> bool:
    """Whether `version` comes after `current`, by numbers (`1.10.0` after `1.9.0`). A build
    on the way to a version (`2.0.0-dev`, D-901) comes just before it."""
    new, now = version_of(version), version_of(current.removesuffix("-dev"))
    if new is None or now is None:
        return False
    return new >= now if current.endswith("-dev") else new > now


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
    version = tag.strip().removeprefix("v")
    notes = whats_new(answer.get("body"))
    dmg = mac_download(answer.get("assets"), version)
    if dmg is None:
        return Release(version=version, url=url, notes=notes)
    return Release(version=version, url=url, dmg=dmg[0], sha256=dmg[1], size=dmg[2], notes=notes)


def due(checked_at: str | None, now: datetime) -> bool:
    """Whether a day has passed since the last check (or the clock went back)."""
    try:
        then = datetime.fromisoformat(checked_at) if checked_at else None
    except ValueError:
        return True
    return then is None or then.tzinfo is None or not then <= now < then + EVERY


def _release(kept: object) -> Release | None:
    if not (
        isinstance(kept, dict)
        and isinstance(kept.get("version"), str)
        and isinstance(kept.get("url"), str)
    ):
        return None
    dmg, sha256, size, notes = (kept.get(k) for k in ("dmg", "sha256", "size", "notes"))
    whole = isinstance(dmg, str) and isinstance(sha256, str)
    return Release(version=kept["version"], url=kept["url"],
                   dmg=dmg if whole else None, sha256=sha256 if whole else None,
                   size=size if whole and isinstance(size, int) else None,
                   notes=notes if isinstance(notes, str) else None)  # fmt: skip


def offered(saved: Mapping[str, Any]) -> Release | None:
    """The newer release the last check found (`updates` in `solum-settings.json`), if
    it is still newer than this one."""
    found = _release(saved.get("latest"))
    return found if found and is_newer(found.version) else None


def _now() -> datetime:
    return datetime.now(UTC)


def api_of(repo: str | None, env: Mapping[str, str]) -> str:
    """Where releases are asked for: GitHub's API for `repo`, or `SOLUM_UPDATE_API`."""
    return env.get("SOLUM_UPDATE_API") or f"https://api.github.com/repos/{repo}"


def refresh(kept: SettingsFile, api: str, fetch: Fetch = open_url, clock: Clock = _now) -> None:
    """Ask for the newest release now and keep it with the time asked (UpdateError: no
    answer, nothing kept)."""
    found = latest(api, fetch)
    kept.change(updates={"checked_at": clock().isoformat(),
                         "latest": asdict(found) if found else None})  # fmt: skip


def _shown(release: Release) -> dict[str, Any]:
    """A release as the page gets it: What's new as HTML, not Markdown."""
    shown = asdict(release)
    notes = shown.pop("notes")
    shown["notes_html"] = notes_html(notes) if notes else None
    return shown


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
        self.api = api_of(repo, env)
        self.fetch = fetch  # None: `open_url`, looked up when it fetches
        self.clock = clock
        self._checking = threading.Lock()

    def _saved(self) -> dict[str, Any]:
        return self.kept.load().updates or {}

    def view(self) -> dict[str, Any]:
        """What the page needs: whether this build checks, the user's answer (None: not
        asked yet), which steps to show, and a newer release unless dismissed, its What's
        new as HTML (`notes_html`, None without)."""
        saved = self._saved()
        newer = offered(saved)
        check = saved.get("check")
        dismissed = newer is not None and saved.get("dismissed") == newer.version
        return {"available": self.repo is not None,
                "check": check if isinstance(check, bool) else None,
                "kind": self.kind, "current": __version__,
                "newer": _shown(newer) if newer else None, "dismissed": dismissed}  # fmt: skip

    def _check(self) -> None:
        refresh(self.kept, self.api, self.fetch or open_url, self.clock)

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
