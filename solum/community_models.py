"""Models from the community KiCad-Spice-Library (github.com/kicad-spice-library/
KiCad-Spice-Library; GPL-3.0 as a collection, a community project, not KiCad's): fetched
once on the user's click as one tarball of one commit, only its text files under `Models/`
unpacked into `CACHE_DIR/kicad-spice/<commit>/`, and every card Add a model takes indexed
there with Add a model's own parser (`model_import.cards_in`). Cache only: safe to delete,
fetched again when asked. The app's only fetch on the user's behalf (D-497).
"""

import contextlib
import errno
import json
import shutil
import sqlite3
import tarfile
import tempfile
import threading
import urllib.error
import urllib.request
import zlib
from collections.abc import Callable, Iterator
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from pathlib import Path, PurePosixPath
from typing import IO

from solum import __version__
from solum.model_import import cards_in
from solum.models import ModelError
from solum.probe import Progress

NAME = "KiCad-Spice-Library"
HOME = "https://github.com/kicad-spice-library/KiCad-Spice-Library"
LICENCE = "GPL-3.0"
ABOUT = "about 13 MB"  # the tarball, as the section says before the download
ESTIMATE = 13_000_000  # bytes, for the progress bar: codeload sends no length
FOLDER = "kicad-spice"  # under CACHE_DIR
MAX_DOWNLOAD = 64_000_000  # the tarball (13 MB on 2026-12-10)
MAX_FILE = 16_000_000  # one file unpacked (the largest is 7 MB)
MAX_UNPACKED = 256_000_000  # every file unpacked (66 MB)
MAX_FILES = 20_000  # files kept (2,073)
TIMEOUT = 30.0  # seconds without a byte
CHUNK = 256 * 1024

# what the user is told, by what went wrong (the spec's *When something fails*)
NO_CONNECTION = ("Couldn't reach GitHub to download the collection. Check your connection and "
                 "try again; choosing a file still works.")  # fmt: skip
REFUSED = "GitHub refused the download for now (too many requests). Try again in an hour."
MOVED = (f"The {NAME} isn't where it was ({HOME.removeprefix('https://')}): it may have "
         "moved or been renamed. Choosing a file still works; a newer Solum Builder may know "
         "where it went.")  # fmt: skip
BROKEN = ("The download was incomplete or not what was expected; nothing was kept. "
          "Try again.")  # fmt: skip
BUSY = "The collection is already downloading. Wait for it to finish."


class CommunityError(Exception):
    """Fetching or unpacking the collection failed (plain-English message)."""


@dataclass(frozen=True)
class Source:
    """Where the collection is fetched from: the branch's newest commit (one GitHub API
    call) and a commit's tarball (codeload). Tests point it at a local server."""

    commit_url: str = (
        "https://api.github.com/repos/kicad-spice-library/KiCad-Spice-Library/commits/master"
    )
    tarball_url: str = (
        "https://codeload.github.com/kicad-spice-library/KiCad-Spice-Library/tar.gz/{commit}"
    )


GITHUB = Source()


@dataclass(frozen=True)
class Commit:
    sha: str
    date: str  # ISO 8601, the commit's


@dataclass(frozen=True)
class Downloaded:
    """What's kept: the commit, when it was fetched, and how much it holds."""

    commit: str
    date: str  # the commit's
    fetched: str  # ISO 8601, when it was downloaded
    bytes: int  # unpacked
    files: int
    cards: int


Fetch = Callable[[str, float], IO[bytes]]  # a URL and a timeout → its body, a context manager


def open_url(url: str, timeout: float) -> IO[bytes]:
    """The real fetch: a GET with only a generic client name (GitHub asks for one)."""
    req = urllib.request.Request(url, headers={"User-Agent": f"solum-builder/{__version__}"})
    return urllib.request.urlopen(req, timeout=timeout)  # type: ignore[no-any-return]


@contextlib.contextmanager
def _opened(fetch: Fetch, url: str) -> Iterator[IO[bytes]]:
    """`url`'s body, any failure to reach it said as the user is told it."""
    try:
        body = fetch(url, TIMEOUT)
    except urllib.error.HTTPError as err:
        if err.code in (403, 429):
            raise CommunityError(REFUSED) from err
        if err.code in (404, 410, 451):
            raise CommunityError(MOVED) from err
        raise CommunityError(f"GitHub answered with an error ({err.code}). Try again later; "
                             "choosing a file still works.") from err  # fmt: skip
    except (urllib.error.URLError, TimeoutError, OSError) as err:
        raise CommunityError(NO_CONNECTION) from err
    with body:
        yield body


def newest(fetch: Fetch = open_url, source: Source = GITHUB) -> Commit:
    """The branch's newest commit, from GitHub's API (one call of its 60 an hour)."""
    with _opened(fetch, source.commit_url) as body:
        try:
            answer = json.loads(body.read(1_000_000))
            return Commit(str(answer["sha"]), str(answer["commit"]["committer"]["date"]))
        except (ValueError, KeyError, TypeError, OSError) as err:
            raise CommunityError(BROKEN) from err


def root(cache_dir: Path) -> Path:
    return cache_dir / FOLDER


def downloaded(cache_dir: Path) -> Downloaded | None:
    """What's kept, or None: a commit's folder with its record (written last, so a folder
    without one is a download that never finished)."""
    for folder in sorted(root(cache_dir).glob("[0-9a-f]*")):
        try:
            return Downloaded(**json.loads((folder / "downloaded.json").read_text()))
        except (OSError, ValueError, TypeError):
            continue
    return None


def folder(cache_dir: Path) -> Path | None:
    """The kept commit's folder (its `Models/` and `index.sqlite`), or None."""
    kept = downloaded(cache_dir)
    return root(cache_dir) / kept.commit if kept else None


_busy = threading.Lock()


def download(
    cache_dir: Path, progress: Progress, fetch: Fetch = open_url, source: Source = GITHUB
) -> Downloaded:
    """Fetch the branch's newest commit, unpack and index it, and keep it in place of any
    older one. Written in a temporary folder and renamed when whole: nothing is kept from a
    failed or interrupted download."""
    if not _busy.acquire(blocking=False):
        raise CommunityError(BUSY)
    try:
        commit = newest(fetch, source)
        top = root(cache_dir)
        try:
            top.mkdir(parents=True, exist_ok=True)
            for stale in top.glob(".download-*"):  # a download the app quit during
                shutil.rmtree(stale, ignore_errors=True)
            work = Path(tempfile.mkdtemp(prefix=".download-", dir=top))
        except OSError as err:
            raise _disk(err, cache_dir) from err
        try:
            kept = _fetch_into(work, commit, progress, fetch, source)
            final = top / commit.sha
            shutil.rmtree(final, ignore_errors=True)
            work.rename(final)
        except OSError as err:
            raise _disk(err, cache_dir) from err
        finally:
            shutil.rmtree(work, ignore_errors=True)
        for other in top.glob("[0-9a-f]*"):
            if other.name != commit.sha:
                shutil.rmtree(other, ignore_errors=True)
        return kept
    finally:
        _busy.release()


def _disk(err: OSError, cache_dir: Path) -> CommunityError:
    if err.errno in (errno.ENOSPC, errno.EDQUOT):
        return CommunityError(f"Not enough space in the cache folder ({cache_dir}) for the "
                              "collection (about 70 MB unpacked). Free some space and try "
                              "again.")  # fmt: skip
    return CommunityError(f"Couldn't write the collection in the cache folder ({cache_dir}): "
                          f"{err.strerror or err}. Check the folder can be written "
                          "to.")  # fmt: skip


def _fetch_into(
    work: Path, commit: Commit, progress: Progress, fetch: Fetch, source: Source
) -> Downloaded:
    tarball = work / "download.tar.gz"
    got = 0
    progress(0, ESTIMATE, "Downloading")
    with (
        _opened(fetch, source.tarball_url.format(commit=commit.sha)) as body,
        tarball.open("wb") as out,
    ):
        while True:
            try:
                chunk = body.read(CHUNK)
            except (TimeoutError, OSError) as err:
                raise CommunityError(BROKEN) from err
            if not chunk:
                break
            got += len(chunk)
            if got > MAX_DOWNLOAD:
                raise CommunityError(BROKEN)
            out.write(chunk)
            progress(min(got, ESTIMATE - 1), ESTIMATE, "Downloading")
    progress(ESTIMATE, ESTIMATE, "Unpacking")
    files = unpack(tarball, work / "Models")
    tarball.unlink()
    cards = index(work, files, progress)
    size = sum(f.stat().st_size for f in files)
    kept = Downloaded(commit.sha, commit.date, datetime.now(UTC).isoformat(timespec="seconds"),
                      size, len(files), cards)  # fmt: skip
    (work / "downloaded.json").write_text(json.dumps(asdict(kept)))
    return kept


def unpack(tarball: Path, models: Path) -> list[Path]:
    """The text files under the tarball's `<top>/Models/`, written under `models`: links,
    folders and binary files passed over; a path that climbs out, too many or too large
    files, or a tarball that isn't one, refused (`BROKEN`). Returns the files written."""
    written: list[Path] = []
    total = 0
    try:
        with tarfile.open(tarball, "r:gz") as tar:
            for member in tar:
                parts = PurePosixPath(member.name).parts
                if member.name.startswith("/") or ".." in parts or "\\" in member.name:
                    raise CommunityError(BROKEN)
                if len(parts) < 3 or parts[1] != "Models" or not member.isfile():
                    continue
                if member.size > MAX_FILE or len(written) >= MAX_FILES:
                    raise CommunityError(BROKEN)
                total += member.size
                if total > MAX_UNPACKED:
                    raise CommunityError(BROKEN)
                data = tar.extractfile(member)
                text = data.read() if data else b""
                if b"\0" in text[:8192]:
                    continue
                path = models.joinpath(*parts[2:])
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(text)
                written.append(path)
    except (tarfile.TarError, EOFError, zlib.error) as err:
        raise CommunityError(BROKEN) from err
    if not written:
        raise CommunityError(BROKEN)
    return written


# the index: one row per card Add a model takes (D-008: rebuilt from the files when gone)
_TABLE = ("CREATE TABLE cards (name TEXT NOT NULL, spice_type TEXT NOT NULL, "
          "part_types TEXT NOT NULL, nodes INTEGER NOT NULL, file TEXT NOT NULL)")  # fmt: skip


def index(work: Path, files: list[Path], progress: Progress) -> int:
    """Every card Add a model takes in `files` (Add a model's own parser), in
    `work/index.sqlite`: name, SPICE type, the part types it can be, a subcircuit's node
    count and its file under `Models/`. Files with nothing to add are passed over.
    Returns how many cards."""
    db_path = work / "index.sqlite"
    db_path.unlink(missing_ok=True)
    db = sqlite3.connect(db_path)
    rows = 0
    try:
        with db:
            db.execute(_TABLE)
            for done, path in enumerate(files):
                if done % 50 == 0:
                    progress(done, len(files), "Indexing")
                try:
                    found = cards_in(path.read_text("utf-8", errors="replace"))
                except ModelError:
                    continue
                file = path.relative_to(work).as_posix()
                db.executemany("INSERT INTO cards VALUES (?, ?, ?, ?, ?)", [
                    (f.name, f.spice_type, ",".join(f.part_types), len(f.nodes), file)
                    for f in found
                ])  # fmt: skip
                rows += len(found)
            db.execute("CREATE INDEX cards_name ON cards (name COLLATE NOCASE)")
        progress(len(files), len(files), "Indexing")
    finally:
        db.close()
    return rows


def remove(cache_dir: Path) -> None:
    """Delete the download (and any half-done one)."""
    if _busy.locked():
        raise CommunityError(BUSY)
    shutil.rmtree(root(cache_dir), ignore_errors=True)


def status(cache_dir: Path) -> dict[str, object]:
    """What the section shows: the collection's name, home and licence, the download's
    size before it, and what's kept after it."""
    kept = downloaded(cache_dir)
    return {"name": NAME, "home": HOME, "licence": LICENCE, "about": ABOUT,
            "downloading": _busy.locked(),
            "downloaded": asdict(kept) if kept else None}  # fmt: skip


def check_newer(
    cache_dir: Path, fetch: Fetch = open_url, source: Source = GITHUB
) -> dict[str, object]:
    """Whether the branch has moved past the kept commit (one API call, never automatic)."""
    commit = newest(fetch, source)
    kept = downloaded(cache_dir)
    return {"newer": kept is None or kept.commit != commit.sha, "commit": commit.sha,
            "date": commit.date}  # fmt: skip
