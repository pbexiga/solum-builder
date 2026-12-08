"""*Build a full layout* (D-399): the search from Start a board's base, made smaller,
wired and checked; the same board for the same seeds; the On / Off choices kept."""

import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from solum.circuit.build import CircuitBuilder
from solum.circuit.io import circuit_to_dict, load_circuit
from solum.circuit.schema import Circuit
from solum.guides import footprint_table
from solum.models import load_models
from solum.stripboard.board import Hole, Layout, layout_from_data
from solum.stripboard.check import check_layout, joined_groups, read_layout
from solum.stripboard.compact import (
    CompactError,
    Found,
    State,
    _clear_beside,
    _Links,
    _row,
    _trim,
    best_of,
    close,
    far_apart,
    finish,
    problem,
    search,
    start_pos,
)
from solum.stripboard.footprints import board_parts
from solum.stripboard.start import shapes
from solum.yamlio import load_yaml
from tests.jig import one_board

REPO = Path(__file__).resolve().parents[2]
LIBRARY = REPO / "library"
MODELS = load_models([LIBRARY / "models"])
TABLE = footprint_table(LIBRARY)
RANGEMASTER = load_circuit(LIBRARY / "starters" / "dallas-rangemaster.json")
FUZZ_FACE = load_circuit(LIBRARY / "starters" / "fuzz-face.json")
TS808 = load_circuit(LIBRARY / "starters" / "ts808.json")
GOOD: dict[str, Any] = load_yaml(REPO / "tests" / "fixtures" / "stripboard" / "rangemaster.yaml")


def built(circuit: Circuit, steps: int, seeds: range, layout: Layout | None = None,
          volts: dict[str, float] | None = None) -> tuple[Layout, Found | None]:  # fmt: skip
    pb = problem(layout, circuit, MODELS, TABLE, volts=volts)
    best = best_of(search(pb, steps, seed) for seed in seeds)
    return finish(pb, best, MODELS, TABLE).layout, best


@pytest.mark.parametrize(("circuit", "steps", "most"),
                         [(RANGEMASTER, 5000, 56), (FUZZ_FACE, 20_000, 77)])  # fmt: skip
def test_a_small_circuit_comes_out_small_and_checked(
    circuit: Circuit, steps: int, most: int
) -> None:
    """Rangemaster 6×8 and Fuzz Face 8×7 in the P6h1 spike (CP-SAT: 40 and 48 holes);
    Start a board's base is 10×9 and 18×9. When needed (the default), nothing stands that
    could lie flat (D-403), so the Fuzz Face takes 11×7 in these few steps."""
    board, best = built(circuit, steps, range(1, 3))
    assert best is not None and best.key[:2] == (0, 0)  # nothing far apart, no part standing
    assert board.columns * board.strips <= most
    assert (board.columns, board.strips) == (best.columns, best.strips)
    assert check_layout(board, circuit, MODELS, TABLE).ok


def test_the_same_seeds_give_the_same_board_and_other_seeds_another() -> None:
    first, _ = built(TS808, 2000, range(1, 2))
    assert first == built(TS808, 2000, range(1, 2))[0]
    other, _ = built(TS808, 2000, range(2, 3))
    assert other != first
    for board in (first, other):
        assert check_layout(board, TS808, MODELS, TABLE).ok


def test_the_on_off_choices_and_the_notes_are_kept_and_the_board_replaced() -> None:
    data = {**GOOD, "parts": {k: v for k, v in GOOD["parts"].items() if k != "R2"},
            "where": {"R2": "off-board"}, "notes": [{"text": "Mind the bias"}]}  # fmt: skip
    plain = json.loads(json.dumps(data))  # the YAML's leg names are numbers
    circuit = Circuit.model_validate({**circuit_to_dict(RANGEMASTER), **one_board(plain)})
    old = layout_from_data(data)
    board, _ = built(circuit, 3000, range(1, 2), old)
    assert board.where == old.where and board.notes == old.notes
    assert "R2" not in {p.ref for p in board.parts} and "R2" in dict(board.spots)
    assert check_layout(board, circuit, MODELS, TABLE).ok


def test_nothing_better_than_the_base_gives_the_base_back() -> None:
    pb = problem(None, RANGEMASTER, MODELS, TABLE)
    done = finish(pb, None, MODELS, TABLE)
    assert done.fell_back and done.layout == pb.base


def test_stopping_early_keeps_the_best_so_far() -> None:
    """None while every board seen had a problem."""
    pb = problem(None, TS808, MODELS, TABLE)
    asked: list[int] = []

    def going(step: int, best: Found | None) -> bool:
        asked.append(step)
        return step < 512

    best = search(pb, 100_000, 1, going)
    assert asked == [0, 256, 512, 512]  # told the steps done at the end
    assert best is None or best.columns * best.strips < pb.base.columns * pb.base.strips


def test_a_strip_s_pieces_cuts_and_shorts() -> None:
    """Nets 1, 1, 2 at columns 0, 2, 5: one cut in the gap's middle (3 or 4: the middle of
    two is the second); a no-connect (-1) shares any strip; 2 and 3 side by side: a short."""
    row = _row({0: 1, 2: 1, 5: 2, 7: -1, 9: 2})
    assert row.cuts == (4,) and row.shorts == 0
    assert [(n, lo, hi) for n, lo, hi in row.pieces][1] == (2, 5, 10**6)
    assert _row({0: 2, 1: 3}).shorts == 1


def test_parts_can_t_be_moved_onto_each_other() -> None:
    pb = problem(None, RANGEMASTER, MODELS, TABLE)
    st = State(pb, start_pos(pb))
    taken: dict[Hole, str] = dict(st.occ)
    a, b = pb.refs[:2]
    _, x, y = st.pos[b]
    assert st.move({a: (st.pos[a][0], x, y)}) is None or a == b
    assert st.occ == taken  # refused: nothing changed


def test_a_board_whose_parts_share_a_hole_is_refused() -> None:
    pb = problem(None, RANGEMASTER, MODELS, TABLE)
    pos = start_pos(pb)
    a, b = pb.refs[:2]
    with pytest.raises(CompactError, match="share a hole"):
        State(pb, {**pos, a: (pos[a][0], pos[b][1], pos[b][2])})


def test_every_shape_adds_lying_along_a_strip_standing_and_a_trimmer_turned() -> None:
    board, _ = board_parts(RANGEMASTER, MODELS, TABLE)
    r1 = board["R1"]
    across, every = shapes(r1), shapes(r1, every=True, stand="last")
    assert len(every) == 2 * len(across) + 4  # along a strip too; standing, either way round
    assert all(not s.standing for s in across) and sum(s.standing for s in every) == 4
    assert not any(s.standing for s in shapes(r1, every=True))  # D-403: Never
    first = shapes(r1, stand="first")
    assert [s.standing for s in first] == [True, True] + [False] * len(across)  # Prefer
    assert [s.standing for s in shapes(r1, stand="last")][-2:] == [True, True]
    assert any({y for _, y in s.legs.values()} == {0} for s in every)
    assert all({x for x, _ in s.legs.values()} == {0} for s in across)
    mode = load_circuit(LIBRARY / "starters" / "tone-bender-mk2-mode.json")
    trimmer = board_parts(mode, MODELS, TABLE)[0]["TR1"]
    assert (len(shapes(trimmer)), len(shapes(trimmer, every=True))) == (4, 8)  # D-393


def test_a_board_of_one_part_is_laid_out() -> None:
    """The high-voltage module's block has only its input cap on the board (the module is
    off it): no second part to swap with. The search runs (it crashed on the swap); no
    board beats Start a board's 4 × 2, which has room for the module's wires, so that's
    the one given back, checked."""
    circuit = load_circuit(LIBRARY / "blocks" / "hv-supply-module-v1.json")
    board, _ = built(circuit, 500, range(1, 2))
    assert [p.ref for p in board.parts] == ["C1"]
    assert (board.columns, board.strips) == (4, 2)
    assert check_layout(board, circuit, MODELS, TABLE).ok


def test_far_apart_pairs_the_nets_more_than_150_v_apart() -> None:
    """D-450, as `strips-too-close` (D-449): HT 300 V from ground and 288 V from V+; `a`
    at 160 V is 160 V from ground but only 140 V from HT and 148 V from V+."""
    volts = {"HT": 300.0, "GND": 0.0, "V+": 12.0, "a": 160.0}
    assert far_apart(volts) == [("GND", "HT"), ("GND", "a"), ("HT", "V+")]
    assert far_apart({"V+": 9.0, "GND": 0.0}) == []


def test_a_high_voltage_piece_is_cut_short_beside_what_it_uses() -> None:
    """D-450: copper 0-10 on strip 3, used at columns 4-6: cuts at 3 and 7; with a hole
    kept for a pad, at 2 and 8; a hole that isn't free (a link crossing at 7) is passed."""
    for keep, cut_at, span in ((0, {(3, 3), (7, 3)}, (4, 6)), (1, {(2, 3), (8, 3)}, (3, 7))):
        seg, cuts = [5, 0, 10, 4, 6], set()
        _trim(seg, 3, lambda c, y: True, cuts, keep)
        assert cuts == cut_at and (seg[1], seg[2]) == span
    seg, cuts = [5, 0, 10, 4, 6], set()
    _trim(seg, 3, lambda c, y: c != 7, cuts, 0)
    assert cuts == {(3, 3), (8, 3)} and (seg[1], seg[2]) == (4, 7)


def test_a_piece_beside_a_high_voltage_run_is_cut_off_along_it() -> None:
    """D-450: HT runs 4-7. A piece used at 0-2 running on to 9 gets a cut at 3, beside the
    run's left end; one used at 9-12 from 2, a cut at 8; one used beside the run (5) is
    left (the warning stays); with 3 not free, the cut goes under the run's end (4)."""
    ht = [9, 4, 7, 4, 7]
    left, cuts = [1, 0, 9, 0, 2], set()
    _clear_beside(ht, left, 4, lambda c, y: True, cuts)
    assert cuts == {(3, 4)} and left[2] == 2
    right, cuts = [1, 2, 12, 9, 12], set()
    _clear_beside(ht, right, 4, lambda c, y: True, cuts)
    assert cuts == {(8, 4)} and right[1] == 9
    under, cuts = [1, 0, 9, 5, 5], set()
    _clear_beside(ht, under, 4, lambda c, y: True, cuts)
    assert cuts == set() and under[1:3] == [0, 9]
    left, cuts = [1, 0, 9, 0, 2], set()
    _clear_beside(ht, left, 4, lambda c, y: c != 3, cuts)
    assert cuts == {(4, 4)} and left[2] == 3


def test_lay_it_out_keeps_a_high_voltage_rail_a_hole_from_ground(
    circuit: Callable[..., CircuitBuilder],
) -> None:
    """D-450: a 250 V divider with a cap on each half (V+ 250, a 125, ground): V+ and
    ground are 250 V apart, and Start a board puts them on neighbouring strips. Laid out
    with its DC, they never are, and the board checks; its key ranks that first; no copper
    of no net is left beside V+ (cut away, D-453). Without its DC nothing is kept apart."""
    divider = (circuit().rail("V+", 250).part("R1", "resistor", "V+", "a", value="470k")
               .part("R2", "resistor", "a", "GND", value="470k")
               .part("C1", "capacitor", "V+", "GND", value="100n", kind="film")
               .part("C2", "capacitor", "a", "GND", value="100n", kind="film").build())  # fmt: skip
    volts = {"V+": 250.0, "a": 125.0, "GND": 0.0}
    pb = problem(None, divider, MODELS, TABLE, volts=volts)
    assert pb.apart and close(pb, pb.base, MODELS, TABLE) == 1
    board, best = built(divider, 3000, range(1, 3), volts=volts)
    assert best is not None and best.key[0] == 0
    assert close(pb, board, MODELS, TABLE) == 0
    assert check_layout(board, divider, MODELS, TABLE).ok
    assert not problem(None, divider, MODELS, TABLE).apart
    r = read_layout(board, divider, MODELS, TABLE)
    copper, _ = joined_groups(board)
    nets = {r.groups[t]: r.expected[t] for t in r.groups if t in r.expected}
    rail = [h for h, g in copper.items() if nets.get(g) == "V+"]
    beside = [(x, z) for x, y in rail for z in (y - 1, y + 1) if (x, z) in copper]
    assert all(copper[h] in nets for h in beside)  # no loose copper beside it (D-453)


def test_two_links_of_a_net_may_meet_in_a_hole_one_from_above_one_from_below() -> None:
    """D-451: net 1's link A1-A3 laid; another of net 1 from A3 down to A5 taps it (the
    board check takes two link ends alone in a hole); net 2 may not, nor another link of
    net 1 also from above (they'd share the column). Once tapped, A3 is full; A5, the
    second link's end, may be tapped in turn. A link passing, a leg or a cut still
    refuse an end; a link may pass over a cut (D-452)."""
    links = _Links(stops={(1, 4)}, mids=set(), cuts={(2, 2)})
    links.lay(1, 0, 0, 2)
    assert links.clear(1, 0, 2, 4)
    assert not links.clear(2, 0, 2, 4)
    assert not links.clear(1, 0, 1, 2)  # also from above
    links.lay(1, 0, 2, 4)
    assert not links.clear(1, 0, 2, 3) and links.clear(1, 0, 4, 6)  # A3 full; A5 taps on
    assert sorted(links.joins[1]) == [(0, 0, 2), (0, 2, 4)]
    assert not links.clear(1, 0, 1, 3)  # its ends on links passing
    assert not links.clear(1, 1, 2, 4) and not links.clear(1, 2, 0, 2)  # a leg, a cut
    assert links.clear(1, 2, 1, 3)  # over the cut at C3: fine (D-452)
