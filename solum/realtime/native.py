"""solum-engine (`engine/`, C++) through ctypes: volts in, volts out, a block at a time.

On x86-64 there are two builds: one for any processor and one for AVX2, about 2.5 times as
fast. The first is always safe to load, so it's loaded to ask which one to use.
"""

import ctypes
import sys
from collections.abc import Iterable, Sequence
from ctypes import POINTER, c_char_p, c_double, c_int, c_longlong, c_void_p
from dataclasses import dataclass
from functools import cache
from pathlib import Path

import numpy as np
from numpy.typing import NDArray

from solum.config import load_settings

WARP_TAPS = 32  # SOLUM_ENGINE_WARP_TAPS
LIGHT = -1  # SOLUM_ENGINE_LIGHT: light mode, as `oversampling` (D-1023)
LOW_LATENCY = -2  # SOLUM_ENGINE_LOW_LATENCY: normal mode with a tenth of the delay (D-1044)
PLAIN = "libsolum-engine"
FILES = {"x86-64-v3": "libsolum-engine-v3"}  # builds that aren't the plain one

Samples = NDArray[np.float64]


class RealtimeUnavailable(Exception):
    """The engine isn't installed, or can't be loaded. The message says what to do."""


class RealtimeError(ValueError):
    """The engine can't play this element list; the message is the engine's."""


class _Counts(ctypes.Structure):
    _fields_ = (
        ("samples", c_longlong),
        ("steps", c_longlong),
        ("finer", c_longlong),
        ("retried", c_longlong),
        ("unsolved", c_longlong),
        ("resets", c_longlong),
        ("mutes", c_longlong),
    )


@dataclass(frozen=True)
class Counts:
    """What the solver has done since the engine was made, at the engine's own rate."""

    samples: int
    steps: int
    finer: int  # hard samples taken in finer steps
    retried: int  # samples that ran out of steps and were solved again in stages
    unsolved: int  # samples that couldn't be solved: the circuit stood still for them
    resets: int  # times a run failed and went back to rest
    mutes: int  # times the output was muted for either of those two


_Doubles = POINTER(c_double)
_CREATE = (c_char_p, c_char_p, c_char_p, c_double, c_int)
_Ints = POINTER(c_int)
_FUNCTIONS: dict[str, tuple[object, tuple[object, ...]]] = {
    "version": (None, (_Ints, _Ints)),
    "build": (c_char_p, ()),
    "best_build": (c_char_p, ()),
    "source": (c_char_p, ()),
    "create": (c_void_p, _CREATE),
    "error": (c_char_p, (c_void_p,)),
    "destroy": (None, (c_void_p,)),
    "size": (None, (c_void_p, _Ints, _Ints)),
    "latency": (c_int, (c_void_p,)),
    "rest": (c_int, (c_void_p,)),
    "set_knobs": (c_int, (c_void_p, _Doubles)),
    "set_probes": (c_int, (c_void_p, _Ints, c_int)),
    "process": (None, (c_void_p, _Doubles, _Doubles, c_int)),
    "read_counts": (None, (c_void_p, POINTER(_Counts))),
    "muted": (c_int, (c_void_p,)),
    "trouble": (c_char_p, (c_void_p,)),
    "transfer": (c_int, (c_void_p, c_int, c_double, _Doubles, _Doubles)),
    "warp_create": (c_void_p, _CREATE),
    "warp_error": (c_char_p, (c_void_p,)),
    "warp_destroy": (None, (c_void_p,)),
    "warp_set_knobs": (c_int, (c_void_p, _Doubles)),
    "warp_design": (c_int, (c_void_p, c_int, _Doubles)),
    "set_warp": (c_int, (c_void_p, c_int, _Doubles)),
    "resampler_create": (c_void_p, (c_double, c_int)),
    "resampler_destroy": (None, (c_void_p,)),
    "resampler_latency": (c_int, (c_void_p,)),
    "resampler_up": (None, (c_void_p, _Doubles, _Doubles, c_int)),
    "resampler_down": (None, (c_void_p, _Doubles, _Doubles, c_int)),
}


class Library:
    """One loaded build of the engine."""

    def __init__(self, path: Path) -> None:
        try:
            lib = ctypes.CDLL(str(path))
        except OSError as err:
            raise RealtimeUnavailable(f"Couldn't load the live engine from {path}: {err}") from err
        for name, (result, arguments) in _FUNCTIONS.items():
            function = getattr(lib, f"solum_engine_{name}", None)
            if function is None:
                raise RealtimeUnavailable(
                    f"The live engine at {path} is an older one than this Solum Builder needs. "
                    "Build it again (engine/README.md)."
                )
            function.restype, function.argtypes = result, arguments
            setattr(self, name, function)
        major, minor = c_int(), c_int()
        lib.solum_engine_version(major, minor)
        self.version = f"{major.value}.{minor.value}"
        self.build_name: str = lib.solum_engine_build().decode()
        self.best_build_name: str = lib.solum_engine_best_build().decode()
        # the checksum of engine/ it was built from (engine/build.sh)
        self.source_checksum: str = lib.solum_engine_source().decode()

    def __getattr__(self, name: str) -> "ctypes._NamedFuncPointer":
        raise AttributeError(name)  # only for the type checker: the functions are set above


def load_library(folder: str | None = None, build: str | None = None) -> Library:
    """The engine in `folder` (default: the settings'), in the fastest build this processor
    runs, or the one asked for by name."""
    folder = folder or load_settings().engine_dir
    if folder is None:
        raise RealtimeUnavailable(
            "The live engine isn't installed. Use the Docker image or the Mac app, or build it "
            "(engine/README.md) and set SOLUM_ENGINE_DIR to the folder its libraries are in."
        )
    return _load(folder, build)


@cache
def _load(folder: str, build: str | None) -> Library:
    suffix = ".dylib" if sys.platform == "darwin" else ".so"
    plain = Library(Path(folder) / (PLAIN + suffix))
    wanted = build or plain.best_build_name
    if wanted == plain.build_name:
        return plain
    if wanted not in FILES:
        raise RealtimeUnavailable(f"There is no {wanted} build of the live engine.")
    return Library(Path(folder) / (FILES[wanted] + suffix))


def _pointer(values: Samples) -> "ctypes._Pointer[c_double]":
    return values.ctypes.data_as(_Doubles)


def _doubles(values: Iterable[float] | Samples) -> Samples:
    return np.ascontiguousarray(values, dtype=np.float64)


class Resampler:
    """The engine's oversampling by itself, for circuits in a row that share one: `up` to twice the
    rate, engines made at that rate, and `down` (D-1046). `oversampling`: 0 or `LOW_LATENCY`."""

    def __init__(self, rate: float, oversampling: int = 0, library: Library | None = None) -> None:
        self._lib = library or load_library()
        self._handle: int | None = self._lib.resampler_create(rate, oversampling)
        if self._handle is None:
            raise RealtimeError("it goes from 44100 samples a second or more, in 0 or LOW_LATENCY")
        self.latency: int = self._lib.resampler_latency(self._handle)

    def up(self, volts: Samples) -> Samples:
        x = _doubles(volts)
        out = np.empty(2 * len(x))
        self._lib.resampler_up(self._handle, _pointer(x), _pointer(out), len(x))
        return out

    def down(self, volts: Samples) -> Samples:
        """An even number of samples."""
        x = _doubles(volts)
        out = np.empty(len(x) // 2)
        self._lib.resampler_down(self._handle, _pointer(x), _pointer(out), len(out))
        return out

    def __del__(self) -> None:
        if getattr(self, "_handle", None) is not None:
            self._lib.resampler_destroy(self._handle)


class RealtimeEngine:
    """One circuit, playing. `elements` is the element list (engine/README.md), `probes` the
    nodes that may be heard (all of them until `set_probes`), `knobs` the names of the resistors
    that will change."""

    def __init__(
        self,
        elements: str,
        probes: Sequence[str],
        rate: float,
        knobs: Sequence[str] = (),
        oversampling: int = 0,
        library: Library | None = None,
    ) -> None:
        self._lib = library or load_library()
        self._handle: int | None = None
        self._warp: int | None = None
        self._made_from = (
            elements.encode(), " ".join(probes).encode(), " ".join(knobs).encode(),
            float(rate), oversampling,
        )  # fmt: skip
        self.probes, self.knobs = tuple(probes), tuple(knobs)
        self.heard = self.probes
        self.build = self._lib.build_name
        self._handle = self._lib.create(*self._made_from)
        self._refuse(self._lib.error(self._handle))
        states, ports = c_int(), c_int()
        self._lib.size(self._handle, states, ports)
        self.states, self.ports = states.value, ports.value
        self.latency: int = self._lib.latency(self._handle)

    @staticmethod
    def _refuse(error: bytes) -> None:
        if error:
            raise RealtimeError(error.decode())

    def rest(self) -> bool:
        """Go to the operating point: do it before the first block. False if it wasn't found."""
        return bool(self._lib.rest(self._handle) == 0)

    def set_knobs(self, ohms: Sequence[float]) -> None:
        """The ohms of every resistor in `knobs`, heard from the next block."""
        if self._lib.set_knobs(self._handle, _pointer(self._knob_ohms(ohms))):
            raise RealtimeError("a knob's resistance must be above 0")

    def set_probes(self, heard: Sequence[str]) -> None:
        """Which of `probes` are heard, in the order of `process`'s columns, from the next block
        on: the circuit plays on undisturbed."""
        which = [self._place(p) for p in heard]
        if self._lib.set_probes(self._handle, (c_int * len(which))(*which), len(which)):
            raise RealtimeError("name at least one probe, and none twice")
        self.heard = tuple(heard)

    def _place(self, probe: str) -> int:
        if probe not in self.probes:
            raise RealtimeError(f"there is no probe {probe}")
        return self.probes.index(probe)

    def process(self, volts: Sequence[float] | Samples) -> Samples:
        """The volts of the probes heard for these input volts: a row a sample, a column a probe."""
        x = _doubles(volts)
        out = np.empty((len(x), len(self.heard)))
        self._lib.process(self._handle, _pointer(x), _pointer(out), len(x))
        return out

    def transfer(self, hertz: Iterable[float], probe: int = 0) -> NDArray[np.complex128]:
        """What a small signal hears from the input to a probe that is heard (its place in
        `probes`), at the present point."""
        re, im, heard = c_double(), c_double(), []
        for f in hertz:
            if self._lib.transfer(self._handle, probe, f, re, im):
                raise RealtimeError(f"there is no probe {probe}, or it isn't heard")
            heard.append(complex(re.value, im.value))
        return np.array(heard, dtype=np.complex128)

    def design_warp(self, ohms: Sequence[float] = ()) -> Samples:
        """The filters that put right what a finite rate does to the treble, a row for each probe
        heard, for these knobs (`ohms` as for `set_knobs`). Takes milliseconds a probe; hand them
        to `set_warp`."""
        if self._warp is None:
            self._warp = self._lib.warp_create(*self._made_from)
            self._refuse(self._lib.warp_error(self._warp))
        if self._lib.warp_set_knobs(self._warp, _pointer(self._knob_ohms(ohms))):
            raise RealtimeError("a knob's resistance must be above 0")
        taps = np.empty((len(self.heard), WARP_TAPS))
        for probe, row in zip(self.heard, taps, strict=True):
            self._lib.warp_design(self._warp, self._place(probe), _pointer(row))
        return taps

    def set_warp(self, taps: Samples) -> None:
        if taps.shape != (len(self.heard), WARP_TAPS):
            raise ValueError(f"the warp filter has {WARP_TAPS} taps for each probe heard")
        for probe, row in zip(self.heard, _doubles(taps), strict=True):
            self._lib.set_warp(self._handle, self._place(probe), _pointer(row))

    def counts(self) -> Counts:
        c = _Counts()
        self._lib.read_counts(self._handle, c)
        return Counts(c.samples, c.steps, c.finer, c.retried, c.unsolved, c.resets, c.mutes)

    @property
    def muted(self) -> bool:
        """The output is muted now: the circuit couldn't be solved."""
        return bool(self._lib.muted(self._handle))

    @property
    def trouble(self) -> str | None:
        """The element, by its name in the list, that was furthest from settling the last time
        since `rest` that a sample couldn't be solved."""
        return self._lib.trouble(self._handle).decode() or None

    def _knob_ohms(self, ohms: Sequence[float]) -> Samples:
        if len(ohms) != len(self.knobs):
            raise ValueError(f"there are {len(self.knobs)} knob resistors, not {len(ohms)}")
        return _doubles(ohms)

    def close(self) -> None:
        """Give its memory back; it can't be played after."""
        if self._handle is not None:
            self._lib.destroy(self._handle)
        if self._warp is not None:
            self._lib.warp_destroy(self._warp)
        self._handle = self._warp = None

    def __del__(self) -> None:
        if hasattr(self, "_warp"):
            self.close()
