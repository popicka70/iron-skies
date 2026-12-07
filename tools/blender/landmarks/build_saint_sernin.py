"""Basilique Saint-Sernin de Toulouse, the standing Romanesque brick basilica.

way/260584755 in the pinned France extract (building=church,
amenity=place_of_worship, name "Basilique Saint-Sernin", wikidata Q1010268).
115 m long, 64 m across the transept, 21 m under the nave vault; the octagonal
five-tier crossing tower is 65 m (basilique-saint-sernin.fr; Wikipedia).
Built 1070-1300; the 1944 exterior is the standing Romanesque/Gothic form.

Frame: model_placement's oriented-envelope frame (origin = envelope centre,
+X bearing 55.72 deg towards the east/apse; +Y is the north side).  The mapped
ring is 110.29 x 62.76 m; the model is the five-nave basilica with the broad
transept, the polygonal chevet and the octagonal crossing tower.  Footings 3 m
below grade; the dark yard slab is hidden by the terrain and keeps the plan
check honest.  The brick is a warm orange-red, deliberately browner than the
Toulouse "ville rose" pink so it reads as brick under the in-game sun.
"""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from landmark_mesh import export, material

SIZE = (110.285, 62.764)
BASE = -3.0
WEST = -55.14
EAST = 55.14
NAVE_X0, NAVE_X1 = -51.0, 28.0
TRAN_X0, TRAN_X1 = 28.0, 41.0
APSE_X = 54.5
OUTER = 17.0
AISLE_EAVE = 15.5
NAVE_EAVE = 24.0
NAVE_W = 12.0
RIDGE = 28.0
FACADE_TOP = 31.0
TOWER_APEX = 65.0

RING = [
    (-55.14, 6.88), (-54.49, 11.34), (-53.43, 11.35), (-54.96, 16.9),
    (-53.58, 18.16), (6.94, 16.56), (8.07, 30.44), (15.34, 30.34),
    (15.36, 31.38), (32.27, 30.12), (35.43, 25.4), (32.3, 22.35),
    (32.31, 19.47), (35.5, 16.54), (32.34, 13.47), (32.37, 10.76),
    (35.31, 10.76), (36.31, 13.08), (38.59, 13.46), (40.36, 10.65),
    (46.67, 10.57), (48.64, 2.83), (54.17, 2.86), (55.13, .84),
    (54.29, -1.82), (48.57, -1.75), (47.18, -5.36), (48.06, -7.84),
    (46.46, -9.69), (43.45, -8.7), (40.44, -9.72), (38.48, -12.5),
    (35.33, -9.9), (32.45, -9.91), (32.44, -12.54), (34.85, -13.49),
    (35.67, -15.76), (32.48, -18.41), (32.5, -21.35), (35.21, -22.65),
    (35.67, -24.95), (32.96, -27.28), (32.56, -29.79), (27.5, -29.77),
    (27.49, -31.38), (8.25, -29.8), (7.66, -16.17), (-53.39, -17.44),
    (-54.91, -16.29), (-54.91, -14.29), (-53.4, -13.84), (-53.44, -6.76),
    (-54.92, -6.29),
]


def box(m, x0, y0, x1, y1, z0, z1, mat):
    m.add([(x0, y0, z0), (x1, y0, z0), (x1, y1, z0), (x0, y1, z0),
           (x0, y0, z1), (x1, y0, z1), (x1, y1, z1), (x0, y1, z1)],
          [(0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7),
           (4, 5, 6, 7)], mat)


def gable_x(m, x0, x1, y0, y1, z_eave, z_ridge, mat):
    ym = (y0 + y1) / 2
    m.add([(x0, y0, z_eave), (x1, y0, z_eave), (x1, ym, z_ridge),
           (x0, ym, z_ridge), (x0, y1, z_eave), (x1, y1, z_eave)],
          [(0, 1, 2, 3), (3, 2, 5, 4),
           (0, 3, 4), (1, 2, 5)], mat)


def lean_to(m, x0, x1, y0, y1, z_high, z_low, mat):
    """A single-pitch aisle roof, high at y0 and low at y1."""
    m.add([(x0, y0, z_high), (x1, y0, z_high), (x1, y1, z_low),
           (x0, y1, z_low)], [(0, 1, 2, 3)], mat)


def octagon(m, cx, cy, z0, z1, r0, r1, mat):
    n = 8
    a = [(cx + r0 * math.cos(math.pi / 8 + math.tau * i / n),
          cy + r0 * math.sin(math.pi / 8 + math.tau * i / n)) for i in range(n)]
    b = [(cx + r1 * math.cos(math.pi / 8 + math.tau * i / n),
          cy + r1 * math.sin(math.pi / 8 + math.tau * i / n)) for i in range(n)]
    m.add([(x, y, z0) for x, y in a] + [(x, y, z1) for x, y in b],
          [(i, (i + 1) % n, n + (i + 1) % n, n + i) for i in range(n)]
          + [tuple(reversed(range(n))), tuple(range(n, 2 * n))], mat)


def cone(m, cx, cy, z, r, h, mat, sides=8, phase=0.0):
    ring = [(cx + r * math.cos(phase + math.tau * i / sides),
             cy + r * math.sin(phase + math.tau * i / sides)) for i in range(sides)]
    m.add([(x, y, z) for x, y in ring] + [(cx, cy, z + h)],
          [(i, (i + 1) % sides, sides) for i in range(sides)]
          + [tuple(reversed(range(sides)))], mat)


def panel(m, cx, cy, ux, uy, nx, ny, z, w, h, mat, depth=0.10):
    plan = [(cx + ux * s * w / 2 + nx * e * depth,
             cy + uy * s * w / 2 + ny * e * depth)
            for s, e in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
    m.add([(x, y, z) for x, y in plan] + [(x, y, z + h) for x, y in plan],
          [(0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)], mat)


def round_arch_panel(m, cx, cy, ux, uy, nx, ny, z, w, h, mat, depth=0.10,
                     n=6):
    r = w / 2
    spring = max(.1, h - r)
    prof = [(-r, 0), (r, 0), (r, spring)]
    prof += [(r * math.cos(math.pi * i / (2 * n)),
              spring + r * math.sin(math.pi * i / (2 * n))) for i in range(1, n + 1)]
    prof += [(-u, v) for u, v in reversed(prof[2:])]
    plan = [(cx + ux * u + nx * depth, cy + uy * u + ny * depth) for u, v in prof]
    m.add([(x, y, z + v) for (x, y), (_, v) in zip(plan, prof)],
          [tuple(range(len(plan)))], mat)


def build(mesh, lod):
    brick = material("Toulouse brick", (.12, .05, .025), .92)
    stone = material("Saint-Sernin stone", (.58, .52, .44), .92)
    roof = material("Saint-Sernin roof", (.18, .185, .20), .85)
    dark = material("Saint-Sernin voids", (.045, .045, .05), .98,
                    double_sided=True)
    yard = material("Saint-Sernin yard", (.30, .27, .23), .97)
    m = mesh

    # Hidden yard slab, on the mapped ring.
    n = len(RING)
    m.add([(x, y, BASE) for x, y in RING] + [(x, y, -0.10) for x, y in RING],
          [(i, (i + 1) % n, n + (i + 1) % n, n + i) for i in range(n)]
          + [tuple(reversed(range(n))), tuple(range(n, 2 * n))], yard)

    # Five-nave body: a low outer aisle band and the tall central vessel.
    box(m, NAVE_X0, -OUTER, NAVE_X1, OUTER, BASE, AISLE_EAVE, brick)
    box(m, NAVE_X0 + 1.0, -NAVE_W / 2, NAVE_X1 - 1.0, NAVE_W / 2, BASE,
        NAVE_EAVE, brick)
    # central nave roof and the two aisle lean-tos
    gable_x(m, NAVE_X0 + 1.0, NAVE_X1 - 1.0, -NAVE_W / 2 - .25, NAVE_W / 2 + .25,
            NAVE_EAVE - .2, RIDGE, roof)
    for s in (-1, 1):
        if s < 0:
            lean_to(m, NAVE_X0, NAVE_X1, -NAVE_W / 2, -OUTER - .2,
                    NAVE_EAVE - .3, AISLE_EAVE + .4, roof)
        else:
            lean_to(m, NAVE_X0, NAVE_X1, NAVE_W / 2, OUTER + .2,
                    NAVE_EAVE - .3, AISLE_EAVE + .4, roof)

    # Transept: a broad cross arm with a gable along Y.
    box(m, TRAN_X0, -31.0, TRAN_X1, 31.0, BASE, NAVE_EAVE, brick)
    ym = 0.0
    m.add([(TRAN_X0 - .2, -31.2, NAVE_EAVE - .2),
           (TRAN_X0 - .2, 31.2, NAVE_EAVE - .2),
           ((TRAN_X0 + TRAN_X1) / 2, 31.2, RIDGE),
           ((TRAN_X0 + TRAN_X1) / 2, -31.2, RIDGE)],
          [(0, 1, 2, 3)], roof)
    m.add([(TRAN_X0 - .2, -31.2, NAVE_EAVE - .2),
           ((TRAN_X0 + TRAN_X1) / 2, -31.2, RIDGE),
           ((TRAN_X0 + TRAN_X1) / 2, 31.2, RIDGE),
           (TRAN_X0 - .2, 31.2, NAVE_EAVE - .2)],
          [(0, 1, 2, 3)], roof)

    # Octagonal chevet with radiating chapels.
    apse = [(APSE_X - 14.0, -10.0), (APSE_X - 6.0, -16.0),
            (APSE_X, -8.0), (APSE_X, 8.0), (APSE_X - 6.0, 16.0),
            (APSE_X - 14.0, 10.0)]
    m.add([(x, y, BASE) for x, y in apse] + [(x, y, AISLE_EAVE + 2.0) for x, y in apse],
          [(i, (i + 1) % 6, 6 + (i + 1) % 6, 6 + i) for i in range(6)],
          brick)
    cone(m, APSE_X - 8.0, 0.0, AISLE_EAVE + 2.0, 8.2, 8.0, roof, 6, math.pi / 6)
    if lod < 2:
        for i in range(5):
            a = math.pi * (i + .5) / 5 - math.pi / 2
            cx, cy = APSE_X - 4.0 + 9.5 * math.cos(a), 9.5 * math.sin(a)
            box(m, cx - 1.6, cy - 1.6, cx + 1.6, cy + 1.6, BASE, 9.0, brick)
            cone(m, cx, cy, 9.0, 1.8, 3.2, roof, 5, math.pi / 2)

    # West facade: a tall brick screen with the rose, gallery and three portals.
    box(m, WEST, -17.0, WEST + 4.0, 17.0, BASE, FACADE_TOP, brick)
    box(m, WEST - .3, -17.3, WEST + 4.3, 17.3, 0.0, 1.2, stone)
    # gable over the facade
    gable_x(m, WEST - .3, WEST + 4.3, -17.3, 17.3, FACADE_TOP - .2,
            FACADE_TOP + 5.0, roof)
    box(m, WEST - .3, -17.3, WEST + 4.3, 17.3, FACADE_TOP - .6, FACADE_TOP, stone)
    # rose, gallery and portals
    if lod < 2:
        n = (16, 10, 6)[lod]
        cz, r = 22.0, 6.0
        m.add([(WEST - .08, r * math.cos(math.tau * i / n),
                cz + r * math.sin(math.tau * i / n)) for i in range(n)],
              [tuple(range(n))], dark)
        for i in range(n):
            a = math.tau * i / n
            b = math.tau * (i + 1) / n
            m.beam((WEST - .06, r * math.cos(a), cz + r * math.sin(a)),
                   (WEST - .06, r * math.cos(b), cz + r * math.sin(b)),
                   .35, stone)
        for i in range(8):
            a = math.tau * i / 8
            m.beam((WEST - .06, 0, cz),
                   (WEST - .06, r * .92 * math.cos(a), cz + r * .92 * math.sin(a)),
                   .22, stone)
        # gallery of five round arches above the portals
        for i in range(5):
            u = (i - 2) * 5.0
            round_arch_panel(m, WEST - .06, u, 0, 1, -1, 0, 12.0, 3.6, 6.0,
                             dark, n=4)
        # three portals
        for u, w in ((-8.0, 5.5), (0.0, 6.5), (8.0, 5.5)):
            round_arch_panel(m, WEST - .06, u, 0, 1, -1, 0, 0.2, w, 7.5, dark)

    # Crossing tower: five octagonal tiers and a spire, 65 m.
    cx, cy = (TRAN_X0 + TRAN_X1) / 2, 0.0
    for z0, z1, r0, r1 in ((0.0, 20.0, 8.0, 7.5), (20.0, 30.0, 7.5, 6.8),
                           (30.0, 40.0, 6.8, 6.0), (40.0, 48.0, 6.0, 5.2),
                           (48.0, 55.0, 5.2, 4.6)):
        octagon(m, cx, cy, z0, z1, r0, r1, brick)
    cone(m, cx, cy, 55.0, 4.6, TOWER_APEX - 55.0, roof, 8, math.pi / 8)
    if lod < 2:
        # arched openings on each tier, four faces
        for z, r, h in ((10.0, 7.7, 5.0), (23.0, 7.1, 5.0),
                        (33.0, 6.3, 4.5), (43.0, 5.5, 3.5)):
            for k in range(4):
                a = math.tau * k / 4 + math.pi / 4
                px, py = cx + r * math.cos(a), cy + r * math.sin(a)
                panel(m, px, py, -math.sin(a), math.cos(a),
                      math.cos(a), math.sin(a), z, 2.2, h, dark)
        # tier string courses
        for z, r in ((20.0, 7.6), (30.0, 6.9), (40.0, 6.1), (48.0, 5.3),
                     (55.0, 4.7)):
            octagon(m, cx, cy, z - .35, z, r + .2, r + .2, stone)
    # Tower base and the crossing gable ends.
    box(m, cx - 4.0, -4.0, cx + 4.0, 4.0, 0.0, 8.0, stone)

    # Buttresses on the aisle walls and the facade.
    if lod < 2:
        x = NAVE_X0 + 4.0
        while x < NAVE_X1 - 2.0:
            for s in (-1, 1):
                box(m, x - .7, s * OUTER, x + .7, s * (OUTER + 1.4), BASE,
                    AISLE_EAVE - 1.0, stone)
            x += 6.5
        for s in (-1, 1):
            box(m, WEST + 1.0, s * 17.0, WEST + 3.2, s * 19.2, BASE,
                FACADE_TOP - 2.0, stone)
    # Aisle windows
    if lod == 0:
        x = NAVE_X0 + 7.0
        while x < NAVE_X1 - 3.0:
            for s in (-1, 1):
                panel(m, x, s * (OUTER + .02), 1, 0, 0, s, 4.0, 1.8, 6.0, dark)
            x += 6.5
    # Stone band at the base.
    if lod == 0:
        box(m, NAVE_X0 - .2, -OUTER - .2, NAVE_X1 + .2, OUTER + .2, 0.0, .9,
            stone)


if __name__ == "__main__":
    export("saint-sernin", SIZE, build)
