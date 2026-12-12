"""Tools → Add a model (9c, solum/model_import.py): finding a file's cards, cleaning and
renaming the chosen one, its quick check (a stand-in measure here; real ngspice in
tests/sim/test_model_import.py), and saving it where the app loads user models."""

import math
from pathlib import Path

import pytest

from solum.calculators import miller_parts
from solum.circuit.build import CircuitBuilder
from solum.circuit.schema import Bjt, MeasuredBjt, Mosfet
from solum.guides import footprint_table
from solum.model_import import (
    IMPORT_KINDS,
    NOT_YET,
    NUMBERED_PINS,
    TRIODE_CAVEAT,
    TubeSpec,
    added_readings,
    added_socket,
    cards_in,
    delete_model,
    make_model,
    package_in,
    save_model,
    suggested_id,
    with_datasheet,
)
from solum.models import Model, ModelError, ModelLibrary, load_model, load_models
from solum.netlist import Ac, NetlistError, Op, generate_netlist, heater_ohms
from solum.stripboard.footprints import one_board_part
from solum.stripboard.offboard import tube_pin_word
from solum.wiring import heater_step

LIBRARY = load_models([Path(__file__).parents[2] / "library" / "models"])
TABLE = footprint_table(Path(__file__).parents[2] / "library")

# LTspice's style: mfg and vceo are LTspice-only, ngspice rejects them (D-029)
FILE = """* a maker's library
.model Q2N3904X NPN(IS=1E-14 VAF=100 BF=300 IKF=0.4 XTB=1.5 BR=4 CJC=4E-12 mfg=Acme vceo=40)
.model D1N4148X D(IS=2.52n RS=.568 N=1.752 CJO=4p M=.4 tt=20n Iave=200m Vpk=75)
.subckt HELPER 1 2
R1 1 2 1k
.ends
* OPAX op-amp. Connections: out, in-, in+, V-, V+, offset null
.subckt OPAX 1 2 3 4 5 6 params: gain=1
.model QINNER NPN(IS=1E-16 mfg=Acme)
X1 1 2 HELPER
.ends OPAX
.param shared=2
.tran 1u 1m
.end
"""


def fake_measure(model: Model, models: ModelLibrary, quantity: str, c: dict[str, float]) -> float:
    assert model.id in models  # checked inside a library that holds it
    if quantity == "buffer_out":
        return c["vin"] - 1e-4
    return {"vf": 0.62, "tester_hfe": 250.0, "iceo": 0.0, "hfe": 280.0, "vbe": 0.66,
            "aol_db": 100.0, "gbw": 3e6, "swing_pos": 1.5, "swing_neg": 1.4,
            "id_off": 1e-9, "ig_off": 0.0, "vgs_th": 2.2, "rds_on": 1.3,
            # a triode's, anywhere: a 12AX7's readings at 250 V, -2 V
            "ia": 1.2e-3, "gm": 1.6e-3, "ra": 62e3, "mu": 99.2}[quantity]  # fmt: skip


def test_a_files_cards_are_its_discrete_cards_and_op_amp_subcircuits() -> None:
    found = cards_in(FILE)
    assert [(f.name, f.spice_type, f.part_types) for f in found] == [
        ("Q2N3904X", "NPN", ("bjt",)), ("D1N4148X", "D", ("diode", "led")),
        ("OPAX", "SUBCKT", ("opamp", "mosfet", "triode", "ota")),  # no M element: an op-amp first
    ]  # fmt: skip
    opax = found[2]  # HELPER has two nodes: no part; the parameters aren't nodes
    assert opax.nodes == ("1", "2", "3", "4", "5", "6")
    assert opax.guesses is not None  # the usual order, then none
    assert opax.guesses["opamp"] == ("+", "-", "V+", "V-", "out", "")
    assert opax.comment == "* OPAX op-amp. Connections: out, in-, in+, V-, V+, offset null"
    with pytest.raises(ModelError, match=r"looks for .* a CMOS inverter \.subckt\. It holds X, a "
                       r"\.subckt with 2 nodes\."):  # fmt: skip
        cards_in(".subckt X 1 2\n.ends\n")


# Koren's 6550 (his `P G1 C G2` on the `.subckt` line's comment), Ayumi's 6L6 (a screen
# among its nodes): pentodes, which Add a model doesn't take (D-485)
KOREN_PENTODE = """* KT88-like beam power tube
.SUBCKT 6550 1 2 3 4 ; P G1 C G2 (PENTODE)
E1 7 0 VALUE={V(4,3)}
R1 7 0 1G
G1 1 3 VALUE={0}
.ENDS
"""
AYUMI_PENTODE = ".SUBCKT 6L6GC A G2 G1 K\nR1 A K 1G\n.ENDS\n"


@pytest.mark.parametrize(
    "text", [KOREN_PENTODE, AYUMI_PENTODE, KOREN_PENTODE.replace("(PENTODE)", "")]
)  # its number
def test_a_pentode_is_refused_saying_why(text: str) -> None:
    with pytest.raises(ModelError, match=r"a pentode's 4-node \.subckt \(Add a model takes "
                       r"triodes only\)\. Not imported yet: pentodes"):  # fmt: skip
        cards_in(text)


def test_a_pentode_beside_a_triode_leaves_the_triode_to_add() -> None:
    triode = ".SUBCKT 12AX7 1 2 3 ; P G C\nR1 1 3 1G\nR2 2 3 1G\n.ENDS\n"
    assert [f.name for f in cards_in(KOREN_PENTODE + triode)] == ["12AX7"]


def test_a_refusal_names_what_the_file_holds_that_isnt_a_part() -> None:
    inner = ".subckt AMP 1 2\nQ1 1 2 0 QX\n.model QX NPN(BF=100)\n.ends\n"
    with pytest.raises(ModelError) as caught:
        cards_in(inner + ".model S1 SW(RON=1)\n")
    said = str(caught.value)
    assert said.startswith("Nothing in that file can be added. Add a model looks for a "
                           "diode, LED, transistor or JFET .model card, or a transistor "
                           ".subckt; ")  # fmt: skip
    assert ("It holds a .model NPN card (QX) inside a .subckt only; AMP, a .subckt with 2 "
            "nodes and a .model SW card (S1).") in said  # fmt: skip
    with pytest.raises(ModelError, match=r"It holds no \.model or \.subckt at all"):
        cards_in("* nothing but a comment\n")


def test_a_model_line_it_cant_read_is_named_not_a_crash() -> None:
    """Found in the KiCad-Spice-Library (AD7.LIB, POWMOS2.LIB): a `.model` line with no
    type it can read is passed over and named, never a raw ValueError."""
    bad = ".MODEL RMOD 3 TC1=1.04E-6\n.MODEL DGDD ( CJO=1.7e-9 )\n"
    assert [f.name for f in cards_in(bad + ".model D1 D(IS=1e-14)\n")] == ["D1"]
    with pytest.raises(ModelError, match=r"a \.model line it can't read \(RMOD\)"):
        cards_in(bad)
    inner = ".subckt X 1 2 3\n.model Q (NPN BF=20)\nR1 1 2 1k\n.ends\n"
    assert [f.name for f in cards_in(inner)] == ["X"]


def test_an_elantec_op_amp_isnt_taken_for_a_pentode() -> None:
    """EL84 is a pentode's number; EL2044 an op-amp's (four digits)."""
    found = cards_in(".SUBCKT EL2044 1 2 3 4 5\nR1 1 2 1G\n.ENDS\n")
    assert found[0].part_types[0] == "opamp"


# OPAX's own order, as its comment says
OPAX_PINS = ["out", "-", "+", "V-", "V+", ""]


def test_an_op_amp_is_wrapped_in_the_usual_pin_order() -> None:
    added = make_model(FILE, "opax", "opamp", "OPAX-mine", "acme.lib", LIBRARY, fake_measure,
                       OPAX_PINS, channels=2)  # fmt: skip
    m = added.model
    assert m.info.kind == "subckt" and m.info.spice_name == "OPAX-mine"
    assert m.info.pins == ["+", "-", "V+", "V-", "out"] and m.halves == 2
    lines = m.card.splitlines()
    wrapper = lines.index(".subckt OPAX-mine inp inm vpos vneg out")
    assert lines[wrapper + 1 : wrapper + 3] == [
        "X1 out inm inp vneg vpos nc1 OPAX_mine_366b72__OPAX",
        "R_nc1 nc1 0 1e12",
    ]
    assert "* pins as the user set them (node pin): 1 out, 2 -, 3 +, 4 V-, 5 V+, 6 none" in lines
    assert lines[-1] == ".ends OPAX-mine"
    # the file's definitions go inside, cleaned; its commands stay out
    assert ".subckt OPAX_mine_366b72__HELPER 1 2" in lines and ".param shared=2" in lines
    assert ".model QINNER NPN(is=1E-16)" in lines and m.info.manufacturer == "Acme"
    assert lines[0].startswith("* OPAX from acme.lib, added by the user")
    assert not any(ln.startswith((".tran", ".end ")) or ln == ".end" for ln in lines)
    assert [(c["quantity"], c["at"]) for c in added.checks] == [
        ("buffer_out", "±4.5 V, in 500 mV"), ("buffer_out", "±4.5 V, in -500 mV"),
        ("swing_pos", "±4.5 V, into 10 kΩ"), ("swing_neg", "±4.5 V, into 10 kΩ"),
        ("aol_db", "±4.5 V"), ("gbw", "±4.5 V"),
    ]  # fmt: skip
    assert m.chip_spec() == {"type": "opamp", "halves": 2, "simulated": m.info.pins,
                             "package": None}  # fmt: skip


def test_an_op_amps_pins_go_on_one_node_each() -> None:
    for pins in (["+", "-", "V+", "V-", "out"], ["+", "+", "V+", "V-", "out", ""],
                 ["+", "-", "V+", "V-", "", ""]):  # fmt: skip
        with pytest.raises(ModelError, match="once each"):
            make_model(FILE, "OPAX", "opamp", "O", "acme.lib", LIBRARY, fake_measure, pins)
    with pytest.raises(ModelError, match="one, two or four"):
        make_model(FILE, "OPAX", "opamp", "O", "acme.lib", LIBRARY, fake_measure, OPAX_PINS, 3)


def test_an_op_amp_that_doesnt_follow_as_a_buffer_has_its_pins_wrong() -> None:
    def railed(model: Model, models: ModelLibrary, quantity: str, c: dict[str, float]) -> float:
        return 3.9  # stuck at a rail: the output or a supply on the wrong node

    with pytest.raises(ModelError, match=r"doesn't follow its input .* pin order is probably"):
        make_model(FILE, "OPAX", "opamp", "O", "acme.lib", LIBRARY, railed)

    def swapped(model: Model, models: ModelLibrary, quantity: str, c: dict[str, float]) -> float:
        # + and - swapped: the buffer still balances at DC, but open loop the output goes
        # to the far rail, 1.5 V short of it: 7.5 V from the near one on ±4.5 V
        return fake_measure(model, models, quantity, c) if quantity == "buffer_out" else 7.5

    with pytest.raises(ModelError, match=r"With \+ above −, OPAX's output goes the other way"):
        make_model(FILE, "OPAX", "opamp", "O", "acme.lib", LIBRARY, swapped)


def test_an_added_card_is_cleaned_renamed_and_checked() -> None:
    added = make_model(FILE, "q2n3904x", "bjt", "2N3904-mine", "acme.lib", LIBRARY, fake_measure)
    m = added.model
    assert m.id == "2N3904-mine" and m.info.spice_name == "2N3904-mine"
    assert m.statement is not None and m.statement.name == "2N3904-mine"
    assert "mfg" not in m.statement.params and m.info.manufacturer == "Acme"
    assert m.info.ratings == {"vceo": 40.0}
    assert "moved mfg=Acme out of the card into metadata" in added.fixes
    assert [c["quantity"] for c in added.checks] == ["tester_hfe", "iceo", "hfe", "vbe"]
    assert all(c["plausible"] for c in added.checks)
    assert [(c["name"], c["text"], c["at"]) for c in added.checks] == [
        ("Gain on the tester", "250", "on the 9 V tester"),
        ("Leakage (ICEO)", "0 A", "on the 9 V tester"),
        ("hFE", "280", "IC 1 mA, VCE 5 V"), ("VBE(on)", "660 mV", "IC 1 mA, VCE 5 V"),
    ]  # fmt: skip
    assert m.bjt_spec() == {"hfe": 250.0, "leakage": 0.0, "germanium": False}
    assert m.catalogue_entry()["origin"] == "user"
    assert m.info.source.card == "Q2N3904X"  # as the file spells it: the parts list matches it
    assert "2N3904-mine" not in LIBRARY  # the check never touches the app's library


def test_an_added_models_datasheet_link() -> None:
    """Optional (D-489): a web address goes on its record for the parts list and its
    Characteristics; anything else is refused in words, so nothing but a page opens."""
    m = make_model(FILE, "q2n3904x", "bjt", "2N3904-mine", "acme.lib", LIBRARY, fake_measure).model
    assert with_datasheet(m, "") is m and with_datasheet(m, "  ").info.datasheet == ""
    linked = with_datasheet(m, " https://example.com/2n3904.pdf ")
    assert linked.info.datasheet == "https://example.com/2n3904.pdf"
    assert linked.catalogue_entry()["datasheet"] == "https://example.com/2n3904.pdf"
    for bad in ("javascript:alert(1)", "example.com/x.pdf", "https://a b", "ftp://x/y.pdf",
                "https://" + "x" * 2000):  # fmt: skip
        with pytest.raises(ModelError, match="must be a web address starting with https://"):
            with_datasheet(m, bad)


def test_an_added_card_must_fit_its_part_and_a_free_name() -> None:
    cases = [
        ("Q2N3904X", "diode", "x", "it can't be a diode"),
        ("NOPE", "bjt", "x", "no card called NOPE"),
        ("Q2N3904X", "bjt", "2N3904", "already a model called 2N3904"),
        ("Q2N3904X", "bjt", "2n3904", "already a model called 2N3904"),  # ngspice: one name
        ("Q2N3904X", "bjt", "two words", "letters, digits"),
    ]
    for name, part, mid, message in cases:
        with pytest.raises(ModelError, match=message):
            make_model(FILE, name, part, mid, "acme.lib", LIBRARY, fake_measure)  # type: ignore[arg-type]


def test_a_value_out_of_range_is_flagged_not_refused() -> None:
    def low(model: Model, models: ModelLibrary, quantity: str, c: dict[str, float]) -> float:
        return 0.01  # a diode at 10 mV: something's wrong with the card

    added = make_model(FILE, "D1N4148X", "diode", "1N4148-acme", "acme.lib", LIBRARY, low)
    assert [c["plausible"] for c in added.checks] == [False, False]


def test_a_saved_model_loads_back_and_joins_the_library(tmp_path: Path) -> None:
    added = make_model(FILE, "D1N4148X", "led", "LED-acme", "acme.lib", LIBRARY, fake_measure)
    path = save_model(added.model, tmp_path)
    assert path == tmp_path / "models" / "led" / "LED-acme.json"
    back = load_model(path)
    assert back.info == added.model.info and back.card == added.model.card
    lib = load_models([tmp_path / "models"])
    shared = lib.with_fitter(lib.bjt_fit)
    before = lib.fingerprint
    lib.add(Model(info=back.info.model_copy(update={"id": "X"}), card=back.card))
    assert "X" in shared and shared.fingerprint != before  # one library, one fingerprint
    # deleted (D-506): its two files gone, out of both libraries, the fingerprint moved on
    added_fp = shared.fingerprint
    delete_model(back, tmp_path)
    lib.remove("LED-acme")
    assert not list((tmp_path / "models" / "led").iterdir())
    assert "LED-acme" not in shared and shared.fingerprint != added_fp
    with pytest.raises(ModelError, match="comes with the app"):
        delete_model(LIBRARY.get("1N4148"), tmp_path)


def test_stand_ins_are_models_that_fit_the_part_unchanged() -> None:
    """D-506: the same type and polarity, as many halves, a zener only for a zener."""
    assert {"2N5088", "BC549C", "AC127"} <= set(LIBRARY.stand_ins("2N3904"))
    assert not {"2N3904", "2N3906", "AC128", "2N5087"} & set(LIBRARY.stand_ins("2N3904"))
    duals = LIBRARY.stand_ins("TL072")
    assert "JRC4580" in duals and "LM308" not in duals  # a single
    assert "1N4742A" not in LIBRARY.stand_ins("1N4148")
    assert set(LIBRARY.stand_ins("1N4742A")) <= {i for i in LIBRARY.ids("diode")
                                                 if LIBRARY.get(i).zener}  # fmt: skip


def test_a_cards_name_starts_as_its_own_or_mine_when_taken() -> None:
    """9c: Add a model's name starts as the card's own, or `<card>-mine` when a model has
    it (in any case: 2n3904 would read as the stock 2N3904); a stock model is never replaced."""
    lib = ModelLibrary({k: LIBRARY.get(k) for k in ("2N3904", "1N4148")})
    assert suggested_id("Q2N3904X", lib) == "Q2N3904X"
    assert suggested_id("2n3904", lib) == "2n3904-mine"
    lib.add(Model(info=LIBRARY.get("1N4148").info.model_copy(update={"id": "1N4148-mine"}),
                  card=""))  # fmt: skip
    assert suggested_id("1N4148", lib) == "1N4148-mine-2"
    assert suggested_id("A" * 40, lib) == "A" * 40
    long = "B" * 40
    lib.add(Model(info=LIBRARY.get("1N4148").info.model_copy(update={"id": long}), card=""))
    assert suggested_id(long, lib) == "B" * 35 + "-mine"  # still a valid name (40 at most)


def test_a_community_cards_name_ends_kicad_and_is_a_valid_name() -> None:
    """D-498: a card from the community collection starts as `<card>-kicad`, had or not;
    `-mine` only when that's taken too; a name a model can't have is made one."""
    lib = ModelLibrary({k: LIBRARY.get(k) for k in ("2N3904",)})
    assert suggested_id("2N3904", lib, "-kicad") == "2N3904-kicad"
    assert suggested_id("BC109C", lib, "-kicad") == "BC109C-kicad"
    lib.add(Model(info=LIBRARY.get("2N3904").info.model_copy(update={"id": "2n3904-KICAD"}),
                  card=""))  # fmt: skip
    assert suggested_id("2N3904", lib, "-kicad") == "2N3904-kicad-mine"
    assert suggested_id("TL072/301/TI", lib, "-kicad") == "TL072-301-TI-kicad"
    assert suggested_id("C" * 40, lib, "-kicad") == "C" * 34 + "-kicad"


def test_a_cards_likely_kind_is_what_its_own_lines_say() -> None:
    """D-498: the community search's kind: a .model card's type; a .subckt's tube name, M
    element or five to seven nodes; else None (only its node count speaks for it)."""
    text = (".model Q1 NPN(BF=100)\n.model D1 D(IS=1n)\n.model J1 NJF(VTO=-1)\n"
            ".subckt OPA 1 2 3 4 5\nE1 5 0 1 2 1e5\n.ends\n"
            ".subckt BIG 1 2 3 4 5 6 7 8\nR1 1 2 1G\n.ends\n"
            ".subckt FET d g s\nM1 d g s s NM\n.model NM NMOS(VTO=2)\n.ends\n"
            ".subckt 12AX7 p g k\nB1 p k I=0\n.ends\n"
            ".subckt REG in out gnd\nR1 in out 1\n.ends\n")  # fmt: skip
    assert {f.name: f.likely for f in cards_in(text)} == {
        "Q1": "bjt", "D1": "diode", "J1": "jfet", "OPA": "opamp", "BIG": None, "FET": "mosfet",
        "12AX7": "triode", "REG": None}  # fmt: skip


def test_a_subcircuit_of_bipolar_transistors_is_never_a_mosfet() -> None:
    """D-500: a BJT wrapped in a .subckt (the community collection's Q2SC2740) switches much
    as a MOSFET does, so a MOSFET's checks passed it; it isn't offered as one, and asking
    says why: it's a transistor (D-501). A MOSFET subcircuit with a bipolar part beside its
    M element still is one."""
    text = (".subckt Q2SC2740 c b e\nQ1 c b e QX\n.model QX NPN(BF=100)\n.ends\n"
            ".subckt IGBTISH d g s\nM1 d g s s NM\nQ1 s d g QX\n.model NM NMOS(VTO=2)\n"
            ".model QX PNP(BF=10)\n.ends\n")  # fmt: skip
    found = {f.name: f for f in cards_in(text)}
    assert found["Q2SC2740"].part_types == ("bjt",) and found["Q2SC2740"].likely == "bjt"
    assert "mosfet" in found["IGBTISH"].part_types and not found["IGBTISH"].bipolar
    with pytest.raises(ModelError, match="built from bipolar transistors, not a MOSFET"):
        make_model(text, "Q2SC2740", "mosfet", "Q2SC2740-kicad", "POWBJT.LIB", LIBRARY,
                   fake_measure)  # fmt: skip


def test_an_added_subcircuit_keeps_only_the_definitions_it_uses() -> None:
    """D-498: a community library file holds thousands of cards; an added .subckt carries
    only what it reaches (its own subcircuits and models, theirs in turn), with every
    .param and .func."""
    text = (".param GAIN=2\n.model UNUSED NPN(BF=1)\n.model DX D(IS=1n)\n"
            ".subckt OTHER a b\nR1 a b 1\n.ends\n"
            ".subckt HELP a b\nD1 a b DX\n.ends\n"
            ".subckt OPA 1 2 3 4 5\nX1 1 2 HELP\nE1 5 0 1 2 {GAIN}\n.ends\n"
            ".subckt LOOP a b\nX1 a b LOOP\n.ends\n")  # fmt: skip
    card = make_model(text, "OPA", "opamp", "Mine", "big.lib", LIBRARY, fake_measure).model.card
    low = card.lower()
    assert "dx d(" in low and "__help" in low and ".param gain=2" in low
    assert "unused" not in low and "other" not in low and "loop" not in low


def test_a_user_model_is_yours() -> None:
    added = make_model(FILE, "D1N4148X", "diode", "1N4148-acme", "acme.lib", LIBRARY, fake_measure)
    assert added.model.yours and not LIBRARY.get("1N4148").yours


# D-441: MOSFETs from a .model card of any MOSFET type, or a maker's .subckt
MOSFETS = (Path(__file__).parents[1] / "fixtures" / "models" / "mosfets_own.lib").read_text()


def test_a_files_mosfets_are_its_nmos_pmos_cards_and_subcircuits() -> None:
    found = {f.name: f for f in cards_in(MOSFETS)}
    assert [(f.name, f.spice_type, f.part_types) for f in found.values()] == [
        ("NFET1", "NMOS", ("mosfet",)), ("PFET1", "PMOS", ("mosfet",)),
        ("ACME7000", "SUBCKT", ("mosfet",)),  # three nodes, an M inside: a MOSFET, no tube
        ("ACME250", "SUBCKT", ("mosfet", "opamp")),  # five, with an M element
    ]  # fmt: skip
    acme = found["ACME7000"]  # numbered nodes: the comment names them, drain gate source
    assert acme.guesses == {"mosfet": ("D", "G", "S")}
    assert acme.polarity == "n"
    thermal = found["ACME250"]  # named nodes; its inner card is a PMOS
    assert thermal.guesses is not None and thermal.polarity == "p"
    assert thermal.guesses["mosfet"] == ("D", "G", "S", "", "")


def test_a_mosfets_guess_reads_its_nodes_then_its_comment() -> None:
    def guess(head: str, comment: str = "") -> tuple[str, ...] | None:
        found = cards_in(f"{comment}\n{head}\nM1 1 2 3 3 MM\n.model MM NMOS\n.ends\n")
        return (found[0].guesses or {})["mosfet"]

    assert guess(".subckt F gate source drain") == ("G", "S", "D")
    assert guess(".subckt F 1 2 3", "* pins: Gate, Drain, Source") == ("G", "D", "S")
    assert guess(".subckt F 1 2 3 4") == ("D", "G", "S", "")  # no word for it: D, G, S


def test_a_mosfet_subcircuit_is_wrapped_in_drain_gate_source() -> None:
    added = make_model(MOSFETS, "ACME250", "mosfet", "ACME250-mine", "acme.lib", LIBRARY,
                       fake_measure, ["S", "G", "D", "", ""])  # fmt: skip
    m = added.model
    assert m.info.kind == "subckt" and m.info.pins == ["D", "G", "S"]
    assert m.polarity == "p" and m.info.polarity == "p"  # as its inner card says
    lines = m.card.splitlines()
    wrapper = lines.index(".subckt ACME250-mine d g s")
    assert lines[wrapper + 1 : wrapper + 4] == [
        "X1 s g d nc1 nc2 ACME250_mine_fefe3c__ACME250", "R_nc1 nc1 0 1e12", "R_nc2 nc2 0 1e12",
    ]  # fmt: skip
    assert [(c["quantity"], c["at"]) for c in added.checks] == [
        ("id_off", "VGS 10 V, VDS -10 V"), ("ig_off", "VGS 10 V, VDS -10 V"),
        ("vgs_th", "ID 1 mA"), ("rds_on", "VGS -10 V, VDS -100 mV"),
    ]  # P-channel: the gate and drain voltages turned round  # fmt: skip
    assert m.threshold == 2.2  # no card to read VTO from: the threshold measured when added
    said = make_model(MOSFETS, "ACME250", "mosfet", "A", "acme.lib", LIBRARY, fake_measure,
                      ["D", "G", "S", "", ""], polarity="n")  # fmt: skip
    assert said.model.polarity == "n"  # the user's say wins
    with pytest.raises(ModelError, match="Put each of D, G and S on one of ACME250's nodes"):
        make_model(MOSFETS, "ACME250", "mosfet", "A", "acme.lib", LIBRARY, fake_measure,
                   ["D", "G", "", "", ""])  # fmt: skip


def test_a_mosfet_that_conducts_held_off_has_its_pins_wrong() -> None:
    def leaky(model: Model, models: ModelLibrary, quantity: str, c: dict[str, float]) -> float:
        return 0.4 if quantity == "id_off" else fake_measure(model, models, quantity, c)

    with pytest.raises(ModelError, match=r"Held off, ACME7000 passes 400 mA at its drain: the "
                       r"pin order is probably wrong.* Or it's a P-channel part"):  # fmt: skip
        make_model(MOSFETS, "ACME7000", "mosfet", "A", "acme.lib", LIBRARY, leaky)
    # a .model card's pins can't be wrong: an odd reading only warns
    added = make_model(MOSFETS, "NFET1", "mosfet", "NFET1-mine", "acme.lib", LIBRARY, leaky)
    assert [c["plausible"] for c in added.checks] == [False, True, True, True]


def test_an_nmos_card_is_a_mosfet_on_four_pins() -> None:
    added = make_model(MOSFETS, "NFET1", "mosfet", "NFET1-mine", "acme.lib", LIBRARY, fake_measure)
    m = added.model
    assert m.statement is not None and m.statement.type == "NMOS" and m.polarity == "n"
    assert not m.depletion and m.info.manufacturer == "Acme"
    assert m.threshold == 2.1  # its card's VTO
    p = make_model(MOSFETS, "PFET1", "mosfet", "PFET1-mine", "acme.lib", LIBRARY, fake_measure)
    assert p.model.polarity == "p"


def test_an_added_mosfet_netlists_with_its_body_or_its_drain_meter() -> None:
    """D-441: an NMOS card's body goes on its source; a subcircuit's drain current is read
    at the operating point through a 0 V source (`meters`), as a triode's plate is."""
    nmos = make_model(MOSFETS, "NFET1", "mosfet", "N1", "m.lib", LIBRARY, fake_measure).model
    sub = make_model(MOSFETS, "ACME7000", "mosfet", "A7", "m.lib", LIBRARY, fake_measure).model
    lib = ModelLibrary({"N1": nmos, "A7": sub})
    b = (
        CircuitBuilder("fets").part("V1", "vsource", "vd", "0", value=9)
        .part("Q1", "mosfet", "vd", "vd", "0", model="N1")
        .part("Q2", "mosfet", "vd", "vd", "0", model="A7")
    )  # fmt: skip
    op = generate_netlist(b.build(), lib, Op())
    lines = op.text.splitlines()
    assert f"M_Q1 {op.node('vd')} {op.node('vd')} 0 0 N1" in lines
    assert f"V_MQ2_D {op.node('vd')} m_q2_d DC 0" in lines
    assert f"X_Q2 m_q2_d {op.node('vd')} 0 A7" in lines
    assert op.meters == {"Q2.id": "V_MQ2_D"} and op.devices == {"Q1": "M_Q1"}
    # no meter but at the operating point
    ac = generate_netlist(b.build(), lib, Ac(inject="vd")).text.splitlines()
    assert f"X_Q2 {op.node('vd')} {op.node('vd')} 0 A7" in ac


def test_a_mosfets_package_is_read_only_beside_its_leg_order() -> None:
    """D-442: a model doesn't carry its legs; a maker's comment sometimes names them. A
    TO-92 needs its order on the same line (a D G S line elsewhere is the node order); a
    TO-220 is G-D-S unless its line says otherwise."""
    assert package_in("* ACME, TO-92 (SGD)") == ("TO-92 (SGD)", "ACME, TO-92 (SGD)")
    assert package_in("* package TO92, pinout: d-g-s")[0] == "TO-92 (DGS)"
    assert package_in("* nodes: D G S\n* TO-92")[0] == ""  # the order isn't the legs'
    assert package_in("* IRF-ish, TO-220AB")[0] == "TO-220 (GDS)"
    assert package_in("* TO-220 G S D")[0] == ""  # not one we have: asked
    assert package_in("* Connections: drain gate source") == ("", "")
    found = {f.name: f for f in cards_in(MOSFETS)}
    assert found["ACME7000"].package == "TO-92 (SGD)" and found["ACME250"].package == ""
    assert cards_in("* BS-ish TO-92 DGS\n.model Q9 VDMOS(VTO=2)\n")[0].package == "TO-92 (DGS)"


def test_an_added_mosfets_package_goes_on_its_record_and_the_board() -> None:
    """D-442: read from the file it says so; chosen, it says that; none, no board."""
    read = make_model(MOSFETS, "ACME7000", "mosfet", "A7", "m.lib", LIBRARY, fake_measure,
                      package="TO-92 (SGD)").model  # fmt: skip
    assert read.info.package is not None
    assert read.info.package.pins == {"S": 1, "G": 2, "D": 3}
    assert (
        read.info.package.source
        == "Read from m.lib's comment: ACME7000 N-channel MOSFET, 60 V 0.2 A, TO-92 (SGD)"
    )
    chosen = make_model(MOSFETS, "NFET1", "mosfet", "N1", "m.lib", LIBRARY, fake_measure,
                        package="TO-220 (GDS)").model  # fmt: skip
    assert (
        chosen.info.package is not None
        and "Chosen from its datasheet" in chosen.info.package.source
    )
    none = make_model(MOSFETS, "NFET1", "mosfet", "N2", "m.lib", LIBRARY, fake_measure).model
    assert none.info.package is None
    with pytest.raises(ModelError, match="package is one of"):
        make_model(MOSFETS, "NFET1", "mosfet", "N3", "m.lib", LIBRARY, fake_measure,
                   package="SOT-23")  # fmt: skip
    lib = ModelLibrary({"A7": read, "N1": chosen})
    part = Mosfet(ref="Q1", pos=(0, 0), type="mosfet", model="A7")
    legs = one_board_part(part, lib, TABLE).footprint
    assert legs.package == "TO-92" and legs.order == ("S", "G", "D")
    power = one_board_part(part.model_copy(update={"model": "N1"}), lib, TABLE).footprint
    assert power.package == "TO-220" and power.order == ("G", "D", "S")


TRIODES = (Path(__file__).parents[1] / "fixtures" / "models" / "triodes_own.lib").read_text()


def test_a_files_triodes_are_offered_first_with_their_nodes_point_and_socket() -> None:
    """D-481: a .subckt that says tube, or has three nodes and no transistor, is offered as
    a triode first; its nodes by their names, else the comment's order, else Koren's."""
    found = {f.name: f for f in cards_in(TRIODES)}
    assert [(f.name, f.part_types) for f in found.values()] == [
        ("ACMEAX7", ("triode", "mosfet")), ("A12AU7", ("triode", "mosfet")),
        ("ACME3", ("triode", "mosfet", "bjt")),  # no tube word: a transistor too
    ]  # fmt: skip
    koren = found["ACMEAX7"]  # the comment on its .subckt line isn't nodes (it was ten)
    assert koren.nodes == ("1", "2", "3") and koren.guesses is not None
    assert koren.guesses["triode"] == ("P", "G", "K")  # numbered: Koren's order
    assert koren.point == (250.0, -2.0) and koren.socket == "12AX7"
    named = found["A12AU7"]  # A G K by name; a 12AU7's sheet point
    assert named.guesses == {"triode": ("P", "G", "K"), "mosfet": ("D", "G", "S")}
    assert named.point == (250.0, -8.5)
    assert (found["ACME3"].guesses or {})["triode"] == ("K", "G", "P")  # the comment's order

    def guess(head: str, comment: str = "") -> tuple[str, ...]:
        return (cards_in(f"{comment}\n{head}\nB1 1 2 I=0\n.ends\n")[0].guesses or {})["triode"]

    assert guess(".subckt T plate grid cathode heater") == ("P", "G", "K", "")
    assert guess(".subckt T 1 2 3 4", "* 1 anode 2 grid 3 cathode") == ("P", "G", "K", "")
    assert cards_in(".subckt E88CC 1 2 3\nB1 1 2 I=0\n.ends\n")[0].point == (90.0, -1.3)


def test_an_added_triode_is_wrapped_in_its_socket_with_its_record() -> None:
    added = make_model(TRIODES, "ACMEAX7", "triode", "AX7-mine", "t.lib", LIBRARY, fake_measure,
                       tube=TubeSpec(ratings={"va_max": 330.0, "pa_max": 1.2},
                                     points=((250.0, -2.0), (100.0, -1.0))))  # fmt: skip
    m = added.model
    assert m.info.type == "triode" and m.info.pins == ["P", "G", "K"] and m.halves == 2
    lines = m.card.splitlines()
    wrapper = lines.index(".subckt AX7-mine p g k")
    assert lines[wrapper + 1] == "X1 p g k AX7_mine_952d60__ACMEAX7"
    assert (
        ".SUBCKT AX7_mine_952d60__ACMEAX7 1 2 3 PARAMS: MU=96 EX=1.35 KG1=1200 KP=500 KVB=250 "
        "RGI=2000 CCG=1.8P CGP=1.9P CCP=1P" in lines
    )  # the + lines joined, the comments gone
    assert "G1 1 3 VALUE={(PWR(V(7),EX)+(sgn(V(7))*pwr(V(7),EX)))/KG1}" in lines
    assert "rewrote PSpice's PWRS(x,y) as sgn(x)*pwr(x,y), which ngspice reads" in added.fixes
    stock = LIBRARY.get("12AX7").info  # its socket's: the board and heater rules read it
    assert m.info.package is not None and stock.package is not None
    assert m.info.package.pins == stock.package.pins
    assert m.info.ratings == {"heater_v": 6.3, "heater_i": 0.3, "va_max": 330.0, "pa_max": 1.2}
    assert m.info.rating_sources["heater_v"].startswith("As the 12AX7's, chosen when it was")
    assert m.info.params == {"va_min": 100.0}  # the lowest point checked
    assert m.info.note == TRIODE_CAVEAT.format(volts="100 V")
    assert [(c["quantity"], c["at"], c.get("starved", False)) for c in added.checks] == [
        *[(q, "plate 250 V, grid -2 V", False) for q in ("ia", "gm", "ra", "mu")],
        *[(q, "plate 100 V, grid -1 V", False) for q in ("ia", "gm", "ra", "mu")],
        *[(q, "plate 9 V, grid 0 V", True) for q in ("ia", "gm", "ra", "mu")],
    ]  # fmt: skip
    assert [c["text"] for c in added.checks[:4]] == ["1.2 mA", "1.6 mA/V", "62 kΩ", "99.2"]
    assert len(m.info.validation) == 8  # the check points', not the starved readings
    assert added_socket(m) == "12AX7" and added_socket(LIBRARY.get("12AX7")) is None
    # the parts list's entry for it: its readings as the dialog showed them
    assert [(r["name"], r["text"], r["at"]) for r in added_readings(m)[:2]] == [
        ("Plate current", "1.2 mA", "plate 250 V, grid -2 V"),
        ("Transconductance", "1.6 mA/V", "plate 250 V, grid -2 V"),
    ]
    spare = make_model(TRIODES.replace(".SUBCKT ACMEAX7 1 2 3", ".SUBCKT ACMEAX7 1 2 3 4"),
                       "ACMEAX7", "triode", "A", "t.lib", LIBRARY, fake_measure)  # fmt: skip
    assert "R_nc1 nc1 k 1e12" in spare.model.card  # a fourth node held at the cathode


def test_a_triodes_socket_ratings_and_points_must_make_sense() -> None:
    for tube, said in ((TubeSpec(socket="EL84"), "socket is one of 12AX7"),
                       (TubeSpec(ratings={"ik_max": 0.02}), "ratings as positive numbers"),
                       (TubeSpec(ratings={"va_max": -5}), "ratings as positive numbers"),
                       (TubeSpec(points=((250, -2), (100, -1), (9, 0))), "one or two points"),
                       (TubeSpec(points=((900, -2),)), "one or two points")):  # fmt: skip
        with pytest.raises(ModelError, match=said):
            make_model(TRIODES, "ACMEAX7", "triode", "A", "t.lib", LIBRARY, fake_measure,
                       tube=tube)  # fmt: skip


def test_a_triode_that_doesnt_amplify_at_9_v_has_its_nodes_wrong() -> None:
    """D-481: at 9 V on the plate and 0 V on the grid any triode wired right conducts with
    gm above 0 and μ well above 2 (T1: 9.7 or more over seven cards); a wrong order doesn't."""
    for wrong, said in (({"ia": 0.0}, "passes no plate current"),
                        ({"gm": -0.5e-3}, "plate current falls as its grid rises"),
                        ({"mu": 1.0}, "amplifies less than twice")):  # fmt: skip

        def measure(m: Model, models: ModelLibrary, q: str, c: dict[str, float],
                    wrong: dict[str, float] = wrong) -> float:  # fmt: skip
            return wrong.get(q, fake_measure(m, models, q, c))

        with pytest.raises(ModelError, match=rf"{said}: the node order is probably wrong"):
            make_model(TRIODES, "ACMEAX7", "triode", "A", "t.lib", LIBRARY, measure)

    def cut_off(m: Model, models: ModelLibrary, q: str, c: dict[str, float]) -> float:
        if c["va"] == 9.0:  # fine at 9 V; past its cut-off at the point the user typed
            return fake_measure(m, models, q, c)
        return {"ia": 0.0, "gm": 0.0, "ra": math.inf, "mu": 0.0}[q]

    added = make_model(TRIODES, "ACMEAX7", "triode", "A", "t.lib", LIBRARY, cut_off)
    ra = added.checks[2]  # infinite: no value (JSON has none), not plausible, not recorded
    assert ra["value"] is None and ra["text"] == "infinite" and not ra["plausible"]
    assert [v.quantity for v in added.model.info.validation] == ["ia", "gm", "mu"]


def test_the_miller_calculator_reads_an_added_triodes_capacitors() -> None:
    """D-481: through the wrapper's X1, by the nodes they join in the user's subcircuit,
    `{CGP}` from its PARAMS:; a card with none is listed, saying so."""
    lib = ModelLibrary({i: LIBRARY.get(i) for i in LIBRARY.ids()})
    for card, mid in (("ACMEAX7", "AX7-mine"), ("A12AU7", "AU7-mine"), ("ACME3", "T3-mine")):
        lib.add(make_model(TRIODES, card, "triode", mid, "t.lib", lib, fake_measure).model)
    parts = {p["id"]: p for p in miller_parts(lib)}
    assert (parts["AX7-mine"]["across"], parts["AX7-mine"]["common"]) == ("1p9", "1p8")
    assert (parts["AU7-mine"]["across"], parts["AU7-mine"]["common"]) == ("1p5", "1p6")
    assert parts["AX7-mine"]["note"] == "from its card"
    assert parts["T3-mine"]["across"] == "" and "type them from its data sheet" in (
        parts["T3-mine"]["note"])  # fmt: skip
    assert parts["12AX7"]["note"] == "from its data sheet"  # ours, as before


def test_an_ecc88s_socket_has_one_filament_and_its_pin_9_the_screen() -> None:
    """D-482: an ECC88 (6DJ8, 6922) goes in our stock ECC88's socket (D-484, from JJ's and
    Philips' sheets): the 12AX7's layout, 6.3 V at 365 mA across pins 4 and 5 only, pin 9
    the screen (the heater part's CT pin named as its own), so its heater is one 17.3 Ω
    filament with the CT pin held by a leak, and the wire list and socket call pin 9 the
    screen."""
    assert cards_in(".subckt 6DJ8 1 2 3\nB1 1 2 I=0\n.ends\n")[0].socket == "ECC88"
    assert cards_in(".subckt ACME 1 2 3\nB1 1 2 I=0\n.ends\n")[0].socket == "12AX7"
    m = make_model(TRIODES, "ACMEAX7", "triode", "E88", "t.lib", LIBRARY, fake_measure,
                   tube=TubeSpec(socket="ECC88")).model  # fmt: skip
    package, stock = m.info.package, LIBRARY.get("ECC88").info.package
    assert package is not None and stock is not None and package.pins == stock.pins
    assert package.pins == (LIBRARY.get("12AX7").info.package or package).pins
    assert package.spare["CT"].name == "S" and package.source.startswith("As the ECC88's")
    assert {k: m.info.ratings[k] for k in ("heater_v", "heater_i")} == {
        "heater_v": 6.3, "heater_i": 0.365,
    }  # fmt: skip
    assert "If 365 mA" in m.info.rating_sources["heater_i"]
    assert not m.heater_tap and LIBRARY.get("12AX7").heater_tap
    assert heater_ohms(m) == pytest.approx(6.3 / 0.365)
    assert (m.chip_spec() or {})["heater"] == {"volts": 6.3, "amps": 0.365, "tap": False}
    lib = ModelLibrary({"E88": m})
    c = (
        CircuitBuilder("t").rail("V+", 6.3)
        .part("V1A", "triode", "V+", "0", "0", model="E88", half="a")
        .part("V1B", "triode", "V+", "0", "0", model="E88", half="b")
        .part("V1C", "heater", "V+", "s", "0", model="E88")
        .build()
    )  # fmt: skip
    lines = generate_netlist(c, lib, Op()).text.splitlines()
    heater = [ln for ln in lines if ln.startswith("R_V1C")]
    assert heater == ["R_V1C_1 v_ 0 17.2602739726", "R_V1C_S s 0 1e+12"]  # F1 on V+, F2 on 0
    assert heater_step(c, "V1", {"F1": 4, "F2": 5, "CT": 9}, tap=False) == (
        "Heater at 6.3 V: the supply across pins 4 and 5; pin 9, the screen, left open."
    )
    assert tube_pin_word(c.part("V1C"), "CT", lib) == "screen"
    assert tube_pin_word(c.part("V1C"), "F1", lib) == "heater"


def test_a_cards_own_subcircuits_are_renamed_inside_its_wrapper() -> None:
    """D-483: ngspice keeps a subcircuit's PARAMS: by name across the netlist, so an added
    card's own 12AX7 met the stock 12AX7 there; each subcircuit the file defines is renamed
    `<id>__<name>`, with its .ends and every X line that calls it (before its parameters);
    an id with a `-` or `.` (ngspice's arithmetic there) as `_` with a hash of the id."""
    text = (
        ".subckt INNER a b PARAMS: R=1k\nR1 a b {R}\n.ends INNER\n"
        ".subckt Inner2 a b\nX1\ta b inner R=2k\n.ends\n"
        ".subckt 12AX7 1 2 3\nX1 1 3 INNER PARAMS: R=5k\nX2 2 3 inner2\nB1 1 3 I=0\n.ends 12AX7\n"
    )
    card = make_model(text, "12AX7", "triode", "Mine", "t.lib", LIBRARY, fake_measure).model.card
    lines = card.splitlines()
    assert "X1 p g k Mine__12AX7" in lines and ".ends Mine__12AX7" in lines
    assert ".subckt Mine__INNER a b PARAMS: R=1k" in lines and ".ends Mine__INNER" in lines
    assert "X1\ta b Mine__INNER R=2k" in lines  # any case, a tab, a name=value after
    assert "X1 1 3 Mine__INNER PARAMS: R=5k" in lines and "X2 2 3 Mine__Inner2" in lines
    assert not [ln for ln in lines if ln.lower().startswith((".subckt 12ax7", ".subckt inner "))]
    dashed = make_model(text, "12AX7", "triode", "My-1.2", "t.lib", LIBRARY, fake_measure)
    assert "X1 p g k My_1_2_" in dashed.model.card and ".subckt My-1.2 p g k" in dashed.model.card


def test_the_guides_table_of_what_can_be_added_is_kinds() -> None:
    """D-485: `models.md`'s table under *Adding a model* says what `IMPORT_KINDS` says, row
    for row (backticks aside), and its *Not yet* line is `NOT_YET`, so the guide and the
    dialog can't drift apart."""
    guide = (Path(__file__).parents[2] / "docs" / "guide" / "models.md").read_text()
    section = guide.split("## Adding a model", 1)[1].split("\n## ", 1)[0].replace("`", "")
    rows = [[c.strip() for c in ln.strip("|").split("|")] for ln in section.splitlines()
            if ln.startswith("|") and not ln.startswith("|---")][1:]  # fmt: skip
    assert rows == [[k.name, k.holds, k.asked] for k in IMPORT_KINDS]
    assert f"Not yet: {NOT_YET}." in section


# D-501: transistors (a Darlington too), OTAs and CMOS inverters from a .subckt
SUBCKTS = (Path(__file__).parents[1] / "fixtures" / "models" / "subckts_own.lib").read_text()


def test_a_subcircuits_kind_comes_from_its_name_family_and_what_it_holds() -> None:
    """D-501: logic, bridges, optocouplers, timers and regulators aren't op-amps or MOSFETs
    by their nodes (unrecognised); five nodes or more holding M elements are an op-amp
    unless the nodes are named for a MOSFET; a CMOS inverter by its family or a 4-node
    N-and-P pair; an OTA by its family; `optional:` isn't a node."""

    def likely(head: str, body: str = "R1 1 2 1G", comment: str = "") -> str | None:
        return cards_in(f"{comment}\n{head}\n{body}\n.ends\n")[0].likely

    for name in (
        "74HCT4002",
        "DB3504",
        "4N25",
        "H11D1",
        "NE555",
        "TLC555",
        "LM317",
        "7809",
        "ALVTT827",
        "NAND4",
        "PL4046B",
        "750370024_B",
        "XFMR2_ON",
        "REF194",
        "MCR3898",
    ):
        assert likely(f".subckt {name} 1 2 3 4 5") is None, name
    assert likely(".subckt X 1 2 3 4 5", comment="* a full-wave bridge") is None
    mos = "M1 1 2 3 3 NM\n.model NM NMOS(VTO=2)"
    assert likely(".subckt OP413E 3 2 7 4 6", f"{mos}\nE1 6 0 3 2 1e5") == "opamp"
    assert likely(".subckt BCR135UPN 1 2 3 4 5 6", "Q1 1 2 3 QN\nQ2 4 5 6 QN") is None  # a pair
    assert likely(".subckt IPP 1 2 3 tj tcase", mos) == "mosfet"  # a power MOSFET's thermal nodes
    assert likely(".subckt F d g s a b", mos) == "mosfet"
    pair = "M1 2 1 4 4 NM\nM2 2 1 3 3 PM\n.model NM NMOS\n.model PM PMOS"
    assert likely(".subckt INVDN 1 2 3 4", pair) == "inverter"
    assert likely(".subckt CD4049UB 1 2 3 4") == "inverter"
    assert likely(".subckt CA3080 1 2 3 4 5 6") == "ota"
    scr = "Q1 a g k QN\nQ2 g a k QP\n.model QN NPN\n.model QP PNP"  # a thyristor's pair
    assert likely(".subckt X0405 a g k", scr) is None
    one = "Q1 1 2 3 QN\n.model QN NPN"
    assert [likely(f".subckt {n} 1 2 3", one) for n in ("2N5088_ZX", "S8050", "BC109_ZX")] == [
        "bjt", "bjt", "bjt"]  # not a thyristor's number  # fmt: skip
    amp = "E1 5 0 1 2 1e5"
    assert likely(".subckt TL072 1 2 3 4 5", amp) == likely(".subckt OPA4134 1 2 3 4 5", amp)
    assert likely(".subckt OPA4134 1 2 3 4 5", amp) == "opamp"
    assert likely(".subckt LM339 1 2 3 4 5", amp) is None  # a comparator
    two = cards_in(".subckt CD4069 A ABAR\n+ optional: VDD=$G_VDD VSS=$G_VSS\n.ends\n"
                   ".model D1 D(IS=1n)\n")  # fmt: skip
    assert [f.name for f in two] == ["D1"]


def test_a_transistor_subcircuit_is_a_bjt_with_its_pins_and_type() -> None:
    """D-501: one or two Q elements on three nodes are a transistor (`transistors` 2 a
    Darlington); its pins from a TERMINALS line, else C, B, E; its type from its own inner
    card, not one of the same name elsewhere in the file."""
    found = {f.name: f for f in cards_in(SUBCKTS)}
    zx, pnp, npn = found["AC109_ZX"], found["ACME125"], found["ACME120"]
    assert zx.part_types == ("bjt",) and zx.likely == "bjt" and zx.polarity == "n"
    assert zx.guesses == {"bjt": ("C", "B", "E")} and zx.transistors == 1
    assert zx.comment.endswith("\n*   ACME  AC109 Spice model")  # the bare `*` lines left out
    assert "*" not in zx.comment.splitlines()
    assert pnp.guesses == {"bjt": ("E", "B", "C")} and pnp.polarity == "p"
    assert pnp.transistors == 2 and npn.polarity == "n"


def test_a_subcircuit_is_offered_as_every_type_its_nodes_fit() -> None:
    """D-501: the user may say what an unrecognised card is: every subcircuit type its node
    count fits, the likely one first; not a transistor from MOSFETs or a tube, not a triode
    from transistors."""

    def kinds(head: str, body: str = "") -> tuple[str, ...]:
        return cards_in(f"{head}\n{body}\n.ends\n")[0].part_types

    q = "Q1 1 2 3 QN\n.model QN NPN"
    assert kinds(".subckt TIP120 1 2 3", q) == ("bjt",)
    assert kinds(".subckt MCR100 1 2 3", q) == ("bjt",)  # a thyristor's name: unrecognised
    assert kinds(".subckt X 1 2 3 4", "E1 4 0 1 2 1") == ("mosfet", "triode", "bjt", "inverter")
    assert kinds(".subckt X 1 2 3 4 5 6", "E1 4 0 1 2 1") == ("opamp", "mosfet", "triode", "ota")
    assert kinds(".subckt X 1 2 3", "M1 1 2 3 3 NM\n.model NM NMOS") == ("mosfet",)


def test_a_transistor_subcircuits_pins_follow_its_wiring() -> None:
    """D-501: each node on the terminal it reaches first through the resistors and leads
    inside: NXP's digital PDTA143ET runs base, emitter, collector with nothing saying so;
    Infineon's BCR148 its leads' inductors and base resistors; a Darlington's base its
    driver's, its emitter the output transistor's."""
    pdta = (".SUBCKT PDTA143ET 1 2 3\nR1 1 22 4.7E+03\nCres1 1 3 4.3E-13\nR21 22 11 2.35E+03\n"
            "R22 11 2 2.35E+03\nQ1 3 22 2 QP\n.MODEL QP PNP\n.ENDS\n")  # fmt: skip
    bcr = (".subckt BCR148_IN 3 1 2\nLBO 1 11 0.4n\nLBI 11 12 0.5n\nR1 12 111 47k\nLEO 2 22 0.4n\n"
           "LEI 22 222 0.5n\nR2 111 222 47k\nLCO 3 33 0.4n\nCEB 11 22 0.05p\nQ1 33 111 22 QN\n"
           ".model QN NPN\n.ends\n")  # fmt: skip
    darl = (
        ".subckt D 9 8 7\nQ1 7 8 4 QN\nQ2 7 4 9 QN\nR1 8 4 10k\nR2 4 9 150\n.model QN NPN\n.ends\n"
    )
    assert [(cards_in(t)[0].guesses or {})["bjt"] for t in (pdta, bcr, darl)] == [
        ("B", "E", "C"), ("C", "B", "E"), ("E", "B", "C")]  # fmt: skip


def test_pins_come_from_names_numbers_and_comment_runs() -> None:
    """D-501: a CMOS library's `Connections In Out Vdd Vss` line; an OTA's named nodes, or
    numbered by its chip's pins (a dual's half when all nine are found)."""
    found = {f.name: f for f in cards_in(SUBCKTS)}
    inv = found["CD4069UBX"]
    assert inv.likely == "inverter" and (inv.guesses or {})["inverter"] == ("in", "out", "V+", "V-")
    ota = found["LM13700/ACME"]
    assert ota.likely == "ota" and (ota.guesses or {})["ota"] == (
        "iabc", "dbias", "+", "-", "out", "V-", "bufin", "bufout", "V+")  # fmt: skip
    named = cards_in(".subckt ca3080 in- in+ vee bias out vcc\nQ1 out in+ vee QN\n"
                     ".model QN NPN\n.ends\n")[0]  # fmt: skip
    assert (named.guesses or {})["ota"] == ("-", "+", "V-", "iabc", "out", "V+")


def test_the_numbered_otas_pins_are_our_stock_packages() -> None:
    """`NUMBERED_PINS` are the stock records' pin numbers (half a of a dual)."""
    for family, pins in NUMBERED_PINS:
        stock = next(LIBRARY.get(i) for i in LIBRARY.ids("ota") if family.search(i))
        assert stock.info.package is not None
        package = {k.removeprefix("a."): str(v) for k, v in stock.info.package.pins.items()
                   if not k.startswith("b.")}  # fmt: skip
        assert {pin: number for number, pin in pins.items()} == package


TRUE_PINS = {"AC109_ZX": "c b e", "ACME120": "c b e", "ACME125": "e b c"}  # the files' own


def bjt_measure(model: Model, models: ModelLibrary, quantity: str, c: dict[str, float]) -> float:
    """A transistor's readings: its gain 400 when its wrapper's X1 line wires its nodes as
    the file has them, its reverse gain 35 with collector and emitter swapped, else 3."""
    x1 = next(ln for ln in model.card.splitlines() if ln.startswith("X1 ")).split()
    card = model.info.source.card
    wired = " ".join(x1[1:4])
    swapped = TRUE_PINS[card].replace("c", "_").replace("e", "c").replace("_", "e")
    if quantity not in ("tester_hfe", "hfe"):
        return fake_measure(model, models, quantity, c)
    return 400.0 if wired == TRUE_PINS[card] else 35.0 if wired == swapped else 3.0


def test_an_added_transistor_subcircuit_is_wrapped_and_checked() -> None:
    """D-501: wrapped on c, b, e with its type; a Darlington's gain is plausible to 100,000;
    a gain under 5 at 1 mA, or more with the collector and emitter swapped, says the pin
    order is wrong; the tester reads a Darlington's gain as about 0, and that's plausible."""
    added = make_model(SUBCKTS, "AC109_ZX", "bjt", "AC109-kicad", "z.lib", LIBRARY, bjt_measure)
    m = added.model
    assert m.info.kind == "subckt" and m.info.pins == ["C", "B", "E"] and m.polarity == "n"
    assert ".subckt AC109-kicad c b e" in m.card and "X1 c b e AC109_kicad_" in m.card
    assert [c["quantity"] for c in added.checks] == ["tester_hfe", "iceo", "hfe", "vbe"]
    assert m.bjt_spec() is None  # no card: no measured gain (the netlist says so)
    pnp = make_model(SUBCKTS, "ACME125", "bjt", "A125", "d.lib", LIBRARY, bjt_measure)
    assert pnp.model.polarity == "p" and "X1 e b c" in pnp.model.card
    big = lambda *a: 8000.0 if a[2] in ("tester_hfe", "hfe") else bjt_measure(*a)  # noqa: E731
    darl = make_model(SUBCKTS, "ACME120", "bjt", "A120", "d.lib", LIBRARY, big)
    assert all(c["plausible"] for c in darl.checks)
    off = lambda *a: 0.0 if a[2] == "tester_hfe" else big(*a)  # noqa: E731
    assert all(c["plausible"] for c in make_model(SUBCKTS, "ACME120", "bjt", "A", "d.lib",
                                                  LIBRARY, off).checks)  # fmt: skip
    one = make_model(SUBCKTS, "AC109_ZX", "bjt", "A1", "z.lib", LIBRARY, big)
    assert not one.checks[0]["plausible"]  # one transistor: 8,000 isn't
    one = make_model(SUBCKTS, "AC109_ZX", "bjt", "A1", "z.lib", LIBRARY, off)
    assert not one.checks[0]["plausible"]  # nor 0 on the tester
    with pytest.raises(ModelError, match="On the tester AC109_ZX gains 400 with its "
                       "collector and emitter swapped, 35 as set: the pin order"):  # fmt: skip
        make_model(SUBCKTS, "AC109_ZX", "bjt", "A2", "z.lib", LIBRARY, bjt_measure,
                   ["E", "B", "C"])  # fmt: skip
    with pytest.raises(ModelError, match=r"VCE 5 V, AC109_ZX gains only 3\.0: the pin order is "
                       r"probably wrong.* Or it's a PNP part: say so"):  # fmt: skip
        make_model(SUBCKTS, "AC109_ZX", "bjt", "A3", "z.lib", LIBRARY, bjt_measure,
                   ["B", "C", "E"])  # fmt: skip


def chip_measure(model: Model, models: ModelLibrary, quantity: str, c: dict[str, float]) -> float:
    return {"gm": 9.6e-3, "iout_max": 5e-4, "v_switch": 4.4, "iol": 6e-3, "ioh": 2e-3}[quantity]


def test_an_added_ota_or_inverter_is_a_chip_of_its_usual_size() -> None:
    """D-501: an OTA's dual's half (all nine pins found) comes two to a package; a CMOS
    inverter six; each wrapped on our stock records' pins, checked as they are."""
    ota = make_model(SUBCKTS, "LM13700/ACME", "ota", "LM13700-kicad", "o.lib", LIBRARY,
                     chip_measure)  # fmt: skip
    assert ota.model.halves == 2 and ota.model.info.pins == list(LIBRARY.get("LM13700").info.pins)
    assert [(c["quantity"], c["at"]) for c in ota.checks] == [
        ("gm", "±15 V, IABC 500 µA"), ("iout_max", "±15 V, IABC 500 µA")]  # fmt: skip
    inv = make_model(SUBCKTS, "CD4069UBX", "inverter", "CD4069UB-kicad", "c.lib", LIBRARY,
                     chip_measure)  # fmt: skip
    assert inv.model.halves == 6 and inv.model.info.pins == ["in", "out", "V+", "V-"]
    assert ".subckt CD4069UB-kicad in out vpos vneg" in inv.model.card
    assert [c["at"] for c in inv.checks] == [
        "on 9 V", "on 5 V, out at 400 mV", "on 5 V, out at 4.6 V"]  # fmt: skip
    with pytest.raises(ModelError, match="a CMOS inverter six"):
        make_model(SUBCKTS, "CD4069UBX", "inverter", "X", "c.lib", LIBRARY, chip_measure,
                   channels=2)  # fmt: skip
    stuck = lambda *a: 0.2 if a[2] == "v_switch" else chip_measure(*a)  # noqa: E731
    with pytest.raises(ModelError, match=r"sits at 0\.20 V on a 9 V supply: the pin order"):
        make_model(SUBCKTS, "CD4069UBX", "inverter", "X", "c.lib", LIBRARY, stuck)
    backwards = lambda *a: -9e-3 if a[2] == "gm" else chip_measure(*a)  # noqa: E731
    with pytest.raises(ModelError, match="output current flows the other way"):
        make_model(SUBCKTS, "LM13700/ACME", "ota", "X", "o.lib", LIBRARY, backwards)


def test_an_added_transistor_subcircuit_netlists_with_its_meters() -> None:
    """D-501: its collector and base currents read through 0 V sources at the operating
    point (`Q1.ic`, `Q1.ib`), none in an AC run; a measured gain is refused plainly."""
    sub = make_model(SUBCKTS, "AC109_ZX", "bjt", "A1", "z.lib", LIBRARY, bjt_measure).model
    lib = ModelLibrary({"A1": sub})
    b = (
        CircuitBuilder("q").part("V1", "vsource", "vc", "0", value=9)
        .part("R1", "resistor", "vc", "b", value=1e6).part("Q1", "bjt", "vc", "b", "0", model="A1")
    )  # fmt: skip
    op = generate_netlist(b.build(), lib, Op())
    lines = op.text.splitlines()
    assert "X_Q1 m_q1_c m_q1_b 0 A1" in lines
    assert op.meters == {"Q1.ic": "V_MQ1_C", "Q1.ib": "V_MQ1_B"}
    assert f"X_Q1 {op.node('vc')} {op.node('b')} 0 A1" in generate_netlist(
        b.build(), lib, Ac(inject="vc")).text.splitlines()  # fmt: skip
    measured = b.build().model_copy(deep=True)
    q = next(p for p in measured.parts if p.ref == "Q1")
    assert isinstance(q, Bjt)
    q.measured = MeasuredBjt(hfe=300.0)
    with pytest.raises(NetlistError, match="a measured gain needs a transistor model card"):
        generate_netlist(measured, lib, Op())
