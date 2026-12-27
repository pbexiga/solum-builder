import pytest

from solum.sim import native
from solum.sim.engine import EngineStuck, EngineUnavailable, Plot, SimError, SimResult


@pytest.mark.parametrize(
    ("line", "is_error"),
    [
        ("stderr Error: unknown subckt: x1", True),
        ("stderr Error on line:", True),
        ("stderr MIF-ERROR - unable to find definition of model a$poly", True),
        ("stderr Fatal error in ...", True),
        ("stderr Warning: Model issue on line 5 :", False),
        ("stderr unrecognized parameter (isr) - ignored", False),
        ("stdout Circuit: test", False),
    ],
)
def test_is_error_line(line: str, is_error: bool) -> None:
    assert native.is_error_line(line) is is_error


def test_find_library_prefers_explicit_path() -> None:
    assert native.find_library("/opt/libngspice.so") == "/opt/libngspice.so"


def test_find_library_missing_says_what_to_do(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(native.ctypes.util, "find_library", lambda _name: None)
    with pytest.raises(EngineUnavailable, match="Use the Docker image"):
        native.find_library(None)


def test_unloadable_library_is_unavailable() -> None:
    with pytest.raises(EngineUnavailable, match="Couldn't load ngspice"):
        native.NativeNgspice("/nonexistent/libngspice.so")


class _SpinningLib:
    """ngspice's library as it is after a halt it ignored: still running."""

    def __init__(self) -> None:
        self.running = True
        self.commands: list[bytes] = []

    def ngSpice_Command(self, command: bytes) -> int:
        self.commands.append(command)
        return 0

    def ngSpice_running(self) -> bool:
        return self.running


def test_a_run_that_ignores_its_halt_leaves_the_engine_stuck_and_saying_so(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """D-279: a solve that never stops is told at once, and so is every later run, with
    what to do; they don't each wait out a timeout. If it stops after all, runs go on."""
    import threading

    monkeypatch.setattr(native, "HALT_WAIT", 0.01)
    engine = object.__new__(native.NativeNgspice)
    engine._lib = lib = _SpinningLib()
    engine._lock = threading.Lock()
    engine._finished = threading.Event()
    engine._ended = threading.Event()
    engine._stopped = None
    engine._progress = None
    engine._stuck = False
    engine._exited = False
    engine._output = []
    with pytest.raises(EngineStuck, match=r"got stuck on this circuit .* Restart Solum Builder"):
        engine._run_in_background(0.01)
    assert lib.commands == [b"bg_run", b"bg_halt"]
    with pytest.raises(EngineStuck, match=r"stuck on an earlier circuit .* Restart"):
        engine.run("t\n.op\n.end")
    assert lib.commands == [b"bg_run", b"bg_halt"]  # nothing was sent to it
    lib.running = False  # it stopped in the end: the next run is tried
    monkeypatch.setattr(engine, "_run_locked", lambda lines, timeout: "ran")
    assert engine.run("t\n.op\n.end") == "ran" and engine._stuck is False


def _scripted(
    monkeypatch: pytest.MonkeyPatch, *answers: object
) -> tuple[native.NativeNgspice, list[list[str]]]:
    """An engine whose runs give `answers` in turn (an exception is raised), and the
    netlists it was asked to run."""
    engine = object.__new__(native.NativeNgspice)
    engine._stuck = engine._stop_fallback = False
    asked: list[list[str]] = []
    left = list(answers)

    def run(lines: list[str], timeout: float | None) -> SimResult:
        asked.append(lines)
        answer = left.pop(0)
        if isinstance(answer, Exception):
            raise answer
        assert isinstance(answer, SimResult)
        return answer

    monkeypatch.setattr(engine, "_run_locked", run)
    return engine, asked


FALLBACK = ["stderr Warning: source stepping failed", "stderr Note: Transient op started"]


def test_a_fallen_back_run_is_taken_again_with_more_tries(monkeypatch: pytest.MonkeyPatch) -> None:
    """D-1014: only the run that needs it."""
    good = SimResult([Plot("op1", {})], [])
    engine, asked = _scripted(monkeypatch, good)
    assert engine._solve(["t", ".op", ".end"], None) is good
    assert asked == [["t", ".op", ".end"]]
    engine, asked = _scripted(monkeypatch, native._FellBack(), good)
    assert engine._solve(["t", ".op", ".end"], None) is good
    assert asked[1] == ["t", ".options itl1=5000", ".op", ".end"]


def test_an_operating_point_that_falls_back_twice_is_an_error(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Its log says what the no-convergence rule looks for. A transient goes on."""
    still = SimResult([Plot("op1", {})], FALLBACK)
    engine, _ = _scripted(monkeypatch, native._FellBack(), still)
    with pytest.raises(SimError, match="couldn't be worked out") as err:
        engine._solve(["t", ".op", ".end"], None)
    assert err.value.log == FALLBACK
    played = SimResult([Plot("tran1", {})], FALLBACK)
    engine, asked = _scripted(monkeypatch, played)
    assert engine._solve(["t", ".tran 1u 1m", ".end"], None) is played
    assert len(asked) == 1 and not engine._stop_fallback


def test_a_fallen_back_run_that_wont_stop_is_not_run_again(monkeypatch: pytest.MonkeyPatch) -> None:
    engine, asked = _scripted(monkeypatch, native._FellBack())
    engine._stuck = True
    with pytest.raises(EngineStuck):
        engine._solve(["t", ".op", ".end"], None)
    assert len(asked) == 1
