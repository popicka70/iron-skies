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
Wall-walk heights baked from the game's 30 m tile set (H0 = 9.482 m MSL;
GLO-90 gives 9.647).  The island itself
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
# Fit-check slab / wall footings.  Round 2 sank it from -9.5 m (which put the
# slab top at +0.15 m MSL, i.e. lake level, and its edge read as a dark rim at
# the shore) to -25 m, far below the lake and the 4.0-8.5 m island.
BASE = -25.0
WALL_W = 5.0           # 4.5 m at the base plus the coping
WALL_H = 12.0          # cited mean wall height from the foot (Kirpichnikov & Savkov)
RING = [
    (-86.85, 63.5, -1.09), (-88.34, 66.56, -1.55), (-91.84, 73.58, -2.59), (-79.28, 79.77, -2.64),
    (-73.73, 68.57, -1.03), (47.12, 81.96, -1.51), (74.29, 79.88, -1.5), (150.5, 74.63, -1.73),
    (152.8, 78.56, -2.07), (155.74, 80.78, -2.34), (159.9, 81.9, -2.59), (163.91, 81.36, -2.74),
    (167.01, 79.68, -2.79), (169.48, 76.93, -2.74), (170.79, 73.77, -2.61), (171.02, 70.48, -2.69),
    (170.27, 67.36, -2.72), (168.33, 64.3, -2.64), (166.13, 62.47, -2.5), (162.71, 61.09, -2.24),
    (159.53, 60.91, -1.96), (149.26, 27.07, -1.42), (118.5, -67.4, -1.88), (120.51, -69.82, -2.21),
    (121.51, -73.63, -2.58), (121.0, -76.61, -2.77), (119.09, -79.59, -2.85), (116.49, -81.33, -2.79),
    (113.64, -81.96, -2.63), (109.79, -81.18, -2.29), (107.07, -79.11, -1.94), (105.14, -74.82, -1.47),
    (56.32, -74.07, -0.28), (54.82, -74.05, -0.29), (50.17, -73.98, -0.31), (15.5, -73.45, -0.08),
    (15.45, -77.15, -0.36), (14.14, -79.75, -0.55), (11.04, -81.96, -0.72), (7.22, -81.61, -0.7),
    (4.6, -79.7, -0.56), (2.73, -77.17, -0.37), (2.78, -73.26, -0.09), (-151.18, 4.74, -1.66),
    (-154.07, 2.0, -1.85), (-157.04, 0.65, -2.01), (-160.95, 0.28, -2.17), (-164.59, 1.22, -2.26),
    (-167.78, 3.42, -2.28), (-168.74, 4.86, -2.25), (-170.22, 7.08, -2.21), (-171.02, 10.91, -2.17),
    (-170.41, 14.85, -2.31), (-168.49, 18.25, -2.35), (-164.97, 21.02, -2.27), (-161.17, 22.13, -2.1),
    (-157.25, 21.8, -1.86), (-153.5, 20.0, -1.53), (-124.97, 38.63, -0.29), (-89.37, 61.86, -1.04),
    (-86.85, 63.5, -1.09),
]

TOWERS = [
    # (name, x, y, apex above the ring ground, radius / half-size, kind).
    # Three of the four surviving towers are round, 16 m in diameter at the
    # base, with walls up to 6 m thick (Golovina); only the gate tower
    # Gosudareva is rectangular (Kirpichnikov & Savkov; ru.wikipedia).  The
    # 14-16 m tower height is the cited mean; their tent roofs and upper
    # stages are gone in the 1944 ruin.
    ("Gosudareva", -81.58, 68.65, 16.0, (8.9, 7.0), "rect"),
    ("Korolevskaya", 160.56, 71.38, 16.0, 8.0, "round"),
    ("Flazhnaya", 113.32, -73.74, 14.0, 8.0, "round"),
    ("Golovina", -160.03, 11.20, 16.0, 8.0, "round"),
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

    # Four roofless towers: three round shafts (16 m diameter, as mapped) and
    # the rectangular gate tower; every top is broken open in the ruin.
    for name, tx, ty, apex, size, kind in TOWERS:
        ci = min(range(n), key=lambda k: math.dist(ring[k], (tx, ty)))
        z0 = dz[ci]
        if kind == "round":
            r = size
            k = 16
            lo = [(tx + r*math.cos(math.tau*i/k), ty + r*math.sin(math.tau*i/k), z0-5.0)
                  for i in range(k)]
            hi = [(x, y, z0+apex) for x, y, _ in lo]
            m.prism(lo, hi, brick)
            inner = [(tx + (r-1.2)*math.cos(math.tau*i/k), ty + (r-1.2)*math.sin(math.tau*i/k),
                      z0+apex-0.25) for i in range(k)]
            m.add(inner, [tuple(range(k))], dark)
            if lod < 2:
                # Broken merlons: six surviving stumps round the shell.
                for i in range(0, k, 3):
                    a = math.tau*i/k
                    bx, by = tx + (r-0.9)*math.cos(a), ty + (r-0.9)*math.sin(a)
                    m.block(bx, by, z0+apex-0.2, 2.2, 2.2, 1.6 + (0.7 if lod == 0 else 0), brick_dark)
        else:
            hw, hl = size
            lo = [(tx-hw, ty-hl, z0-4.0), (tx+hw, ty-hl, z0-4.0),
                  (tx+hw, ty+hl, z0-4.0), (tx-hw, ty+hl, z0-4.0)]
            hi = [(x, y, z0+apex) for x, y, _ in lo]
            m.prism(lo, hi, brick)
            m.add([(tx-hw+1.0, ty-hl+1.0, z0+apex-0.2), (tx+hw-1.0, ty-hl+1.0, z0+apex-0.2),
                   (tx+hw-1.0, ty+hl-1.0, z0+apex-0.2), (tx-hw+1.0, ty+hl-1.0, z0+apex-0.2)],
                  [(0, 1, 2, 3)], dark)
            if lod < 2:
                for s in (-1, 1):
                    m.block(tx+s*(hw-0.5), ty, z0+apex-0.2, 1.1, 2*hl-1.0,
                            2.0 + (0.8 if lod == 0 else 0), brick_dark)
                    m.block(tx, ty+s*(hl-0.5), z0+apex-0.2, 2*hw-1.0, 1.1,
                            2.0 + (0.8 if lod == 0 else 0), brick_dark)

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
