"""Every rule against its own fixtures: it fires on each `bad` circuit (on the parts named
in `expect`, if any) and stays quiet on each `good` one (D-013, D-077)."""

import pytest

from solum.circuit.schema import Circuit
from solum.rules.checks import CHECKS
from solum.rules.rule import RuleBook
from solum.rules.run import Checker, Problem, rule_book
from solum.simulate import Simulator
from tests.rules.conftest import LIBRARY, fixture_circuit, fixture_problems

BOOK = rule_book(LIBRARY)
CASES = [
    pytest.param(rule.id, kind, i, id=f"{rule.id}-{kind}{i}")
    for rule in BOOK.rules
    for kind in ("bad", "good")
    for i in range(len(getattr(rule.fixtures, kind)))
]


@pytest.mark.parametrize(("rule_id", "kind", "index"), CASES)
def test_rule_fixture(
    rule_id: str, kind: str, index: int, checker: Checker, sim: Simulator
) -> None:
    rule = BOOK.get(rule_id)
    spec = getattr(rule.fixtures, kind)[index]
    found = [p for p in fixture_problems(spec, checker, sim) if p.rule == rule_id]
    if kind == "good":
        assert not found, f"{rule_id} fired on a good fixture: {[p.message for p in found]}"
        return
    assert found, f"{rule_id} didn't fire on bad fixture {index}"
    for ref in spec.get("expect", []):
        assert any(ref in p.refs for p in found), f"{rule_id} didn't name {ref}"
    for p in found:  # every text filled in, nothing left in braces
        for text in (p.title, p.message, p.why, p.fix):
            assert "{" not in text and text.strip()


def test_every_check_has_a_rule(book: RuleBook) -> None:
    assert sorted(CHECKS) == sorted(r.check for r in book.rules)


def test_target_size_of_the_rule_book(book: RuleBook) -> None:
    # SPEC §4: about 35-40 for v1; Phase 8 power rules (D-093); part-not-simulated (D-165);
    # the build checks (D-203); model-missing (D-288); a triode cut off or drawing grid
    # current (D-428); the tube's rules and ratings (V4); a boost's inductor (D-448)
    assert 35 <= len(book.rules) <= 90


def test_a_board_rule_looks_at_the_board_showing_and_names_it(
    book: RuleBook, checker: Checker, sim: Simulator
) -> None:
    """D-478: `strips-too-close` on the board showing (none said: the one to build), each
    message saying which board once there are several; one board, no name."""
    rule = book.get("strips-too-close")
    bad, good = rule.fixtures.bad[0], rule.fixtures.good[0]
    two = {**bad, "boards": [{"name": "A", "layout": good["boards"][0]["layout"]},
                             {"name": "B", "layout": bad["boards"][0]["layout"]}]}  # fmt: skip
    circuit = fixture_circuit(two)

    def close(showing: str | None) -> list[str]:
        found = checker.check(circuit, sim, showing)[0]
        return [p.message for p in found if p.rule == "strips-too-close"]

    assert close(None) == [] and close("A") == []
    assert close("B") and all(m.startswith("Board B: ") for m in close("B"))
    built = fixture_circuit({**two, "build": "B"})
    found = [p.message for p in checker.check(built, sim)[0] if p.rule == "strips-too-close"]
    assert found and all(m.startswith("Board B (Build): ") for m in found)
    alone = [p.message for p in fixture_problems(bad, checker, sim) if p.rule == "strips-too-close"]
    assert alone and not alone[0].startswith("Board")


def test_a_valvecaster_on_a_card_checked_at_250_v_warns_once_for_its_tube(
    book: RuleBook, checker: Checker, sim: Simulator
) -> None:
    """T3's *Accept when* (D-485): the Valvecaster's one 12AU7 at 9 V, on a card known only
    from 250 V, warns once naming both sections' plates; on our own 12AU7 it's silent."""
    ours = fixture_circuit({"starter": "valvecaster"})
    tubes = {"triode", "heater"}
    added = ours.model_copy(update={"parts": [
        p.model_copy(update={"model": "TESTTRIODE"}) if p.type in tubes else p
        for p in ours.parts]})  # fmt: skip

    def below(circuit: Circuit) -> list[Problem]:
        return [p for p in checker.check(circuit, sim)[0] if p.rule == "triode-below-model"]

    assert below(ours) == []
    found = below(added)
    assert len(found) == 1 and set(found[0].refs) == {"V1A", "V1B"}
    assert "V1A's plate sits at" in found[0].message and "V1B's at" in found[0].message
    assert "only known to hold from 250 V" in found[0].message
