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


def face(m, a, b, c, d, mat):
    m.add([a, b, c, d], [(0, 1, 2, 3)], mat)


def _clip_rect(poly, u0, u1, v0, v1):
    """Clip a 2D polygon against [u0, u1] x [v0, v1]."""
    for coord, edge, keep_ge in (
        (0, u0, True),
        (0, u1, False),
        (1, v0, True),
        (1, v1, False),
    ):
        if not poly:
            return []
        out = []
        n = len(poly)
        for i in range(n):
            a = poly[i]
            b = poly[(i + 1) % n]
            ia = (a[coord] >= edge) if keep_ge else (a[coord] <= edge)
            ib = (b[coord] >= edge) if keep_ge else (b[coord] <= edge)
            if ib:
                if not ia:
                    t = (edge - a[coord]) / (b[coord] - a[coord])
                    out.append((a[0] + t * (b[0] - a[0]), a[1] + t * (b[1] - a[1])))
                out.append(b)
            elif ia:
                t = (edge - a[coord]) / (b[coord] - a[coord])
                out.append((a[0] + t * (b[0] - a[0]), a[1] + t * (b[1] - a[1])))
        poly = out
    return [p for i, p in enumerate(poly)
            if math.hypot(p[0] - poly[i - 1][0], p[1] - poly[i - 1][1]) > 1e-4]


def roof_tiles(m, x0, x1, y0, y1, z_eave, z_ridge, mats, lod, *, axis="x"):
    """Steep gable roof with Burgundy glazed diamond-lozenge tiles.

    The reference roofs are diagonal bands of ochre and near-black glazed
    lozenges with green and brown accents, not a square checker.  When lod < 2,
    raised diamond tiles clipped cleanly to each slope partition the full roof
    plane as a single layer (no parallel backing plane behind the tiles to cause
    CSM shadow-acne blotches).
    """
    base = mats[4]
    if axis == "x":
        ym = (y0 + y1) / 2
        for side in (-1, 1):
            y_edge = y0 if side < 0 else y1
            y_ridge = ym
            length = math.hypot(y_ridge - y_edge, z_ridge - z_eave)
            if lod >= 2:
                face_order = [(0, 1, 2, 3)] if side < 0 else [(3, 2, 1, 0)]
                m.add([(x0, y_edge, z_eave), (x1, y_edge, z_eave),
                       (x1, y_ridge, z_ridge), (x0, y_ridge, z_ridge)],
                      face_order, base)
                continue
            a = 1.2 if lod == 0 else 2.6
            b = a
            ncols = int((x1 - x0) / (2 * a)) + 3
            nrows = int(length / b) + 3
            for j in range(-1, nrows):
                vc = (j + .5) * b
                for i in range(-1, ncols):
                    uc = x0 + (i + .5) * 2 * a + (j % 2) * a
                    pts = _clip_rect(
                        [(uc - a, vc), (uc, vc - b), (uc + a, vc), (uc, vc + b)],
                        x0, x1, 0.0, length)
                    if len(pts) < 3:
                        continue
                    k = (i + j) % 2
                    mat = tile_colour(k, uc / a, vc / b, mats)
                    idx = tuple(range(len(pts))) if side < 0 else tuple(reversed(range(len(pts))))
                    m.add([(u, y_edge + (y_ridge - y_edge) * v / length,
                            z_eave + (z_ridge - z_eave) * v / length)
                           for u, v in pts], [idx], mat)
        m.beam((x0, ym, z_ridge), (x1, ym, z_ridge), .35, mats[3],
               depth=.30)
    else:
        xm = (x0 + x1) / 2
        for side in (-1, 1):
            x_edge = x0 if side < 0 else x1
            x_ridge = xm
            length = math.hypot(x_ridge - x_edge, z_ridge - z_eave)
            if lod >= 2:
                face_order = [(3, 2, 1, 0)] if side < 0 else [(0, 1, 2, 3)]
                m.add([(x_edge, y0, z_eave), (x_edge, y1, z_eave),
                       (x_ridge, y1, z_ridge), (x_ridge, y0, z_ridge)],
                      face_order, base)
                continue
            a = 1.2 if lod == 0 else 2.6
            ncols = int((y1 - y0) / (2 * a)) + 3
            nrows = int(length / a) + 3
            for j in range(-1, nrows):
                vc = (j + .5) * a
                for i in range(-1, ncols):
                    uc = y0 + (i + .5) * 2 * a + (j % 2) * a
                    pts = _clip_rect(
                        [(uc - a, vc), (uc, vc - a), (uc + a, vc), (uc, vc + a)],
                        y0, y1, 0.0, length)
                    if len(pts) < 3:
                        continue
                    k = (i + j) % 2
                    mat = tile_colour(k, uc / a, vc / a, mats)
                    idx = tuple(reversed(range(len(pts)))) if side < 0 else tuple(range(len(pts)))
                    m.add([(x_edge + (x_ridge - x_edge) * v / length, u,
                            z_eave + (z_ridge - z_eave) * v / length)
                           for u, v in pts], [idx], mat)
        m.beam((xm, y0, z_ridge), (xm, y1, z_ridge), .35, mats[3],
               depth=.30)


def tile_colour(check, u, v, mats):
    """Diagonal ochre/black glazed bands of alternating lozenges."""
    band = int(math.floor(u + v)) % 8
    if band < 3:
        return mats[0] if check else mats[5]      # ochre / pale ochre
    if band == 3:
        return mats[2] if check else mats[6]      # olive / deep green
    if band == 4:
        return mats[1] if check else mats[3]      # brown / near-black
    return mats[3] if check else mats[7]          # near-black / dark grey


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
    tiles = [material("Glazed ochre tile", (.46, .285, .075), .78, double_sided=True),
             material("Glazed brown tile", (.20, .092, .048), .80, double_sided=True),
             material("Glazed olive-green tile", (.10, .17, .075), .78, double_sided=True),
             material("Glazed near-black tile", (.030, .031, .033), .82, double_sided=True),
             material("Glazed tile mortar bed", (.042, .040, .037), .86, double_sided=True),
             material("Glazed pale ochre lozenge", (.55, .36, .11), .76, double_sided=True),
             material("Glazed deep green lozenge", (.070, .125, .055), .80, double_sided=True),
             material("Glazed dark grey lozenge", (.055, .057, .060), .82, double_sided=True)]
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

    # Courtyard timber gallery over a stone arcade: a 1.8 m deep recessed
    # ground arcade (piers + voussoir arches) under a projecting timber gallery
    # with a lean-to roof, so the courtyard reads as a layered façade rather
    # than a flat inner wall.
    if lod < 2:
        depth = 1.8
        for y_wall, sign in ((COURT_Y1, -1), (COURT_Y0, 1)):
            y_out = y_wall + sign * depth
            y0, y1 = min(y_wall, y_out), max(y_wall, y_out)
            # gallery floor / arcade ceiling
            box(m, -25.4, y0, 25.4, y1, 4.25, 4.55, dress)
            face(m, (-25.4, y0, 4.24), (25.4, y0, 4.24),
                 (25.4, y1, 4.24), (-25.4, y1, 4.24), timber)
            # arcade piers and arches
            xs = list(range(-24, 25, 3))
            for x in xs:
                box(m, x - .30, y_out - .30, x + .30, y_out + .30, 0.0, 4.25,
                    dress)
            if lod == 0:
                for x0b, x1b in zip(xs, xs[1:]):
                    cxr = (x0b + x1b) / 2
                    r = (x1b - x0b) / 2 - .30
                    zs = 2.45
                    for k in range(6):
                        a0 = math.pi * k / 6
                        a1 = math.pi * (k + 1) / 6
                        m.beam((cxr + r * math.cos(a0), y_out, zs + r * math.sin(a0)),
                               (cxr + r * math.cos(a1), y_out, zs + r * math.sin(a1)),
                               .26, dress)
            # upper timber gallery: posts, rails, balustrade
            for x in xs:
                box(m, x - .16, y_out - .16, x + .16, y_out + .16, 4.55, 8.75,
                    timber)
            for z in (5.55, 6.55, 8.55):
                box(m, -25.4, y_out - .12, 25.4, y_out + .12, z, z + .20,
                    timber)
            if lod == 0:
                xs_slat = [(-25.4 + 0.45 * i) for i in range(int(50.8 / 0.45))]
                for x in xs_slat:
                    box(m, x - .045, y_out - .07, x + .045, y_out + .07,
                        4.55, 5.55, timber)
            # lean-to gallery roof
            face(m, (-25.4, y_wall, 9.22), (25.4, y_wall, 9.22),
                 (25.4, y_out, 8.62), (-25.4, y_out, 8.62), slate)
            face(m, (-25.4, y_out, 8.62), (25.4, y_out, 8.62),
                 (25.4, y_out, 8.42), (-25.4, y_out, 8.42), timber)
        for x_wall, sign in ((COURT_X1, -1), (COURT_X0, 1)):
            x_out = x_wall + sign * depth
            x0, x1 = min(x_wall, x_out), max(x_wall, x_out)
            box(m, x0, -12.4, x1, 12.4, 4.25, 4.55, dress)
            face(m, (x0, -12.4, 4.24), (x1, -12.4, 4.24),
                 (x1, 12.4, 4.24), (x0, 12.4, 4.24), timber)
            ys = list(range(-12, 13, 3))
            for y in ys:
                box(m, x_out - .30, y - .30, x_out + .30, y + .30, 0.0, 4.25,
                    dress)
            if lod == 0:
                for y0b, y1b in zip(ys, ys[1:]):
                    cyr = (y0b + y1b) / 2
                    r = (y1b - y0b) / 2 - .30
                    zs = 2.45
                    for k in range(6):
                        a0 = math.pi * k / 6
                        a1 = math.pi * (k + 1) / 6
                        m.beam((x_out, cyr + r * math.cos(a0), zs + r * math.sin(a0)),
                               (x_out, cyr + r * math.cos(a1), zs + r * math.sin(a1)),
                               .26, dress)
            for y in ys:
                box(m, x_out - .16, y - .16, x_out + .16, y + .16, 4.55, 8.75,
                    timber)
            for z in (5.55, 6.55, 8.55):
                box(m, x_out - .12, -12.4, x_out + .12, 12.4, z, z + .20,
                    timber)
            if lod == 0:
                for y in [(-12.4 + 0.45 * i) for i in range(int(24.8 / 0.45))]:
                    box(m, x_out - .07, y - .045, x_out + .07, y + .045,
                        4.55, 5.55, timber)
            face(m, (x_wall, -12.4, 9.22), (x_wall, 12.4, 9.22),
                 (x_out, 12.4, 8.62), (x_out, -12.4, 8.62), slate)
            face(m, (x_out, -12.4, 8.62), (x_out, 12.4, 8.62),
                 (x_out, 12.4, 8.42), (x_out, -12.4, 8.42), timber)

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
