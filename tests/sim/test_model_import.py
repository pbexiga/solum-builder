"""Tools → Add a model through real ngspice (9c): an LTspice-style card from a maker's
file is cleaned, renamed and measured, and its figures are a real part's."""

import importlib.util
import itertools
import json
import time
from pathlib import Path

import numpy as np
import pytest

from solum import model_checks
from solum.circuit.build import CircuitBuilder
from solum.circuit.schema import Circuit
from solum.model_import import (
    CHECKS,
    TubeSpec,
    check_apart,
    engine_measure,
    make_model,
)
from solum.models import ModelError, ModelLibrary, load_models
from solum.netlist import Op, generate_netlist
from solum.probe import part_view
from solum.rules.run import Checker, rule_book
from solum.sim.native import NativeNgspice
from solum.simulate import Simulator
from tests.unit.test_model_import import FILE

pytestmark = pytest.mark.sim
LIBRARY = load_models([Path(__file__).parents[2] / "library" / "models"])


def test_a_makers_cards_check_as_real_parts(engine: NativeNgspice) -> None:
    measure = engine_measure(engine)
    q = make_model(FILE, "Q2N3904X", "bjt", "Q-acme", "acme.lib", LIBRARY, measure)
    got = {c["quantity"]: c["value"] for c in q.checks}
    assert all(c["plausible"] for c in q.checks)
    assert 0.55 < got["vbe"] < 0.75  # a silicon junction at 1 mA
    assert 280 < got["hfe"] < 300 * (1 + 5 / 100)  # BF 300, lifted by VCE 5 V over VAF 100
    d = make_model(FILE, "D1N4148X", "diode", "D-acme", "acme.lib", LIBRARY, measure)
    vf = [c["value"] for c in d.checks]
    assert 0.55 < vf[0] < vf[1] < 0.9  # 1 mA, then 10 mA


# TI's own 1989 TL072 file, as a user would add it (the library's TL072 is our own card, D-219)
TL072 = (Path(__file__).parents[1] / "fixtures" / "models" / "TL072_TI_1989.lib").read_text()


def test_a_makers_op_amp_checks_as_the_same_part(engine: NativeNgspice) -> None:
    """TI's TL072 file, added under another name, measures as the stock TL072 does (ours,
    built from the same sheet's typicals, D-219: so to within a dB and a few %); with its
    inputs swapped it's refused; both run side by side in one netlist (the user's copy of
    `.subckt TL072` stays inside its wrapper)."""
    measure = engine_measure(engine)
    added = make_model(TL072, "TL072", "opamp", "TL072-mine", "tl072.lib", LIBRARY, measure)
    got = {(c["quantity"], c["at"]): c["value"] for c in added.checks}
    assert all(c["plausible"] for c in added.checks)
    assert got[("buffer_out", "±4.5 V, in 500 mV")] == pytest.approx(0.5, abs=5e-3)
    stock = LIBRARY.get("TL072")
    at = {"supply": 4.5}
    ours = {q: model_checks.measure(engine, LIBRARY, stock, q, at) for q in ("aol_db", "gbw")}
    assert got[("aol_db", "±4.5 V")] == pytest.approx(ours["aol_db"], abs=1.5)
    assert got[("gbw", "±4.5 V")] == pytest.approx(ours["gbw"], rel=0.05)
    with pytest.raises(ModelError, match="pin order is probably wrong"):
        make_model(TL072, "TL072", "opamp", "T", "tl072.lib", LIBRARY, measure,
                   ["-", "+", "V+", "V-", "out"])  # fmt: skip
    both = ModelLibrary({**{i: LIBRARY.get(i) for i in LIBRARY.ids()}, "TL072-mine": added.model})
    b = (
        CircuitBuilder("both")
        .part("V1", "vsource", "VP", "0", value=4.5)
        .part("V2", "vsource", "VN", "0", value=-4.5)
        .part("V3", "vsource", "p", "0", value=0.3)
        .part("U1", "opamp", "p", "o1", "o1", model="TL072", supply=("VP", "VN"))
        .part("U2", "opamp", "o1", "o2", "o2", model="TL072-mine", supply=("VP", "VN"))
    )  # fmt: skip
    netlist = generate_netlist(b.build(), both, Op())
    vectors = engine.run(netlist.text).plot("op").vectors
    assert float(vectors[netlist.node("o2")][0].real) == pytest.approx(0.3, abs=5e-3)


def test_a_check_that_sets_ngspice_spinning_is_stopped_apart(engine: NativeNgspice) -> None:
    """D-195: TL072 with this wrong pin order sets ngspice's DC solve spinning past any
    halt. Checked in a process of its own, it's stopped and refused in words, and the
    app's ngspice never saw it: it still runs at once. A good order checks the same way.
    Its solve falls back first, so given time ngspice's own halt gives up on it (D-1014)."""
    spins = ["-", "V+", "V-", "out", "+"]
    for timeout, said in (
        (4.0, r"got stuck on TL072 .* pin order is probably wrong"),  # killed from outside
        (30.0, r"couldn't run TL072 .* pin order may be wrong"),
    ):
        started = time.monotonic()
        with pytest.raises(ModelError, match=said):
            check_apart(TL072, "TL072", "opamp", "T", "tl072.lib", LIBRARY, spins, timeout=timeout)
        assert time.monotonic() - started < 15.0
    diode = LIBRARY.get("1N4148")
    assert 0.5 < model_checks.measure(engine, LIBRARY, diode, "vf", {"if": 1e-3}) < 0.8
    added = check_apart(TL072, "TL072", "opamp", "TL072-apart", "tl072.lib", LIBRARY)
    assert added.model.info.pins == ["+", "-", "V+", "V-", "out"]
    assert all(c["plausible"] for c in added.checks)


MOSFETS = (Path(__file__).parents[1] / "fixtures" / "models" / "mosfets_own.lib").read_text()


def test_nmos_and_pmos_cards_measure_as_their_equations(engine: NativeNgspice) -> None:
    """D-441: a level-1 card, on its four pins with the body on the source. NFET1 (VTO 2.1,
    KP 0.1, LAMBDA 0.01): 1 mA in saturation at (VGS - VTO)² = 2·1m / 0.1, so VGS ≈ 2.24 V;
    at VGS 10, VDS 0.1 it's ohmic: ID = KP·((10 - 2.1)·0.1 - 0.1²/2)·1.001 = 78.6 mA, so
    1.27 Ω. PFET1 (VTO -2.1, KP 0.05): -2.1 - 0.2 = -2.30 V and 2.55 Ω."""
    measure = engine_measure(engine)
    n = make_model(MOSFETS, "NFET1", "mosfet", "N-acme", "m.lib", LIBRARY, measure)
    got = {c["quantity"]: c["value"] for c in n.checks}
    assert all(c["plausible"] for c in n.checks)
    assert got["vgs_th"] == pytest.approx(2.1 + (0.02 / 1.0224) ** 0.5, abs=0.01)
    assert got["rds_on"] == pytest.approx(0.1 / (0.1 * (0.79 - 0.005) * 1.001), rel=0.01)
    assert got["id_off"] < 1e-6 and got["ig_off"] < 1e-9
    p = make_model(MOSFETS, "PFET1", "mosfet", "P-acme", "m.lib", LIBRARY, measure)
    got = {c["quantity"]: c["value"] for c in p.checks}
    assert all(c["plausible"] for c in p.checks)
    assert got["vgs_th"] == pytest.approx(-2.3, abs=0.01)
    assert got["rds_on"] == pytest.approx(0.1 / (0.05 * (0.79 - 0.005) * 1.001), rel=0.01)


def test_a_makers_mosfet_subcircuit_checks_and_refuses_a_wrong_order(
    engine: NativeNgspice,
) -> None:
    """D-441: ACME7000 in its wrapper reads its drain current through the netlist's 0 V
    meter; each of the five wrong orders of its three nodes conducts held off and is
    refused. The thermal ACME250 checks as P-channel with its two extra nodes left out,
    and is refused when called N-channel."""
    measure = engine_measure(engine)
    added = make_model(MOSFETS, "ACME7000", "mosfet", "A7-mine", "m.lib", LIBRARY, measure)
    got = {c["quantity"]: c["value"] for c in added.checks}
    assert all(c["plausible"] for c in added.checks)
    assert 2.1 < got["vgs_th"] < 2.5 and 0.5 < got["rds_on"] < 2.0  # RD, RS + the channel
    for order in itertools.permutations("DGS"):
        if order == ("D", "G", "S"):
            continue
        with pytest.raises(ModelError, match=r"Held off, .* pin order is probably wrong"):
            make_model(MOSFETS, "ACME7000", "mosfet", "A", "m.lib", LIBRARY, measure,
                       list(order))  # fmt: skip
    thermal = make_model(MOSFETS, "ACME250", "mosfet", "A250-mine", "m.lib", LIBRARY, measure)
    got = {c["quantity"]: c["value"] for c in thermal.checks}
    assert thermal.model.polarity == "p" and all(c["plausible"] for c in thermal.checks)
    assert got["vgs_th"] == pytest.approx(-2.2, abs=0.02)  # VTO -2, KP 0.05: 0.2 V past it
    with pytest.raises(ModelError, match="Or it's a P-channel part"):
        make_model(MOSFETS, "ACME250", "mosfet", "A", "m.lib", LIBRARY, measure, polarity="n")


TRIODES = (Path(__file__).parents[1] / "fixtures" / "models" / "triodes_own.lib").read_text()


def test_an_added_triode_reads_its_own_equations(engine: NativeNgspice) -> None:
    """D-481: ACME3 is Child's law, Ia = 2 µA·(Va + 50·Vg)^1.5, so by hand at 250 V, -2 V:
    2e-6 × 150^1.5 = 3.674 mA, gm = 1.5 × 2e-6 × √150 × 50 = 1.837 mA/V, μ = 50; at 9 V,
    0 V: 2e-6 × 27 = 54 µA. A12AU7 (PSpice's LIMIT{} and PWRS, rewritten) at 250 V,
    -8.5 V: 1e-5 × 105.5^1.5 = 10.84 mA, μ 17. Koren's form conducts as a 12AX7 does."""
    measure = engine_measure(engine)
    child = make_model(TRIODES, "ACME3", "triode", "T3", "t.lib", LIBRARY, measure)
    got = {(c["quantity"], c.get("starved", False)): c["value"] for c in child.checks}
    assert got[("ia", False)] == pytest.approx(3.674e-3, rel=1e-3)
    assert got[("gm", False)] == pytest.approx(1.837e-3, rel=1e-3)
    assert got[("mu", False)] == pytest.approx(50.0, rel=1e-3)
    assert got[("ia", True)] == pytest.approx(54e-6, rel=1e-3)
    au7 = make_model(TRIODES, "A12AU7", "triode", "AU7", "t.lib", LIBRARY, measure)
    got = {c["quantity"]: c["value"] for c in au7.checks if not c.get("starved")}
    assert got["ia"] == pytest.approx(10.84e-3, rel=1e-3)
    assert got["mu"] == pytest.approx(17.0, rel=1e-3)
    koren = make_model(TRIODES, "ACMEAX7", "triode", "AX7", "t.lib", LIBRARY, measure)
    assert all(c["plausible"] for c in koren.checks)
    got = {c["quantity"]: c["value"] for c in koren.checks if not c.get("starved")}
    assert 0.5e-3 < got["ia"] < 2e-3 and 70 < got["mu"] < 100  # a 12AX7's 1.2 mA, μ 100


def test_every_wrong_node_order_of_an_added_triode_is_refused(engine: NativeNgspice) -> None:
    """D-481, as T1 found on seven published cards: at 9 V, 0 V each of the five wrong
    orders of a triode's three nodes passes nothing, has gm at or below 0, or μ under 2."""
    measure = engine_measure(engine)
    for card in ("ACMEAX7", "A12AU7", "ACME3"):
        right = {"ACME3": ("K", "G", "P")}.get(card, ("P", "G", "K"))
        for order in itertools.permutations(right):
            if order == right:
                continue
            with pytest.raises(ModelError, match="the node order is probably wrong"):
                make_model(TRIODES, card, "triode", "T", "t.lib", LIBRARY, measure, list(order))


def test_a_stage_drawn_with_an_added_triode_runs_and_probes(engine: NativeNgspice) -> None:
    """The acceptance of T2: a common-cathode stage on 250 V with the added Koren-form
    card in its socket runs, its heater draws the 12AX7's current, and its part view has
    its bias point on its own plate curves."""
    lib = ModelLibrary({i: LIBRARY.get(i) for i in LIBRARY.ids()})
    lib.add(make_model(TRIODES, "ACMEAX7", "triode", "AX7", "t.lib", lib,
                       engine_measure(engine)).model)  # fmt: skip
    b = CircuitBuilder("250 V stage").rail("V+", 250.0).part("IN", "guitar", "in")
    b.part("C1", "capacitor", "in", "g", value="22n").part("R1", "resistor", "g", "0", value="1M")
    b.part("R2", "resistor", "V+", "p", value="100k").part("R3", "resistor", "k", "0", value="1k5")
    b.part("C2", "capacitor", "p", "o", value="22n").part("R4", "resistor", "o", "0", value="330k")
    b.part("V2", "vsource", "vh", "0", value="12.6")
    b.part("V1A", "triode", "p", "g", "k", model="AX7", half="a")
    b.part("V1B", "triode", "V+", "0", "0", model="AX7", half="b")
    b.part("V1C", "heater", pins={"F1": "vh", "F2": "0"}, model="AX7")
    circuit = b.part("OUT", "amp", "o").build()
    sim = Simulator(engine, lib)
    op = sim.op(circuit)
    ia = (250.0 - op.voltages["p"]) / 100e3
    assert 0.4e-3 < ia < 1.5e-3 and op.voltages["k"] == pytest.approx(ia * 1.5e3, rel=0.02)
    d = part_view(sim, circuit, "V1A", "med")["detail"]
    assert d["ia"] == pytest.approx(ia, rel=0.01) and d["mu"] > 50
    on = np.interp(d["vak"], d["plate"]["bias"]["va"], d["plate"]["bias"]["ia"])
    assert on == pytest.approx(d["ia"], rel=0.02)


def test_a_tube_in_the_ecc88_socket_heats_across_pins_4_and_5(engine: NativeNgspice) -> None:
    """D-482: the ECC88's one filament, 6.3 V at 365 mA (JJ's and Philips' sheets), no
    centre tap: 6.3 V across F1 and F2 draws 365 mA with pin 9 (the screen) on ground; the
    part view reads one voltage across it; 12.6 V across it is over its voltage, worded
    for a heater with no 12.6 V wiring. The screen left open still solves (its leak)."""
    lib = ModelLibrary({i: LIBRARY.get(i) for i in LIBRARY.ids()})
    lib.add(make_model(TRIODES, "ACMEAX7", "triode", "E88", "t.lib", lib, engine_measure(engine),
                       tube=TubeSpec(socket="ECC88")).model)  # fmt: skip

    def heated(volts: float, screen: str = "0") -> Circuit:
        b = CircuitBuilder("ECC88 heater").rail("V+", 100.0)
        b.part("R1", "resistor", "V+", "p", value="10k")
        b.part("R2", "resistor", "k", "0", value="1k")
        b.part("V2", "vsource", "vh", "0", value=str(volts))
        b.part("V1A", "triode", "p", "0", "k", model="E88", half="a")
        b.part("V1B", "triode", "V+", "0", "0", model="E88", half="b")
        return b.part("V1C", "heater", pins={"F1": "vh", "CT": screen, "F2": "0"},
                      model="E88").build()  # fmt: skip

    sim = Simulator(engine, lib)
    d = part_view(sim, heated(6.3), "V1C", "med")["detail"]
    assert d["current"] == pytest.approx(0.365, rel=1e-6)
    assert d["halves"] == [pytest.approx(6.3)] and d["display"]["under"] is None
    assert d["display"]["rated"] == "6.3 V at 365 mA across F1 and F2"
    assert part_view(sim, heated(6.3, "scr"), "V1C", "med")["detail"]["current"] == pytest.approx(
        0.365, rel=1e-6
    )
    checker = Checker(rule_book(Path(__file__).parents[2] / "library"), lib)
    over = [p for p in checker.check(heated(12.6), sim)[0] if p.rule == "heater-over-voltage"]
    assert [p.message for p in over] == ["V1C has 12.6 V across its heater, over its 6.3 V (E88)."]
    assert "no 12.6 V wiring" in over[0].why
    assert not [p for p in checker.check(heated(6.3), sim)[0] if p.rule == "heater-over-voltage"]


def test_an_added_card_named_as_a_stock_model_runs_beside_it(engine: NativeNgspice) -> None:
    """D-483: Koren's card is a .subckt called 12AX7 with PARAMS:, as the stock 12AX7's is
    called; one circuit with both tubes failed to load until the card's own subcircuits
    were renamed inside its wrapper. Each now runs as it does alone. Its id has a `-`,
    which ngspice reads as a minus in a subcircuit name with PARAMS:."""
    lib = ModelLibrary({i: LIBRARY.get(i) for i in LIBRARY.ids()})
    koren = TRIODES.replace("ACMEAX7", "12AX7")
    lib.add(make_model(koren, "12AX7", "triode", "K-12AX7", "t.lib", lib,
                       engine_measure(engine)).model)  # fmt: skip

    def stage(*models: str) -> Circuit:
        b = CircuitBuilder("both").rail("V+", 250.0)
        for n, m in enumerate(models):
            v, r = f"V{n + 1}", 2 * n + 1
            b.part(f"R{r}", "resistor", "V+", f"p{n}", value="100k")
            b.part(f"R{r + 1}", "resistor", f"k{n}", "0", value="1k5")
            b.part(f"{v}A", "triode", f"p{n}", "0", f"k{n}", model=m, half="a")
            b.part(f"{v}B", "triode", "V+", "0", "0", model=m, half="b")
            b.part(f"{v}C", "heater", "0", "0", "0", model=m)
        return b.build()

    sim = Simulator(engine, lib)
    both = sim.op(stage("12AX7", "K-12AX7")).voltages
    assert both["p0"] == pytest.approx(sim.op(stage("12AX7")).voltages["p0"], rel=1e-6)
    assert both["p1"] == pytest.approx(sim.op(stage("K-12AX7")).voltages["p0"], rel=1e-6)
    assert abs(both["p0"] - both["p1"]) > 1.0  # two different tubes


def test_the_fit_skills_tool_takes_a_published_triode_card(
    engine: NativeNgspice, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """D-481: `.claude/skills/fit-model/tools/add_model.py` reads a Koren-form card as
    ngspice does (its `;` comments gone, the `+ PARAMS:` line joined, PWRS rewritten by
    `clean_card`) and measures it in its own node order, P G K, without a wrapper."""
    path = Path(__file__).parents[2] / ".claude" / "skills" / "fit-model" / "tools" / "add_model.py"
    spec = importlib.util.spec_from_file_location("add_model", path)
    assert spec is not None and spec.loader is not None
    tool = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(tool)
    fixture = Path(__file__).parents[1] / "fixtures" / "models" / "triodes_own.lib"
    (tmp_path / "specs.py").write_text(f"""SPECS = [{{
        "id": "AX7-koren", "type": "triode", "description": "a Koren-form test triode",
        "src": {str(fixture)!r}, "url": "tests/fixtures", "retrieved": "2026-12-09",
        "licence": "ours", "spice_name": "ACMEAX7", "pins": ["P", "G", "K"], "channels": 2,
        "extract": "subckt", "ratings": {{"heater_v": 6.3, "heater_i": 0.3}},
        "validation": [{{"quantity": "ia", "conditions": {{"va": 250, "vgk": -2}},
                         "datasheet": {{"typ": 1.2e-3, "tol": 0.6e-3,
                                       "source": "a 12AX7 sheet's typical"}}}}],
    }}]
""")
    (tmp_path / "models").mkdir()
    monkeypatch.setattr(tool, "ROOT", tmp_path / "models")
    monkeypatch.setattr("sys.argv", ["add_model.py", str(tmp_path / "specs.py"), "AX7-koren"])
    tool.main()
    card = (tmp_path / "models" / "triode" / "AX7-koren.lib").read_text()
    assert ".SUBCKT ACMEAX7 1 2 3 PARAMS: MU=96" in card and ";" not in card.split("\n", 2)[2]
    assert "(sgn(V(7))*pwr(V(7),EX))" in card
    record = json.loads((tmp_path / "models" / "triode" / "AX7-koren.json").read_text())
    assert 0.5e-3 < record["validation"][0]["simulated"] < 2e-3


# D-501: transistors (a Darlington too), OTAs and CMOS inverters from a .subckt
SUBCKTS = (Path(__file__).parents[1] / "fixtures" / "models" / "subckts_own.lib").read_text()
MODELS = Path(__file__).parents[2] / "library" / "models"


def test_a_wrapped_transistor_measures_as_its_card_and_refuses_a_wrong_order(
    engine: NativeNgspice,
) -> None:
    """D-501: Zetex's style, one Q in a .subckt, measures as its card added plainly; every
    wrong order of its three nodes is refused (the base astray gains under 5 or can't be
    held at 1 mA; collector and emitter swapped gains less than turned round); a PNP
    Darlington checks, its readings plausible; a circuit with it runs, its currents read
    through the meters."""
    measure = engine_measure(engine)
    added = make_model(SUBCKTS, "AC109_ZX", "bjt", "AC109-kicad", "z.lib", LIBRARY, measure)
    assert all(c["plausible"] for c in added.checks)
    card = next(ln for ln in SUBCKTS.splitlines() if ln.startswith(".MODEL AC109 "))
    plain = make_model(card + "\n", "AC109", "bjt", "AC109-card", "z.lib", LIBRARY, measure)
    wrapped = {c["quantity"]: c["value"] for c in added.checks}
    for c in plain.checks:
        assert wrapped[c["quantity"]] == pytest.approx(c["value"], rel=1e-3, abs=1e-9)
    for order in itertools.permutations("CBE"):
        if order == ("C", "B", "E"):
            continue
        with pytest.raises(ModelError, match=r"pin order (is probably|may be) wrong"):
            make_model(SUBCKTS, "AC109_ZX", "bjt", "A", "z.lib", LIBRARY, measure, list(order))
    darl = make_model(SUBCKTS, "ACME125", "bjt", "A125", "d.lib", LIBRARY, measure)
    got = {c["quantity"]: c["value"] for c in darl.checks}
    assert darl.model.polarity == "p" and all(c["plausible"] for c in darl.checks)
    # at 1 mA its 150 Ω holds the output transistor off: one transistor's gain over its
    # base resistor's load (a TIP125's card reads 15); the tester's few µA don't turn it on
    assert 10 < got["hfe"] < 30 and got["tester_hfe"] < 1
    lib = ModelLibrary({**{i: LIBRARY.get(i) for i in LIBRARY.ids()}, "AC109-kicad": added.model})
    b = (
        CircuitBuilder("stage").part("V1", "vsource", "vc", "0", value=9)
        .part("R1", "resistor", "vc", "c", value=1e3).part("R2", "resistor", "vc", "b", value=2e6)
        .part("Q1", "bjt", "c", "b", "0", model="AC109-kicad")
    )  # fmt: skip
    op = Simulator(engine, lib).op(b.build())
    assert op.currents["Q1.ic"] / op.currents["Q1.ib"] == pytest.approx(wrapped["hfe"], rel=0.25)


def test_our_own_ota_and_inverter_cards_added_as_a_users_measure_as_ours(
    engine: NativeNgspice,
) -> None:
    """D-501: our CA3080 and CD4049UB subcircuits, added from their files as a user's
    would be, read what our records do; the CA3080 with its inputs swapped is refused."""
    measure = engine_measure(engine)
    chips = (("ota", "CA3080", "CA3080"), ("inverter", "CD4049UB", "CD4049UB_INV"))
    for kind, stock, card in chips:
        text = (MODELS / kind / f"{stock}.lib").read_text()
        added = make_model(text, card, kind, f"{stock}-mine", "ours.lib", LIBRARY, measure)
        assert all(c["plausible"] for c in added.checks), added.checks
        ours = {(v.quantity, tuple(v.conditions.items())): v.simulated
                for v in LIBRARY.get(stock).info.validation}  # fmt: skip
        for check, (quantity, at, _range) in zip(added.checks, CHECKS[kind], strict=True):
            if (quantity, tuple(at.items())) in ours:
                assert check["value"] == pytest.approx(
                    ours[(quantity, tuple(at.items()))], rel=0.01
                )
    text = (MODELS / "ota" / "CA3080.lib").read_text()
    with pytest.raises(ModelError, match="flows the other way"):
        make_model(text, "CA3080", "ota", "X", "ours.lib", LIBRARY, measure,
                   ["-", "+", "out", "iabc", "V+", "V-"])  # fmt: skip
