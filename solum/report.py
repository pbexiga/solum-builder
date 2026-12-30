"""Plain-text and JSON summaries of simulation results (used by `solum run` and `solum live`)."""

import math
from collections.abc import Mapping, Sequence
from dataclasses import asdict
from typing import Any

from solum.analysis.measures import corner_3db, gain_at, peak
from solum.analysis.signal import NodeStats
from solum.circuit.schema import Circuit, Pot, Switch
from solum.realtime.check import (
    HARD,
    HARMONICS_DB,
    LOUD,
    RESPONSE_DB,
    TONE,
    Cost,
    LiveCheck,
    Trouble,
)
from solum.simulate import AcResult, OpResult, TranResult
from solum.units import format_value

SPOT_FREQS = (100.0, 1000.0, 10000.0)
MOST_TROUBLES = 5  # of a stress test, listed


def hz(f: float) -> str:
    return f"{format_value(f)}Hz"


def op_summary(op: OpResult) -> dict[str, Any]:
    return {"voltages": op.voltages, "currents": op.currents, "bias": op.bias}


def op_text(op: OpResult) -> str:
    lines = ["DC operating point (volts)"]
    width = max((len(n) for n in op.voltages), default=0)
    lines += [f"  {net:<{width}}  {v:8.3f}" for net, v in sorted(op.voltages.items())]
    if op.currents:
        lines.append("Transistor currents")
        lines += [f"  {k:<{width}}  {format_value(v)}A" for k, v in sorted(op.currents.items())]
    for ref, rotation in sorted(op.bias.items()):
        lines.append(f"Bias: {ref} solved to {rotation * 100:.1f} % rotation")
    return "\n".join(lines)


def ac_summary(ac: AcResult, net: str) -> dict[str, Any]:
    h = ac.responses[net]
    f_peak, db_peak = peak(ac.freq, h)
    out: dict[str, Any] = {
        "net": net,
        "valid": ac.valid,
        "saturated": [s.message for s in ac.saturated],
        "peak": {"freq": f_peak, "db": db_peak},
        "gain_db": {
            f"{f:g}": gain_at(ac.freq, h, f) for f in SPOT_FREQS if ac.freq[0] <= f <= ac.freq[-1]
        },
    }
    for side in ("low", "high"):
        try:
            out[f"corner_{side}"] = corner_3db(ac.freq, h, side)
        except ValueError:
            out[f"corner_{side}"] = None
    return out


def ac_text(ac: AcResult, net: str) -> str:
    s = ac_summary(ac, net)
    lines = [f"Frequency response at {net} (vs the guitar input)"]
    if not s["valid"]:
        lines.append(
            "  Not valid: an active stage is saturated at DC, so this curve means nothing."
        )
        lines += [f"    {m}" for m in s["saturated"]]
    lines.append(f"  peak {s['peak']['db']:+.1f} dB at {hz(s['peak']['freq'])}")
    low, high = s["corner_low"], s["corner_high"]
    if low or high:
        band = f"{hz(low) if low else 'below the sweep'} to {hz(high) if high else 'above it'}"
        lines.append(f"  -3 dB band: {band}")
    lines.append(
        "  " + ", ".join(f"{hz(float(f))}: {db:+.1f} dB" for f, db in s["gain_db"].items())
    )
    return "\n".join(lines)


def stats_summary(net: str, s: NodeStats) -> dict[str, Any]:
    return {
        "net": net,
        "dc": s.dc,
        "gain_db": s.gain_db,
        "polarity": s.polarity,
        "peak_pos": s.peak_pos,
        "peak_neg": s.peak_neg,
        "harmonics_db": s.harmonics_db,
        "clipping": {
            "label": s.clipping.label,
            "thd": s.clipping.thd,
            "asymmetry": s.clipping.asymmetry,
        },
    }


def tran_summary(tran: TranResult) -> dict[str, Any]:
    return {
        "level": tran.level,
        "amplitude": tran.amplitude,
        "freq": tran.freq,
        "nodes": [stats_summary(net, s) for net, s in tran.stats.items()],
    }


def tran_text(tran: TranResult) -> str:
    lines = []
    for net, s in tran.stats.items():
        lines += [
            f"Waveform at {net}, {tran.level} input ({tran.amplitude:g} V peak, {tran.freq:g} Hz)",
            f"  gain {s.gain_db:+.1f} dB, {s.polarity} polarity; DC {s.dc:.2f} V; "
            f"peaks {s.peak_pos:+.3f} / {s.peak_neg:+.3f} V",
            f"  clipping: {s.clipping.label} (THD {s.clipping.thd * 100:.1f} %, "
            f"asymmetry {s.clipping.asymmetry:+.2f})",
            "  harmonics (dB vs fundamental): "
            + "  ".join(
                f"{k}: {db:.0f}" if math.isfinite(db) else f"{k}: -"
                for k, db in s.harmonics_db.items()
            ),
        ]
    return "\n".join(lines)


def live_summary(check: LiveCheck) -> dict[str, Any]:
    return {"playable": not check.reasons, **asdict(check)}


def live_text(check: LiveCheck, circuit: Circuit) -> str:
    """Can it be played live, how close to ngspice, what it costs, and how it stands the stress
    test (D-1006)."""
    if check.reasons:
        return "\n".join(["Can it be played live? No.", *(f"  {r.text}" for r in check.reasons)])
    lines = ["Can it be played live? Yes."]
    if not check.rested:
        lines.append("  But its resting voltages weren't found: don't trust the figures below.")
    if check.silent:
        lines.append("  But nothing comes out of it, wherever its knobs and switches are.")
    lines += ["How close is it to ngspice?", f"  Frequency curve: {_off(check)}"]
    if check.harmonics_db is None:
        lines.append("  Harmonics: nothing comes out with the knobs as drawn.")
    else:
        far = "" if check.harmonics_db < HARMONICS_DB else f" (more than our {HARMONICS_DB:g} dB)"
        lines.append(
            f"  Harmonics of a loud note ({TONE:g} Hz, {LOUD:g} V): "
            f"within {check.harmonics_db:.2f} dB{far}"
        )
    lines.append("What does it cost? (share of one core of this computer)")
    lines.append(f"  Knobs as drawn: {_cost(check.drawn)}")
    if check.dearest_knobs or check.dearest_switches:
        lines.append(f"  At its dearest: {_cost(check.dearest)}")
        lines.append(f"    with {_set(check.dearest_knobs, check.dearest_switches, circuit)}")
    tried = f"{check.settings} knob settings"
    if check.positions:
        tried += f", {check.positions + 1} switch settings"
    lines.append(f"Does it stand hard inputs? ({HARD:g} V, {tried})")
    if not check.troubles:
        lines.append("  Yes: the engine could follow it everywhere.")
    else:
        lines += _troubles(check.troubles, circuit)
    if check.saver_troubles:
        lines.append(
            "Does it play in solum-player's CPU saver, which works out half as many points?"
        )
        lines += _troubles(check.saver_troubles, circuit)
    elif check.saver_extremes:
        lines.append("Does it stand them in solum-player's CPU saver?")
        lines += _troubles(check.saver_extremes, circuit)
        lines.append("  Nothing someone plays does that: it can be used.")
    return "\n".join(lines)


def _troubles(troubles: Sequence[Trouble], circuit: Circuit) -> list[str]:
    said = [f"  Not everywhere: {len(troubles)} went wrong. The first few:"]
    for t in troubles[:MOST_TROUBLES]:
        what = f"{t.input}: the output was muted" if t.input else "no resting voltages found"
        where = f" (it gave up on {t.part})" if t.part else ""
        said.append(f"  {what}, with {_set(t.knobs, t.switches, circuit)}{where}")
    return said


def _off(check: LiveCheck) -> str:
    far = "" if check.response_db < RESPONSE_DB else f", more than our {RESPONSE_DB:g} dB"
    return (
        f"within {check.response_db:.2f} dB from 20 Hz to 20 kHz "
        f"(furthest at {hz(check.response_hz)}{far})"
    )


def _cost(cost: Cost) -> str:
    return f"{cost.usual:.0%}, {cost.busiest:.0%} in its busiest moment"


def _set(knobs: Mapping[str, float], switches: Mapping[str, int], circuit: Circuit) -> str:
    pots = {p.knob: p.label or p.knob for p in circuit.parts if isinstance(p, Pot)}
    thrown = {p.switch: p for p in circuit.parts if isinstance(p, Switch)}
    said = [f"{pots[k]} at {turn:.0%}" for k, turn in knobs.items()]
    for ref, position in switches.items():
        switch = thrown[ref]
        said.append(f"{switch.label or ref} at {switch.position_names[position]}")
    return ", ".join(said) or "no knobs"
