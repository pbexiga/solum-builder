"""The `solum` command: `solum serve`, `solum bench`, `solum run`, `solum live`."""

import argparse
import json
import sys
from collections.abc import Callable
from pathlib import Path
from typing import TYPE_CHECKING, Any

from solum.config import load_settings

if TYPE_CHECKING:
    from solum.circuit.schema import Circuit
    from solum.realtime.check import LiveCheck
    from solum.realtime.power import Powered
    from solum.simulate import Simulator


def cmd_bench(args: argparse.Namespace) -> int:
    import shutil

    from solum.bench import KNOB, SEARCH, run_bench, time_cache, time_knob_turn, time_search
    from solum.cache import CachedEngine, SimCache
    from solum.circuit.io import load_circuit
    from solum.fixes import gain_options
    from solum.probe import run_view
    from solum.sim.engine import engine_from_settings
    from solum.simulate import Simulator, model_library

    settings = load_settings()
    engine = engine_from_settings(settings)
    circuit = (settings.library_dir / "bench" / "big-muff.cir").read_text()
    starters = settings.library_dir / "starters"
    starter, ref = KNOB
    viewed = load_circuit(starters / f"{starter}.json")
    models = model_library(settings)
    sim = Simulator(engine, models)  # uncached: every turn is a real run
    # the cache timings run where the app's cache lives (CACHE_DIR, the same disk), in a
    # folder of their own that is removed afterwards
    bench_dir = settings.cache_dir / "bench"
    shutil.rmtree(bench_dir, ignore_errors=True)
    cache = SimCache(bench_dir, max_bytes=10**9)
    searched, stage = SEARCH
    searching = Simulator(CachedEngine(engine, cache), models)
    found = load_circuit(starters / f"{searched}.json")
    more: dict[str, Callable[[], dict[str, Any]]] = {
        "cache": lambda: time_cache(cache),
        "find_parts": lambda: time_search(lambda: gain_options(searching, found, stage)),
    }
    if args.knob_runs > 0:
        more["knob_turn"] = lambda: time_knob_turn(
            lambda c: run_view(sim, c, [], "med"), viewed, ref, args.knob_runs
        )
    try:
        report = run_bench(
            engine,
            circuit,
            runs=args.runs,
            audio_runs=args.audio_runs,
            more=more,
        )
    finally:
        shutil.rmtree(bench_dir, ignore_errors=True)
    report["cache_dir"] = str(settings.cache_dir)
    print(json.dumps(report, indent=2))
    return 0


def _on_circuit(
    args: argparse.Namespace, act: "Callable[[argparse.Namespace, Circuit, Simulator], int]"
) -> int:
    """`act` on the circuit file named, its simulation errors in plain English."""
    from solum.circuit.io import load_circuit
    from solum.rules.run import Checker, rule_book
    from solum.sim.engine import SimError
    from solum.simulate import simulator_from_settings

    circuit = load_circuit(Path(args.circuit))
    settings = load_settings()
    sim = simulator_from_settings(settings)
    checker = Checker(rule_book(settings.library_dir), sim.models)
    checker.require_runnable(circuit)
    try:
        return act(args, circuit, sim)
    except SimError as err:
        raise SimError(checker.message(err), err.log) from None


def cmd_run(args: argparse.Namespace) -> int:
    return _on_circuit(args, _report)


def cmd_live(args: argparse.Namespace) -> int:
    return _on_circuit(args, _live)


def _live(args: argparse.Namespace, circuit: "Circuit", sim: "Simulator") -> int:
    from solum import report
    from solum.realtime.check import check_live
    from solum.realtime.power import powered

    pedal = powered(circuit)
    check = check_live(sim, pedal.circuit, fixed=pedal.fixed)
    if args.json:
        said = {"circuit": args.circuit, "power": pedal.said, **report.live_summary(check)}
        print(json.dumps(said, indent=2))
    else:
        text = "\n".join([*pedal.said, report.live_text(check, pedal.circuit)])
        print(f"{circuit.name} ({args.circuit})\n\n{text}")
    if check.reasons:
        return 1
    if args.player:
        wrong = _wrong(check)
        if wrong and not args.anyway and not _yes(f"This pedal {wrong}. Write it anyway?"):
            raise ValueError(f"The pedal {wrong}, so it wasn't written. To write it: --anyway.")
        saver = not check.saver_troubles
        # with nobody to ask it's written: it plays, and the player knows
        asks = not saver and not wrong and not args.anyway and _asking()
        if asks and not _yes("It cuts out in CPU saver. Write it for High fidelity only?"):
            raise ValueError("The pedal wasn't written.")
        _write_player_file(Path(args.player), pedal, sim, args.bypass, saver)
    return 0


def _wrong(check: "LiveCheck") -> str:
    """Why a pedal that can be played shouldn't go to solum-player unasked; empty: it can."""
    if check.silent:
        return "is silent"
    if check.troubles or not check.rested:
        return "won't play properly at every setting"
    return ""


def _asking() -> bool:
    """Someone is there to answer."""
    return sys.stdin.isatty() and sys.stdout.isatty()


def _yes(question: str) -> bool:
    return _asking() and input(f"\n{question} [y/N] ").strip().lower() in ("y", "yes")


def _write_player_file(
    path: Path, powered: "Powered", sim: "Simulator", bypass: str | None, saver: bool
) -> None:
    from solum.guides import pickup_guide
    from solum.realtime.bypass import ask_bypass, called_bypass, chosen_bypass, flatter
    from solum.realtime.native import load_library
    from solum.realtime.pedal import buffered, compile_pedal, player_file, reacts_to_pickup

    circuit = powered.circuit
    guess = flatter(sim, buffered(circuit))
    if bypass is not None:
        own = chosen_bypass(circuit, bypass, guess)
    elif _asking():
        own = ask_bypass(circuit, input, print, guess)
    else:  # nobody to ask
        own = called_bypass(circuit, guess)
    ready = compile_pedal(sim, buffered(circuit))
    reacts = reacts_to_pickup(sim, ready, pickup_guide(load_settings().library_dir))
    pedal = player_file(ready, load_library().version, own, reacts, powered.fixed, saver)
    try:
        path.write_text(json.dumps(pedal) + "\n")
    except OSError as err:
        raise ValueError(f"Couldn't write {path}: {err.strerror}.") from err
    print(f"\nWrote {path}, for solum-player.", file=sys.stderr)


def _report(args: argparse.Namespace, circuit: "Circuit", sim: "Simulator") -> int:
    from solum import report

    texts: list[str] = [f"{circuit.name} ({args.circuit})"]
    data: dict[str, Any] = {"circuit": args.circuit}
    if args.op or not (args.ac or args.tran):
        op = sim.op(circuit)
        texts.append(report.op_text(op))
        data["op"] = report.op_summary(op)
    if args.ac:
        ac = sim.ac(circuit)
        nets = [sim.resolve(circuit, n) for n in args.ac]
        texts += [report.ac_text(ac, net) for net in nets]
        data["ac"] = [report.ac_summary(ac, net) for net in nets]
    if args.tran:
        tran = sim.tran(circuit, args.tran, args.level)
        texts.append(report.tran_text(tran))
        data["tran"] = report.tran_summary(tran)
    print(json.dumps(data, indent=2) if args.json else "\n\n".join(texts))
    return 0


def cmd_serve(args: argparse.Namespace) -> int:
    import uvicorn

    settings = load_settings()
    uvicorn.run("solum.api.app:create_app", factory=True, host=args.host, port=settings.port)
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="solum", description="Solum Builder")
    sub = parser.add_subparsers(dest="command", required=True)

    bench = sub.add_parser("bench", help="time the Big Muff bench circuit; prints JSON")
    bench.add_argument("--runs", type=int, default=5, help="repeats for op/ac/short tran")
    bench.add_argument("--audio-runs", type=int, default=2, help="repeats for the 5 s render")
    bench.add_argument(
        "--knob-runs", type=int, default=5, help="TS808 Tone turns to time (0 skips)"
    )
    bench.set_defaults(func=cmd_bench)

    run = sub.add_parser("run", help="simulate a circuit file and print the results")
    run.add_argument("circuit", help="circuit .json file")
    run.add_argument("--op", action="store_true", help="DC voltages (the default)")
    run.add_argument("--ac", action="append", metavar="NODE", help="frequency response at NODE")
    run.add_argument("--tran", action="append", metavar="NODE", help="waveform stats at NODE")
    run.add_argument("--level", choices=("soft", "med", "hard"), default="med",
                     help="input level for --tran")  # fmt: skip
    run.add_argument("--json", action="store_true", help="print JSON instead of text")
    run.set_defaults(func=cmd_run)

    live = sub.add_parser(
        "live", help="check whether a circuit can be played live, how closely and at what cost"
    )
    live.add_argument("circuit", help="circuit .json file")
    live.add_argument("--json", action="store_true", help="print JSON instead of text")
    live.add_argument("--player", metavar="FILE", help="also write the pedal, for solum-player")
    live.add_argument("--bypass", metavar="SWITCH",
                      help="with --player: the footswitch that is the pedal's bypass, as SW2, or "
                           "none (without this you're asked)")  # fmt: skip
    live.add_argument("--anyway", action="store_true",
                      help="with --player: write it even if it's silent or goes wrong at some "
                           "settings (without this you're asked)")  # fmt: skip
    live.set_defaults(func=cmd_live)

    serve = sub.add_parser("serve", help="run the web app")
    serve.add_argument("--host", default="0.0.0.0")
    serve.set_defaults(func=cmd_serve)

    args = parser.parse_args(argv)
    try:
        return int(args.func(args))
    except Exception as err:  # plain-English message, no traceback, for CLI users
        from solum.realtime.native import RealtimeUnavailable
        from solum.sim.engine import SimError

        if isinstance(err, SimError | RealtimeUnavailable | ValueError):
            print(f"solum: {err}", file=sys.stderr)
            return 1
        raise


if __name__ == "__main__":
    sys.exit(main())
