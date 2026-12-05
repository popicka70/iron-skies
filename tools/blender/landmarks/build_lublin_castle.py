"""Lublin castle: cream gatehouse, rose prison wings, round donjon.

The plan is the pinned OSM ward ring way/48500136 ("Zamek w Lublinie")
transcribed into the oriented-envelope model frame (scratch/ring_to_model.py,
heading 344 deg): a U-shaped ward open to the south-west (-Y) with the 14th
century round donjon bulging from the inner face of the west range and the
cream gatehouse closing the ward mouth.  Model axes: +X towards the north
range, the ward mouth towards -Y.

Facts (docs/art/landmark-references.md): the Gothic donjon (from 1341) is the
round tower with a corbelled cornice and lantern seen in the 1860 print; the
courtyard ranges were rebuilt as the 1824-26 starosta/prison wings with
arcaded ground floors, white trim and zinc roofs (checked courtyard photo);
the entrance gatehouse with its twin crenellated turrets and oculus pair is
cream plaster (checked 2015 photo).  Lublin was largely undamaged in 1944, so
the standing appearance is the 1944 exterior.  Colours read off the checked
photos: salmon-rose wing plaster, cream gatehouse and donjon, white trim,
blue-grey zinc roofs.
"""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from concave_cap import prism_ring
from czech_masonry import CzechMasonry
from gothic import face
from landmark_mesh import export, material

SIZE = (64.4, 116.6)
BASE = -6
EAVE = 12.5          # wing eaves under the crenellated parapet
PARAPET = 14.0
DONJON = (-20.6, -3.1)
DONJON_R = 6.3

# Pinned OSM ward ring way/48500136, model-frame metres (origin at the
# oriented envelope centre, +X towards the north range, mouth towards -Y).
RING = [
    (32.2, 51.8), (32.2, 54.3), (29.5, 54.4), (29.5, 53.6), (10.3, 53.9),
    (10.4, 55.3), (11.0, 55.7), (11.1, 57.2), (10.4, 57.8), (9.1, 57.8),
    (8.4, 57.2), (2.7, 57.3), (-4.1, 57.3), (-4.9, 58.3), (-6.4, 58.2),
    (-6.9, 57.5), (-6.8, 56.3), (-6.2, 55.7), (-6.2, 54.4), (-25.3, 54.8),
    (-25.3, 55.7), (-28.0, 55.8), (-28.0, 54.0), (-28.1, 53.1), (-26.9, 53.1),
    (-28.5, 6.2), (-32.1, 6.2), (-32.2, -8.8), (-29.1, -8.9), (-31.1, -55.6),
    (-32.2, -55.7), (-32.1, -58.2), (-29.5, -58.3), (-29.5, -57.5),
    (-18.7, -57.9), (-19.7, -43.2), (-17.8, -11.4), (-19.6, -11.1),
    (-21.1, -10.5), (-22.3, -9.7), (-23.5, -8.6), (-24.3, -7.4), (-25.0, -6.0),
    (-25.4, -4.5), (-25.4, -3.0), (-25.2, -1.4), (-24.8, 0.0), (-24.0, 1.4),
    (-23.0, 2.5), (-21.8, 3.5), (-20.5, 4.2), (-18.9, 4.7), (-17.5, 4.8),
    (-16.2, 42.3), (-7.8, 41.9), (2.6, 41.5), (18.5, 40.9), (16.6, -3.3),
    (14.8, -43.3), (10.2, -43.2), (9.7, -55.5), (26.7, -56.5), (27.1, -49.6),
    (30.3, -49.9), (32.2, -10.6), (29.0, -10.6), (30.8, 51.7),
]
# Outer (ward-side) boundary index ranges for merlons, and the inner
# (courtyard-side) range for the arcade/balustrade.
OUT_WEST = range(25, 37)
OUT_NORTH = range(1, 25)
OUT_EAST = range(56, 64)
INNER = range(37, 56)

# Gatehouse prism: the ward-mouth polygon between the two ring arm feet
# (ring indices 33..37 and 54..56), so the plan stays inside the pinned ring.
GATE = [(-18.7, -57.9), (-19.3, -49.9), (10.0, -49.9), (9.7, -55.5)]


def band_ring(m, ring, z0, z1, mat):
    v, f = [], []
    n = len(ring)
    for i in range(n):
        j = (i + 1) % n
        (x0, y0), (x1, y1) = ring[i], ring[j]
        base = len(v)
        v.extend([(x0, y0, z0), (x1, y1, z0), (x1, y1, z1), (x0, y0, z1)])
        f.append((base, base + 1, base + 2, base + 3))
    m.add(v, f, mat)


def merlons(m, chain, z, mat, pitch, size=(1.3, .7, 1.1)):
    for (x0, y0), (x1, y1) in zip(chain, chain[1:]):
        seg = math.hypot(x1 - x0, y1 - y0)
        n = max(1, int(seg / pitch))
        for k in range(n):
            t0, t1 = k / n, (k + 1) / n
            xa, ya = x0 + (x1 - x0) * t0, y0 + (y1 - y0) * t0
            xb, yb = x0 + (x1 - x0) * t1, y0 + (y1 - y0) * t1
            m.block((xa + xb) / 2, (ya + yb) / 2, z, size[0], size[1],
                    size[2], mat)


def build(m, lod):
    a = CzechMasonry(m, lod, base=BASE,
                     stone=(.76, .50, .46), trim=(.90, .88, .84),
                     roof=(.42, .47, .52))
    cream = material("Lublin cream plaster", (.86, .80, .66), .92,
                     double_sided=True)
    zinc = material("Blue-grey zinc roofs", (.42, .47, .52), .55, .25,
                    double_sided=True)
    white = a.trim
    dark = material("Open reveals and arcades", (.10, .09, .08), .95,
                    double_sided=True)
    glass = a.glass

    # ---- ward ranges: rose prism with zinc cap and crenellated parapet -----
    prism_ring(m, RING, BASE, EAVE, a.wall)
    inset = [(x * .96, y * .96 + 2.0) for x, y in RING]
    prism_ring(m, inset, EAVE - .4, EAVE + 2.6, zinc)
    band_ring(m, RING, EAVE - 1.6, EAVE - 1.1, white)
    band_ring(m, [(x * 1.015, y * 1.015) for x, y in RING],
              PARAPET - .8, PARAPET - .3, white)
    if lod < 2:
        for chain in ([RING[i] for i in OUT_WEST], [RING[i] for i in OUT_NORTH],
                      [RING[i] for i in OUT_EAST]):
            merlons(m, chain, PARAPET, a.wall, (2.6, 4.0)[lod])
        # courtyard face: arcaded ground floor and balustrade above
        inner = [RING[i] for i in INNER]
        for (x0, y0), (x1, y1) in zip(inner, inner[1:]):
            seg = math.hypot(x1 - x0, y1 - y0)
            n = max(1, int(seg / 4.5))
            for k in range(n):
                t = (k + .5) / n
                xa, ya = x0 + (x1 - x0) * t, y0 + (y1 - y0) * t
                ang = math.atan2(y1 - y0, x1 - x0)
                f = face(xa, ya, 0, math.sin(ang), -math.cos(ang))
                if lod == 0:
                    pts = [(-.9, 0), (.9, 0)] + [
                        (.9 * math.cos(t2), 2.2 + .9 * math.sin(t2))
                        for t2 in (i * math.pi / 6 for i in range(7))]
                    m.add([f(u, .3 + z, .06) for u, z in pts],
                          [tuple(range(len(pts)))], dark)
            m.beam((x0, y0, 6.4), (x1, y1, 6.4), .14, white, depth=.4)

    # ---- corner turrets on the ward corners --------------------------------
    for cx, cy in ((-30.2, -56.6), (-29.4, 54.6), (30.8, 52.6), (26.0, -51.0)):
        a.round_stage(cx, cy, [(BASE, 1.9), (16.5, 1.9)], cream, 8)
        a.round_stage(cx, cy, [(16.5, 2.2), (17.3, 2.2)], cream, 8)
        if lod < 2:
            merlons(m, [(cx + 2.0 * math.cos(math.tau * i / 8),
                         cy + 2.0 * math.sin(math.tau * i / 8))
                        for i in range(9)], 17.3, cream, 1.7)
            a.m.beam((cx, cy, 17.3), (cx, cy, 19.6), .07, a.metal)

    # ---- gatehouse closing the ward mouth ----------------------------------
    prism_ring(m, GATE, BASE, 15.5, cream)
    band_ring(m, GATE, 14.6, 15.2, white)
    if lod < 2:
        # detail plane on the raked front edge of the gate prism
        gf = face(-4.5, -56.7, 0, -0.0842, -0.9966)
        # pointed Gothic portal void
        pts = [(-2.6, 0), (2.6, 0), (2.6, 4.5)] + [
            (2.6 * math.cos(t), 4.5 + 3.4 * math.sin(t))
            for t in (i * math.pi / 8 for i in range(9))] + [(-2.6, 4.5)]
        m.add([gf(u, z, .06) for u, z in pts], [tuple(range(len(pts)))], dark)
        for (u0, z0), (u1, z1) in zip(pts, pts[1:]):
            m.beam(gf(u0, z0, .12), gf(u1, z1, .12), .22, white)
        for cu in (-8.5, 8.5):           # oculus pair, checked photo
            ring = [(cu + 1.3 * math.cos(math.tau * i / 12),
                     9.6 + 1.3 * math.sin(math.tau * i / 12)) for i in range(12)]
            m.add([gf(u, z, .05) for u, z in ring],
                  [tuple(range(12))], white)
            ring2 = [(cu + .7 * math.cos(math.tau * i / 10),
                      9.6 + .7 * math.sin(math.tau * i / 10)) for i in range(10)]
            m.add([gf(u, z, .09) for u, z in ring2],
                  [tuple(range(10))], dark)
        for chain in ([GATE[3], GATE[0]], [GATE[0], GATE[1]],
                      [GATE[2], GATE[3]]):
            merlons(m, chain, 15.5, cream, 2.6)
        for gx, gy in ((-18.2, -56.8), (9.2, -54.6)):  # gate corner turrets
            a.round_stage(gx, gy, [(BASE, 2.3), (19.5, 2.3)], cream, 10)
            a.round_stage(gx, gy, [(19.5, 2.6), (20.4, 2.6)], cream, 10)
            if lod == 0:
                merlons(m, [(gx + 2.4 * math.cos(math.tau * i / 10),
                             gy + 2.4 * math.sin(math.tau * i / 10))
                            for i in range(11)], 20.4, cream, 1.6)
                a.m.beam((gx, gy, 20.4), (gx, gy, 22.6), .07, a.metal)

    # ---- round donjon: shaft, corbelled cornice, upper stage and lantern ---
    dx, dy = DONJON
    a.round_stage(dx, dy, [(BASE, DONJON_R), (22.0, DONJON_R)], cream, 16)
    a.round_stage(dx, dy, [(22.0, DONJON_R), (22.8, DONJON_R + .8),
                           (23.6, DONJON_R + .8)], white, 16)
    a.round_stage(dx, dy, [(23.6, DONJON_R - .8), (26.8, DONJON_R - 1.2)],
                  cream, 16)
    a.round_stage(dx, dy, [(26.8, DONJON_R - .9), (27.4, DONJON_R - .9)],
                  white, 16)
    a.round_stage(dx, dy, [(27.4, 1.6), (28.6, 1.6)], cream, 10)
    a.round_stage(dx, dy, [(28.6, 1.2), (29.6, .2)], zinc, 10)
    if lod < 2:
        for i in range(8):
            ang = math.tau * i / 8
            u, v = math.cos(ang), math.sin(ang)
            f = face(dx + (DONJON_R - .1) * u, dy + (DONJON_R - .1) * v,
                     0, u, v)
            m.add([f(dz, zz, .05) for dz, zz in
                   ((-.45, 14.0), (.45, 14.0), (.45, 17.5), (-.45, 17.5))],
                  [(0, 1, 2, 3)], dark)
        a.m.beam((dx, dy, 29.6), (dx, dy, 31.2), .08, a.metal)


if __name__ == "__main__":
    export("lublin-castle", SIZE, build, grade=(0, -30))
