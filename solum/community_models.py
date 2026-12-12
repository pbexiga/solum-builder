"""Models from the community KiCad-Spice-Library (github.com/kicad-spice-library/
KiCad-Spice-Library; GPL-3.0 as a collection, a community project, not KiCad's): fetched
once on the user's click as one tarball of one commit, only its text files under `Models/`
unpacked into `CACHE_DIR/kicad-spice/<commit>/`, and every card Add a model takes indexed
there with Add a model's own parser (`model_import.cards_in`). Cache only: safe to delete,
fetched again when asked. The app's only fetch on the user's behalf (D-497).
"""

import contextlib
import errno
import hashlib
import json
import re
import shutil
import sqlite3
import tarfile
import tempfile
import threading
import urllib.error
import urllib.request
import zlib
from collections.abc import Callable, Iterable, Iterator, Mapping
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from pathlib import Path, PurePosixPath
from typing import IO

from solum import __version__
from solum.model_import import Found, cards_in
from solum.model_origin import USER
from solum.models import ModelError, logical_lines
from solum.models import Source as RecordSource
from solum.probe import Progress

NAME = "KiCad-Spice-Library"
HOME = "https://github.com/kicad-spice-library/KiCad-Spice-Library"
LICENCE = "GPL-3.0"
ABOUT = "about 13 MB"  # the tarball, as the section says before the download
ESTIMATE = 13_000_000  # bytes, for the progress bar: codeload sends no length
FOLDER = "kicad-spice"  # under CACHE_DIR
TAIL = "-kicad"  # an added card's name: `<card>-kicad`, told from ours and a file's (D-498)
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
GONE = (f"That card isn't in the downloaded {NAME} any more (it was removed or updated). "
        "Search again.")  # fmt: skip


class CommunityError(Exception):
    """Fetching or unpacking the collection failed (plain-English message)."""


@dataclass(frozen=True)
class Source:
    """Where the collection is fetched from: the branch's newest commit (one GitHub API
    call) and a commit's tarball (codeload). Read when a fetch starts (`GITHUB`, unless
    one is given), so the UI tests point it at a local server."""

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


def newest(fetch: Fetch = open_url, source: Source | None = None) -> Commit:
    """The branch's newest commit, from GitHub's API (one call of its 60 an hour)."""
    with _opened(fetch, (source or GITHUB).commit_url) as body:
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
    cache_dir: Path, progress: Progress, fetch: Fetch = open_url, source: Source | None = None
) -> Downloaded:
    """Fetch the branch's newest commit, unpack and index it, and keep it in place of any
    older one. Written in a temporary folder and renamed when whole: nothing is kept from a
    failed or interrupted download."""
    if not _busy.acquire(blocking=False):
        raise CommunityError(BUSY)
    try:
        source = source or GITHUB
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


# the index: one row per card Add a model takes (D-008: rebuilt from the files when gone
# or older than this code's, `INDEX_VERSION`)
INDEX_VERSION = 3  # 2: the kind and digest columns (D-498); 3: kinds of D-501
_TABLE = ("CREATE TABLE cards (name TEXT NOT NULL, spice_type TEXT NOT NULL, "
          "part_types TEXT NOT NULL, nodes INTEGER NOT NULL, file TEXT NOT NULL, "
          "kind TEXT NOT NULL, digest TEXT NOT NULL)")  # fmt: skip
_MAKER = re.compile(r"\bmfg\s*=\s*[^\s)]+")


def digests(text: str) -> dict[str, str]:
    """Each top-level card's text, by its name in lower case, as the search tells copies
    apart: lower case, spaces closed up, the maker's name (`mfg=`) left out, so the same
    card copied into several files with another maker named is one."""
    said: dict[str, list[str]] = {}
    depth, name = 0, ""
    for line in logical_lines(text):
        words = line.lower().split()
        word = words[0] if words else ""
        if depth == 0 and word in (".model", ".subckt") and len(words) > 1:
            name = words[1]
            said[name] = []
        if depth > 0 or word in (".model", ".subckt"):
            said.setdefault(name, []).append(" ".join(_MAKER.sub("", line.lower()).split()))
        depth += word == ".subckt"
        depth -= word == ".ends" and depth > 0
    return {n: "\n".join(lines) for n, lines in said.items()}


def kind_of(found: Found) -> str:
    """What a card is, for the search's kind filter: the part type its own lines say
    (`Found.likely`: diode, bjt, jfet, mosfet, opamp, triode, ota, inverter), else "" (a
    `.subckt` only its node count speaks for, or a part Add a model doesn't take)."""
    return found.likely or ""


def index(work: Path, files: list[Path], progress: Progress) -> int:
    """Every card Add a model takes in `files` (Add a model's own parser), in
    `work/index.sqlite`: name, SPICE type, the part types it can be, a subcircuit's node
    count, its file under `Models/` and its kind (`kind_of`). Files with nothing to add are
    passed over. Returns how many cards."""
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
                text = path.read_text("utf-8", errors="replace")
                try:
                    found = cards_in(text)
                except ModelError:
                    continue
                file = path.relative_to(work).as_posix()
                said = digests(text)
                db.executemany("INSERT INTO cards VALUES (?, ?, ?, ?, ?, ?, ?)", [
                    (f.name, f.spice_type, ",".join(f.part_types), len(f.nodes), file,
                     kind_of(f), hashlib.sha1(said.get(f.name.lower(), f.name).encode(),
                                              usedforsecurity=False).hexdigest()[:16])
                    for f in found
                ])  # fmt: skip
                rows += len(found)
            db.execute("CREATE INDEX cards_name ON cards (name COLLATE NOCASE)")
            db.execute(f"PRAGMA user_version = {INDEX_VERSION}")
        progress(len(files), len(files), "Indexing")
    finally:
        db.close()
    return rows


def _index_of(here: Path) -> sqlite3.Connection:
    """The kept download's index, rebuilt from its files first when it's gone or older
    than this code's (a download made by an earlier version)."""
    db_path = here / "index.sqlite"
    if db_path.exists():
        db = sqlite3.connect(db_path)
        if db.execute("PRAGMA user_version").fetchone()[0] == INDEX_VERSION:
            return db
        db.close()
    files = sorted(p for p in (here / "Models").rglob("*") if p.is_file())
    index(here, files, lambda _done, _of, _note="": None)
    return sqlite3.connect(db_path)


# parts we have under another name (D-501): the same chip in another number, compared with
# ours first as a part we have is: an unbuffered hex inverter of the same process, the
# LM13700 without its diode bias
OURS_ALSO = {"cd4069ub": "CD4049UB", "mc14069ub": "CD4049UB", "lm13600": "LM13700"}
# a part's versions, by name: `2N3904`, `2n3904-OnSemi`, `2N3904_Cordell`, `TL072/301/TI`
_SUFFIX = re.compile(r"[-_/ ]")
SEARCH_MIN = 2  # characters typed before the search answers
SEARCH_MAX = 200  # cards listed (whole parts: the last part's versions are all kept)


def part_of(name: str) -> str:
    """The part a card's name is a version of, in lower case: the name up to its first
    `-`, `_`, `/` or space (`2n3904-OnSemi` → `2n3904`)."""
    return _SUFFIX.split(name.lower(), maxsplit=1)[0] or name.lower()


def same_part(name: str, ids: Iterable[str]) -> str | None:
    """The model of `ids` that's the same part as the model called `name`, by `part_of`
    (`1N4148-kicad` → `1N4148`) or as one of ours under another number (`OURS_ALSO`):
    where a missing model's Use another model starts (D-508). None when none is."""
    listed = [i for i in ids if i != name]
    by = {p: i for p, i in OURS_ALSO.items() if i in listed}
    by |= {part_of(i): i for i in sorted(listed, key=len, reverse=True)}  # the shortest wins
    return by.get(part_of(name))


def _folder_rank(file: str) -> int:
    """Where a version ranks by its folder, as the collection's own search window does
    (`Scripts/form_spice.py`): a maker's folder, then `spice_complete`, then the rest."""
    if file.startswith("Models/Manufacturer/"):
        return 0
    return 1 if file.startswith("Models/uncategorized/spice_complete/") else 2


def folder_hint(file: str) -> str:
    """A card's folder as a hint of its source: `Manufacturer/Texas Instruments`,
    `spice_complete`, `Bordodynovs/cmp`."""
    folder = PurePosixPath(file).parent.as_posix().removeprefix("Models/")
    return folder.removeprefix("uncategorized/").replace(
        "Bordodynovs Electronics Lib", "Bordodynovs"
    )


def search(
    cache_dir: Path, query: str, kind: str = "", ours: Iterable[str] = (),
    added: Mapping[tuple[str, str], str] = {}, yours: Mapping[str, str] = {},
) -> dict[str, object]:  # fmt: skip
    """The kept collection's cards whose name holds `query` (any case), of `kind` (one of
    `kind_of`'s; "" any but the unknown `.subckt`s, "other" only those, D-500), grouped by
    part (`part_of`):
    the parts named `query` first, then those starting with it, then the rest; a part's
    versions ranked by folder (`_folder_rank`), its own name before a suffixed one, the
    first *suggested*. A part one of `ours` (our stock models' names) is a version of, or
    has under another name (`OURS_ALSO`), says which. At most `SEARCH_MAX` cards; `more`
    when there were others; `hidden`, with any kind, how many unknown `.subckt`s also
    matched (names, copies counted once). A card already added (`added`: the user's
    models by the file and card they came from) names the model it was added as, its
    copies in other files too (D-507). A part the user has models of, however added
    (`yours`: each model's id → the card's name it came from; either names the part),
    lists them (D-507)."""
    here = folder(cache_dir)
    if here is None:
        return {"downloaded": False, "parts": [], "more": False, "hidden": 0}
    query = query.strip()
    if len(query) < SEARCH_MIN:
        return {"downloaded": True, "parts": [], "more": False, "hidden": 0}
    like = "%" + re.sub(r"([%_\\])", r"\\\1", query) + "%"
    sql = ("SELECT name, spice_type, kind, nodes, file, digest FROM cards "
           "WHERE name LIKE ? ESCAPE '\\'")  # fmt: skip
    args: list[str] = [like]
    if kind:
        sql += " AND kind = ?"
        args.append("" if kind == "other" else kind)
    db = _index_of(here)
    try:
        rows = db.execute(sql, args).fetchall()
        had = {(r[0].lower(), r[1]): mid for (file, card), mid in added.items()
               for r in db.execute("SELECT name, digest FROM cards WHERE file = ? AND name = ?",
                                   (file, card))}  # fmt: skip
    finally:
        db.close()
    hidden = 0
    if not kind:
        hidden = len({(r[0].lower(), r[5]) for r in rows if not r[2]})
        rows = [r for r in rows if r[2]]
    q = query.lower()
    stock = sorted(ours, key=len, reverse=True)
    mine = {part: i for part, i in OURS_ALSO.items() if i in stock}
    mine |= {part_of(i): i for i in stock}
    parts: dict[str, list[tuple[str, str, str, int, str, str]]] = {}
    for row in rows:
        parts.setdefault(part_of(row[0]), []).append(row)
    order = sorted(parts, key=lambda p: (p != q, not p.startswith(q), len(p), p))
    listed: list[dict[str, object]] = []
    count = 0
    for part in order:
        if count >= SEARCH_MAX:
            break
        ranked = sorted(parts[part], key=lambda r: (
            _folder_rank(r[4]), r[0].lower() != part, len(r[0]), r[0].lower(), r[4]))  # fmt: skip
        copies: dict[tuple[str, str], int] = {}  # one card in several files: listed once
        versions = []
        for row in ranked:
            same = (row[0].lower(), row[5])
            if same not in copies:
                versions.append(row)
            copies[same] = copies.get(same, -1) + 1
        count += len(versions)
        first = versions[0][0]
        listed.append({"part": first if first.lower() == part else part.upper(),
                       "ours": mine.get(part),
                       "yours": sorted(i for i, card in yours.items()
                                      if part in (part_of(card), part_of(i))),
                       "cards": [{"name": n, "spice_type": t, "kind": k, "nodes": nodes,
                                  "file": f, "folder": folder_hint(f), "suggested": i == 0,
                                  "copies": copies[(n.lower(), d)],
                                  "added": had.get((n.lower(), d))}
                                 for i, (n, t, k, nodes, f, d)
                                 in enumerate(versions)]})  # fmt: skip
    return {"downloaded": True, "parts": listed, "more": len(listed) < len(order),
            "hidden": hidden}  # fmt: skip


def card_file(cache_dir: Path, file: str) -> tuple[str, str]:
    """A picked card's file text (`file` under the download, as the search gave it: a
    file the index doesn't hold is refused, so no other path is ever read) and the kept
    commit, for the record's source (`record_source`)."""
    here = folder(cache_dir)
    kept = downloaded(cache_dir)
    if here is None or kept is None:
        raise CommunityError(GONE)
    db = _index_of(here)
    try:
        hit = db.execute("SELECT 1 FROM cards WHERE file = ? LIMIT 1", (file,)).fetchone()
    finally:
        db.close()
    if hit is None:
        raise CommunityError(GONE)
    try:
        return (here / file).read_text("utf-8", errors="replace"), kept.commit
    except OSError as err:
        raise CommunityError(GONE) from err


def record_source(file: str, name: str, commit: str) -> RecordSource:
    """Where an added card came from, as its record keeps it: the file at the commit on
    GitHub (the parts list says *the KiCad-Spice-Library's <file> at <commit>*)."""
    return RecordSource(url=f"{HOME}/blob/{commit}/{file.replace(' ', '%20')}",
                        retrieved=datetime.now(UTC).date().isoformat(),
                        licence=f"{NAME} ({LICENCE} as a collection; the card its maker's terms)",
                        original=USER, card=name)  # fmt: skip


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
    cache_dir: Path, fetch: Fetch = open_url, source: Source | None = None
) -> dict[str, object]:
    """Whether the branch has moved past the kept commit (one API call, never automatic)."""
    commit = newest(fetch, source)
    kept = downloaded(cache_dir)
    return {"newer": kept is None or kept.commit != commit.sha, "commit": commit.sha,
            "date": commit.date}  # fmt: skip
