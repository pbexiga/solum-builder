"""solum-engine's binding without the engine (it plays in tests/sim/test_realtime_native.py)."""

import _ctypes
from pathlib import Path

import pytest

from solum.realtime.native import Library, RealtimeUnavailable, load_library


def test_without_the_engine_it_says_what_to_do(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("SOLUM_ENGINE_DIR", raising=False)
    with pytest.raises(RealtimeUnavailable, match=r"isn't installed.*SOLUM_ENGINE_DIR"):
        load_library()


def test_a_folder_without_it_is_named(tmp_path: Path) -> None:
    with pytest.raises(RealtimeUnavailable, match=str(tmp_path)):
        load_library(str(tmp_path))


def test_an_older_one_says_to_build_it_again() -> None:
    """Any other library stands in for one without today's functions."""
    with pytest.raises(RealtimeUnavailable, match="older one"):
        Library(Path(_ctypes.__file__))
