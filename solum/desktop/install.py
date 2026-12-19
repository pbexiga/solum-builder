"""The Mac app installs a newer release of itself (D-518): *Update and restart* downloads
the release's `.dmg`, checks its SHA-256 against the digest GitHub gives for it, copies the
new app out of it beside the old one, and quits; a helper then swaps the two and opens the
new one. The old app is kept until the new one has started (its server answered), else it
is put back, so a failed update leaves a working app.

Nothing here needs macOS: the programs it runs (`hdiutil`, `ditto`, `open`) are given as
arguments, so the tests run it on Linux with stand-ins.
"""

import hashlib
import json
import os
import plistlib
import shutil
import subprocess
import tempfile
import urllib.parse
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Any

from solum.community_models import Fetch, open_url
from solum.desktop.folders import APP_NAME
from solum.updates import Release, dmg_name

READ_TIMEOUT = 60.0  # seconds without a byte before the download gives up
CHUNK = 1 << 20
LARGEST = 4 << 30  # bytes: anything bigger isn't our app
QUIT_WAIT = 60  # seconds the helper waits for the old app to quit
START_WAIT = 300  # seconds the helper gives the new one to start (a first launch is slow)
MARKER = "update.json"  # in the caches folder while an update is under way

Progress = Callable[[int, int | None], None]  # bytes so far, bytes in all (if known)
Run = Callable[..., Any]  # `subprocess.run`'s shape


class InstallError(Exception):
    """Why the app couldn't update itself, in plain English, with what to do instead."""


NOT_A_BUNDLE = "This copy isn't an installed app, so it can't update itself."
TRANSLOCATED = (
    "macOS is running this copy from a temporary place, so it can't replace itself. "
    "Move Solum Builder to Applications, open it from there, and update again."
)
FROM_DMG = (
    "Solum Builder is running from its disk image, so it can't replace itself. "
    "Drag it to Applications, open it from there, and update again."
)
NO_DOWNLOAD = (
    "This release has no Mac download with a checksum to check it against, so it can't be "
    "installed from here."
)
BAD_DIGEST = (
    "The download didn't match the checksum GitHub gives for it, so it wasn't installed. "
    "Nothing has changed. Try again later, or download it from the release page."
)
NOT_NEWER = "GitHub no longer offers a newer version than this one, so nothing was installed."
NO_CONNECTION = "The download stopped before it finished. Nothing has changed. Try again later."


def bundle_of(executable: Path) -> Path | None:
    """The `.app` an executable runs from (`X.app/Contents/MacOS/prog`), or None."""
    app = executable.parent.parent.parent
    if executable.parent.name == "MacOS" and executable.parent.parent.name == "Contents":
        return app if app.suffix == ".app" else None
    return None


def _read_only(path: Path) -> bool:
    try:
        return bool(os.statvfs(path).f_flag & os.ST_RDONLY)
    except OSError:
        return False


def install_problem(app: Path | None, release: Release | None) -> str | None:
    """Why `app` can't replace itself with `release`, in plain English; None if it can."""
    if app is None:
        return NOT_A_BUNDLE
    if "/AppTranslocation/" in str(app):
        return TRANSLOCATED
    if _read_only(app):
        return FROM_DMG if str(app).startswith("/Volumes/") else (
            f"Solum Builder can't replace itself in {app.parent}: that disk can't be written "
            "to. Download the new version and put it where you keep your apps."
        )  # fmt: skip
    if not (os.access(app.parent, os.W_OK) and os.access(app, os.W_OK)):
        return (
            f"Solum Builder can't replace itself in {app.parent}: you can't make changes in "
            "that folder. Download the new version and drag it there instead."
        )
    if release is None or not release.dmg or not release.sha256:
        return NO_DOWNLOAD
    return None


def _allowed(url: str) -> bool:
    """HTTPS, or plain HTTP to this machine only (a test's stand-in for GitHub, D-518)."""
    parts = urllib.parse.urlsplit(url)
    return parts.scheme == "https" or (
        parts.scheme == "http" and parts.hostname in ("127.0.0.1", "localhost")
    )


def download(
    release: Release,
    folder: Path,
    progress: Progress = lambda _done, _total: None,
    fetch: Fetch = open_url,
) -> Path:
    """The release's `.dmg` in `folder`, once its SHA-256 matches GitHub's digest; nothing
    is left there otherwise. InstallError says why not."""
    if not release.dmg or not release.sha256 or not _allowed(release.dmg):
        raise InstallError(NO_DOWNLOAD)
    folder.mkdir(parents=True, exist_ok=True)
    dmg = folder / dmg_name(release.version)
    part = dmg.with_name(dmg.name + ".part")
    digest, done = hashlib.sha256(), 0
    try:
        with fetch(release.dmg, READ_TIMEOUT) as body, part.open("wb") as out:
            while chunk := body.read(CHUNK):
                done += len(chunk)
                if done > LARGEST:
                    raise InstallError(BAD_DIGEST)
                digest.update(chunk)
                out.write(chunk)
                progress(done, release.size)
    except OSError as err:  # URLError, HTTPError and timeouts are OSErrors
        part.unlink(missing_ok=True)
        raise InstallError(NO_CONNECTION) from err
    except InstallError:
        part.unlink(missing_ok=True)
        raise
    if digest.hexdigest() != release.sha256.lower():
        part.unlink(missing_ok=True)
        raise InstallError(BAD_DIGEST)
    part.replace(dmg)
    return dmg


def beside(app: Path, what: str) -> Path:
    """A hidden place next to `app` for the new copy (`new`) or the old one kept (`old`)."""
    return app.with_name(f".{app.stem}-{what}.app")


def _version_of(app: Path) -> str | None:
    try:
        with (app / "Contents" / "Info.plist").open("rb") as f:
            found = plistlib.load(f).get("CFBundleShortVersionString")
    except (OSError, plistlib.InvalidFileException):
        return None
    return found if isinstance(found, str) else None


def unpack(dmg: Path, app: Path, version: str, run: Run = subprocess.run) -> Path:
    """The new app out of `dmg`, copied beside `app` (`beside(app, "new")`), once it says
    it is `version`. The disk image is let go of whatever happens."""
    new = beside(app, "new")
    mount = Path(tempfile.mkdtemp(prefix="solum-update-"))
    try:
        attach = ["hdiutil", "attach", "-nobrowse", "-readonly", "-noautoopen"]
        run([*attach, "-mountpoint", str(mount), str(dmg)],
            check=True, capture_output=True, timeout=300)  # fmt: skip
        try:
            found = mount / f"{APP_NAME}.app"
            if _version_of(found) != version:
                raise InstallError(
                    f"The download doesn't hold Solum Builder {version}, so it wasn't "
                    "installed. Nothing has changed."
                )
            shutil.rmtree(new, ignore_errors=True)
            run(["ditto", str(found), str(new)], check=True, capture_output=True, timeout=600)
        finally:
            run(["hdiutil", "detach", "-force", str(mount)], check=False, capture_output=True,
                timeout=120)  # fmt: skip
    except (OSError, subprocess.SubprocessError) as err:
        shutil.rmtree(new, ignore_errors=True)
        raise InstallError(
            "The new version couldn't be copied out of the download. Nothing has changed. "
            "Download it from the release page instead."
        ) from err
    finally:
        shutil.rmtree(mount, ignore_errors=True)
    return new


# The helper, run by /bin/sh once the app has quit (its arguments: the app's process id,
# the app, the new copy, where the old is kept, the marker, the program that opens an app,
# and how long the new one has to start). The new app deletes the old copy and then the
# marker once its server answers (`finish`); if the marker is still there in time, the
# new one is stopped and the old put back.
SWAP = r"""
pid=$1 app=$2 new=$3 old=$4 marker=$5 opener=$6 wait=$7 quit=$8
say() { echo "$(date '+%Y-%m-%d %H:%M:%S') update: $*"; }
give_up() { say "$1"; rm -rf "$new"; rm -f "$marker"; "$opener" "$app"; exit 1; }
n=0
while kill -0 "$pid" 2>/dev/null; do
  n=$((n + 1))
  if [ "$n" -gt $((quit * 2)) ]; then
    say "the app didn't quit; nothing changed"; rm -rf "$new"; rm -f "$marker"; exit 1
  fi
  sleep 0.5
done
rm -rf "$old"
mv "$app" "$old" || give_up "couldn't move $app aside; nothing changed"
if ! mv "$new" "$app"; then
  mv "$old" "$app"; give_up "couldn't put the new app in place; the old one is back"
fi
say "the new app is in place; opening it"
"$opener" "$app"
n=0
while [ -e "$marker" ] && [ "$n" -lt $((wait * 2)) ]; do n=$((n + 1)); sleep 0.5; done
[ -e "$marker" ] || { say "the new app started"; exit 0; }
say "the new app didn't start in $wait s; putting the old one back"
pkill -f "$app/Contents/MacOS/" 2>/dev/null; sleep 2
rm -rf "$app" && mv "$old" "$app"
rm -f "$marker"
"$opener" "$app"
exit 1
"""


def swap_command(
    pid: int,
    app: Path,
    marker: Path,
    opener: str = "/usr/bin/open",
    start_wait: int = START_WAIT,
    quit_wait: int = QUIT_WAIT,
) -> list[str]:
    """The helper's command line, for a process that outlives the app."""
    places = [str(app), str(beside(app, "new")), str(beside(app, "old")), str(marker)]
    return ["/bin/sh", "-c", SWAP, "swap", str(pid), *places, opener, str(start_wait),
            str(quit_wait)]  # fmt: skip


def begin(marker: Path, app: Path, version: str) -> None:
    """Say an update to `version` is under way: the new app finishes it (`finish`)."""
    marker.parent.mkdir(parents=True, exist_ok=True)
    marker.write_text(json.dumps({"version": version, "old": str(beside(app, "old"))}))


def finish(marker: Path, version: str) -> bool:
    """In the app once its server answers: if this is the version an update put in place,
    delete the old copy it kept, then the marker (which tells the helper it started).
    True if it finished an update."""
    try:
        under_way = json.loads(marker.read_text())
    except (OSError, ValueError):
        return False
    if not isinstance(under_way, dict) or under_way.get("version") != version:
        return False
    old = under_way.get("old")
    if isinstance(old, str) and old.endswith("-old.app"):
        shutil.rmtree(old, ignore_errors=True)
    marker.unlink(missing_ok=True)
    return True


def start_helper(command: Sequence[str], log: Path) -> subprocess.Popen[bytes]:
    """The helper, in a session of its own so it outlives the app; its lines go to `log`."""
    log.parent.mkdir(parents=True, exist_ok=True)
    with log.open("ab") as out:
        return subprocess.Popen(list(command), stdin=subprocess.DEVNULL, stdout=out,
                                stderr=subprocess.STDOUT, start_new_session=True)  # fmt: skip
