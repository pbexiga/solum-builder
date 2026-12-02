"""Enclosure sizes and a board on each one's floor (D-440)."""

import pytest

from solum.circuit.enclosures import SIZES, fit


def box(name: str):  # type: ignore[no-untyped-def]
    return next(b for b in SIZES if b.name == name)


def test_the_sizes_are_the_makers_drawings() -> None:
    """Read off Hammond's drawings and Tayda's 125B drawing (data/spec-sheets)."""
    assert [b.name for b in SIZES] == ["1590A", "1590B", "125B", "1590N1", "1590BB", "1590XX"]
    assert box("125B").outside == (122.1, 67.0, 39.3)
    assert box("125B").inside == (115.4, 60.3, 33.0)
    assert box("1590B").text == "112.4 × 60.5 × 31 mm"
    assert box("1590B").inside_text == "107.05 × 55.45 × 27 mm"
    for b in SIZES:  # inside is smaller every way
        assert all(i < o for i, o in zip(b.inside, b.outside, strict=True)), b.name


def test_a_board_on_the_floor_by_hand() -> None:
    """A TS808-sized board, 25 x 16 holes = 63.5 x 40.6 mm: a 125B's floor (115.4 x 60.3)
    leaves 51.9 and 19.7 mm; a 1590A's (87.8 x 33.7) is too narrow either way round, by
    6.9 mm as it is (40.6 against 33.7), by 29.8 turned, so it stays as it is."""
    roomy = fit(box("125B"), 63.5, 40.64)
    assert roomy.fits and not roomy.turned
    assert (roomy.along, roomy.across) == pytest.approx((51.9, 19.66))
    tight = fit(box("1590A"), 63.5, 40.64)
    assert not tight.fits and not tight.turned
    assert tight.across == pytest.approx(-6.94)


def test_a_long_narrow_board_turns_to_fit() -> None:
    """A 30 x 100 mm board (strips across the box) fits a 1590B (107.05 x 55.45) only
    turned: 7.05 mm spare along, 25.45 across."""
    f = fit(box("1590B"), 30.0, 100.0)
    assert f.fits and f.turned
    assert (f.along, f.across) == pytest.approx((7.05, 25.45))
