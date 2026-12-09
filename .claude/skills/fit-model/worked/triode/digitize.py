"""Read the triode curves the fit uses into data.json (V2, D-426).

JJ Electronic's sheets (vector, read exactly): page 2's plate characteristics (Ia against Ua
at fixed Ug) and transfer characteristics (Ia against Ug at fixed Ua; the plot carries no
Ia labels of its own, so its Ia axis is the plate plot's, which shares its rows). Blencowe's
"Triodes at Low Voltages" figures (raster) are read by pixel in `blencowe.py`.

  python3 .claude/skills/fit-model/worked/triode/digitize.py SHEETS_DIR
SHEETS_DIR holds ECC83S_JJ.pdf, ECC81_JJ.pdf, ECC82_JJ.pdf and E88CC_JJ.pdf (data/spec-sheets).
Writes data.json beside this file, merging in blencowe.json.

JJ's E88CC sheet (one page, catalogue pages 12-13) prints both charts turned a quarter: plate
voltage up the page, plate current right to left, the transfer chart below on the same
current axis. Its tick labels are outlines, not text, so `read_turned` maps each axis from
the chart's own grid lines (counted from the axis, as the labels read in the picture:
plate 10 V and 1 mA a square, transfer 0.2 V), piecewise between lines. Its curves are
whole cubics under white label boxes, sampled 16 to a cubic.

Which curve is which is judged from the picture and checked here: each chart's curves,
chained end to end (a dashed piece continues a solid one), are sorted by where they leave
the Ia = 0 axis, and the labels are listed in that order.
"""

import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
TOOLS = HERE.parent.parent / "tools"
sys.path.insert(0, str(TOOLS))
_src = (TOOLS / "plots.py").read_text().rsplit("\nmain()", 1)[0]
exec(compile(_src, "plots.py", "exec"))  # words, frames, axis, mapper, subpaths, NUM

SHEETS = {
    # tube: (file, plate labels Ug by foot, transfer labels Ua by foot, curves to leave out)
    "12AX7": ("ECC83S_JJ.pdf", [0, -0.5, -1, -1.5, -2, -2.5, -3, -3.5, -4], [250, 200, 150, 100]),
    "12AT7": ("ECC81_JJ.pdf", [0, -1, -2, -3, -4, -5, -6], [250, 200, 100]),
    "12AU7": (
        "ECC82_JJ.pdf",
        [0, -2, -4, -6, -8, -10, -12, -14, -16, -18, -20],
        [300, 250, 200, 150, 100, 50],
    ),
}


# a sheet printed turned a quarter (`read_turned`): file, page, plate labels Ug in the
# order the curves leave the axis, transfer labels Ua the same
TURNED = {"ECC88": ("E88CC_JJ.pdf", 1, [0, -1, -2, -3, -4, -5, -6], [60, 90, 120])}


def page_paths(pdf: str, page: int, steps: int = 4):
    with tempfile.TemporaryDirectory() as d:
        svg = os.path.join(d, "p.svg")
        subprocess.run(["pdftocairo", "-svg", "-f", str(page), "-l", str(page), pdf, svg], check=True)
        return subpaths(svg, steps)


def grid_lines(P, x_span, y_span):
    """The chart's thin grid lines inside a box: (ys of the horizontal ones, xs of the
    vertical ones), each sorted."""
    (xa, xb), (ya, yb) = x_span, y_span
    hs, vs = set(), set()
    for p, st in P:
        if len(p) != 2 or not st.startswith("0.539"):
            continue
        (x0, y0), (x1, y1) = p
        if abs(y0 - y1) < 0.05 and xa - 1 < min(x0, x1) and max(x0, x1) < xb + 1 and abs(x0 - x1) > 100:
            if ya - 1 < y0 < yb + 1:
                hs.add(round(y0, 2))
        if abs(x0 - x1) < 0.05 and ya - 1 < min(y0, y1) and max(y0, y1) < yb + 1 and abs(y0 - y1) > 100:
            if xa - 1 < x0 < xb + 1:
                vs.add(round(x0, 2))
    return sorted(hs), sorted(vs)


def along(lines, first, step):
    """Page coordinate → value, piecewise between grid lines: `lines[0]` is `first`, each
    next line `step` on."""
    def f(c):
        for i in range(len(lines) - 1):
            a, b = lines[i], lines[i + 1]
            if min(a, b) - 0.5 <= c <= max(a, b) + 0.5:
                return first + step * (i + (c - a) / (b - a))
        raise ValueError(f"{c} is off the chart ({lines[0]} to {lines[-1]})")
    return f


def read_turned(tube: str, pdf: str):
    """JJ's E88CC page: the plate chart above (Ua 0 at its bottom line, 10 V a row; Ia 0 at
    its right line, 1 mA a column) and the transfer chart below (Ug 0 at its top line,
    -0.2 V a row; Ia as above, on its own lines). The dissipation hyperbola (falling
    with Ua) is left out."""
    _, page, ug_labels, ua_labels = TURNED[tube]
    P = page_paths(pdf, page, steps=16)
    left = [(p, st) for p, st in P if p and all(x < 450 for x, _ in p)]
    ph, pv = grid_lines(left, (150, 390), (70, 352))
    th, tv = grid_lines(left, (150, 390), (365, 560))
    assert (len(ph), len(pv), len(th), len(tv)) == (20, 23, 21, 23), (len(ph), len(pv), len(th), len(tv))
    ua, pia = along(ph[::-1], 0, 10), along(pv[::-1], 0, 1)
    ug, tia = along(th, 0, -0.2), along(tv[::-1], 0, 1)
    thick = [p for p, st in left if st.startswith("1.077")]
    plate, transfer = [], []
    for p in thick:
        if max(y for _, y in p) < 352:
            pts = sorted({(round(ua(y), 3), round(max(pia(x), 0.0), 4)) for x, y in p})
            if pts[-1][1] > pts[0][1]:  # rising with Ua: a curve, not the hyperbola
                plate.append(pts)
        else:
            transfer.append(sorted({(round(ug(y), 4), round(max(tia(x), 0.0), 4)) for x, y in p}))
    plate.sort(key=lambda c: c[0][0])  # by where it leaves Ia = 0: Ug 0 first
    transfer.sort(key=lambda c: -c[0][0])  # by its foot: the lowest Ua's is the highest
    assert len(plate) == len(ug_labels) and len(transfer) == len(ua_labels)
    mA = lambda pts: [[x, round(y * 1e-3, 9)] for x, y in pts]  # noqa: E731
    return {
        "plate": {str(u): mA(c) for u, c in zip(ug_labels, plate)},
        "transfer": {str(u): mA(c) for u, c in zip(ua_labels, transfer)},
    }


def axes(b, W):
    (x0, x1), (y0, y1) = b["x"], b["y"]
    xl = [(cx, t) for cx, cy, a, c, t in W if NUM.match(t) and y1 < cy < y1 + 14 and x0 - 8 < cx < x1 + 8]
    yl = [(cy, t) for cx, cy, a, c, t in W if NUM.match(t) and x0 - 30 < c < x0 + 1 and y0 - 6 < cy < y1 + 6]
    return axis(b["vs"], xl, "x"), axis(b["hs"], yl, "y")


def curves(P, b, mx, my):
    """The plot's stroked polylines as value lists (the frame's grid and labels left out)."""
    (x0, x1), (y0, y1) = b["x"], b["y"]
    out = []
    for p, st in P:
        inside = [(x, y) for x, y in p if x0 - 1 <= x <= x1 + 1 and y0 - 1 <= y <= y1 + 1]
        if len(inside) < 3 or len(inside) < 0.8 * len(p) or ("stroke" not in st and "none" not in st):
            continue
        xs = [x for x, _ in inside]
        if max(xs) - min(xs) < 15 or all(abs(a - c) < 0.05 or abs(e - d) < 0.05 for (a, e), (c, d) in zip(p, p[1:])):
            continue
        pts = sorted({(round(mx(x), 4), round(my(y), 6)) for x, y in inside})
        if pts not in out:
            out.append(pts)
    return out


def chain(pieces, close):
    """Join pieces whose ends meet into whole curves."""
    pieces = [list(p) for p in pieces]
    joined = True
    while joined:
        joined = False
        for i, a in enumerate(pieces):
            for j, c in enumerate(pieces):
                if i != j and close(a[-1], c[0]):
                    pieces[i] = a + c[1:]
                    del pieces[j]
                    joined = True
                    break
            if joined:
                break
    return pieces


def bridge(plate):
    """Join a piece broken by a label (it starts in mid-air) to the curve whose last
    segment, carried on, passes within 0.5 mA of its start."""
    for piece in [c for c in plate if c[0][1] > 0.5]:
        for c in plate:
            if c is piece or c[-1][0] >= piece[0][0]:
                continue
            (xa, ya), (xb, yb) = c[-2], c[-1]
            ahead = yb + (yb - ya) / (xb - xa) * (piece[0][0] - xb)
            if abs(ahead - piece[0][1]) < 0.5:
                c.extend(piece)
                plate.remove(piece)
                break
    return plate


def read(tube: str, pdf: str):
    _, ug_labels, ua_labels = SHEETS[tube]
    P = page_paths(pdf, 2)
    W = list(words(pdf, 2))
    plots = sorted(frames(P), key=lambda b: b["x"][0])
    tr, pl = plots[-2], plots[-1]  # transfer left, plate right
    (pxa, _), (pya, ylog) = axes(pl, W)
    (txa, _), _ = axes(tr, W)
    my = mapper(pya, ylog)
    plate = curves(P, pl, mapper(pxa, False), my)
    plate = chain(plate, lambda a, c: abs(a[0] - c[0]) < 2.5 and abs(a[1] - c[1]) < 0.3)
    # the dissipation hyperbola falls with Ua: leave it out
    plate = [c for c in plate if c[-1][1] > c[0][1]]
    plate = bridge(plate)
    plate.sort(key=lambda c: c[0][0] if c[0][1] < 0.1 else -1)
    transfer = curves(P, tr, mapper(txa, False), my)
    transfer = chain(transfer, lambda a, c: abs(a[0] - c[0]) < 0.05 and abs(a[1] - c[1]) < 0.05)
    transfer.sort(key=lambda c: c[0][0])
    assert len(plate) == len(ug_labels), (tube, [c[0] for c in plate])
    assert len(transfer) == len(ua_labels), (tube, [c[0] for c in transfer])
    mA = lambda pts: [[x, round(y * 1e-3, 9)] for x, y in pts]  # noqa: E731
    return {
        "plate": {str(u): mA(c) for u, c in zip(ug_labels, plate)},
        "transfer": {str(u): mA(c) for u, c in zip(ua_labels, transfer)},
    }


def main() -> None:
    sheets = Path(sys.argv[1])
    data = json.loads((HERE / "blencowe.json").read_text())
    for tube, (pdf, _, _) in SHEETS.items():
        got = read(tube, str(sheets / pdf))
        data.setdefault(tube, {}).update({"jj_" + k: v for k, v in got.items()})
        print(tube, {k: {u: len(v) for u, v in d.items()} for k, d in got.items()})
    for tube, (pdf, *_rest) in TURNED.items():
        got = read_turned(tube, str(sheets / pdf))
        data.setdefault(tube, {}).update({"jj_" + k: v for k, v in got.items()})
        print(tube, {k: {u: len(v) for u, v in d.items()} for k, d in got.items()})
    (HERE / "data.json").write_text(json.dumps(data, indent=1) + "\n")


main()
