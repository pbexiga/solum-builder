"""Help → Loading's curves and impedances through real ngspice (D-424)."""

from pathlib import Path

import pytest

from solum.loading import loading_guide
from solum.models import load_models
from solum.sim.native import NativeNgspice
from solum.simulate import Simulator

pytestmark = pytest.mark.sim
REPO = Path(__file__).parents[2]


@pytest.fixture(scope="module")
def guide(engine: NativeNgspice) -> dict:  # type: ignore[type-arg]
    return loading_guide(
        Simulator(engine, load_models([REPO / "library" / "models"])), REPO / "library"
    )


def test_the_tone_stack_loses_more_into_lower_loads(guide: dict) -> None:  # type: ignore[type-arg]
    mids = [c["mid"] for c in guide["tone"]["curves"]]
    assert mids == sorted(mids, reverse=True)
    # its output impedance is tens of kΩ, so 1M costs it little and 10k a lot
    assert guide["tone"]["zout"].endswith("kΩ")
    assert mids[0] - mids[-1] > 6


def test_the_pickup_peaks_into_1m_and_not_into_the_fuzz_face(guide: dict) -> None:  # type: ignore[type-arg]
    into_1m, into_100k, _, fuzz = guide["pickup"]["curves"]
    # the Strat's unloaded peak is 8.11 kHz; the cable and 250k pot bring it down
    assert "kHz, +" in into_1m["top"] and into_1m["mid"] == pytest.approx(0, abs=0.5)
    assert into_100k["mid"] < into_1m["mid"]
    assert fuzz["mid"] < -10  # the Fuzz Face's input is under 1 kΩ at noon
    assert guide["pickup"]["fuzz_zin"].endswith(" Ω")


def test_an_op_amp_output_drives_the_cable_and_a_volume_pot_doesnt(guide: dict) -> None:  # type: ignore[type-arg]
    ts808, _, fuzz_half = guide["outputs"]
    assert ts808["corner"].endswith("out of hearing")
    assert fuzz_half["corner"].endswith("kHz") and "out of hearing" not in fuzz_half["corner"]
