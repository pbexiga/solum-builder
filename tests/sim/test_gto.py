"""The 12AX7 at real voltages, against one unit's readings: the Soldano Supercharger GTO's
audio section, built here from its service schematic (elektrotanya.com,
"soldano_supercharger-gto_sch.pdf", dated 17/10/05, its author unknown; downloaded by the
user, V7b), with its supplies A and B as the DC sources the drawing prints, 319 V and 321 V.

The drawing prints each plate's and cathode's voltage, read on one unit (a 12AX7 varies
from one to the next), so the tolerances are loose and were set before simulating: plates
±10 %, cathodes ±15 % (printed to a tenth of a volt). Neither tube starter prints its
plates (the King Nothing and Black Eye give only their supplies' labels), so this is the
check that the model holds at full voltage. The Black Eye (D-458) draws the same audio
section with the same values on one supply. The GTO itself, mains powered, waits for the
AC round; these readings will be its acceptance checks.
"""

from pathlib import Path

import pytest

from solum.circuit.build import CircuitBuilder
from solum.circuit.schema import Circuit
from solum.models import load_models
from solum.sim.native import NativeNgspice
from solum.simulate import Simulator

pytestmark = pytest.mark.sim

REPO = Path(__file__).parents[2]

# (the GTO's own tube labels, the plate and cathode nets, printed plate V, cathode V)
PRINTED = [
    ("V1b", "p1", "k1", 163.0, 1.2),
    ("V1a", "p2", "k2", 224.0, 1.7),
    ("V2b", "p3", "k3", 310.0, 3.3),
    ("V2a", "p4", "k4", 236.0, 1.8),
]
# Simulated (2026-12-03): plates 155.9, 218.6, 311.2, 230.4 V (-4.4 to +0.4 %); cathodes
# 1.33, 1.81, 3.83, 1.99 V (+6 to +16 %): our 12AX7 passes about a tenth more current
# than this unit did, within a 12AX7's spread.
V2B_CATHODE = (
    "Simulated 3.83 V. The drawing's two readings on V2b disagree: its plate, 310 V on 100k "
    "from 321 V, says 0.11 mA; its cathode, 3.3 V on 39k, says 0.085 mA. No current meets "
    "both. Ours, 0.098 mA, lies between: it meets the plate (311.2 V) and misses the "
    "cathode by 16 %."
)
CATHODES = [
    pytest.param(*row, marks=pytest.mark.xfail(reason=V2B_CATHODE, strict=True))
    if row[0] == "V2b"
    else row
    for row in PRINTED
]


def gto() -> Circuit:
    """The GTO's audio from its input jack to the Output pot: the relay's bypass left out
    (on, the input reaches the 68k and 100k), the Output and Tone network after the last
    22n replaced by the amp's 1M (it's after a capacitor: no DC through it)."""
    b = CircuitBuilder("GTO audio").rail("V+", 12.0)
    b.part("V3", "vsource", "A", "0", value=319.0).part("V4", "vsource", "B", "0", value=321.0)
    b.part("IN", "guitar", "in").part("R1", "resistor", "in", "g1", value="68k")
    b.part("R2", "resistor", "in", "0", value="100k")
    # V1b: 220k plate on A, 1k8 bypassed by 1µ
    b.part("V1B", "triode", "p1", "g1", "k1", model="12AX7", half="b")
    b.part("R3", "resistor", "A", "p1", value="220k").part("R4", "resistor", "k1", "0", value="1k8")
    b.part("C1", "capacitor", "k1", "0", value="1µ")
    # 22n into 1n ∥ 1M, Gain (1M log) with 470p from its top to its wiper, 10k under it
    b.part("C2", "capacitor", "p1", "x1", value="22n")
    b.part("C3", "capacitor", "x1", "t", value="1n")
    b.part("R5", "resistor", "x1", "t", value="1M").part("C4", "capacitor", "t", "w", value="470p")
    b.part("VR1", "pot", "b1", "w", "t", value="1M", taper="A", rotation=0.5)
    b.part("R6", "resistor", "b1", "0", value="10k").part("R7", "resistor", "w", "g2", value="470k")
    # V1a: 100k plate on A, 1k8 bypassed by 1µ; 22n into 470k and 1M
    b.part("V1A", "triode", "p2", "g2", "k2", model="12AX7", half="a")
    b.part("R8", "resistor", "A", "p2", value="100k").part("R9", "resistor", "k2", "0", value="1k8")
    b.part("C5", "capacitor", "k2", "0", value="1µ")
    b.part("C6", "capacitor", "p2", "x2", value="22n")
    b.part("R10", "resistor", "x2", "g3", value="470k")
    b.part("R11", "resistor", "g3", "0", value="1M")
    # V2b: 100k plate on B with 1n across it, 39k unbypassed; 22n into 330k, 220k on
    b.part("V2B", "triode", "p3", "g3", "k3", model="12AX7", half="b")
    b.part("R12", "resistor", "B", "p3", value="100k")
    b.part("C7", "capacitor", "B", "p3", value="1n")
    b.part("R13", "resistor", "k3", "0", value="39k")
    b.part("C8", "capacitor", "p3", "x3", value="22n")
    b.part("R14", "resistor", "x3", "0", value="330k")
    b.part("R15", "resistor", "x3", "g4", value="220k")
    # V2a: 100k plate on B with 470p across it, 2k2 unbypassed; 22n out
    b.part("V2A", "triode", "p4", "g4", "k4", model="12AX7", half="a")
    b.part("R16", "resistor", "B", "p4", value="100k")
    b.part("C9", "capacitor", "B", "p4", value="470p")
    b.part("R17", "resistor", "k4", "0", value="2k2")
    b.part("C10", "capacitor", "p4", "out", value="22n").part("OUT", "amp", "out")
    for tube in ("V1C", "V2C"):  # the heaters: nothing in the triode model follows them
        b.part(tube, "heater", "0", None, "V+", model="12AX7")
    return b.build()


@pytest.fixture(scope="module")
def voltages(engine: NativeNgspice) -> dict[str, float]:
    sim = Simulator(engine, load_models([REPO / "library" / "models"]))
    return sim.op(gto()).voltages


@pytest.mark.parametrize(("tube", "plate", "_", "volts", "__"), PRINTED)
def test_each_plate_as_printed(
    voltages: dict[str, float], tube: str, plate: str, _: str, volts: float, __: float
) -> None:
    assert voltages[plate] == pytest.approx(volts, rel=0.10), tube


@pytest.mark.parametrize(("tube", "_", "cathode", "__", "volts"), CATHODES)
def test_each_cathode_as_printed(
    voltages: dict[str, float], tube: str, _: str, cathode: str, __: float, volts: float
) -> None:
    assert voltages[cathode] == pytest.approx(volts, rel=0.15), tube
