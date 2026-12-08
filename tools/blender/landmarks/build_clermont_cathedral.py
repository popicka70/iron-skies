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
roofs and the unlit glazing; no third-party art is embedded.  Round 3 (wave
13A) darkens the basalt to a charcoal-black albedo (it read mid-grey in the
noon Forward+ capture), rebuilds the flying buttresses as masonry flyers on
weighted pinnacle piers, and breaks the smooth spires with ribs, crocket
courses, lancet slits and string courses.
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


def collar(m, cx, cy, z, r, height, mat, sides=8):
    """A projecting string course ring around a spire/tower."""
    n = sides
    lo = [(cx + r * math.cos(math.pi / 8 + math.tau * i / n),
           cy + r * math.sin(math.pi / 8 + math.tau * i / n), z)
          for i in range(n)]
    m.prism(lo, [(x, y, z + height) for x, y, _ in lo], mat)


def spire(m, cx, cy, z, r0, apex, mat, dress, glass, lod, sides=8):
    """Octagonal stone spire with a slightly concave profile.

    Round 3 adds the Gothic articulation the silhouette needs at close range:
    raised arris ribs, two string-course collars, crockets on the upper edges
    and lancet slits on the lower faces.  LOD1 keeps the ribs and collars;
    LOD2 stays the plain reduced silhouette.
    """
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
    if lod >= 2:
        return

    # Raised ribs on every arris, following the concave profile.
    for i in range(n):
        for k in range(len(rings) - 1):
            m.beam(rings[k][i], rings[k + 1][i], .24, dress, depth=.16,
                   sides=4)
    # String-course collars at the set-offs.
    for k, h in ((1, .36), (2, .28)):
        collar(m, cx, cy, levels[k][0] - .06, levels[k][1] + .10, h, dress,
               sides=n)
    if lod != 0:
        return
    # Crockets: short projecting blocks on the upper arrises.
    for k in (2, 3):
        for i in range(n):
            x, y, zz = rings[k][i]
            nx, ny = x - cx, y - cy
            ln = math.hypot(nx, ny) or 1.0
            m.block(x + nx / ln * .10, y + ny / ln * .10, zz - .18,
                    .34, .34, .36, dress)
    # Narrow lancet slits on the lower faces.
    for i in range(n):
        a = math.pi / 8 + math.tau * (i + .5) / n
        nx, ny = math.cos(a), math.sin(a)
        tx, ty = -ny, nx
        r = levels[0][1] * .93
        px, py = cx + nx * (r + .035), cy + ny * (r + .035)
        z0 = z + (apex - z) * .10
        w, h = .34, 2.3
        tip = z0 + h
        m.add([(px - tx * w / 2, py - ty * w / 2, z0),
               (px + tx * w / 2, py + ty * w / 2, z0),
               (px + tx * w / 2, py + ty * w / 2, tip - .55),
               (px, py, tip),
               (px - tx * w / 2, py - ty * w / 2, tip - .55)],
              [(0, 1, 2, 3, 4)], glass)


def flyer_bay(m, x, sy, reach, stone, dress, lod):
    """A masonry flyer on a weighed pinnacle pier instead of a thin stick."""
    lo, hi = sorted((sy * (reach - 3.2), sy * reach))
    # Battered plinth and shaft.
    box(m, x - 1.35, lo - .35, x + 1.35, hi + .35, BASE, 3.6, stone)
    box(m, x - 1.05, lo, x + 1.05, hi, 3.6, 25.0, stone)
    for zz, h in ((11.6, .32), (18.0, .30), (23.6, .34)):
        box(m, x - 1.14, lo - .12, x + 1.14, hi + .12, zz, zz + h, dress)
    # Battered head, tapering pinnacle shaft and crocketed cap.
    box(m, x - 1.18, lo - .16, x + 1.18, hi + .16, 25.0, 26.3, dress)
    apex = 26.3
    ph = 3.6
    m.prism([(x - 1.02, lo - .04, apex), (x + 1.02, lo - .04, apex),
             (x + 1.02, hi + .04, apex), (x - 1.02, hi + .04, apex)],
            [(x - .56, lo + .42, apex + ph), (x + .56, lo + .42, apex + ph),
             (x + .56, hi - .42, apex + ph), (x - .56, hi - .42, apex + ph)],
            dress)
    m.add([(x - .56, lo + .42, apex + ph), (x + .56, lo + .42, apex + ph),
           (x + .56, hi - .42, apex + ph), (x - .56, hi - .42, apex + ph),
           (x, (lo + hi) / 2, apex + ph + 3.0)],
          [(0, 1, 4), (1, 2, 4), (2, 3, 4), (3, 0, 4)], dress)
    if lod == 0:
        for side in (-1, 1):
            for k in range(3):
                zz = apex + .8 + k * 1.0
                m.block(x + side * .74, (lo + hi) / 2, zz, .32, .32, .34,
                        dress)
    # The flyer itself: a deep rectangular masonry member with a shadowed
    # secondary arch under its outer half.
    out_y, in_y = sy * (reach - .3), sy * (OUTER + .55)
    m.beam((x, out_y, 24.6), (x, in_y, WALL_TOP - 1.4), 1.05, stone,
           depth=1.35)
    if lod == 0:
        m.beam((x, out_y, 21.6), (x, sy * (OUTER + 1.9), WALL_TOP - 3.2),
               .58, stone, depth=.72)
        m.beam((x, sy * (OUTER + 1.0), WALL_TOP - 2.2),
               (x, sy * (OUTER + 1.0), WALL_TOP + .2), .9, stone, depth=.9)
    # The clerestory responds the flyer lands on.
    ay, by = sorted((sy * OUTER, sy * (OUTER + 1.05)))
    box(m, x - .58, ay, x + .58, by, 25.0, WALL_TOP + .4, stone)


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
    # Near-black Volvic basalt: 0.047 linear is about 0.24 sRGB, so the noon
    # sun lifts the sunlit face to charcoal rather than mid-grey while the
    # carved dressings still catch light.  The lead roof is a hair lighter and
    # cooler than the stone, and the glazing is near-black, so roof and window
    # contrast stays crisp against the dark wall.
    stone = material("Volvic lava stone", (.047, .045, .043), .95)
    dress = material("Carved lava dressings", (.105, .100, .092), .92)
    roof = material("Dark lead roofs", (.075, .082, .092), .80)
    glass = material("Unlit glazing", (.008, .008, .010), .98,
                     double_sided=True)
    yard = material("Cathedral yard", (.16, .15, .135), .97)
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
        for zz, h in ((13.0, .34), (26.0, .30), (38.0, .34)):
            box(m, cx - 4.74, cy - 4.74, cx + 4.74, cy + 4.74, zz, zz + h,
                dress)
        for dx, dy in ((-1, -1), (1, -1), (1, 1), (-1, 1)):
            box(m, cx + dx * 3.6 - .7, cy + dy * 3.6 - .7,
                cx + dx * 3.6 + .7, cy + dy * 3.6 + .7, BASE,
                TOWER_TOP - 3.0, dress)
        spire(m, cx, cy, TOWER_TOP, 4.6, SPIRE_TOP, stone, dress, glass, lod)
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
    for zz, h in ((20.0, .32), (34.0, .30), (45.0, .32)):
        box(m, tx - 3.74, ty - 3.74, tx + 3.74, ty + 3.74, zz, zz + h, dress)
    for dx, dy in ((-1, -1), (1, -1), (1, 1), (-1, 1)):
        box(m, tx + dx * 2.9 - .5, ty + dy * 2.9 - .5,
            tx + dx * 2.9 + .5, ty + dy * 2.9 + .5, BASE, 49.0, dress)
    spire(m, tx, ty, 52.0, 3.7, BAYETTE_TOP, stone, dress, glass, lod)
    if lod < 2:
        for face in ((tx, ty - 3.65, 1, 0, 0, -1),
                     (tx, ty + 3.65, 1, 0, 0, 1),
                     (tx - 3.65, ty, 0, 1, -1, 0),
                     (tx + 3.65, ty, 0, 1, 1, 0)):
            lancet(m, face[0], face[1], face[2], face[3], face[4], face[5],
                   40.0, 2.0, 8.0, glass, dress)

    # Flying buttresses and clerestory rhythm: deep masonry flyers carried on
    # weighted pinnacle piers, not the round-3 thin sticks.
    if lod < 2:
        x = NAVE_X0 + 3.0
        while x < CHOIR_X1 - 2.0:
            if TRAN_X0 - 1.5 < x < TRAN_X1 + 1.5:
                x += 5.0
                continue
            reach = 19.4 if x <= 20.0 else 14.2
            for sy in (-1, 1):
                flyer_bay(m, x, sy, reach, stone, dress, lod)
            x += 5.0
    if lod == 0:
        for x in range(-29, 7, 5):
            for sy in (-1, 1):
                lancet(m, x, sy * (AISLE - .02), 1, 0, 0, sy, 17.0, 1.8, 8.0,
                       glass, dress)

    m.verts = [(x, y, z) for x, y, z in m.verts]


if __name__ == "__main__":
    export("clermont-cathedral", SIZE, build, grade=(WEST, 0.0))
