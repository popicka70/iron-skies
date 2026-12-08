"""Cathedrale Notre-Dame-de-l'Assomption de Clermont-Ferrand, June 1944.

way/67517840 in the pinned France extract (building=cathedral,
amenity=place_of_worship, heritage=2, wikidata Q1032205).  The Gothic cathedral
built from 1248 in Volvic lava stone, with the 19th-century west facade and
spires by Viollet-le-Duc (completed 1884); the twin spires are 96.1 m and the
transept's tour de la Bayette is the other high tower (en.wikipedia).  The
black volcanic stone is the building's defining exterior.

Frame: model_placement's oriented-envelope frame (origin = envelope centre,
+X bearing 89.55 deg towards the east/apse; +Y is the north side).  The ring's
oriented envelope is 91.44 x 45.41 m; the authored model is the cathedral
proper (west front, nave and aisles, transept, choir and polygonal chevet) on a
below-grade yard slab.  The 30 m tile set samples 404.2-416.8 m over the ring
(12.7 m on the Clermont mound), so the model opts into ground_fit = max_skirt.

Colours are an interpretation of the near-black Volvic lava, the darker lead
roofs and the unlit glazing; no third-party art is embedded.
"""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from concave_cap import prism_ring
from landmark_mesh import export, material

SIZE = (91.442, 45.406)
BASE = -10.0

OFF_E, OFF_N = 3.824, -0.204
_A = math.radians(90 - 89.5531)
OX = OFF_E * math.cos(_A) + OFF_N * math.sin(_A)
OY = -OFF_E * math.sin(_A) + OFF_N * math.cos(_A)

RING_L = [
    (-40.4, -7.5), (-40.4, -9.5), (-40.3, -10.9), (-41.0, -10.9),
    (-41.1, -11.1), (-41.7, -11.1), (-41.6, -11.9), (-41.1, -11.9),
    (-41.1, -12.2), (-40.3, -12.2), (-40.2, -12.5), (-39.2, -12.5),
    (-39.2, -15.3), (-39.5, -15.3), (-39.6, -15.1), (-40.2, -15.1),
    (-40.3, -15.5), (-41.0, -15.6), (-41.0, -15.9), (-41.8, -15.9),
    (-41.9, -17.2), (-41.0, -17.2), (-41.0, -17.9), (-39.7, -18.0),
    (-39.7, -17.1), (-39.4, -17.1), (-39.3, -16.5), (-39.0, -16.4),
    (-36.1, -16.3), (-36.0, -17.3), (-35.8, -17.3), (-35.8, -20.1),
    (-36.6, -20.1), (-37.2, -20.8), (-37.2, -22.0), (-36.4, -22.9),
    (-35.1, -22.9), (-34.2, -22.1), (-34.2, -21.5), (-27.3, -21.6),
    (-24.4, -21.6), (-24.4, -22.9), (-22.9, -22.8), (-22.9, -22.0),
    (-6.3, -21.6), (-6.3, -22.8), (-5.0, -22.8), (-5.0, -21.7),
    (-3.6, -21.7), (-3.6, -21.0), (1.2, -20.9), (1.2, -20.0),
    (1.6, -20.0), (3.9, -17.6), (4.1, -17.3), (4.2, -16.9),
    (5.7, -16.9), (5.8, -17.1), (6.0, -17.4), (6.2, -17.4),
    (6.4, -17.2), (6.4, -16.9), (7.9, -16.9), (8.1, -17.1),
    (8.1, -17.3), (8.3, -17.4), (8.2, -17.7), (10.6, -19.7),
    (11.1, -19.7), (11.1, -20.7), (13.4, -20.6), (13.5, -19.5),
    (14.3, -18.6), (14.2, -17.0), (16.9, -17.1), (17.1, -19.0),
    (18.5, -18.9), (18.4, -17.0), (20.0, -16.9), (19.9, -15.8),
    (34.9, -15.0), (35.4, -16.2), (37.3, -15.4), (36.8, -14.4),
    (38.6, -14.6), (38.8, -16.0), (39.7, -15.9), (39.4, -14.6),
    (40.9, -13.6), (42.0, -14.4), (42.6, -13.6), (41.5, -12.8),
    (41.9, -11.3), (43.0, -12.3), (44.4, -10.8), (43.4, -9.7),
    (45.0, -9.2), (45.8, -10.2), (46.7, -9.6), (45.9, -8.6),
    (46.6, -7.1), (47.9, -7.2), (47.9, -6.3), (46.7, -6.2),
    (46.3, -4.4), (47.8, -4.8), (48.3, -2.8), (46.9, -2.4),
    (47.9, -1.3), (49.1, -1.8), (49.5, -0.9), (48.3, -0.3),
    (48.2, 1.5), (49.4, 2.0), (49.0, 2.8), (47.7, 2.4),
    (46.7, 3.4), (48.3, 3.9), (47.7, 5.8), (46.1, 5.4),
    (46.5, 7.1), (47.8, 7.3), (47.7, 8.2), (46.3, 8.1),
    (45.4, 9.6), (46.1, 10.8), (45.4, 11.3), (44.6, 10.2),
    (42.8, 10.6), (44.0, 11.8), (42.6, 13.2), (41.5, 12.2),
    (41.1, 13.6), (42.1, 14.4), (41.5, 15.3), (40.4, 14.4),
    (38.7, 15.3), (38.9, 16.8), (38.0, 16.9), (37.8, 15.5),
    (36.2, 15.2), (36.5, 16.7), (34.6, 17.1), (34.4, 16.5),
    (28.4, 16.3), (28.4, 17.4), (27.8, 17.4), (27.7, 18.2),
    (26.9, 18.3), (26.9, 17.4), (24.3, 17.4), (24.3, 18.3),
    (24.0, 18.7), (23.2, 18.8), (22.7, 18.3), (21.9, 18.3),
    (22.0, 17.4), (17.9, 17.4), (17.9, 19.3), (16.4, 19.4),
    (16.4, 17.4), (13.5, 17.4), (13.6, 18.8), (12.7, 19.6),
    (12.8, 20.6), (10.5, 20.6), (10.4, 19.7), (7.3, 16.5),
    (7.3, 16.3), (5.7, 16.3), (5.7, 16.6), (5.5, 16.8),
    (5.5, 16.8), (5.2, 16.6), (5.2, 16.3), (3.6, 16.4),
    (3.6, 16.5), (0.2, 19.6), (0.2, 20.5), (-1.8, 20.5),
    (-1.8, 21.8), (-2.6, 21.8), (-5.7, 22.1), (-5.8, 22.3),
    (-7.2, 22.3), (-7.2, 21.0), (-23.4, 21.0), (-23.4, 22.2),
    (-24.7, 22.2), (-24.8, 21.0), (-34.4, 21.0), (-34.4, 21.6),
    (-35.2, 22.4), (-36.5, 22.5), (-37.4, 21.7), (-37.4, 20.4),
    (-36.6, 19.5), (-35.9, 19.5), (-35.9, 16.7), (-36.3, 16.7),
    (-36.2, 15.9), (-36.5, 15.9), (-36.6, 15.8), (-39.4, 15.8),
    (-39.4, 16.6), (-39.7, 16.7), (-39.7, 17.4), (-41.1, 17.4),
    (-41.1, 16.7), (-41.9, 16.7), (-41.9, 15.3), (-41.1, 15.3),
    (-41.2, 14.9), (-40.4, 14.9), (-40.3, 11.7), (-41.1, 11.7),
    (-41.0, 11.3), (-41.7, 11.3), (-41.7, 10.6), (-41.0, 10.6),
    (-41.1, 10.2), (-40.3, 10.3), (-40.4, 7.0), (-41.1, 7.0),
    (-41.1, 6.7), (-41.9, 6.6), (-41.9, 5.2), (-41.0, 5.2),
    (-41.1, 4.5), (-40.4, 4.5), (-40.4, -5.0), (-41.0, -5.0),
    (-41.0, -5.8), (-41.9, -5.9), (-41.9, -7.2), (-41.1, -7.1),
    (-41.1, -7.5),
]
RING = [(x - OX, y - OY) for x, y in RING_L]

WEST = -40.0
NAVE_X0, NAVE_X1 = -32.0, 8.0
TRAN_X0, TRAN_X1 = 6.0, 20.0
CHOIR_X0, CHOIR_X1 = 20.0, 36.0
APSE_X = 43.0
OUTER = 10.0
AISLE = 16.0
WALL_TOP = 30.0
RIDGE = 42.0
TOWER_TOP = 45.0
SPIRE_TOP = 96.1
BAYETTE_TOP = 82.0


def box(m, x0, y0, x1, y1, z0, z1, mat):
    m.add([(x0, y0, z0), (x1, y0, z0), (x1, y1, z0), (x0, y1, z0),
           (x0, y0, z1), (x1, y0, z1), (x1, y1, z1), (x0, y1, z1)],
          [(0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7),
           (4, 5, 6, 7)], mat)


def gable_x(m, x0, x1, y0, y1, z_eave, z_ridge, mat):
    ym = (y0 + y1) / 2
    m.add([(x0, y0, z_eave), (x1, y0, z_eave), (x1, ym, z_ridge),
           (x0, ym, z_ridge), (x0, y1, z_eave), (x1, y1, z_eave)],
          [(0, 1, 2, 3), (3, 2, 5, 4), (0, 3, 4), (1, 2, 5)], mat)


def gable_y(m, x0, x1, y0, y1, z_eave, z_ridge, mat):
    xm = (x0 + x1) / 2
    m.add([(x0, y0, z_eave), (x1, y0, z_eave), (xm, y0, z_ridge),
           (x0, y1, z_eave), (x1, y1, z_eave), (xm, y1, z_ridge)],
          [(0, 1, 2), (4, 3, 5), (0, 2, 5, 3), (2, 1, 4, 5)], mat)


def spire(m, cx, cy, z, r0, apex, mat, sides=8):
    """Octagonal stone spire with a slightly concave profile."""
    n = sides
    levels = [(z, r0), (z + (apex - z) * .22, r0 * .78),
              (z + (apex - z) * .62, r0 * .40),
              (z + (apex - z) * .88, r0 * .14), (apex, .08)]
    rings = [[(cx + r * math.cos(math.pi / 8 + math.tau * i / n),
               cy + r * math.sin(math.pi / 8 + math.tau * i / n), zz)
              for i in range(n)] for zz, r in levels]
    verts = [p for ring in rings for p in ring]
    faces = []
    for k in range(len(rings) - 1):
        for i in range(n):
            j = (i + 1) % n
            faces.append((k * n + i, k * n + j, (k + 1) * n + j,
                          (k + 1) * n + i))
    faces.append(tuple(reversed(range(n))))
    m.add(verts, faces, mat)


def panel(m, cx, cy, ux, uy, nx, ny, z, w, h, mat, depth=0.10):
    plan = [(cx + ux * s * w / 2 + nx * e * depth,
             cy + uy * s * w / 2 + ny * e * depth)
            for s, e in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
    m.add([(x, y, z) for x, y in plan] + [(x, y, z + h) for x, y in plan],
          [(0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)], mat)


def lancet(m, cx, cy, ux, uy, nx, ny, z, w, h, glass, stone, *, n=5):
    r = w / 2
    spring = z + h - r * 1.15
    profile = [(-r, z), (r, z), (r, spring)]
    profile += [(r * math.cos(math.pi * i / n),
                 spring + r * 1.15 * math.sin(math.pi * i / n))
                for i in range(1, n)]
    profile += [(-r, spring)]
    m.add([(cx + ux * u + nx * .06, cy + uy * u + ny * .06, v)
           for u, v in profile], [tuple(range(len(profile)))], glass)
    for a, b in zip(profile, profile[1:] + profile[:1]):
        m.beam((cx + ux * a[0] + nx * .11, cy + uy * a[0] + ny * .11, a[1]),
               (cx + ux * b[0] + nx * .11, cy + uy * b[0] + ny * .11, b[1]),
               .18, stone)


def rose(m, cx, cy, ux, uy, nx, ny, z, r, glass, stone, lod):
    n = (20, 12, 8)[lod]
    m.add([(cx + ux * r * math.cos(math.tau * i / n) + nx * .07,
            cy + uy * r * math.cos(math.tau * i / n) + ny * .07,
            z + r * math.sin(math.tau * i / n)) for i in range(n)],
          [tuple(range(n))], glass)
    for i in range(n):
        a = math.tau * i / n
        b = math.tau * (i + 1) / n
        m.beam((cx + ux * r * math.cos(a) + nx * .11,
                cy + uy * r * math.cos(a) + ny * .11, z + r * math.sin(a)),
               (cx + ux * r * math.cos(b) + nx * .11,
                cy + uy * r * math.cos(b) + ny * .11, z + r * math.sin(b)),
               .24, stone)


def build(mesh, lod):
    stone = material("Volvic lava stone", (.145, .140, .135), .94)
    dress = material("Carved lava dressings", (.23, .22, .205), .91)
    roof = material("Dark lead roofs", (.115, .12, .125), .82)
    glass = material("Unlit glazing", (.035, .035, .04), .97,
                     double_sided=True)
    yard = material("Cathedral yard", (.30, .28, .25), .97)
    m = mesh

    prism_ring(m, RING, BASE, -0.10, yard)

    # Nave, aisles and the dark ridge roof.
    box(m, NAVE_X0, -OUTER, NAVE_X1, OUTER, BASE, WALL_TOP, stone)
    box(m, NAVE_X0 - .3, -OUTER - .3, NAVE_X1 + .3, OUTER + .3, 0.0, 1.1,
        dress)
    for sy in (-1, 1):
        box(m, NAVE_X0, sy * OUTER, NAVE_X1, sy * AISLE, BASE,
            WALL_TOP - 6.0, stone)
        box(m, NAVE_X0 + .5, sy * (AISLE - 2.0), NAVE_X1 - .5,
            sy * (AISLE - .2), WALL_TOP - 6.4, WALL_TOP - 5.6, roof)
    gable_x(m, NAVE_X0, NAVE_X1, -AISLE, AISLE, WALL_TOP, RIDGE, roof)

    # Transept with the north tour de la Bayette.
    box(m, TRAN_X0, -22.0, TRAN_X1, 22.0, BASE, WALL_TOP, stone)
    gable_y(m, TRAN_X0 - .3, TRAN_X1 + .3, -22.3, 22.3, WALL_TOP, RIDGE + .5,
            roof)

    # Choir and five-sided chevet with an ambulatory.
    box(m, CHOIR_X0, -9.5, CHOIR_X1, 9.5, BASE, WALL_TOP, stone)
    gable_x(m, CHOIR_X0, CHOIR_X1, -9.8, 9.8, WALL_TOP, RIDGE - 1.0, roof)
    apse = [(APSE_X - 8.0, -7.0), (APSE_X + 1.0, -4.2),
            (APSE_X + 2.0, 0.0), (APSE_X + 1.0, 4.2),
            (APSE_X - 8.0, 7.0)]
    m.add([(x, y, BASE) for x, y in apse]
          + [(x, y, WALL_TOP - 2.0) for x, y in apse],
          [(i, (i + 1) % 5, 5 + (i + 1) % 5, 5 + i) for i in range(5)], stone)
    m.add([(x, y, WALL_TOP - 2.0) for x, y in apse]
          + [(APSE_X - 4.0, 0.0, RIDGE - 3.0)],
          [(i, (i + 1) % 5, 5) for i in range(5)], roof)

    # Twin west towers and their 96.1 m stone spires.
    for sy in (-1, 1):
        cx, cy = -36.0, sy * 12.0
        box(m, cx - 4.5, cy - 4.5, cx + 4.5, cy + 4.5, BASE, TOWER_TOP, stone)
        box(m, cx - 4.85, cy - 4.85, cx + 4.85, cy + 4.85, TOWER_TOP - .9,
            TOWER_TOP, dress)
        for dx, dy in ((-1, -1), (1, -1), (1, 1), (-1, 1)):
            box(m, cx + dx * 3.6 - .7, cy + dy * 3.6 - .7,
                cx + dx * 3.6 + .7, cy + dy * 3.6 + .7, BASE,
                TOWER_TOP - 3.0, dress)
        spire(m, cx, cy, TOWER_TOP, 4.6, SPIRE_TOP, stone, 8)
        if lod < 2:
            for face in ((cx, cy - 4.55, 1, 0, 0, -1),
                         (cx, cy + 4.55, 1, 0, 0, 1),
                         (cx - 4.55, cy, 0, 1, -1, 0),
                         (cx + 4.55, cy, 0, 1, 1, 0)):
                lancet(m, face[0], face[1], face[2], face[3], face[4],
                       face[5], 32.0, 2.4, 9.0, glass, dress)
        if lod == 0:
            # lucarnes on the spire base
            for a in (0, math.pi / 2, math.pi, 3 * math.pi / 2):
                px = cx + 3.6 * math.cos(a)
                py = cy + 3.6 * math.sin(a)
                box(m, px - 1.0, py - 1.0, px + 1.0, py + 1.0, TOWER_TOP,
                    TOWER_TOP + 4.0, dress)

    # West facade between the towers: portals, rose and gable.
    box(m, WEST, -12.0, WEST + 2.4, 12.0, BASE, 44.0, stone)
    gable_x(m, WEST - .3, WEST + 2.7, -12.3, 12.3, 43.8, 52.0, roof)
    if lod < 2:
        for cy in (-7.5, 0.0, 7.5):
            lancet(m, WEST - .05, cy, 0, 1, -1, 0, 0.5, 3.6, 7.0, glass,
                   dress)
        rose(m, WEST - .05, 0, 0, 1, -1, 0, 30.0, 4.8, glass, dress, lod)
        for cy in (-9.5, 9.5):
            lancet(m, WEST - .05, cy, 0, 1, -1, 0, 12.0, 2.0, 8.0, glass,
                   dress)

    # Tour de la Bayette on the north transept arm.
    tx, ty = 13.0, 17.0
    box(m, tx - 3.6, ty - 3.6, tx + 3.6, ty + 3.6, BASE, 52.0, stone)
    box(m, tx - 3.95, ty - 3.95, tx + 3.95, ty + 3.95, 51.0, 52.0, dress)
    for dx, dy in ((-1, -1), (1, -1), (1, 1), (-1, 1)):
        box(m, tx + dx * 2.9 - .5, ty + dy * 2.9 - .5,
            tx + dx * 2.9 + .5, ty + dy * 2.9 + .5, BASE, 49.0, dress)
    spire(m, tx, ty, 52.0, 3.7, BAYETTE_TOP, stone, 8)
    if lod < 2:
        for face in ((tx, ty - 3.65, 1, 0, 0, -1),
                     (tx, ty + 3.65, 1, 0, 0, 1),
                     (tx - 3.65, ty, 0, 1, -1, 0),
                     (tx + 3.65, ty, 0, 1, 1, 0)):
            lancet(m, face[0], face[1], face[2], face[3], face[4], face[5],
                   40.0, 2.0, 8.0, glass, dress)

    # Flying buttresses and clerestory rhythm.
    if lod < 2:
        x = NAVE_X0 + 3.0
        while x < CHOIR_X1 - 2.0:
            if TRAN_X0 - 1.5 < x < TRAN_X1 + 1.5:
                x += 5.0
                continue
            for sy in (-1, 1):
                box(m, x - .7, sy * AISLE, x + .7, sy * (AISLE + 3.4), BASE,
                    WALL_TOP - 7.0, stone)
                if lod == 0:
                    m.beam((x, sy * (AISLE + 3.0), WALL_TOP - 7.0),
                           (x, sy * (OUTER + .3), WALL_TOP - 2.5), .55,
                           stone, depth=.5)
            x += 5.0
    if lod == 0:
        for x in range(-29, 7, 5):
            for sy in (-1, 1):
                lancet(m, x, sy * (AISLE - .02), 1, 0, 0, sy, 17.0, 1.8, 8.0,
                       glass, dress)

    m.verts = [(x, y, z) for x, y, z in m.verts]


if __name__ == "__main__":
    export("clermont-cathedral", SIZE, build, grade=(WEST, 0.0))
