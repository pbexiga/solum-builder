"""Help → Loading (D-424): what the next stage does to the one before, with numbers from the
simulator and the calculators' own sums.

Every stage drives the next through its output impedance and is loaded by the next one's
input impedance: the two make a divider (`load_level`). The sheet's examples: how much
level a load keeps for each ratio of the two (`ratio_rows`), a bias divider sagging under
its load (`divider_rows`, the voltage divider calculator's sum), the Big Muff tone stack
into four loads, the Strat pickup into three loads and into the Fuzz Face starter's input,
the guitar's own output as its volume turns down, and a pedal's output into a cable and an
amp (`loading_guide`, ngspice through the app's simulator).
"""

from pathlib import Path
from typing import Any

from solum.analysis.measures import Array, Complex, gain_at, to_db
from solum.calculators import OHM, corner_hz, divider_view
from solum.circuit.build import guitar_into, jig
from solum.circuit.connectivity import connect
from solum.circuit.io import load_circuit
from solum.circuit.schema import Circuit, Guitar, Pickup
from solum.guides import pickup_guide
from solum.netlist import CABLE_FARADS_PER_METRE
from solum.probe import freq_axis, load_level, resonance
from solum.simulate import IMPEDANCE_HZ, Simulator
from solum.units import format_quantity, parse_value
from solum.view import probe_nets

RATIOS = (1, 2, 5, 10, 100)  # the load as so many times the source's impedance
DIVIDERS = (("10k", "10k"), ("100k", "100k"))  # a 4.5 V bias divider, stiff and light
DIVIDER_LOADS = ("1M", "100k", "10k")
TONE_BLOCK = "big-muff-tone-v1"  # the passive tone stack the sheet loads
TONE_LOADS = ("1M", "100k", "22k", "10k")
PICKUP = "strat"  # the pickup guide's entry the sheet plugs in
PICKUP_CABLE_M = 3.0  # guitar to pedal
PICKUP_LOADS = ("1M", "100k", "10k")
INPUT_STARTER = "fuzz-face"  # the low input impedance the sheet plugs the pickup into
FUZZ_KNOB = "VR1"  # its Fuzz pot: the input impedance follows it
GUITAR_VOLUMES = (1.0, 0.75, 0.5)  # the guitar's volume knob, as turned
OUTPUT_CABLE_M = 6.0  # pedal to amp
AMP_LOAD = "1M"  # an amp's input
# (the starter, its knobs as set, what the row is called)
OUTPUTS: tuple[tuple[str, dict[str, float], str], ...] = (
    ("ts808", {}, "TS808, an op-amp's output"),
    ("fuzz-face", {"VR2": 1.0}, "Fuzz Face, Volume full"),
    ("fuzz-face", {"VR2": 0.5}, "Fuzz Face, Volume half"),
)  # fmt: skip
HEARING_HZ = 20e3
MID_HZ = 1000.0  # where the sheet reads a curve's level


def _ohms(z: complex) -> str:
    return format_quantity(abs(z), OHM)


def ratio_rows() -> list[dict[str, str]]:
    """A load of each `RATIOS` times the source's impedance: the level it keeps, in dB and
    as a share of the signal (a plain divider, the impedances taken as resistances)."""
    rows = []
    for ratio in RATIOS:
        level = load_level(1.0, float(ratio))
        rows.append({
            "ratio": f"{ratio}×",
            "db": level["level_text"],
            "kept": f"{100 * ratio / (1 + ratio):.0f} %",
        })  # fmt: skip
    return rows


def divider_rows(supply: str = "9") -> list[dict[str, Any]]:
    """Each of `DIVIDERS` across `supply` volts under each of `DIVIDER_LOADS`: its middle
    unloaded and loaded, and how far down the load pulls it (`divider_view`'s sum)."""
    rows = []
    for top, bottom in DIVIDERS:
        plain = divider_view(supply, top, bottom)
        loads = []
        for load in DIVIDER_LOADS:
            loaded = divider_view(supply, top, bottom, load)
            loads.append({"load": load, "middle": loaded["loaded"],
                          "sag": _percent(loaded["sag_percent"])})  # fmt: skip
        rows.append({"top": top, "bottom": bottom, "middle": plain["middle"],
                     "source": plain["source"], "loads": loads})  # fmt: skip
    return rows


def _percent(value: float) -> str:
    """A share as the sheet writes it: whole percent, "under 1 %" where that rounds to 0."""
    return f"{value:.0f} %" if round(value) >= 1 else "under 1 %"


def cable_corner(ohms: float, metres: float) -> float:
    """Where a source of `ohms` into `metres` of cable is 3 dB down: the cable's capacitance
    (`CABLE_FARADS_PER_METRE`, as the guitar input's) and the source make a low-pass."""
    return corner_hz(ohms, metres * CABLE_FARADS_PER_METRE)


def _curve(label: str, freq: Array, h: Complex) -> dict[str, Any]:
    """A curve for the sheet's plots, in dB, with its level at `MID_HZ` and its top end
    (a pickup's peak, or where it is 3 dB down: `resonance`)."""
    return {
        "label": label,
        "values": [round(float(v), 2) for v in to_db(h)],
        "mid": round(gain_at(freq, h, MID_HZ), 2),
        "top": resonance(freq, h)["text"],
    }


def _tone(sim: Simulator, library_dir: Path) -> dict[str, Any]:
    """The Big Muff tone stack, Tone at noon, fed by a stiff source, into each load."""
    block = load_circuit(library_dir / "blocks" / f"{TONE_BLOCK}.json")
    runs = [(load, sim.ac(jig(block, load_ohms=parse_value(load)))) for load in TONE_LOADS]
    freq = runs[0][1].freq
    zout = sim.impedance(jig(block), "out", open="OUT")[0]
    return {
        **freq_axis(freq),
        "zout": _ohms(zout),
        "curves": [_curve(f"into {load}{OHM}", freq, run.responses["out"]) for load, run in runs],
    }


def _strat(library_dir: Path) -> Guitar:
    """The guitar input with the guide's Strat pickup, its volume pot full, on 3 m of cable."""
    found = next(p for p in pickup_guide(library_dir).pickups if p.kind == PICKUP)
    pickup = Pickup(r=found.r, l=found.l, c=found.c, kind=found.kind)
    return Guitar(ref="IN", type="guitar", pos=(0, 0), source="pickup", pickup=pickup,
                  cable=PICKUP_CABLE_M, volume=found.volume)  # fmt: skip


def _starter(library_dir: Path, name: str) -> Circuit:
    return load_circuit(library_dir / "starters" / f"{name}.json")


def _probes(circuit: Circuit) -> tuple[str, str]:
    """A starter's input and output nets (every starter has both)."""
    found = probe_nets(circuit, connect(circuit))
    assert found.input is not None and found.output is not None
    return found.input, found.output


def _pickup(sim: Simulator, library_dir: Path, guitar: Guitar) -> dict[str, Any]:
    """The pickup into each plain load, and into the Fuzz Face starter's input."""
    runs = [(f"into {load}{OHM}", sim.ac(guitar_into(guitar, load))) for load in PICKUP_LOADS]
    fuzz = _starter(library_dir, INPUT_STARTER)
    ref = "IN"  # a circuit's guitar input is always IN (D-141)
    plugged = fuzz.with_part(ref, **guitar.model_dump(
        include={"source", "pickup", "cable", "volume", "taper", "rotation"}))  # fmt: skip
    net = _probes(fuzz)[0]
    freq = runs[0][1].freq
    curves = [_curve(label, freq, run.responses["in"]) for label, run in runs]
    curves.append(_curve("into the Fuzz Face", freq, sim.ac(plugged).responses[net]))
    zin = abs(sim.impedance(fuzz, net, open=ref)[0])
    turned = sorted(abs(sim.impedance(fuzz.with_part(FUZZ_KNOB, rotation=r), net, open=ref)[0])
                    for r in (0.0, 1.0))  # fmt: skip
    return {**freq_axis(freq), "curves": curves, "fuzz_zin": _ohms(zin),
            "fuzz_range": [_ohms(z) for z in turned]}  # fmt: skip


def _guitar(sim: Simulator, guitar: Guitar) -> list[dict[str, Any]]:
    """The guitar alone, its volume at each of `GUITAR_VOLUMES`: its output impedance and
    its top end into an amp's 1M."""
    rows = []
    for rotation in GUITAR_VOLUMES:
        alone = guitar_into(guitar, AMP_LOAD, rotation=rotation)
        z = sim.impedance(alone, "in", open="OUT")[0]
        run = sim.ac(alone)
        rows.append({"volume": f"{round(100 * rotation)} %", "zout": _ohms(z),
                     "top": resonance(run.freq, run.responses["in"])["text"]})  # fmt: skip
    return rows


def _corner_text(hz: float) -> str:
    """A treble corner as the sheet writes it: past `HEARING_HZ`, said to be out of hearing."""
    text = format_quantity(hz, "Hz")
    return f"{text}, out of hearing" if hz > HEARING_HZ else text


def _outputs(sim: Simulator, library_dir: Path) -> list[dict[str, Any]]:
    """Each of `OUTPUTS`: its output impedance (the amp left out), the level it keeps into
    an amp's 1M, and where 6 m of cable takes its treble 3 dB down."""
    rows = []
    for name, knobs, label in OUTPUTS:
        circuit = _starter(library_dir, name)
        for ref, rotation in knobs.items():
            circuit = circuit.with_part(ref, rotation=rotation)
        amp = next(p.ref for p in circuit.parts if p.type == "amp")
        z = sim.impedance(circuit, _probes(circuit)[1], open=amp)[0]
        rows.append({
            "label": label, "zout": _ohms(z),
            "level": load_level(z, parse_value(AMP_LOAD))["level_text"],
            "corner": _corner_text(cable_corner(abs(z), OUTPUT_CABLE_M)),
        })  # fmt: skip
    return rows


def loading_guide(sim: Simulator, library_dir: Path) -> dict[str, Any]:
    """Help → Loading's numbers (D-424): every table and curve the sheet shows."""
    guitar = _strat(library_dir)
    return {
        "freq": IMPEDANCE_HZ,
        "ratios": ratio_rows(),
        "dividers": divider_rows(),
        "tone": _tone(sim, library_dir),
        "pickup": {**_pickup(sim, library_dir, guitar), "cable": f"{PICKUP_CABLE_M:g} m"},
        "guitar": _guitar(sim, guitar),
        "outputs": _outputs(sim, library_dir),
        "output_cable": f"{OUTPUT_CABLE_M:g} m",
        "cable_pf": f"{CABLE_FARADS_PER_METRE * 1e12:.0f} pF",
    }
