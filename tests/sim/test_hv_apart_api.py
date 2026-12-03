"""The server's *Lay it out for me* takes the circuit's DC (`dc_of`), so high voltage is
kept a hole apart (D-450): a 250 V divider whose starting board has V+ beside ground
comes back with no two nets far apart on neighbouring strips."""

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from solum.api.app import create_app
from solum.circuit.build import CircuitBuilder
from solum.circuit.io import circuit_to_dict
from solum.config import load_settings
from solum.guides import footprint_table
from solum.models import load_models
from solum.stripboard.board import layout_from_data
from solum.stripboard.compact import close, problem

pytestmark = pytest.mark.sim
LIBRARY = Path(__file__).resolve().parents[2] / "library"


def test_lay_it_out_keeps_high_voltage_apart_from_the_circuit_s_own_dc() -> None:
    divider = (CircuitBuilder().rail("V+", 250).part("R1", "resistor", "V+", "a", value="470k")
               .part("R2", "resistor", "a", "GND", value="470k")
               .part("C1", "capacitor", "V+", "GND", value="100n", kind="film")
               .part("C2", "capacitor", "a", "GND", value="100n", kind="film").build())  # fmt: skip
    models, table = load_models([LIBRARY / "models"]), footprint_table(LIBRARY)
    pb = problem(None, divider, models, table, volts={"V+": 250.0, "a": 125.0, "GND": 0.0})
    assert close(pb, pb.base, models, table) == 1
    got = TestClient(create_app(load_settings())).post(
        "/api/stripboard/compact", json={"circuit": circuit_to_dict(divider)}
    )
    assert got.status_code == 200, got.text
    assert close(pb, layout_from_data(got.json()["stripboard"]), models, table) == 0
