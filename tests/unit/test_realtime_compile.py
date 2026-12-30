"""A circuit as solum-engine's element list (D-1004), without either simulator: the lines of
small circuits against numbers worked by hand, and every refusal by name. That the lists play
right: `tests/sim/test_realtime_compile.py` and the parity suite."""

import math
from pathlib import Path

import pytest

from solum.circuit.build import CircuitBuilder
from solum.circuit.io import circuit_to_dict, load_circuit, parse_circuit
from solum.circuit.pot import pot_resistances
from solum.circuit.schema import Circuit
from solum.models import Model, ModelLibrary, load_models
from solum.realtime.cards import THERMAL_VOLTS, Unreadable, macromodel, subcircuit
from solum.realtime.compile import NotPlayable, compile_circuit, knob_ohms

LIBRARY = load_models([Path(__file__).parents[2] / "library" / "models"])


def with_card(base: str, name: str, card: str, spice_name: str = "MINE") -> ModelLibrary:
    """The library and a model `name`: `base`'s record with another card."""
    info = LIBRARY.get(base).info.model_copy(
        update={"id": name, "spice_name": spice_name, "params": {}}
    )
    return ModelLibrary(
        {**{i: LIBRARY.get(i) for i in LIBRARY.ids()}, name: Model(info=info, card=card)}
    )


def lines(circuit: Circuit, rest: dict[str, float] | None = None,
          models: ModelLibrary = LIBRARY) -> dict[str, list[str]]:  # fmt: skip
    """The list by element name: its letter, then everything after the name."""
    text = compile_circuit(circuit, models, rest or {}).text
    return {w[1]: [w[0], *w[2:]] for w in (ln.split() for ln in text.splitlines())}


def simple() -> CircuitBuilder:
    return CircuitBuilder("small").part("IN", "guitar", "in").part("OUT", "amp", "out", value="1M")


def test_plain_parts() -> None:
    b = simple().rail("V+", 9.0).part("R1", "resistor", "in", "out", value="4k7")
    b.part("C1", "capacitor", "out", "0", value="22n").part(
        "L1", "inductor", "out", "V+", value="1"
    )
    got = lines(b.build())
    assert got["R1"] == ["R", "in", "out", "4700"]
    assert got["C1"] == ["C", "out", "0", "2.2e-08"]
    assert got["L1"] == ["L", "out", "v_", "1"]
    assert got["V_IN"] == ["V", "in", "0", "0", "1"]  # no DC, all of the guitar
    assert got["V_RAIL1"] == ["V", "v_", "0", "9", "0"]
    assert got["R_OUT"] == ["R", "out", "0", "1000000"]


def test_the_nodes_are_the_nets() -> None:
    made = compile_circuit(simple().part("R1", "resistor", "in", "out", value="1k").build(),
                           LIBRARY, {})  # fmt: skip
    assert made.nodes["out"] == "out" and made.nodes["GND"] == "0"


def test_each_element_is_known_by_its_part() -> None:
    b = simple().part("VR1", "pot", "in", "out", "0", value="10k")
    b.part("D1", "diode", "out", "0", model="1N4148").part(
        "D2", "diode", "0", "out", model="1N4148"
    )
    made = compile_circuit(b.build(), LIBRARY, {})
    assert made.parts["R_VR1_a"] == made.parts["R_VR1_b"] == "VR1"
    assert made.parts["D1"] == "D1"  # both are its line


def test_a_knob_is_its_pots_two_resistors() -> None:
    b = simple().part("VR1", "pot", "0", "out", "in", value="100k", rotation=0.3, taper="A")
    circuit = b.build()
    low, high = pot_resistances(1e5, 0.3, "A")
    assert knob_ohms(circuit) == pytest.approx({"R_VR1_a": low, "R_VR1_b": high})
    assert float(lines(circuit)["R_VR1_a"][-1]) == pytest.approx(low)


def test_a_diode_and_its_capacitance_at_rest() -> None:
    """1N4148: CJO 4 pF, VJ 1, M 0.5: 3 V backwards leaves 4 / √4 = 2 pF."""
    b = simple().part("R1", "resistor", "in", "out", value="1k")
    circuit = b.part("D1", "diode", "0", "out", model="1N4148").build()
    kind, *nodes, saturation, emission, ohms, farads, twin = lines(circuit, {"out": 3.0})["D1"]
    assert (kind, nodes, twin) == ("D", ["0", "out"], "0")
    assert [float(saturation), float(emission), float(ohms)] == [2.32e-9, 1.797, 0.2449]
    assert float(farads) == pytest.approx(2e-12)


def test_diodes_back_to_back_share_a_port() -> None:
    b = simple().part("R1", "resistor", "in", "out", value="1k")
    b.part("D1", "diode", "out", "0", model="1N4148").part(
        "D2", "diode", "0", "out", model="1N4148"
    )
    b.part("D3", "diode", "0", "out", model="1N4148")  # no twin left for it
    b.part("D4", "diode", "out", "0", model="1N914")  # nor for another model
    got = lines(b.build())
    assert "D2" not in got
    assert got["D1"][-1] == "1" and float(got["D1"][-2]) == pytest.approx(8e-12)
    assert got["D3"][-1] == got["D4"][-1] == "0"


def test_a_transistors_values_and_capacitances() -> None:
    """2N5088 at 0.6 V on its base, 5 V on its collector: CJC / (1 + 4.4/1.2)^0.4718, and
    TF's charge at the collector current added to the base-emitter's."""
    b = simple().rail("V+", 5.0).part("R1", "resistor", "in", "out", value="1k")
    b.part("Q1", "bjt", "V+", "out", "0", model="2N5088")
    kind, *nodes = (got := lines(b.build(), {"out": 0.6, "V+": 5.0})["Q1"])[:4]
    values = [float(x) for x in got[4:]]
    assert (kind, nodes) == ("Q", ["v_", "out", "0"])
    assert values[:3] == [1, 7.732e-14, 1.055]
    cbe, cbc, *_ = values[18:]
    assert len(values) == 28
    assert cbc == pytest.approx(4.637e-12 / (1 + 4.4 / 1.2) ** 0.4718)
    slope = 1.055 * THERMAL_VOLTS
    diffusion = 8.733e-10 * 7.732e-14 / slope * math.exp(0.6 / slope)
    potential, grading = 0.9692, 0.3484  # past half its potential: ngspice's straight line
    line = (1 - 0.5 * (1 + grading) + grading * 0.6 / potential) / 0.5 ** (1 + grading)
    assert cbe == pytest.approx(4.058e-12 * line + diffusion)


def test_a_pnp_is_turned_round() -> None:
    b = simple().part("R1", "resistor", "in", "out", value="1k")
    b.part("Q1", "bjt", "0", "out", "0", model="2N3906")
    down, up = (lines(b.build(), {"out": v})["Q1"] for v in (-0.6, 0.6))
    assert down[4] == "-1" and float(down[22]) > float(up[22])  # -0.6 V on its base: conducting


def test_a_measured_jfet_plays_its_own_figures() -> None:
    b = simple().rail("V+", 9.0).part("R1", "resistor", "in", "out", value="1k")
    b.part("Q1", "jfet", "V+", "out", "0", model="J201", measured={"idss": 6e-4, "vp": -0.8})
    got = lines(b.build())["J_Q1"]
    assert [float(x) for x in got[4:7]] == pytest.approx([1, -0.8, 6e-4 / 0.64])


def test_a_zener_is_opened_up() -> None:
    """1N4742A: a forward diode, and one behind 10.9 V the other way."""
    b = simple().rail("V+", 18.0).part("R1", "resistor", "V+", "out", value="1k")
    got = lines(b.part("D1", "diode", "0", "out", model="1N4742A").build())
    assert got["dX_D1_d1"][:3] == ["D", "0", "out"]
    assert got["vX_D1_vz"] == ["V", "out", "x_d1.3", "10.9", "0"]
    assert got["dX_D1_dz"][:3] == ["D", "x_d1.3", "0"]


def op_amp(model: str) -> Circuit:
    b = simple().rail("V+", 9.0).part("R1", "resistor", "in", "out", value="1k")
    return b.part("U1", "opamp", "in", "out", "out", model=model).build()


def test_our_op_amp_plays_its_records_numbers() -> None:
    kind, *got = lines(op_amp("TL071"), {"V+": 9.0})["X_U1"]
    params = LIBRARY.get("TL071").info.params
    assert (kind, got[:5]) == ("O", ["in", "out", "v_", "0", "out"])
    assert [float(x) for x in got[5:9]] == [params[k] for k in ("gm", "i_max", "r1", "c1")]
    assert got[-4:] == ["4.5", "0", "0", "bjt"]  # half the supply, a plain tanh


def test_a_makers_op_amp_is_read_by_hand() -> None:
    """The 741: 10.16 µA into 7.957 k and 137.7 µS leaves 11.13 µA of slew; 20 pF."""
    o = macromodel(subcircuit(LIBRARY.get("LM741")))
    assert o.most_amps == pytest.approx(137.7e-6 * 7.957e3 * 10.16e-6)
    pair = 10.16e-6 / 2 / THERMAL_VOLTS
    assert o.siemens == pytest.approx(137.7e-6 * 7957 * pair / (1 + pair * 2740))
    assert (stage := o.second) is not None
    assert (stage.first_ohms, stage.second_ohms, stage.farads) == (1e5, 150, 20e-12)
    assert stage.siemens == pytest.approx(10.61e6 / 1e5)  # FB over R2
    # its clamps' diodes, 8e-16 A, drive it back ten million times over
    assert (stage.clamp_amps, stage.clamp_emission) == pytest.approx((8e-9, 1))
    assert o.headroom_high == 2.6
    assert (o.output_ohms, o.across_supply_ohms, o.input_kind) == (150, 18110, "bjt")
    assert o.bias_amps == pytest.approx(5.08e-6 / 63.5)


def test_a_makers_op_amp_brings_its_compensation() -> None:
    got = lines(op_amp("LM741"), {"V+": 9.0})
    kind, *words = got["X_U1"]
    assert (kind, words[5:7]) == ("P", ["x_u1.comp1", "x_u1.comp2"])
    assert got["CX_U1"] == ["C", "x_u1.comp1", "x_u1.comp2", "2e-11"]


@pytest.mark.parametrize("model", ["LM308", "LM833", "NE5532"])
def test_an_op_amps_input_diodes_are_one_back_to_back_pair(model: str) -> None:
    """Three chips' sheets have them (D-1008), in a maker's card or in ours; most don't."""
    b = simple().rail("V+", 9.0).part("R1", "resistor", "n", "out", value="1k")
    b.part("U1", "opamp", "in", "n", "out", model=model)
    got = lines(b.build(), {"V+": 9.0})
    assert got["DX_U1"] == ["D", "in", "n", "8e-16", "1", "0", "0", "1"]
    assert "DX_U1_back" not in got
    assert not any(k.startswith("DX") for k in lines(op_amp("LM741"), {"V+": 9.0}))


def test_an_opa2134s_inputs_are_clamped_to_its_supplies() -> None:
    b = simple().rail("V+", 9.0).part("R1", "resistor", "n", "a", value="1k")
    b.part("IC1A", "opamp", "in", "n", "a", model="OPA2134", half="a")
    b.part("IC1B", "opamp", "a", "out", "out", model="OPA2134", half="b")
    got = lines(b.build(), {"V+": 9.0})
    clamps = {k: v[1:3] for k, v in got.items() if k.startswith("DX_IC1A")}
    assert sorted(clamps.values()) == [["0", "in"], ["0", "n"], ["in", "v_"], ["n", "v_"]]


def test_an_lm358s_output_transistors_are_the_engines_own() -> None:
    """Its op-amp drives a net inside; three transistors, 30 µA through one (D-1009)."""
    b = simple().rail("V+", 9.0).part("R1", "resistor", "n", "a", value="1k")
    b.part("IC1A", "opamp", "in", "n", "a", model="LM358", half="a")
    b.part("IC1B", "opamp", "a", "out", "out", model="LM358", half="b")
    got = lines(b.build(), {"V+": 9.0})
    assert got["X_IC1A"][5] == "x_ic1a.b2"
    assert [got[f"QX_IC1A{q}"][1:4] for q in ("up", "dn", "sk")] == [
        ["v_", "x_ic1a.b2", "a"], ["0", "x_ic1a.b2", "a"], ["a", "x_ic1a.s", "0"]]  # fmt: skip
    assert float(got["VX_IC1Ask"][3]) == pytest.approx(0.02585 * math.log(30e-6 / 8e-16), abs=1e-3)


def test_only_a_large_transistor_moves_its_charge() -> None:
    """Silicon's few picofarads stay as they rest; germanium's follow the signal."""

    def charge(model: str) -> list[float]:
        circuit = simple().part("Q1", "bjt", "in", "out", "0", model=model).build()
        return [float(x) for x in lines(circuit)["Q1"][-8:]]

    assert charge("2N5088") == [0, 0.9692, 0.3484, 0, 1.2, 0.4718, 0.5, 0]
    assert charge("AC128") == [0, 0.75, 0.33, 1.958e-10, 0.75, 0.33, 0.5, 1.058e-07]


def test_an_op_amp_wired_otherwise_isnt_taken_for_the_usual_macromodel() -> None:
    card = LIBRARY.get("LM741").card
    for was, now in (
        ("ga	6  0 11 12", "ga	6  0 12 11"),
        ("ro1   8  5 150", "ro1   8  5 150\n  ro3   5  0 1k"),
        ("rp    3  4 18.11E3", ""),
        ("poly(5) vb vc ve vlp vln", "poly(5) vb ve vc vlp vln"),
    ):
        assert was in card
        changed = with_card("LM741", "M", card.replace(was, now), "UA741").get("M")
        with pytest.raises(Unreadable, match="another kind than the usual macromodel"):
            macromodel(subcircuit(changed))


def mosfet(model: str) -> Circuit:
    b = simple().rail("V+", 9.0).part("R1", "resistor", "V+", "out", value="1k")
    return b.part("Q1", "mosfet", "out", "in", "0", model=model).build()


def test_a_mosfet_and_its_body_diode() -> None:
    """2N7000 with its drain 5 V over its gate: 37.3 pF falls by an arctangent to 6.4. Its body
    diode's 26.5 pF is 5 V backwards: / (1 + 5 / 1.0171)^0.40407."""
    got = lines(mosfet("2N7000"), {"out": 5.0, "in": 0.0, "V+": 9.0})
    kind, *nodes = got["M_Q1"][:4]
    values = [float(x) for x in got["M_Q1"][4:]]
    assert (kind, nodes) == ("M", ["out", "in", "0"])
    assert values[:8] == [1, 2.3973, 0.4838, 1e-06, 0, 0.24488, 0, 1.1919]
    assert values[8:12] == [0, 1.0742, 0, 1.7221e-11]
    swing = (3.7315e-11 - 2.0146e-12) / (1 + math.pi / 2)
    assert values[12] == pytest.approx(3.7315e-11 - swing - swing * math.atan(0.30204 * 5))
    assert values[13:] == [2.0146e-12, 3.7315e-11, 0.30204]
    assert got["DM_Q1"][:6] == ["D", "0", "out", "9.1033e-13", "1.1464", "0.12828"]
    assert float(got["DM_Q1"][6]) == pytest.approx(2.6453e-11 / (1 + 5 / 1.0171) ** 0.40407)


def test_a_p_channel_card_that_says_little() -> None:
    """ngspice's own defaults, an IRF9540's; the body diode turned round."""
    library = with_card("2N7000", "MINE", ".model MINE VDMOS(pchan rds=1meg)")
    got = lines(mosfet("MINE"), {"out": 0.0, "in": 0.0}, library)
    values = [float(x) for x in got["M_Q1"][4:]]
    assert values[:8] == [-1, -3, 15, 0, 0, 0.1, 0, 1]
    assert values[11] == 1.4e-9 and values[13:] == [2e-11, 2e-9, 1]
    assert got["DM_Q1"][1:5] == ["out", "0", "1e-14", "1"]
    assert got["RM_Q1ds"] == ["R", "out", "0", "1000000"]


def test_a_4049s_inverters_are_two_mosfets_each() -> None:
    """No diodes but the input's: the output's are capacitors, the supply's is nothing. Units
    with nothing on them but a grounded input are left out."""
    b = simple().rail("V+", 9.0).part("R1", "resistor", "in", "out", value="1M")
    b.part("IC1A", "inverter", "in", "out", model="CD4049UB", half="a")
    for unit in "bcdef":
        b.part(f"IC1{unit.upper()}", "inverter", pins={"in": "0"}, model="CD4049UB", half=unit)
    got = lines(b.build(), {"V+": 9.0, "in": 4.0, "out": 4.0})
    chip = {n: w for n, w in got.items() if "IC1" in n}
    assert {n: w[0] for n, w in chip.items()} == {
        "mX_IC1A_mn": "M", "CmX_IC1A_mn": "C", "mX_IC1A_mp": "M", "CmX_IC1A_mp": "C",
        "dX_IC1A_din": "D"}  # fmt: skip
    assert chip["mX_IC1A_mn"][1:6] == ["out", "in", "0", "1", "1.3915"]
    assert chip["mX_IC1A_mp"][1:6] == ["out", "in", "v_", "-1", "-0.43687"]
    assert chip["CmX_IC1A_mp"][1:3] == ["out", "v_"]
    assert float(chip["CmX_IC1A_mp"][3]) == pytest.approx(4.6998e-12 / (1 + 5 / 0.8) ** 0.5)


def ota(model: str, **pins: str) -> Circuit:
    b = simple().rail("V+", 9.0).part("R1", "resistor", "V+", "i", value="27k")
    b.part("R2", "resistor", "V+", "m", value="1k").part("R3", "resistor", "V+", "x", value="1k")
    pins = {"iabc": "i"} | pins
    if model == "CA3080":
        return b.part("U1", "ota", "in", "m", "out", model=model, pins=pins).build()
    b.part("U1A", "ota", "in", "m", "out", model=model, half="a", pins=pins)
    return b.part("U1B", "ota", model=model, half="b").build()


OTA_REST = {"V+": 9.0, "in": 4.5, "m": 4.5, "out": 4.0, "i": 0.65}


def test_an_ota_plays_its_records_numbers() -> None:
    """CA3080 with 0.65 V on its bias pin: 47 µA through its junction and 16 ohms, worked out
    again from the current; each base's share by the sheet's line, the swing by its."""
    got = lines(ota("CA3080"), OTA_REST)
    kind, *nodes = got["X_U1"][:7]
    values = [float(x) for x in got["X_U1"][7:]]
    k = LIBRARY.get("CA3080").info.params
    assert (kind, nodes) == ("A", ["in", "m", "v_", "0", "out", "i"])
    assert values[:3] == [k["bias_is"], k["bias_n"], k["bias_rs"]]
    loss, drawn, source, sink, high, low, half = values[3:]
    amps = k["early"] * 2 / float(got["RX_U10"][-1])
    volts = k["bias_n"] * THERMAL_VOLTS * math.log(amps / k["bias_is"] + 1) + k["bias_rs"] * amps
    assert volts == pytest.approx(0.65, abs=1e-6)
    assert loss == pytest.approx(10 ** (-2.85139 + 0.863627 * math.log10(amps)) / amps, rel=1e-6)
    assert (drawn, source, sink, half) == (1.5, 1, 1, 4.5)
    assert high == pytest.approx(1.09515 + 0.15 * math.log10(amps / 1e-6))
    assert low == pytest.approx(0.465051 + 0.05 * math.log10(amps / 1e-6))
    assert got["CX_U1out"] == ["C", "out", "0", "5.6e-12"]


def test_the_half_of_an_otas_output_that_cant_reach_is_off() -> None:
    """Held 0.6 V under V+ it only sinks; 0.2 V over V- it only gives. Then only the supply
    itself stops it."""
    for out, halves, room in ((8.4, ["0", "1"], 0), (0.2, ["1", "0"], 1)):
        got = lines(ota("CA3080"), OTA_REST | {"out": out})["X_U1"]
        assert got[12:14] == halves
        assert float(got[14 + room]) == 0 < float(got[15 - room])


def test_only_what_is_wired_of_an_lm13700_plays() -> None:
    bare = lines(ota("LM13700"), OTA_REST | {"i": 1.3})
    assert "X_U1A" in bare
    assert not [n for n in bare if "U1B" in n or n.startswith(("DX", "QX"))]
    full = lines(ota("LM13700", dbias="x", bufin="out", bufout="x"), OTA_REST | {"i": 1.3})
    assert [full[f"DX_U1A{i}"][1:3] for i in "+-"] == [["x", "in"], ["x", "m"]]
    assert full["QX_U1A12"][1:4] == ["v_", "out", "x_u1a.q13b"]
    assert full["QX_U1A13"][1:4] == ["v_", "x_u1a.q13b", "x"]


def test_an_ota_whose_inputs_rest_where_they_dont_work() -> None:
    with pytest.raises(NotPlayable) as refused:
        compile_circuit(ota("CA3080"), LIBRARY, OTA_REST | {"in": 0.0, "m": 0.0})
    [reason] = refused.value.reasons
    assert reason.text == ("U1 uses CA3080: inputs that rest outside the range they work in, "
                           "which the live engine can't play.")  # fmt: skip


@pytest.mark.parametrize("name", LIBRARY.ids("ota"))
def test_an_otas_record_has_its_cards_numbers(name: str) -> None:
    """The live engine plays the record's numbers, ngspice the card (D-1012)."""
    model = LIBRARY.get(name)
    k = {n: f"{v:.6g}" for n, v in model.info.params.items()}
    rs = k["bias_rs"]
    said = [
        f".model DBIAS D(IS={k['bias_is']} N={k['bias_n']} RS={rs})",
        f"*log10(min(max(v(ia),1e-7),1e-3))+({k['base_0']})",
        f"Bq vp vn I={k['iq_share']}*v(ia)",
        f"v(vp)-{k['cm_pos']}-(0.5*",
        f"-v(vn)-{k['cm_neg']},0)",
        f"/{k['early']})",
        f"Cout out vn {k['c_out']}\n",
        f"Cinp inp vn {k['c_in']}\n",
        f"Cinn inn vn {k['c_in']}\n",
    ]
    for rail, side in (("v(vp)-", "pos"), ("v(out)-v(vn)-", "neg")):
        head, decade = k[f"head_{side}"], k[f"head_{side}_decade"]
        moves = f"({head}+({decade})*log10(max(v(ia),1e-7)/1e-6))"
        said.append(rail + (head if decade == "0" else moves))
    if k["base_2"] == "0":
        said.append(f"pwr(10,({k['base_1']})*log10(")
    else:
        said.append(f"pwr(10,(({k['base_2']})*log10(min(max(v(ia),1e-7),1e-3))+({k['base_1']}))")
    if k["c_through"] != "0":
        said.append(f"Cio inn out {k['c_through']}\n")
    if "junction_is" in k:
        said += [f".model DLIN D(IS={k['junction_is']} N=1)",
                 f".model QBUF NPN(IS={k['junction_is']} BF={k['buffer_bf']})"]  # fmt: skip
    assert [s for s in said if s not in model.card] == []


def starter(name: str) -> Circuit:
    return load_circuit(Path(__file__).parents[2] / "library" / "starters" / f"{name}.json")


def test_an_inverting_pump_is_a_resistor_and_what_it_draws() -> None:
    """MAX1044 with its sheet's 10 µF: -V+ behind r_out. On 9 V with -8 V out, it gives
    (9 - 8) / r_out and draws that and its own current."""
    b = simple().rail("V+", 9.0).part("R1", "resistor", "in", "out", value="1k")
    b.part("C1", "capacitor", "cp", "cm", value="10u").part(
        "C2", "capacitor", "n", "0", value="10u"
    )
    b.part("U1", "chargepump", model="MAX1044",
           pins={"in": "V+", "gnd": "0", "cap+": "cp", "cap-": "cm", "out": "n"})  # fmt: skip
    got = lines(b.build(), {"V+": 9.0, "n": -8.0})
    k = LIBRARY.get("MAX1044").info.params
    volts = {"v_": 9.0, "n": -8.0}

    def amps(name: str) -> float:
        given = [w for n, w in got.items() if n.startswith(f"{name}_") and w[0] == "G"]
        return float(got[name][-1]) + sum(float(w[-1]) * volts[w[3]] for w in given)

    assert got["B_U1_out"][:3] == ["I", "0", "n"]
    assert amps("B_U1_out") == pytest.approx(-1 / k["r_out"])
    assert amps("B_U1_in") == pytest.approx(1 / k["r_out"] + k["i_q"])


def test_a_boosts_mosfet_is_left_out_and_no_other() -> None:
    circuit = starter("king-nothing")
    rest = {"V+": 12.0}
    b = CircuitBuilder("more").part("Q9", "mosfet", "V+", "0", "0", model="2N7000")
    data = circuit_to_dict(circuit)
    for kind in ("parts", "labels"):  # clear of the drawing
        data[kind] += [{**i, "pos": [i["pos"][0], i["pos"][1] + 9000]} for i in b.data()[kind]]
    text = compile_circuit(parse_circuit(data), LIBRARY, rest).text
    assert "Q102" not in text and "M_Q9" in text


def test_a_diode_that_would_break_down_on_what_a_boost_makes() -> None:
    """A 1N4148's 100 V is fine on a 12 V supply, and beside a boost's 250 V, but not
    where it rests at 60 and may swing to 120."""
    b = simple().rail("V+", 12.0).part("R1", "resistor", "in", "out", value="1k")
    circuit = b.part("D1", "diode", "0", "out", model="1N4148").build()
    compile_circuit(circuit, LIBRARY, {"out": 12.0, "in": 250.0})
    with pytest.raises(NotPlayable, match="breaks down"):
        compile_circuit(circuit, LIBRARY, {"out": 60.0})


def test_every_part_in_the_way_is_named_at_once() -> None:
    b = simple().rail("V+", 110.0).part("R1", "resistor", "in", "out", value="1k")
    for ref in ("D1", "D2"):
        b.part(ref, "diode", "0", "out", model="1N4148")
    with pytest.raises(NotPlayable) as refused:
        compile_circuit(b.build(), LIBRARY, {})
    assert [r.ref for r in refused.value.reasons] == ["D1", "D2"]


@pytest.mark.parametrize(
    ("base", "kind", "card", "why"),
    [
        ("2SK209-GR", "jfet", ".model MINE NJF(level=2 vto=-1 beta=1m)", "a level 2 card"),
        ("2SK209-GR", "jfet", ".model MINE NJF(vto=-1 beta=1m b=0.3)", "a B or an N of its own"),
        ("2N7000", "mosfet", ".model MINE NMOS(vto=2 kp=0.1)", "another kind than VDMOS"),
        ("2N7000", "mosfet", ".model MINE VDMOS(vto=2 rq=1 vq=5)", "quasi-saturation"),
        ("1N4148", "diode", ".model MINE D(is=1n bv=5.1)", "a diode that breaks down at 5.1 V"),
        ("BAT41", "diode", ".subckt MINE 1 2\nB1 1 2 I=V(1,2)\n.ends", "formulas in it"),
        ("BAT41", "diode", ".subckt MINE 1 2 params: x=1\nR1 1 2 1\n.ends", "parameters"),
        ("12AX7", "triode", ".subckt MINE P G K\nB1 P K I=V(G,K)\n.ends", "one of ours"),
        ("TL071", "opamp", ".subckt MINE 1 2 3 4 5\nE1 5 0 1 2 1e5\n.ends", "macromodel"),
        ("CA3080", "ota", ".subckt MINE 1 2 3 4 5 6\nG1 3 0 1 2 1\n.ends", "one of ours"),
    ],
)
def test_cards_it_cant_read(base: str, kind: str, card: str, why: str) -> None:
    b = simple().rail("V+", 9.0).part("R1", "resistor", "in", "out", value="1k")
    nets = {"jfet": ("V+", "in", "out"), "mosfet": ("V+", "in", "out"), "diode": ("out", "0"),
            "opamp": ("in", "out", "out"), "ota": ("in", "0", "out", "V+")}  # fmt: skip
    refs = {"jfet": "Q1", "mosfet": "Q1", "diode": "D1", "triode": "V1A"}
    ref = refs.get(kind, "U1")
    if kind == "triode":
        b.part("V1A", kind, "V+", "in", "out", model="MINE", half="a")
        b.part("V1B", kind, "V+", "0", "0", model="MINE", half="b")
        b.part("V1C", "heater", pins={"F1": "V+", "F2": "0"}, model="MINE")
    else:
        b.part(ref, kind, *nets[kind], model="MINE")
    with pytest.raises(NotPlayable) as refused:
        compile_circuit(b.build(), with_card(base, "MINE", card), {})
    reason = refused.value.reasons[0]
    assert reason.ref == ref
    assert reason.text.startswith(f"{ref} uses MINE: ") and why in reason.text
