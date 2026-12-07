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
walk height set 7.5 m over the yard; the game ground here is the 30 m tile set
(H0 = 49.482 m MSL, not the 43.323 m GLO-90); footings below the lowest
river-side sample.  The hidden yard slab is buried.
"""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from landmark_mesh import export, material
from masonry import section
from nw_walls import crenellate, offset_equal, orient_cw

SIZE = (417.651, 120.571)
BASE = -30.0          # fit-check slab and footings, far below the outer slope
WALL_W = 5.5          # cited 2.5-6 m
WALK_DZ = 7.5         # wall walk: 7.5 m over the citadel yard (cited 6-8 m)
RING = [
    (203.55, 53.87, -17.36), (191.93, 56.28, -16.88), (102.61, 60.29, -11.95), (60.44, 58.93, -12.39),
    (-14.95, 50.94, -9.08), (-52.99, 49.93, -7.01), (-104.97, 49.61, -8.16), (-114.45, 54.04, -9.88),
    (-124.06, 58.01, -11.84), (-140.84, 60.29, -13.29), (-161.44, 56.58, -12.25), (-164.83, 56.31, -12.27),
    (-166.36, 55.27, -12.08), (-166.82, 53.51, -11.72), (-167.76, 48.75, -10.73), (-166.78, 48.63, -10.68),
    (-174.07, 43.27, -9.71), (-186.73, 29.53, -8.01), (-193.78, 31.13, -8.78), (-196.62, 24.78, -8.12),
    (-193.88, 22.72, -7.65), (-199.7, 9.71, -6.66), (-203.95, 10.46, -7.16), (-207.74, -3.92, -6.75),
    (-203.39, -5.05, -6.29), (-202.46, -21.77, -5.41), (-197.57, -29.45, -4.58), (-195.69, -35.44, -4.42),
    (-196.5, -42.72, -4.52), (-208.83, -46.57, -5.09), (-206.88, -50.75, -5.1), (-192.17, -45.44, -4.34),
    (-191.92, -46.35, -4.34), (-191.14, -47.62, -4.32), (-189.81, -48.64, -4.27), (-188.37, -49.05, -4.19),
    (-186.87, -48.95, -4.1), (-184.49, -47.58, -3.94), (-178.08, -49.32, -3.57), (-167.26, -51.43, -3.92),
    (-158.81, -49.62, -4.06), (-151.33, -45.56, -3.8), (-148.28, -43.05, -3.59), (-143.31, -38.48, -3.33),
    (-139.87, -32.42, -3.12), (-136.22, -28.67, -3.05), (-132.4, -27.94, -3.11), (-128.24, -28.47, -3.22),
    (-124.84, -28.9, -3.29), (-126.87, -41.77, -3.92), (-112.11, -43.5, -5.11), (-109.98, -27.95, -3.33),
    (-20.52, -48.31, -6.53), (-22.36, -51.28, -7.58), (-23.26, -54.27, -8.57), (-23.12, -55.67, -8.99),
    (-22.72, -56.9, -9.34), (-21.31, -58.85, -9.84), (-19.99, -59.76, -10.02), (-19.2, -60.1, -10.05),
    (-16.07, -60.29, -9.82), (-13.22, -58.82, -9.06), (-12.35, -57.83, -8.65), (-11.53, -56.18, -8.05),
    (24.73, -49.7, -5.39), (57.26, -47.46, -5.92), (68.98, -48.5, -6.42), (87.95, -49.96, -7.94),
    (98.06, -50.37, -9.12), (115.74, -47.45, -9.83), (132.67, -40.12, -8.94), (143.96, -31.93, -7.73),
    (158.62, -21.49, -8.35), (168.7, -12.87, -8.52), (179.88, -1.68, -8.95), (187.77, 7.76, -9.19),
    (197.55, 24.82, -11.82), (201.65, 32.8, -13.45), (203.76, 36.57, -14.25), (205.93, 39.61, -14.94),
    (205.92, 40.11, -15.02), (207.88, 41.97, -15.49), (208.65, 44.32, -15.96), (208.83, 47.48, -16.55),
    (207.5, 49.94, -16.91), (205.72, 51.18, -17.01), (203.55, 53.87, -17.36),
]

# The Krom's own towers are not mapped as separate building footprints in the
# pinned extract, so none is invented here.
TOWERS = []

# Trinity belfry (relation/4060614, 1803-06, 55 m, 13.3 x 13.2 m) in the model
# frame, built into the east wall.  Its OSM ring includes the wall slot.
BELFRY = (-117.83, -30.92, -3.45)  # 30 m DEM base


def signed_area(ring):
    return 0.5 * sum(a[0]*b[1] - b[0]*a[1] for a, b in zip(ring, ring[1:] + ring[:1]))


def build(mesh, lod):
    stone = material("Pskov weathered limestone wall", (0.205, 0.195, 0.18), 0.95)
    stone_dark = material("Damp and soot-dark masonry", (0.125, 0.12, 0.11), 0.96)
    trim = material("Stone coping", (0.235, 0.225, 0.205), 0.94)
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
    # The wall walk is level round the citadel (the OSM line is the outer foot
    # of the wall, 6-10 m below the yard); the visible height above the outer
    # slope then reaches the cited 17 m on the Persi side.
    tops = [WALK_DZ] * n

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
        if lod < 2:
            m.add([(tx-h, ty-h, z0+apex), (tx+h, ty-h, z0+apex), (tx+h, ty+h, z0+apex),
                   (tx-h, ty+h, z0+apex), (tx, ty, z0+apex+10.0)],
                  [(0, 1, 4), (1, 2, 4), (2, 3, 4), (3, 0, 4)], roof)

    # Trinity belfry, built into the east wall (relation/4060614).
    bx, by, bz = BELFRY
    bw, bl = 13.3, 13.2
    plaster = material("Belfry lime plaster", (0.60, 0.58, 0.52), 0.92)
    m.prism([(bx-bw/2, by-bl/2, bz-4.0), (bx+bw/2, by-bl/2, bz-4.0),
             (bx+bw/2, by+bl/2, bz-4.0), (bx-bw/2, by+bl/2, bz-4.0)],
            [(bx-bw/2, by-bl/2, bz+30.0), (bx+bw/2, by-bl/2, bz+30.0),
             (bx+bw/2, by+bl/2, bz+30.0), (bx-bw/2, by+bl/2, bz+30.0)], plaster)
    if lod < 2:
        # Five storeys of small windows (the lower shaft is tower-like).
        for level in (5.0, 10.0, 15.0, 20.0, 25.0):
            for face, (nx, ny) in (("S", (0, -1)), ("N", (0, 1)), ("E", (1, 0)), ("W", (-1, 0))):
                for k in (-3.0, 3.0):
                    cx = bx + (k if nx == 0 else nx*(bw/2 + 0.1))
                    cy = by + (k if ny == 0 else ny*(bl/2 + 0.1))
                    m.add([(cx-0.55, cy-0.55, bz+level), (cx+0.55, cy-0.55, bz+level),
                           (cx+0.55, cy+0.55, bz+level+1.9), (cx-0.55, cy+0.55, bz+level+1.9)],
                          [(0, 1, 2, 3)], dark)
        # Belfry stage with two arched openings per face.
        m.block(bx, by, bz+30.0, bw+0.4, bl+0.4, 1.1, trim)
        m.block(bx, by, bz+31.1, bw, bl, 7.0, plaster)
        for k in (-3.2, 3.2):
            for cx, cy, w, l in ((bx+k, by-bl/2-0.1, 3.4, 0.3), (bx+k, by+bl/2+0.1, 3.4, 0.3),
                                 (bx-bw/2-0.1, by+k, 0.3, 3.4), (bx+bw/2+0.1, by+k, 0.3, 3.4)):
                m.prism([(cx-w/2, cy-l/2, bz+32.0), (cx+w/2, cy-l/2, bz+32.0),
                         (cx+w/2, cy+l/2, bz+32.0), (cx-w/2, cy+l/2, bz+32.0)],
                        [(cx-w/2, cy-l/2, bz+37.4), (cx+w/2, cy-l/2, bz+37.4),
                         (cx+w/2, cy+l/2, bz+37.4), (cx-w/2, cy+l/2, bz+37.4)], dark)
        m.block(bx, by, bz+38.1, bw+0.6, bl+0.6, 1.0, trim)
        # Clock attic (octagon) and the thin early-19th-century spire.
        section(m, bx, by, [(bz+39.1, 6.6), (bz+40.2, 6.7), (bz+45.6, 5.4), (bz+46.4, 4.6)], plaster, 8, math.pi/8)
        for i in range(4):
            a = math.pi/2*i + math.pi/4
            cx, cy = bx + 5.9*math.cos(a), by + 5.9*math.sin(a)
            m.block(cx, cy, bz+41.6, 1.6, 1.6, 2.0, dark)
        section(m, bx, by, [(bz+46.4, 4.4), (bz+47.2, 3.9), (bz+54.2, 0.32), (bz+55.0, 0.18)], roof, 8, math.pi/8)
        m.beam((bx, by, bz+55.0), (bx, by, bz+56.2), 0.22, trim, sides=4)


if __name__ == "__main__":
    export("pskov-krom", SIZE, build, grade=(0.0, 0.0))
