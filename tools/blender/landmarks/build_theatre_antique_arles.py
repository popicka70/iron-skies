"""Theatre antique d'Arles — June 1944 (spec 0010, provence-1944).

The pinned PACA extract maps the Roman theatre as way/155036483
(amenity=theatre, building=yes, historic=archaeological_site, ruins=yes,
Q972128): a 105.32 x 56.71 m oriented envelope at 182.8580 deg.  The theatre of
Arelate was built in the first century BC, with a cavea about 100 m across and
a stage wall; only the lower seating, the orchestra and two columns of the
stage wall survive today.  It was already this ruin in 1944.

Frame: model_placement's oriented-envelope frame, origin = envelope centre,
+X bearing 182.8580 deg (towards the stage wall / south), +Y the cross axis.
The cavea is the half-ellipse on -X, stepped from 8 m at the outer edge down to
the orchestra at 0; the stage wall and the two columns are on +X.  The 30 m tile
set samples 22.2-30.5 m over the footprint (24.5 m at the centre).  A hidden
slab 3 m below grade fills the OSM ring for the plan check (Carcassonne
precedent); it never renders.

Run:
  flock /tmp/iron-skies-blender.lock blender -b --threads 6 --python-exit-code 1 \
      --python tools/blender/landmarks/build_theatre_antique_arles.py
"""
from __future__ import annotations

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from landmark_mesh import export, material
from roman_arena import flat_ring, riser_ring

SIZE = (105.32, 56.71)
BASE = -3.0

RING = [
    (49.3, -4.8), (52.7, -28.1), (50.5, -28.4), (48.7, -15.4),
    (-50.9, -28.4), (-52.7, -16.3), (-47.2, 3.1), (-38.5, 15.6),
    (-30.8, 22.1), (-4.3, 28.4), (9.2, 28.2), (9.2, 16.0), (16.4, 17.2),
    (20.0, 23.5), (33.2, 18.9), (43.9, 6.6),
]


def sector(m, a_out, b_out, a_in, b_in, z, n, mat, theta0, theta1):
    for i in range(n):
        t0 = theta0 + (theta1 - theta0) * i / n
        t1 = theta0 + (theta1 - theta0) * (i + 1) / n
        pts = [(a_out * math.cos(t0), b_out * math.sin(t0), z),
               (a_out * math.cos(t1), b_out * math.sin(t1), z),
               (a_in * math.cos(t1), b_in * math.sin(t1), z),
               (a_in * math.cos(t0), b_in * math.sin(t0), z)]
        m.add(pts, [(0, 1, 2, 3)], mat)


def riser(m, a, b, z0, z1, n, mat, theta0, theta1):
    for i in range(n):
        t0 = theta0 + (theta1 - theta0) * i / n
        t1 = theta0 + (theta1 - theta0) * (i + 1) / n
        pts = [(a * math.cos(t0), b * math.sin(t0), z0),
               (a * math.cos(t1), b * math.sin(t1), z0),
               (a * math.cos(t1), b * math.sin(t1), z1),
               (a * math.cos(t0), b * math.sin(t0), z1)]
        m.add(pts, [(0, 1, 2, 3)], mat)


def disc(m, a, b, z0, z1, n, mat):
    pts = [(a * math.cos(math.tau * i / n), b * math.sin(math.tau * i / n))
           for i in range(n)]
    m.prism([(x, y, z0) for x, y in pts],
            [(x, y, z1) for x, y in pts], mat)


def column(m, x, y, z0, z1, r, mat, trim, n=10):
    m.block(x, y, z0, r * 2.4, r * 2.4, .6, trim)
    m.prism([(x + r * math.cos(math.tau * i / n),
              y + r * math.sin(math.tau * i / n), z0 + .6)
             for i in range(n)],
            [(x + r * .86 * math.cos(math.tau * i / n),
              y + r * .86 * math.sin(math.tau * i / n), z1 - .7)
             for i in range(n)], mat)
    m.block(x, y, z1 - .7, r * 2.6, r * 2.6, .7, trim)


def build(m, lod):
    wall = material("Arles theatre limestone", (.43, .35, .19), .93,
                    double_sided=True)
    trim = material("Arles theatre dressings", (.50, .41, .23), .91,
                    double_sided=True)
    seat = material("Cavea seating", (.40, .32, .16), .95,
                    double_sided=True)
    rubble = material("Hidden plan slab", (.34, .30, .24), .98,
                      double_sided=True)

    # hidden plan-fill slab
    m.prism([(x, y, -3.0) for x, y in RING],
            [(x, y, -2.6) for x, y in RING], rubble)

    # cavea: half-elliptical steps on the -X side
    theta0, theta1 = math.pi / 2, 3 * math.pi / 2
    n = 48 if lod == 0 else (24 if lod == 1 else 12)
    steps = 9 if lod == 0 else 5
    rings = []
    for k in range(steps):
        t = k / (steps - 1)
        rings.append((52.0 + (22.0 - 52.0) * t,
                      28.0 + (11.0 - 28.0) * t,
                      8.0 + (0.0 - 8.0) * t))
    for k in range(steps - 1):
        sector(m, rings[k][0], rings[k][1], rings[k + 1][0], rings[k + 1][1],
               rings[k][2], n, seat, theta0, theta1)
        riser(m, rings[k + 1][0], rings[k + 1][1], rings[k + 1][2],
              rings[k][2], n, seat, theta0, theta1)
    # orchestra floor
    disc(m, 20.0, 10.0, -.3, 0.0, n, seat)

    # stage wall fragment and the two standing columns
    m.block(41.0, 0, 0, 4.0, 28.0, 10.0, wall)
    m.block(41.0, 0, 10.0, 4.6, 29.0, .6, trim)
    if lod < 2:
        # broken top: three uneven merlons
        for y, h in ((-12.0, 2.0), (0.0, 3.0), (12.0, 1.4)):
            m.block(41.0, y, 10.0, 1.2, 5.0, h, wall)
        # stage-wall niche
        m.block(39.0, 0, 1.5, .35, 8.0, 6.0, material(
            "Stage niche", (.06, .055, .05), .96))
    column(m, 45.0, -6.0, 0, 13.5, .95, wall, trim, 10 if lod == 0 else 6)
    column(m, 45.0, 6.0, 0, 13.5, .95, wall, trim, 10 if lod == 0 else 6)
    # side parascaenia walls
    for y in (-16.0, 16.0):
        m.block(36.0, y, 0, 14.0, 3.0, 8.5, wall)
        m.block(36.0, y, 8.5, 14.6, 3.6, .5, trim)


if __name__ == "__main__":
    export("theatre-antique-arles", SIZE, build, grade=(0.0, 0.0))
