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
    # lead ridge cap along the ridge line
    m.block((x0 + x1) / 2, ym, z_ridge - .06, x1 - x0, .62, .28, mat)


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
    # hip-ridge caps: one beam from each corner to the inner plateau and one
    # along each inner edge, so the roof reads as a leaded ridge network
    for (ax, ay), (bx, by) in zip(pts, inner):
        m.beam((ax, ay, z_eave + (z_ridge - z_eave) * .98),
               (bx, by, z_ridge + .10), .38, mat)
    for i in range(len(inner)):
        ax, ay = inner[i]
        bx, by = inner[(i + 1) % len(inner)]
        m.beam((ax, ay, z_ridge + .10), (bx, by, z_ridge + .10), .42, mat)


def dormer(m, x, y, z0, along_x, wall, roof, void):
    """Small gabled roof dormer with a dark opening."""
    if along_x:
        m.block(x, y, z0, 2.3, 1.5, 1.55, wall)
        m.add([(x - 1.15, y - .75, z0 + 1.55),
               (x - 1.15, y + .75, z0 + 1.55),
               (x - 1.15, y, z0 + 2.45),
               (x + 1.15, y - .75, z0 + 1.55),
               (x + 1.15, y + .75, z0 + 1.55),
               (x + 1.15, y, z0 + 2.45)],
              [(0, 2, 1), (3, 4, 5), (0, 3, 5, 2), (2, 5, 4, 1)], roof)
        pointed_recess(m, x, y - .76, z0 + .25, .85, 1.15, .30, void,
                       face_x=False, outward=-1)
    else:
        m.block(x, y, z0, 1.5, 2.3, 1.55, wall)
        m.add([(x - .75, y - 1.15, z0 + 1.55),
               (x + .75, y - 1.15, z0 + 1.55),
               (x, y - 1.15, z0 + 2.45),
               (x - .75, y + 1.15, z0 + 1.55),
               (x + .75, y + 1.15, z0 + 1.55),
               (x, y + 1.15, z0 + 2.45)],
              [(0, 1, 2), (3, 5, 4), (0, 2, 5, 3), (1, 4, 5, 2)], roof)
        pointed_recess(m, x - .76, y, z0 + .25, .85, 1.15, .30, void,
                       face_x=True, outward=-1)


def chimney(m, x, y, z0, wall, trim, *, h=3.2, w=1.05):
    m.block(x, y, z0, w, .72, h, wall)
    m.block(x, y, z0 + h, w + .26, .96, .34, trim)
    m.block(x, y, z0 + h + .34, w + .06, .78, .18, trim)


def parapet_line(m, a, b, z, wall, trim, *, h=.65, thick=.52, pitch=2.9):
    """Low parapet walkway wall with merlons along a roof edge."""
    ax, ay = a
    bx, by = b
    dx, dy = bx - ax, by - ay
    length = math.hypot(dx, dy)
    if length < 1.0:
        return
    ux, uy = dx / length, dy / length
    mx, my = (ax + bx) / 2, (ay + by) / 2
    m.block(mx, my, z, length, thick, h, wall)
    n = max(1, int(length / pitch))
    step = length / n
    for i in range(n):
        t = (i + .5) * step - length / 2
        m.block(mx + ux * t, my + uy * t, z + h, step * .42, .62, .95, trim)


def rose_window(m, cx, y, cz, r, void, trim, *, n=12, depth=.22):
    """Traceried rose: dark glazing disc, stone ring, radial spokes and hub."""
    # dark glazing disc behind
    m.prism([(cx + (r - .04) * math.cos(math.tau * i / n), y,
              cz + (r - .04) * math.sin(math.tau * i / n))
             for i in range(n)],
            [(cx + (r - .04) * math.cos(math.tau * i / n), y + depth,
              cz + (r - .04) * math.sin(math.tau * i / n))
             for i in range(n)], void)
    # outer moulded ring built from n trapezoid stones (dark glass shows inside)
    for i in range(n):
        a0 = math.tau * i / n
        a1 = math.tau * (i + 1) / n
        ri = r - .20
        lo = [(cx + r * math.cos(a0), y, cz + r * math.sin(a0)),
              (cx + r * math.cos(a1), y, cz + r * math.sin(a1)),
              (cx + ri * math.cos(a1), y, cz + ri * math.sin(a1)),
              (cx + ri * math.cos(a0), y, cz + ri * math.sin(a0))]
        m.prism(lo, [(x, y + depth + .04, z) for x, _, z in lo], trim)
    # radial spokes and a central hub
    for i in range(n):
        a = math.tau * i / n
        ux, uz = math.cos(a), math.sin(a)
        px, pz = -uz, ux
        hw = .085
        m.prism([(cx + ux * .24 + px * hw, y + .02,
                  cz + uz * .24 + pz * hw),
                 (cx + ux * (r - .26) + px * hw, y + .02,
                  cz + uz * (r - .26) + pz * hw),
                 (cx + ux * (r - .26) - px * hw, y + .02,
                  cz + uz * (r - .26) - pz * hw),
                 (cx + ux * .24 - px * hw, y + .02,
                  cz + uz * .24 - pz * hw)],
                [(cx + ux * .24 + px * hw, y + .16,
                  cz + uz * .24 + pz * hw),
                 (cx + ux * (r - .26) + px * hw, y + .16,
                  cz + uz * (r - .26) + pz * hw),
                 (cx + ux * (r - .26) - px * hw, y + .16,
                  cz + uz * (r - .26) - pz * hw),
                 (cx + ux * .24 - px * hw, y + .16,
                  cz + uz * .24 - pz * hw)], trim)
    m.prism([(cx + .26 * math.cos(math.tau * i / 8), y + .02,
              cz + .26 * math.sin(math.tau * i / 8)) for i in range(8)],
            [(cx + .26 * math.cos(math.tau * i / 8), y + .20,
              cz + .26 * math.sin(math.tau * i / 8)) for i in range(8)],
            trim)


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
         BASE, top - 3.4, wall)
    # corbel table under the machicolated crown: short brackets on all faces
    if lod < 2:
        n = max(3, int(size / .85))
        step = size / n
        for i in range(n):
            o = -size / 2 + (i + .5) * step
            for s in (-1, 1):
                m.block(x + o, y + s * (size / 2 + .18), top - 3.4,
                        .42, .40, .62, trim)
                m.block(x + s * (size / 2 + .18), y + o, top - 3.4,
                        .40, .42, .62, trim)
    # machicolation band and its projecting cornice
    m.block(x, y, top - 2.78, size + 1.05, size + 1.05, .72, wall)
    m.block(x, y, top - 2.06, size + 1.28, size + 1.28, .38, trim)
    m.block(x, y, top - 1.68, size + .62, size + .62, 1.68, wall)
    s = size / 2 + .31
    for a, b in (((x - s, y - s), (x + s, y - s)),
                 ((x + s, y - s), (x + s, y + s)),
                 ((x + s, y + s), (x - s, y + s)),
                 ((x - s, y + s), (x - s, y - s))):
        merlons_line(m, a, b, top, trim, depth=.54, h=1.55)
    if lod < 2:
        for z in (top * .30, top * .55, top * .78):
            for out in (-1, 1):
                pointed_recess(m, x + out * (size / 2), y, z, 1.2, 3.0,
                               .52, void, face_x=True, outward=out)
                pointed_recess(m, x, y + out * (size / 2), z, 1.2, 3.0,
                               .52, void, face_x=False, outward=out)


def turret(m, x, y, z0, radius, top, wall, trim, roof, void, lod):
    m.block(x, y, z0, radius * 2.2, radius * 2.2, 1.2, trim)
    n = 12 if lod == 0 else 8
    m.prism([(x + radius * math.cos(math.tau * i / n),
              y + radius * math.sin(math.tau * i / n), z0 + 1.2)
             for i in range(n)],
            [(x + radius * math.cos(math.tau * i / n),
              y + radius * math.sin(math.tau * i / n), top - 5.5)
             for i in range(n)], wall)
    # corbelled machicolation ring under the conical cap
    if lod < 2:
        for i in range(n):
            a = math.tau * (i + .5) / n
            m.block(x + radius * 1.06 * math.cos(a),
                    y + radius * 1.06 * math.sin(a), top - 5.5,
                    .42, .62, .62, trim)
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
    if lod < 2:
        for z in (z0 + 8.0, z0 + 14.0):
            pointed_recess(m, x + radius, y, z, .65, 1.9, .45, void,
                           face_x=True, outward=1)
            pointed_recess(m, x, y + radius, z, .65, 1.9, .45, void,
                           face_x=False, outward=1)


def build(m, lod):
    # Warm golden Provencal molasse limestone (CC BY 3.0 Palais des Papes cour d'honneur 1.JPG)
    # deepened and warmed so Avignon's ochre-cream stone resists noon blue-sky cooling.
    wall = material("Palais limestone", (.405, .315, .172), .93, double_sided=True)
    trim = material("Palais carved stone", (.478, .382, .225), .90,
                    double_sided=True)
    roof = material("Palais lead roofs", (.175, .190, .195), .80, .12,
                    double_sided=True)
    tile = material("Palais weathered tile", (.34, .205, .135), .90,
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
    turret(m, -7.0, 55.0, 12.0, 3.8, 46.0, wall, trim, roof, void, lod)
    turret(m, 7.0, 55.0, 12.0, 3.8, 46.0, wall, trim, roof, void, lod)

    # --- Roofscape: lead ridges, dormers, chimneys and walkways ------------
    # Palais Neuf west-front range (ridge along X at y=48, eave 30, ridge 36.5);
    # dormers and stacks stay inside the mapped outline so the plan is honest
    for x in (-45.0, -36.0, -22.0, -6.0, 10.0, 24.0):
        dormer(m, x, 42.2, 31.6, True, wall, roof, void)
    for x in (-46.0, -30.0, -14.0, 2.0, 18.0):
        chimney(m, x, 48.0, 36.0, wall, trim, h=3.6, w=1.15)
    # parapet walkway along the west-front eave (inset from the OSM outline)
    parapet_line(m, (-50.0, 55.4), (31.0, 55.4), 30.0, wall, trim)

    # --- West front detail -------------------------------------------------
    pointed_recess(m, 0.0, 56.0, 0.0, 5.2, 12.0, .7, void,
                   face_x=False, outward=1)
    # nested portal orders
    for s in (-1, 1):
        m.block(s * 2.85, 55.95, 0.2, .42, .36, 11.4, trim)
    m.block(0.0, 55.95, 11.6, 6.4, .40, .55, trim)
    m.block(0.0, 56.02, 12.0, 6.6, .70, .8, trim)
    # the great window above the portal, with mullions and a transom
    pointed_recess(m, 0.0, 56.0, 14.0, 3.4, 8.5, .5, void,
                   face_x=False, outward=1)
    pointed_recess(m, 0.0, 55.95, 14.3, 2.9, 7.9, .4, void,
                   face_x=False, outward=1)
    for x in (-.9, .9):
        m.block(x, 56.05, 14.4, .18, .22, 7.2, trim)
    m.block(0.0, 56.05, 18.1, 2.6, .22, .18, trim)
    if lod < 2:
        # the traceried rose above the great window
        rose_window(m, 0.0, 55.98, 24.8, 2.45, void, trim,
                    n=16 if lod == 0 else 10)
        # deep pointed arcade bays along the west front, nested in two orders
        for x in (-42, -34, -26, -18, 16, 24):
            pointed_recess(m, x, 55.75, 8.2, 2.0, 6.5, .55, void,
                           face_x=False, outward=1)
            pointed_recess(m, x, 55.95, 8.6, 1.42, 5.75, .35, void,
                           face_x=False, outward=1)
            for s in (-1, 1):
                m.block(x + s * 1.02, 56.02, 8.4, .30, .30, 6.0, trim)
            m.block(x, 56.02, 14.6, 2.4, .30, .30, trim)
            # blind ground-floor arcade bay
            pointed_recess(m, x, 55.85, 1.6, 1.7, 4.6, .40, void,
                           face_x=False, outward=1)
            m.block(x, 55.98, 6.2, 2.0, .34, .34, trim)
        # the aisle/end bay of the Grande Audience
        pointed_recess(m, 42.0, 56.0, 12.0, 3.2, 14.0, .55, void,
                       face_x=False, outward=1)
        pointed_recess(m, 42.0, 55.95, 12.4, 2.4, 13.2, .35, void,
                       face_x=False, outward=1)


if __name__ == "__main__":
    export("palais-des-papes", SIZE, build, grade=(0.0, 52.0))
