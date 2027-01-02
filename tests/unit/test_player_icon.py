"""solum-player's icon is the one the brand's mark and colours give (D-1078)."""

import importlib.util
import re
from pathlib import Path

import pytest

SCRIPT = Path(__file__).parents[2] / "scripts" / "player_icon.py"
_spec = importlib.util.spec_from_file_location("player_icon", SCRIPT)
assert _spec is not None and _spec.loader is not None
player_icon = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(player_icon)


@pytest.mark.parametrize(("name", "small"), [("solum-player", False), ("solum-player-small", True)])
def test_the_icon_kept_is_the_one_the_brand_gives(name: str, small: bool) -> None:
    kept = (player_icon.OUT / f"{name}.svg").read_text("utf-8")
    assert kept == player_icon.drawing(small), "run scripts/player_icon.py again"


def test_the_mark_is_in_it_as_it_is() -> None:
    letters = re.search(r'<path fill="[^"]+" d="[^"]+"/>', player_icon.MARK.read_text("utf-8"))
    assert letters is not None
    assert letters[0] in player_icon.drawing(small=False)
    assert letters[0] not in player_icon.drawing(small=True)
