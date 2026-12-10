"""A triode stage on its load lines (V3, D-428), pure: where its swing stops, and the grid
voltages its plate curves are drawn at.

A triode's plate current Ia falls as its grid goes below its cathode and rises with its
plate-to-cathode voltage Va. What it drives is a **load line** on the plate curves (Ia
against Va): the DC load line through the bias point with a slope of minus one over the
DC resistance the plate and cathode see (the plate and cathode resistors, Ra + Rk), and
the AC load line through the same point with the resistance they see at the tone (Ra in
parallel with the next stage's grid leak, plus Rk when it isn't bypassed): Valve
Wizard's method, and every tube calculator's.

The signal moves the stage along its AC load line. Its plate rises until the current
stops (**cut-off**) and falls until the grid reaches the cathode, where grid current
flows and clamps whatever drives it (**grid current**; the plate has bottomed out on the
zero-grid curve, the triode's own saturation). A cathode follower is the same line read at
its cathode, the other way up.
"""

import math
from collections.abc import Sequence

import numpy as np
import numpy.typing as npt

from solum.stages import rail_room

Array = npt.NDArray[np.float64]

# the plate curves: about this many grid curves, at a step from `NICE_STEPS`
GRID_CURVES = 8
NICE_STEPS = (0.05, 0.1, 0.2, 0.25, 0.5, 1.0, 2.0, 2.5, 5.0, 10.0, 20.0)
# a grid voltage this far down cuts the tube off at the top of the load line: its plate
# current is under this fraction of the zero-grid curve's there
CUTOFF_FRACTION = 0.02
LIMITS = ("cut-off", "grid current")  # what stops a plate's swing up and down
TRIODE_GRID_LOW = 8.0  # a triode's cut-off is looked for down to Va / this (and 2 V) below K


def grid_steps(cutoff: float, bias: float) -> list[float]:
    """The grid voltages (relative to the cathode) the plate curves are drawn at: 0 V and
    down in a round step (`NICE_STEPS`, about `GRID_CURVES` curves) to `cutoff` (where the
    tube stops conducting at the top of its load line) or past the bias, whichever is
    lower. A 12AX7 on 250 V: 0, −0.5 … −3.5 V."""
    low = min(cutoff, bias, -0.05)
    step = next((s for s in NICE_STEPS if s * GRID_CURVES >= -low), NICE_STEPS[-1])
    count = math.ceil(-low / step - 1e-9)
    return [round(-k * step, 6) for k in range(count + 1)]


def plate_axis(volts: float) -> float:
    """The plate curves' plate-voltage axis: from 0 to a round number at or above `volts`
    (1, 1.5, 2, 3, 5 or 7.5 times a power of ten), at least 1 V."""
    volts = max(volts, 1.0)
    decade = 10.0 ** math.floor(math.log10(volts))
    return next(m * decade for m in (1.0, 1.5, 2.0, 3.0, 5.0, 7.5, 10.0) if m * decade >= volts)


def cutoff_grid(grid: npt.ArrayLike, ia: npt.ArrayLike) -> float:
    """The grid voltage at which a transfer curve (plate current against grid voltage,
    grid ascending to 0 V) falls under `CUTOFF_FRACTION` of its zero-grid current."""
    g, i = np.asarray(grid, dtype=np.float64), np.asarray(ia, dtype=np.float64)
    top = float(np.interp(0.0, g, i))
    on = np.nonzero(i >= CUTOFF_FRACTION * top)[0]
    return float(g[on[0]]) if len(on) else float(g[-1])


def zero_grid_current(va0: float, ia0: float, ohms: float, va: Array, ia: Array) -> float:
    """The plate current where a load line through the bias point (`va0`, `ia0`) with a
    slope of −1/`ohms` meets the zero-grid curve (`va`, `ia`: plate current against plate
    voltage with the grid at the cathode, `va` ascending): as far as the current can rise
    before the grid conducts. `ia0` when the grid is there already."""
    if ohms <= 0:  # nothing in the plate or cathode: the line is upright
        return max(float(np.interp(va0, va, ia)), ia0)
    gap = ia - (ia0 + (va0 - va) / ohms)  # the curve over the line: rises with va
    over = np.nonzero(gap >= 0)[0]
    if not len(over) or va[over[0]] >= va0:  # the grid conducts at the bias point already
        return ia0
    k = int(over[0])
    if k == 0:
        return float(ia0 + (va0 - va[0]) / ohms)
    t = gap[k - 1] / (gap[k - 1] - gap[k])
    crossing = float(va[k - 1] + t * (va[k] - va[k - 1]))
    return ia0 + (va0 - crossing) / ohms


def triode_room(
    out: float, ia0: float, ia_max: float, ohms: float, follower: bool, rails: Sequence[float]
) -> tuple[float, float]:
    """A triode stage's room to swing (up, down), in volts at the terminal the signal
    leaves from (`out`: the plate, or the cathode of a follower), along its AC load line:
    the current falls to nothing one way (cut-off) and rises to `ia_max` the other
    (`zero_grid_current`: grid current), the terminal moving `ohms` volts an amp (what it
    sees at the tone). At the plate, less current is up; at a follower's cathode, down. A
    rail stops it first if it's nearer."""
    less = max(ia0, 0.0) * ohms
    more = max(ia_max - ia0, 0.0) * ohms
    up, down = (more, less) if follower else (less, more)
    above, below = rail_room(rails, out, 1), rail_room(rails, out, -1)
    return (
        up if above is None else min(up, above),
        down if below is None else min(down, below),
    )


def limit_names(follower: bool) -> tuple[str, str]:
    """What stops the swing (up, down): a plate's cut-off up and grid current down, a
    cathode follower's the other way round."""
    return (LIMITS[1], LIMITS[0]) if follower else LIMITS
