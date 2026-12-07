"""Cathedrale Saint-Andre de Bordeaux, the standing Gothic cathedral of 1944.

way/80181137 in the pinned France extract (building=cathedral,
amenity=place_of_worship, wikidata Q656738).  124 m long, 18 m wide at the
transept, two west spires to 81 m; the 29 m vault is the interior height and
the exterior ridge is lower.  The 13th-16th century Gothic rebuild stood in
1944, with the 19th-century west spires.  The detached Tour Pey-Berland is a
separate asset (build_tour_pey_berland.py).

Frame: model_placement's oriented-envelope frame (origin = envelope centre,
+X bearing 77.04 deg towards the east/apse; +Y is the north side).  The model
is 128.96 x 54.32 m, the ring's envelope; the mapped ring includes the
buttresses and the side chapels, which the model fills with piers and chapel
bays.  Footings 3 m below grade.  The west front is the -X end: twin towers,
a central rose and three portals.  The chevet is the +X end: a five-sided
apse with an ambulatory.

Colours are an interpretation of the pale Bordeaux limestone and dark slate
under the in-game sun, informed by the checked PD photograph (see
docs/art/landmark-references.md); no third-party art is embedded.
"""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from landmark_mesh import export, material

SIZE = (128.961, 54.321)     # ring's oriented envelope (model_placement)
BASE = -3.0                   # footings below the sampled square

WEST = -64.48
EAST = 64.48
NAVE_W = 19.0                 # central vessel (the photo's nave is 18 m)
AISLE = 5.0                   # each side chapel / aisle
OUTER = 20.0                  # outer chapel wall (40 m across)
PIER = 26.5                   # buttress/pier face at the ring's wide line
EAVE = 24.0
RIDGE = 36.0
APSE_TOP = 29.0
TOWER_TOP = 50.0
BELFRY_TOP = 60.0
SPIRE_TOP = 78.0
APEX = 81.0                   # the cited west-spire apex

NAVE_X0, NAVE_X1 = -57.0, 10.0
FRONT = -57.0
TRAN_X0, TRAN_X1 = 8.0, 22.0
CHOIR_X0, CHOIR_X1 = 22.0, 48.0
APSE_X = 63.5

# way/80181137 in the model frame, simplified to 0.8 m (the mapped ring).
RING = [
    (-64.48, -8.13), (-62.07, -8.49), (-62.2, -14.03), (-57.35, -13.84),
    (-57.96, -25.41), (-31.75, -27.16), (-28.94, -26.73), (-28.97, -23.99),
    (-25.45, -24.05), (-25.23, -25.18), (-18.04, -24.26), (-9.17, -25.54),
    (-8.32, -23.25), (-5.15, -23.41), (-5.25, -25.51), (-2.69, -25.59),
    (-2.65, -24.19), (-0.04, -22.87), (3.36, -23.0), (5.87, -24.56),
    (5.74, -26.1), (8.25, -26.18), (8.34, -24.08), (11.71, -24.35),
    (11.64, -26.3), (12.85, -26.42), (14.02, -26.43), (14.15, -24.5),
    (18.36, -24.83), (18.24, -26.69), (20.51, -26.81), (20.57, -25.01),
    (24.43, -24.98), (24.35, -27.0), (26.96, -27.16), (27.05, -25.07),
    (31.27, -25.32), (31.15, -26.79), (33.59, -26.93), (34.26, -24.06),
    (36.97, -27.14), (38.27, -27.1), (43.11, -24.71), (42.5, -23.99),
    (44.22, -21.12), (45.91, -23.26), (48.05, -22.02), (46.83, -19.49),
    (51.8, -19.47), (54.72, -15.06), (53.49, -11.43), (56.67, -12.54),
    (57.6, -10.17), (55.56, -9.24), (60.72, -9.88), (63.69, -7.28),
    (63.61, -2.41), (64.48, -2.15), (60.35, 2.64), (55.15, 1.95),
    (58.37, 2.86), (57.68, 5.31), (54.49, 4.63), (56.42, 8.01),
    (53.5, 11.99), (54.1, 12.59), (49.1, 13.6), (50.61, 15.79),
    (48.62, 17.36), (46.72, 15.61), (45.9, 19.34), (41.24, 21.46),
    (36.66, 19.35), (36.41, 22.44), (34.62, 22.47), (34.49, 21.24),
    (29.86, 21.64), (30.06, 24.04), (27.74, 24.24), (27.63, 21.75),
    (23.37, 22.08), (23.58, 24.56), (21.31, 24.67), (21.11, 22.27),
    (17.06, 22.51), (17.31, 25.6), (15.09, 25.71), (14.8, 22.7),
    (11.3, 22.92), (11.41, 25.1), (8.97, 25.23), (6.43, 22.5),
    (4.56, 23.49), (2.65, 22.68), (0.61, 25.82), (-1.93, 26.05),
    (-3.19, 24.05), (-5.52, 24.17), (-5.37, 26.26), (-7.3, 26.41),
    (-7.47, 24.23), (-9.78, 24.13), (-17.36, 24.66), (-17.33, 27.08),
    (-19.39, 27.16), (-19.58, 24.84), (-21.02, 24.91), (-21.11, 23.2),
    (-19.79, 23.07), (-20.99, 12.3), (-26.75, 12.49), (-27.54, 14.87),
    (-29.87, 14.99), (-29.97, 12.57), (-35.13, 12.82), (-35.64, 16.42),
    (-38.3, 16.6), (-39.18, 13.05), (-44.47, 13.24), (-45.08, 14.35),
    (-52.47, 13.61), (-53.21, 15.67), (-56.05, 15.79), (-56.12, 14.63),
    (-62.45, 15.99), (-63.76, 12.59), (-63.42, -5.23),
]


def box(m, x0, y0, x1, y1, z0, z1, mat):
    m.add([(x0, y0, z0), (x1, y0, z0), (x1, y1, z0), (x0, y1, z0),
           (x0, y0, z1), (x1, y0, z1), (x1, y1, z1), (x0, y1, z1)],
          [(0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7),
           (4, 5, 6, 7)], mat)


def gable_x(m, x0, x1, y0, y1, z_eave, z_ridge, mat):
    """Gabled roof with the ridge along X at mid-Y."""
    ym = (y0 + y1) / 2
    m.add([(x0, y0, z_eave), (x1, y0, z_eave), (x1, ym, z_ridge),
           (x0, ym, z_ridge), (x0, y1, z_eave), (x1, y1, z_eave)],
          [(0, 1, 2, 3), (3, 2, 5, 4)], mat)
    # close the two gable ends
    m.add([(x0, y0, z_eave), (x0, ym, z_ridge), (x0, y1, z_eave)],
          [(0, 1, 2)], mat)
    m.add([(x1, y1, z_eave), (x1, ym, z_ridge), (x1, y0, z_eave)],
          [(0, 1, 2)], mat)


def gable_y(m, x0, x1, y0, y1, z_eave, z_ridge, mat):
    """Gabled roof with the ridge along Y at mid-X."""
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


def dark_panel(m, cx, cy, ux, uy, nx, ny, z, w, h, mat, depth=0.10):
    plan = [(cx + ux * s * w / 2 + nx * e * depth,
             cy + uy * s * w / 2 + ny * e * depth)
            for s, e in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
    m.add([(x, y, z) for x, y in plan] + [(x, y, z + h) for x, y in plan],
          [(0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)], mat)


def rose(m, x, z, r, mat, stone, lod):
    # A dark disc with a stone ring; at LOD0, eight spokes read as tracery.
    n = (16, 10, 6)[lod]
    cy = 0.0
    ring = [(x + 0.06, cy + r * math.cos(math.tau * i / n),
             z + r * math.sin(math.tau * i / n)) for i in range(n)]
    m.add(ring, [tuple(range(n))], mat)
    for i in range(n):
        a, b = ring[i], ring[(i + 1) % n]
        m.beam((a[0], a[1], a[2]), (b[0], b[1], b[2]), 0.32, stone)
    if lod == 0:
        for i in range(8):
            a = math.tau * i / 8
            m.beam((x + 0.06, cy, z), (x + 0.06, cy + r * 0.92 * math.cos(a),
                                       z + r * 0.92 * math.sin(a)), 0.22, stone)


def buttress(m, x, y, s, z0, z1, depth, mat, *, flyer=False, lod=0):
    """A pier against the outer wall at y = s*OUTER, projecting to s*PIER."""
    y0, y1 = (OUTER, PIER) if s > 0 else (-PIER, -OUTER)
    box(m, x - 0.8, y0, x + 0.8, y1, z0, z1, mat)
    if flyer and z1 > EAVE - 1:
        # Two open sloped members read as a flying buttress, not a solid slab.
        for dz, wall_z in ((0.4, EAVE - 1.5), (3.4, EAVE - 5.0)):
            m.beam((x, s * (PIER - 0.4), z1 - dz),
                   (x, s * (OUTER + 0.2), wall_z), .52, mat, depth=.48)
    if lod == 0:
        py = y0 + (0.1 if s > 0 else -0.1)
        box(m, x - .5, py - .5, x + .5, py + .5, z1, z1 + .7, mat)
        cone(m, x, py, z1 + .7, .45, 2.1, mat, 4, math.pi / 4)


def build(mesh, lod):
    stone = material("Bordeaux limestone", (.66, .62, .53), .92)
    dress = material("Cream dressings", (.76, .72, .63), .90)
    roof = material("Dark slate", (.19, .20, .23), .86)
    void = material("Glazing", (.055, .06, .065), .98, double_sided=True)
    lead = material("Lead roof", (.28, .30, .33), .75)
    m = mesh

    # A dark yard/floor slab fills the mapped ring below grade.  It is hidden
    # by the terrain in game (the model's footings reach -3 m); it keeps the
    # plan check honest across the buttress bays instead of a bright podium.
    yard = material("Cathedral yard", (.30, .28, .24), .97)
    n = len(RING)
    m.add([(x, y, BASE) for x, y in RING] + [(x, y, -0.10) for x, y in RING],
          [(i, (i + 1) % n, n + (i + 1) % n, n + i) for i in range(n)]
          + [tuple(reversed(range(n))), tuple(range(n, 2 * n))], yard)

    # Nave, aisles and chapel outer wall; the chapel wall is the ring's
    # ±14.5 m line, the piers reach the mapped ±26.5 m line.
    box(m, NAVE_X0, -OUTER, NAVE_X1, OUTER, BASE, EAVE, stone)
    gable_x(m, NAVE_X0, TRAN_X1, -OUTER - .35, OUTER + .35, EAVE - .2, RIDGE, roof)
    box(m, NAVE_X0 - .3, -OUTER - .3, NAVE_X1 + .3, OUTER + .3, 0.0, 1.0, dress)

    # Transept: a broad cross arm, its own gable along Y.
    box(m, TRAN_X0, -27.0, TRAN_X1, 27.0, BASE, EAVE, stone)
    gable_y(m, TRAN_X0 - .3, TRAN_X1 + .3, -27.0, 27.0, EAVE - .2, RIDGE + .6, roof)

    if lod < 2:
        # South transept gable: a rose and a portal, so the broad dark roof
        # end reads as a designed elevation.
        n = (16, 10, 6)[lod]
        cx, cz, r = (TRAN_X0 + TRAN_X1) / 2, 22.0, 3.6
        m.add([(cx + r * math.cos(math.tau * i / n), -27.08,
                cz + r * math.sin(math.tau * i / n)) for i in range(n)],
              [tuple(range(n))], void)
        for i in range(n):
            a = math.tau * i / n
            b = math.tau * (i + 1) / n
            m.beam((cx + r * math.cos(a), -27.04, cz + r * math.sin(a)),
                   (cx + r * math.cos(b), -27.04, cz + r * math.sin(b)),
                   .28, dress)
        dark_panel(m, cx, -27.02, 1, 0, 0, -1, 0.3, 4.0, 7.0, void)

    # Crossing fleche: a short octagonal lantern and spire over the ridge.
    cone(m, (TRAN_X0 + TRAN_X1) / 2, 0.0, RIDGE - 1.0, 2.3, 10.0, lead, 8,
         math.pi / 8)
    box(m, (TRAN_X0 + TRAN_X1) / 2 - .16, -.16,
        (TRAN_X0 + TRAN_X1) / 2 + .16, .16, RIDGE + 9.0, RIDGE + 12.0, dress)
    box(m, (TRAN_X0 + TRAN_X1) / 2 - 1.0, -.12,
        (TRAN_X0 + TRAN_X1) / 2 + 1.0, .12, RIDGE + 10.0, RIDGE + 10.25, dress)

    # Choir and the five-sided apse.
    box(m, CHOIR_X0, -20.0, CHOIR_X1, 20.0, BASE, EAVE, stone)
    gable_x(m, CHOIR_X0, CHOIR_X1, -20.35, 20.35, EAVE - .2, RIDGE, roof)
    apse = [(APSE_X - 14.0, -10.0), (APSE_X - 6.0, -16.0),
            (APSE_X, -8.0), (APSE_X, 8.0), (APSE_X - 6.0, 16.0),
            (APSE_X - 14.0, 10.0)]
    m.add([(x, y, BASE) for x, y in apse] + [(x, y, EAVE - 1.0) for x, y in apse],
          [(i, (i + 1) % 6, 6 + (i + 1) % 6, 6 + i) for i in range(6)],
          stone)
    m.add([(x, y, EAVE - 1.0) for x, y in apse]
          + [(APSE_X - 8.0, 0.0, APSE_TOP)],
          [(i, (i + 1) % 6, 6) for i in range(6)], lead)

    # West front: a screen wall between the two towers, with the rose and
    # three portals.  The wall is at the -X end of the nave.
    box(m, FRONT - 4.0, -14.0, FRONT, 14.0, BASE, 34.0, stone)
    box(m, FRONT - 4.3, -14.3, FRONT + .3, 14.3, 0.0, 1.2, dress)
    # gable over the west front
    gable_y(m, FRONT - 4.3, FRONT + .3, -14.3, 14.3, 33.8, 40.0, roof)

    # Twin west towers: 9 m square shafts, a stage and an octagonal spire.
    for s in (-1, 1):
        cx = -60.0
        cy = s * 9.5
        box(m, cx - 4.0, cy - 4.0, cx + 4.0, cy + 4.0, BASE, TOWER_TOP, stone)
        box(m, cx - 4.35, cy - 4.35, cx + 4.35, cy + 4.35,
            TOWER_TOP - .8, TOWER_TOP, dress)
        box(m, cx - 3.3, cy - 3.3, cx + 3.3, cy + 3.3,
            TOWER_TOP, BELFRY_TOP, stone)
        box(m, cx - 3.6, cy - 3.6, cx + 3.6, cy + 3.6,
            BELFRY_TOP - .7, BELFRY_TOP, dress)
        cone(m, cx, cy, BELFRY_TOP, 3.9, SPIRE_TOP - BELFRY_TOP, lead, 8,
             math.pi / 8)
        # finial cross to the cited 81 m apex
        box(m, cx - .10, cy - .10, cx + .10, cy + .10, SPIRE_TOP, APEX, dress)
        box(m, cx - .75, cy - .10, cx + .75, cy + .10, APEX - 1.6, APEX - 1.35,
            dress)
        # four corner pinnacles
        for dx, dy in ((-2.8, -2.8), (2.8, -2.8), (2.8, 2.8), (-2.8, 2.8)):
            box(m, cx + dx - .55, cy + dy - .55, cx + dx + .55, cy + dy + .55,
                BELFRY_TOP - .5, BELFRY_TOP + 2.8, dress)
            cone(m, cx + dx, cy + dy, BELFRY_TOP + 2.8, .55, 3.2, lead, 4,
                 math.pi / 4)
        # belfry louvres on the four faces
        if lod == 0:
            for face, (px, py, ux, uy, nx, ny) in enumerate((
                    (cx, cy - 3.32, 1, 0, 0, -1),
                    (cx, cy + 3.32, 1, 0, 0, 1),
                    (cx - 3.32, cy, 0, 1, -1, 0),
                    (cx + 3.32, cy, 0, 1, 1, 0))):
                dark_panel(m, px, py, ux, uy, nx, ny, TOWER_TOP + 2.0, 2.6, 5.2,
                           void)
        # a small clock/lancet on the west face of the shaft
        dark_panel(m, cx - 4.03, cy, 0, 1, -1, 0, 34.0, 1.4, 6.0, void)

    # West portal and rose.
    if lod < 2:
        for cy in (-8.0, 0.0, 8.0):
            dark_panel(m, FRONT - 4.06, cy, 0, 1, -1, 0, 0.4, 3.6, 6.8, void)
        rose(m, FRONT - 4.08, 27.0, 5.2, void, dress, lod)
        for cy in (-8.0, -4.0, 0.0, 4.0, 8.0):
            dark_panel(m, FRONT - 4.06, cy, 0, 1, -1, 0, 12.5, 1.5, 3.8, void)
    # A small gable over the central portal.
    if lod == 0:
        m.add([(FRONT - 4.3, -5.0, 9.0), (FRONT - 4.3, 5.0, 9.0),
               (FRONT - 4.3, 0.0, 13.0)], [(0, 1, 2)], dress)

    # Buttress piers and chapel bays along the nave and choir.  These fill
    # the mapped ring's wide line and make the side profile read.
    if lod < 2:
        pitch = 6.2
        x = NAVE_X0 + 3.0
        while x < CHOIR_X1 - 1.0:
            if TRAN_X0 - 1.0 < x < TRAN_X1 + 1.0:
                x += pitch
                continue
            for s in (-1, 1):
                buttress(m, x, s, 0, BASE, EAVE - 1.0, 6.0, stone,
                        flyer=(lod == 0), lod=lod)
                if lod == 0:
                    # a shallow chapel bay between the piers (the ring's
                    # ±14.5 m line is the chapel wall; ±10.5 m is the aisle)
                    box(m, x + 0.9, s * 10.5, x + pitch - 0.9, s * (OUTER - 0.1),
                        BASE, 8.5, stone)
            x += pitch
    # transept corner turrets / pinnacles
    if lod == 0:
        for x, y in ((TRAN_X0 - .6, -26.4), (TRAN_X0 - .6, 26.4),
                     (TRAN_X1 + .6, -26.4), (TRAN_X1 + .6, 26.4)):
            box(m, x - .6, y - .6, x + .6, y + .6, EAVE - .5, EAVE + 2.2, dress)
    # string courses
    if lod == 0:
        for z in (10.0, 18.0):
            box(m, NAVE_X0 - .15, -OUTER - .15, CHOIR_X1 + .15, OUTER + .15,
                z, z + .45, dress)
    # west-front sculpture band and tower string courses
    if lod == 0:
        for z in (12.0, 24.0, 36.0, 48.0):
            for s in (-1, 1):
                box(m, -60.0 - 3.4, s * 9.5 - 3.4,
                    -60.0 + 3.4, s * 9.5 + 3.4, z, z + .35, dress)
    # apse windows and ambulatory roof
    if lod < 2:
        for i in range(5):
            a = math.tau * i / 5 + math.pi / 5
            px, py = APSE_X - 8.0 + 9.0 * math.cos(a), 9.0 * math.sin(a)
            dark_panel(m, px, py, -math.sin(a), math.cos(a),
                       math.cos(a), math.sin(a), 5.0, 2.2, 9.0, void)
    # nave clerestory windows between the piers
    if lod == 0:
        x = NAVE_X0 + 6.0
        while x < NAVE_X1 - 2.0:
            for s in (-1, 1):
                dark_panel(m, x, s * (OUTER - .02), 1, 0, 0, s, 13.0, 1.6, 5.0,
                           void)
            x += 6.2


if __name__ == "__main__":
    export("bordeaux-cathedral", SIZE, build)
