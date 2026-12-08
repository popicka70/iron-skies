"""St. Peter (Alter Peter), Munich — mid-June 1944 state (spec 0010 R10 follow-up).

Munich's oldest parish church on the Petersbergl between Marienplatz and the
Viktualienmarkt: a three-nave Gothic basilica (1294 consecration) baroqueised
1630-56, with a white-plastered nave and tower, a blank-brick three-conch
choir, a steep red-tile Gothic roof and the 91 m "Alter Peter" tower. The tower
keeps the two early-Gothic west stumps, a gallery at 57 m, a square belfry, an
octagonal lantern and a dark bulbous Welsche Haube with a double cross. The
nave is a pillared basilica with side chapels between the buttresses.

Mid-June 1944 state: standing intact after the 1943/early-1944 Munich raids
(the tower crown was hit on 15 April 1944 but survived); the 17 Dec 1944 and
25 Feb 1945 destruction is later. Plain architectural exterior, zero insignia.

OSM anchor: way/228534603 in bayern-261201.osm.pbf (2,319.5 m2, 32.956 x
83.040 m envelope; local +X north, +Y west, so the tower is at +Y and the
three-conch choir at -Y). Height source: europe-30m-tiles-1944, 520.4-528.25 m
MSL over the ring (7.85 m span); a Grade marker at the west portal seats the
church and deep -10 m footings bury the skirt. The hidden plan-fill slab at
BASE is below grade and never renders (Carcassonne precedent).

Reference photographs consulted (shape/state only, none embedded): CC BY 2.5
`Alter-peter vom-rathaus.jpg` (Softeis) and CC BY 4.0
`München, St. Peter, Blick zur Kreuzkirche.jpg` (Dguendel). Model and precinct
are protected project assets (ADR-0015).
"""

from __future__ import annotations

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from landmark_mesh import export, material
from masonry import section

SIZE = (32.956, 83.040)
BASE = -10.0

# OSM ring in model-local metres (from the resolved placement).
RING = [
    (-12.99, 38.65), (-13.00, 36.28), (-13.02, 31.39), (-14.99, 31.39),
    (-15.00, 27.17), (-15.22, -19.44), (-13.25, -19.44), (-16.48, -21.99),
    (-16.48, -27.85), (-13.27, -30.60), (-11.02, -35.77), (-5.17, -41.52),
    (6.17, -41.34), (10.00, -37.04), (11.31, -35.56), (13.16, -30.68),
    (16.48, -27.93), (16.48, -22.09), (13.18, -19.61), (14.92, -19.61),
    (15.13, 26.24), (15.15, 31.22), (13.29, 31.22), (13.32, 38.49),
    (7.06, 38.53), (7.29, 39.01), (6.72, 40.64), (5.17, 41.39),
    (3.53, 40.82), (3.13, 40.00), (0.29, 40.03), (-2.70, 40.04),
    (-3.04, 40.87), (-4.64, 41.52), (-6.23, 40.86), (-6.88, 39.25),
    (-6.62, 38.61),
]


def _box(m, x0, x1, y0, y1, z0, z1, mat):
    m.block(0.5 * (x0 + x1), 0.5 * (y0 + y1), z0, x1 - x0, y1 - y0, z1 - z0, mat)


def _ring_prism(m, ring, z0, z1, mat):
    lo = [(x, y, z0) for x, y in ring]
    hi = [(x, y, z1) for x, y in ring]
    m.prism(lo, hi, mat)


def _gable_roof_y(m, x0, x1, y0, y1, z_eave, z_ridge, mat_roof, mat_gable):
    """Gable roof with the ridge along Y (nave axis)."""
    xm = 0.5 * (x0 + x1)
    verts = [
        (x0, y0, z_eave), (x1, y0, z_eave), (xm, y0, z_ridge),
        (x0, y1, z_eave), (x1, y1, z_eave), (xm, y1, z_ridge),
    ]
    st = len(m.verts)
    m.verts.extend(verts)
    m.add_faces(st, [(0, 1, 2), (3, 5, 4)], mat_gable)
    m.add_faces(st, [(0, 2, 5, 3), (2, 1, 4, 5), (1, 0, 3, 4)], mat_roof)


def _half_dome(m, cx, cy, z0, r, mat, *, segs=12, hscale=0.55):
    """Half-dome/rounded conch roof opening toward -Y (east)."""
    rings = [(z0, r), (z0 + r * hscale * 0.55, r * 0.86), (z0 + r * hscale, 0.0)]
    verts = []
    for zz, rr in rings:
        for i in range(segs + 1):
            a = math.pi * i / segs  # 0..pi, half circle over +X/-X, opening -Y
            verts.append((cx + rr * math.cos(a), cy + rr * math.sin(a) * 0.55
                          if rr else cy, zz))
    faces = []
    for k in range(len(rings) - 1):
        for i in range(segs):
            faces.append((k * (segs + 1) + i, k * (segs + 1) + i + 1,
                          (k + 1) * (segs + 1) + i + 1, (k + 1) * (segs + 1) + i))
    st = len(m.verts)
    m.verts.extend(verts)
    m.add_faces(st, faces, mat)


def _round_window(m, cx, cy, z, r, nx, ny, mat_void, mat_trim, lod):
    tx, ty = -ny, nx
    n = (12, 8, 6)[lod]
    pts = [(cx + nx * 0.10 + tx * r * math.cos(math.tau * i / n),
            cy + ny * 0.10 + ty * r * math.cos(math.tau * i / n),
            z + r * math.sin(math.tau * i / n)) for i in range(n)]
    m.add(pts, [tuple(range(n))], mat_void)
    if lod == 0:
        # thin raised stone surround, drawn as a ring of four short beams
        for i in range(n):
            a0 = math.tau * i / n
            a1 = math.tau * (i + 1) / n
            p = (cx + nx * 0.16 + tx * (r + 0.22) * math.cos(a0),
                 cy + ny * 0.16 + ty * (r + 0.22) * math.cos(a0),
                 z + (r + 0.22) * math.sin(a0))
            q = (cx + nx * 0.16 + tx * (r + 0.22) * math.cos(a1),
                 cy + ny * 0.16 + ty * (r + 0.22) * math.cos(a1),
                 z + (r + 0.22) * math.sin(a1))
            m.beam(p, q, 0.10, mat_trim, sides=4)


def _pointed_window(m, cx, cy, z0, w, h, nx, ny, mat_void, mat_trim, lod):
    tx, ty = -ny, nx
    hw = w * 0.5
    spring = z0 + h * 0.72
    off = 0.08
    pts = [
        (cx - tx * hw + nx * off, cy - ty * hw + ny * off, z0),
        (cx + tx * hw + nx * off, cy + ty * hw + ny * off, z0),
        (cx + tx * hw + nx * off, cy + ty * hw + ny * off, spring),
        (cx + nx * off, cy + ny * off, z0 + h),
        (cx - tx * hw + nx * off, cy - ty * hw + ny * off, spring),
    ]
    m.add(pts, [(0, 1, 2, 3, 4)], mat_void)
    if lod == 0:
        m.beam((cx + nx * 0.12, cy + ny * 0.12, z0),
               (cx + nx * 0.12, cy + ny * 0.12, z0 + h), 0.16, mat_trim, sides=4)


def _clock_face(m, cx, cy, cz, r, nx, ny, mat_dial, mat_dark, lod):
    tx, ty = -ny, nx
    n = (16, 10, 6)[lod]
    off = 0.10
    pts = [(cx + nx * off + tx * r * math.cos(math.tau * i / n),
            cy + ny * off + ty * r * math.cos(math.tau * i / n),
            cz + r * math.sin(math.tau * i / n)) for i in range(n)]
    m.add(pts, [tuple(range(n))], mat_dial)
    if lod < 2:
        r2 = r * 0.64
        pts2 = [(cx + nx * 0.16 + tx * r2 * math.cos(math.tau * i / n),
                 cy + ny * 0.16 + ty * r2 * math.cos(math.tau * i / n),
                 cz + r2 * math.sin(math.tau * i / n)) for i in range(n)]
        m.add(pts2, [tuple(range(n))], mat_dark)


def _onion_dome(m, cx, cy, z0, z_top, r_base, r_max, mat, mat_rib, lod):
    segs = (32, 20, 12)[lod]
    rings = (14, 9, 6)[lod]
    h = z_top - z0
    profile = []
    for k in range(rings + 1):
        t = k / rings
        zz = z0 + h * t
        if t < 0.32:
            u = t / 0.32
            rr = r_base + (r_max - r_base) * math.sin(u * math.pi * 0.5)
        elif t < 0.93:
            u = (t - 0.32) / 0.61
            rr = r_max * (math.cos(u * math.pi * 0.49) ** 0.62)
        else:
            u = (t - 0.93) / 0.07
            r93 = r_max * (math.cos(0.49 * math.pi) ** 0.62)
            rr = max(0.26, r93 * (1.0 - u) + 0.26 * u)
        profile.append((zz, rr))
    verts = []
    for zz, rr in profile:
        for i in range(segs):
            a = math.tau * i / segs
            verts.append((cx + rr * math.cos(a), cy + rr * math.sin(a), zz))
    faces = []
    for k in range(len(profile) - 1):
        for i in range(segs):
            j = (i + 1) % segs
            faces.append((k * segs + i, k * segs + j,
                          (k + 1) * segs + j, (k + 1) * segs + i))
    top = (len(profile) - 1) * segs
    faces.append(tuple(range(top, top + segs)))
    st = len(m.verts)
    m.verts.extend(verts)
    m.add_faces(st, faces, mat, smooth=True)
    if lod == 0:
        for j in range(12):
            a = math.tau * j / 12
            ca, sa = math.cos(a), math.sin(a)
            pts = [(cx + (rr + 0.05) * ca, cy + (rr + 0.05) * sa, zz)
                   for zz, rr in profile[:-1]]
            for p, q in zip(pts, pts[1:]):
                m.beam(p, q, 0.12, mat_rib, depth=0.09, sides=4)


def _double_cross(m, cx, cy, z0, z_top, mat, mat_orb, lod):
    """Vertical mast with two horizontal bars: Alter Peter's patriarchal cross."""
    h = z_top - z0
    m.block(cx, cy, z0, 0.24, 0.24, h, mat)
    # gilded orb at the base of the cross
    section(m, cx, cy, [(z0 + 0.3, 0.0), (z0 + 0.3, 0.55), (z0 + 1.1, 0.55),
                        (z0 + 1.35, 0.0)], mat_orb, 10)
    # lower bar (long) and upper bar (short)
    m.block(cx, cy, z0 + h * 0.50, 2.10, 0.16, 0.16, mat)
    m.block(cx, cy, z0 + h * 0.70, 1.35, 0.16, 0.16, mat)
    m.block(cx, cy, z0 + h - 0.18, 0.32, 0.32, 0.18, mat, top=(0.0, 0.0))


def build(m, lod):
    plaster = material("AlterPeterPlaster", (0.80, 0.77, 0.68), 0.90)
    plaster_d = material("AlterPeterPlasterShade", (0.66, 0.63, 0.55), 0.93)
    brick = material("AlterPeterBrick", (0.52, 0.29, 0.21), 0.92)
    brick_d = material("AlterPeterBrickDark", (0.42, 0.23, 0.17), 0.94)
    trim = material("AlterPeterStoneTrim", (0.70, 0.67, 0.58), 0.88)
    roof = material("AlterPeterTileRoof", (0.44, 0.19, 0.115), 0.93)
    roof_d = material("AlterPeterDarkRoof", (0.12, 0.14, 0.13), 0.93)
    copper = material("AlterPeterCopper", (0.13, 0.20, 0.17), 0.80, 0.15)
    copper_rib = material("AlterPeterCopperRib", (0.09, 0.14, 0.12), 0.78, 0.20)
    void = material("AlterPeterWindowVoid", (0.028, 0.030, 0.034), 0.97)
    dial = material("AlterPeterClockDial", (0.86, 0.84, 0.76), 0.80)
    dial_dark = material("AlterPeterClockDark", (0.08, 0.08, 0.08), 0.85)
    gold = material("AlterPeterGilt", (0.56, 0.43, 0.18), 0.55, 0.45)

    # Hidden below-grade plan fill: matches the OSM ring for the plan check only.
    _ring_prism(m, RING, BASE, BASE + 1.0, brick_d)

    # ---- 1. Nave (x -15..+15, y -20..+27), side chapels and buttresses ----
    nx0, nx1 = -15.0, 15.0
    ny0, ny1 = -20.0, 27.0
    _box(m, nx0 - 0.8, nx1 + 0.8, ny0 - 0.6, ny1 + 0.6, BASE, 2.2, plaster_d)
    _box(m, nx0, nx1, ny0, ny1, 2.2, 18.0, plaster)
    # side chapels project between the buttresses
    for sy0, sy1 in ((-17.0, -9.5), (-7.0, 0.5), (2.0, 9.5), (11.0, 18.5), (20.0, 25.5)):
        _box(m, nx1 - 1.4, nx1 + 1.3, sy0, sy1, 2.2, 12.8, plaster)
        _box(m, nx0 - 1.3, nx0 + 1.4, sy0, sy1, 2.2, 12.8, plaster)
    # buttresses and a stone plinth band
    for yy in (-18.5, -11.0, -3.0, 5.0, 13.0, 21.0, 26.0):
        for sgn in (-1, 1):
            x = sgn * 16.1
            _box(m, x - 0.75, x + 0.75, yy - 0.75, yy + 0.75, 2.2, 17.6, trim)
    _box(m, nx0 - 0.25, nx1 + 0.25, ny0 - 0.25, ny1 + 0.25, 2.2, 2.8, trim)
    # clerestory round windows and lower side windows
    if lod < 2:
        for yy in (-14.5, -6.5, 1.5, 9.5, 17.5, 24.0):
            for nx, sgn in ((-1.0, -1), (1.0, 1)):
                _round_window(m, sgn * 16.35, yy, 10.8, 1.25, nx, 0.0,
                              void, trim, lod)
                _pointed_window(m, sgn * 15.0, yy, 3.2, 1.6, 5.6, nx, 0.0,
                                void, trim, lod)
    # steep red-tile Gothic nave roof (ridge along Y)
    _gable_roof_y(m, nx0 - 0.35, nx1 + 0.35, ny0 - 0.35, ny1 + 0.35,
                  18.0, 27.6, roof, plaster)

    # ---- 2. Three-conch brick choir at the east (-Y) end ----
    cx0, cx1 = -15.0, 15.0
    cy0, cy1 = -30.0, -20.0
    _box(m, cx0 - 0.9, cx1 + 0.9, cy0 - 0.7, cy1 + 0.5, BASE, 2.2, brick_d)
    _box(m, cx0, cx1, cy0, cy1, 2.2, 16.2, brick)
    _box(m, cx0 - 0.25, cx1 + 0.25, cy0 - 0.25, cy1 + 0.25, 2.2, 2.8, trim)
    # central polygonal apse
    section(m, 0.0, -30.0, [(2.2, 7.9), (16.2, 7.9)], brick, 8, math.pi / 8.0)
    # two side conches
    for sx in (-10.5, 10.5):
        section(m, sx, -30.5, [(2.2, 4.4), (14.6, 4.4)], brick, 10)
    # three half-dome roofs over the conches
    _half_dome(m, 0.0, -31.0, 16.2, 7.7, roof_d, segs=16, hscale=0.70)
    for sx in (-10.5, 10.5):
        _half_dome(m, sx, -31.0, 14.6, 4.2, roof_d, segs=12, hscale=0.70)
    if lod < 2:
        for sx in (-10.5, 0.0, 10.5):
            _pointed_window(m, sx, -37.4, 6.0, 1.7, 6.2, 0.0, -1.0,
                            void, trim, lod)

    # ---- 3. West front block and the two early-Gothic tower stumps ----
    _box(m, -13.0, 13.0, 26.5, 31.5, BASE, 2.2, plaster_d)
    _box(m, -13.0, 13.0, 26.5, 31.5, 2.2, 20.5, plaster)
    _gable_roof_y(m, -13.2, 13.2, 26.5, 31.6, 20.5, 26.0, roof, plaster)
    for sx in (-9.8, 9.8):
        _box(m, sx - 2.3, sx + 2.3, 26.8, 31.2, 2.2, 29.0, plaster)
        _box(m, sx - 2.55, sx + 2.55, 26.55, 31.45, 28.3, 29.1, trim)
    # west portal, framed by small polygonal corner turrets
    _box(m, -1.8, 1.8, 31.4, 32.0, 2.2, 8.0, void)
    _box(m, -2.15, 2.15, 31.35, 32.05, 7.8, 8.7, trim)
    for sx in (-5.2, 5.2):
        section(m, sx, 31.8, [(2.2, 1.25), (17.0, 1.25)], trim, 8, math.pi / 8.0)
        section(m, sx, 31.8, [(17.0, 1.15), (18.6, 0.55)], copper, 8,
                math.pi / 8.0)

    # ---- 4. Alter Peter tower (91 m total apex) ----
    tx, ty = 0.0, 35.4
    # battered white-plaster shaft to the 57 m gallery
    _box(m, tx - 7.0, tx + 7.0, ty - 7.0, ty + 7.0, BASE, 1.5, plaster_d)
    _box(m, tx - 6.3, tx + 6.3, ty - 6.3, ty + 6.3, 1.5, 57.0, plaster)
    # corner pilasters and string courses
    for sx in (-1, 1):
        for sy in (-1, 1):
            _box(m, tx + sx * 6.3 - 0.55, tx + sx * 6.3 + 0.55,
                 ty + sy * 6.3 - 0.55, ty + sy * 6.3 + 0.55, 1.5, 56.4, trim)
    for zz in (14.0, 28.0, 42.0, 55.6):
        _box(m, tx - 6.55, tx + 6.55, ty - 6.55, ty + 6.55, zz, zz + 0.7, trim)
    # gallery at 57 m with balustrade posts
    _box(m, tx - 7.1, tx + 7.1, ty - 7.1, ty + 7.1, 57.0, 57.7, trim)
    if lod < 2:
        for i in range(12):
            a = math.tau * i / 12
            bx, by = tx + 6.9 * math.cos(a), ty + 6.9 * math.sin(a)
            m.block(bx, by, 57.7, 0.30, 0.30, 0.95, trim)
        _box(m, tx - 7.2, tx + 7.2, ty - 7.2, ty + 7.2, 58.65, 59.05, trim)
        # sound openings on the shaft just below the gallery
        for nx, ny in ((-1, 0), (1, 0), (0, -1), (0, 1)):
            _pointed_window(m, tx + nx * 6.3, ty + ny * 6.3, 49.0, 2.0, 6.6,
                            nx, ny, void, trim, lod)
    # square belfry stage, slightly set back
    _box(m, tx - 5.6, tx + 5.6, ty - 5.6, ty + 5.6, 57.7, 72.6, plaster)
    _box(m, tx - 5.85, tx + 5.85, ty - 5.85, ty + 5.85, 72.0, 72.8, trim)
    if lod < 2:
        for nx, ny in ((-1, 0), (1, 0), (0, -1), (0, 1)):
            _clock_face(m, tx + nx * 5.6, ty + ny * 5.6, 66.0, 2.1, nx, ny,
                        dial, dial_dark, lod)
            _pointed_window(m, tx + nx * 5.6, ty + ny * 5.6, 60.4, 2.4, 7.6,
                            nx, ny, void, trim, lod)
    # octagonal lantern, onion dome and double cross
    section(m, tx, ty, [(72.6, 4.6), (73.2, 4.2), (78.4, 4.2), (79.0, 3.5)],
            plaster, 8, math.pi / 8.0)
    for zz in (73.4, 78.2):
        section(m, tx, ty, [(zz, 4.45), (zz + 0.45, 4.45)], trim, 8,
                math.pi / 8.0)
    if lod < 2:
        for i in range(8):
            a = math.tau * i / 8
            nx, ny = math.cos(a), math.sin(a)
            _pointed_window(m, tx + nx * 4.2, ty + ny * 4.2, 74.2, 1.05, 3.2,
                            nx, ny, void, trim, lod)
    _onion_dome(m, tx, ty, 79.0, 87.2, 3.35, 4.35, copper, copper_rib, lod)
    _double_cross(m, tx, ty, 87.2, 91.0, copper_rib, gold, lod)


if __name__ == "__main__":
    export("munich-st-peter", SIZE, build, grade=(0.0, 35.0))
