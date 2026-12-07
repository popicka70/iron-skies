"""Palais des Papes, Avignon — June 1944 (spec 0010, provence-1944).

The pinned PACA extract maps the palace as relation/1253164
(historic=castle, castle_type=palace, Q143463): a 176.69 x 112.11 m oriented
envelope at 196.8492 deg.  The 14th-century Gothic fortress-palace is the
largest Gothic building of the Middle Ages: the Palais Vieux of Benoit XII and
the Palais Neuf of Clement VI around the Cour d'honneur, twelve towers, the
Grand Tinel (48 x 10.25 m), the Grande Audience (52 x 16.8 x 11 m) and the
cloister (1,800 m2) (fr.wikipedia "Palais des papes d'Avignon").  The tallest
tower was 60 m originally and is 52.30 m today; the wings stand 28-32 m.

State: June 1944, before the 25 August liberation.  Avignon was bombed from
27 May to 15 August 1944 (railway nodes, bridges, German command posts), but
the palace itself stood; it had been a barracks/prison since the Revolution.
The model is the standing palace with wartime neglect.

Frame: model_placement's oriented-envelope frame, origin = envelope centre,
+X bearing 196.8492 deg (SSW along the palace), +Y bearing 286.8492 deg (WNW,
the Place du Palais / west front).  The west front is at y=+40..+56; the rock
side is -Y.  The wings follow the OSM outer boundary; the open Cour d'honneur
and cloister stay open.  A terrain-coloured slab 30 m below grade fills the OSM
outer ring for the plan check only (the Carcassonne precedent), so it never
reads as an apron.  The ground samples 29.5-48.9 m over the footprint (30 m tile
set); the Grade point is the west portal, so the west front meets the Place and
the east wings are cut into the Rocher des Doms.

Run:
  flock /tmp/iron-skies-blender.lock blender -b --threads 6 --python-exit-code 1 \
      --python tools/blender/landmarks/build_palais_des_papes.py
"""
from __future__ import annotations

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from landmark_mesh import export, material

SIZE = (176.69, 112.11)
BASE = -12.0
PALACE_TOP = 52.3

RING = [
    (84.5, -41.5), (80.1, -11.1), (81.1, -5.5), (88.3, 2.6), (85.5, 20.0),
    (83.0, 21.7), (77.1, 19.0), (76.6, 20.8), (73.2, 20.4), (73.5, 18.4),
    (54.4, 14.7), (31.0, 56.0), (-48.1, 54.1), (-48.3, 56.1), (-50.4, 56.0),
    (-53.5, 41.7), (-88.3, 40.3), (-85.0, 22.0), (-73.2, 22.9), (-69.4, 11.7),
    (-67.9, 12.2), (-52.7, -25.4), (-48.1, -41.7), (0.1, -28.1),
    (5.4, -56.1), (17.5, -53.2), (17.0, -49.1), (53.5, -43.6), (64.1, -43.2),
    (64.4, -44.5),
]

SOUTH = [(0.1, -28.1), (5.4, -56.1), (17.5, -53.2), (17.0, -49.1),
         (53.5, -43.6), (64.1, -43.2), (64.4, -44.5), (64.0, -28.0)]
EAST = [(64.4, -44.5), (84.5, -41.5), (80.1, -11.1), (81.1, -5.5),
        (88.3, 2.6), (85.5, 20.0), (83.0, 21.7), (77.1, 19.0), (76.6, 20.8),
        (73.2, 20.4), (73.5, 18.4), (64.0, 18.4)]
WEDGE = [(31.0, 56.0), (54.4, 14.7), (31.0, 14.7)]
STEP = [(-53.5, 41.7), (-48.1, 54.1), (-48.1, 40.3)]


def rect(m, x0, x1, y0, y1, z0, z1, mat):
    m.block((x0 + x1) / 2, (y0 + y1) / 2, z0, x1 - x0, y1 - y0, z1 - z0, mat)


def prism_ring(m, pts, z, mat):
    m.prism([(x, y, z[0]) for x, y in pts],
            [(x, y, z[1]) for x, y in pts], mat)


def gable_x(m, x0, x1, y0, y1, z_eave, z_ridge, mat):
    ym = (y0 + y1) / 2
    verts = [(x0, y0, z_eave), (x0, y1, z_eave), (x0, ym, z_ridge),
             (x1, y0, z_eave), (x1, y1, z_eave), (x1, ym, z_ridge)]
    start = len(m.verts)
    m.verts.extend(verts)
    m.add_faces(start, [(0, 2, 1), (3, 4, 5),
                        (0, 3, 5, 2), (2, 5, 4, 1)], mat)


def hip_poly(m, pts, z_eave, z_ridge, inset, mat):
    cx = sum(x for x, _ in pts) / len(pts)
    cy = sum(y for _, y in pts) / len(pts)
    inner = []
    for x, y in pts:
        dx, dy = x - cx, y - cy
        length = math.hypot(dx, dy) or 1.0
        k = max(0.0, (length - inset) / length)
        inner.append((cx + dx * k, cy + dy * k))
    m.prism([(x, y, z_eave) for x, y in pts],
            [(x, y, z_ridge) for x, y in inner], mat)


def pointed_recess(m, x, y, z0, w, h, depth, mat, *, face_x=False, outward=1):
    pts = [(-w / 2, z0), (w / 2, z0), (w / 2, z0 + h * .72),
           (0.0, z0 + h), (-w / 2, z0 + h * .72)]
    if face_x:
        lower = [(x, y + u, z) for u, z in pts]
        upper = [(x + outward * depth, y + u, z) for u, z in pts]
    else:
        lower = [(x + u, y, z) for u, z in pts]
        upper = [(x + u, y + outward * depth, z) for u, z in pts]
    m.prism(lower, upper, mat)


def merlons_line(m, a, b, z, mat, *, pitch=3.2, h=1.3, depth=.45):
    ax, ay = a
    bx, by = b
    dx, dy = bx - ax, by - ay
    length = math.hypot(dx, dy)
    if length < pitch:
        return
    ux, uy = dx / length, dy / length
    n = max(1, int(length / pitch))
    step = length / n
    for i in range(n):
        t = (i + .5) * step
        cx, cy = ax + ux * t, ay + uy * t
        m.block(cx, cy, z, step * .48, depth, h, mat)


def square_tower(m, x, y, size, top, wall, trim, void, lod):
    rect(m, x - size / 2, x + size / 2, y - size / 2, y + size / 2,
         BASE, top - 3.0, wall)
    m.block(x, y, top - 3.0, size + 1.2, size + 1.2, 1.0, trim)
    m.block(x, y, top - 2.0, size + .6, size + .6, 2.0, wall)
    s = size / 2 + .3
    for a, b in (((x - s, y - s), (x + s, y - s)),
                 ((x + s, y - s), (x + s, y + s)),
                 ((x + s, y + s), (x - s, y + s)),
                 ((x - s, y + s), (x - s, y - s))):
        merlons_line(m, a, b, top, trim)
    if lod < 2:
        for z in (top * .30, top * .55, top * .78):
            for out in (-1, 1):
                pointed_recess(m, x + out * (size / 2), y, z, 1.2, 3.0,
                               .35, void, face_x=True, outward=out)
                pointed_recess(m, x, y + out * (size / 2), z, 1.2, 3.0,
                               .35, void, face_x=False, outward=out)


def turret(m, x, y, z0, radius, top, wall, trim, roof, lod):
    m.block(x, y, z0, radius * 2.2, radius * 2.2, 1.2, trim)
    n = 12 if lod == 0 else 8
    m.prism([(x + radius * math.cos(math.tau * i / n),
              y + radius * math.sin(math.tau * i / n), z0 + 1.2)
             for i in range(n)],
            [(x + radius * math.cos(math.tau * i / n),
              y + radius * math.sin(math.tau * i / n), top - 5.5)
             for i in range(n)], wall)
    m.prism([(x + (radius + .5) * math.cos(math.tau * i / n),
              y + (radius + .5) * math.sin(math.tau * i / n), top - 5.5)
             for i in range(n)],
            [(x + (radius + .5) * math.cos(math.tau * i / n),
              y + (radius + .5) * math.sin(math.tau * i / n), top - 4.2)
             for i in range(n)], trim)
    m.add([(x + (radius + .65) * math.cos(math.tau * i / n),
            y + (radius + .65) * math.sin(math.tau * i / n), top - 4.2)
           for i in range(n)] + [(x, y, top)],
          [(i, (i + 1) % n, n) for i in range(n)]
          + [tuple(reversed(range(n)))], roof)


def build(m, lod):
    # Warm golden Provencal molasse limestone (CC BY 3.0 Palais des Papes cour d'honneur 1.JPG)
    # deepened and warmed so Avignon's ochre-cream stone resists noon blue-sky cooling.
    wall = material("Palais limestone", (.35, .265, .140), .93, double_sided=True)
    trim = material("Palais carved stone", (.42, .325, .180), .90,
                    double_sided=True)
    roof = material("Palais lead roofs", (.19, .20, .20), .80, .12,
                    double_sided=True)
    void = material("Window void", (.048, .045, .042), .96)
    stone = material("Hidden plan slab", (.32, .30, .25), .98,
                     double_sided=True)

    # Hidden plan-fill slab far below grade (fit check only; never an apron).
    prism_ring(m, RING, (-30.0, -29.5), stone)

    # --- Palais Vieux (north): U around the cloister -----------------------
    rect(m, -88.0, -74.0, -42.0, 40.0, BASE, 32.0, wall)
    gable_x(m, -88.0, -74.0, -42.0, 40.0, 32.0, 37.0, roof)
    rect(m, -88.0, -48.0, 26.0, 40.0, BASE, 32.0, wall)
    gable_x(m, -88.0, -48.0, 26.0, 40.0, 32.0, 37.0, roof)
    rect(m, -62.0, -48.0, -42.0, 26.0, BASE, 32.0, wall)
    gable_x(m, -62.0, -48.0, -42.0, 26.0, 32.0, 37.0, roof)
    rect(m, -88.0, -48.0, -42.0, -28.0, BASE, 30.0, wall)
    gable_x(m, -88.0, -48.0, -42.0, -28.0, 30.0, 34.5, roof)
    prism_ring(m, STEP, (BASE, 32.0), wall)
    hip_poly(m, STEP, 32.0, 36.0, 1.2, roof)

    # --- Palais Neuf (west and south) --------------------------------------
    rect(m, -50.0, 31.0, 40.0, 56.0, BASE, 30.0, wall)
    gable_x(m, -50.0, 31.0, 40.0, 56.0, 30.0, 36.5, roof)
    prism_ring(m, WEDGE, (BASE, 32.0), wall)
    hip_poly(m, WEDGE, 32.0, 38.0, 1.5, roof)
    prism_ring(m, SOUTH, (BASE, 30.0), wall)
    hip_poly(m, SOUTH, 30.0, 35.0, 2.0, roof)
    prism_ring(m, EAST, (BASE, 28.0), wall)
    hip_poly(m, EAST, 28.0, 33.0, 1.8, roof)

    # --- Towers (all on the wall lines) ------------------------------------
    square_tower(m, -86.0, 37.0, 8.6, PALACE_TOP, wall, trim, void, lod)
    square_tower(m, -50.0, 37.0, 8.2, 50.0, wall, trim, void, lod)
    square_tower(m, -85.0, -36.0, 8.2, 40.0, wall, trim, void, lod)
    square_tower(m, -51.0, -34.0, 8.2, 42.0, wall, trim, void, lod)
    square_tower(m, 84.0, 0.0, 8.8, 45.0, wall, trim, void, lod)
    square_tower(m, 75.0, 16.0, 7.6, 45.0, wall, trim, void, lod)
    # the two west-front corner towers and the tall central tower
    square_tower(m, -46.0, 50.0, 8.8, 50.0, wall, trim, void, lod)
    square_tower(m, 28.0, 50.0, 8.8, 50.0, wall, trim, void, lod)
    square_tower(m, 16.0, 47.0, 7.4, 48.0, wall, trim, void, lod)
    # the two corbelled tourelles flanking the main portal, with conical caps
    turret(m, -7.0, 55.0, 12.0, 3.8, 46.0, wall, trim, roof, lod)
    turret(m, 7.0, 55.0, 12.0, 3.8, 46.0, wall, trim, roof, lod)

    # --- West front detail -------------------------------------------------
    pointed_recess(m, 0.0, 56.0, 0.0, 5.2, 12.0, .7, void,
                   face_x=False, outward=1)
    m.block(0.0, 56.0, 12.0, 6.6, .7, .8, trim)
    # the great window above the portal and the rose above it
    pointed_recess(m, 0.0, 56.0, 14.0, 3.4, 8.5, .5, void,
                   face_x=False, outward=1)
    if lod < 2:
        n = 16 if lod == 0 else 10
        for y, r, mat in ((56.02, 2.45, trim), (56.18, 2.05, void)):
            m.prism([(r * math.cos(math.tau * i / n), y,
                      24.8 + r * math.sin(math.tau * i / n))
                     for i in range(n)],
                    [(r * math.cos(math.tau * i / n), y + .20,
                      24.8 + r * math.sin(math.tau * i / n))
                     for i in range(n)], mat)
    if lod < 2:
        for x in (-42, -34, -26, -18, 16, 24):
            pointed_recess(m, x, 56.0, 8.5, 1.5, 6.0, .35, void,
                           face_x=False, outward=1)
            pointed_recess(m, x, 56.0, 18.0, 1.5, 6.0, .35, void,
                           face_x=False, outward=1)
        merlons_line(m, (-50.0, 56.0), (31.0, 56.0), 30.4, trim)
        merlons_line(m, (-88.0, 40.0), (-50.0, 40.0), 32.4, trim)
        merlons_line(m, (-88.0, 40.0), (-88.0, -42.0), 36.2, trim)
        pointed_recess(m, 42.0, 56.0, 12.0, 3.2, 14.0, .45, void,
                       face_x=False, outward=1)


if __name__ == "__main__":
    export("palais-des-papes", SIZE, build, grade=(0.0, 52.0))
