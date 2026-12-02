"""Read Blencowe's raster curves by pixel. Plate: per column, the dark runs top to bottom are
Vgk = 0, -0.1, ... -0.5 V; kept where all six are separate. Grid: per row, runs left to right
are ECC88, ECC81, ECC83, ECC82 (kept where exactly four)."""
import json, sys
from PIL import Image
import numpy as np

def runs(line):
    out, start = [], None
    for i, d in enumerate(line):
        if d and start is None: start = i
        if not d and start is not None: out.append((start + i - 1) / 2); start = None
    if start is not None: out.append((start + len(line) - 1) / 2)
    return out

def plate(f, x0, x10, y0, ytop, ymax, n=6, xmax=8.3):
    im = np.array(Image.open(f).convert("L")) < 110
    pts = {k: [] for k in range(n)}
    for px in range(x0 + 4, int(x0 + (x10 - x0) * xmax / 10)):
        col = im[:, px].copy(); col[: ytop + 4] = False; col[y0 - 2:] = False
        if px < x0 + 250: col[:45] = False  # title box
        r = runs(col)
        if len(r) == n:
            va = (px - x0) * 10 / (x10 - x0)
            for k, py in enumerate(r):
                pts[k].append((round(va, 3), round((y0 - py) * ymax / (y0 - ytop), 2)))
    return pts

def grid(f, xm, xp, y0, ytop, ymax):
    im = np.array(Image.open(f).convert("L")) < 110
    out = []
    for py in range(ytop + 4, y0 - 1):
        row = im[py, xm + 4: xp - 2]
        r = runs(row)
        if len(r) == 4:
            vg = -0.5 + (r[2] + xm + 4 - xm) / (xp - xm)
            out.append((round(vg, 4), round((y0 - py) * ymax / (y0 - ytop), 2)))
    return out

res = {
  "ECC83_plate": plate("bl/im-003.png", 62, 473, 284, 8, 300),
  "ECC81_plate": plate("bl/im-001.png", 62, 472, 282, 8, 600),
  "ECC83_grid": grid("bl/im-005.png", 63, 406, 336, 8, 200),
}
json.dump(res, open("blencowe_raw.json", "w"))
for k, v in res.items():
    if isinstance(v, dict):
        for c, p in v.items(): print(k, c, len(p), p[:: max(1, len(p)//8)])
    else: print(k, len(v), v[:: max(1, len(v)//15)])
