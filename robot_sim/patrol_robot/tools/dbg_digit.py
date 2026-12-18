#!/usr/bin/env python3
"""Debug 7-seg clustering (mirrors vision_node.inspect_digital internals)."""
import sys
import cv2
import numpy as np
from patrol_sim.vision_node import SEG_SAMPLES, SEG_MAP


def analyze(path):
    print("=" * 70)
    print(path)
    bgr = cv2.imread(path)
    hsv = cv2.cvtColor(bgr, cv2.COLOR_BGR2HSV)
    v = hsv[:, :, 2]
    dark = (v < 60).astype(np.uint8) * 255
    dark = cv2.morphologyEx(dark, cv2.MORPH_CLOSE, np.ones((5, 5), np.uint8))
    cnts, _ = cv2.findContours(dark, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    disp = None
    best = 0
    for cnt in cnts:
        x, y, w, h = cv2.boundingRect(cnt)
        area = w * h
        aspect = w / max(1.0, h)
        if 4000 < area < 60000 and 1.2 < aspect < 3.2 and area > best:
            best = area
            disp = (x, y, w, h)
    print("display box:", disp)
    if disp is None:
        return
    x0, y0, dw, dh = disp
    roi = bgr[y0:y0 + dh, x0:x0 + dw]
    b = roi[:, :, 0].astype(np.int16)
    g = roi[:, :, 1].astype(np.int16)
    r = roi[:, :, 2].astype(np.int16)
    green = ((g > 110) & (g - r > 40) & (g - b > 40)).astype(np.uint8)
    ys, xs = np.nonzero(green)
    cols = np.zeros(dw, dtype=np.int32)
    ymin = np.full(dw, 10 ** 6, dtype=np.int32)
    ymax = np.full(dw, -1, dtype=np.int32)
    for xx, yy in zip(xs, ys):
        cols[xx] += 1
        if yy < ymin[xx]:
            ymin[xx] = yy
        if yy > ymax[xx]:
            ymax[xx] = yy
    ext = np.where(cols > 0, ymax - ymin + 1, 0)
    max_ext = int(ext.max())
    print("ext:", "".join("." if e == 0 else ("D" if e >= 0.5 * max_ext else "d") for e in ext))

    def col_clusters(mask, min_w=3):
        out, in_c, st = [], False, 0
        for i, a in enumerate(mask):
            if a and not in_c:
                in_c, st = True, i
            elif not a and in_c:
                in_c = False
                out.append([st, i - 1])
        if in_c:
            out.append([st, dw - 1])
        return [c for c in out if c[1] - c[0] + 1 >= min_w]

    dc = col_clusters((cols > 0) & (ext >= 0.5 * max_ext), 3)
    tc = col_clusters((cols > 0) & (ext < 0.5 * max_ext), 2)
    print("digit clusters:", dc)
    print("dot raw clusters:", tc)
    info = []
    for c in dc:
        sel = (xs >= c[0]) & (xs <= c[1])
        info.append({"x0": int(c[0]), "x1": int(c[1]), "y0": int(ys[sel].min()), "y1": int(ys[sel].max())})
    for i in info:
        w = i["x1"] - i["x0"] + 1
        h = i["y1"] - i["y0"] + 1
        lit = ""
        for seg, (u, vv) in SEG_SAMPLES.items():
            px = int(i["x0"] + u * (w - 1))
            py = int(i["y0"] + vv * (h - 1))
            win = green[max(0, py - 2):py + 3, max(0, px - 2):px + 3]
            if win.sum() >= 2:
                lit += seg
        ch = "?"
        for digit, segs in SEG_MAP.items():
            if set(segs) == set(lit):
                ch = str(digit)
                break
        print(f"  digit x[{i['x0']},{i['x1']}] y[{i['y0']},{i['y1']}] w={w} h={h} lit={lit} -> {ch}")
    for c in tc:
        sel = (xs >= c[0]) & (xs <= c[1])
        y0c, y1c = int(ys[sel].min()), int(ys[sel].max())
        w = c[1] - c[0] + 1
        h = y1c - y0c + 1
        keep = (w >= 4 and h >= 4 and 0.5 <= w / float(h) <= 2.0)
        print(f"  dot x[{c[0]},{c[1]}] y[{y0c},{y1c}] w={w} h={h} keep={keep}")


if __name__ == "__main__":
    for p in sys.argv[1:]:
        analyze(p)
