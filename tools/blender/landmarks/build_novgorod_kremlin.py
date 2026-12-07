"""Novgorod Kremlin (Detinets) and its nine surviving towers — January 1944 ruin.

The brick-and-limestone fortress on the Volkhov hill: 1,487 m of walls 8-15 m
high and 3.6-6.5 m thick, 12.1 ha, nine surviving towers of the fifteenth-
century twelve, the tallest (Kukui) 41 m (Novgorod museum; culture.ru;
ru.wikipedia "Новгородский детинец").  Occupied 15/19 August 1941, liberated
20 January 1944.  The 1944 survey records the wall "with a huge hole", the
Spasskaya tower, the belfry and the museum half-ruined; the Kukryniksy saw the
wall breach and the stripped St Sophia dome from across the Volkhov.  The
model therefore shows a breached curtain, Spasskaya and Kukui open-topped, the
other towers standing under weathered caps.  The interior buildings and St
Sophia stay generic; St Sophia is a separate authored entry.

Anchor: way/26333895 (historic=castle, Q1277545), the wall ring; oriented
envelope 588.779 x 286.983 m, long edge bearing 348.9786 deg.  Wall walk
heights are baked from the GLO-90 ground (H0 = 33.253 m MSL); footings reach
below the lowest ring sample.  The hidden yard slab is buried.
"""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from landmark_mesh import export, material
from nw_walls import band, cap, crenellate, orient_cw, offset_equal

SIZE = (588.779, 286.983)
BASE = -10.0
WALL_W = 7.0
WALL_H = 11.5
RING = [
    (-248.58, -138.32, -8.08), (-264.31, -129.92, -7.8), (-268.19, -133.86, -8.24), (-279.22, -122.95, -7.77),
    (-275.86, -119.55, -7.36), (-280.54, -113.26, -7.05), (-286.86, -102.43, -6.47), (-291.42, -85.85, -5.91),
    (-292.1, -60.99, -5.36), (-294.39, -60.97, -5.53), (-294.28, -45.45, -5.18), (-291.17, -45.49, -4.96),
    (-287.02, -30.01, -4.21), (-280.34, -9.85, -3.42), (-273.27, 6.63, -3.05), (-266.15, 21.37, -3.01),
    (-268.68, 23.67, -3.24), (-257.99, 35.43, -3.7), (-254.86, 32.58, -3.35), (-211.89, 72.19, -5.14),
    (-214.93, 75.97, -5.65), (-202.56, 85.94, -5.81), (-199.41, 82.03, -5.3), (-146.05, 108.4, -4.66),
    (-148.77, 114.62, -5.22), (-134.21, 120.97, -5.19), (-131.38, 114.49, -4.7), (-100.19, 129.81, -5.05),
    (-93.48, 132.14, -5.04), (-82.76, 133.29, -4.77), (-70.35, 134.01, -4.35), (-43.88, 133.66, -3.66),
    (-43.56, 143.49, -4.81), (-27.68, 142.97, -4.45), (-27.95, 134.62, -3.46), (16.16, 131.48, -2.24),
    (29.21, 128.38, -1.62), (78.91, 117.42, -1.4), (86.97, 115.6, -1.56), (106.96, 109.94, -2.06),
    (230.27, 59.55, -3.37), (230.89, 61.54, -3.52), (235.1, 65.58, -4.01), (240.57, 66.41, -4.4),
    (244.73, 64.32, -4.54), (247.48, 58.66, -4.38), (245.82, 52.76, -3.94), (243.74, 50.75, -3.7),
    (261.06, 43.15, -4.27), (273.43, 30.65, -4.53), (281.44, 19.39, -4.54), (287.01, 5.63, -4.3),
    (292.04, 4.33, -4.19), (294.39, -1.45, -4.11), (293.14, -7.38, -4.37), (292.18, -7.87, -4.32),
    (293.02, -19.28, -4.4), (293.61, -39.43, -4.53), (291.67, -57.2, -4.58), (288.61, -80.55, -4.95),
    (282.67, -95.64, -5.2), (276.69, -105.59, -5.39), (264.06, -117.81, -5.59), (264.81, -119.15, -5.69),
    (267.38, -123.69, -6.03), (253.55, -131.46, -6.11), (251.38, -127.59, -5.79), (177.4, -140.83, -5.72),
    (136.93, -143.49, -5.15), (121.82, -142.77, -5.22), (118.07, -142.59, -5.25), (71.27, -137.6, -5.06),
    (42.14, -132.94, -4.91), (-35.86, -119.45, -5.73), (-78.06, -120.57, -7.75), (-81.17, -121.22, -7.76),
    (-117.61, -128.82, -7.66), (-151.25, -135.37, -7.39), (-181.03, -141.25, -7.31), (-201.79, -143.49, -7.72),
    (-221.89, -142.76, -7.92), (-248.58, -138.32, -8.08),
]

# name, x, y, side, apex above the local wall base, roof ('open', 'tent', 'hip')
TOWERS = [
    ("Spasskaya", -286.39, -53.28, 16.0, 22.0, "open"),
    ("Dvortsovaya", -268.12, -122.75, 16.0, 20.0, "hip"),
    ("Zlatoustovskaya", -35.87, 135.48, 16.0, 18.0, "tent"),
    ("Kukui", -203.88, 74.91, 16.5, 35.0, "open"),
    ("Knyazhaya", -257.60, 24.32, 16.0, 18.0, "tent"),
    ("Pokrovskaya", -139.29, 112.67, 16.0, 18.0, "tent"),
    ("Vladimirskaya", 256.66, -120.81, 16.0, 20.0, "hip"),
    ("Fedorovskaya", 285.89, -2.13, 17.0, 20.0, "tent"),
    ("Mitropolichya", 238.79, 57.85, 17.0, 19.0, "hip"),
]
# Wall-run indices removed for the documented breach (south-west curtain).
BREACH = range(26, 31)


def signed_area(ring):
    return 0.5 * sum(a[0]*b[1] - b[0]*a[1] for a, b in zip(ring, ring[1:] + ring[:1]))


def build(mesh, lod):
    brick = material("Novgorod weathered red-brown brick", (0.135, 0.052, 0.035), 0.95)
    brick_dark = material("Soot-dark brick and breach", (0.07, 0.03, 0.022), 0.96)
    stone = material("Limestone and rubble base", (0.25, 0.245, 0.23), 0.93)
    trim = material("Stone coping", (0.215, 0.205, 0.19), 0.93)
    roof = material("Weathered tower roofs", (0.045, 0.052, 0.05), 0.82, 0.05,
                    double_sided=True)
    dark = material("Open tower tops and embrasures", (0.025, 0.026, 0.028), 0.98,
                    double_sided=True)
    earth = material("Hidden yard earth", (0.105, 0.09, 0.07), 0.98)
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
    itops = tops

    # Hidden yard slab below the lowest terrain.
    m.add([(x, y, BASE-0.5) for x, y in ring] + [(x, y, BASE) for x, y in ring],
          [(i, (i+1) % n, n+(i+1) % n, n+i) for i in range(n)]
          + [tuple(reversed(range(n))), tuple(range(n, 2*n))], earth)

    # Curtain wall with the south-west breach left open.
    for i in range(n):
        if i in BREACH:
            continue
        j = (i+1) % n
        v = [(ring[i][0], ring[i][1], BASE), (ring[j][0], ring[j][1], BASE),
             (ring[j][0], ring[j][1], tops[j]), (ring[i][0], ring[i][1], tops[i])]
        v2 = [(inner[j][0], inner[j][1], BASE), (inner[i][0], inner[i][1], BASE),
              (inner[i][0], inner[i][1], itops[i]), (inner[j][0], inner[j][1], itops[j])]
        m.add(v, [(3, 2, 1, 0)], brick)
        m.add(v2, [(0, 1, 2, 3)], brick)
        # wall walk cap
        m.add([(ring[i][0], ring[i][1], tops[i]), (ring[j][0], ring[j][1], tops[j]),
               (inner[j][0], inner[j][1], itops[j]), (inner[i][0], inner[i][1], itops[i])],
              [(3, 2, 1, 0)], trim)
    if lod < 2:
        crenellate(m, ring, tops, brick_dark, pitch=3.4, height=1.05)

    # Rubble in the breach.
    for k in range(5):
        x = (ring[28][0] + ring[29][0]) / 2 + (k-2)*4.0
        y = (ring[28][1] + ring[29][1]) / 2 + (k-2)*1.5
        m.block(x, y, dz[28]-3.0, 5.0, 4.0, 2.5 + (k % 2), brick_dark)

    # Nine towers on their pinned OSM centres.
    for name, tx, ty, side, apex, kind in TOWERS:
        ci = min(range(n), key=lambda k: math.dist(ring[k], (tx, ty)))
        z0 = dz[ci]
        h = side/2
        m.prism([(tx-h, ty-h, z0-4.0), (tx+h, ty-h, z0-4.0), (tx+h, ty+h, z0-4.0), (tx-h, ty+h, z0-4.0)],
                [(tx-h, ty-h, z0+apex), (tx+h, ty-h, z0+apex), (tx+h, ty+h, z0+apex), (tx-h, ty+h, z0+apex)],
                brick)
        m.add([(tx-h-0.3, ty-h-0.3, z0+apex-0.3), (tx+h+0.3, ty-h-0.3, z0+apex-0.3),
               (tx+h+0.3, ty+h+0.3, z0+apex-0.3), (tx-h-0.3, ty+h+0.3, z0+apex-0.3)],
              [(3, 2, 1, 0)], trim)
        if kind == "open":
            m.add([(tx-h+0.9, ty-h+0.9, z0+apex-0.25), (tx+h-0.9, ty-h+0.9, z0+apex-0.25),
                   (tx+h-0.9, ty+h-0.9, z0+apex-0.25), (tx-h+0.9, ty+h-0.9, z0+apex-0.25)],
                  [(0, 1, 2, 3)], dark)
            # broken merlons
            for s in (-1, 1):
                m.block(tx+s*(h-0.5), ty, z0+apex-0.2, 1.0, side-1.0, 1.2, brick_dark)
                m.block(tx, ty+s*(h-0.5), z0+apex-0.2, side-1.0, 1.0, 1.2, brick_dark)
        elif kind == "tent":
            m.add([(tx-h, ty-h, z0+apex), (tx+h, ty-h, z0+apex), (tx+h, ty+h, z0+apex),
                   (tx-h, ty+h, z0+apex), (tx, ty, z0+apex+side*0.85)],
                  [(0, 1, 4), (1, 2, 4), (2, 3, 4), (3, 0, 4)], roof)
        else:
            m.add([(tx-h, ty-h, z0+apex), (tx+h, ty-h, z0+apex), (tx+h, ty+h, z0+apex),
                   (tx-h, ty+h, z0+apex), (tx-h+2.2, ty, z0+apex+side*0.55),
                   (tx+h-2.2, ty, z0+apex+side*0.55)],
                  [(0, 1, 5, 4), (1, 2, 5), (2, 3, 4, 5), (3, 0, 4)], roof)
        # dark window bands
        if lod == 0:
            for s in (-1, 1):
                m.add([(tx-h-0.05, ty+s*2.6-0.6, z0+7.0), (tx-h-0.05, ty+s*2.6+0.6, z0+7.0),
                       (tx-h-0.05, ty+s*2.6+0.6, z0+9.2), (tx-h-0.05, ty+s*2.6-0.6, z0+9.2)],
                      [(0, 1, 2, 3) if s > 0 else (3, 2, 1, 0)], dark)


if __name__ == "__main__":
    export("novgorod-kremlin", SIZE, build, grade=(0.0, 0.0))
