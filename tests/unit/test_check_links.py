"""`make links`' offline part (D-489): which records give which link, and which records'
links aren't web addresses at all. Asking the sites is the script's, not a test's."""

import importlib.util
import json
from pathlib import Path

SCRIPT = Path(__file__).parents[2] / "scripts" / "check_links.py"
_spec = importlib.util.spec_from_file_location("check_links", SCRIPT)
assert _spec is not None and _spec.loader is not None
links_script = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(links_script)
datasheet_links, MODELS = links_script.datasheet_links, links_script.MODELS


def _record(folder: Path, mid: str, link: str) -> Path:
    path = folder / f"{mid}.json"
    path.write_text(json.dumps({"id": mid, "datasheet": link}), encoding="utf-8")
    return path


def test_links_are_gathered_and_bad_ones_named(tmp_path: Path) -> None:
    records = [
        _record(tmp_path, "TL071", "https://www.ti.com/lit/ds/symlink/tl072.pdf"),
        _record(tmp_path, "TL072", "https://www.ti.com/lit/ds/symlink/tl072.pdf"),
        _record(tmp_path, "X1", ""),
        _record(tmp_path, "X2", "www.example.com/x.pdf (a copy)"),
    ]
    links, wrong = datasheet_links(records)
    assert links == {"https://www.ti.com/lit/ds/symlink/tl072.pdf": ["TL071", "TL072"]}
    assert wrong == [
        "X1: no datasheet link",
        "X2: its datasheet link isn't a web address alone: www.example.com/x.pdf (a copy)",
    ]


def test_every_stock_record_gives_a_web_address() -> None:
    _, wrong = datasheet_links(MODELS.glob("*/*.json"))
    assert wrong == []
