"""Check that every model record's datasheet link still answers (`make links`, a step of
every release: docs/maintain/release.md; D-489).

A link that fails is replaced in its record by the maker's current page for the sheet, or
by a Wayback Machine copy (https://web.archive.org/) where the maker no longer publishes
it. Some sites refuse a script now and then: run it again before replacing a link, and
open a refused one in a browser.
"""

import json
import sys
import urllib.error
import urllib.request
from collections.abc import Iterable
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.parse import urlparse

from solum.model_import import is_web_link

MODELS = Path(__file__).resolve().parents[1] / "library" / "models"
TIMEOUT = 45.0  # seconds a site gets to answer
WORKERS = 8
AGENT = "Mozilla/5.0"  # a generic browser's name: some makers refuse anything else
# sites that refuse any script but open in a browser (checked by hand, 2026-12-09): a link
# to one is listed to open by hand, not failed
BY_HAND = ("alltransistors.com", "www.analog.com")


def datasheet_links(records: Iterable[Path]) -> tuple[dict[str, list[str]], list[str]]:
    """({link: the models whose record gives it}, [what's wrong with a record's own link]):
    a record with no link, or one that isn't a web address alone."""
    links: dict[str, list[str]] = {}
    wrong: list[str] = []
    for path in sorted(records):
        record = json.loads(path.read_text(encoding="utf-8"))
        link = record.get("datasheet", "")
        if not link:
            wrong.append(f"{record['id']}: no datasheet link")
        elif not is_web_link(link):
            wrong.append(f"{record['id']}: its datasheet link isn't a web address alone: {link}")
        else:
            links.setdefault(link, []).append(record["id"])
    return links, wrong


def answers(link: str) -> str | None:
    """None when the link answers with a page or a file; else why not, in words. Asks for
    the first kilobyte only (many sites refuse a HEAD)."""
    request = urllib.request.Request(link, headers={"User-Agent": AGENT, "Range": "bytes=0-1023"})
    try:
        with urllib.request.urlopen(request, timeout=TIMEOUT) as response:
            response.read(1024)
    except urllib.error.HTTPError as err:
        return f"the site answered {err.code} {err.reason}"
    except (urllib.error.URLError, OSError) as err:
        return f"no answer ({getattr(err, 'reason', err)})"
    return None


def main() -> int:
    links, wrong = datasheet_links(p for p in MODELS.glob("*/*.json"))
    with ThreadPoolExecutor(WORKERS) as pool:
        found = zip(links, pool.map(answers, links), strict=True)
        refused = {link: why for link, why in found if why}
    by_hand = [link for link in refused if urlparse(link).netloc in BY_HAND]
    failed = {link: why for link, why in refused.items() if link not in by_hand}
    for line in wrong:
        print(line)
    for link, why in failed.items():
        print(f"{', '.join(links[link])}: {why}: {link}")
    for link in by_hand:
        print(f"{', '.join(links[link])}: its site refuses scripts; open it by hand: {link}")
    print(f"{len(links) - len(refused)} of {len(links)} links answer"
          f"{f', {len(by_hand)} to open by hand' if by_hand else ''}"
          f"{f'; {len(wrong)} records to fix' if wrong else ''}.")  # fmt: skip
    return 1 if failed or wrong else 0


if __name__ == "__main__":
    sys.exit(main())
