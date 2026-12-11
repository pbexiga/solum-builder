"""A community card beside our model through real ngspice (D-499): our record's datasheet
figures measured on their card, and the Characteristics with theirs over ours."""

from pathlib import Path

import pytest

from solum.model_compare import compare, compare_apart
from solum.models import ModelError, load_models
from solum.sim.native import NativeNgspice
from solum.simulate import Simulator

pytestmark = pytest.mark.sim
LIBRARY = load_models([Path(__file__).parents[2] / "library" / "models"])
# the collection's AC127 (Models/Transistor/BJT/BJT.lib, 2026-11-27): a generic germanium card
AC127 = (".MODEL AC127 NPN(IS=5u ISC=5u ISE=600n IKF=300m ITF=300m NC=2 NE=2 BF=160 BR=5 "
         "RB=100 RC=1.5 vaf=50 var=50 CJC=200p CJE=60p TR=3u TF=600n FC=0.5 eg=0.72 VJC=0.4 "
         "VJE=0.4 VTF=4 MJC=0.333 MJE=0.333 XTB=1.5 XTF=6 XTI=3)\n")  # fmt: skip


def test_their_card_measured_as_ours_was(engine: NativeNgspice) -> None:
    found = compare(AC127, "AC127", "AC127-kicad", LIBRARY.get("AC127"), LIBRARY,
                    Simulator(engine, LIBRARY))  # fmt: skip
    ours = LIBRARY.get("AC127").info.validation
    assert (found.ours, found.theirs) == ("AC127", "AC127-kicad")
    assert len(found.rows) == sum(1 for v in ours if v.datasheet is not None)
    assert all(r["ours_meets"] for r in found.rows)  # our fit meets its sheet
    sat = [r for r in found.rows if r["quantity"] == "vce_sat"]
    assert sat and not any(r["theirs_meets"] for r in sat)  # theirs about twice Siemens' limit
    assert [f["name"] for f in found.figures] == ["DC gain", "VBE", "Output curves"]
    assert {s["model"] for s in found.figures[0]["series"]} == {"AC127", "AC127-kicad"}
    assert "AC127-kicad" not in LIBRARY  # nothing imported


def test_a_card_that_cant_be_our_parts_type_is_refused_apart() -> None:
    with pytest.raises(ModelError, match="can't be a bjt"):
        compare_apart(".model D9 D(IS=1n)\n", "D9", "D9-kicad", "AC127", LIBRARY)


def test_an_inverter_subcircuit_compared_on_one_supply(engine: NativeNgspice) -> None:
    """D-501: a CMOS inverter `.subckt` (here our own CD4049UB card as a user's) beside ours,
    its pins as first guessed, six to a package; an inverter's checks run on one supply,
    said so (not ±)."""
    text = (
        Path(__file__).parents[2] / "library" / "models" / "inverter" / "CD4049UB.lib"
    ).read_text()
    found = compare(text, "CD4049UB_INV", "CD4049UB-kicad", LIBRARY.get("CD4049UB"), LIBRARY,
                    Simulator(engine, LIBRARY))  # fmt: skip
    assert [r["at"] for r in found.rows][:2] == ["on 5 V", "on 5 V, out at 400 mV"]
    assert all(r["theirs_meets"] in (True, None) for r in found.rows)  # the same card
