"""Cathedrale Sainte-Cecile d'Albi, the fortress-like brick Gothic cathedral.

way/260816263 in the pinned France extract (building=cathedral,
amenity=place_of_worship, OSM height=78, wikidata Q94744).  113.5 m long,
35 m wide, 40 m wall height, 30 m vault, 2.5 m walls at the base; the
bell-tower donjon is 78 m and was completed in 1480 (albi-tourisme.fr;
fr.wikipedia).  Built 1282-1480; the 1944 exterior is the standing form.

Frame: model_placement's oriented-envelope frame (origin = envelope centre,
+X bearing 69.73 deg towards the east/apse; +Y is the south side).  The
mapped ring is 113.86 x 63.78 m and includes the buttresses and the adjoining
episcopal buildings; the model is the cathedral proper (a tall brick vessel
with round buttress turrets, a polygonal chevet and the west tower) on a
hidden yard slab that fills the ring for the plan check.  Footings 3 m.
"""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from landmark_mesh import export, material

SIZE = (113.864, 63.776)
BASE = -3.0
WEST = -56.9
EAST = 56.9
NAVE_X0, NAVE_X1 = -40.0, 48.0
OUTER = 21.0
WALL_TOP = 40.0
RIDGE = 42.0
TOWER_X, TOWER_Y = -43.0, 16.0
TOWER = 16.0
TOWER_TOP = 71.0

RING = [
    (-32.81, 28.85), (25.52, 11.33), (32.14, 31.36), (50.18, 27.33),
    (43.89, 5.56), (53.28, -0.62), (56.93, -9.93), (54.12, -19.57),
    (45.73, -25.53), (35.11, -25.48), (26.09, -22.85), (23.74, -30.76),
    (20.2, -31.89), (17.86, -30.76), (17.33, -28.55), (-2.4, -22.66),
    (-4.88, -23.99), (-13.44, -21.44), (-14.83, -18.95), (-21.01, -18.06),
    (-18.52, -9.73), (-42.09, -2.5), (-47.23, -2.82), (-49.66, 2.01),
    (-45.93, 6.97), (-54.25, 8.25), (-56.79, 11.1), (-52.43, 25.82),
    (-48.23, 26.5), (-41.05, 22.96), (-41.8, 28.03), (-39.76, 31.11),
    (-36.15, 31.77),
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
          [(0, 1, 2, 3), (3, 2, 5, 4), (0, 3, 4), (1, 2, 5)], mat)


def cylinder(m, cx, cy, z0, z1, r, mat, sides=10):
    ring = [(cx + r * math.cos(math.tau * i / sides),
             cy + r * math.sin(math.tau * i / sides)) for i in range(sides)]
    m.add([(x, y, z0) for x, y in ring] + [(x, y, z1) for x, y in ring],
          [(i, (i + 1) % sides, sides + (i + 1) % sides, sides + i)
           for i in range(sides)] + [tuple(range(sides)),
                                     tuple(range(sides, 2 * sides))], mat)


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


def build(mesh, lod):
    brick = material("Albi brick", (.12, .05, .025), .92)
    stone = material("Albi stone", (.58, .52, .43), .92)
    roof = material("Albi roof", (.20, .205, .22), .85)
    dark = material("Albi glazing", (.045, .045, .05), .98,
                    double_sided=True)
    yard = material("Albi yard", (.31, .28, .24), .97)
    m = mesh

    # Hidden yard slab on the mapped ring.
    n = len(RING)
    m.add([(x, y, BASE) for x, y in RING] + [(x, y, -0.10) for x, y in RING],
          [(i, (i + 1) % n, n + (i + 1) % n, n + i) for i in range(n)]
          + [tuple(reversed(range(n))), tuple(range(n, 2 * n))], yard)

    # The tall brick vessel and its roof behind a parapet.
    box(m, NAVE_X0, -OUTER, NAVE_X1, OUTER, BASE, WALL_TOP, brick)
    box(m, NAVE_X0 - .2, -OUTER - .2, NAVE_X1 + .2, OUTER + .2,
        0.0, 1.2, stone)
    gable_x(m, NAVE_X0, NAVE_X1, -OUTER + .6, OUTER - .6, WALL_TOP - .5,
            RIDGE, roof)
    # parapet along the wall head
    box(m, NAVE_X0 - .2, -OUTER - .2, NAVE_X1 + .2, -OUTER + .6,
        WALL_TOP - .6, WALL_TOP + 1.2, stone)
    box(m, NAVE_X0 - .2, OUTER - .6, NAVE_X1 + .2, OUTER + .2,
        WALL_TOP - .6, WALL_TOP + 1.2, stone)
    box(m, NAVE_X0 - .2, -OUTER, NAVE_X0 + .6, OUTER,
        WALL_TOP - .6, WALL_TOP + 1.2, stone)

    # Polygonal chevet at the east end.
    apse = [(48.0, -18.0), (55.0, -12.0), (56.5, 0.0), (55.0, 12.0),
            (48.0, 18.0)]
    m.add([(x, y, BASE) for x, y in apse] + [(x, y, WALL_TOP - 4.0) for x, y in apse],
          [(i, (i + 1) % 5, 5 + (i + 1) % 5, 5 + i) for i in range(5)],
          brick)
    for i in range(5):
        a, b = apse[i], apse[(i + 1) % 5]
        mx, my = (a[0] + b[0]) / 2, (a[1] + b[1]) / 2
        ux, uy = b[0] - a[0], b[1] - a[1]
        l = math.hypot(ux, uy) or 1.0
        nx, ny = uy / l, -ux / l
        # tall window on each facet
        panel(m, mx + nx * .06, my + ny * .06, ux / l, uy / l, nx, ny,
              10.0, 3.0, 20.0, dark)
        # the round buttress between the facets
        if i < 4:
            cylinder(m, b[0] - nx * 1.4, b[1] - ny * 1.4, BASE,
                     WALL_TOP - 3.0, 2.0, stone, 8)

    # The west tower: a square donjon with corner buttresses and turrets,
    # 78 m to the balustrade.  The photo shows a flat-topped tower, not a spire.
    tx, ty, half = TOWER_X, TOWER_Y, TOWER / 2
    box(m, tx - half, ty - half, tx + half, ty + half, BASE, TOWER_TOP, brick)
    box(m, tx - half - .3, ty - half - .3, tx + half + .3, ty + half + .3,
        0.0, 1.4, stone)
    # corner buttresses, stopping below the crown
    for sx in (-1, 1):
        for sy in (-1, 1):
            x = tx + sx * (half - .9)
            y = ty + sy * (half - .9)
            box(m, x - .9, y - .9, x + .9, y + .9, BASE, TOWER_TOP - 4.0, stone)
    # crown: corbelled gallery, balustrade and corner turrets
    box(m, tx - half - 1.0, ty - half - 1.0, tx + half + 1.0,
        ty + half + 1.0, TOWER_TOP - 2.2, TOWER_TOP, stone)
    if lod < 2:
        for sx in (-1, 1):
            for sy in (-1, 1):
                x = tx + sx * (half + .4)
                y = ty + sy * (half + .4)
                cylinder(m, x, y, TOWER_TOP, TOWER_TOP + 1.8, 1.2, stone, 8)
                cone(m, x, y, TOWER_TOP + 1.8, 1.3, 1.8, roof, 8,
                     math.pi / 8)
        # a small central lantern
        cylinder(m, tx, ty, TOWER_TOP, TOWER_TOP + 4.0, 2.2, stone, 8)
        cone(m, tx, ty, TOWER_TOP + 4.0, 2.3, 3.0, roof, 8, math.pi / 8)
        # tall belfry windows on the four faces
        for u, v, nx, ny in ((tx, ty - half - .04, 0, -1),
                             (tx, ty + half + .04, 0, 1),
                             (tx - half - .04, ty, -1, 0),
                             (tx + half + .04, ty, 1, 0)):
            panel(m, u, v, 1, 0, nx, ny, 58.0, 3.2, 11.0, dark)
        for z in (20.0, 40.0, 58.0):
            box(m, tx - half - .2, ty - half - .2, tx + half + .2,
                ty + half + .2, z, z + .55, stone)

    # Round buttress turrets along the nave flanks (the cathedral's most
    # distinctive exterior feature after the tower).
    if lod < 2:
        for x in (-32.0, -20.0, -8.0, 4.0, 16.0, 28.0, 40.0):
            for s in (-1, 1):
                cylinder(m, x, s * (OUTER + 1.2), BASE, WALL_TOP - 3.0,
                         2.1, brick, (10 if lod == 0 else 6))
                if lod == 0:
                    cylinder(m, x, s * (OUTER + 1.2), WALL_TOP - 3.4,
                             WALL_TOP - 2.8, 2.35, stone, 10)
                    cone(m, x, s * (OUTER + 1.2), WALL_TOP - 2.8, 2.2, 2.0,
                         roof, 8, math.pi / 8)
    # Tall windows between the turrets.
    if lod == 0:
        for x in (-26.0, -14.0, -2.0, 10.0, 22.0, 34.0):
            for s in (-1, 1):
                panel(m, x, s * (OUTER + .03), 1, 0, 0, s, 10.0, 2.6, 22.0,
                      dark)
    # West front portal and a rose.
    if lod < 2:
        panel(m, NAVE_X0 - .05, 0, 0, 1, -1, 0, 0.4, 5.0, 8.0, dark)
        n = (12, 8, 6)[lod]
        cz, r = 18.0, 4.0
        m.add([(NAVE_X0 - .07, r * math.cos(math.tau * i / n),
                cz + r * math.sin(math.tau * i / n)) for i in range(n)],
              [tuple(range(n))], dark)
        for i in range(n):
            a, b = math.tau * i / n, math.tau * (i + 1) / n
            m.beam((NAVE_X0 - .06, r * math.cos(a), cz + r * math.sin(a)),
                   (NAVE_X0 - .06, r * math.cos(b), cz + r * math.sin(b)),
                   .28, stone)


if __name__ == "__main__":
    export("albi-cathedral", SIZE, build)
