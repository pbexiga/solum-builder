"""What kind of pedal a circuit measures as (D-530): the *Detected* type offered to the
person, who keeps it or changes it. A label only; nothing in the simulation goes by it.

It goes by the output's gain and harmonics as a guitar gets louder, the knobs as drawn,
never by names. Compressors and boosts stand well apart. Overdrive, distortion and fuzz
overlap: they're told by how soon the harmonics come, a guess.
"""

from collections.abc import Mapping
from dataclasses import dataclass

from solum.circuit.schema import AmpInput, Circuit, PedalType
from solum.simulate import Simulator

QUIET, SOFT, PLAYED = 0.02, 0.05, 0.3  # volts peak: a note dying away, a soft one, a usual one
SILENT_DB = -60.0  # nothing of the guitar comes out: not wired through yet, or turned right down
CLEAN_THD = 0.05  # below this at a usual level the pedal is clean
SQUASH_DB = 6.0  # a clean pedal losing this much gain from quiet to played compresses
FUZZ_QUIET_THD = 0.15  # as dirty as this on a dying note, or
FUZZ_PLAYED_THD = 0.45  # as this on a usual one: fuzz
DISTORTION_SOFT_THD = 0.10  # as dirty as this on a soft note: distortion, else overdrive


@dataclass(frozen=True)
class Reading:
    """The output at one input level."""

    gain_db: float
    thd: float  # 0-1


def guess_type(at: Mapping[float, Reading]) -> PedalType | None:
    """The type the readings at `QUIET`, `SOFT` and `PLAYED` look like; None when they don't
    say: silence, or a clean circuit that isn't louder (an EQ, a buffer)."""
    quiet, soft, played = at[QUIET], at[SOFT], at[PLAYED]
    if quiet.gain_db < SILENT_DB:
        return None
    if played.thd < CLEAN_THD:
        if quiet.gain_db - played.gain_db >= SQUASH_DB:
            return "compressor"
        return "boost" if played.gain_db > 0 else None
    if quiet.thd >= FUZZ_QUIET_THD or played.thd >= FUZZ_PLAYED_THD:
        return "fuzz"
    return "distortion" if soft.thd >= DISTORTION_SOFT_THD else "overdrive"


def detect_type(sim: Simulator, circuit: Circuit) -> PedalType | None:
    """The type `circuit` measures as at the amp, None with no amp drawn or when it can't
    be told. A circuit that won't run raises what the simulator does."""
    amp = next((p for p in circuit.parts if isinstance(p, AmpInput)), None)
    if amp is None:
        return None
    at = {}
    for level in (QUIET, SOFT, PLAYED):
        (stats,) = sim.tran(circuit, [f"{amp.ref}.in"], level).stats.values()
        at[level] = Reading(stats.gain_db, stats.clipping.thd)
    return guess_type(at)
