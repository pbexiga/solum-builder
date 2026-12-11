"""Measure a device model's datasheet characteristics through the real pipeline.

Used by `tests/sim/test_models.py` to re-check every model's validation record, and when
a model is added (Tools → Add a model, `solum.model_import`), to fill that record in.
"""

import math
from collections.abc import Callable
from typing import Any

import numpy as np

from solum import tester
from solum.circuit.build import CircuitBuilder
from solum.models import Model, ModelLibrary
from solum.netlist import Ac, Op, generate_netlist
from solum.sim.engine import SimEngine
from solum.units import format_value

CURVE_POINTS = 200  # steps in a device curve (a part view's, a model's characteristics)


def _op(engine: SimEngine, models: ModelLibrary, b: CircuitBuilder) -> dict[str, float]:
    netlist = generate_netlist(b.build(), models, Op())
    vectors = engine.run(netlist.text).plot("op").vectors
    out = {
        net: float(vectors[node][0].real) for net, node in netlist.nodes.items() if node in vectors
    }
    for ref, name in netlist.devices.items():
        for key in ("ic", "ib", "id"):
            vec = f"@{name.lower()}[{key}]"
            if vec in vectors:
                out[f"{ref}.{key}"] = float(vectors[vec][0].real)
    for key, name in netlist.meters.items():  # a subcircuit's pin current through 0 V
        out[key] = float(vectors[f"{name.lower()}#branch"][0].real)
    for vec in vectors:  # a source's current, into its + terminal: "V1.i"
        if vec.endswith("#branch"):
            out[f"{vec.removesuffix('#branch').upper()}.i"] = float(vectors[vec][0].real)
    return out


def diode_jig(model_id: str, kind: str, name: str = "diode") -> CircuitBuilder:
    """A diode or LED (`kind`) straight across V3, anode on V3's + side: the one jig its I-V
    curve is swept in, its part view's (`probe`) and its characteristics'."""
    return (
        CircuitBuilder(name).part("V3", "vsource", "a", "0", value=0)
        .part("D1", kind, "a", "0", model=model_id)
    )  # fmt: skip


def device_jig(model_id: str, kind: str, fixed: float, name: str = "device", gate: float = 0.0,
               measured: dict[str, Any] | None = None) -> CircuitBuilder:  # fmt: skip
    """A BJT, JFET or MOSFET (`kind`) with its drain or collector on V1 at `fixed` volts and
    its gate or base on V2 at `gate`, the source or emitter at 0 V: the one jig its transfer
    and output curves are swept in, its part view's (`probe`) and its characteristics'.
    `measured`: a JFET part's own measured Idss and Vp."""
    extra = {"measured": measured} if measured else {}
    return (
        CircuitBuilder(name).part("V1", "vsource", "o", "0", value=fixed)
        .part("V2", "vsource", "i", "0", value=gate)
        .part("Q1", kind, "o", "i", "0", model=model_id, **extra)  # D G S / C B E
    )  # fmt: skip


BASE_FEED = 1000.0  # V: a BJT's base fed from this through a resistor is a current source


def base_fed_jig(model_id: str, vce: float, ib: float, sign: float) -> CircuitBuilder:
    """A BJT with its collector on V1 at `vce` and `ib` amps into its base, from
    `BASE_FEED` volts through a resistor (to within a tenth of a per cent whatever its VBE):
    its output curves, one per base current. `sign` −1 for a PNP, whose voltages are
    turned round."""
    return (
        CircuitBuilder("output").part("V1", "vsource", "o", "0", value=sign * vce)
        .part("V2", "vsource", "f", "0", value=sign * BASE_FEED)
        .part("R1", "resistor", "f", "i", value=format_value(BASE_FEED / ib, 6))
        .part("Q1", "bjt", "o", "i", "0", model=model_id)
    )  # fmt: skip


def diode_vf(
    engine: SimEngine, models: ModelLibrary, model: Model, current: float, reverse: bool = False
) -> float:
    """Forward voltage at `current` amps (10 V through a resistor, sized again from the
    drop found, so an LED's 2 V lands as close to `current` as a 0.6 V diode's).
    `reverse`: the zener voltage instead, the diode turned round on a 30 V supply."""
    supply, drop = (30.0, 5.0) if reverse else (10.0, 0.65)
    anode, cathode = ("0", "a") if reverse else ("a", "0")
    for _ in range(3):
        b = (
            CircuitBuilder("vf").part("V1", "vsource", "VS", "0", value=supply)
            .part("R1", "resistor", "VS", "a", value=(supply - drop) / current)
            .part("D1", model.info.type, anode, cathode, model=model.id)
        )  # fmt: skip
        drop = _op(engine, models, b)["a"]
    return drop


def diode_ir(engine: SimEngine, models: ModelLibrary, model: Model, volts: float) -> float:
    """Reverse current at `volts` across the diode, read off a 100 Ω sense resistor."""
    b = (
        CircuitBuilder("ir").part("V1", "vsource", "VS", "0", value=volts)
        .part("R1", "resistor", "VS", "k", value=100.0)
        .part("D1", model.info.type, "0", "k", model=model.id)
    )  # fmt: skip
    return (volts - _op(engine, models, b)["k"]) / 100.0


def _bjt_held(
    engine: SimEngine,
    models: ModelLibrary,
    model: Model,
    ic: float,
    vce: float | None,
    vcb: float | None,
) -> dict[str, float]:
    """The operating point with the collector held at `vce`, or at `vcb` above the base
    (old sheets: "VCB = 0"), and exactly `ic` flowing (the base resistor from 10 V is
    trimmed until it does: scaled by how far the current is off, inside the bracket the
    tries so far give, so a Darlington, barely on until its base-emitter resistor is
    overcome, can't send it swinging between off and flat out; D-501)."""
    sign = 1.0 if model.polarity == "n" else -1.0
    if (vce is None) == (vcb is None):
        raise ValueError("give vce or vcb")
    plus, minus, volts = ("VC", "0", vce) if vcb is None else ("VC", "b", vcb)
    rb = (10.0 - 0.65) / (ic / 250.0 if vcb is None else ic)
    low, high = 0.0, math.inf  # base resistors found too small (too much current), too large
    for _ in range(HELD_STEPS):
        b = (
            CircuitBuilder("held")
            .part("V1", "vsource", plus, minus, value=sign * float(volts or 0.0))
            .part("V2", "vsource", "VB", "0", value=sign * 10.0)
            .part("R2", "resistor", "VB", "b", value=rb)
            .part("Q1", "bjt", "VC", "b", "0", model=model.id)
        )  # fmt: skip
        op = _op(engine, models, b)
        got = abs(op["Q1.ic"])
        if abs(got - ic) <= HELD_RTOL * ic:
            break
        low, high = (max(low, rb), high) if got > ic else (low, min(high, rb))
        step = rb * got / ic
        if not low < step < high:  # past what's known: halve the bracket (in log)
            step = math.sqrt(low * high) if low > 0 and high < math.inf else (
                rb * 100 if high == math.inf else rb / 100)  # fmt: skip
        rb = step
    return {"vbe": sign * op["b"], "hfe": op["Q1.ic"] / op["Q1.ib"]}


HELD_STEPS = 60  # tries at most to hold a transistor's collector current
HELD_RTOL = 1e-7  # held when this close (a plain transistor: in three or four tries)


def bjt_hfe(
    engine: SimEngine,
    models: ModelLibrary,
    model: Model,
    ic: float,
    vce: float | None = None,
    vcb: float | None = None,
) -> float:
    """DC current gain Ic/Ib at exactly `ic`, the collector held at `vce` or `vcb`."""
    return _bjt_held(engine, models, model, ic, vce, vcb)["hfe"]


def bjt_vbe(
    engine: SimEngine,
    models: ModelLibrary,
    model: Model,
    ic: float,
    vce: float | None = None,
    vcb: float | None = None,
) -> float:
    """Base-emitter voltage at exactly `ic`, the collector held at `vce` or `vcb`."""
    return _bjt_held(engine, models, model, ic, vce, vcb)["vbe"]


def bjt_icbo(engine: SimEngine, models: ModelLibrary, model: Model, vcb: float) -> float:
    """Collector-base leakage with the emitter open (1 TΩ to ground) and `vcb` across."""
    sign = 1.0 if model.polarity == "n" else -1.0
    b = (
        CircuitBuilder("icbo")
        .part("V1", "vsource", "VC", "0", value=sign * vcb)
        .part("R1", "resistor", "e", "0", value=1e12)
        .part("Q1", "bjt", "VC", "0", "e", model=model.id)
    )  # fmt: skip
    return abs(_op(engine, models, b)["Q1.ic"])


def bjt_saturated(
    engine: SimEngine, models: ModelLibrary, model: Model, ic: float, ib: float
) -> tuple[float, float]:
    """(VBE, VCE) with `ib` driven into the base and `ic` drawn through the collector, each
    set by a resistor from 10 V trimmed until the current is exact: VBE(sat), VCE(sat)."""
    sign = 1.0 if model.polarity == "n" else -1.0
    rb, rc = 9.3 / ib, 9.9 / ic
    for _ in range(12):
        b = (
            CircuitBuilder("vcesat")
            .part("V1", "vsource", "V", "0", value=sign * 10.0)
            .part("R1", "resistor", "V", "c", value=rc)
            .part("R2", "resistor", "V", "b", value=rb)
            .part("Q1", "bjt", "c", "b", "0", model=model.id)
        )  # fmt: skip
        op = _op(engine, models, b)
        rb *= abs(op["Q1.ib"]) / ib
        rc *= abs(op["Q1.ic"]) / ic
    return sign * op["b"], sign * op["c"]


def bjt_tester(model_conditions: dict[str, float]) -> None:
    """The tester's figures are fixed (`solum.tester`); a record must name the same ones."""
    fixed = {"vcc": tester.VCC, "rc": tester.RC, "rb": tester.RB}
    for key, value in model_conditions.items():
        if not math.isclose(value, fixed[key], rel_tol=1e-6):
            raise ValueError(f"the tester's {key} is {fixed[key]:g}")


def _jfet_id(
    engine: SimEngine, models: ModelLibrary, model: Model, vgs: float, vds: float
) -> float:
    b = (
        CircuitBuilder("jfet")
        .part("V1", "vsource", "VD", "0", value=vds)
        .part("V2", "vsource", "VG", "0", value=vgs)
        .part("Q1", "jfet", "VD", "VG", "0", model=model.id)
    )  # fmt: skip
    return abs(_op(engine, models, b)["Q1.id"])


def _drain_id(
    engine: SimEngine, models: ModelLibrary, model: Model, vgs: float, vds: float
) -> float:
    """A JFET's or a depletion MOSFET's drain current (both are on at VGS = 0)."""
    if model.info.type == "mosfet":
        return _mosfet_id(engine, models, model, vgs, vds)
    return _jfet_id(engine, models, model, vgs, vds)


def jfet_idss(engine: SimEngine, models: ModelLibrary, model: Model, vds: float) -> float:
    """IDSS: the drain current at VGS = 0, of a JFET or a depletion MOSFET."""
    sign = 1.0 if model.polarity == "n" else -1.0
    return _drain_id(engine, models, model, 0.0, sign * vds)


def jfet_vp(engine: SimEngine, models: ModelLibrary, model: Model, vds: float, id: float) -> float:
    """Gate-source cut-off voltage (a JFET's Vp, a depletion MOSFET's VGS(off)): where
    drain current falls to `id` (bisection)."""
    sign = 1.0 if model.polarity == "n" else -1.0
    on, off = 0.0, -sign * 10.0
    for _ in range(40):
        mid = (on + off) / 2
        if _drain_id(engine, models, model, mid, sign * vds) > id:
            on = mid
        else:
            off = mid
    return (on + off) / 2


def _mosfet_op(
    engine: SimEngine, models: ModelLibrary, model: Model, vgs: float, vds: float | None
) -> dict[str, float]:
    """A MOSFET's operating point with its gate at `vgs` and its drain at `vds` (None: tied
    to the gate), the source grounded: `Q1.id` its drain current, `V2.i` the gate source's."""
    b = CircuitBuilder("mosfet").part("V2", "vsource", "VG", "0", value=vgs)
    drain = "VG"
    if vds is not None:
        b.part("V1", "vsource", "VD", "0", value=vds)
        drain = "VD"
    b.part("Q1", "mosfet", drain, "VG", "0", model=model.id)
    return _op(engine, models, b)


def _mosfet_id(
    engine: SimEngine, models: ModelLibrary, model: Model, vgs: float, vds: float | None
) -> float:
    """Drain current at `vgs`, the drain at `vds` (None: tied to the gate)."""
    return abs(_mosfet_op(engine, models, model, vgs, vds)["Q1.id"])


def polarity_sign(model: Model) -> float:
    """1 for an N-channel (or NPN) part, -1 for a P-channel one: a condition written for
    N-channel, times this, is the same test of a P-channel part."""
    return -1.0 if model.polarity == "p" else 1.0


def mosfet_off(
    engine: SimEngine, models: ModelLibrary, model: Model, vgs: float, vds: float
) -> tuple[float, float]:
    """A MOSFET held off (D-441): its drain current and its gate current (both A, as
    magnitudes) with the gate at `vgs` and the drain at `vds`, given for N-channel (a
    P-channel part's are turned round). A real part passes next to nothing at either; a
    subcircuit with its nodes in the wrong order conducts through its body diode or its
    channel at one of them (every wrong order of three was tried)."""
    s = polarity_sign(model)
    point = _mosfet_op(engine, models, model, s * vgs, s * vds)
    return abs(point["Q1.id"]), abs(point["V2.i"])


def _bisect(f: Callable[[float], float], lo: float, hi: float, target: float) -> float:
    """Where a rising f crosses `target` between lo and hi."""
    for _ in range(50):
        mid = (lo + hi) / 2
        lo, hi = (mid, hi) if f(mid) < target else (lo, mid)
    return (lo + hi) / 2


def mosfet_vgs_th(engine: SimEngine, models: ModelLibrary, model: Model, id: float) -> float:
    """Gate threshold as sheets test it: drain tied to gate (VDS = VGS), at `id` amps;
    negative for a P-channel part."""
    s = polarity_sign(model)
    return s * _bisect(lambda v: _mosfet_id(engine, models, model, s * v, None), 0.0, 10.0, id)


def mosfet_vds_on(
    engine: SimEngine, models: ModelLibrary, model: Model, vgs: float, id: float
) -> float:
    """Drain-source on-voltage at `vgs`, where the drain current reaches `id` amps."""
    return _bisect(lambda v: _mosfet_id(engine, models, model, vgs, v), 0.0, 20.0, id)


def mosfet_rds_on(
    engine: SimEngine, models: ModelLibrary, model: Model, vgs: float, vds: float
) -> float:
    """On-resistance (ohms, D-441): `vds` over the drain current with the gate at `vgs`,
    both given for N-channel. A small `vds` keeps it in the ohmic region, where a sheet's
    RDS(on) is measured."""
    s = polarity_sign(model)
    return vds / _mosfet_id(engine, models, model, s * vgs, s * vds)


def opamp_open_loop(
    engine: SimEngine, models: ModelLibrary, model: Model, supply: float, comp: float = 0.0
) -> tuple[float, float]:
    """(DC open-loop gain in dB, unity-gain frequency in Hz) on ±`supply`."""
    netlist = generate_netlist(opamp_aol_jig(model.id, supply, comp).build(), models,
                               Ac(start=0.1, stop=100e6, per_decade=50))  # fmt: skip
    plot = engine.run(netlist.text).plot("ac")
    freq = plot.vectors["frequency"].real
    gain = np.abs(plot.vectors[netlist.node("out")])
    above = np.nonzero(gain < 1.0)[0][0]
    f_unity = math.exp(np.interp(0.0, -np.log(gain[above - 1 : above + 1]),
                                 np.log(freq[above - 1 : above + 1])))  # fmt: skip
    return 20 * math.log10(gain[0]), f_unity


def opamp_aol_jig(model_id: str, supply: float, comp: float = 0.0) -> CircuitBuilder:
    """An op-amp open loop on ±`supply`, the AC source (the guitar input) on +, its output
    at `out` into 10 kΩ: DC feedback through 10 MΩ keeps the output centred, 1 F
    decouples it for AC. `comp`: a compensation capacitor across its comp pins (LM308)."""
    b = (
        CircuitBuilder("aol")
        .part("V1", "vsource", "VP", "0", value=supply)
        .part("V2", "vsource", "VN", "0", value=-supply)
        .part("IN", "guitar", "p")
        .part("U1", "opamp", "p", "n", "out", model=model_id, supply=("VP", "VN"),
              pins={"comp1": "cmp1", "comp2": "cmp2"})
        .part("R1", "resistor", "out", "n", value=10e6)
        .part("C1", "capacitor", "n", "0", value=1.0)
        .part("R2", "resistor", "out", "0", value=10e3)
    )  # fmt: skip
    if comp:
        b.part("C2", "capacitor", "cmp1", "cmp2", value=comp)
    return b


def opamp_swing(
    engine: SimEngine, models: ModelLibrary, model: Model, supply: float, load: float
) -> tuple[float, float]:
    """How close the output gets to each rail (V below the positive, V above the negative)
    on ±`supply`, driven hard each way open loop into `load` to ground: the datasheet's
    maximum peak output swing, as headroom."""
    out: list[float] = []
    for drive in (1.0, -1.0):
        b = (
            CircuitBuilder("swing")
            .part("V1", "vsource", "VP", "0", value=supply)
            .part("V2", "vsource", "VN", "0", value=-supply)
            .part("V3", "vsource", "p", "0", value=drive)
            .part("U1", "opamp", "p", "0", "out", model=model.id, supply=("VP", "VN"),
                  pins={"comp1": "cmp1", "comp2": "cmp2"})
            .part("R1", "resistor", "out", "0", value=load)
        )  # fmt: skip
        out.append(_op(engine, models, b)["out"])
    return supply - out[0], out[1] + supply


def opamp_buffer(
    engine: SimEngine, models: ModelLibrary, model: Model, supply: float, vin: float
) -> float:
    """The output (V) of the op-amp wired as a unity buffer (output to -) on ±`supply`, with
    `vin` on +: it follows the input when the model's pins are in the right order."""
    b = (
        CircuitBuilder("buffer")
        .part("V1", "vsource", "VP", "0", value=supply)
        .part("V2", "vsource", "VN", "0", value=-supply)
        .part("V3", "vsource", "p", "0", value=vin)
        .part("U1", "opamp", "p", "out", "out", model=model.id, supply=("VP", "VN"),
              pins={"comp1": "cmp1", "comp2": "cmp2"})
        .part("R1", "resistor", "out", "0", value=10e3)
    )  # fmt: skip
    return _op(engine, models, b)["out"]


def _ota_out(
    engine: SimEngine, models: ModelLibrary, model: Model, supply: float, iabc: float, vd: float
) -> float:
    """An OTA's output current (A) into 100 Ω to ground on ±`supply`, with `vd` volts across
    its inputs and its bias current set to `iabc` by a resistor from the positive supply
    (resized until the current through it is `iabc`)."""
    _, op = ota_biased(engine, models, model, supply, iabc, vd)
    return op["out"] / OTA_LOAD


OTA_LOAD = 100.0  # Ω: an OTA's output into this to ground: its current, at almost 0 V


def ota_jig(model: Model, supply: float, rabc: float, vd: float) -> CircuitBuilder:
    """An OTA on ±`supply`, `vd` volts across its inputs (V3, on +), its bias pin fed
    from the positive supply through `rabc`, its output into `OTA_LOAD` to ground. An
    LM13700's half b is left unused."""
    b = (
        CircuitBuilder("ota")
        .part("V1", "vsource", "VP", "0", value=supply)
        .part("V2", "vsource", "VN", "0", value=-supply)
        .part("V3", "vsource", "p", "0", value=vd)
        .part("R1", "resistor", "VP", "ib", value=rabc)
        .part("R2", "resistor", "out", "0", value=OTA_LOAD)
    )  # fmt: skip
    if model.halves == 2:
        b.part("U1A", "ota", "p", "0", "out", "ib", model=model.id, half="a", supply=("VP", "VN"))
        b.part("U1B", "ota", model=model.id, half="b")
    else:
        b.part("U1", "ota", "p", "0", "out", "ib", model=model.id, supply=("VP", "VN"))
    return b


def ota_biased(
    engine: SimEngine, models: ModelLibrary, model: Model, supply: float, iabc: float,
    vd: float = 0.0,
) -> tuple[float, dict[str, float]]:  # fmt: skip
    """The bias resistor (Ω) that sets an OTA's bias current to `iabc` in `ota_jig`, with
    `vd` across its inputs (resized as the bias pin settles), and that jig's operating point."""
    pin = -supply + 0.7  # where the bias pin sits, first guess
    for _ in range(4):
        rabc = (supply - pin) / iabc
        op = _op(engine, models, ota_jig(model, supply, rabc, vd))
        pin = op["ib"]
    return rabc, op


def ota_gm(
    engine: SimEngine, models: ModelLibrary, model: Model, supply: float, iabc: float
) -> float:
    """Transconductance (S) at bias current `iabc`: the change in output current from 1 mV
    below to 1 mV above zero across the inputs, per volt (a card's input offset cancels)."""
    up = _ota_out(engine, models, model, supply, iabc, 1e-3)
    return (up - _ota_out(engine, models, model, supply, iabc, -1e-3)) / 2e-3


def ota_iout_max(
    engine: SimEngine, models: ModelLibrary, model: Model, supply: float, iabc: float
) -> float:
    """Peak output current (A) at bias current `iabc`: the inputs 1 V apart."""
    return _ota_out(engine, models, model, supply, iabc, 1.0)


def inverter_jig(model: Model, supply: float, inp: str, out: str) -> CircuitBuilder:
    """One CMOS inverter of a hex chip (unit a, the rest unused) on `supply` volts."""
    b = CircuitBuilder("inverter").part("V1", "vsource", "VP", "0", value=supply)
    b.part("U1A", "inverter", inp, out, model=model.id, half="a", supply=("VP", "0"))
    for x in "bcdef":
        b.part(f"U1{x.upper()}", "inverter", model=model.id, half=x)
    return b


def inverter_switch(engine: SimEngine, models: ModelLibrary, model: Model, supply: float) -> float:
    """The switching point (V): input tied to output, where VO = VI."""
    return _op(engine, models, inverter_jig(model, supply, "x", "x"))["x"]


def inverter_drive(
    engine: SimEngine, models: ModelLibrary, model: Model, supply: float, vout: float, sink: bool
) -> float:
    """The output current (A, a magnitude) with the output held at `vout`: sinking with the
    input at the supply (IOL), else sourcing with it at 0 V (IOH). The output is pulled
    through 1 Ω from a source moved until the output sits at `vout`."""

    def at(volts: float) -> float:
        b = inverter_jig(model, supply, "VP" if sink else "0", "o")
        b.part("V2", "vsource", "pull", "0", value=volts).part(
            "R1", "resistor", "pull", "o", value=1.0
        )
        return _op(engine, models, b)["o"]

    span = 0.5 if sink else -0.5  # the pull's reach past the output, beyond any drive
    pull = _bisect(at, min(vout, vout + span), max(vout, vout + span), vout)
    return abs(pull - vout) / 1.0


def pump_vout(
    engine: SimEngine,
    models: ModelLibrary,
    model: Model,
    supply: float,
    load: float,
    mode: str = "inverter",
) -> float:
    """A charge pump's output (V) from `supply` with `load` amps drawn by a resistor, its
    parts drawn with the sheet's cap (D-226)."""
    vout = 2 * supply if mode == "doubler" else -supply
    cap = format_value(model.info.params["c_pump"])
    for _ in range(8):
        b = (
            CircuitBuilder("pump").part("V1", "vsource", "VS", "0", value=supply)
            .part("R2", "resistor", "o", "0", value=abs(vout) / load)
            .pump("U1", "VS", **{"double" if mode == "doubler" else "invert": "o"},
                  model=model.id, cap=cap)
        )  # fmt: skip
        vout = _op(engine, models, b)["o"]
    return vout


def regulator_vout(
    engine: SimEngine, models: ModelLibrary, model: Model, supply: float, load: float
) -> float:
    """A regulator's output (V) from `supply` with `load` amps drawn by a resistor sized for
    its nominal output."""
    b = (
        CircuitBuilder("regulator").part("V1", "vsource", "VS", "0", value=supply)
        .part("U1", "regulator", "VS", "o", "0", model=model.id)
        .part("R2", "resistor", "o", "0", value=model.info.params["v_out"] / load)
    )  # fmt: skip
    return _op(engine, models, b)["o"]


def boost_jig(model_id: str, supply: float, r_top: float, load: float | None) -> CircuitBuilder:
    """a-wai/boost_psu as drawn (D-443) around the boost chip `model_id`, from `supply`
    volts, FB's divider `r_top` over 1.8k, and a resistor drawing `load` amps at the output
    it sets (None: no load). The output net is "ht"."""
    b = (
        CircuitBuilder("boost").part("V1", "vsource", "in", "0", value=supply)
        .part("R1", "resistor", "in", "peak", value="0.22")
        .part("C1", "capacitor", "peak", "0", value="470u", kind="electrolytic")
        .part("C2", "capacitor", "peak", "0", value="100n", kind="film")
        .part("C7", "capacitor", "in", "0", value="100n", kind="film")
        .part("C3", "capacitor", "ct", "0", value="470p", kind="c0g")
        .part("U1", "mc34063", model=model_id, pins={
            "swc": "peak", "swe": "swe", "ct": "ct", "gnd": "0", "fb": "fb", "vcc": "in",
            "ipk": "peak", "drc": "peak"})
        .part("L1", "inductor", "peak", "ht1", value="100u")
        .part("D1", "diode", "swe", "gate", model="1N4148")
        .part("Q1", "bjt", "0", "swe", "gate", model="MPS751")
        .part("R3", "resistor", "swe", "0", value="1k")
        .part("Q2", "mosfet", "ht1", "gate", "0", model="IRF740")
        .part("D2", "diode", "ht1", "ht", model="BYV26")
        .part("C5", "capacitor", "ht", "0", value="10n", kind="film")
        .part("C6", "capacitor", "ht", "0", value="4.7u", kind="electrolytic")
        .part("R4", "resistor", "ht", "fb", value=format_value(r_top, 6))
        .part("R2", "resistor", "fb", "0", value="1.8k")
        .part("C4", "capacitor", "fb", "0", value="100n", kind="film")
    )  # fmt: skip
    if load:
        vset = 1.25 * (1 + r_top / 1.8e3)
        b.part("R9", "resistor", "ht", "0", value=format_value(vset / load, 6))
    return b


def boost_vout(engine: SimEngine, models: ModelLibrary, model: Model, supply: float,
               load: float, r_top: float) -> float:  # fmt: skip
    """A boost chip's output (V) in `boost_jig`."""
    return _op(engine, models, boost_jig(model.id, supply, r_top, load))["ht"]


def timer_jig(model_id: str, supply: float, load: float | None, **moved: str) -> CircuitBuilder:
    """Sushi Box FX's NE555 boost as drawn (the Black Eye's HV daughter board, D-455) around
    the timer `model_id`, from `supply` volts through its 1N5817, with a `load` ohm
    resistor on the output (None: none); `moved`: timer pins put on other nets. The output
    net is "hv"."""
    pins: dict[str, str | None] = {
        "gnd": "0", "trig": "cap", "out": "gate", "reset": "vin", "cont": "con",
        "thres": "cap", "disch": "dis", "vcc": "vin",
    }  # fmt: skip
    b = (
        CircuitBuilder("timer").part("V1", "vsource", "raw", "0", value=supply)
        .part("D1", "diode", "raw", "vin", model="1N5817")
        .part("C2", "capacitor", "vin", "0", value="100u", kind="electrolytic")
        .part("R7", "resistor", "vin", "dis", value="1k")
        .part("R8", "resistor", "dis", "cap", value="10k")
        .part("C4", "capacitor", "cap", "0", value="1.5n", kind="film")
        .part("U1", "timer", model=model_id, pins={**pins, **moved})
        .part("L1", "inductor", "vin", "drain", value="100u", resistance=0.3)
        .part("Q2", "mosfet", "drain", "gate", "0", model="IRF740")
        .part("R4", "resistor", "drain", "sn", value="2.2k")
        .part("C3", "capacitor", "sn", "0", value="100p", kind="ceramic")
        .part("D2", "diode", "drain", "hv", model="UF4007")
        .part("C1", "capacitor", "hv", "0", value="10u", kind="electrolytic")
        .part("R5", "resistor", "hv", "a", value="220k")
        .part("R9", "resistor", "a", "b", value="4.7k")
        .part("R10", "resistor", "b", "0", value="560")
        .part("Q1", "bjt", "con", "b", "0", model="2N3904")
    )  # fmt: skip
    if load:
        b.part("R11", "resistor", "hv", "0", value=format_value(load, 6))
    return b


def timer_vout(engine: SimEngine, models: ModelLibrary, model: Model, supply: float,
               load: float) -> float:  # fmt: skip
    """A timer's output (V) in `timer_jig`, `load` ohms on it."""
    return _op(engine, models, timer_jig(model.id, supply, load))["hv"]


def module_vout(engine: SimEngine, models: ModelLibrary, model: Model, supply: float,
                load: float, set_to: float) -> float:  # fmt: skip
    """A high-voltage module's output (V) set to `set_to` from `supply`, SHDN tied to VIN,
    with a resistor drawing `load` amps at that voltage."""
    b = (
        CircuitBuilder("module").part("V1", "vsource", "in", "0", value=supply)
        .part("M1", "hvmodule", model=model.id, volts=set_to,
              pins={"vin": "in", "shdn": "in", "gnd": "0", "out": "o"})
        .part("R1", "resistor", "o", "0", value=format_value(set_to / load, 6))
    )  # fmt: skip
    return _op(engine, models, b)["o"]


def triode_ia(engine: SimEngine, models: ModelLibrary, model: Model, b_plus: float, ra: float,
              rk: float) -> float:  # fmt: skip
    """A triode's plate current in a common-cathode stage with cathode bias, as a sheet's
    resistance-coupled table gives it (D-427): grid on ground through 1M, plate load `ra`
    from `b_plus`, cathode resistor `rk`. Unit A of the tube; B and the heater unwired."""
    b = (
        CircuitBuilder("triode").rail("V+", b_plus)
        .part("R1", "resistor", "V+", "p", value=format_value(ra, 6))
        .part("R2", "resistor", "k", "0", value=format_value(rk, 6))
        .part("R3", "resistor", "g", "0", value="1M")
        .part("V1A", "triode", "p", "g", "k", model=model.id, half="a")
        .part("V1B", "triode", model=model.id, half="b")
        .part("V1C", "heater", model=model.id)
    )  # fmt: skip
    return (b_plus - _op(engine, models, b)["p"]) / ra


def triode_jig(model_id: str, plate: float, grid: float, name: str = "triode") -> CircuitBuilder:
    """A triode's unit A with its plate on V1 and its grid on V2 (volts from the cathode),
    its cathode at 0 V; unit B and the heater unwired. The one jig a triode is measured in:
    its checks here, its part view's plate curves (`probe`) and its characteristics
    (`model_characteristics`)."""
    return (
        CircuitBuilder(name).part("V1", "vsource", "p", "0", value=plate)
        .part("V2", "vsource", "g", "0", value=grid)
        .part("V3A", "triode", "p", "g", "0", model=model_id, half="a")
        .part("V3B", "triode", model=model_id, half="b")
        .part("V3C", "heater", model=model_id)
    )  # fmt: skip


def _triode_ia_at(engine: SimEngine, models: ModelLibrary, model: Model, va: float,
                  vgk: float) -> float:  # fmt: skip
    return -_op(engine, models, triode_jig(model.id, va, vgk))["V1.i"]


TRIODE_STEP = (0.01, 0.5)  # volts: the grid and plate steps of `triode_point`'s slopes


def triode_point(engine: SimEngine, models: ModelLibrary, model: Model, va: float,
                 vgk: float) -> tuple[float, float, float, float]:  # fmt: skip
    """A triode at a fixed bias, as a sheet's typical characteristics give it: plate
    current (A), transconductance (S), plate resistance (Ω) and amplification factor, the
    slopes by central differences (`TRIODE_STEP`). Plate and grid on sources, cathode at 0.
    A plate current that doesn't rise with the plate voltage (cut off, or a card with its
    nodes astray, D-481) has an infinite plate resistance, and μ is then 0 unless gm isn't."""
    dg, da = TRIODE_STEP
    ia = _triode_ia_at(engine, models, model, va, vgk)
    gm = (_triode_ia_at(engine, models, model, va, vgk + dg)
          - _triode_ia_at(engine, models, model, va, vgk - dg)) / (2 * dg)  # fmt: skip
    rise = (_triode_ia_at(engine, models, model, va + da, vgk)
            - _triode_ia_at(engine, models, model, va - da, vgk))  # fmt: skip
    if rise <= 0:
        return ia, gm, math.inf, math.inf if gm > 0 else 0.0
    ra = 2 * da / rise
    return ia, gm, ra, gm * ra


def measure(engine: SimEngine, models: ModelLibrary, model: Model, quantity: str,
            conditions: dict[str, float]) -> float:  # fmt: skip
    """One validation quantity under the given conditions (see `Validation`)."""
    c = conditions
    match quantity:
        case "vf":
            return diode_vf(engine, models, model, c["if"])
        case "vz":
            return diode_vf(engine, models, model, c["iz"], reverse=True)
        case "ir":
            return diode_ir(engine, models, model, c["vr"])
        case "hfe":
            return bjt_hfe(engine, models, model, c["ic"], c.get("vce"), c.get("vcb"))
        case "vbe":
            return bjt_vbe(engine, models, model, c["ic"], c.get("vce"), c.get("vcb"))
        case "vce_sat":
            return bjt_saturated(engine, models, model, c["ic"], c["ib"])[1]
        case "vbe_sat":
            return bjt_saturated(engine, models, model, c["ic"], c["ib"])[0]
        case "icbo":
            return bjt_icbo(engine, models, model, c["vcb"])
        case "iceo":
            bjt_tester(c)
            return tester.read_tester(engine, models, model).leakage
        case "tester_hfe":
            bjt_tester(c)
            return tester.read_tester(engine, models, model).gain
        case "idss":
            return jfet_idss(engine, models, model, c["vds"])
        case "vp":
            return jfet_vp(engine, models, model, c["vds"], c["id"])
        case "vgs_th":
            return mosfet_vgs_th(engine, models, model, c["id"])
        case "vds_on":
            return mosfet_vds_on(engine, models, model, c["vgs"], c["id"])
        case "rds_on":
            return mosfet_rds_on(engine, models, model, c["vgs"], c["vds"])
        case "id_off":
            return mosfet_off(engine, models, model, c["vgs"], c["vds"])[0]
        case "ig_off":
            return mosfet_off(engine, models, model, c["vgs"], c["vds"])[1]
        case "aol_db":
            return opamp_open_loop(engine, models, model, c["supply"], c.get("comp", 0.0))[0]
        case "gbw":
            return opamp_open_loop(engine, models, model, c["supply"], c.get("comp", 0.0))[1]
        case "swing_pos":
            return opamp_swing(engine, models, model, c["supply"], c["load"])[0]
        case "swing_neg":
            return opamp_swing(engine, models, model, c["supply"], c["load"])[1]
        case "buffer_out":
            return opamp_buffer(engine, models, model, c["supply"], c["vin"])
        case "v_switch":
            return inverter_switch(engine, models, model, c["supply"])
        case "iol":
            return inverter_drive(engine, models, model, c["supply"], c["vout"], sink=True)
        case "ioh":
            return inverter_drive(engine, models, model, c["supply"], c["vout"], sink=False)
        case "gm" if model.info.type == "triode":
            return triode_point(engine, models, model, c["va"], c["vgk"])[1]
        case "gm":
            return ota_gm(engine, models, model, c["supply"], c["iabc"])
        case "iout_max":
            return ota_iout_max(engine, models, model, c["supply"], c["iabc"])
        case "ia" if "va" in c:
            return triode_point(engine, models, model, c["va"], c["vgk"])[0]
        case "ia":
            return triode_ia(engine, models, model, c["b_plus"], c["ra"], c["rk"])
        case "ra":
            return triode_point(engine, models, model, c["va"], c["vgk"])[2]
        case "mu":
            return triode_point(engine, models, model, c["va"], c["vgk"])[3]
        case "vout" if model.info.type == "mc34063":
            return boost_vout(engine, models, model, c["supply"], c["load"], c["r_top"])
        case "vout" if model.info.type == "timer":
            return timer_vout(engine, models, model, c["supply"], c["load"])
        case "vout" if model.info.type == "hvmodule":
            return module_vout(engine, models, model, c["supply"], c["load"], c["set_to"])
        case "vout" if model.info.type == "regulator":
            return regulator_vout(engine, models, model, c["supply"], c["load"])
        case "vout":
            mode = "doubler" if c.get("doubler") else "inverter"
            return pump_vout(engine, models, model, c["supply"], c["load"], mode)
    raise ValueError(f"unknown quantity {quantity}")
