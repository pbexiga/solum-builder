"""Capacitor ratings (D-360): what a supply calls for, filled on choosing the type and by
*Use suggested ratings*."""

from collections.abc import Callable
from pathlib import Path

import pytest

from solum.circuit.build import CircuitBuilder
from solum.circuit.connectivity import GROUND, connect
from solum.circuit.ratings import (
    cap_rating,
    cap_rating_view,
    needs_rating,
    rating_fill,
    regulator_heat,
    regulator_heat_at,
    regulator_limit,
    resistor_rating,
    resistor_voltages,
    suggested_cap_rating,
    supply_top,
)
from solum.models import load_models
from solum.view import circuit_view

Builder = Callable[..., CircuitBuilder]
MODELS = load_models([Path(__file__).parents[2] / "library" / "models"])


@pytest.mark.parametrize(
    ("volts", "rating"),
    [(5.0, 6.3), (9.0, 16.0), (12.8, 16.0), (12.9, 25.0), (18.0, 25.0), (80.0, 100.0),
     (81.0, 160.0), (250.0, 350.0), (300.0, 400.0), (360.0, 450.0)],
)  # fmt: skip
def test_the_smallest_rating_sold_with_room(volts: float, rating: float) -> None:
    """Inside 80 % of it: 9 V needs 11.25 V, so 16 V; 18 V needs 22.5 V, so 25 V; a tube's
    250 V supply needs 312.5 V, so 350 V (D-429)."""
    assert cap_rating(volts) == pytest.approx(rating)


def test_past_the_largest_rating_there_is_none() -> None:
    assert cap_rating(361.0) is None  # 450 V is the largest sold here


def test_the_supply_by_its_size_whatever_the_plugs(circuit: Builder) -> None:
    """A rating is for when the pedal's powered: the battery cut off still counts."""
    menu = circuit().rail("V+", 18.0).rail("V-", -9.0).build()
    battery = circuit().part("BAT1", "battery", "V+", "0", volts=9.6).build()
    assert supply_top(menu) == 18.0 and supply_top(battery) == pytest.approx(9.6)
    assert supply_top(circuit().part("R1", "resistor", "a", "0", value="1k").build()) is None


def test_the_rating_on_choosing_the_type(circuit: Builder) -> None:
    nine = circuit().rail("V+", 9.0).part("C1", "capacitor", "V+", "0", value="10u").build()
    assert suggested_cap_rating(nine) == 16.0
    kinds = ["electrolytic", "tantalum", "bipolar"]
    assert cap_rating_view(nine) == {"volts": 16.0, "kinds": kinds}
    assert circuit_view(nine)["cap_rating"] == cap_rating_view(nine)
    eighteen = circuit().rail("V+", 18.0).build()
    assert suggested_cap_rating(eighteen) == 25.0
    none = circuit().part("C1", "capacitor", "a", "0", value="10u").build()
    assert suggested_cap_rating(none) is None and cap_rating_view(none) is None


def caps(circuit: Builder) -> CircuitBuilder:
    """9 V; C1 to C3 electrolytic (no rating, 6.3 V and 10 V), C4 a tantalum rated well
    over, C5 a film with no rating, C6 an electrolytic at 25 V."""
    return (
        circuit()
        .rail("V+", 9.0)
        .part("C1", "capacitor", "V+", "0", value="100u", kind="electrolytic")
        .part("C2", "capacitor", "V+", "0", value="100u", kind="electrolytic", rating_v=6.3)
        .part("C3", "capacitor", "V+", "0", value="100u", kind="electrolytic", rating_v=10)
        .part("C4", "capacitor", "V+", "0", value="10u", kind="tantalum", rating_v=35)
        .part("C5", "capacitor", "V+", "0", value="100n", kind="film")
        .part("C6", "capacitor", "half", "0", value="10u", kind="electrolytic")
    )


def test_use_suggested_ratings_fills_the_empty_ones_from_the_supply(circuit: Builder) -> None:
    """Without the DC, only the empty ones: C1 and C6; the film stays unset."""
    c = caps(circuit).build()
    assert rating_fill(c, connect(c), None) == {"C1": 16.0, "C6": 16.0}


def test_use_suggested_ratings_fixes_the_wrong_ones_from_the_dc(circuit: Builder) -> None:
    """9 V across: over 6.3 V (C2) and too close to 10 V (C3) are wrong, both to 16 V; C4's
    35 V is fine. C6 has 4.5 V across but no rating: the supply's 16 V."""
    c = caps(circuit).build()
    dc = {"V+": 9.0, "half": 4.5, "GND": 0.0}
    assert rating_fill(c, connect(c), dc) == {"C1": 16.0, "C2": 16.0, "C3": 16.0, "C6": 16.0}


def test_nothing_to_fill_with_no_supply(circuit: Builder) -> None:
    c = circuit().part("C1", "capacitor", "a", "0", value="10u", kind="electrolytic").build()
    assert rating_fill(c, connect(c), None) == {}


@pytest.mark.parametrize(
    ("volts", "kind", "rating"),
    [(30.0, "film", 50.0), (45.0, "film", 63.0), (125.0, "film", 250.0), (300.0, "film", 400.0),
     (450.0, "film", 630.0), (30.0, "ceramic", 50.0), (150.0, "c0g", 250.0),
     (201.0, "ceramic", None), (125.0, None, 160.0)],
)  # fmt: skip
def test_each_kind_rates_from_its_own_series(volts: float, kind: str | None, rating: float) -> None:
    """D-429: WIMA MKS 2 film to 630 V, TDK FG ceramics to 250 V; no kind: electrolytics."""
    assert cap_rating(volts, kind) == (None if rating is None else pytest.approx(rating))


def test_a_film_or_ceramic_needs_a_rating_only_past_40_volts(circuit: Builder) -> None:
    c = (
        circuit("hv")
        .rail("V+", 250.0)
        .part("R1", "resistor", "V+", "a", value="470k")
        .part("R2", "resistor", "a", "0", value="470k")
        .part("C1", "capacitor", "a", "0", value="100n", kind="film")
        .part("C2", "capacitor", "a", "0", value="100n", kind="film", rating_v=100)
        .part("C3", "capacitor", "b", "0", value="100n", kind="ceramic")
        .part("R3", "resistor", "V+", "b", value="1M")
        .part("R4", "resistor", "b", "0", value="150k")
        .build()
    )
    dc = {"V+": 250.0, "a": 125.0, "b": 32.6, GROUND: 0.0}
    assert needs_rating(c.part("C1"), 125.0) and not needs_rating(c.part("C3"), 32.6)  # type: ignore[arg-type]
    # C1 unrated and C2 under-rated get film's 250 V; C3 has little across it and stays;
    # the resistors on the 250 V side get a working voltage (D-446), R4 (32.6 V) none
    assert rating_fill(c, connect(c), dc) == {"C1": 250.0, "C2": 250.0, "R1": 200.0,
                                              "R2": 200.0, "R3": 350.0}  # fmt: skip


def test_a_bipolar_electrolytic_is_rated_as_an_electrolytic_from_its_own_series(
    circuit: Builder,
) -> None:
    """D-435: a bipolar is bought by its rating, so an empty one is filled from the supply
    (9 V: 16 V) and never asked for one as a film is; its series is Nichicon UES's (16, 25,
    35, 50 V), so 20 V across wants 25 V and 45 V more than it sells."""
    c = circuit().rail("V+", 9.0).part("C1", "capacitor", "V+", "0", value="10u", kind="bipolar")
    built = c.build()
    assert rating_fill(built, connect(built), None) == {"C1": 16.0}
    assert not needs_rating(built.part("C1"), 45.0)  # type: ignore[arg-type]
    assert cap_rating(20.0, "bipolar") == 25.0 and cap_rating(45.0, "bipolar") is None


@pytest.mark.parametrize(
    ("volts", "rating"),
    [(10.0, 200.0), (160.0, 200.0), (161.0, 350.0), (280.0, 350.0), (281.0, 1600.0),
     (1280.0, 1600.0), (1281.0, None)],
)  # fmt: skip
def test_a_resistors_working_voltage_with_room(volts: float, rating: float | None) -> None:
    """D-446: the 0204's 200 V, the 0207's 350 V, the VR25's 1600 V, each with 20 % spare
    (as a capacitor's, `CAP_MARGIN`): 298 V across wants the VR25; past 1280 V none."""
    found = resistor_rating(volts)
    assert (found[0] if found else None) == rating


def test_resistors_on_the_high_voltage_side_need_a_working_voltage(circuit: Builder) -> None:
    """D-446: a resistor with an end past 60 V and no working voltage is listed with what's
    across it, however little; one rated, or one at a pedal's voltages, isn't. A rated one
    over its own rating is filled with one that takes it."""
    c = (
        circuit("hv")
        .rail("V+", 300.0)
        .part("R1", "resistor", "V+", "a", value="1k")  # 1 V across, on the HT side
        .part("R2", "resistor", "a", "b", value="430k", rating_v=250)  # 297 V over its 250
        .part("R3", "resistor", "b", "0", value="1k8")  # 1.25 V: off the HT side
        .build()
    )
    dc = {"V+": 300.0, "a": 299.0, "b": 1.25, GROUND: 0.0}
    assert resistor_voltages(c, connect(c), dc) == {"R1": pytest.approx(1.0)}
    assert rating_fill(c, connect(c), dc) == {"R1": 200.0, "R2": 1600.0}


@pytest.mark.parametrize(
    ("model", "watts"),
    [("78L09", 0.625), ("78L12", 0.625), ("7809", 1.923), ("LM317", 1.923), ("TC1044S", None)],
)
def test_a_regulators_limit_is_what_its_package_sheds_in_free_air(
    model: str, watts: float | None
) -> None:
    """D-472: (150 - 25) °C over 200 °C/W for a TO-92, over 65 °C/W for a TO-220; a model
    with no thermal figures has none."""
    limit = regulator_limit(MODELS.get(model))
    assert limit == (None if watts is None else pytest.approx(watts, abs=1e-3))


def test_a_regulators_heat_is_its_drop_times_the_load_plus_its_bias() -> None:
    """D-472: a 78L09 from 18 V at 80 mA: 9 V x 80 mA + 18 V x 3.0 mA = 0.774 W; an LM317
    at 6.3 V from 12 V, ADJ at 5.05 V, 300 mA: 5.7 x 0.3 + 6.95 x 50 µA = 1.7103 W."""
    assert regulator_heat(MODELS.get("78L09"), 18.0, 0.0, 9.0, 0.08) == pytest.approx(0.774)
    lm317 = MODELS.get("LM317")
    assert regulator_heat(lm317, 12.0, 5.05, 6.3, 0.3) == pytest.approx(1.7103475)


def test_a_regulators_heat_reads_its_output_meter(circuit: Builder) -> None:
    """The meter reads current into the out pin, so what it gives is minus that; a run
    without the meter (not an `.op`) gives no heat."""
    c = circuit("reg").rail("V+", 18.0)
    c.part("U1", "regulator", "V+", "o", "GND", model="78L09")
    built = c.build()
    nets, part = connect(built), built.part("U1")
    volts = {"V+": 18.0, "o": 9.0, GROUND: 0.0}
    model = MODELS.get("78L09")
    assert regulator_heat_at(part, model, nets, volts, {"U1.io": -0.08}) == pytest.approx(0.774)
    assert regulator_heat_at(part, model, nets, volts, {}) is None
