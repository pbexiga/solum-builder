"""A model's characteristics, the parts without a simulator: which models have them, what
each is compared with, the conditions in a sheet's words, and every fit of a type that has
figures says how it differs from its sheet."""

from pathlib import Path

import numpy as np
import pytest

from solum.model_characteristics import (
    CHARACTERISTICS_TYPES,
    Series,
    _bars,
    _checked_at,
    _condition,
    _mosfet_gates,
    _range_bars,
    _round_step,
    _steps,
    _transfer_voltages,
    _unity,
    compare_choices,
    has_characteristics,
    stock_twin,
)
from solum.model_import import make_model
from solum.model_origin import FIT
from solum.models import ModelLibrary, load_models
from tests.unit.test_model_import import TRIODES, fake_measure

LIBRARY = load_models([Path(__file__).parents[2] / "library" / "models"])


def test_which_models_have_characteristics() -> None:
    assert has_characteristics(LIBRARY.get("ECC88"))
    for mid in ("BC549C", "J201", "2N7000", "1N4148", "WP7113SURDK", "TL072", "LM13700",
                "CD4049UB"):  # fmt: skip
        assert has_characteristics(LIBRARY.get(mid))
    assert not has_characteristics(LIBRARY.get("7809"))  # behavioural: none, ever


def test_every_fit_of_a_type_with_figures_says_how_it_differs() -> None:
    """The parts list's *How it differs*, one plain line, for our own fits of each type
    that has characteristics; a maker's or a library card has none (its checks say it)."""
    fits = [LIBRARY.get(i) for t in CHARACTERISTICS_TYPES for i in LIBRARY.ids(t)
            if LIBRARY.get(i).info.source.original == FIT]  # fmt: skip
    assert {m.id for m in fits} >= {"12AX7", "12AT7", "12AU7", "ECC88", "BC549C", "J201",
                                    "2N7000", "1N4148", "WP7113SURDK"}  # fmt: skip
    for m in fits:
        assert m.info.fit is not None and m.info.fit.differs.endswith("."), m.id
        assert "rms" not in m.info.fit.differs, m.id  # for builders, not the fit's errors


def test_the_grid_steps_in_a_sheets_words() -> None:
    assert _steps([0.0, -0.5, -1.0, -1.5]) == "Vgk 0 to −1.5 V in 0.5 V steps"
    assert _steps([0.0]) == "Vgk 0 V"
    assert _steps([0.0, -0.25, -0.5], "VGS") == "VGS 0 to −0.5 V in 0.25 V steps"


def test_round_steps() -> None:
    """1, 2, 2.5 or 5 times a power of ten, at most `count` steps to the span."""
    assert _round_step(48e-6, 8) == pytest.approx(10e-6)  # 4.8 steps of 10 µA
    assert _round_step(52e-6, 8) == pytest.approx(10e-6)  # 5.2
    assert _round_step(1.4, 8) == pytest.approx(0.2)  # 7
    assert _round_step(3.0, 8) == pytest.approx(0.5)  # 6 (0.25 would make 12)


def test_a_bjts_curves_are_at_the_vce_its_record_checks_it() -> None:
    """The VCE its gain and VBE are checked at most often, from 1 V up (a check nearer
    saturation isn't a gain curve's); 5 V when there's none."""
    assert _checked_at(LIBRARY.get("BC549C"), "vce", ("hfe", "vbe"), 5.0, 1.0) == 5.0
    assert _checked_at(LIBRARY.get("2N3906"), "vce", ("hfe", "vbe"), 5.0, 1.0) == 1.0
    assert _checked_at(LIBRARY.get("2SC2240"), "vce", ("hfe", "vbe"), 5.0, 1.0) == 6.0
    assert _checked_at(LIBRARY.get("2N404"), "vce", ("hfe", "vbe"), 5.0, 1.0) == 5.0  # 0.15 V
    assert _checked_at(LIBRARY.get("J201"), "vds", ("idss",), 15.0) == 20.0


def test_the_sheets_spread_at_a_bjts_curve() -> None:
    """BC549C: hFE 420 to 800 at 2 mA, VCE 5 V (group C); none on a curve at another VCE."""
    bars = _range_bars(LIBRARY.get("BC549C"), "hfe", "vce", 5.0, "ic")
    assert [(b.x, b.low, b.high) for b in bars] == [(0.002, 420.0, 800.0)]
    assert bars[0].text.endswith("hFE 420 to 800 at IC 2 mA, VCE 5 V")
    assert _range_bars(LIBRARY.get("BC549C"), "hfe", "vce", 1.0, "ic") == []
    idss = _range_bars(LIBRARY.get("J201"), "idss", "vds", 20.0, "vgs", 1e3)
    assert [(b.x, b.low, b.high) for b in idss] == [(0.0, pytest.approx(0.2), pytest.approx(1.0))]
    assert idss[0].text.endswith("IDSS 200 µA to 1 mA at VDS 20 V")


def test_an_enhancement_mosfets_output_curves_gates() -> None:
    """From a round step above its threshold to where its transfer curve stops (its rated
    current): the 2N7000's VTO 2.40 V to 3.5 V in 0.2 V steps; a depletion part's 0 V down."""
    mosfet = LIBRARY.get("2N7000")
    transfer = Series("2N7000", "2N7000", [0.0, 1.0, 3.5], [0.0, 0.0, 200.0])
    gates = _mosfet_gates(mosfet, transfer, None)
    assert gates[0] > mosfet.threshold and gates[-1] <= 3.5 and len(gates) <= 8
    assert mosfet.threshold == pytest.approx(2.3973)  # its card's VTO
    assert gates == pytest.approx([2.4, 2.6, 2.8, 3.0, 3.2, 3.4])
    assert _mosfet_gates(LIBRARY.get("LND150"), transfer, -1.8) == [0.0, -0.25, -0.5, -0.75,
                                                                    -1.0, -1.25, -1.5, -1.75,
                                                                    -2.0]  # fmt: skip


def test_a_triodes_transfer_curves_are_at_its_records_points() -> None:
    """The two highest plate voltages its sheet checks it at; half the one if only one;
    100 and 250 V with none (an added card's are 250 and 100, its check points)."""
    assert _transfer_voltages(LIBRARY.get("12AX7"), 300.0) == [100.0, 250.0]
    assert _transfer_voltages(LIBRARY.get("ECC88"), 300.0) == [45.0, 90.0]
    assert _transfer_voltages(LIBRARY.get("12AU7"), 300.0) == [125.0, 250.0]
    assert _transfer_voltages(LIBRARY.get("12AX7"), 200.0) == [100.0]


def test_the_sheets_spread_is_a_bar_at_its_test_point() -> None:
    """The 12AT7's record: Electro-Harmonix's plate current at 250 V, -2 V, 7 to 16 mA."""
    at7 = LIBRARY.get("12AT7")
    bars = _bars(at7, [100.0, 250.0])
    assert [(b.x, b.low, b.high) for b in bars] == [(-2.0, 7.0, 16.0)]
    assert _bars(at7, [100.0]) == []  # not on a curve drawn
    assert _bars(LIBRARY.get("ECC88"), [45.0, 90.0]) == []  # a typical, no spread


def test_what_a_model_is_compared_with() -> None:
    """Every other model of its type, yours first; an added card first with the stock
    model its name holds, else its socket's tube; a stock model with nothing."""
    lib = ModelLibrary({i: LIBRARY.get(i) for i in LIBRARY.ids()})
    for card, mid in (("ACMEAX7", "Acme-12AX7A"), ("ACME3", "Mine")):
        lib.add(make_model(TRIODES, card, "triode", mid, "t.lib", lib, fake_measure).model)
    ecc88 = lib.get("ECC88")
    assert compare_choices(ecc88, lib)[:2] == ["Acme-12AX7A", "Mine"]
    assert "ECC88" not in compare_choices(ecc88, lib)
    assert stock_twin(lib.get("Acme-12AX7A"), lib) == "12AX7"  # its id holds 12AX7
    assert stock_twin(lib.get("Mine"), lib, "ECC88") == "ECC88"  # its socket's
    assert stock_twin(lib.get("Mine"), lib) is None
    assert stock_twin(ecc88, lib) is None


def test_where_an_op_amps_gain_falls_to_one() -> None:
    """Gain 20 dB a decade down through 0 dB between 1 and 10 MHz, phase −110° and −130°
    there: it crosses at the log midpoint, √10 MHz, where the phase is −120°, a 60° margin."""
    freq = np.array([1e5, 1e6, 1e7])
    unity = _unity(freq, np.array([20.0, 10.0, -10.0]), np.array([-95.0, -110.0, -130.0]))
    assert unity == pytest.approx((10**6.5, 60.0))
    assert _unity(freq, np.array([30.0, 20.0, 10.0]), np.zeros(3)) is None  # never below 1


def test_a_records_conditions_in_a_sheets_words() -> None:
    assert _condition("supply", 15.0) == "VS ±15 V"
    assert _condition("iabc", 5e-4) == "IABC 500 µA"
    assert _condition("vce", 5.0) == "VCE 5 V"
