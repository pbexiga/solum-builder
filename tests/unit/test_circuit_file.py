"""Circuit schema: validation, plain-English errors, round trips, migrations."""

import copy
import json
import re
from pathlib import Path
from typing import Any

import pytest
import yaml

from solum.circuit.connectivity import connect
from solum.circuit.io import (
    CircuitError,
    circuit_to_dict,
    load_circuit,
    parse_circuit,
    save_circuit,
)
from solum.circuit.migrations import MigrationError, migrate
from solum.circuit.refs import ref_key
from solum.circuit.schema import (
    SCHEMA_VERSION,
    Bjt,
    Capacitor,
    Guitar,
    Inductor,
    Jfet,
    Mc34063,
    Resistor,
    Timer,
    Trimmer,
    id_from_name,
    json_schema_text,
)
from solum.stripboard.board import layout_data, layout_from_data
from tests.jig import one_board

FIXTURE = Path(__file__).parents[1] / "fixtures" / "circuits" / "jfet-drive.json"


@pytest.fixture
def data() -> dict[str, Any]:
    loaded: dict[str, Any] = json.loads(FIXTURE.read_text())
    return loaded


def test_loads_the_spec_example(data: dict[str, Any]) -> None:
    c = load_circuit(FIXTURE)
    assert c.name == "Example JFET drive"
    q1 = c.part("Q1")
    assert isinstance(q1, Jfet) and q1.measured is not None
    assert q1.measured.idss == pytest.approx(0.6e-3)
    rt1 = c.part("TR1")
    assert isinstance(rt1, Trimmer) and rt1.bias_target is not None
    assert rt1.bias_target.node == "Q1.D"
    assert c.wires[0].from_ == (20, 100)
    assert c.probes.in_ == "IN.out"


def test_round_trip_keeps_the_file_as_written(data: dict[str, Any], tmp_path: Path) -> None:
    c = parse_circuit(data)
    out = tmp_path / "sub" / "c.json"
    save_circuit(c, out)
    assert load_circuit(out) == c
    assert json.loads(out.read_text()) == circuit_to_dict(c)
    assert circuit_to_dict(c)["parts"][1]["value"] == "22n"  # values stay as typed
    assert [p.name for p in tmp_path.rglob("*")] == ["sub", "c.json"]  # no temp files left


def test_saved_file_has_no_defaults(data: dict[str, Any]) -> None:
    saved = circuit_to_dict(parse_circuit(data))
    assert saved["schema"] == SCHEMA_VERSION
    assert "template" not in saved
    assert "rot" not in saved["parts"][0]


def _error(data: dict[str, Any]) -> str:
    with pytest.raises(CircuitError) as err:
        parse_circuit(data)
    return str(err.value)


def test_bad_value_names_the_part(data: dict[str, Any]) -> None:
    data["parts"][2]["value"] = "4k7k"
    assert "part R1 value: Couldn't read the value '4k7k'" in _error(data)


def test_zero_resistance_is_rejected(data: dict[str, Any]) -> None:
    data["parts"][2]["value"] = 0
    assert "part R1 value: 0.0 must be greater than zero" in _error(data)


def test_duplicate_refs(data: dict[str, Any]) -> None:
    data["parts"][5]["ref"] = "R1"
    assert "each ref must be unique; repeated: R1" in _error(data)


def test_unknown_field_is_caught(data: dict[str, Any]) -> None:
    data["parts"][2]["valu"] = "10k"
    assert "part R1 valu: Extra inputs are not permitted" in _error(data)


def test_unknown_part_type(data: dict[str, Any]) -> None:
    data["parts"][2]["type"] = "transformer"
    assert "part R1" in _error(data)


def test_pickup_source_needs_values(data: dict[str, Any]) -> None:
    data["parts"][0]["source"] = "pickup"
    assert "needs pickup values" in _error(data)


def test_switch_position_past_last_throw(data: dict[str, Any]) -> None:
    data["parts"].append({"ref": "SW1", "type": "switch", "kind": "rotary-1p3t", "position": 3})
    assert "a 1P3T has 3 positions" in _error(data)


def test_switch_position_names_one_per_position(data: dict[str, Any]) -> None:
    """D-143: names are optional, but one for each of the type's positions."""
    data["parts"].append({"ref": "SW1", "type": "switch", "kind": "spdt", "names": ["Thick"]})
    assert "has 2 positions, so give 2 position names (or none)" in _error(data)
    data["parts"][-1]["names"] = ["Thick", "x" * 25]
    assert "at most 24 characters" in _error(data)
    data["parts"][-1]["names"] = ["Thick", "Thin"]
    assert parse_circuit(data).part("SW1").position_names == ["Thick", "Thin"]  # type: ignore[union-attr]


def test_switch_kind_must_exist(data: dict[str, Any]) -> None:
    data["parts"].append({"ref": "SW1", "type": "switch", "kind": "5pdt"})
    assert "no switch type '5pdt'" in _error(data)


def test_multi_pole_switch_needs_every_pole() -> None:
    """D-143: a DPDT is SW1A and SW1B, one type, position and label."""
    data: dict[str, Any] = {"schema": SCHEMA_VERSION, "id": "x", "name": "x", "parts": []}
    data["parts"].append({"ref": "SW1A", "type": "switch", "kind": "dpdt", "pole": "a"})
    assert "SW1B isn't in the file" in _error(data)
    data["parts"].append({"ref": "SW1B", "type": "switch", "kind": "dpdt", "pole": "b",
                          "position": 1})  # fmt: skip
    assert "need the same type, position, label and position names" in _error(data)
    data["parts"][-1]["position"] = 0
    parse_circuit(data)
    data["parts"].append({"ref": "SW2", "type": "switch", "kind": "dpdt"})
    assert "each is its own part" in _error(data)


def test_pole_refs_end_in_their_letter() -> None:
    data: dict[str, Any] = {"schema": SCHEMA_VERSION, "id": "x", "name": "x", "parts": []}
    data["parts"] += [{"ref": "SW1A", "type": "switch", "kind": "dpdt", "pole": "a"},
                      {"ref": "SW1C", "type": "switch", "kind": "dpdt", "pole": "b"}]  # fmt: skip
    assert "Pole B of a switch is SW, a number and B, like SW1B." in _error(data)


def test_one_dc_jack() -> None:
    data: dict[str, Any] = {"schema": SCHEMA_VERSION, "id": "x", "name": "x",
                            "parts": [{"ref": "DC", "type": "dcjack"}] * 2}  # fmt: skip
    assert "A circuit has one DC jack (DC)." in _error(data)
    data["parts"] = [{"ref": "J1", "type": "dcjack"}]
    assert "The DC jack is always DC." in _error(data)


def test_unicode_micro_value(data: dict[str, Any]) -> None:
    data["parts"][6]["value"] = "1µ"
    assert circuit_to_dict(parse_circuit(data))["parts"][6]["value"] == "1µ"


def test_empty_circuit_is_valid() -> None:
    c = parse_circuit({"schema": 1, "id": "empty", "name": "Empty", "parts": []})
    assert c.parts == []


def test_unreadable_files(tmp_path: Path) -> None:
    with pytest.raises(CircuitError, match="Couldn't read"):
        load_circuit(tmp_path / "missing.json")
    bad = tmp_path / "bad.json"
    bad.write_text("{ nope")
    with pytest.raises(CircuitError, match="isn't valid JSON"):
        load_circuit(bad)
    bad.write_text("[1, 2]")
    with pytest.raises(CircuitError, match="expected a JSON object"):
        load_circuit(bad)


def test_newer_schema_is_refused(data: dict[str, Any]) -> None:
    data["schema"] = SCHEMA_VERSION + 1
    assert "newer Solum Builder" in _error(data)


def test_missing_schema_is_refused(data: dict[str, Any]) -> None:
    del data["schema"]
    assert 'no "schema" version' in _error(data)


def test_migrations_run_in_order(data: dict[str, Any]) -> None:
    """With a pretend v2 and v3, a v1 file is upgraded step by step."""
    steps = {
        1: lambda d: {**d, "tags": []},
        2: lambda d: {**d, "tags": [*d["tags"], "v3"]},
    }
    data["schema"] = 1
    original = copy.deepcopy(data)
    upgraded = migrate(data, steps, current=3)
    assert upgraded["schema"] == 3
    assert upgraded["tags"] == ["v3"]
    assert data == original  # input untouched


def test_missing_migration_step(data: dict[str, Any]) -> None:
    data["schema"] = 1
    with pytest.raises(MigrationError, match="can't be upgraded"):
        migrate(data, {}, current=2)


def test_committed_json_schema_is_current(repo: Path) -> None:
    committed = (repo / "docs" / "circuit.schema.json").read_text()
    assert committed == json_schema_text(), "Run `make schema` and commit the result."


def test_with_part_changes_one_part_and_validates(data: dict[str, Any]) -> None:
    c = parse_circuit(data)
    turned = c.with_part("TR1", rotation=0.25)
    rt1 = turned.part("TR1")
    assert isinstance(rt1, Trimmer) and rt1.rotation == pytest.approx(0.25)
    assert c.part("TR1") != rt1  # the original is untouched
    assert turned.part("R1") == c.part("R1")
    swapped = c.with_part("R1", value="4k7")
    assert circuit_to_dict(swapped)["parts"][2]["value"] == "4k7"
    with pytest.raises(ValueError, match="less than or equal to 1"):
        c.with_part("TR1", rotation=1.5)
    with pytest.raises(KeyError):
        c.with_part("R99", value="1k")


def test_schema_v1_file_loads_as_current(repo: Path) -> None:
    """v2 added `tags`, v3 power mode `custom`, v4 the provenance map, v5 the version tag
    (and dropped provenance), v6 text blocks (and dropped the power mode); a v1 file
    loads unchanged and saves as v6 at v1.0."""
    c = load_circuit(repo / "tests/fixtures/circuits/old/schema-v1.json")
    assert c.schema_ == SCHEMA_VERSION
    assert c.tags == [] and c.texts == []
    assert [p.ref for p in c.parts] == ["R1", "R2"]
    assert circuit_to_dict(c)["schema"] == SCHEMA_VERSION
    assert (str(c.version), c.final) == ("v1.0", False)


def test_schema_v2_file_loads_as_current(repo: Path) -> None:
    c = load_circuit(repo / "tests/fixtures/circuits/old/schema-v2.json")
    assert c.schema_ == SCHEMA_VERSION
    assert c.tags == ["divider"]
    assert c.power.rails == {"V+": pytest.approx(9.0)}


@pytest.mark.parametrize("old", ["schema-v3.json", "schema-v4.json"])
def test_provenance_is_dropped_and_the_version_starts_at_1_0(repo: Path, old: str) -> None:
    """v5: a pasted block is a plain copy; the record of where it came from goes (D-075)."""
    c = load_circuit(repo / "tests/fixtures/circuits/old" / old)
    assert c.schema_ == SCHEMA_VERSION
    data = circuit_to_dict(c)
    assert "provenance" not in data
    assert data["version"] == {"major": 1, "minor": 0}
    assert list(data)[:4] == ["schema", "id", "name", "version"]


def test_version_tag(data: dict[str, Any]) -> None:
    data["version"] = {"major": 2, "minor": 12}
    data["final"] = True
    c = parse_circuit(data)
    assert (str(c.version), c.final) == ("v2.12", True)
    assert circuit_to_dict(c)["final"] is True
    data["version"] = {"major": 0, "minor": 1}
    assert "greater than or equal to 1" in _error(data)
    data["version"] = {"major": 1, "minor": -1}
    assert "greater than or equal to 0" in _error(data)
    data["version"] = {"major": 1}
    assert str(parse_circuit(data).version) == "v1.0"


def test_ports_must_name_a_net_on_the_sheet(data: dict[str, Any]) -> None:
    data["labels"] = [{"net": "IN", "pos": [0, 0]}]
    data["power"] = {"rails": {"V+": 9.0}}
    data["ports"] = {"in": "IN", "supply": "V+"}
    assert parse_circuit(data).ports == {"in": "IN", "supply": "V+"}
    data["ports"]["out"] = "OUT"
    assert "port 'out' is on net 'OUT', but no label on the sheet is called 'OUT'" in _error(data)


def test_a_v5_own_supply_becomes_the_ideal_one(repo: Path) -> None:
    """v6 (D-091): a DC source driving V+ or V- from GND goes and sets the rail (12 V on
    V+; 9 V drawn GND → V- is -9 V), its note with it; the bias battery V2 stays."""
    c = load_circuit(repo / "tests/fixtures/circuits/old/schema-v5-own-supply.json")
    assert c.power.rails == {"V+": pytest.approx(12.0), "V-": pytest.approx(-9.0)}
    assert [p.ref for p in c.parts] == ["R1", "V2", "R2"]
    assert [(p.ref, p.note) for p in c.parts if p.note] == [("V2", "a bias battery")]
    nets = connect(c)
    assert (nets.net_of("R1", "1"), nets.net_of("R1", "2")) == ("V+", "V-")
    assert "mode" not in circuit_to_dict(c)["power"]


def test_a_v5_supply_through_a_series_resistor_keeps_the_resistor(repo: Path) -> None:
    """The old charge pump: V1 (16 V) → R1 (50 Ω) → V+. V1 goes, V+ is 16 V, and a V+
    label takes V1's + pin, so R1 and C1 are still drawn where they were."""
    c = load_circuit(repo / "tests/fixtures/circuits/old/schema-v5-series.json")
    assert c.power.rails == {"V+": pytest.approx(16.0)}
    assert [p.ref for p in c.parts] == ["R1", "C1"]
    assert {"net": "V+", "pos": [0, 0]} in [
        lb.model_dump(mode="json", exclude_defaults=True) for lb in c.labels
    ]
    assert connect(c).net_of("R1", "1") == "V+"


def test_a_v6_file_has_no_power_mode(data: dict[str, Any]) -> None:
    data["schema"] = SCHEMA_VERSION
    data["power"] = {"mode": "ideal", "rails": {"V+": 9.0}}
    assert "power.mode: Extra inputs are not permitted" in _error(data)


def test_text_blocks_round_trip(data: dict[str, Any]) -> None:
    data["texts"] = [{"text": "Bias Q1 to 4.5 V\nwith TR1", "pos": [40, -80]}]
    c = parse_circuit(data)
    assert c.texts[0].text == "Bias Q1 to 4.5 V\nwith TR1" and c.texts[0].pos == (40, -80)
    assert circuit_to_dict(c)["texts"] == data["texts"]
    data["texts"] = [{"title": "Bias", "pos": [0, 0]}]  # a title alone will do
    assert parse_circuit(data).texts[0].text == ""
    data["texts"] = [{"title": " ", "text": "", "pos": [0, 0]}]
    assert "needs a title or some text" in _error(data)
    data["texts"] = [{"title": "x" * 101, "text": "a", "pos": [0, 0]}]
    assert "at most 100 characters" in _error(data)
    data["texts"] = [{"text": "x" * 2001, "pos": [0, 0]}]
    assert "at most 2000 characters" in _error(data)


@pytest.mark.parametrize(
    ("rails", "message"),
    [
        (
            {"VBAT": 9.0},
            "power: supply rails are V+ and V- only, but this file has one called 'VBAT'. "
            "Rename it to V+ (positive) or V- (negative) in the file, and its labels with it.",
        ),
        (
            {"GND": 1.0},
            "power: supply rails are V+ and V- only, but this file has one called 'GND'.",
        ),
        ({"V+": -9.0}, "power: V+ is the positive supply, so it can't be -9 V."),
        ({"V-": 9.0}, "power: V- is the negative supply, so it can't be 9 V."),
        ({"V-": 0.0}, "power: V- is the negative supply, so it can't be 0 V."),
    ],
)
def test_rails_are_v_plus_and_v_minus_only(
    data: dict[str, Any], rails: dict[str, float], message: str
) -> None:
    """D-071: a file naming any other rail is refused with a plain message."""
    data["power"] = {"rails": rails}
    assert message in _error(data)
    data["power"] = {"rails": {"V+": 9.0, "V-": -9.0}}
    assert parse_circuit(data).power.rails == {"V+": 9.0, "V-": -9.0}


def test_tags_round_trip(data: dict[str, Any]) -> None:
    data["tags"] = ["blues", "germanium"]
    assert circuit_to_dict(parse_circuit(data))["tags"] == ["blues", "germanium"]


@pytest.mark.parametrize(
    ("name", "expected"),
    [("TS808 (mine)", "ts808-mine"), ("  Big Muff π  ", "big-muff"), ("!!!", "circuit")],
)
def test_id_from_name(name: str, expected: str) -> None:
    assert id_from_name(name) == expected


def test_schema_v7_pickup_keeps_its_sound(repo: Path) -> None:
    """v8 split the guitar's lead from its coil (D-096); a v7 pickup's one capacitance
    stays the coil's, with no cable and no volume pot, so it simulates as before."""
    c = load_circuit(repo / "tests/fixtures/circuits/old/schema-v7.json")
    assert c.schema_ == SCHEMA_VERSION
    guitar = c.part("IN")
    assert isinstance(guitar, Guitar) and guitar.pickup is not None
    assert (guitar.pickup.c, guitar.pickup.kind) == ("500p", None)
    assert (guitar.cable, guitar.volume) == (0.0, None)


def test_schema_v8_labels_come_upright_and_a_turn_round_trips(repo: Path) -> None:
    """v9 let a supply's symbol be turned (D-117): a v8 file's labels load unturned, and a
    turn is saved (an unturned label saves without one, as before)."""
    c = load_circuit(repo / "tests/fixtures/circuits/old/schema-v8.json")
    assert c.schema_ == SCHEMA_VERSION
    assert [(lb.net, lb.rot) for lb in c.labels] == [("GND", 0), ("V+", 0)]
    data = circuit_to_dict(c)
    assert "rot" not in data["labels"][0]
    data["labels"][1]["rot"] = 180
    assert parse_circuit(data).labels[1].rot == 180
    assert circuit_to_dict(parse_circuit(data))["labels"][1]["rot"] == 180


def test_schema_v6_file_loads_unchanged(repo: Path) -> None:
    """v7 only added the charge-pump part (D-093): a v6 file keeps everything."""
    c = load_circuit(repo / "tests/fixtures/circuits/old/schema-v6.json")
    assert c.schema_ == SCHEMA_VERSION
    assert [p.ref for p in c.parts] == ["R1"] and c.power.rails == {"V+": 9.0}
    assert c.texts[0].text == "Saved before charge pumps."


def test_schema_v9_transistors_use_their_models_gain(repo: Path) -> None:
    """v10 let a transistor carry its measured hFE (D-130): a v9 one has none, and a
    measured one round-trips."""
    c = load_circuit(repo / "tests/fixtures/circuits/old/schema-v9.json")
    assert c.schema_ == SCHEMA_VERSION
    q1 = c.part("Q1")
    assert isinstance(q1, Bjt) and q1.measured is None
    data = circuit_to_dict(c)
    assert "measured" not in data["parts"][0]
    data["parts"][0]["measured"] = {"hfe": 92}
    assert circuit_to_dict(parse_circuit(data))["parts"][0]["measured"] == {"hfe": 92}
    with pytest.raises(ValueError, match="hfe"):
        parse_circuit({**data, "parts": [{**data["parts"][0], "measured": {"hfe": 0}}]})


def test_schema_v10_measured_transistors_leak_as_their_model(repo: Path) -> None:
    """v11 added `measured.leakage` (D-130): a v10 measured part has none (its model's
    own), and a leakage round-trips; more than 10 mA is refused."""
    c = load_circuit(repo / "tests/fixtures/circuits/old/schema-v10.json")
    assert c.schema_ == SCHEMA_VERSION
    q1 = c.part("Q1")
    assert isinstance(q1, Bjt) and q1.measured is not None
    assert (q1.measured.hfe, q1.measured.leakage) == (92, None)
    data = circuit_to_dict(c)
    assert data["parts"][0]["measured"] == {"hfe": 92}
    data["parts"][0]["measured"]["leakage"] = 1.5e-4
    assert circuit_to_dict(parse_circuit(data))["parts"][0]["measured"]["leakage"] == 1.5e-4
    with pytest.raises(ValueError, match="leakage"):
        data["parts"][0]["measured"]["leakage"] = 0.5
        parse_circuit(data)


def test_refs_fit_their_part_type() -> None:
    """D-141: a ref is its type's prefix and a number; a chip IC or U; IN and OUT fixed;
    one guitar input and one amp."""

    def part(ref: str, kind: str, **fields: Any) -> dict[str, Any]:
        return {"ref": ref, "type": kind, **fields}

    good = [
        part("R1", "resistor", value="1k"),
        part("RPD1", "resistor", value="2M2"),  # Aion's names, numbered (D-232)
        part("LEDR1", "resistor", value="4k7"),
        part("LEDR2", "resistor", value="4k7"),
        part("VR2", "pot", value="100k"),
        part("TR1", "trimmer", value="10k"),
        part("SW1", "switch"),
        part("LED3", "led", model="RED"),
        part("Z1", "diode", model="1N4742A"),  # a zener's usual ref (D-221)
        part("U4", "chargepump", model="TC1044S"),
        part("IC1A", "opamp", model="TL072", half="a"),
        part("IC1B", "opamp", model="TL072", half="b"),
        part("IC1C", "powerunit", model="TL072"),  # its power unit (v19, D-179)
        part("IN", "guitar"),
        part("OUT", "amp"),
    ]
    parse_circuit({"schema": SCHEMA_VERSION, "id": "x", "name": "x", "parts": good})
    for bad, says in [
        (part("FUZZ", "pot", value="1k"), "A pot's ref is VR and a number, like VR1. Put its name"),
        (part("RT1", "trimmer", value="10k"), "A trimmer's ref is TR and a number, like TR1."),
        (part("L1", "led", model="RED"), "An LED's ref is LED or D and a number, like LED1."),
        (part("Q1", "diode", model="1N4148"), "A diode's ref is D or Z and a number"),
        (part("R0", "resistor", value="1k"), "A resistor's ref is R, RPD or LEDR and a number"),
        (part("LEDR", "resistor", value="1k"), "A resistor's ref is R, RPD or LEDR and a number"),
        (part("X1", "opamp", model="TL071"), "An op-amp's ref is IC or U and a number, like IC1."),
        (part("AMP", "amp"), "The amp is always OUT."),
    ]:
        with pytest.raises(CircuitError, match=re.escape(says)):
            parse_circuit({"schema": SCHEMA_VERSION, "id": "x", "name": "x", "parts": [bad]})
    two = [part("IN", "guitar"), part("IN", "guitar")]
    with pytest.raises(CircuitError, match=re.escape("A circuit has one guitar input (IN)")):
        parse_circuit({"schema": SCHEMA_VERSION, "id": "x", "name": "x", "parts": two})


def test_v12_refs_are_renamed_to_fit() -> None:
    """D-141: P1 → VR1 (number kept), FUZZ → the next pot number with Fuzz as its label,
    RB → after the highest R, IC1a → IC1A, AMP → OUT; notes, probes and targets follow."""
    v12 = {
        "schema": 12, "id": "x", "name": "x",
        "parts": [
            {"ref": "R7", "type": "resistor", "value": "1k"},
            {"ref": "RB", "type": "resistor", "value": "1k"},
            {"ref": "P1", "type": "pot", "value": "100k", "label": "Gain"},
            {"ref": "FUZZ", "type": "pot", "value": "100k"},
            {"ref": "RT1", "type": "trimmer", "value": "10k",
             "bias_target": {"node": "Q1.C", "volts": 4.5}},
            {"ref": "Q1", "type": "bjt", "model": "2N5089"},
            {"ref": "L2", "type": "led", "model": "RED"},
            {"ref": "S1", "type": "switch"},
            {"ref": "IC1a", "type": "opamp", "model": "TL072", "half": "a"},
            {"ref": "IC1b", "type": "opamp", "model": "TL072", "half": "b"},
            {"ref": "AMP", "type": "amp"},
        ],
        "probes": {"out": "IC1a.out"},
        "notes": {"part:FUZZ": "the fuzz", "part:AMP": "the amp"},
    }  # fmt: skip
    c = parse_circuit(v12)
    assert [p.ref for p in c.parts] == [
        "R7", "R8", "VR1", "VR2", "TR1", "Q1", "LED2", "SW1", "IC1A", "IC1B", "OUT", "IC1C"
    ]  # fmt: skip
    assert [getattr(p, "label", None) for p in c.parts[2:4]] == ["Gain", "Fuzz"]
    trimmer = c.part("TR1")
    assert isinstance(trimmer, Trimmer) and trimmer.bias_target is not None
    assert trimmer.bias_target.node == "Q1.C"
    assert c.probes.out == "IC1A.out"
    assert [(p.ref, p.note) for p in c.parts if p.note] == [("VR2", "the fuzz"), ("OUT", "the amp")]


def test_schema_v15_ring_label_becomes_ground(repo: Path) -> None:
    """v16 grounds the battery's - always (D-164): v15's IN_ring label is a GND label,
    its port gone, and its net is ground."""
    c = load_circuit(repo / "tests/fixtures/circuits/old/schema-v15.json")
    assert c.schema_ == SCHEMA_VERSION
    assert "IN_ring" not in c.ports and "IN_ring" not in connect(c).members
    assert connect(c).net_of("BAT1", "-") == "GND"
    assert circuit_to_dict(c)["labels"][0] == {"net": "GND", "pos": [-100, 80]}


def test_schema_v16_ac128_cards_become_one_measured_ac128(repo: Path) -> None:
    """v17 has one AC128 (D-170): a part on either old card keeps its own measured gain and
    leakage, and takes what the old card read on the tester where it had none."""
    c = load_circuit(repo / "tests/fixtures/circuits/old/schema-v16.json")
    parts = {p["ref"]: p for p in circuit_to_dict(c)["parts"]}
    assert {r: parts[r]["model"] for r in parts} == {
        "Q1": "AC128", "Q2": "AC128", "Q3": "AC128", "Q4": "2N3906"
    }  # fmt: skip
    assert parts["Q1"]["measured"] == {"hfe": 79.4, "leakage": 9.8e-6}
    assert parts["Q2"]["measured"] == {"hfe": 130, "leakage": 1.4e-5}
    assert parts["Q3"]["measured"] == {"hfe": 65, "leakage": 0.0002}
    assert "measured" not in parts["Q4"]


def test_values_are_kept_in_standard_form(data: dict[str, Any]) -> None:
    """The user (2026-11-02): 100u or 100uf showed as typed; the form and the drawing
    show the standard form (D-164). Numbers stay numbers."""
    cap = next(i for i, p in enumerate(data["parts"]) if p["type"] == "capacitor")
    for typed, kept in (("100uf", "100µ"), ("100u", "100µ"), ("0.047u", "47n"), ("22nF", "22n")):
        data["parts"][cap]["value"] = typed
        assert circuit_to_dict(parse_circuit(data))["parts"][cap]["value"] == kept
    data["parts"][2]["value"] = "4.7 kΩ"
    assert circuit_to_dict(parse_circuit(data))["parts"][2]["value"] == "4k7"
    data["parts"][2]["value"] = 4700.0
    assert circuit_to_dict(parse_circuit(data))["parts"][2]["value"] == 4700.0


@pytest.mark.parametrize(
    ("index", "value", "message"),
    [
        (2, "4k7F", "is in farads (F), but this value is in ohms (Ω)"),
        (2, "10f", "outside 1 mΩ to 1 TΩ"),
        (2, "4k7Ω", None),
        (2, "4.7 kohm", None),
    ],
)
def test_a_resistor_value_is_in_ohms_and_in_range(
    data: dict[str, Any], index: int, value: str, message: str | None
) -> None:
    """The user (2026-11-02): a value box took any letter (D-164)."""
    data["parts"][index]["value"] = value
    if message is None:
        parse_circuit(data)
    else:
        assert message in _error(data)


@pytest.mark.parametrize(
    ("value", "message"),
    [
        ("10F", "is 10 F, outside 100 fF to 1 F. Did you mean something like 22n, 100p or 10µ?"),
        ("10f", "is 10 fF, outside 100 fF to 1 F"),
        ("4k7F", "is 4.7 kF, outside 100 fF to 1 F"),
        ("100kΩ", "is in ohms (Ω), but this value is in farads (F)"),
        ("10u", None),
        ("22nF", None),
        ("1p", None),
    ],
)
def test_a_capacitor_value_is_in_farads_and_in_range(
    data: dict[str, Any], value: str, message: str | None
) -> None:
    cap = next(i for i, p in enumerate(data["parts"]) if p["type"] == "capacitor")
    data["parts"][cap]["value"] = value
    if message is None:
        parse_circuit(data)
    else:
        assert message in _error(data)


def test_refs_sort_as_a_parts_list_does() -> None:
    refs = ["C10", "C2", "IC1B", "IC1A", "VR1", "C1", "IN", "R3", "LED1", "SW1B", "SW1A"]
    assert sorted(refs, key=ref_key) == [
        "C1", "C2", "C10", "IC1A", "IC1B", "IN", "LED1", "R3", "SW1A", "SW1B", "VR1",
    ]  # fmt: skip


def test_a_v22_file_loads(repo: Path) -> None:
    """v23 added an enclosure (D-204), v46 took it away (D-439): a v22 file loads as is."""
    c = load_circuit(repo / "tests/fixtures/circuits/old/schema-v22.json")
    assert c.schema_ == SCHEMA_VERSION


def test_a_v26_file_loads_as_v27_unchanged(repo: Path) -> None:
    """v27 only adds the regulator part (D-227)."""
    c = load_circuit(repo / "tests/fixtures/circuits/old/schema-v26.json")
    assert c.schema_ == SCHEMA_VERSION and [p.ref for p in c.parts] == ["U1", "C1", "C2"]


def test_a_v28_file_loads_as_v29_with_nothing_off_by_design(repo: Path) -> None:
    """v29 only adds a transistor's `off_by_design` (D-238)."""
    c = load_circuit(repo / "tests/fixtures/circuits/old/schema-v28.json")
    assert c.schema_ == SCHEMA_VERSION and c.parts[0].off_by_design is False  # type: ignore[union-attr]


def test_a_v29_files_notes_move_to_their_part_net_or_the_general_list(repo: Path) -> None:
    """v30 (9d4): `part:REF` goes on the part (a dual pot's name on gang A), `net:NAME`
    into `net_notes`, and a note naming no part becomes a general note, so none is lost."""
    c = load_circuit(repo / "tests/fixtures/circuits/old/schema-v29.json")
    assert c.schema_ == SCHEMA_VERSION
    assert {p.ref: p.note for p in c.parts} == {"R1": "sets the gain", "VR1A": "the volume",
                                                "VR1B": "", "C1": ""}  # fmt: skip
    assert c.net_notes == {"VREF": "half the supply", "Q1.D": "the drain"}
    assert [(n.title, n.text) for n in c.notes] == [("part:R9", "a part since deleted")]
    saved = circuit_to_dict(c)
    assert "note" not in saved["parts"][3]  # an empty note isn't written


def test_a_general_note_needs_a_title_or_text() -> None:
    from pydantic import ValidationError

    from solum.circuit.schema import Note

    assert Note(title="Build", text="").title == "Build"
    with pytest.raises(ValidationError):
        Note(title="  ", text="")


def test_a_v30_jacks_cable_in_or_out_becomes_what_plug_is_in_it(repo: Path) -> None:
    """v31 (D-355): a cable in was a TS plug, out is none; the DC jack keeps `plugged`."""
    c = load_circuit(repo / "tests/fixtures/circuits/old/schema-v30.json")
    assert c.schema_ == SCHEMA_VERSION
    assert [getattr(p, "plug", None) for p in c.parts] == ["none", "ts", "ts", None]
    assert c.part("DC").plugged is False  # type: ignore[union-attr]
    assert "plugged" not in circuit_to_dict(c)["parts"][0]


def test_a_v31_pickup_has_no_set(repo: Path) -> None:
    """v32 (D-363): an older pickup has no `set` (R, L and C were the three)."""
    c = load_circuit(repo / "tests/fixtures/circuits/old/schema-v31.json")
    assert c.schema_ == SCHEMA_VERSION
    guitar = c.part("IN")
    assert guitar.pickup is not None and guitar.pickup.set is None  # type: ignore[union-attr]
    assert "set" not in circuit_to_dict(c)["parts"][0]["pickup"]


def test_a_v32_guitar_input_has_a_mono_plug_in(repo: Path) -> None:
    """v33 (D-364): an older guitar input has no `plug`, read as a TS plug in (its ring
    on ground, as it was simulated), and isn't written while it stays so."""
    c = load_circuit(repo / "tests/fixtures/circuits/old/schema-v32.json")
    assert c.schema_ == SCHEMA_VERSION
    assert c.part("IN").plug == "ts"  # type: ignore[union-attr]
    assert "plug" not in circuit_to_dict(c)["parts"][0]


def test_a_v33_jack_says_ts_and_trs(repo: Path) -> None:
    """v34 (D-365): `stereo` becomes `trs`, and a plug's `mono` and `stereo` become `ts`
    and `trs`, on jacks and the guitar input; saved in the new names only."""
    c = load_circuit(repo / "tests/fixtures/circuits/old/schema-v33.json")
    assert c.schema_ == SCHEMA_VERSION
    found = [(p.ref, getattr(p, "trs", None), getattr(p, "plug", None)) for p in c.parts]
    assert found == [("IN", True, "ts"), ("J1", True, "trs"), ("J2", False, "ts"),
                     ("OUT", None, None)]  # fmt: skip
    saved = circuit_to_dict(c)["parts"]
    assert saved[0]["trs"] is True and "stereo" not in saved[0] and "plug" not in saved[0]
    assert saved[1]["plug"] == "trs"


@pytest.mark.parametrize("old", [{"stereo": True}, {"plug": "mono"}, {"plug": "stereo"}])
def test_the_old_jack_names_are_refused_in_a_current_file(
    repo: Path, old: dict[str, object]
) -> None:
    """D-365: one spelling only; a current file saying mono or stereo is refused."""
    data = json.loads((repo / "tests/fixtures/circuits/old/schema-v33.json").read_text())
    data["schema"] = SCHEMA_VERSION
    data["parts"] = [{"ref": "J1", "pos": [0, 0], "type": "jack", **old}]
    with pytest.raises(CircuitError):
        parse_circuit(data)


def test_a_pickup_keeps_the_three_typed_as_typed(repo: Path) -> None:
    data = json.loads((repo / "tests/fixtures/circuits/old/schema-v31.json").read_text())
    pickup = {"r": "8k2", "l": "527m", "c": "1n777", "set": {"r": "8k2", "peak": "5k2", "q": "2.1"}}
    data["parts"][0]["pickup"] = pickup
    c = parse_circuit(data)
    saved = circuit_to_dict(c)["parts"][0]["pickup"]
    assert list(saved["set"].items()) == [("r", "8k2"), ("peak", "5k2"), ("q", "2.1")]
    for wrong in (
        {"r": "8k2", "peak": "5k2", "q": "4"},
        {"l": "527m", "c": "1n777", "peak": "5k2"},
        {"r": "8k2", "peak": "5k2"},
        {"r": "8k2", "peak": "50k", "q": "2.1"},
    ):
        data["parts"][0]["pickup"] = {**pickup, "set": wrong}
        with pytest.raises(CircuitError):
            parse_circuit(data)


def test_a_v34_circuit_has_no_stripboard(repo: Path) -> None:
    """v35 (D-368) added `stripboard`; an older circuit has none and saves none."""
    c = load_circuit(repo / "tests/fixtures/circuits/old/schema-v34.json")
    assert c.schema_ == SCHEMA_VERSION
    assert c.production_board is None
    assert "boards" not in circuit_to_dict(c) and "build" not in circuit_to_dict(c)


def test_a_stripboard_round_trips_in_its_plain_form(repo: Path) -> None:
    """The board is saved as `layout_data` writes it and read back as it was."""
    board = yaml.safe_load((repo / "tests/fixtures/stripboard/rangemaster.yaml").read_text())
    layout = layout_data(layout_from_data(board))
    data = json.loads((repo / "tests/fixtures/circuits/old/schema-v34.json").read_text())
    data["schema"] = SCHEMA_VERSION
    data |= one_board(layout)
    saved = circuit_to_dict(parse_circuit(data))
    assert saved["boards"][0]["layout"]["cuts"] == ["G8"]
    assert layout_data(layout_from_data(saved["boards"][0]["layout"])) == layout
    assert parse_circuit(json.loads(json.dumps(saved))) == parse_circuit(data)


@pytest.mark.parametrize(
    "bad",
    [
        {"size": [0, 9]},
        {"size": [12, 9], "cuts": ["G0"]},
        {"size": [12, 9], "parts": {"R1": {"1": "here"}}},
        {"size": [12, 9], "links": [["A1"]]},
        {"size": [12]},
    ],
)
def test_a_malformed_stripboard_is_refused(repo: Path, bad: dict[str, Any]) -> None:
    data = json.loads((repo / "tests/fixtures/circuits/old/schema-v34.json").read_text())
    data["schema"] = SCHEMA_VERSION
    data |= one_board(bad)
    with pytest.raises(CircuitError):
        parse_circuit(data)


def test_a_v35_board_s_pads_become_wires(repo: Path) -> None:
    """v36 (D-375): each end of a v35 pad becomes a wire from that lug to the pad's hole."""
    c = load_circuit(repo / "tests/fixtures/circuits/old/schema-v35.json")
    assert c.schema_ == SCHEMA_VERSION
    board = circuit_to_dict(c)["boards"][0]["layout"]
    assert "pads" not in board
    assert board["wires"] == [
        {"from": "IN.out", "hole": "A1"}, {"from": "OUT.in", "hole": "A3"},
        {"from": "GND", "hole": "A3"},
    ]  # fmt: skip
    board = c.production_board
    assert board is not None and board.layout().pads == [(0, 0), (0, 2), (0, 2)]


def test_a_v36_wire_is_routed_automatically(repo: Path) -> None:
    """v37 (D-380) added a wire's `runs` (its route moved by hand); a v36 wire has none, and
    a wire without any saves none."""
    c = load_circuit(repo / "tests/fixtures/circuits/old/schema-v36.json")
    assert c.schema_ == SCHEMA_VERSION
    assert c.production_board is not None
    assert [w.runs for w in c.production_board.wires] == [[], [], []]
    assert all("runs" not in w for w in circuit_to_dict(c)["boards"][0]["layout"]["wires"])


def test_a_v37_board_keeps_every_part_where_the_parts_list_puts_it(repo: Path) -> None:
    """v38 (D-385) added the board's `where` (a part moved on or off the board by choice);
    a v37 board has none, and a board without any saves none."""
    c = load_circuit(repo / "tests/fixtures/circuits/old/schema-v37.json")
    assert c.schema_ == SCHEMA_VERSION
    assert c.production_board is not None and c.production_board.where == {}
    assert c.production_board.wires[0].runs == [(1, 2.5)]
    assert "where" not in circuit_to_dict(c)["boards"][0]["layout"]


def test_a_v38_transistor_is_on_the_board_itself_not_an_adapter(repo: Path) -> None:
    """v39 (D-392) added a transistor's `adapter`: a surface-mount part soldered to a
    through-hole adapter; a v38 part has none (on the board itself), and saves none."""
    c = load_circuit(repo / "tests/fixtures/circuits/old/schema-v38.json")
    assert c.schema_ == SCHEMA_VERSION
    q1 = c.part("Q1")
    assert isinstance(q1, Jfet) and q1.adapter is False
    assert "adapter" not in next(p for p in circuit_to_dict(c)["parts"] if p["ref"] == "Q1")
    on = c.with_part("Q1", adapter=True)
    assert next(p for p in circuit_to_dict(on)["parts"] if p["ref"] == "Q1")["adapter"] is True


def test_a_v38_trimmer_on_a_kept_board_stays_in_line(repo: Path) -> None:
    """v39 (D-393) added a trimmer's `style`, a triangle unless set: a v38 trimmer placed
    on a kept board (legs A1, A2, A3) is set in line so the board still fits; one not
    placed takes the triangle, and saves no style."""
    c = load_circuit(repo / "tests/fixtures/circuits/old/schema-v38.json")
    tr1, tr2 = c.part("TR1"), c.part("TR2")
    assert isinstance(tr1, Trimmer) and isinstance(tr2, Trimmer)
    assert (tr1.style, tr2.style) == ("inline", "triangle")
    saved = {p["ref"]: p for p in circuit_to_dict(c)["parts"]}
    assert saved["TR1"]["style"] == "inline" and "style" not in saved["TR2"]


def test_a_v40_board_keeps_its_standing_parts(repo: Path) -> None:
    """v41 (D-403) added the board's `stand_up` and v52 took it away (D-478): a v40 board
    keeps its standing parts and saves no `stand_up`; a v52 file with one is refused."""
    c = load_circuit(repo / "tests/fixtures/circuits/old/schema-v40.json")
    assert c.schema_ == SCHEMA_VERSION and c.production_board is not None
    layout = c.production_board.layout()
    assert [p.ref for p in layout.parts if p.standing] == ["R1"]
    assert "stand_up" not in circuit_to_dict(c)["boards"][0]["layout"]
    with pytest.raises(CircuitError):
        kept = {**layout_data(layout), "stand_up": "never"}
        parse_circuit({**circuit_to_dict(c), **one_board(kept)})


def test_a_v41_capacitor_reads_as_radial(repo: Path) -> None:
    """v42 (D-411) added a capacitor's `axial`: a v41 electrolytic has none and reads as
    radial, saving no `axial`; set, it survives saving and loading."""
    c = load_circuit(repo / "tests/fixtures/circuits/old/schema-v41.json")
    c1 = c.part("C1")
    assert c.schema_ == SCHEMA_VERSION and isinstance(c1, Capacitor) and not c1.axial
    assert "axial" not in next(p for p in circuit_to_dict(c)["parts"] if p["ref"] == "C1")
    axial = c.with_part("C1", axial=True)
    saved = next(p for p in circuit_to_dict(axial)["parts"] if p["ref"] == "C1")
    assert saved["axial"] is True
    again = parse_circuit(circuit_to_dict(axial)).part("C1")
    assert isinstance(again, Capacitor) and again.axial


def test_a_v43_file_reads_as_v44_with_its_dc_source_keeping_v1(repo: Path) -> None:
    """v44 (D-427) added the dual triode: a v43 file has none and loads unchanged. A DC
    source keeps its V1: a tube's refs (V1A, V1B, V1C) share V with it but not a ref."""
    c = load_circuit(repo / "tests/fixtures/circuits/old/schema-v43.json")
    assert c.schema_ == SCHEMA_VERSION and [p.ref for p in c.parts] == ["IN", "C1", "V1", "OUT"]


def test_a_v44_file_reads_as_v45_unchanged(repo: Path) -> None:
    """v45 (D-435) added the bipolar electrolytic: a v44 file (a tube stage) has none and
    loads unchanged, its tube whole."""
    c = load_circuit(repo / "tests/fixtures/circuits/old/schema-v44.json")
    assert c.schema_ == SCHEMA_VERSION
    assert {"V1A", "V1B", "V1C"} <= {p.ref for p in c.parts}


def test_a_v45_files_enclosure_is_dropped(repo: Path) -> None:
    """v46 (D-439) took the enclosure away: a v45 file with a custom box loads without it,
    the rest unchanged, and saves without it."""
    c = load_circuit(repo / "tests/fixtures/circuits/old/schema-v45.json")
    assert c.schema_ == SCHEMA_VERSION
    assert {"V1A", "V1B", "V1C"} <= {p.ref for p in c.parts}
    assert "enclosure" not in circuit_to_dict(c)


def test_a_v46_file_reads_as_v47_unchanged(repo: Path) -> None:
    """v47 (D-444) added the boost converter and the high-voltage module: a v46 file has
    neither and loads unchanged."""
    c = load_circuit(repo / "tests/fixtures/circuits/old/schema-v46.json")
    assert c.schema_ == SCHEMA_VERSION
    assert [p.ref for p in c.parts] == ["IN", "C1", "V1", "OUT"]


def test_a_v47_file_reads_as_v48_unchanged(repo: Path) -> None:
    """v48 (D-446) added a resistor's working voltage: a v47 file has none and loads
    unchanged, its resistor on the usual limit; one given keeps it through a save."""
    c = load_circuit(repo / "tests/fixtures/circuits/old/schema-v47.json")
    assert c.schema_ == SCHEMA_VERSION
    r1 = next(p for p in c.parts if p.ref == "R1")
    assert isinstance(r1, Resistor) and r1.rating_v is None
    data = circuit_to_dict(c)
    data["parts"][1]["rating_v"] = 350.0
    assert circuit_to_dict(parse_circuit(data))["parts"][1]["rating_v"] == 350.0


def test_a_v48_file_reads_as_v49_unchanged(repo: Path) -> None:
    """v49 (D-448) added an inductor's current rating and working voltage: a v48 file has
    neither and loads unchanged; given, they keep through a save."""
    c = load_circuit(repo / "tests/fixtures/circuits/old/schema-v48.json")
    assert c.schema_ == SCHEMA_VERSION
    l1 = next(p for p in c.parts if p.ref == "L1")
    assert isinstance(l1, Inductor) and (l1.rating_a, l1.rating_v) == (None, None)
    data = circuit_to_dict(c)
    data["parts"][3] |= {"rating_a": 1.4, "rating_v": 400.0}
    kept = circuit_to_dict(parse_circuit(data))["parts"][3]
    assert (kept["rating_a"], kept["rating_v"]) == (1.4, 400.0)


def test_a_v49_file_reads_as_v50_unchanged(repo: Path) -> None:
    """v50 (D-455) added the 555 timer: a v49 file has none and loads unchanged."""
    c = load_circuit(repo / "tests/fixtures/circuits/old/schema-v49.json")
    assert c.schema_ == SCHEMA_VERSION
    assert [p.ref for p in c.parts] == ["IN", "C1", "R1", "L1", "V1", "OUT"]


def test_a_v50_boost_reads_as_a_v51_mc34063(repo: Path) -> None:
    """v51 (D-467) named the boost chip after its pinout family: a v50 `boost` part loads as
    an `mc34063` with its model; other parts are untouched."""
    c = load_circuit(repo / "tests/fixtures/circuits/old/schema-v50.json")
    assert c.schema_ == SCHEMA_VERSION
    ic1, ic2 = c.part("IC1"), c.part("IC2")
    assert isinstance(ic1, Mc34063) and ic1.model == "MC34063A"
    assert isinstance(ic2, Timer) and ic2.model == "NE555"
    assert circuit_to_dict(c)["parts"][0]["type"] == "mc34063"


def test_a_v51_board_becomes_board_a_the_one_to_build(repo: Path) -> None:
    """v52 (D-477): the one `stripboard` becomes board A, the production board, and saves as
    `boards` and `build`; the layout is unchanged but for its `stand_up`, which goes (D-478:
    asked every run). (v53, D-510: the jacks' sleeve wires come from the one ground.)"""
    path = repo / "tests/fixtures/circuits/old/schema-v51.json"
    old = json.loads(path.read_text())["stripboard"]
    assert old.pop("stand_up") == "prefer"
    sleeves = {"IN.S": "GND", "OUT.S": "GND"}
    old["wires"] = [{k: sleeves.get(v, v) if k in ("from", "lug") else v for k, v in w.items()}
                    for w in old["wires"]]  # fmt: skip
    old["wires"] = [w for w in old["wires"] if w.get("lug") != w["from"]]
    c = load_circuit(path)
    assert c.schema_ == SCHEMA_VERSION
    assert [b.name for b in c.boards] == ["A"] and c.build == "A"
    assert c.production_board is not None and c.board("A") is c.production_board
    saved = circuit_to_dict(c)
    assert "stripboard" not in saved and saved["build"] == "A"
    assert layout_data(layout_from_data(saved["boards"][0]["layout"])) == old


def test_a_v51_circuit_with_no_board_has_none(repo: Path) -> None:
    data = json.loads((repo / "tests/fixtures/circuits/old/schema-v51.json").read_text())
    bare = {k: v for k, v in data.items() if k != "stripboard"}
    for none in (bare, {**data, "stripboard": None}):
        c = parse_circuit(none)
        assert c.boards == [] and c.build is None and c.production_board is None
        assert "boards" not in circuit_to_dict(c)


def _v52(labels: list[dict[str, Any]], off: dict[str, list[int]] | None = None) -> dict[str, Any]:
    """A v52 file: IN (its pin at (20, 0)) and R1 (pins (80, 100), (120, 100)), with a board
    whose wires run from V+ and GND and whose `off` is given."""
    wires = [{"from": "V+", "hole": "A1"}, {"from": "GND", "hole": "A2"}]
    layout = {"size": [6, 4], "wires": wires, "off": off or {}}
    return {"schema": 52, "id": "old", "name": "Old", "power": {"rails": {"V+": 9.0}},
            "parts": [{"ref": "IN", "type": "guitar", "pos": [0, 0]},
                      {"ref": "R1", "type": "resistor", "pos": [100, 100], "value": "10k"}],
            "labels": labels, "boards": [{"name": "A", "layout": layout}],
            "build": "A"}  # fmt: skip


def test_a_v52_guitar_whose_name_a_label_uses_elsewhere_gets_a_free_one() -> None:
    """v53 (D-511): IN names its net `in`; a v52 label `in` on another net would join it, so
    IN takes a free name instead and nothing joins that didn't."""
    c = parse_circuit(_v52([{"net": "in", "pos": [80, 100]}, {"net": "in2", "pos": [120, 100]}]))
    (guitar,) = [p for p in c.parts if p.ref == "IN"]
    assert getattr(guitar, "net", None) == "in3"
    nets = connect(c)
    assert nets.net_of("IN", "out") == "in3" and nets.net_of("R1", "1") == "in"


def test_a_v52_guitar_with_its_label_on_its_own_net_is_left_as_it_was() -> None:
    c = parse_circuit(_v52([{"net": "in", "pos": [20, 0]}]))
    assert getattr(c.parts[0], "net", "x") is None
    assert connect(c).net_of("IN", "out") == "in"


def test_a_v52_power_box_s_place_goes_to_its_first_wired_supply() -> None:
    """v53 (D-510): the Power box became a symbol per supply; V+ was its first lug."""
    c = parse_circuit(_v52([], off={"power": [-7, 5], "IN": [9, 0]}))
    assert c.production_board is not None
    assert dict(c.production_board.layout().spots) == {"V+": (-7, 5), "IN": (9, 0)}


def _boards(repo: Path, names: list[str], build: str | None) -> dict[str, Any]:
    data = json.loads((repo / "tests/fixtures/circuits/old/schema-v34.json").read_text())
    boards = [{"name": n, "layout": {"size": [i + 2, 3]}} for i, n in enumerate(names)]
    return {**data, "schema": SCHEMA_VERSION, "boards": boards, "build": build}


def test_the_board_by_name_or_the_production_board(repo: Path) -> None:
    """`board(name)` is the board showing; no name, or one it hasn't, the production board."""
    c = parse_circuit(_boards(repo, ["A", "compact", "C"], "compact"))
    by_size = {b.name: b.layout.size for b in c.boards}
    assert by_size == {"A": (2, 3), "compact": (3, 3), "C": (4, 3)}
    assert c.production_board is not None and c.production_board.size == (3, 3)
    assert c.board("C") is not None and c.board("C").size == (4, 3)  # type: ignore[union-attr]
    assert c.board(None) is c.board("gone") is c.production_board
    again = parse_circuit(json.loads(json.dumps(circuit_to_dict(c))))
    assert again == c


def test_a_board_not_started_is_an_empty_tab(repo: Path) -> None:
    """D-478: a board's layout may be null (an empty tab, *Clear board* on one of several):
    asked for by name it's None, with no fall back to the one to build; it saves as null."""
    data = _boards(repo, ["A", "B"], "A")
    data["boards"][1]["layout"] = None
    c = parse_circuit(data)
    assert c.board("B") is None and c.board("A") is not None and c.production_board is not None
    assert circuit_to_dict(c)["boards"][1] == {"name": "B", "layout": None}
    empty_build = parse_circuit({**data, "build": "B"})
    assert empty_build.production_board is None


@pytest.mark.parametrize(
    ("names", "build", "says"),
    [
        (["A", "B", "C", "D"], "A", "at most 3"),
        (["A", "A"], "A", "a name of its own"),
        (["A", "B"], "C", "the one to build"),
        (["A"], None, "the one to build"),
        ([], "A", "no board to build"),
        ([""], "", "at least 1 character"),
    ],
)
def test_boards_are_named_apart_one_to_build(
    repo: Path, names: list[str], build: str | None, says: str
) -> None:
    with pytest.raises(CircuitError, match=says):
        parse_circuit(_boards(repo, names, build))


def test_a_v53_circuits_type_words_move_out_of_its_tags(repo: Path) -> None:
    """v54 (D-530): the first two tags that are types become the type, in their order; a
    third stays a tag, as does every other word."""
    c = load_circuit(repo / "tests/fixtures/circuits/old/schema-v53.json")
    assert c.schema_ == SCHEMA_VERSION
    assert (c.type, c.tags) == (["fuzz", "octave"], ["germanium", "wah", "blues"])
    assert circuit_to_dict(c)["type"] == ["fuzz", "octave"]


@pytest.mark.parametrize(
    ("tags", "kind", "left"),
    [
        (["Wah", "filter"], ["filter"], []),  # one type said twice goes once
        (["tube", "overdrive", "boost"], ["overdrive", "boost"], ["tube"]),
        (["other", "blues"], None, ["other", "blues"]),
        ([], None, []),
    ],
)
def test_v53_tags_to_types(tags: list[str], kind: list[str] | None, left: list[str]) -> None:
    old = {"schema": 53, "id": "x", "name": "X", "parts": [], "tags": tags}
    data = circuit_to_dict(parse_circuit(old))
    assert (data.get("type"), data.get("tags", [])) == (kind, left)
    # a block keeps its tags: they set its section
    block = circuit_to_dict(parse_circuit({**old, "template": True}))
    assert (block.get("type"), block.get("tags", [])) == (None, tags)


def test_a_type_is_one_or_two_of_the_known_ones() -> None:
    base = {"schema": SCHEMA_VERSION, "id": "x", "name": "X", "parts": []}
    assert parse_circuit({**base, "type": ["fuzz", "octave"]}).type == ["fuzz", "octave"]
    for wrong in (["fuzz", "fuzz"], ["fuzz", "octave", "boost"], ["germanium"]):
        with pytest.raises(CircuitError):
            parse_circuit({**base, "type": wrong})
