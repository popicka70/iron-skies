"""Hospices de Beaune (Hotel-Dieu), the standing 15th-century hospital of 1944.

relation/1681385 in the pinned France extract (building=yes, historic=building,
tourism=museum, wikidata Q1284848).  Founded in 1443 by Nicolas Rolin and
Guigone de Salins; the flamboyant Gothic courtyard, the great Salle des Pauvres
(about 50 x 14 x 16 m) and the polychrome glazed-tile roofs are the 1944 state;
the 1875 furniture and the 20th-century museum additions are interior changes.
The chapel spire and the courtyard ranges are the exterior.

Frame: model_placement's oriented-envelope frame (origin = envelope centre,
+X bearing 147.78 deg towards the south-south-east; +Y bearing 57.78 deg
towards the east entrance front).  The mapped relation is 98.17 x 56.73 m; the
authored model is the four courtyard ranges, their steep polychrome roofs,
dormers and the flèche, on a below-grade courtyard slab.  Ground: the 30 m
tile set samples 217.2-223.3 m over the ring (6.1 m), so the model opts into
ground_fit = max_skirt.  Colours are an interpretation of the cream limestone,
ochre half-timber, glazed brown/ochre/green tiles and dark slate; no
third-party art is embedded.
"""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from concave_cap import prism_ring
from landmark_mesh import export, material

SIZE = (98.171, 56.733)
BASE = -8.0

OFF_E, OFF_N = -4.199, 0.834
_A = math.radians(90 - 147.7831)
OX = OFF_E * math.cos(_A) + OFF_N * math.sin(_A)
OY = -OFF_E * math.sin(_A) + OFF_N * math.cos(_A)

# relation/1681385 in the landmark frame (0.1 m); shifted below.
RING_L = [
    (-40.6, -26.1), (-30.0, -27.6), (-30.1, -28.3), (-27.0, -28.2),
    (-25.6, -28.2), (-14.0, -27.9), (-12.1, -27.8), (-9.8, -27.8),
    (-0.6, -27.5), (4.4, -27.4), (4.5, -31.5), (9.7, -31.5),
    (10.1, -28.4), (38.6, -26.2), (43.8, -25.9), (43.7, -20.5),
    (45.4, -20.4), (45.8, -19.8), (45.8, -15.2), (45.0, -14.3),
    (44.7, -0.9), (44.6, 0.9), (46.1, 1.3), (46.1, 1.9),
    (46.0, 6.6), (44.9, 7.5), (40.8, 7.3), (40.6, 9.8),
    (45.9, 10.3), (46.0, 15.4), (46.0, 24.4), (40.0, 25.3),
    (27.4, 25.0), (-7.0, 23.9), (-9.7, 23.8), (-10.9, 23.8),
    (-26.2, 23.3), (-40.8, 24.6), (-48.8, 25.3), (-50.0, 14.2),
    (-52.0, -3.7), (-41.8, -5.0), (-41.5, -13.3), (-41.5, -19.1),
    (-39.6, -19.1),
]
RING = [(x - OX, y - OY) for x, y in RING_L]

OUT_X0, OUT_X1 = -46.0, 46.0
OUT_Y0, OUT_Y1 = -26.0, 26.0
COURT_X0, COURT_X1 = -26.0, 26.0
COURT_Y0, COURT_Y1 = -13.0, 13.0
EAVE = 10.0
RIDGE = 24.0


def box(m, x0, y0, x1, y1, z0, z1, mat):
    m.add([(x0, y0, z0), (x1, y0, z0), (x1, y1, z0), (x0, y1, z0),
           (x0, y0, z1), (x1, y0, z1), (x1, y1, z1), (x0, y1, z1)],
          [(0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7),
           (4, 5, 6, 7)], mat)


def roof_tiles(m, x0, x1, y0, y1, z_eave, z_ridge, mats, lod, *, axis="x"):
    """Steep gable roof with a glazed-tile checker on both slopes."""
    if axis == "x":
        ym = (y0 + y1) / 2
        # two slopes, each a grid of 12 x 4 quads
        for side in (-1, 1):
            y_edge = y0 if side < 0 else y1
            nx, nz = (28, 7) if lod < 2 else (6, 2)
            for i in range(nx):
                xa = x0 + (x1 - x0) * i / nx
                xb = x0 + (x1 - x0) * (i + 1) / nx
                for k in range(nz):
                    ta, tb = k / nz, (k + 1) / nz
                    ya = y_edge + (ym - y_edge) * ta
                    yb = y_edge + (ym - y_edge) * tb
                    za = z_eave + (z_ridge - z_eave) * ta
                    zb = z_eave + (z_ridge - z_eave) * tb
                    mat = mats[(i + k * 2) % len(mats)]
                    m.add([(xa, ya, za), (xb, ya, za), (xb, yb, zb),
                           (xa, yb, zb)], [(0, 1, 2, 3)], mat)
        # ridge cap
        m.beam((x0, ym, z_ridge), (x1, ym, z_ridge), .35, mats[3],
               depth=.30)
    else:
        xm = (x0 + x1) / 2
        for side in (-1, 1):
            x_edge = x0 if side < 0 else x1
            ny, nz = (16, 7) if lod < 2 else (4, 2)
            for i in range(ny):
                ya = y0 + (y1 - y0) * i / ny
                yb = y0 + (y1 - y0) * (i + 1) / ny
                for k in range(nz):
                    ta, tb = k / nz, (k + 1) / nz
                    xa = x_edge + (xm - x_edge) * ta
                    xb = x_edge + (xm - x_edge) * tb
                    za = z_eave + (z_ridge - z_eave) * ta
                    zb = z_eave + (z_ridge - z_eave) * tb
                    mat = mats[(i + k * 2) % len(mats)]
                    m.add([(xa, ya, za), (xa, yb, za), (xb, yb, zb),
                           (xb, ya, zb)], [(0, 1, 2, 3)], mat)
        m.beam((xm, y0, z_ridge), (xm, y1, z_ridge), .35, mats[3],
               depth=.30)


def gable_end(m, x0, x1, y, z_eave, z_ridge, mat):
    xm = (x0 + x1) / 2
    m.add([(x0, y, z_eave), (x1, y, z_eave), (xm, y, z_ridge)],
          [(0, 1, 2)], mat)


def dormer(m, x, y, outward, z, ochre, timber, roof, lod):
    """A timber-framed gabled dormer on a courtyard roof face."""
    w, d, h = 4.4, 2.6, 4.4
    yb = y + outward * d
    y0, y1 = min(y, yb), max(y, yb)
    box(m, x - w / 2, y0, x + w / 2, y1, z, z + h, ochre)
    # timber frame on the courtyard-facing plane
    for u in (-w / 2 + .35, 0.0, w / 2 - .35):
        box(m, x + u - .13, y - .04, x + u + .13, y + .04, z, z + h,
            timber)
    for v in (2.0, 3.6):
        box(m, x - w / 2, y - .04, x + w / 2, y + .04, z + v,
            z + v + .18, timber)
    # gable roof over the dormer
    ym = (y0 + y1) / 2
    m.add([(x - w / 2 - .3, y0, z + h), (x + w / 2 + .3, y0, z + h),
           (x, y0, z + h + 2.6), (x - w / 2 - .3, y1, z + h),
           (x + w / 2 + .3, y1, z + h), (x, y1, z + h + 2.6)],
          [(0, 2, 1), (3, 4, 5), (0, 3, 5, 2), (2, 5, 4, 1)], roof)


def build(mesh, lod):
    stone = material("Hospices cream limestone", (.54, .50, .42), .92, double_sided=True)
    dress = material("Hospices carved stone", (.64, .60, .51), .90, double_sided=True)
    ochre = material("Ochre half-timber plaster", (.58, .46, .25), .94, double_sided=True)
    timber = material("Dark oak framing", (.20, .13, .075), .92)
    slate = material("Dark slate", (.17, .18, .20), .87, double_sided=True)
    tiles = [material("Glazed ochre tile", (.52, .33, .12), .80, double_sided=True),
             material("Glazed brown tile", (.26, .13, .065), .82, double_sided=True),
             material("Glazed green tile", (.15, .25, .14), .80, double_sided=True),
             material("Glazed dark tile", (.075, .075, .07), .84, double_sided=True)]
    pav = material("Courtyard paving", (.40, .37, .31), .97)
    m = mesh

    prism_ring(m, RING, BASE, -0.10, pav)

    # Four courtyard ranges.
    for x0, x1, y0, y1, axis in (
            (OUT_X0, OUT_X1, COURT_Y1, OUT_Y1, "x"),      # north
            (OUT_X0, OUT_X1, OUT_Y0, COURT_Y0, "x"),      # south
            (OUT_X0, COURT_X0, COURT_Y0, COURT_Y1, "y"),  # west
            (COURT_X1, OUT_X1, COURT_Y0, COURT_Y1, "y")):  # east
        box(m, x0, y0, x1, y1, BASE, EAVE, stone)
        box(m, x0 - .25, y0 - .25, x1 + .25, y1 + .25, EAVE - .9, EAVE,
            dress)
        # polychrome roof over the range
        if axis == "x":
            roof_tiles(m, x0, x1, y0, y1, EAVE, RIDGE, tiles, lod, axis="x")
            for x in (x0, x1):
                gable_end(m, x - .2, x + .2, (y0 + y1) / 2, EAVE, RIDGE, stone)
        else:
            roof_tiles(m, x0, x1, y0, y1, EAVE, RIDGE, tiles, lod, axis="y")
            for y in (y0, y1):
                xm = (x0 + x1) / 2
                m.add([(x0, y, EAVE), (x1, y, EAVE), (xm, y, RIDGE)],
                      [(0, 1, 2)], stone)

    # Courtyard arcade: stone piers and a lean-to gallery on the inner faces.
    if lod == 0:
        for x in range(-28, 31, 5):
            for y in (COURT_Y0 + .6, COURT_Y1 - .6):
                box(m, x - .35, y - .35, x + .35, y + .35, 0.0, 4.4, dress)
            box(m, x - 2.5, -12.0, x + 2.5, -11.0, 5.0, 5.8, stone)
        for y in range(-8, 9, 5):
            for x in (COURT_X0 + .6, COURT_X1 - .6):
                box(m, x - .35, y - .35, x + .35, y + .35, 0.0, 4.4, dress)

    # Courtyard dormers on the long ranges (reference photograph).
    if lod < 2:
        xs = (-24, -12, 0, 12, 24) if lod == 0 else (-16, 0, 16)
        for x in xs:
            dormer(m, x, COURT_Y1 - .1, 1, EAVE - .6, ochre, timber, slate, lod)
            dormer(m, x, COURT_Y0 + .1, -1, EAVE - .6, ochre, timber, slate, lod)

    # The flèche and chapel tower on the east range, behind the entrance.
    tx, ty = 38.0, 0.0
    box(m, tx - 3.6, ty - 3.6, tx + 3.6, ty + 3.6, BASE, 30.0, stone)
    box(m, tx - 3.95, ty - 3.95, tx + 3.95, ty + 3.95, 29.0, 30.0, dress)
    if lod == 0:
        for dx, dy in ((-1, -1), (1, -1), (1, 1), (-1, 1)):
            px, py = tx + dx * 3.1, ty + dy * 3.1
            box(m, px - .5, py - .5, px + .5, py + .5, 30.0, 34.0, dress)
            m.add([(px - .7, py - .7, 34.0), (px + .7, py - .7, 34.0),
                   (px + .7, py + .7, 34.0), (px - .7, py + .7, 34.0),
                   (px, py, 38.0)],
                  [(0, 1, 4), (1, 2, 4), (2, 3, 4), (3, 0, 4)], tiles[1])
    # octagonal tiled spire to 44 m
    n = 8
    lo = [(tx + 3.4 * math.cos(math.tau * i / n + math.pi / 8),
           ty + 3.4 * math.sin(math.tau * i / n + math.pi / 8), 30.0)
          for i in range(n)]
    mid = [(tx + 2.5 * math.cos(math.tau * i / n + math.pi / 8),
            ty + 2.5 * math.sin(math.tau * i / n + math.pi / 8), 38.0)
           for i in range(n)]
    top = (tx, ty, 46.0)
    m.prism(lo, mid, tiles[1])
    m.add(mid + [top], [(i, (i + 1) % n, n) for i in range(n)], tiles[3])
    box(m, tx - .12, ty - .12, tx + .12, ty + .12, 46.0, 48.0, dress)
    box(m, tx - .8, ty - .1, tx + .8, ty + .1, 46.8, 47.0, dress)

    # Entrance porch on the east front (+Y), with a pointed arch and steps.
    box(m, 34.0, OUT_Y1, 42.0, OUT_Y1 + 2.6, BASE, 12.0, dress)
    m.add([(35.0, OUT_Y1 + 2.7, 0.2), (41.0, OUT_Y1 + 2.7, 0.2),
           (41.0, OUT_Y1 + 2.7, 8.0), (38.0, OUT_Y1 + 2.7, 11.4),
           (35.0, OUT_Y1 + 2.7, 8.0)], [(0, 1, 2, 3, 4)], timber)
    box(m, 33.0, OUT_Y1 + 2.6, 43.0, OUT_Y1 + 4.4, BASE, 1.2, dress)

    if lod < 2:
        for x in range(-42, 43, 7):
            for y, ny in ((OUT_Y0 - .02, -1), (OUT_Y1 + .02, 1)):
                m.add([(x - .7, y, 4.6), (x + .7, y, 4.6), (x + .7, y, 7.4),
                       (x, y, 8.4), (x - .7, y, 7.4)],
                      [(0, 1, 2, 3, 4)], timber)
        for y in (-18, -6, 6, 18):
            for x, nx in ((OUT_X0 - .02, -1), (OUT_X1 + .02, 1)):
                m.add([(x, y - .7, 4.6), (x, y + .7, 4.6), (x, y + .7, 7.4),
                       (x, y, 8.4), (x, y - .7, 7.4)],
                      [(0, 1, 2, 3, 4)], timber)

    # Chimneys and finials along the ridges.
    if lod < 2:
        chimneys = ((-38, 19), (-16, 19), (8, 19), (30, 19),
                    (-38, -19), (-16, -19), (8, -19), (30, -19)) if lod == 0 else (
                    (-30, 19), (10, 19), (-30, -19), (10, -19))
        for x, y in chimneys:
            box(m, x - .8, y - .8, x + .8, y + .8, RIDGE - 1.0,
                RIDGE + 3.2, stone)
            box(m, x - 1.1, y - 1.1, x + 1.1, y + 1.1, RIDGE + 3.2,
                RIDGE + 3.6, dress)


if __name__ == "__main__":
    export("hospices-beaune", SIZE, build, grade=(0.0, 0.0))
