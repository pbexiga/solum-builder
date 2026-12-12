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
from solum.model_origin import collection_file

COMMIT = "a" * 40
NEWER = "b" * 40
TOP = f"KiCad-Spice-Library-{COMMIT}"
DIODES = "* diodes\n.model 1N4148 D(IS=2.52n RS=0.568 N=1.752)\n.model 1N914 D(IS=2.52n)\n"
OPAMP = ".SUBCKT TL072 1 2 3 4 5\nE1 5 0 1 2 1e5\n.ENDS\n"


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
        rows = db.execute("SELECT name, spice_type, part_types, nodes, file, kind FROM cards "
                          "ORDER BY name").fetchall()  # fmt: skip
    assert rows == [("1N4148", "D", "diode,led", 0, "Models/Diode/diodes.lib", "diode"),
                    ("1N914", "D", "diode,led", 0, "Models/Diode/diodes.lib", "diode"),
                    ("TL072", "SUBCKT", "opamp,mosfet,triode", 5,
                     "Models/Operational/TL072.sub", "opamp")]  # fmt: skip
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


# the search and the pick (K2, D-498): a collection with a part in several versions and copies
BJTS = """.model 2N3904 NPN(IS=1E-14 BF=300 mfg=NXP)
.model 2n3904-OnSemi npn IS=1.26e-10 BF=206
.model 2N3904_Cordell NPN(IS=7f BF=416)
.model 2N3904C NPN(IS=5f BF=500)
.model BC549C NPN(IS=1f BF=500)
.model 50%_part NPN(IS=1f)
"""
COPY = ".model 2N3904 NPN(IS=1E-14  BF=300 mfg=Philips)\n"  # the same card, another maker named
OTHER = ".model 2N3904 NPN(IS=2E-14 BF=250)\n"  # another card of that name
SUBCKTS = """* a 3-node subcircuit nothing says the kind of
.subckt 2N3904_avalanche c b e
R1 c e 1k
.ends
.subckt TL072 1 2 3 4 5
E1 5 0 1 2 1e5
.ends
.subckt CD4069UB in out vdd vss
M1 out in vss vss NI
M2 out in vdd vdd PI
.model NI NMOS
.model PI PMOS
.ends
.subckt BC109_ZX 1 2 3
Q1 1 2 3 Q109Z
.model Q109Z NPN(BF=300)
.ends
"""
BORDODYNOVS = f"{TOP}/Models/uncategorized/Bordodynovs Electronics Lib/cmp"
SEARCHED = tarball({
    f"{BORDODYNOVS}/standard.bjt": BJTS.encode(),
    f"{BORDODYNOVS}/Original/standard.bjt": COPY.encode(),
    f"{TOP}/Models/Manufacturer/NXP/bjt.lib": COPY.encode(),
    f"{TOP}/Models/uncategorized/spice_complete/bjt.lib": OTHER.encode(),
    f"{TOP}/Models/Operational/subs.lib": SUBCKTS.encode(),
})  # fmt: skip


@pytest.fixture
def searched(tmp_path: Path) -> Path:
    cm.download(tmp_path, quiet, github(body=SEARCHED))
    return tmp_path


def listed(found: dict[str, object]) -> list[tuple[str, str | None, list[tuple[str, str, int]]]]:
    parts = found["parts"]
    assert isinstance(parts, list)
    return [(p["part"], p["ours"], [(c["name"], c["folder"], c["copies"]) for c in p["cards"]])
            for p in parts]  # fmt: skip


def test_search_groups_a_parts_versions_ranked_with_copies_folded(searched: Path) -> None:
    found = cm.search(searched, "2n3904", ours=["2N3904", "BC549C", "TL072"])
    assert listed(found) == [
        ("2N3904", "2N3904", [
            ("2N3904", "Manufacturer/NXP", 2),  # a maker's folder first; its two copies folded in
            ("2N3904", "spice_complete", 0),  # then spice_complete: another card, kept
            ("2n3904-OnSemi", "Bordodynovs/cmp", 0),  # then the rest, the shorter name first
            ("2N3904_Cordell", "Bordodynovs/cmp", 0),
        ]),
        ("2N3904C", None, [("2N3904C", "Bordodynovs/cmp", 0)]),  # a part of its own
    ]  # fmt: skip
    parts = found["parts"]
    assert isinstance(parts, list)
    assert [c["suggested"] for c in parts[0]["cards"]] == [True, False, False, False]
    assert found["downloaded"] is True and found["more"] is False
    assert found["hidden"] == 1  # 2N3904_avalanche: nothing says its kind (D-500)


def test_search_names_a_card_already_added_its_copies_too(searched: Path) -> None:
    """D-507: added from one copy, the listed copy says so; another card of the part not."""
    added = {("Models/uncategorized/Bordodynovs Electronics Lib/cmp/Original/standard.bjt",
              "2N3904"): "2N3904-kicad"}  # fmt: skip
    found = cm.search(searched, "2n3904", added=added)["parts"]
    assert isinstance(found, list)
    assert [c["added"] for c in found[0]["cards"]] == ["2N3904-kicad", None, None, None]
    assert all(c["added"] is None for c in cm.search(searched, "2n3904")["parts"][0]["cards"])
    # every model of the part the user has, however added, on the part (two names: both)
    yours = {"2N3904-kicad": "2N3904", "2N3904-mine": "Q2N3904X", "mine-b": "2n3904_b",
             "X": "BC549C"}  # fmt: skip
    parts = cm.search(searched, "2n3904", yours=yours)["parts"]
    assert isinstance(parts, list)
    assert [(p["part"], p["yours"]) for p in parts] == [
        ("2N3904", ["2N3904-kicad", "2N3904-mine", "mine-b"]), ("2N3904C", [])]  # fmt: skip


def test_a_community_source_url_gives_its_commit_and_file() -> None:
    url = f"{cm.HOME}/blob/abc123/Models/Some%20Lib/x.lib"
    assert collection_file(url) == ("abc123", "Models/Some Lib/x.lib")
    assert collection_file("acme.lib") is None


def test_search_by_kind_and_substring(searched: Path) -> None:
    assert [p for p, _o, _c in listed(cm.search(searched, "3904", "other"))] == ["2N3904"]
    assert listed(cm.search(searched, "3904", "other"))[0][2] == [
        ("2N3904_avalanche", "Operational", 0)]  # fmt: skip
    assert cm.search(searched, "3904", "other")["hidden"] == 0  # shown, so none hidden
    assert [p for p, _o, _c in listed(cm.search(searched, "07", "opamp"))] == ["TL072"]
    assert listed(cm.search(searched, "549"))[0][:2] == ("BC549C", None)
    assert listed(cm.search(searched, "50%")) == [
        ("50%", None, [("50%_part", "Bordodynovs/cmp", 0)])
    ]
    assert listed(cm.search(searched, "%_p")) == listed(cm.search(searched, "50%"))
    assert listed(cm.search(searched, "x%x")) == []  # % and _ are letters, not wildcards


def test_search_answers_nothing_before_two_characters_or_a_download(
    searched: Path, tmp_path_factory: pytest.TempPathFactory
) -> None:
    nothing = {"parts": [], "more": False, "hidden": 0}
    assert cm.search(searched, " 2 ") == {"downloaded": True, **nothing}
    empty = tmp_path_factory.mktemp("none")
    assert cm.search(empty, "2n3904") == {"downloaded": False, **nothing}


def test_search_stops_after_whole_parts_past_its_limit(
    searched: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(cm, "SEARCH_MAX", 2)
    found = cm.search(searched, "2n3904")
    assert [p for p, _o, _c in listed(found)] == ["2N3904"]  # its four versions all kept
    assert found["more"] is True


def test_an_index_from_an_older_version_is_rebuilt(searched: Path) -> None:
    where = cm.folder(searched)
    assert where is not None
    with sqlite3.connect(where / "index.sqlite") as db:
        db.execute("DROP TABLE cards")
        db.execute("CREATE TABLE cards (name TEXT)")
        db.execute("PRAGMA user_version = 0")
    db.close()
    assert listed(cm.search(searched, "bc549"))[0][0] == "BC549C"
    (where / "index.sqlite").unlink()
    assert listed(cm.search(searched, "bc549"))[0][0] == "BC549C"


def test_card_file_reads_only_a_file_the_index_holds(searched: Path) -> None:
    text, commit = cm.card_file(searched, "Models/Operational/subs.lib")
    assert text == SUBCKTS and commit == COMMIT
    for wrong in ("../downloaded.json", "Models/Operational/../../downloaded.json",
                  "/etc/passwd", "index.sqlite", "Models/Operational/none.lib"):  # fmt: skip
        with pytest.raises(cm.CommunityError, match="isn't in the downloaded"):
            cm.card_file(searched, wrong)
    cm.remove(searched)
    with pytest.raises(cm.CommunityError, match="Search again"):
        cm.card_file(searched, "Models/Operational/subs.lib")


def test_record_source_names_the_file_at_the_commit() -> None:
    from solum.model_origin import card_origin

    source = cm.record_source("Models/Transistor/BJT/BJT.lib", "2N3904", COMMIT)
    assert source.url == f"{cm.HOME}/blob/{COMMIT}/Models/Transistor/BJT/BJT.lib"
    assert (source.original, source.card) == ("Added by you", "2N3904")
    assert "GPL-3.0" in source.licence
    spaced = cm.record_source("Models/uncategorized/Bordodynovs Electronics Lib/a.lib", "X", COMMIT)
    assert card_origin({"source": spaced.model_dump()}) == (
        "user", "the KiCad-Spice-Library's Models/uncategorized/Bordodynovs Electronics Lib/a.lib"
        " at aaaaaaa")  # fmt: skip
    assert card_origin({"source": {"url": "mine.lib", "original": "Added by you"}}) == (
        "user", "mine.lib")  # fmt: skip


def test_the_same_part_by_name() -> None:
    """D-508: the model that's the same part as a missing one: by its name's part (the
    shortest id of it), or ours under another number; never itself."""
    ids = ["1N4148", "1N4148W", "2N3904", "CD4049UB", "LM13700"]
    names = ["1N4148-kicad", "1n4148_Fairchild", "2N3904/NXP", "CD4069UB-kicad", "lm13600",
             "J999", "1N4148", "1N4148W-kicad"]  # fmt: skip
    assert [cm.same_part(n, ids) for n in names] == [
        "1N4148", "1N4148", "2N3904", "CD4049UB", "LM13700", None, None, "1N4148W"]  # fmt: skip


def test_part_of_and_digests() -> None:
    names = ("2n3904-OnSemi", "2N3904_Cordell", "TL072/301/TI", "BC549C", "-odd")
    assert [cm.part_of(n) for n in names] == ["2n3904", "2n3904", "tl072", "bc549c", "-odd"]
    said = cm.digests(BJTS + COPY + SUBCKTS)
    # the last card of that name, its maker left out
    assert said["2n3904"] == ".model 2n3904 npn(is=1e-14 bf=300 )"
    assert said["tl072"] == ".subckt tl072 1 2 3 4 5\ne1 5 0 1 2 1e5\n.ends"


def test_search_lists_transistor_and_inverter_subcircuits_and_ours_by_another_name(
    searched: Path,
) -> None:
    """D-501: a wrapped transistor is a BJT; a 4069 an inverter, and a part we have (our
    CD4049UB, `OURS_ALSO`)."""
    assert [(p, [c[0] for c in cards]) for p, _o, cards in listed(
        cm.search(searched, "zx", "bjt"))] == [("BC109", ["BC109_ZX"])]  # fmt: skip
    assert listed(cm.search(searched, "4069", "inverter", ours=["CD4049UB"])) == [
        ("CD4069UB", "CD4049UB", [("CD4069UB", "Operational", 0)])]  # fmt: skip
    assert listed(cm.search(searched, "4069", "inverter"))[0][1] is None  # without ours, no
