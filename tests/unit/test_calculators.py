"""`solum.calculators`: Tools → Calculators… (D-319, D-320, D-421), and the Power chip's
battery life (D-423)."""

import math
from pathlib import Path

import pytest

from solum.calculators import (
    FilterError,
    battery_capacity,
    battery_life,
    combine_view,
    corner_hz,
    db_view,
    divider_share,
    divider_view,
    effect,
    filter_view,
    led_chart,
    led_from,
    level_db,
    miller_parts,
    miller_view,
    ohms_view,
    pot_swap,
    pot_swap_view,
    pot_taper_chart,
    quarter_watt,
    rheostat_ohms,
)
from solum.guides import battery_guide
from solum.models import load_models
from solum.probe import op_data
from solum.simulate import OpResult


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


def test_an_leds_voltage_is_its_fitted_cards() -> None:
    """V = n·Vt·ln(I/IS + 1) + RS·I is the SPICE diode's forward curve: it gives what
    ngspice gave for every LED's validation record: the reds and green to 0.1 mV; the
    3 V blue and white to 2.5 mV, as `model_checks.diode_vf`'s three resizings of its
    resistor land a little off the current asked for at a 3.5 V drop."""
    for led_id in MODELS.ids("led"):
        model = MODELS.get(led_id)
        led = led_from(model, led_id)
        assert led is not None
        for check in model.info.validation:
            if check.quantity == "vf" and check.simulated is not None:
                assert led.volts(check.conditions["if"]) == pytest.approx(
                    check.simulated, abs=2.5e-3
                ), led_id


def test_the_current_meets_the_leds_curve() -> None:
    # the red 5 mm on 9 V through 4k7: 1.54 mA, where (9 − V(I)) / 4700 = I
    red = led_from(MODELS.get("WP7113SURDK"), "Red")
    assert red is not None and red.max_amps == pytest.approx(0.03)
    amps = red.amps(9.0, 4700.0)
    assert amps == pytest.approx(1.54e-3, rel=0.005)
    assert (9.0 - red.volts(amps)) / 4700.0 == pytest.approx(amps, rel=1e-6)


def test_the_led_resistor_chart() -> None:
    """Help → LED resistors: one LED of each colour, E6 from 1k to 22k on 9 V, every
    current in mA. A red drops 1.77 V at 2 mA, so 1k passes (9 − 1.8) / 1000 ≈ 7.1 mA and
    22k 0.33 mA."""
    chart = led_chart(MODELS)
    assert [led["name"] for led in chart["leds"]] == ["Red", "Green", "Blue", "White"]
    assert chart["leds"][0] == {"name": "Red", "volts": "1.77 V", "max": "30 mA"}
    assert [row["resistor"] for row in chart["rows"]] == [
        "1k", "1k5", "2k2", "3k3", "4k7", "6k8", "10k", "15k", "22k",
    ]  # fmt: skip
    assert chart["rows"][0]["amps"][0] == "7.1 mA"
    assert chart["rows"][4]["amps"] == ["1.5 mA", "1.5 mA", "1.4 mA", "1.4 mA"]
    assert chart["rows"][-1]["amps"][0] == "0.33 mA"


def test_a_volume_pot_with_a_tapering_resistor() -> None:
    """D-422: a linear pot at half, a ¼ resistor from the wiper to lug 1: (½ ‖ ¼) = ⅙ below
    the wiper, ½ above, so ⅙ / (⅙ + ½) = 25 % of the signal; to lug 3 it mirrors, 75 %."""
    assert divider_share(0.5, "B") == pytest.approx(0.5)
    assert divider_share(0.5, "A") == pytest.approx(0.1)
    assert divider_share(0.5, "B", 0.25, 1) == pytest.approx(0.25)
    assert divider_share(0.5, "B", 0.25, 3) == pytest.approx(0.75)
    # at a quarter: (¼ ‖ ¼) = ⅛ below, ¾ above: ⅛ / ⅞ = 1/7
    assert divider_share(0.25, "B", 0.25, 1) == pytest.approx(1 / 7)
    # the ends stay the ends: nothing at 0, all of it at full
    assert divider_share(0.0, "B", 0.25, 1) == pytest.approx(0.0, abs=1e-5)
    assert divider_share(1.0, "B", 0.25, 1) == pytest.approx(1.0, abs=1e-5)


def test_a_variable_resistor_with_a_resistor_across() -> None:
    """D-422, formulas.md: a 500k linear with a 500k across: 250k ‖ 500k = 167k at half,
    500k ‖ 500k = 250k at full; a 250k audio is 25k at half."""
    assert rheostat_ohms(500e3, 0.5, "B", 500e3) == pytest.approx(166_667, rel=1e-4)
    assert rheostat_ohms(500e3, 1.0, "B", 500e3) == pytest.approx(250e3, rel=1e-4)
    assert rheostat_ohms(250e3, 0.5, "A") == pytest.approx(25e3)


def test_the_pot_taper_chart() -> None:
    chart = pot_taper_chart()
    assert len(chart["rotation"]) == 51 and chart["rotation"][-1] == 100
    by = {c["label"]: c["values"] for c in chart["volume"] + chart["resistor"]}
    # in dB: a quarter of the signal is -12.0 dB, half -6.0, a tenth (audio at half) -20
    assert by["Linear, ¼ of the pot from wiper to lug 1"][25] == pytest.approx(-12.04, abs=0.01)
    assert by["Linear"][25] == pytest.approx(-6.02, abs=0.01)
    assert by["Audio"][25] == pytest.approx(-20.0, abs=0.01)
    assert by["Linear"][0] == -40.0  # fully down: the floor, not minus infinity
    assert by["500k linear, 500k across"][25] == pytest.approx(166.67)
    assert by["250k audio"][25] == pytest.approx(25)


def test_a_pot_made_to_act_as_a_smaller_one() -> None:
    """D-422: 500k → 250k wants 1 / (1/250k − 1/500k) = 500k, not an E12 value: 470k is the
    nearest, 500k ‖ 470k = 242k; halfway round it's at 250k ‖ 470k = 163k, 67 % of that.
    100k → 50k wants 100k exactly, halfway 50k ‖ 100k = 33.3k of 50k: 67 %."""
    swap = pot_swap(500e3, 250e3)
    assert (swap["resistor"], swap["gives"], swap["halfway"]) == ("470k", "242k", "67 %")
    assert pot_swap(100e3, 50e3) == {
        "exact": "100k",
        "pot": "100k",
        "wanted": "50k",
        "resistor": "100k",
        "gives": "50k",
        "halfway": "67 %",
    }
    # 500k → 100k wants 125k: 120k, 500k ‖ 120k = 96.8k; halfway 250k ‖ 120k = 81.1k, 84 %
    assert pot_swap(500e3, 100e3)["halfway"] == "84 %"
    with pytest.raises(ValueError, match="smaller"):
        pot_swap(100e3, 250e3)


def test_the_pot_swap_form() -> None:
    view = pot_swap_view("500k", "250k")
    assert view["working"] == (
        "R = 1 / (1/250k \u2212 1/500k) = 500k; nearest standard (E12): 470k, which gives 242k"
    )
    assert pot_swap_view("100k", "50k")["working"].endswith("100k is a standard value")
    with pytest.raises(FilterError, match="smaller than the pot"):
        pot_swap_view("100k", "250k")
    with pytest.raises(FilterError):
        pot_swap_view("", "250k")


def test_the_battery_holds_about_600_mah_to_nearly_flat(repo: Path) -> None:
    """D-423: Energizer 522 into 620 Ω, the current at each state's voltage summed over the
    hours between: 28 h at (9 + 7.4) / 2 V, 12 h at (7.4 + 6.6) / 2, 10 h at (6.6 + 5.5) / 2,
    all over 620 Ω = 0.3703 + 0.1355 + 0.0976 = 0.6034 Ah."""
    assert battery_capacity(battery_guide(repo / "library")) == pytest.approx(0.6034, abs=1e-4)


@pytest.mark.parametrize(
    ("amps", "hours", "text"),
    [
        (12e-3, 50.0, "~50 h"),  # the datasheet's own test: 50 h to nearly flat
        (4.2e-3, 142.857, "~140 h"),  # to 10 h past 100 h
        (26e-3, 23.077, "~25 h"),  # to 5 h under 100 h
        (85.7e-3, 7.001, "~7 h"),  # to the hour under 10 h
        (0.7e-3, 857.143, "~860 h"),
        (0.5e-3, 1200.0, "1000+ h"),  # a battery's shelf life ends it first
        (1.0, 0.6, "under 1 h"),
    ],
)
def test_battery_life_is_capacity_over_current_rounded(
    amps: float, hours: float, text: str
) -> None:
    life = battery_life(amps, 0.6)
    assert life is not None
    assert life["hours"] == pytest.approx(hours, rel=1e-3)
    assert life["text"] == text


def test_no_draw_no_battery_life() -> None:
    assert battery_life(0.0, 0.6) is None


def test_the_run_sends_battery_life_only_when_one_rail_draws_it_all() -> None:
    """D-423: a battery powers one rail, so two rails (±9 V) get none; nor does no capacity
    (a broken battery guide)."""
    one = op_data(OpResult({}, {}, supply={"V+": 6e-3}), 0.6)
    assert one["battery_life"]["text"] == "~100 h"
    assert op_data(OpResult({}, {}, supply={"V+": 6e-3, "V-": -6e-3}), 0.6)["battery_life"] is None
    assert op_data(OpResult({}, {}, supply={"V+": 6e-3}))["battery_life"] is None
    negative = op_data(OpResult({}, {}, supply={"V-": -6e-3}), 0.6)  # a Fuzz Face's −9 V
    assert negative["battery_life"]["text"] == "~100 h"


# ---- Miller capacitance (D-463) ----------------------------------------------------------


def test_miller_capacitance_by_hand() -> None:
    """The King Nothing's second stage: 1.7 pF grid to plate at a gain of 48 is 1.7 × 49 =
    83.3 pF, with 1.6 pF grid to cathode 84.9 pF; through 705k (R10 470k + R6 ∥ R12 235k)
    1 / (2π × 705k × 84.9p) = 2.66 kHz."""
    view = miller_view("48", "1.7p", "1.6p", "705k")
    assert view["miller"] == "83.3 pF" and view["total"] == "84.9 pF"
    assert view["working"] == "1.7 pF × (1 + 48) = 83.3 pF, + 1.6 pF = 84.9 pF"
    assert view["corner"]["text"] == "2.66 kHz"
    assert corner_hz(705e3, 84.9e-12) == pytest.approx(2659, rel=1e-3)
    assert view["corner"]["effect"].startswith("Cuts treble")


def test_miller_gain_in_db_or_inverted() -> None:
    """34 dB is 50.1 times; a gain written −48 (inverting) counts as 48; no source, no corner."""
    assert miller_view("34 dB", "1p")["times"] == "50.1"
    assert miller_view("-48", "1.7p")["total"] == miller_view("48", "1.7p")["total"]
    assert "corner" not in miller_view("48", "1.7p")


@pytest.mark.parametrize(
    ("gain", "across", "common", "source"),
    [("", "1.7p", "", ""), ("48", "", "", ""), ("0", "1.7p", "", ""), ("lots", "1.7p", "", ""),
     ("48", "-1p", "", ""), ("48", "1.7p", "", "0")],
)  # fmt: skip
def test_miller_refuses_what_it_cant_use(gain: str, across: str, common: str, source: str) -> None:
    with pytest.raises(FilterError):
        miller_view(gain, across, common, source)


def test_miller_parts_come_from_the_cards() -> None:
    """A tube's from its subcircuit's capacitors (the 12AX7's sheet: 1.7 pF grid to plate,
    1.6 pF grid to cathode), a transistor's CJC and CJE, a JFET's CGD and CGS."""
    parts = {p["id"]: p for p in miller_parts(MODELS)}
    assert (parts["12AX7"]["across"], parts["12AX7"]["common"]) == ("1p7", "1p6")
    assert parts["12AX7"]["names"] == ["grid to plate", "grid to cathode"]
    assert (parts["J201"]["across"], parts["J201"]["common"]) == ("1p", "3p")
    assert parts["2N5089"]["type"] == "bjt" and parts["2N5089"]["across"] == "4p64"
    assert {p["type"] for p in parts.values()} == {"triode", "bjt", "jfet"}
