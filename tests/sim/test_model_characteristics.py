"""A model's characteristics (the Characteristics sheet) through real ngspice: each stock
tube's figures, drawn as its sheet draws them, from the cache the second time, and our
12AU7 over a published card added by the user.

By hand, from the records: the ECC88's sheet checks it at 90 V only, so its transfer
curves are at 45 and 90 V; the 12AX7's at 100 and 250 V. The 12AT7's record has
Electro-Harmonix's plate current at 250 V, -2 V: 7 to 16 mA, drawn as a bar at -2 V.
"""

from pathlib import Path

import numpy as np
import pytest
from fastapi.testclient import TestClient

from solum.api.app import create_app
from solum.cache import CachedEngine, SimCache
from solum.config import load_settings
from solum.model_characteristics import (
    NoCharacteristics,
    Series,
    characteristics,
    figures_json,
    stock_twin,
)
from solum.model_import import added_socket, engine_measure, make_model
from solum.models import ModelLibrary, load_models
from solum.sim.native import NativeNgspice
from solum.simulate import Simulator

REPO = Path(__file__).parents[2]
LIBRARY = REPO / "library"
TUBES = ("12AX7", "12AT7", "12AU7", "ECC88")
TRIODES = (REPO / "tests" / "fixtures" / "models" / "triodes_own.lib").read_text()

pytestmark = pytest.mark.sim


@pytest.fixture(scope="module")
def models() -> ModelLibrary:
    return load_models([LIBRARY / "models"])


@pytest.fixture
def sim(engine: NativeNgspice, models: ModelLibrary, tmp_path: Path) -> Simulator:
    return Simulator(CachedEngine(engine, SimCache(tmp_path, 10**8)), models)


@pytest.mark.parametrize("tube", TUBES)
def test_each_tubes_figures(sim: Simulator, models: ModelLibrary, tube: str) -> None:
    """Plate curves at full range and at pedal voltages, transfer and grid current: a plate
    curve rises with the plate voltage, a lower grid passes less, and grid current rises
    as the grid nears the cathode."""
    figures = {f.id: f for f in characteristics(sim, models.get(tube))}
    assert list(figures) == ["plate", "plate-pedal", "transfer", "grid"]
    plate = figures["plate"]
    assert plate.x.range == (0.0, 300.0)  # every tube's va_max rounds up to 300 V
    curves = [s for s in plate.series if not s.limit]
    assert curves[0].label == "0 V" and all(s.model == tube for s in plate.series)
    for s in curves:
        assert np.all(np.diff(s.y) >= -1e-9)  # rises with Va
    at_top = [s.y[-1] for s in curves]
    assert at_top == sorted(at_top, reverse=True)  # each grid step down passes less
    limit = [s for s in plate.series if s.limit]  # Pa max over them, as the sheet's chart
    pa = models.get(tube).info.ratings["pa_max"]
    assert limit[0].label.startswith("Pa max")
    assert limit[0].y[-1] == pytest.approx(pa / 300 * 1e3, rel=1e-6)
    pedal = figures["plate-pedal"]
    assert pedal.x.range == (0.0, 30.0) and pedal.toggle == {
        "of": "plate",
        "label": "Pedal voltages (0–30 V)",
    }
    grid = figures["grid"].series[0]
    assert grid.y[-1] > grid.y[len(grid.y) // 2] > grid.y[0]


def test_the_transfer_curves_are_where_the_sheet_checks_it(
    sim: Simulator, models: ModelLibrary
) -> None:
    ecc88 = {f.id: f for f in characteristics(sim, models.get("ECC88"))}["transfer"]
    assert [s.label for s in ecc88.series] == ["Va 45 V", "Va 90 V"]
    assert ecc88.conditions.startswith("Va 45 V and 90 V")
    # the curve at 90 V, -1.3 V is the record's plate current there
    at = ecc88.series[1]
    assert np.interp(-1.3, at.x, at.y) == pytest.approx(13.392, rel=0.01)  # mA
    at7 = {f.id: f for f in characteristics(sim, models.get("12AT7"))}["transfer"]
    assert [s.label for s in at7.series] == ["Va 100 V", "Va 250 V"]
    assert [(b.x, b.low, b.high) for b in at7.bars] == [
        (-2.0, pytest.approx(7.0), pytest.approx(16.0))
    ]
    assert at7.bars[0].text.startswith("Electro-Harmonix 12AT7WCEH data sheet: 7 mA to 16 mA")


def test_a_second_opening_comes_from_the_cache(sim: Simulator, models: ModelLibrary) -> None:
    engine = sim.engine
    assert isinstance(engine, CachedEngine)
    first = figures_json(characteristics(sim, models.get("ECC88")))
    runs = engine.misses
    assert runs > 0
    assert figures_json(characteristics(sim, models.get("ECC88"))) == first
    assert engine.misses == runs  # nothing ran again


def test_our_12au7_draws_over_an_added_card(engine: NativeNgspice, models: ModelLibrary,
                                            tmp_path: Path) -> None:  # fmt: skip
    """An added card is compared first with the stock model its name holds (A12AU7: our
    12AU7), each figure carrying both models' curves at the same conditions."""
    lib = ModelLibrary({i: models.get(i) for i in models.ids()})
    lib.add(make_model(TRIODES, "A12AU7", "triode", "Acme-12AU7", "t.lib", lib,
                       engine_measure(engine)).model)  # fmt: skip
    added = lib.get("Acme-12AU7")
    assert added_socket(added) == "12AX7"  # its family's socket: 12AU7s share a 12AX7's pins
    assert stock_twin(added, lib, added_socket(added)) == "12AU7"
    sim = Simulator(CachedEngine(engine, SimCache(tmp_path, 10**8)), lib)
    figures = characteristics(sim, added, lib.get("12AU7"))
    for f in figures:
        assert {s.model for s in f.series if not s.limit} == {"Acme-12AU7", "12AU7"}
    transfer = next(f for f in figures if f.id == "transfer")
    ours = [s for s in transfer.series if s.model == "12AU7"]
    theirs = [s for s in transfer.series if s.model == "Acme-12AU7"]
    assert [s.label for s in ours] == [s.label for s in theirs]  # the added card's conditions
    assert not np.allclose(ours[-1].y, theirs[-1].y)  # two different tubes


def test_a_type_with_none_is_refused(sim: Simulator, models: ModelLibrary) -> None:
    with pytest.raises(NoCharacteristics, match="no characteristics"):
        characteristics(sim, models.get("7809"))
    with pytest.raises(NoCharacteristics, match="compare like with like"):
        characteristics(sim, models.get("12AX7"), models.get("1N4148"))


def test_the_endpoint(tmp_path: Path) -> None:
    settings = load_settings({"DATA_DIR": str(tmp_path / "data"),
                              "CACHE_DIR": str(tmp_path / "cache"),
                              "LIBRARY_DIR": str(LIBRARY)})  # fmt: skip
    client = TestClient(create_app(settings))
    got = client.get("/api/models/ECC88/characteristics").json()
    assert got["compare"] is None  # a stock model starts compared with nothing
    assert got["datasheet"].startswith("https://")
    assert "12AU7" in got["choices"] and "ECC88" not in got["choices"]
    assert [f["id"] for f in got["figures"]] == ["plate", "plate-pedal", "transfer", "grid"]
    both = client.get("/api/models/ECC88/characteristics?compare=12AU7").json()
    assert both["compare"] == "12AU7"
    assert {s["model"] for s in both["figures"][2]["series"]} == {"ECC88", "12AU7"}
    missing = client.get("/api/models/NOPE/characteristics")
    assert missing.status_code == 404 and "no model called" in missing.json()["message"]
    none = client.get("/api/models/7809/characteristics")
    assert none.status_code == 422 and "part view" in none.json()["message"]
    entry = next(e for e in client.get("/api/models/catalogue").json() if e["id"] == "ECC88")
    assert entry["characteristics"] is True and entry["differs"].startswith("Draws about 11 %")


# ---- semiconductors (M2) -----------------------------------------------------------------
# By hand, from the records: BC549C's gain 581.5 and VBE 0.659 V at 2 mA, VCE 5 V; the
# 2N3906's gain 137 at 10 mA, VCE 1 V; the 2N5457's IDSS 3.149 mA at 15 V (sheet 1 to
# 5 mA); the 1N4148's VF 0.6033 V at 1 mA; the 1N4742A's VZ at its 21 mA test current.

SEMICONDUCTORS = ("bjt", "jfet", "mosfet", "diode", "led")
STOCK = [(t, i) for t in SEMICONDUCTORS for i in load_models([LIBRARY / "models"]).ids(t)]


@pytest.mark.parametrize(("kind", "mid"), STOCK, ids=[i for _, i in STOCK])
def test_every_stock_semiconductor_draws(sim: Simulator, models: ModelLibrary, kind: str,
                                         mid: str) -> None:  # fmt: skip
    """Each figure of each stock BJT, JFET, MOSFET, diode and LED has its curves, finite
    and smooth enough to read (20 points or more each)."""
    figures = characteristics(sim, models.get(mid))
    expected = {"bjt": ["gain", "vbe", "output"], "jfet": ["transfer", "output"],
                "mosfet": ["transfer", "output", "rds"], "led": ["forward"]}  # fmt: skip
    ids = [f.id for f in figures]
    assert ids == expected.get(kind, ids[:1] + ["zener"][: len(ids) - 1])
    for f in figures:
        assert f.series and f.conditions.endswith(".")
        for s in f.series:
            assert len(s.x) == len(s.y) >= 20, (f.id, s.label)
            assert np.all(np.isfinite(s.y)) and np.all(np.diff(s.x) > 0)


def _at(series: Series, x: float, log: bool = False) -> float:
    xs, ys = np.asarray(series.x), np.asarray(series.y)
    return float(np.interp(np.log(x), np.log(xs), ys) if log else np.interp(x, xs, ys))


def test_a_bjts_curves_are_its_records(sim: Simulator, models: ModelLibrary) -> None:
    figures = {f.id: f for f in characteristics(sim, models.get("BC549C"))}
    assert figures["gain"].conditions.startswith("VCE 5 V")
    assert _at(figures["gain"].series[0], 2e-3, log=True) == pytest.approx(581.5, rel=0.01)
    assert _at(figures["vbe"].series[0], 2e-3, log=True) == pytest.approx(0.659, abs=0.002)
    assert [(b.x, b.low, b.high) for b in figures["gain"].bars] == [(0.002, 420.0, 800.0)]
    output = figures["output"]
    mid = [_at(s, 2.5) for s in output.series]  # IC at VCE 2.5 V, a curve per IB
    assert mid == sorted(mid) and len(mid) >= 4  # more base current, more collector current
    pnp = {f.id: f for f in characteristics(sim, models.get("2N3906"))}["gain"]
    assert pnp.conditions.startswith("VCE 1 V") and "PNP" in pnp.conditions
    assert _at(pnp.series[0], 0.01, log=True) == pytest.approx(137.0, rel=0.01)


def test_a_germanium_gain_starts_past_its_leakage(sim: Simulator, models: ModelLibrary) -> None:
    """Below where its base current passes its leakage, IC/IB is the leakage's: the curve
    starts there, and says so."""
    gain = {f.id: f for f in characteristics(sim, models.get("OC71"))}["gain"]
    assert gain.series[0].x[0] > 1e-4 and "leakage" in gain.conditions
    assert max(gain.series[0].y) < 3 * 69.7  # the record's 69.7 at 1 mA: no leakage spike


def test_fet_and_diode_curves_are_their_records(sim: Simulator, models: ModelLibrary) -> None:
    jfet = {f.id: f for f in characteristics(sim, models.get("2N5457"))}
    transfer = jfet["transfer"]
    assert transfer.conditions.startswith("VDS 15 V")
    assert transfer.series[0].y[-1] == pytest.approx(3.149, rel=0.005)  # IDSS, mA, at 0 V
    assert [(b.x, b.low, b.high) for b in transfer.bars] == [
        (0.0, pytest.approx(1.0), pytest.approx(5.0))
    ]
    assert jfet["output"].series[0].label == "0 V"  # then down a round step at a time
    forward = characteristics(sim, models.get("1N4148"))[0].series[0]
    vf = np.interp(np.log(1e-3), np.log(forward.y), forward.x)  # VF at 1 mA
    assert vf == pytest.approx(0.6033, abs=0.002)
    zener = models.get("1N4742A")
    knee = {f.id: f for f in characteristics(sim, zener)}["zener"].series[0]
    vz = next(v.simulated for v in zener.info.validation if v.quantity == "vz")
    assert np.interp(21.0, knee.y, knee.x) == pytest.approx(vz, abs=0.05)  # VR at IZ


def test_a_bjt_compared_with_another(sim: Simulator, models: ModelLibrary) -> None:
    """The 2N5089 over the BC549C: both on every figure, at the BC549C's conditions."""
    figures = characteristics(sim, models.get("BC549C"), models.get("2N5089"))
    for f in figures:
        assert {s.model for s in f.series} == {"BC549C", "2N5089"}
    output = figures[2]
    ours = [s.label for s in output.series if s.model == "BC549C"]
    assert ours == [s.label for s in output.series if s.model == "2N5089"]


# ---- chips (M3) --------------------------------------------------------------------------
# By hand, from the records: the TL072's open-loop gain 105.6 dB, unity gain at 2.97 MHz
# (phase margin 56°, its sheet's), 1.47 V short of each rail into 10 kΩ on ±15 V; the
# LM308 compensated with its record's 30 pF (unity at 590 kHz); the LM13700's gm 9.76 mS
# at 500 µA (sheet 6.7 to 13 mS); the CD4049UB's switching point 2.566 V at 5 V.

CHIPS = ("opamp", "ota", "inverter")
STOCK_CHIPS = [(t, i) for t in CHIPS for i in load_models([LIBRARY / "models"]).ids(t)]


@pytest.mark.parametrize(("kind", "mid"), STOCK_CHIPS, ids=[i for _, i in STOCK_CHIPS])
def test_every_stock_chip_draws(sim: Simulator, models: ModelLibrary, kind: str,
                                mid: str) -> None:  # fmt: skip
    """Each figure of each stock op-amp, OTA and CMOS inverter has its curves, finite, the
    x rising; an op-amp's gain falls to 1 within the figure."""
    figures = characteristics(sim, models.get(mid))
    expected = {"opamp": ["gain", "phase", "swing"], "ota": ["transfer", "gm"],
                "inverter": ["transfer"]}  # fmt: skip
    assert [f.id for f in figures] == expected[kind]
    for f in figures:
        assert f.series and f.conditions.endswith(".")
        for s in f.series:
            assert len(s.x) == len(s.y) >= 2 and np.all(np.isfinite(s.y)), (f.id, s.label)
            assert np.all(np.diff(s.x) > 0), (f.id, s.label)
    if kind == "opamp":
        assert "Gain falls to 1 at" in figures[0].conditions


def test_an_op_amps_curves_are_its_records(sim: Simulator, models: ModelLibrary) -> None:
    gain, phase, swing = characteristics(sim, models.get("TL072"))
    assert gain.conditions.startswith("VS ±15 V, RL 10 kΩ")
    assert gain.series[0].y[0] == pytest.approx(105.6, abs=0.1)  # dB at 1 Hz
    assert "2.97 MHz, phase margin 56°" in gain.conditions
    assert phase.series[0].y[-1] < -150.0  # past the crossing, the second pole's
    top, bottom = swing.series
    assert (top.label, bottom.label) == ("VOM+", "VOM−")
    assert _at(top, 10e3, log=True) == pytest.approx(15 - 1.4695, abs=0.01)
    assert _at(bottom, 10e3, log=True) == pytest.approx(1.4695 - 15, abs=0.01)
    assert _at(top, 100.0, log=True) < 10.0  # a heavy load pulls it down
    lm308 = characteristics(sim, models.get("LM308"))[0]
    assert "590 kHz" in lm308.conditions  # its record's 30 pF compensates it


def test_ota_and_inverter_curves_are_their_records(sim: Simulator, models: ModelLibrary) -> None:
    transfer, gm = characteristics(sim, models.get("LM13700"))
    assert [s.label for s in transfer.series] == [
        "IABC 50 µA", "IABC 100 µA", "IABC 200 µA", "IABC 500 µA"]  # fmt: skip
    assert transfer.series[-1].y[-1] == pytest.approx(500.0, rel=0.02)  # µA: it limits at IABC
    bias, slope = np.log(gm.series[0].x), np.log(gm.series[0].y)  # log-log, as it's drawn
    assert np.exp(np.interp(np.log(5e-4), bias, slope)) == pytest.approx(9.76e-3, rel=0.01)
    assert [(b.x, b.low, b.high) for b in gm.bars] == [
        (5e-4, pytest.approx(6.7e-3), pytest.approx(13e-3))]  # fmt: skip
    (inverter,) = characteristics(sim, models.get("CD4049UB"))
    at5 = inverter.series[0]
    assert at5.label == "VCC 5 V" and inverter.series[-1].label == "VO = VI"
    x, y = np.asarray(at5.x), np.asarray(at5.y)
    assert float(np.interp(0.0, x - y, x)) == pytest.approx(2.566, abs=0.02)  # VO = VI


def test_an_ota_compared_with_another(sim: Simulator, models: ModelLibrary) -> None:
    figures = characteristics(sim, models.get("CA3080"), models.get("LM13700"))
    for f in figures:
        assert {s.model for s in f.series} == {"CA3080", "LM13700"}
