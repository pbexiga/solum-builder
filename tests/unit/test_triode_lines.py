"""A triode stage on its load lines (D-428): where its swing stops, and the grid voltages
its plate curves are drawn at. Pure; the numbers worked by hand."""

import numpy as np
import pytest

from solum.analysis.triode import (
    cutoff_grid,
    grid_steps,
    limit_names,
    plate_axis,
    triode_room,
    zero_grid_current,
)

# a made-up zero-grid curve that's a straight line: 1 mA at 10 V
VA = np.linspace(0.0, 20.0, 2001)
ZERO = VA / 10e3


def test_grid_steps_are_round_and_reach_cut_off_or_past_the_bias() -> None:
    # a 12AX7 on 250 V cuts off near -3.2 V: 0.5 V steps (0.25 would need 13 curves)
    assert grid_steps(-3.2, -1.5) == [0.0, -0.5, -1.0, -1.5, -2.0, -2.5, -3.0, -3.5]
    # a starved stage: cut-off at -0.15 V, but the bias at -0.5 V must be on the plot
    assert grid_steps(-0.15, -0.5) == [0.0, -0.1, -0.2, -0.3, -0.4, -0.5]
    assert grid_steps(0.0, 0.1) == [0.0, -0.05]  # at least one curve below the cathode


def test_the_plate_axis_ends_on_a_round_number() -> None:
    assert plate_axis(9.26) == pytest.approx(10.0)
    assert plate_axis(12.0) == pytest.approx(15.0)
    assert plate_axis(260.0) == pytest.approx(300.0)
    assert plate_axis(0.2) == pytest.approx(1.0)
    assert plate_axis(10.0) == pytest.approx(10.0)


def test_cut_off_is_where_the_current_falls_under_two_percent_of_the_zero_grid_current() -> None:
    assert cutoff_grid([-3.0, -2.0, -1.0, 0.0], [0.0, 0.01, 0.5, 1.0]) == pytest.approx(-1.0)
    assert cutoff_grid([-3.0, -2.0, -1.0, 0.0], [0.03, 0.1, 0.5, 1.0]) == pytest.approx(-3.0)


def test_grid_current_starts_where_the_load_line_meets_the_zero_grid_curve() -> None:
    """Bias 8 V, 0.4 mA, a 10k load line: 0.4 mA + (8 - Va)/10k = Va/10k at Va = 6 V, so
    the current can rise to 0.6 mA."""
    assert zero_grid_current(8.0, 0.4e-3, 10e3, VA, ZERO) == pytest.approx(0.6e-3, rel=1e-3)
    # nothing in the plate or cathode: the line is upright, so the curve at 8 V, 0.8 mA
    assert zero_grid_current(8.0, 0.4e-3, 0.0, VA, ZERO) == pytest.approx(0.8e-3)
    # the grid at or above the cathode already (1 mA where the zero-grid curve has 0.8)
    assert zero_grid_current(8.0, 1e-3, 10e3, VA, ZERO) == pytest.approx(1e-3)


def test_a_plate_swings_up_to_cut_off_and_down_to_grid_current() -> None:
    """The starved 12AX7 stage (tube-stage.json): 27 µA, the plate seeing 83.3k at 1 kHz
    (100k ∥ 500k), grid current from 120 µA: up 27 µA × 83.3k = 2.25 V, down
    93 µA × 83.3k = 7.75 V; the 12 V rail is further both ways."""
    up, down = triode_room(9.26, 27e-6, 120e-6, 83.3e3, False, [0.0, 12.0])
    assert up == pytest.approx(2.249, abs=1e-3)
    assert down == pytest.approx(7.747, abs=1e-3)
    # a cathode follower: more current lifts its cathode, so up is grid current
    up, down = triode_room(6.0, 27e-6, 120e-6, 10e3, True, [0.0, 12.0])
    assert (up, down) == pytest.approx((0.93, 0.27))
    # a rail nearer than cut-off stops it first
    assert triode_room(11.0, 1e-3, 2e-3, 100e3, False, [0.0, 12.0])[0] == pytest.approx(1.0)


def test_limit_names() -> None:
    assert limit_names(False) == ("cut-off", "grid current")
    assert limit_names(True) == ("grid current", "cut-off")
