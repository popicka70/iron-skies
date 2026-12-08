"""Cathedrale Saint-Jean-Baptiste de Lyon, the standing Gothic cathedral of 1944.

way/136200148 in the pinned France extract (building=cathedral, heritage=2,
wikidata Q1521).  The cathedral is 80 m long and 34 m wide, with a 32 m nave
vault and 44 m west towers (fr.wikipedia "Cathédrale Saint-Jean de Lyon");
the 12th-15th century Gothic rebuild on the right bank of the Saône stood in
June 1944.  The west front faces the Place Saint-Jean; the five-sided chevet
with its Romanesque turrets faces the river.

Frame: model_placement's oriented-envelope frame (origin = envelope centre,
+X bearing 105.36 deg towards the east/apse; +Y is the south side).  The model
is 88.74 x 50.90 m, the ring's envelope; the mapped ring includes the
buttresses, side chapels and the cloister range on the south side, which the
model fills with a hidden below-grade yard slab.  Footings 12 m.  The west
front is the -X end: twin flat-topped towers, a central rose and three
portals.  The chevet is the +X end: a five-sided apse with four turrets.

Colours are an interpretation of the pale Lyon molasse limestone and dark
slate under the in-game sun; no third-party art is embedded.
"""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from concave_cap import prism_ring
from landmark_mesh import export, material

SIZE = (88.741, 50.897)
BASE = -12.0

# The authored frame is the ring envelope's centre.  The ring literal below is
# in the OSM centroid frame; rotate the placement offset back into model axes
# and shift every vertex so the slab and building sit on the runtime placement.
OFF_E, OFF_N = 2.354, 0.311
_A = math.radians(90 - 105.3577)
OX = OFF_E * math.cos(_A) + OFF_N * math.sin(_A)
OY = -OFF_E * math.sin(_A) + OFF_N * math.cos(_A)

WEST = -40.0
FRONT = -40.0                 # west facade wall
TOWER_X0, TOWER_X1 = -40.0, -31.0
TOWER_TOP = 44.0
NAVE_X0, NAVE_X1 = -38.0, 14.0
TRAN_X0, TRAN_X1 = 12.0, 24.0
CHOIR_X0, CHOIR_X1 = 24.0, 36.0
APSE_X = 43.0
OUTER = 17.0                  # outer aisle / chapel wall
TRANSEPT_Y = 21.0
EAVE = 24.0
RIDGE = 40.0
TOWER_HALF = 4.5

# way/136200148 in the model frame (0.1 m; the mapped ring).
RING = [
    (-42.2, -13.1), (-27.8, -17.2), (-28.4, -22.4), (-13.1, -24.0),
    (-13.0, -23.5), (-8.2, -23.9), (-8.0, -24.4), (-1.3, -24.5),
    (-0.6, -24.5), (0.3, -20.3), (7.6, -21.2), (7.6, -22.2),
    (8.6, -22.2), (11.0, -22.2), (11.1, -23.5), (12.3, -23.6),
    (12.6, -22.4), (13.7, -22.5), (20.0, -23.1), (20.0, -24.1),
    (21.5, -24.2), (21.6, -23.2), (34.5, -24.0), (34.5, -24.5),
    (36.0, -24.5), (36.0, -22.1), (34.6, -22.0), (34.9, -16.1),
    (34.9, -14.3), (36.7, -14.4), (36.7, -12.6), (35.1, -12.5),
    (35.2, -8.1), (37.8, -7.8), (38.3, -9.3), (39.6, -8.8),
    (39.2, -7.4), (41.5, -5.8), (42.5, -6.8), (43.5, -5.8),
    (42.5, -4.9), (43.8, -2.5), (45.1, -3.0), (45.5, -1.4),
    (44.1, -1.1), (44.7, 1.6), (46.6, 1.9), (46.1, 3.5),
    (44.6, 3.0), (42.8, 5.4), (43.9, 6.3), (43.0, 7.5),
    (41.8, 6.7), (39.7, 8.2), (40.3, 9.5), (39.0, 10.0),
    (38.4, 8.7), (35.9, 9.2), (35.9, 13.5), (37.7, 13.6),
    (37.6, 15.3), (35.9, 15.4), (35.9, 17.2), (34.1, 17.3),
    (34.0, 15.5), (29.5, 15.7), (29.7, 21.7), (30.1, 22.2),
    (29.7, 22.6), (29.4, 22.1), (23.4, 22.3), (23.5, 23.1),
    (24.7, 23.2), (24.6, 24.9), (23.5, 24.9), (23.6, 26.2),
    (21.8, 26.2), (21.6, 25.1), (14.2, 25.2), (14.3, 26.4),
    (12.6, 26.3), (12.6, 25.3), (11.4, 25.2), (11.3, 23.5),
    (12.6, 23.4), (12.5, 19.4), (10.8, 19.5), (10.9, 21.0),
    (9.3, 21.1), (1.5, 21.5), (1.6, 23.6), (0.9, 23.7),
    (0.7, 21.6), (-2.9, 21.7), (-5.0, 21.9), (-5.0, 24.6),
    (-5.5, 24.6), (-5.8, 21.9), (-7.5, 22.0), (-7.3, 24.7),
    (-7.9, 24.8), (-8.3, 20.2), (-11.4, 20.3), (-11.2, 24.9),
    (-12.0, 24.9), (-12.0, 21.9), (-17.8, 22.1), (-17.7, 23.0),
    (-18.4, 23.1), (-18.5, 22.2), (-23.9, 22.4), (-23.9, 23.3),
    (-24.6, 23.3), (-24.6, 22.4), (-29.8, 22.5), (-30.3, 23.3),
    (-31.0, 22.8), (-30.5, 22.2), (-30.5, 21.1), (-31.6, 21.0),
    (-31.7, 18.9), (-35.8, 19.1), (-35.9, 21.5), (-41.1, 21.7),
    (-41.2, 17.6), (-39.1, 15.2), (-39.1, 13.4), (-41.4, 11.3),
    (-41.5, 9.2), (-38.9, 6.1), (-39.1, 2.3), (-41.8, -0.6),
    (-41.8, -2.8), (-39.7, -5.0), (-39.8, -6.8), (-42.1, -9.0),
]


def box(m, x0, y0, x1, y1, z0, z1, mat):
    m.add([(x0, y0, z0), (x1, y0, z0), (x1, y1, z0), (x0, y1, z0),
           (x0, y0, z1), (x1, y0, z1), (x1, y1, z1), (x0, y1, z1)],
          [(0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7),
           (4, 5, 6, 7)], mat)


def gable_x(m, x0, x1, y0, y1, z_eave, z_ridge, mat):
    """Pitched roof with the ridge along X at mid-Y."""
    ym = (y0 + y1) / 2
    m.add([(x0, y0, z_eave), (x1, y0, z_eave), (x1, ym, z_ridge),
           (x0, ym, z_ridge), (x0, y1, z_eave), (x1, y1, z_eave)],
          [(0, 1, 2, 3), (3, 2, 5, 4), (0, 3, 4), (1, 2, 5)], mat)


def gable_y(m, x0, x1, y0, y1, z_eave, z_ridge, mat):
    """Pitched roof with the ridge along Y at mid-X."""
    xm = (x0 + x1) / 2
    m.add([(x0, y0, z_eave), (x1, y0, z_eave), (xm, y0, z_ridge),
           (x0, y1, z_eave), (x1, y1, z_eave), (xm, y1, z_ridge)],
          [(0, 1, 2), (4, 3, 5), (0, 2, 5, 3), (2, 1, 4, 5)], mat)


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


def lancet(m, cx, cy, ux, uy, nx, ny, z, w, h, glass, stone, *, depth=0.10):
    """Pointed opening on a wall face (2D frame on the wall)."""
    r = w / 2
    spring = z + h - r * 1.1
    n = 5
    profile = [(-r, z), (r, z), (r, spring)]
    profile += [(r * math.cos(math.pi * i / n), spring + r * 1.1 *
                 math.sin(math.pi * i / n)) for i in range(1, n)]
    profile += [(-r, spring)]
    m.add([(cx + ux * u + nx * depth, cy + uy * u + ny * depth, v)
           for u, v in profile], [tuple(range(len(profile)))], glass)
    for a, b in zip(profile, profile[1:] + profile[:1]):
        m.beam((cx + ux * a[0] + nx * (depth + .05),
                cy + uy * a[0] + ny * (depth + .05), a[1]),
               (cx + ux * b[0] + nx * (depth + .05),
                cy + uy * b[0] + ny * (depth + .05), b[1]), .18, stone)


def rose(m, cx, cy, ux, uy, nx, ny, z, r, glass, stone, lod):
    n = (24, 14, 8)[lod]
    m.add([(cx + ux * r * math.cos(math.tau * i / n) + nx * .07,
            cy + uy * r * math.cos(math.tau * i / n) + ny * .07,
            z + r * math.sin(math.tau * i / n)) for i in range(n)],
          [tuple(range(n))], glass)
    for i in range(n):
        a = math.tau * i / n
        b = math.tau * (i + 1) / n
        m.beam((cx + ux * r * math.cos(a) + nx * .11,
                cy + uy * r * math.cos(a) + ny * .11,
                z + r * math.sin(a)),
               (cx + ux * r * math.cos(b) + nx * .11,
                cy + uy * r * math.cos(b) + ny * .11,
                z + r * math.sin(b)), .24, stone)
    if lod == 0:
        for i in range(8):
            a = math.tau * i / 8
            m.beam((cx + nx * .12, cy + ny * .12, z),
                   (cx + ux * r * .92 * math.cos(a) + nx * .12,
                    cy + uy * r * .92 * math.cos(a) + ny * .12,
                    z + r * .92 * math.sin(a)), .16, stone)


def buttress(m, x, s, z0, z1, mat, lod, *, flyer=False):
    y0, y1 = (OUTER, OUTER + 3.2) if s > 0 else (-OUTER - 3.2, -OUTER)
    box(m, x - 0.75, y0, x + 0.75, y1, z0, z1, mat)
    if flyer and z1 > EAVE - 2:
        for dz, wz in ((0.4, EAVE - 1.5), (3.4, EAVE - 5.0)):
            m.beam((x, s * (OUTER + 2.6), z1 - dz),
                   (x, s * (OUTER - 0.2), wz), .52, mat, depth=.48)
    if lod == 0:
        box(m, x - .5, s * (OUTER + 2.5) - .5, x + .5,
            s * (OUTER + 2.5) + .5, z1, z1 + .8, mat)
        cone(m, x, s * (OUTER + 2.5), z1 + .8, .42, 2.0, mat, 4, math.pi / 4)


def build(mesh, lod):
    stone = material("Lyon molasse limestone", (.50, .47, .405), .93)
    dress = material("Carved stone dressings", (.59, .555, .48), .90)
    roof = material("Dark slate", (.190, .200, .215), .86)
    void = material("Glazing", (.050, .055, .060), .98, double_sided=True)
    lead = material("Lead fleche", (.275, .295, .315), .75)
    yard = material("Cathedral yard", (.30, .28, .24), .97)
    m = mesh

    # Hidden yard slab on the mapped ring: fills the cloister and buttress
    # bays below grade without adding a visible podium.
    prism_ring(m, RING, BASE, -0.10, yard)

    # Nave and aisles.
    box(m, NAVE_X0, -OUTER, NAVE_X1, OUTER, BASE, EAVE, stone)
    box(m, NAVE_X0 - .3, -OUTER - .3, NAVE_X1 + .3, OUTER + .3, 0.0, 1.1, dress)
    gable_x(m, NAVE_X0, TRAN_X1, -OUTER - .35, OUTER + .35, EAVE - .2, RIDGE,
            roof)
    # aisle lean-to roofs against the clerestory
    for sy in (-1, 1):
        box(m, NAVE_X0 + .8, sy * (OUTER - 4.6), NAVE_X1 - .8,
            sy * (OUTER - .2), EAVE - 1.0, EAVE - .2, roof)
    # aisle outer wall is the ring line; a shallow arcade of chapels reads on
    # the sunny south side.
    if lod < 2:
        for x in range(-34, 12, 5):
            for sy in (-1, 1):
                lancet(m, x, sy * (OUTER + .04), 1, 0, 0, sy, 6.0, 1.6, 5.0,
                       void, dress)

    # Transept with its own gable.
    box(m, TRAN_X0, -TRANSEPT_Y, TRAN_X1, TRANSEPT_Y, BASE, EAVE, stone)
    gable_y(m, TRAN_X0 - .3, TRAN_X1 + .3, -TRANSEPT_Y, TRANSEPT_Y,
            EAVE - .2, RIDGE + .8, roof)
    # north and south transept frontals: rose and portal
    if lod < 2:
        for sy in (-1, 1):
            cx = (TRAN_X0 + TRAN_X1) / 2
            rose(m, cx, sy * (TRANSEPT_Y + .05), 1, 0, 0, sy, 15.0, 3.4,
                 void, dress, lod)
            lancet(m, cx, sy * (TRANSEPT_Y + .05), 1, 0, 0, sy, 0.6, 3.4, 7.0,
                   void, dress)

    # Choir and five-sided chevet.
    box(m, CHOIR_X0, -9.0, CHOIR_X1, 9.0, BASE, EAVE, stone)
    gable_x(m, CHOIR_X0, CHOIR_X1, -9.35, 9.35, EAVE - .2, RIDGE - 1.5, roof)
    apse = [(APSE_X - 7.0, -6.5), (APSE_X + 1.5, -4.0), (APSE_X + 2.4, 0.0),
            (APSE_X + 1.5, 4.0), (APSE_X - 7.0, 6.5)]
    m.add([(x, y, BASE) for x, y in apse]
          + [(x, y, EAVE - 1.0) for x, y in apse],
          [(i, (i + 1) % 5, 5 + (i + 1) % 5, 5 + i) for i in range(5)], stone)
    m.add([(x, y, EAVE - 1.0) for x, y in apse]
          + [(APSE_X - 4.0, 0.0, RIDGE - 3.0)],
          [(i, (i + 1) % 5, 5) for i in range(5)], lead)
    # ambulatory roof band
    if lod < 2:
        box(m, CHOIR_X0, -11.5, APSE_X - 5.0, 11.5, EAVE - 3.4, EAVE - 2.8,
            lead)
    # chevet windows
    if lod < 2:
        for i in range(5):
            a = math.tau * i / 5 + math.pi / 5
            px = APSE_X - 3.0 + 6.0 * math.cos(a)
            py = 8.5 * math.sin(a)
            lancet(m, px, py, -math.sin(a), math.cos(a),
                   math.cos(a), math.sin(a), 6.0, 2.0, 9.5, void, dress)

    # Four Romanesque chevet turrets.
    for cx, cy, r, top in ((35.0, -11.5, 2.4, 30.0), (35.0, 11.5, 2.4, 30.0),
                           (41.0, -6.0, 2.1, 27.0), (41.0, 6.0, 2.1, 27.0)):
        ring = [(cx + r * math.cos(math.tau * i / 10),
                 cy + r * math.sin(math.tau * i / 10)) for i in range(10)]
        m.add([(x, y, BASE) for x, y in ring] + [(x, y, top) for x, y in ring],
              [(i, (i + 1) % 10, 10 + (i + 1) % 10, 10 + i) for i in range(10)]
              + [tuple(range(10)), tuple(range(10, 20))], stone)
        cone(m, cx, cy, top, r + .15, 4.2, lead, 8, math.pi / 8)

    # Crossing fleche (a modest lead spire; the medieval crossing tower is
    # gone, so this is the 19th-century ridge flèche).
    cx = (TRAN_X0 + TRAN_X1) / 2
    cone(m, cx, 0.0, RIDGE - 1.0, 2.2, 8.0, lead, 8, math.pi / 8)
    box(m, cx - .16, -.16, cx + .16, .16, RIDGE + 7.0, RIDGE + 10.0, dress)
    box(m, cx - .9, -.12, cx + .9, .12, RIDGE + 8.4, RIDGE + 8.6, dress)

    # West front: a screen wall between the two towers, with the rose and
    # three portals, and a gable to the nave ridge.
    box(m, FRONT, -17.0, FRONT + 2.4, 17.0, BASE, 34.0, stone)
    box(m, FRONT - .3, -17.3, FRONT + 2.7, 17.3, 0.0, 1.2, dress)
    gable_x(m, FRONT - .3, FRONT + 2.7, -17.3, 17.3, 33.8, RIDGE, roof)
    if lod < 2:
        for cy in (-9.0, 0.0, 9.0):
            lancet(m, FRONT - .05, cy, 0, 1, -1, 0, 0.5, 3.8, 7.0, void, dress)
        rose(m, FRONT - .05, 0, 0, 1, -1, 0, 26.0, 5.0, void, dress, lod)
        for cy in (-12.0, -6.0, 6.0, 12.0):
            lancet(m, FRONT - .05, cy, 0, 1, -1, 0, 12.5, 1.6, 4.0, void, dress)

    # Twin west towers, 44 m to the flat parapet (west_spire = false).
    for sy in (-1, 1):
        cx = (TOWER_X0 + TOWER_X1) / 2
        cy = sy * 11.5
        box(m, cx - TOWER_HALF, cy - TOWER_HALF, cx + TOWER_HALF,
            cy + TOWER_HALF, BASE, TOWER_TOP, stone)
        for dx, dy in ((-1, -1), (1, -1), (1, 1), (-1, 1)):
            box(m, cx + dx * (TOWER_HALF - .7) - .7,
                cy + dy * (TOWER_HALF - .7) - .7,
                cx + dx * (TOWER_HALF - .7) + .7,
                cy + dy * (TOWER_HALF - .7) + .7, BASE, TOWER_TOP - 3.0,
                dress)
        box(m, cx - TOWER_HALF - .5, cy - TOWER_HALF - .5,
            cx + TOWER_HALF + .5, cy + TOWER_HALF + .5,
            TOWER_TOP - 1.0, TOWER_TOP, dress)
        if lod < 2:
            for face, (px, py, ux, uy, nx, ny) in enumerate((
                    (cx, cy - TOWER_HALF - .04, 1, 0, 0, -1),
                    (cx, cy + TOWER_HALF + .04, 1, 0, 0, 1),
                    (cx - TOWER_HALF - .04, cy, 0, 1, -1, 0),
                    (cx + TOWER_HALF + .04, cy, 0, 1, 1, 0))):
                lancet(m, px, py, ux, uy, nx, ny, 33.0, 2.6, 6.5, void, dress)
        if lod == 0:
            for dx, dy in ((-1, -1), (1, -1), (1, 1), (-1, 1)):
                px = cx + dx * (TOWER_HALF + .2)
                py = cy + dy * (TOWER_HALF + .2)
                box(m, px - .55, py - .55, px + .55, py + .55,
                    TOWER_TOP - .2, TOWER_TOP + 2.4, dress)
                cone(m, px, py, TOWER_TOP + 2.4, .55, 2.4, lead, 4, math.pi / 4)
        # clock face on the west side of each tower
        if lod < 2:
            rose(m, cx, cy, 0, 1, -1, 0, 36.0, 1.4, void, dress, 2)

    if lod < 2:
        # buttress piers and chapel bays along the nave and choir
        pitch = 5.0
        x = NAVE_X0 + 3.0
        while x < CHOIR_X1 - 1.0:
            if TRAN_X0 - 1.5 < x < TRAN_X1 + 1.5:
                x += pitch
                continue
            for sy in (-1, 1):
                buttress(m, x, sy, BASE, EAVE - 1.0, stone, lod,
                         flyer=(lod == 0))
            x += pitch
    if lod == 0:
        for z in (10.0, 18.0):
            box(m, NAVE_X0 - .15, -OUTER - .15, CHOIR_X1 + .15,
                OUTER + .15, z, z + .45, dress)
        # nave clerestory lancets between the piers
        for x in range(-33, 13, 5):
            for sy in (-1, 1):
                lancet(m, x, sy * (OUTER + .04), 1, 0, 0, sy, 13.0, 1.7, 6.0,
                       void, dress)

    # Move the whole authored frame onto the ring envelope's centre (see OX/OY).
    m.verts = [(x - OX, y - OY, z) for x, y, z in m.verts]


if __name__ == "__main__":
    export("lyon-cathedral", SIZE, build, grade=(-40.0 - OX, -OY))
