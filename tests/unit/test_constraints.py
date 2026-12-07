"""requirements.txt pins every package pyproject.toml asks for (D-469)."""

import re
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
NAME = re.compile(r"^\s*([A-Za-z0-9][A-Za-z0-9._-]*)")


def canonical(name: str) -> str:
    """A package name as pip compares them (PEP 503)."""
    return re.sub(r"[-_.]+", "-", name).lower()


def asked_for(pyproject: dict[str, object]) -> set[str]:
    """Every package the project and its extras depend on."""
    project = pyproject["project"]
    assert isinstance(project, dict)
    lines = list(project["dependencies"])
    for extra in project["optional-dependencies"].values():
        lines += extra
    return {canonical(m.group(1)) for line in lines if (m := NAME.match(line))}


def pinned(text: str) -> dict[str, str]:
    """Name → version for each `name==version` line."""
    found = {}
    for line in text.splitlines():
        m = re.match(r"^([A-Za-z0-9][A-Za-z0-9._-]*)==([^\s;]+)", line)
        if m:
            found[canonical(m.group(1))] = m.group(2)
    return found


def test_every_dependency_is_pinned() -> None:
    pyproject = tomllib.loads((ROOT / "pyproject.toml").read_text())
    pins = pinned((ROOT / "requirements.txt").read_text())
    missing = sorted(asked_for(pyproject) - pins.keys())
    assert not missing, f"not in requirements.txt: {missing}; run make constraints"


def test_pins_are_read_with_their_markers_and_odd_spellings() -> None:
    text = "# header\nPyYAML==6.0.2\npyobjc-core==13.1 ; sys_platform == 'darwin'\n"
    assert pinned(text) == {"pyyaml": "6.0.2", "pyobjc-core": "13.1"}
    assert canonical("Typing_Extensions") == "typing-extensions"
