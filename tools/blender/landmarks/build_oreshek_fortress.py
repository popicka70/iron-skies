"""Oreshek (Shlisselburg) fortress, Lake Ladoga — 1944 ruin.

The island fortress at the Neva's outflow from Lake Ladoga.  A 340-man garrison
held it for almost 500 days (September 1941 - January 1943) against air and
artillery bombardment (50,000 shells and mines), preventing the Germans from
closing the blockade ring; the fortress was left "wounded and half-ruined" -
the main wall mass and towers stood, roofs and upper stages were lost, and the
1831 John the Baptist cathedral was wrecked and left as a roofless shell
(ru.wikipedia; spbvedomosti; Kirpichnikov & Savkov, Krepost Oreshek).

Anchor: relation/1732012 (historic=castle, Q...), the island ring.  Oriented
envelope 342.049 x 163.916 m, long edge bearing 25.4779 deg.  The four mapped
towers (Gosudareva, Korolevskaya, Flazhnaya, Golovina) stand roofless; a breach
opens the south curtain; the cathedral is a roofless shell in the centre.
Wall-walk heights baked from GLO-90 (H0 = 9.647 m MSL).  The island itself
samples 4.0-8.5 m above the lake, so the fortress stands on land inside the
water pack, not in the water; the wall footings reach below lake level.
"""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from landmark_mesh import export, material
from nw_walls import crenellate, offset_equal, orient_cw

SIZE = (342.049, 163.916)
BASE = -9.5
WALL_W = 5.5
WALL_H = 9.0
RING = [
    (-86.85, 63.5, -2.3), (-88.34, 66.56, -2.49), (-91.84, 73.58, -2.93), (-79.28, 79.77, -3.15),
    (-73.73, 68.57, -2.45), (47.12, 81.96, -2.76), (74.29, 79.88, -3.22), (150.5, 74.63, -5.21),
    (152.8, 78.56, -5.45), (155.74, 80.78, -5.63), (159.9, 81.9, -5.65), (163.91, 81.36, -5.65),
    (167.01, 79.68, -5.65), (169.48, 76.93, -5.65), (170.79, 73.77, -5.65), (171.02, 70.48, -5.63),
    (170.27, 67.36, -5.48), (168.33, 64.3, -5.29), (166.13, 62.47, -5.15), (162.71, 61.09, -4.99),
    (159.53, 60.91, -4.89), (149.26, 27.07, -3.14), (118.5, -67.4, -3.13), (120.51, -69.82, -3.36),
    (121.51, -73.63, -3.58), (121.0, -76.61, -3.68), (119.09, -79.59, -3.69), (116.49, -81.33, -3.62),
    (113.64, -81.96, -3.49), (109.79, -81.18, -3.24), (107.07, -79.11, -3.01), (105.14, -74.82, -2.72),
    (56.32, -74.07, -1.18), (54.82, -74.05, -1.16), (50.17, -73.98, -1.1), (15.5, -73.45, -1.24),
    (15.45, -77.15, -1.43), (14.14, -79.75, -1.59), (11.04, -81.96, -1.76), (7.22, -81.61, -1.81),
    (4.6, -79.7, -1.75), (2.73, -77.17, -1.65), (2.78, -73.26, -1.43), (-151.18, 4.74, -3.25),
    (-154.07, 2.0, -3.44), (-157.04, 0.65, -3.6), (-160.95, 0.28, -3.76), (-164.59, 1.22, -3.93),
    (-167.78, 3.42, -4.07), (-168.74, 4.86, -4.11), (-170.22, 7.08, -4.17), (-171.02, 10.91, -4.2),
    (-170.41, 14.85, -4.17), (-168.49, 18.25, -4.07), (-164.97, 21.02, -3.88), (-161.17, 22.13, -3.66),
    (-157.25, 21.8, -3.41), (-153.5, 20.0, -3.16), (-124.97, 38.63, -1.29), (-89.37, 61.86, -2.23),
    (-86.85, 63.5, -2.3),
]

TOWERS = [
    ("Gosudareva", -81.58, 68.65, 17.0),
    ("Korolevskaya", 160.56, 71.38, 18.0),
    ("Flazhnaya", 113.32, -73.74, 15.0),
    ("Golovina", -160.03, 11.20, 19.0),
]


def signed_area(ring):
    return 0.5 * sum(a[0]*b[1] - b[0]*a[1] for a, b in zip(ring, ring[1:] + ring[:1]))


def build(mesh, lod):
    brick = material("Oreshek shell-scarred brick", (0.135, 0.055, 0.038), 0.95)
    brick_dark = material("Burnt and broken brick", (0.07, 0.03, 0.022), 0.96)
    stone = material("Grey limestone base", (0.24, 0.235, 0.22), 0.94)
    trim = material("Broken stone coping", (0.235, 0.225, 0.21), 0.93)
    dark = material("Roofless interiors and breaches", (0.025, 0.026, 0.028), 0.98,
                    double_sided=True)
    earth = material("Hidden island earth", (0.105, 0.09, 0.07), 0.98)
    m = mesh
    raw = [(x, y) for x, y, z in RING]
    rawz = [z for x, y, z in RING]
    if raw[-1] == raw[0]:
        raw, rawz = raw[:-1], rawz[:-1]
    ring = orient_cw(raw)
    dz = rawz if signed_area(raw) < 0 else list(reversed(rawz))
    n = len(ring)
    inner = offset_equal(ring, WALL_W)
    tops = [z + WALL_H for z in dz]

    m.add([(x, y, BASE-0.5) for x, y in ring] + [(x, y, BASE) for x, y in ring],
          [(i, (i+1) % n, n+(i+1) % n, n+i) for i in range(n)]
          + [tuple(reversed(range(n))), tuple(range(n, 2*n))], earth)

    breach = set(range(20, 26))
    for i in range(n):
        if i in breach:
            continue
        j = (i+1) % n
        v = [(ring[i][0], ring[i][1], BASE), (ring[j][0], ring[j][1], BASE),
             (ring[j][0], ring[j][1], tops[j]), (ring[i][0], ring[i][1], tops[i])]
        v2 = [(inner[j][0], inner[j][1], BASE), (inner[i][0], inner[i][1], BASE),
              (inner[i][0], inner[i][1], tops[i]), (inner[j][0], inner[j][1], tops[j])]
        m.add(v, [(3, 2, 1, 0)], brick)
        m.add(v2, [(0, 1, 2, 3)], brick)
        m.add([(ring[i][0], ring[i][1], tops[i]), (ring[j][0], ring[j][1], tops[j]),
               (inner[j][0], inner[j][1], tops[j]), (inner[i][0], inner[i][1], tops[i])],
              [(3, 2, 1, 0)], trim)
    if lod < 2:
        crenellate(m, ring, tops, brick_dark, pitch=(3.0 if lod == 0 else 6.5), height=0.8)

    # Rubble in the breach and along the south shore.
    for k in range(6):
        x = (ring[22][0] + ring[23][0]) / 2 + (k-2.5)*4.0
        y = (ring[22][1] + ring[23][1]) / 2 + (k-2.5)*2.0
        m.block(x, y, dz[22]-2.5, 5.0, 4.0, 1.6 + (k % 3)*0.6, brick_dark)

    # Four roofless towers.
    for name, tx, ty, apex in TOWERS:
        ci = min(range(n), key=lambda k: math.dist(ring[k], (tx, ty)))
        z0 = dz[ci]
        h = 8.5
        m.prism([(tx-h, ty-h, z0-4.0), (tx+h, ty-h, z0-4.0), (tx+h, ty+h, z0-4.0), (tx-h, ty+h, z0-4.0)],
                [(tx-h, ty-h, z0+apex), (tx+h, ty-h, z0+apex), (tx+h, ty+h, z0+apex), (tx-h, ty+h, z0+apex)],
                brick)
        m.add([(tx-h+1.0, ty-h+1.0, z0+apex-0.2), (tx+h-1.0, ty-h+1.0, z0+apex-0.2),
               (tx+h-1.0, ty+h-1.0, z0+apex-0.2), (tx-h+1.0, ty+h-1.0, z0+apex-0.2)],
              [(0, 1, 2, 3)], dark)
        if lod < 2:
            for s in (-1, 1):
                m.block(tx+s*(h-0.5), ty, z0+apex-0.2, 1.1, 13.0, 2.0 + (0.8 if lod == 0 else 0), brick_dark)
                m.block(tx, ty+s*(h-0.5), z0+apex-0.2, 13.0, 1.1, 2.0 + (0.8 if lod == 0 else 0), brick_dark)

    # Ruined cathedral of St John the Baptist: roofless shell and broken drum.
    cx, cy = 0.0, 0.0
    box_w, box_l = 13.0, 19.0
    m.prism([(cx-box_w, cy-box_l, BASE), (cx+box_w, cy-box_l, BASE),
             (cx+box_w, cy+box_l, BASE), (cx-box_w, cy+box_l, BASE)],
            [(cx-box_w, cy-box_l, 13.0), (cx+box_w, cy-box_l, 13.0),
             (cx+box_w, cy+box_l, 13.0), (cx-box_w, cy+box_l, 13.0)], brick)
    m.prism([(cx-box_w+2.2, cy-box_l+2.2, 12.8), (cx+box_w-2.2, cy-box_l+2.2, 12.8),
             (cx+box_w-2.2, cy+box_l-2.2, 12.8), (cx-box_w+2.2, cy+box_l-2.2, 12.8)],
            [(cx-box_w+2.2, cy-box_l+2.2, 9.0), (cx+box_w-2.2, cy-box_l+2.2, 9.0),
             (cx+box_w-2.2, cy+box_l-2.2, 9.0), (cx-box_w+2.2, cy+box_l-2.2, 9.0)], dark)
    m.prism([(cx-4.0, cy-4.0, 13.0), (cx+4.0, cy-4.0, 13.0),
             (cx+4.0, cy+4.0, 13.0), (cx-4.0, cy+4.0, 13.0)],
            [(cx-4.0, cy-4.0, 16.0), (cx+4.0, cy-4.0, 16.0),
             (cx+4.0, cy+4.0, 16.0), (cx-4.0, cy+4.0, 16.0)], brick_dark)
    if lod == 0:
        for k in range(5):
            m.block(cx-4.0+k*2.0, cy-4.0, 16.0, 1.2, 1.2, 1.5, brick_dark)


if __name__ == "__main__":
    export("oreshek-fortress", SIZE, build, grade=(0.0, 0.0))
