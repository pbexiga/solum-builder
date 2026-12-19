"""Shared test fixtures. Circuits are built with `solum.circuit.build.CircuitBuilder`
(the one circuit builder, also used by the app's part views)."""

from collections.abc import Callable
from pathlib import Path

import pytest

import solum
from solum.circuit.build import CircuitBuilder

REPO = Path(__file__).resolve().parent.parent
LAYERS = ("unit", "sim", "acceptance", "parity", "rules", "ui")


def pytest_collection_modifyitems(items: list[pytest.Item]) -> None:
    """Mark each test with its layer, taken from its folder under tests/."""
    for item in items:
        parts = Path(str(item.fspath)).relative_to(REPO / "tests").parts
        if parts and parts[0] in LAYERS and parts[0] != "unit":
            item.add_marker(getattr(pytest.mark, parts[0]))


@pytest.fixture
def circuit() -> Callable[..., CircuitBuilder]:
    """Factory for fresh `CircuitBuilder`s."""
    return CircuitBuilder


@pytest.fixture
def repo() -> Path:
    return REPO


@pytest.fixture(autouse=True)
def not_a_release_build(monkeypatch: pytest.MonkeyPatch) -> None:
    """Every test runs as a build the release run didn't make, even where it wrote
    `solum/_build.py` before running them (the Mac build, D-517): a test that wants a
    release build puts its own in (`test_the_release_run_repo_wins`)."""
    monkeypatch.setitem(__import__("sys").modules, "solum._build", None)  # import fails
    monkeypatch.delattr(solum, "_build", raising=False)
