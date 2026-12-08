"""Basilique Notre-Dame de Fourviere, Lyon — the standing 1944 basilica.

way/29179429 in the pinned France extract (amenity=place_of_worship,
building=church, heritage=2, wikidata Q1516).  The Romano-Byzantine basilica
by Pierre Bossan was built 1872-1896 on the Fourviere hill: 86 m long and
35 m wide with four main towers, a gilded Virgin on the bell tower, an apse
and a mosaic interior (en.wikipedia infobox; fr.wikipedia).  The OSM ring's
oriented envelope is 75.67 x 31.95 m and maps the church body with its tower
bays, not the parvis; the authored model is the church within that ring.

Frame: model_placement's oriented-envelope frame (origin = envelope centre,
+X bearing 90.73 deg towards the east/apse; +Y is the north side).  The west
front is the -X end with the four-column portico; the five-sided apse is the
+X end.  The four octagonal corner towers stand at the nave corners.

Ground: the 30 m tile set samples 284.4-296.0 m over the ring (11.6 m of
relief on the hill crest), so the landmark opts into ground_fit = max_skirt;
the model footings reach -10 m.  Colours are an interpretation of the white
"pierre du Midi" limestone and dark slate/lead roofs; no third-party art is
embedded.
"""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from concave_cap import prism_ring
from landmark_mesh import export, material

SIZE = (75.67, 31.948)
BASE = -10.0

OFF_E, OFF_N = 2.665, -2.484
_A = math.radians(90 - 90.7326)
OX = OFF_E * math.cos(_A) + OFF_N * math.sin(_A)
OY = -OFF_E * math.sin(_A) + OFF_N * math.cos(_A)

NAVE_X0, NAVE_X1 = -32.0, 30.0
OUTER = 10.5
EAVE = 24.0
RIDGE = 35.0
TOWER_TOP = 40.0
TOWER_ROOF = 48.0
FRONT = -34.0
APSE_X = 36.0

RING = [
    (15.9, -12.0), (15.9, -10.8), (17.9, -8.5), (22.0, -8.5),
    (24.4, -9.9), (27.0, -10.6), (27.0, -11.4), (28.5, -11.4),
    (28.5, -10.7), (33.8, -8.9), (34.3, -9.6), (35.7, -8.7),
    (35.1, -8.0), (38.3, -3.6), (39.1, -3.9), (39.3, -3.7),
    (40.1, -4.1), (40.4, -2.9), (38.6, -2.1), (38.5, 3.6),
    (40.5, 4.2), (40.0, 5.2), (39.2, 5.1), (39.1, 5.3),
    (38.3, 5.0), (35.1, 9.5), (35.5, 10.1), (34.3, 10.9),
    (33.8, 10.3), (28.6, 12.0), (28.5, 12.9), (27.0, 12.9),
    (26.9, 12.0), (24.4, 11.3), (22.6, 9.8), (18.7, 9.6),
    (15.9, 11.4), (15.8, 13.5), (11.5, 13.5), (11.5, 11.5),
    (1.2, 11.5), (1.2, 13.5), (-3.7, 13.5), (-3.7, 11.5),
    (-14.1, 11.5), (-14.1, 13.5), (-19.0, 13.5), (-19.0, 11.6),
    (-29.4, 11.6), (-29.5, 13.3), (-31.4, 13.3), (-33.3, 13.2),
    (-35.0, 10.2), (-35.1, -8.6), (-33.8, -11.9), (-29.3, -11.9),
    (-29.3, -9.9), (-19.1, -9.9), (-19.0, -11.8), (-15.5, -11.9),
    (-14.8, -15.2), (-14.2, -16.4), (-13.1, -17.3), (-11.3, -18.3),
    (-7.0, -18.4), (-4.4, -15.9), (-3.3, -14.6), (-2.8, -13.5),
    (-2.3, -11.9), (1.2, -11.9), (1.2, -9.9), (11.5, -9.9),
    (11.5, -12.0),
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


def gable_y(m, x0, x1, y0, y1, z_eave, z_ridge, mat):
    xm = (x0 + x1) / 2
    m.add([(x0, y0, z_eave), (x1, y0, z_eave), (xm, y0, z_ridge),
           (x0, y1, z_eave), (x1, y1, z_eave), (xm, y1, z_ridge)],
          [(0, 1, 2), (4, 3, 5), (0, 2, 5, 3), (2, 1, 4, 5)], mat)


def octagon(m, cx, cy, z0, z1, r, mat, sides=8, phase=math.pi / 8):
    lo = [(cx + r * math.cos(phase + math.tau * i / sides),
           cy + r * math.sin(phase + math.tau * i / sides), z0)
          for i in range(sides)]
    hi = [(x, y, z1) for x, y, _ in lo]
    m.prism(lo, hi, mat)


def spire(m, cx, cy, z, r, h, mat, sides=8, phase=math.pi / 8):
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


def arch(m, cx, cy, ux, uy, nx, ny, z, w, h, glass, stone, lod, *, depth=.1):
    r = w / 2
    n = (8, 5, 3)[lod]
    profile = [(-r, z), (r, z), (r, z + h - r)]
    profile += [(r * math.cos(math.pi * i / n),
                 z + h - r + r * math.sin(math.pi * i / n))
                for i in range(1, n)]
    profile += [(-r, z + h - r)]
    m.add([(cx + ux * u + nx * depth, cy + uy * u + ny * depth, v)
           for u, v in profile], [tuple(range(len(profile)))], glass)
    for a, b in zip(profile, profile[1:] + profile[:1]):
        m.beam((cx + ux * a[0] + nx * (depth + .05),
                cy + uy * a[0] + ny * (depth + .05), a[1]),
               (cx + ux * b[0] + nx * (depth + .05),
                cy + uy * b[0] + ny * (depth + .05), b[1]), .20, stone)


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
               .26, stone)


def build(mesh, lod):
    stone = material("Fourviere limestone", (.54, .51, .445), .92)
    dress = material("Carved limestone dressings", (.63, .595, .52), .89)
    roof = material("Dark slate", (.185, .195, .215), .86)
    lead = material("Apse lead", (.29, .31, .33), .74)
    glass = material("Mosaic and glazing", (.055, .060, .065), .94,
                     double_sided=True)
    gold = material("Gilded accents", (.86, .64, .18), .40, .20)
    yard = material("Basilica yard", (.31, .29, .25), .97)
    m = mesh

    prism_ring(m, RING, BASE, -0.10, yard)

    # Main vessel, aisles and the long slate roof.
    box(m, NAVE_X0, -6.5, NAVE_X1, 6.5, BASE, EAVE, stone)
    for sy in (-1, 1):
        box(m, NAVE_X0, sy * 6.5, NAVE_X1, sy * OUTER, BASE, EAVE - 4.0, stone)
        box(m, NAVE_X0 + .5, sy * 9.0, NAVE_X1 - .5, sy * 10.8,
            EAVE - 4.4, EAVE - 3.6, roof)
    gable_x(m, NAVE_X0, NAVE_X1, -OUTER, OUTER, EAVE, RIDGE, roof)
    box(m, NAVE_X0 - .2, -OUTER - .2, NAVE_X1 + .2, OUTER + .2, 0.0, 1.2, dress)

    # West front: a four-column portico with a rose and three portals.
    box(m, FRONT, -OUTER, FRONT + 2.2, OUTER, BASE, 30.0, stone)
    gable_x(m, FRONT - .3, FRONT + 2.5, -OUTER - .3, OUTER + .3, 29.8, RIDGE,
            roof)
    if lod < 2:
        for cy in (-7.5, 0.0, 7.5):
            arch(m, FRONT - .05, cy, 0, 1, -1, 0, 0.4, 3.4, 6.2, glass, dress,
                 lod)
        rose(m, FRONT - .05, 0, 0, 1, -1, 0, 24.0, 4.4, glass, dress, lod)
    for cy in (-8.5, -3.0, 3.0, 8.5):
        octagon(m, FRONT - .5, cy, BASE, 22.0, .9, dress, 8, math.pi / 8)
        if lod < 2:
            box(m, FRONT - 1.5, cy - .9, FRONT - 1.35, cy + .9,
                21.4, 22.0, dress)

    # Five-sided apse with a lead half-dome.
    apse = [(APSE_X - 5.0, -7.5), (APSE_X + 2.6, -4.5),
            (APSE_X + 3.4, 0.0), (APSE_X + 2.6, 4.5),
            (APSE_X - 5.0, 7.5)]
    m.add([(x, y, BASE) for x, y in apse]
          + [(x, y, EAVE - 1.5) for x, y in apse],
          [(i, (i + 1) % 5, 5 + (i + 1) % 5, 5 + i) for i in range(5)], stone)
    m.add([(x, y, EAVE - 1.5) for x, y in apse] + [(APSE_X - 2.0, 0.0, 30.0)],
          [(i, (i + 1) % 5, 5) for i in range(5)], lead)
    if lod < 2:
        for i in range(5):
            a = math.tau * i / 5 + math.pi / 5
            px = APSE_X - 1.0 + 5.2 * math.cos(a)
            py = 10.0 * math.sin(a)
            arch(m, px, py, -math.sin(a), math.cos(a), math.cos(a),
                 math.sin(a), 7.0, 1.9, 8.0, glass, dress, lod)

    # Four octagonal corner towers, 48 m to the roof apex (estimated from the
    # 86 m length and the tower bays: no published height is quoted).
    for cx in (-30.0, 30.0):
        for cy in (-7.5, 7.5):
            octagon(m, cx, cy, BASE, TOWER_TOP, 4.2, stone)
            octagon(m, cx, cy, TOWER_TOP - .8, TOWER_TOP, 4.55, dress)
            if lod < 2:
                for i in range(8):
                    a = math.tau * i / 8
                    if i % 2 == 0:
                        px = cx + 4.25 * math.cos(a)
                        py = cy + 4.25 * math.sin(a)
                        arch(m, px, py, -math.sin(a), math.cos(a),
                             math.cos(a), math.sin(a), TOWER_TOP - 12.0,
                             1.8, 7.0, glass, dress, lod)
            spire(m, cx, cy, TOWER_TOP, 4.35, TOWER_ROOF - TOWER_TOP, roof, 8,
                  math.pi / 8)
            # corner pinnacles at the tower foot
            if lod == 0:
                for i in range(4):
                    a = math.tau * i / 4 + math.pi / 4
                    px, py = cx + 3.3 * math.cos(a), cy + 3.3 * math.sin(a)
                    box(m, px - .4, py - .4, px + .4, py + .4,
                        TOWER_TOP - 1.0, TOWER_TOP + 1.4, dress)

    # Low central lantern over the crossing.
    octagon(m, 0.0, 0.0, RIDGE - 1.5, RIDGE + 3.0, 2.6, stone)
    spire(m, 0.0, 0.0, RIDGE + 3.0, 2.2, 5.0, lead, 8, math.pi / 8)
    if lod == 0:
        box(m, -.12, -.12, .12, .12, RIDGE + 7.8, RIDGE + 9.6, gold)
        box(m, -.7, -.10, .7, .10, RIDGE + 8.9, RIDGE + 9.1, gold)

    if lod < 2:
        # bay rhythm: pilasters and arched windows along both flanks
        for x in range(-30, 29, 5):
            for sy in (-1, 1):
                box(m, x - .5, sy * (OUTER + .0), x + .5,
                    sy * (OUTER + 1.1), BASE, EAVE - 1.0, stone)
                arch(m, x + 2.5, sy * (OUTER + .05), 1, 0, 0, sy, 3.0,
                     1.8, 6.0, glass, dress, lod)
    if lod == 0:
        # string course and a pale mosaic frieze band under the eaves
        box(m, NAVE_X0 - .2, -OUTER - .2, NAVE_X1 + .2, OUTER + .2,
            20.0, 20.5, dress)
        box(m, FRONT - .3, -OUTER - .3, FRONT + 2.5, OUTER + .3,
            27.0, 27.4, dress)

    m.verts = [(x - OX, y - OY, z) for x, y, z in m.verts]


if __name__ == "__main__":
    export("fourviere", SIZE, build, grade=(FRONT - OX, -OY))
