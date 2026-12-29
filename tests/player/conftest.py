import pytest

from solum.models import load_models
from solum.sim.native import NativeNgspice, native_engine
from solum.simulate import Simulator
from tests.player.playing import ROOT


@pytest.fixture(scope="module")
def sim() -> Simulator:
    engine: NativeNgspice = native_engine()
    return Simulator(engine, load_models([ROOT / "library" / "models"]))
