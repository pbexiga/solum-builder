"""`solum.calculators`: Tools → Calculators… (D-319, D-320, D-421)."""

import math
from pathlib import Path

import pytest

from solum.calculators import (
    FilterError,
    brightness_words,
    calculator_leds,
    combine_view,
    corner_hz,
    db_view,
    divider_view,
    effect,
    filter_view,
    led_view,
    level_db,
    ohms_view,
    quarter_watt,
)
from solum.guides import led_guide
from solum.models import load_models


def test_the_corner_is_one_over_two_pi_r_c() -> None:
    # the guide's Formulas page: 4k7 and 47n give 720 Hz, 22n into 1M gives 7.2 Hz
    assert corner_hz(4700.0, 47e-9) == pytest.approx(720.5, abs=0.1)
    assert corner_hz(1e6, 22e-9) == pytest.approx(7.23, abs=0.01)
    assert corner_hz(1e5, 1e-6) == pytest.approx(1 / (2 * math.pi * 0.1))  # 1.59 Hz


def test_levels_of_a_one_pole_filter() -> None:
    # 3 dB down at the corner, 20 dB a decade beyond it, next to nothing a decade inside
    for kind in ("high", "low"):
        assert level_db(kind, 1000.0, 1000.0) == pytest.approx(-3.01, abs=0.01)
    assert level_db("high", 1000.0, 100.0) == pytest.approx(-20.04, abs=0.01)
    assert level_db("high", 1000.0, 10_000.0) == pytest.approx(-0.04, abs=0.01)
    assert level_db("low", 1000.0, 10_000.0) == pytest.approx(-20.04, abs=0.01)
    assert level_db("low", 1000.0, 100.0) == pytest.approx(-0.04, abs=0.01)


def test_the_users_example_one_micro_and_a_hundred_k() -> None:
    """The user (2026-11-13): 1 µF into 100 kΩ is about 1.6 Hz, so every guitar frequency
    passes; with 10 µF the corner is ten times lower."""
    view = filter_view("high", "100k", "1u", c2="10u")
    first, second = view["filters"]
    assert (first["r"], first["c"], first["corner_text"]) == ("100k", "1µ", "1.59 Hz")
    assert first["working"] == "1 / (2 × π × 100 kΩ × 1 µF) = 1.59 Hz"
    assert first["effect"] == "Far below a guitar's lowest note (82 Hz): the whole guitar passes."
    assert [lv["freq"] for lv in first["levels"]] == ["82 Hz", "1 kHz", "5 kHz"]
    assert [lv["db"] for lv in first["levels"]] == ["0.0 dB", "0.0 dB", "0.0 dB"]
    cut = filter_view("high", "10k", "100n")["filters"][0]  # 159 Hz
    assert [lv["db"] for lv in cut["levels"]] == ["−6.8 dB", "−0.1 dB", "0.0 dB"]
    assert (second["r"], second["c"], second["corner_text"]) == ("100k", "10µ", "159 mHz")
    assert view["change"].startswith("The corner moves 10 times lower, from 1.59 Hz to 159 mHz")


def test_what_a_corner_does_in_words() -> None:
    assert effect("high", 50.0) == (
        "Just under a guitar's lowest note (82 Hz): the lowest notes are down 1.4 dB."
    )
    assert effect("high", 720.0).startswith("Cuts bass: everything below about 720 Hz")
    assert effect("high", 9000.0).startswith("Above what a guitar speaker puts out")
    assert effect("low", 720.0).startswith("Cuts treble: everything above about 720 Hz")
    assert effect("low", 7000.0) == (
        "Just above what a guitar speaker puts out (about 5 kHz): the top is down 1.8 dB."
    )
    assert effect("low", 30_000.0).startswith("Far above what a guitar speaker puts out")
    assert effect("low", 20.0).startswith("Below a guitar's lowest note")


def test_one_filter_has_no_comparison_and_the_same_corner_says_so() -> None:
    assert "change" not in filter_view("low", "4k7", "47n")
    same = filter_view("low", "10k", "100n", r2="100k", c2="10n")
    assert same["change"] == "The same corner: R × C hasn't changed."
    up = filter_view("low", "10k", "100n", r2="1k")
    assert up["change"].startswith("The corner moves 10 times higher, from 159 Hz to 1.59 kHz")


@pytest.mark.parametrize(
    ("args", "says"),
    [
        (("band", "10k", "100n"), "Choose high-pass or low-pass."),
        (("high", "", "100n"), "leave the third blank"),
        (("high", "4k7F", "100n"), "ohms"),
        (("high", "0", "100n"), "The resistor must be above 0."),
        (("high", "10k", "100n", "1k"), "leave the third blank"),
        (("high", "10k"), "leave the third blank"),
    ],
)
def test_values_it_cant_use_are_refused_in_words(args: tuple[str, ...], says: str) -> None:
    with pytest.raises(FilterError) as err:
        filter_view(*args)
    assert says in str(err.value)


# ---- a filter's part from its corner


def test_a_capacitor_from_the_corner_and_the_resistor() -> None:
    """A bass cut at 100 Hz into a 1M input: C = 1 / (2π × 100 × 1M) = 1.59 nF; E12's
    nearest is 1n5, which puts the corner at 106 Hz, 6.1 % high."""
    found = filter_view("high", r="1M", freq="100")["find"]
    assert found["name"] == "capacitor"
    assert found["formula"] == "C = 1 / (2 × π × f × R)"
    assert (found["exact"], found["standard"], found["series"]) == ("1.59 nF", "1n5", "E12")
    assert found["filter"]["corner_text"] == "106 Hz" and found["corner_off"] == "+6.1 %"
    assert found["filter"]["c"] == "1n5" and found["filter"]["r"] == "1M"


def test_a_resistor_from_the_corner_and_the_capacitor() -> None:
    # the Tube Screamer's treble cut: 720 Hz with 47n wants 4.70 kΩ, which is 4k7
    found = filter_view("low", c="47n", freq="720")["find"]
    assert (found["name"], found["exact"], found["standard"]) == ("resistor", "4.7 kΩ", "4k7")
    assert found["corner_off"] == "+0.1 %"  # 4k7 itself gives 720.5 Hz
    # 1 kHz with 47n wants 3.39 kΩ: E12's nearest is 3k3, E24's 3k3 too, E6's 3k3
    assert [
        filter_view("low", c="47n", freq="1k", series=s)["find"]["standard"]
        for s in ("E12", "E24", "E6")
    ] == ["3k3"] * 3


def test_a_found_part_can_be_compared_too() -> None:
    """The found filter is the first of a comparison: 100 Hz into 1M is 1n5 at 106 Hz, and
    a 15n instead puts the corner ten times lower."""
    view = filter_view("high", r="1M", freq="100", c2="15n")
    assert view["filters"][0]["c"] == "1n5" and view["filters"][1]["r"] == "1M"
    assert view["change"].startswith("The corner moves 10 times lower, from 106 Hz to 10.6 Hz")
    assert "find" not in filter_view("high", "1M", "1n5")


@pytest.mark.parametrize(
    ("args", "says"),
    [
        (("high", "", "", "100"), "leave the third blank"),
        (("high", "1M", "", "0"), "corner frequency must be above 0"),
    ],
)
def test_finding_a_part_needs_one_of_them(args: tuple[str, str, str, str], says: str) -> None:
    with pytest.raises(FilterError, match=says):
        filter_view(*args)
    with pytest.raises(FilterError, match="Choose one of E12"):
        filter_view("high", r="1M", freq="100", series="E3")


# ---- voltage divider


def test_a_divider_and_what_it_feeds() -> None:
    """9 V through 10k and 10k: 4.5 V, 450 µA, and it looks like 5k to what it feeds. A
    100k load: 10k ‖ 100k = 9.09k, so 9 × 9.09 / 19.09 = 4.29 V, 4.8 % down."""
    view = divider_view("9", "10k", "10k")
    assert view["middle"] == "4.5 V"
    assert view["working"] == "9 V × 10 kΩ / (10 kΩ + 10 kΩ) = 4.5 V"
    assert (view["current"], view["source"]) == ("450 µA", "5 kΩ")
    assert view["holds"] == (
        "It holds within 1 % for anything above 495 kΩ on its middle, and 10 % above 45 kΩ."
    )
    assert "sag" not in view
    loaded = divider_view("9V", "10k", "10k", load="100k")
    assert loaded["loaded"] == "4.29 V"
    assert loaded["sag"] == "The load pulls the middle down 4.8 %, from 4.5 V to 4.29 V."


def test_a_divider_refuses_what_it_cant_use() -> None:
    with pytest.raises(FilterError, match=r"The top resistor must be above 0\."):
        divider_view("9", "0", "10k")
    with pytest.raises(FilterError, match="volts"):
        divider_view("9F", "10k", "10k")


# ---- parallel and series


def test_values_combined_both_ways() -> None:
    """10k and 22k: 32k in series, 10 × 22 / 32 = 6.88k in parallel. Capacitors the other
    way round: two 100n make 200n in parallel and 50n in series."""
    r = combine_view("resistor", values="10k, 22k")["totals"]
    assert r == {"listed": "10k, 22k", "series": "32 kΩ", "parallel": "6.88 kΩ"}
    c = combine_view("capacitor", values="100n;100n")["totals"]
    assert (c["series"], c["parallel"]) == ("50 nF", "200 nF")


def test_a_value_made_from_standard_parts() -> None:
    """6k5 isn't in E12: one 6k8 is 4.6 % high; 4k7 and 1k8 in series make it exactly; a
    pair in parallel comes within a fraction of a percent."""
    make = combine_view("resistor", target="6k5")["make"]
    assert (make["value"], make["series"]) == ("6.5 kΩ", "E12")
    one, added, parallel = make["options"]
    assert one == {"how": "one 6k8", "makes": "6.8 kΩ", "off": "+4.6 %"}
    assert added == {"how": "4k7 and 1k8 in series", "makes": "6.5 kΩ", "off": "0 %"}
    assert parallel["how"].endswith("in parallel")
    assert abs(float(parallel["off"].replace("\u2212", "-").rstrip(" %"))) < 0.5
    # capacitors add in parallel: 150n is 100n and 47n... or the nearest E12 pair
    caps = combine_view("capacitor", target="150n")["make"]["options"]
    assert caps[0] == {"how": "one 150n", "makes": "150 nF", "off": "0 %"}
    assert caps[1]["how"].endswith("in parallel") and caps[2]["how"].endswith("in series")


def test_combining_needs_something_to_do() -> None:
    with pytest.raises(FilterError, match="List some resistor values"):
        combine_view("resistor")
    with pytest.raises(FilterError, match="at most 6"):
        combine_view("resistor", values="1k,1k,1k,1k,1k,1k,1k")
    with pytest.raises(FilterError, match="Choose resistors or capacitors"):
        combine_view("inductor", values="1m")


# ---- decibels


def test_decibels_and_ratios_either_way() -> None:
    """+22 dB is 10^(22/20) = 12.6 times; twice is +6.0 dB, half −6.0 dB; a 0.3 V signal
    through +20 dB comes out at 3 V."""
    assert db_view(db="22") == {
        "db": "+22.0 dB",
        "times": "12.6",
        "working": "20 × log10(12.6) = +22.0 dB",
    }
    assert db_view(times="2")["db"] == "+6.0 dB"
    assert db_view(times="0.5x")["db"] == "\u22126.0 dB"
    assert db_view(db="-6 dB")["times"] == "0.501"
    assert db_view(db="20", volts="0.3")["out"] == "300 mV in, 3 V out"


@pytest.mark.parametrize(
    ("args", "says"),
    [
        ({}, "not both"),
        ({"db": "6", "times": "2"}, "not both"),
        ({"times": "0"}, "above 0"),
        ({"db": "loud"}, "Couldn't read 'loud' as decibels"),
    ],
)
def test_decibels_refuse_what_they_cant_use(args: dict[str, str], says: str) -> None:
    with pytest.raises(FilterError, match=says):
        db_view(**args)


# ---- Ohm's law and an LED's resistor (D-421) --------------------------------------------

LIBRARY = Path(__file__).parents[2] / "library"
MODELS = load_models([LIBRARY / "models"])
GUIDE = led_guide(LIBRARY)
LEDS = calculator_leds(MODELS, GUIDE)
RED, GREEN = LEDS["WP7113SURDK"], LEDS["WP7113GD"]


def test_ohms_law_any_two_of_three() -> None:
    # 9 V across 4k5 is 2 mA; 2 mA through 4k7 drops 9.4 V; 9 V across 4k7 is 1.91 mA
    found = ohms_view("9", "2m", "")
    assert found["answer"] == "4.5 kΩ"
    assert found["working"] == "R = V / I: 9 V / 2 mA = 4.5 kΩ"
    assert found["power"] == "P = V × I: 9 V × 2 mA = 18 mW"
    assert found["quarter"] == "18 mW in the resistor: fine for a ¼ W resistor."
    assert ohms_view("", "2m", "4k7")["answer"] == "9.4 V"
    assert ohms_view("9", "", "4k7")["answer"] == "1.91 mA"
    assert "standard" not in ohms_view("9", "", "4k7")


def test_a_resistance_found_comes_with_its_standard_neighbours() -> None:
    # 4k5 sits between 3k9 (9 / 3900 = 2.31 mA) and 4k7 (1.91 mA) in E12
    options = ohms_view("9", "2m", "")["standard"]["options"]
    assert [(o["value"], o["amps"], o["off"]) for o in options] == [
        ("3k9", "2.31 mA", "+15.4 %"),
        ("4k7", "1.91 mA", "−4.3 %"),
    ]
    # a standard value is its own neighbour
    assert [o["value"] for o in ohms_view("4.7", "1m", "")["standard"]["options"]] == ["4k7"]


def test_a_quarter_watt_resistor_and_too_much_for_it() -> None:
    # 9 V across 100 Ω: 0.81 W; a ¼ W one needs at least 9² / 0.25 = 324 Ω, so 330
    assert quarter_watt(0.25) == "250 mW in the resistor: fine for a ¼ W resistor."
    assert ohms_view("9", "", "100")["quarter"] == (
        "810 mW in the resistor: too much for a ¼ W resistor: with 9 V across it, use at least "
        "330 Ω, or a resistor rated above 810 mW."
    )
    # with the current fixed, only a bigger rating helps
    assert ohms_view("", "100m", "100")["quarter"].endswith("use a resistor rated above 1 W.")


@pytest.mark.parametrize(
    ("args", "says"),
    [
        (("9", "", ""), "leave the third blank"),
        (("9", "2m", "4k7"), "leave the third blank"),
        (("9", "0", ""), "current must be above 0"),
        (("9", "2x", ""), "Couldn't read"),
    ],
)
def test_ohms_law_refuses_what_it_cant_use(args: tuple[str, str, str], says: str) -> None:
    with pytest.raises(FilterError, match=says):
        ohms_view(*args)


def test_an_led_with_its_voltage_typed() -> None:
    # PHASES.md's example: 9 V, a red LED at 1.8 V, 2 mA: (9 − 1.8) / 0.002 = 3k6, so 3k3
    # ((9 − 1.8) / 3300 = 2.18 mA) or 3k9 (1.85 mA)
    view = led_view("9", vf="1.8", i="2m")
    assert view["answer"] == "3.6 kΩ" and view["vf_from"] == "as typed"
    assert [(o["value"], o["amps"]) for o in view["standard"]["options"]] == [
        ("3k3", "2.18 mA"),
        ("3k9", "1.85 mA"),
    ]
    assert view["brightness"] == []  # no sheet to say how bright
    assert led_view("9", vf="1.8", r="3k6")["answer"] == "2 mA"


def test_an_leds_voltage_is_its_fitted_cards() -> None:
    """V = n·Vt·ln(I/IS + 1) + RS·I is the SPICE diode's forward curve: it gives what
    ngspice gave for every LED's validation record: the reds and green to 0.1 mV; the
    3 V blue and white to 2.5 mV, as `model_checks.diode_vf`'s three resizings of its
    resistor land a little off the current asked for at a 3.5 V drop."""
    for led_id, led in LEDS.items():
        for check in MODELS.get(led_id).info.validation:
            if check.quantity == "vf" and check.simulated is not None:
                assert led.volts(check.conditions["if"]) == pytest.approx(
                    check.simulated, abs=2.5e-3
                ), led_id


def test_a_red_leds_resistor_and_brightness() -> None:
    # the red 5 mm drops 1.77 V at 2 mA: (9 − 1.77) / 2 mA = 3.61 kΩ; 750 mcd at 20 mA
    # is 75 mcd at 2 mA, 25 times the status LED's 3 mcd
    view = led_view("9", RED, i="2m", reference=GUIDE.reference)
    assert view["vf"] == "1.77 V"
    assert view["answer"] == "3.61 kΩ"
    assert view["brightness"][:2] == [
        "About 75 mcd (millicandela: how bright an LED looks from the front).",
        "An LED made for status lights gives about 3 mcd: this is 25 times brighter than it needs.",
    ]
    # a bigger resistor, no lower than 1 mA (no sheet shows less): (9 − 1.71) / 1 mA = 7k29,
    # so 6k8 (E12, at or under), 1.07 mA, 40 mcd
    assert view["brightness"][2] == (
        "With a 6k8 it would take 1.07 mA and give about 40 mcd: still easy to see (1 mA is "
        "as low as the LED's datasheet goes), and the battery lasts longer."
    )
    assert [o["mcd"] for o in view["standard"]["options"]] == ["82 mcd", "70 mcd"]
    assert view["limit"] is None


def test_the_current_through_a_resistor_meets_the_leds_curve() -> None:
    view = led_view("9", RED, r="4k7", reference=GUIDE.reference)
    assert view["answer"] == "1.54 mA"
    amps = 1.54e-3
    assert (9 - RED.volts(amps)) / 4700 == pytest.approx(amps, rel=0.01)


def test_brightness_in_words() -> None:
    # the green 5 mm: 30 mcd at 10 mA, so 0.6 mcd at 0.2 mA (under the status LED's 1.2 mcd
    # at the least) and 3 mcd at 1 mA (the status LED's typical)
    assert GREEN.brightness is not None
    dim = brightness_words(GREEN.brightness, 0.0002, GUIDE.reference)
    assert dim[1] == "Dim: an LED made for status lights gives about 3 mcd."
    same = brightness_words(GREEN.brightness, 0.001, GUIDE.reference)
    assert same[0].startswith("About 3 mcd (millicandela")
    assert same[1] == (
        "An LED made for status lights gives about 3 mcd: this is about as bright, enough to "
        "see it's on."
    )


def test_a_bigger_resistor_for_a_status_lights_brightness() -> None:
    """The green 5 mm gives 30 mcd at 10 mA, so 3 mcd (a status light's) at 1 mA: at 5 mA
    the suggestion aims at 1 mA for that brightness, not the floor; at 1 mA already, none."""
    green = led_view("9", GREEN, i="5m", reference=GUIDE.reference)["brightness"]
    assert green[2].startswith("With a 6k8 it would take")
    assert "as bright as a status light needs" in green[2]
    assert len(led_view("9", GREEN, i="1m", reference=GUIDE.reference)["brightness"]) == 2


def test_over_an_leds_maximum_is_said() -> None:
    # 9 V through 100 Ω into the red: about 70 mA, over its 30 mA
    view = led_view("9", RED, r="100", reference=GUIDE.reference)
    assert view["limit"] == (
        "Over the LED's maximum of 30 mA (its sheet): it will fail. Use a bigger resistor."
    )
    assert len(view["brightness"]) == 2  # no second suggestion of a bigger resistor
    options = led_view("9", RED, i="40m", reference=GUIDE.reference)["standard"]["options"]
    assert all(o["limit"] for o in options)


@pytest.mark.parametrize(
    ("kwargs", "says"),
    [
        ({"vf": "1.8"}, "current or the resistor"),
        ({"vf": "1.8", "i": "2m", "r": "4k7"}, "current or the resistor"),
        ({"i": "2m"}, "Pick an LED, or type its voltage"),
        ({"vf": "12", "i": "2m"}, "supply must be above the LED's voltage"),
        ({"vf": "12", "r": "1k"}, "supply must be above the LED's voltage"),
    ],
)
def test_an_led_refuses_what_it_cant_use(kwargs: dict[str, str], says: str) -> None:
    with pytest.raises(FilterError, match=says):
        led_view("9", **kwargs)


def test_leds_listed_from_the_library() -> None:
    """The shipped LEDs in leds.yaml's order, named with their sheet's brightness; without
    the guide, by id and without."""
    assert list(LEDS)[:2] == ["WP7113SURDK", "WP710A10SURDK"]
    assert all(led.brightness for led in LEDS.values())
    assert RED.max_amps == pytest.approx(0.03)
    bare = calculator_leds(MODELS, None)
    assert bare["WP7113GD"].name == "WP7113GD" and bare["WP7113GD"].brightness is None
