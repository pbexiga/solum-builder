"""The community KiCad-Spice-Library's download, unpacking and index
(solum/community_models.py): the fetch faked, a small tarball built here; no network."""

import errno
import io
import json
import sqlite3
import tarfile
import urllib.error
from collections.abc import Callable
from pathlib import Path
from typing import IO

import pytest

from solum import community_models as cm

COMMIT = "a" * 40
NEWER = "b" * 40
TOP = f"KiCad-Spice-Library-{COMMIT}"
DIODES = "* diodes\n.model 1N4148 D(IS=2.52n RS=0.568 N=1.752)\n.model 1N914 D(IS=2.52n)\n"
OPAMP = ".SUBCKT TL072 1 2 3 4 5\nR1 1 2 1G\n.ENDS\n"


def tarball(files: dict[str, bytes], links: tuple[str, ...] = ()) -> bytes:
    """A gzipped tarball of `files` (paths as given) and symbolic links named `links`."""
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w:gz") as tar:
        for name, data in files.items():
            info = tarfile.TarInfo(name)
            info.size = len(data)
            tar.addfile(info, io.BytesIO(data))
        for name in links:
            info = tarfile.TarInfo(name)
            info.type = tarfile.SYMTYPE
            info.linkname = "/etc/passwd"
            tar.addfile(info)
    return buf.getvalue()


GOOD = tarball({
    f"{TOP}/README.md": b"# not a model\n",
    f"{TOP}/Scripts/Supported.pickle": b"\x80\x04 not loaded",
    f"{TOP}/Models/Diode/diodes.lib": DIODES.encode(),
    f"{TOP}/Models/Operational/TL072.sub": OPAMP.encode(),
    f"{TOP}/Models/Operational/notes.txt": b"nothing to add here\n",
    f"{TOP}/Models/picture.png": b"\x89PNG\0\0\0binary",
}, links=(f"{TOP}/Models/link.lib",))  # fmt: skip


def commit_json(sha: str) -> bytes:
    return json.dumps(
        {"sha": sha, "commit": {"committer": {"date": "2026-11-27T14:07:03Z"}}}
    ).encode()


def faked(answers: dict[str, bytes | BaseException]) -> Callable[[str, float], IO[bytes]]:
    """A fetch answering each URL with its bytes, or raising its error."""

    def fetch(url: str, _timeout: float) -> IO[bytes]:
        answer = answers[url]
        if isinstance(answer, BaseException):
            raise answer
        return io.BytesIO(answer)

    return fetch


def github(
    sha: str = COMMIT, body: bytes | BaseException = GOOD
) -> Callable[[str, float], IO[bytes]]:
    return faked({cm.GITHUB.commit_url: commit_json(sha),
                  cm.GITHUB.tarball_url.format(commit=sha): body})  # fmt: skip


def http(code: int) -> urllib.error.HTTPError:
    return urllib.error.HTTPError("https://x", code, "no", {}, None)  # type: ignore[arg-type]


def quiet(_done: int, _of: int, _note: str) -> None:
    pass


def nothing_kept(cache: Path) -> bool:
    top = cm.root(cache)
    return cm.downloaded(cache) is None and (not top.exists() or not any(top.iterdir()))


def test_download_keeps_the_models_text_files_and_indexes_their_cards(tmp_path: Path) -> None:
    steps: list[tuple[int, int, str]] = []
    kept = cm.download(tmp_path, lambda d, o, n: steps.append((d, o, n)), github())
    assert (kept.commit, kept.date, kept.files, kept.cards) == (
        COMMIT,
        "2026-11-27T14:07:03Z",
        3,
        3,
    )
    assert kept.bytes == len(DIODES) + len(OPAMP) + len("nothing to add here\n")
    assert cm.downloaded(tmp_path) == kept
    where = cm.folder(tmp_path)
    assert where == tmp_path / "kicad-spice" / COMMIT
    files = sorted(p.relative_to(where).as_posix() for p in where.rglob("*") if p.is_file())
    assert files == ["Models/Diode/diodes.lib", "Models/Operational/TL072.sub",
                     "Models/Operational/notes.txt", "downloaded.json", "index.sqlite"]  # fmt: skip
    with sqlite3.connect(where / "index.sqlite") as db:
        rows = db.execute("SELECT * FROM cards ORDER BY name").fetchall()
    assert rows == [("1N4148", "D", "diode,led", 0, "Models/Diode/diodes.lib"),
                    ("1N914", "D", "diode,led", 0, "Models/Diode/diodes.lib"),
                    ("TL072", "SUBCKT", "opamp,mosfet,triode", 5,
                     "Models/Operational/TL072.sub")]  # fmt: skip
    assert {n for _d, _o, n in steps} == {"Downloading", "Unpacking", "Indexing"}
    assert all(0 <= d <= o for d, o, _n in steps)


def test_a_newer_download_replaces_the_older(tmp_path: Path) -> None:
    cm.download(tmp_path, quiet, github())
    newer = tarball({f"KiCad-Spice-Library-{NEWER}/Models/d.lib": DIODES.encode()})
    kept = cm.download(tmp_path, quiet, github(NEWER, newer))
    assert kept.commit == NEWER
    assert [p.name for p in cm.root(tmp_path).iterdir()] == [NEWER]


@pytest.mark.parametrize(("error", "said"), [
    (urllib.error.URLError("no route"), cm.NO_CONNECTION),
    (TimeoutError(), cm.NO_CONNECTION),
    (http(403), cm.REFUSED),
    (http(429), cm.REFUSED),
    (http(404), cm.MOVED),
    (http(500), "GitHub answered with an error (500)"),
])  # fmt: skip
def test_failures_to_reach_github_say_what_to_do_and_keep_nothing(
    tmp_path: Path, error: BaseException, said: str
) -> None:
    for fetch in (faked({cm.GITHUB.commit_url: error}), github(body=error)):
        with pytest.raises(cm.CommunityError) as caught:
            cm.download(tmp_path, quiet, fetch)
        assert said in str(caught.value)
        assert nothing_kept(tmp_path)


@pytest.mark.parametrize("body", [
    b"not a tarball at all",
    GOOD[: len(GOOD) // 2],  # cut off
    tarball({f"{TOP}/Models/../../escape.lib": DIODES.encode()}),
    tarball({"/etc/Models/abs.lib": DIODES.encode()}),
    tarball({f"{TOP}/README.md": b"no Models folder"}),
])  # fmt: skip
def test_a_broken_or_unexpected_download_is_refused_and_nothing_kept(
    tmp_path: Path, body: bytes
) -> None:
    with pytest.raises(cm.CommunityError, match="incomplete or not what was expected"):
        cm.download(tmp_path, quiet, github(body=body))
    assert nothing_kept(tmp_path)
    assert not (tmp_path / "escape.lib").exists()


def test_a_bad_commit_answer_is_refused(tmp_path: Path) -> None:
    with pytest.raises(cm.CommunityError, match="incomplete"):
        cm.download(tmp_path, quiet, faked({cm.GITHUB.commit_url: b"{}"}))


def test_too_large_a_download_or_file_is_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(cm, "MAX_DOWNLOAD", len(GOOD) - 1)
    with pytest.raises(cm.CommunityError, match="incomplete"):
        cm.download(tmp_path, quiet, github())
    monkeypatch.setattr(cm, "MAX_DOWNLOAD", 10 * len(GOOD))
    monkeypatch.setattr(cm, "MAX_FILE", len(OPAMP) - 1)
    with pytest.raises(cm.CommunityError, match="incomplete"):
        cm.download(tmp_path, quiet, github())
    assert nothing_kept(tmp_path)


def test_a_full_disk_says_so(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    def full(_tarball: Path, _models: Path) -> list[Path]:
        raise OSError(errno.ENOSPC, "No space left on device")

    monkeypatch.setattr(cm, "unpack", full)
    with pytest.raises(
        cm.CommunityError, match=r"Not enough space in the cache folder .*about 70 MB"
    ):
        cm.download(tmp_path, quiet, github())
    assert nothing_kept(tmp_path)


def test_a_half_done_download_is_not_kept_and_cleared_next_time(tmp_path: Path) -> None:
    half = cm.root(tmp_path) / ".download-x1"
    (half / "Models").mkdir(parents=True)
    unfinished = cm.root(tmp_path) / NEWER  # renamed but its record never written
    unfinished.mkdir()
    assert cm.downloaded(tmp_path) is None
    assert cm.status(tmp_path)["downloaded"] is None
    cm.download(tmp_path, quiet, github())
    assert [p.name for p in cm.root(tmp_path).iterdir()] == [COMMIT]


def test_one_download_at_a_time(tmp_path: Path) -> None:
    with cm._busy:
        with pytest.raises(cm.CommunityError, match="already downloading"):
            cm.download(tmp_path, quiet, github())
        with pytest.raises(cm.CommunityError, match="already downloading"):
            cm.remove(tmp_path)
        assert cm.status(tmp_path)["downloading"] is True


def test_status_and_remove(tmp_path: Path) -> None:
    before = cm.status(tmp_path)
    assert before == {"name": "KiCad-Spice-Library", "home": cm.HOME, "licence": "GPL-3.0",
                      "about": "about 13 MB", "downloading": False, "downloaded": None}  # fmt: skip
    cm.download(tmp_path, quiet, github())
    after = cm.status(tmp_path)["downloaded"]
    assert isinstance(after, dict) and after["commit"] == COMMIT and after["cards"] == 3
    cm.remove(tmp_path)
    assert cm.status(tmp_path) == before
    assert not cm.root(tmp_path).exists()
    cm.remove(tmp_path)  # nothing there: no error


def test_check_newer_compares_the_branch_with_the_kept_commit(tmp_path: Path) -> None:
    assert cm.check_newer(tmp_path, github())["newer"] is True  # nothing kept
    cm.download(tmp_path, quiet, github())
    assert cm.check_newer(tmp_path, github()) == {"newer": False, "commit": COMMIT,
                                                  "date": "2026-11-27T14:07:03Z"}  # fmt: skip
    assert cm.check_newer(tmp_path, github(NEWER))["newer"] is True
    with pytest.raises(cm.CommunityError, match="Couldn't reach GitHub"):
        cm.check_newer(tmp_path, faked({cm.GITHUB.commit_url: OSError("down")}))
