"""The type a circuit's readings look like (D-530), pure."""

import pytest

from solum.pedal_type import PLAYED, QUIET, SOFT, Reading, guess_type


@pytest.mark.parametrize(
    ("gains", "thds", "kind"),
    [
        ((10.3, 10.0, -4.4), (0.0, 0.002, 0.031), "compressor"),  # quieter as it's hit harder
        ((12.7, 12.7, 12.6), (0.001, 0.003, 0.026), "boost"),
        ((13.8, 13.0, 4.9), (0.004, 0.035, 0.17), "overdrive"),
        ((28.1, 22.2, 7.3), (0.10, 0.26, 0.41), "distortion"),
        ((29.9, 22.1, 6.7), (0.22, 0.23, 0.26), "fuzz"),  # dirty on the quietest note
        ((40.5, 28.4, 3.4), (0.03, 0.27, 0.48), "fuzz"),  # a square wave on a usual one
        ((-6.0, -6.0, -6.0), (0.0, 0.0, 0.0), None),  # clean and no louder: can't be told
        ((-280.0, -290.0, -300.0), (0.9, 0.9, 0.0), None),  # silence: its harmonics are noise
    ],
)
def test_the_type_a_pedals_readings_look_like(
    gains: tuple[float, ...], thds: tuple[float, ...], kind: str | None
) -> None:
    levels = (QUIET, SOFT, PLAYED)
    at = {v: Reading(g, t) for v, g, t in zip(levels, gains, thds, strict=True)}
    assert guess_type(at) == kind
