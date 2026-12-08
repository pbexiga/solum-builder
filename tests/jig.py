"""Blocks for the tests: a core block by id, with some values changed; the jig that makes
one runnable is `solum.circuit.build.jig` (Help → Loading uses it too, D-424)."""

from pathlib import Path
from typing import Any

from solum.circuit.build import FAR, JIG_LOAD, JIG_RS, JIG_VREF, jig
from solum.circuit.io import load_circuit
from solum.circuit.schema import Circuit
from solum.store import resolve_id

BLOCKS = Path(__file__).parents[1] / "library" / "blocks"


def core_block(block_id: str) -> Circuit:
    """A core block by id: its current version, or a version's id."""
    found = resolve_id((p.stem for p in BLOCKS.glob("*.json")), block_id)
    return load_circuit(BLOCKS / f"{found}.json")


def one_board(plain: dict[str, Any], name: str = "A") -> dict[str, Any]:
    """A circuit file's fields for one board (v52, D-477): `plain` (a board's plain form,
    as `layout_data` writes it) as board `name`, the one to build. `{**data, **one_board(b)}`."""
    return {"boards": [{"name": name, "layout": plain}], "build": name}


def with_values(block: Circuit, values: dict[str, dict[str, Any]]) -> Circuit:
    """`block` with some parts' fields changed (`{"VR1": {"rotation": 0.3}}`)."""
    for ref, fields in values.items():
        block = block.with_part(ref, **fields)
    return block


__all__ = [
    "BLOCKS",
    "FAR",
    "JIG_LOAD",
    "JIG_RS",
    "JIG_VREF",
    "core_block",
    "jig",
    "one_board",
    "with_values",
]
