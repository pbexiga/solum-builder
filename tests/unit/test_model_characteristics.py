"""A model's characteristics, the parts without a simulator: which models have them, what
each is compared with, the conditions in a sheet's words, and every fit of a type that has
figures says how it differs from its sheet."""

from pathlib import Path

from solum.model_characteristics import (
    CHARACTERISTICS_TYPES,
    _bars,
    _steps,
    _transfer_voltages,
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
    assert not has_characteristics(LIBRARY.get("7809"))  # behavioural: none, ever


def test_every_fit_of_a_type_with_figures_says_how_it_differs() -> None:
    """The parts list's *How it differs*, one plain line, for our own fits of each type
    that has characteristics; a maker's or a library card has none (its checks say it)."""
    fits = [LIBRARY.get(i) for t in CHARACTERISTICS_TYPES for i in LIBRARY.ids(t)
            if LIBRARY.get(i).info.source.original == FIT]  # fmt: skip
    assert {m.id for m in fits} >= {"12AX7", "12AT7", "12AU7", "ECC88"}
    for m in fits:
        assert m.info.fit is not None and m.info.fit.differs.endswith("."), m.id
        assert "rms" not in m.info.fit.differs, m.id  # for builders, not the fit's errors


def test_the_grid_steps_in_a_sheets_words() -> None:
    assert _steps([0.0, -0.5, -1.0, -1.5]) == "Vgk 0 to −1.5 V in 0.5 V steps"
    assert _steps([0.0]) == "Vgk 0 V"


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
