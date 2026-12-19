"""The Mac app installing a newer release of itself (D-518), on Linux: the download checked
against GitHub's digest, the new app copied out of the disk image, and the helper that
swaps the two, run for real with stand-ins for macOS's programs."""

import hashlib
import io
import json
import os
import plistlib
import shutil
import subprocess
import sys
import threading
import time
from pathlib import Path
from typing import IO, Any

import pytest

from solum.desktop import install
from solum.desktop.install import InstallError
from solum.updates import Release

BODY = b"a disk image" * 1000
DIGEST = hashlib.sha256(BODY).hexdigest()


def release(**over: Any) -> Release:
    base = {"version": "9.0.0", "url": "https://github.com/o/r/releases/tag/v9.0.0",
            "dmg": "https://github.com/o/r/releases/download/v9.0.0/Solum-Builder-9.0.0.dmg",
            "sha256": DIGEST, "size": len(BODY)}  # fmt: skip
    return Release(**{**base, **over})


def fetch_of(body: bytes | Exception) -> Any:
    def fetch(_url: str, _timeout: float) -> IO[bytes]:
        if isinstance(body, Exception):
            raise body
        return io.BytesIO(body)

    return fetch


def make_app(at: Path, version: str) -> Path:
    (at / "Contents" / "MacOS").mkdir(parents=True)
    with (at / "Contents" / "Info.plist").open("wb") as f:
        plistlib.dump({"CFBundleShortVersionString": version}, f)
    (at / "Contents" / "MacOS" / "Solum Builder").write_text(version)
    return at


def test_the_bundle_an_executable_runs_from() -> None:
    app = Path("/Applications/Solum Builder.app")
    assert install.bundle_of(app / "Contents" / "MacOS" / "Solum Builder") == app
    assert install.bundle_of(Path("/usr/bin/python3")) is None
    assert install.bundle_of(Path("/x/Thing/Contents/MacOS/prog")) is None  # not a .app


def test_what_stops_it_replacing_itself(tmp_path: Path) -> None:
    app = make_app(tmp_path / "Solum Builder.app", "1.7.0")
    assert install.install_problem(app, release()) is None
    assert install.install_problem(None, release()) == install.NOT_A_BUNDLE
    moved = Path("/private/var/folders/x/AppTranslocation/ABC/d/Solum Builder.app")
    assert install.install_problem(moved, release()) == install.TRANSLOCATED
    assert install.install_problem(app, release(dmg=None, sha256=None)) == install.NO_DOWNLOAD
    assert install.install_problem(app, None) == install.NO_DOWNLOAD


@pytest.mark.skipif(os.geteuid() == 0, reason="root may write anywhere")
def test_a_folder_it_cant_write_says_so(tmp_path: Path) -> None:
    folder = tmp_path / "Apps"
    app = make_app(folder / "Solum Builder.app", "1.7.0")
    folder.chmod(0o555)
    try:
        problem = install.install_problem(app, release())
    finally:
        folder.chmod(0o755)
    assert problem and str(folder) in problem and "Download" in problem


def test_the_download_is_kept_only_when_its_digest_matches(tmp_path: Path) -> None:
    seen: list[tuple[int, int | None]] = []
    dmg = install.download(release(), tmp_path, lambda d, t: seen.append((d, t)), fetch_of(BODY))
    assert dmg == tmp_path / "Solum-Builder-9.0.0.dmg"
    assert dmg.read_bytes() == BODY
    assert seen[-1] == (len(BODY), len(BODY))
    with pytest.raises(InstallError, match="didn't match the checksum"):
        install.download(release(version="9.0.1"), tmp_path, fetch=fetch_of(BODY + b"!"))
    assert sorted(p.name for p in tmp_path.iterdir()) == ["Solum-Builder-9.0.0.dmg"]


def test_a_broken_download_leaves_nothing(tmp_path: Path) -> None:
    with pytest.raises(InstallError, match="stopped before it finished"):
        install.download(release(), tmp_path, fetch=fetch_of(TimeoutError()))
    assert list(tmp_path.iterdir()) == []


@pytest.mark.parametrize(
    "url",
    [
        "http://github.com/o/r/x.dmg",  # plain HTTP off this machine
        "file:///etc/passwd",
        "ftp://127.0.0.1/x.dmg",
    ],
)
def test_only_https_or_this_machine(tmp_path: Path, url: str) -> None:
    with pytest.raises(InstallError):
        install.download(release(dmg=url), tmp_path, fetch=fetch_of(BODY))


def test_plain_http_to_this_machine_is_the_fake_server(tmp_path: Path) -> None:
    dmg = install.download(release(dmg="http://127.0.0.1:9911/x.dmg"), tmp_path,
                           fetch=fetch_of(BODY))  # fmt: skip
    assert dmg.exists()


class FakeMac:
    """`hdiutil` and `ditto` as `run` sees them: attach makes the image's app, ditto copies."""

    def __init__(self, version: str) -> None:
        self.version = version
        self.calls: list[str] = []

    def __call__(self, cmd: list[str], **_kw: Any) -> subprocess.CompletedProcess[bytes]:
        self.calls.append(cmd[0] if cmd[0] != "hdiutil" else f"hdiutil {cmd[1]}")
        if cmd[:2] == ["hdiutil", "attach"]:
            make_app(Path(cmd[cmd.index("-mountpoint") + 1]) / "Solum Builder.app", self.version)
        elif cmd[0] == "ditto":
            shutil.copytree(cmd[1], cmd[2], symlinks=True)
        return subprocess.CompletedProcess(cmd, 0)


def test_unpack_copies_the_new_app_beside_the_old(tmp_path: Path) -> None:
    app = make_app(tmp_path / "Solum Builder.app", "1.7.0")
    mac = FakeMac("9.0.0")
    new = install.unpack(tmp_path / "x.dmg", app, "9.0.0", run=mac)
    assert new == tmp_path / ".Solum Builder-new.app"
    assert (new / "Contents" / "MacOS" / "Solum Builder").read_text() == "9.0.0"
    assert mac.calls == ["hdiutil attach", "ditto", "hdiutil detach"]


def test_unpack_refuses_an_image_of_another_version(tmp_path: Path) -> None:
    app = make_app(tmp_path / "Solum Builder.app", "1.7.0")
    mac = FakeMac("8.0.0")
    with pytest.raises(InstallError, match=r"doesn't hold Solum Builder 9\.0\.0"):
        install.unpack(tmp_path / "x.dmg", app, "9.0.0", run=mac)
    assert mac.calls == ["hdiutil attach", "hdiutil detach"]  # let go of all the same
    assert not (tmp_path / ".Solum Builder-new.app").exists()


def test_finish_deletes_the_old_copy_only_for_its_version(tmp_path: Path) -> None:
    app = tmp_path / "Solum Builder.app"
    old = make_app(install.beside(app, "old"), "1.7.0")
    marker = tmp_path / "update.json"
    install.begin(marker, app, "9.0.0")
    assert not install.finish(marker, "1.7.0")  # the old one, put back: not its update
    assert marker.exists() and old.exists()
    assert install.finish(marker, "9.0.0")
    assert not marker.exists() and not old.exists()
    assert not install.finish(marker, "9.0.0")  # nothing under way


def test_finish_never_deletes_a_folder_it_didnt_name(tmp_path: Path) -> None:
    marker = tmp_path / "update.json"
    keep = tmp_path / "keep"
    keep.mkdir()
    marker.write_text(json.dumps({"version": "9.0.0", "old": str(keep)}))
    assert install.finish(marker, "9.0.0")
    assert keep.exists()


# The helper, for real, with `opener` standing in for macOS's `open`: a script that records
# the app it was asked to open and, as the new app would, finishes the update (or doesn't).
OPENER = """#!/bin/sh
echo "$1 $(cat "$1/Contents/MacOS/Solum Builder")" >> "{opened}"
{finish}
"""


def swap(tmp_path: Path, starts: bool, quit_wait: int = 5) -> tuple[Path, Path, list[str], str]:
    app = make_app(tmp_path / "Solum Builder.app", "1.7.0")
    make_app(install.beside(app, "new"), "9.0.0")
    marker, opened = tmp_path / "update.json", tmp_path / "opened"
    install.begin(marker, app, "9.0.0")
    finish = (
        f'[ "$(cat "$1/Contents/MacOS/Solum Builder")" = 9.0.0 ] && '
        f'{sys.executable} -c "from pathlib import Path; from solum.desktop.install import '
        f"finish; finish(Path('{marker}'), '9.0.0')\""
        if starts
        else ""
    )
    opener = tmp_path / "open"
    opener.write_text(OPENER.format(opened=opened, finish=finish))
    opener.chmod(0o755)
    quitting = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(0.6)"])
    threading.Thread(target=quitting.wait).start()  # reaped as launchd would: no zombie
    command = install.swap_command(quitting.pid, app, marker, str(opener), start_wait=2,
                                   quit_wait=quit_wait)  # fmt: skip
    done = subprocess.run(command, capture_output=True, text=True, timeout=30, check=False,
                          env={**os.environ, "PYTHONPATH": str(Path.cwd())})  # fmt: skip
    return app, marker, opened.read_text().splitlines(), done.stdout


def test_the_helper_swaps_and_the_new_one_cleans_up(tmp_path: Path) -> None:
    app, marker, opened, said = swap(tmp_path, starts=True)
    assert (app / "Contents" / "MacOS" / "Solum Builder").read_text() == "9.0.0"
    assert opened == [f"{app} 9.0.0"]
    assert not marker.exists()
    assert not install.beside(app, "old").exists() and not install.beside(app, "new").exists()
    assert "the new app started" in said


def test_a_new_app_that_doesnt_start_gives_the_old_one_back(tmp_path: Path) -> None:
    app, marker, opened, said = swap(tmp_path, starts=False)
    assert (app / "Contents" / "MacOS" / "Solum Builder").read_text() == "1.7.0"
    assert opened == [f"{app} 9.0.0", f"{app} 1.7.0"]
    assert not marker.exists()
    assert not install.beside(app, "old").exists()
    assert "putting the old one back" in said


def test_an_app_that_never_quits_changes_nothing(tmp_path: Path) -> None:
    app = make_app(tmp_path / "Solum Builder.app", "1.7.0")
    make_app(install.beside(app, "new"), "9.0.0")
    marker = tmp_path / "update.json"
    install.begin(marker, app, "9.0.0")
    stays = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(30)"])
    try:
        started = time.monotonic()
        done = subprocess.run(install.swap_command(stays.pid, app, marker, "/bin/true",
                                                   quit_wait=1),
                              capture_output=True, text=True, timeout=30, check=False)  # fmt: skip
        assert time.monotonic() - started < 10
    finally:
        stays.kill()
    assert done.returncode == 1 and "didn't quit" in done.stdout
    assert (app / "Contents" / "MacOS" / "Solum Builder").read_text() == "1.7.0"
    assert not install.beside(app, "new").exists() and not marker.exists()
