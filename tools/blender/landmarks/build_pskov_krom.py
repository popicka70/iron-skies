"""Pskov Krom (the Pskov Kremlin) — summer 1944.

The citadel on the promontory at the confluence of the Velikaya and Pskova:
stone walls of the twelfth to fifteenth centuries, the Persy (south wall), the
Trinity and Kutekroma towers and the zahab.  Pskov was occupied 8-9 July 1941
and liberated on 23 July 1944 after heavy bombardment; parts of the defensive
walls were destroyed (Big Russian Encyclopaedia; Pskov regional library).  The
model leaves a breach in the river-side curtain and stands the surviving
towers; the Trinity Cathedral and the bell tower are separate authored/generic
buildings inside.

Anchor: relation/4060616 (historic=castle, Q258016), the Krom wall ring.
Oriented envelope 417.651 x 120.571 m, long edge bearing 314.7577 deg.  Wall
walk heights baked from GLO-90 (H0 = 43.323 m MSL); footings below the lowest
river-side sample.  The hidden yard slab is buried.
"""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from landmark_mesh import export, material
from nw_walls import crenellate, offset_equal, orient_cw

SIZE = (417.651, 120.571)
BASE = -13.0
WALL_W = 6.5
WALL_H = 9.0
RING = [
    (203.55, 53.87, -11.02), (191.93, 56.28, -10.53), (102.61, 60.29, -5.3), (60.44, 58.93, -8.06),
    (-14.95, 50.94, -8.26), (-52.99, 49.93, -5.52), (-104.97, 49.61, -3.61), (-114.45, 54.04, -4.38),
    (-124.06, 58.01, -5.13), (-140.84, 60.29, -5.85), (-161.44, 56.58, -5.98), (-164.83, 56.31, -6.05),
    (-166.36, 55.27, -5.97), (-166.82, 53.51, -5.77), (-167.76, 48.75, -5.23), (-166.78, 48.63, -5.18),
    (-174.07, 43.27, -4.78), (-186.73, 29.53, -3.58), (-193.78, 31.13, -4.03), (-196.62, 24.78, -3.6),
    (-193.88, 22.72, -3.3), (-199.7, 9.71, -2.48), (-203.95, 10.46, -2.69), (-207.74, -3.92, -1.63),
    (-203.39, -5.05, -1.43), (-202.46, -21.77, -0.23), (-197.57, -29.45, -0.15), (-195.69, -35.44, -0.25),
    (-196.5, -42.72, -0.53), (-208.83, -46.57, -0.84), (-206.88, -50.75, -0.95), (-192.17, -45.44, -0.53),
    (-191.92, -46.35, -0.57), (-191.14, -47.62, -0.61), (-189.81, -48.64, -0.64), (-188.37, -49.05, -0.63),
    (-186.87, -48.95, -0.58), (-184.49, -47.58, -0.44), (-178.08, -49.32, -0.35), (-167.26, -51.43, -0.12),
    (-158.81, -49.62, 0.42), (-151.33, -45.56, 1.24), (-148.28, -43.05, 1.69), (-143.31, -38.48, 2.3),
    (-139.87, -32.42, 2.19), (-136.22, -28.67, 2.2), (-132.4, -27.94, 2.33), (-128.24, -28.47, 2.16),
    (-124.84, -28.9, 1.91), (-126.87, -41.77, 1.8), (-112.11, -43.5, 0.47), (-109.98, -27.95, 1.05),
    (-20.52, -48.31, -2.46), (-22.36, -51.28, -3.02), (-23.26, -54.27, -3.56), (-23.12, -55.67, -3.8),
    (-22.72, -56.9, -4.0), (-21.31, -58.85, -4.29), (-19.99, -59.76, -4.4), (-19.2, -60.1, -4.44),
    (-16.07, -60.29, -4.38), (-13.22, -58.82, -4.05), (-12.35, -57.83, -3.86), (-11.53, -56.18, -3.56),
    (24.73, -49.7, -1.57), (57.26, -47.46, -0.91), (68.98, -48.5, -1.28), (87.95, -49.96, -2.64),
    (98.06, -50.37, -3.36), (115.74, -47.45, -4.44), (132.67, -40.12, -5.3), (143.96, -31.93, -5.75),
    (158.62, -21.49, -6.25), (168.7, -12.87, -6.17), (179.88, -1.68, -5.64), (187.77, 7.76, -5.13),
    (197.55, 24.82, -6.9), (201.65, 32.8, -8.31), (203.76, 36.57, -8.99), (205.93, 39.61, -9.58),
    (205.92, 40.11, -9.63), (207.88, 41.97, -10.06), (208.65, 44.32, -10.4), (208.83, 47.48, -10.78),
    (207.5, 49.94, -10.94), (205.72, 51.18, -10.91), (203.55, 53.87, -11.02),
]

# The Krom's towers are mapped separately in the extract and stay generic
# records at their own positions; this model is the curtain wall and the
# breach only, so no tower is invented.
TOWERS = []


def signed_area(ring):
    return 0.5 * sum(a[0]*b[1] - b[0]*a[1] for a, b in zip(ring, ring[1:] + ring[:1]))


def build(mesh, lod):
    stone = material("Pskov weathered limestone wall", (0.34, 0.33, 0.305), 0.94)
    stone_dark = material("Damp and soot-dark masonry", (0.20, 0.195, 0.18), 0.95)
    trim = material("Stone coping", (0.28, 0.27, 0.25), 0.93)
    roof = material("Weathered tower caps", (0.05, 0.055, 0.05), 0.82,
                    double_sided=True)
    dark = material("Open tower tops and breach", (0.025, 0.026, 0.028), 0.98,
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

    m.add([(x, y, BASE-0.5) for x, y in ring] + [(x, y, BASE) for x, y in ring],
          [(i, (i+1) % n, n+(i+1) % n, n+i) for i in range(n)]
          + [tuple(reversed(range(n))), tuple(range(n, 2*n))], earth)

    breach = set(range(52, 57))
    for i in range(n):
        if i in breach:
            continue
        j = (i+1) % n
        v = [(ring[i][0], ring[i][1], BASE), (ring[j][0], ring[j][1], BASE),
             (ring[j][0], ring[j][1], tops[j]), (ring[i][0], ring[i][1], tops[i])]
        v2 = [(inner[j][0], inner[j][1], BASE), (inner[i][0], inner[i][1], BASE),
              (inner[i][0], inner[i][1], tops[i]), (inner[j][0], inner[j][1], tops[j])]
        m.add(v, [(3, 2, 1, 0)], stone)
        m.add(v2, [(0, 1, 2, 3)], stone)
        m.add([(ring[i][0], ring[i][1], tops[i]), (ring[j][0], ring[j][1], tops[j]),
               (inner[j][0], inner[j][1], tops[j]), (inner[i][0], inner[i][1], tops[i])],
              [(3, 2, 1, 0)], trim)
    if lod < 2:
        crenellate(m, ring, tops, stone_dark, pitch=(3.2 if lod == 0 else 7.0), height=0.9)

    # Rubble in the breach.
    for k in range(4):
        x = (ring[54][0] + ring[55][0]) / 2 + (k-1.5)*4.0
        y = (ring[54][1] + ring[55][1]) / 2 + (k-1.5)*1.5
        m.block(x, y, dz[54]-3.0, 5.0, 4.0, 2.0 + k % 2, stone_dark)

    for name, tx, ty, apex in TOWERS:
        ci = min(range(n), key=lambda k: math.dist(ring[k], (tx, ty)))
        z0 = dz[ci]
        h = 8.0
        m.prism([(tx-h, ty-h, z0-4.0), (tx+h, ty-h, z0-4.0), (tx+h, ty+h, z0-4.0), (tx-h, ty+h, z0-4.0)],
                [(tx-h, ty-h, z0+apex), (tx+h, ty-h, z0+apex), (tx+h, ty+h, z0+apex), (tx-h, ty+h, z0+apex)],
                stone)
        m.add([(tx-h-0.3, ty-h-0.3, z0+apex-0.3), (tx+h+0.3, ty-h-0.3, z0+apex-0.3),
               (tx+h+0.3, ty+h+0.3, z0+apex-0.3), (tx-h-0.3, ty+h+0.3, z0+apex-0.3)],
              [(3, 2, 1, 0)], trim)
        if lod < 2:
            m.add([(tx-h, ty-h, z0+apex), (tx+h, ty-h, z0+apex), (tx+h, ty+h, z0+apex),
                   (tx-h, ty+h, z0+apex), (tx, ty, z0+apex+10.0)],
                  [(0, 1, 4), (1, 2, 4), (2, 3, 4), (3, 0, 4)], roof)


if __name__ == "__main__":
    export("pskov-krom", SIZE, build, grade=(0.0, 0.0))
