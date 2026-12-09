"""Read Blencowe's raster figures by pixel into blencowe.json (V0, extended in V2).

  pdfimages -png data/spec-sheets/Triodes_at_low_voltages_Blencowe.pdf scratch/bl/im
  make run CMD="python .claude/skills/fit-model/worked/triode/blencowe.py scratch/bl"
(numpy and Pillow are in the dev image, pdfimages on the host). The figures are the PDF's
embedded images: im-001 ECC81, im-002 ECC82, im-003 ECC83, im-004 ECC88 (Fig. 2, anode curves at
0-10 V, ten samples averaged), im-005 grid current at Va = 12 V (Fig. 3).

Plate: per pixel column, the dark runs top to bottom are the curves from Vgk = 0 down; a
column is kept only where every curve is a separate run (so where two curves touch, or a
label sits, nothing is read). Grid: per pixel row, the runs left to right are ECC88, ECC81,
ECC83, ECC82; kept where exactly four. Axes: the frame's lines (Va 0 and 10 V, Ia 0 and
the top label), found by pixel and written below.
"""

import json
import sys
from pathlib import Path

import numpy as np
from PIL import Image

HERE = Path(__file__).resolve().parent


def runs(line):
    out, start = [], None
    for i, d in enumerate(line):
        if d and start is None:
            start = i
        if not d and start is not None:
            out.append((start + i - 1) / 2)
            start = None
    if start is not None:
        out.append((start + len(line) - 1) / 2)
    return out


def plate(f, vgks, x0, x10, y0, ytop, ymax, xmax):
    """{vgk: [(va, ia A)]}: the curves of one Fig. 2 panel."""
    im = np.array(Image.open(f).convert("L")) < 110
    pts = {v: [] for v in vgks}
    for px in range(x0 + 4, int(x0 + (x10 - x0) * xmax / 10)):
        col = im[:, px].copy()
        col[: ytop + 4] = False
        col[y0 - 2 :] = False
        if px < x0 + 250:
            col[:45] = False  # the title box
        r = runs(col)
        if len(r) == len(vgks):
            va = (px - x0) * 10 / (x10 - x0)
            for v, py in zip(vgks, r):
                pts[v].append((round(va, 3), round((y0 - py) * ymax / (y0 - ytop) * 1e-6, 10)))
    return {str(v): p for v, p in pts.items()}


GRID_ORDER = ["ECC88", "ECC81", "ECC83", "ECC82"]


def grid(f, xm, xp, y0, ytop, ymax):
    """{tube: [(vgk, ig A)]} from Fig. 3, each kept monotone (a label breaks a few rows)."""
    im = np.array(Image.open(f).convert("L")) < 110
    out = {k: [] for k in GRID_ORDER}
    for py in range(y0 - 2, ytop + 4, -1):  # bottom up: Ig rising
        r = runs(im[py, xm + 4 : xp - 2])
        if len(r) == 4:
            ig = round((y0 - py) * ymax / (y0 - ytop) * 1e-6, 10)
            for k, x in zip(GRID_ORDER, r):
                vg = round(-0.5 + (x + 4) / (xp - xm), 4)
                if not out[k] or vg > out[k][-1][0]:
                    out[k].append((vg, ig))
    return out


def main() -> None:
    im = lambda n: f"{sys.argv[1]}/im-{n:03d}.png"  # noqa: E731
    lv = {
        "12AT7": plate(im(1), [0, -0.1, -0.2, -0.3, -0.4, -0.5], 62, 472, 282, 8, 600, 8.3),
        "12AU7": plate(im(2), [0, -0.25, -0.5, -0.75, -1.0], 66, 474, 282, 7, 600, 7.8),
        "12AX7": plate(im(3), [0, -0.1, -0.2, -0.3, -0.4, -0.5], 62, 473, 284, 8, 300, 8.3),
        "ECC88": plate(im(4), [0, -0.1, -0.2, -0.3, -0.4, -0.5], 71, 479, 282, 9, 3000, 8.3),
    }
    g = grid(im(5), 63, 406, 336, 8, 200)
    names = {"12AT7": "ECC81", "12AU7": "ECC82", "12AX7": "ECC83", "ECC88": "ECC88"}
    out = {t: {"bl_plate": lv[t], "bl_grid": g[names[t]]} for t in lv}
    (HERE / "blencowe.json").write_text(json.dumps(out) + "\n")
    for t, d_ in out.items():
        print(t, {k: len(v) for k, v in d_["bl_plate"].items()}, "grid", len(d_["bl_grid"]))


main()
