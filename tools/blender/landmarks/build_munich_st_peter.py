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

Wave 43G (model-only): inside the unchanged frame, Grade marker, -10 m footings,
nave ridge and 91 m apex the facades gain pilasters, string courses, plinths,
moulded eaves, traceried chapel and clerestory windows and a portal with
archivolts and an oculus; the brick choir gains stepped corner buttresses, tall
traceried lancets and a corbelled cornice under its three conch roofs; the
steep tile roof gains dormers and ridge cresting; the tower gains a corbelled
57 m gallery with a balustrade, an enriched belfry with arched louvres and
gilded dials, an octagonal lantern, and a ribbed Welsche Haube with a gilded
orb and patriarchal cross. Plaster and limestone trim stay <= 0.43 linear RGB;
0 textures.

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


def _sill(m, cx, cy, z, w, nx, ny, mat):
    if abs(nx) >= abs(ny):
        _box(m, cx - 0.13, cx + 0.13, cy - w / 2, cy + w / 2, z, z + 0.20, mat)
    else:
        _box(m, cx - w / 2, cx + w / 2, cy - 0.13, cy + 0.13, z, z + 0.20, mat)


def _gable_roof_y(m, x0, x1, y0, y1, z_eave, z_ridge, mat_roof, mat_gable,
                  *, overhang=0.35, crest=None):
    """Gable roof with the ridge along Y (nave axis) and tile ridge cresting."""
    xm = 0.5 * (x0 + x1)
    ax0, ax1 = x0 - overhang, x1 + overhang
    verts = [
        (ax0, y0, z_eave - 0.15), (ax1, y0, z_eave - 0.15), (xm, y0, z_ridge),
        (ax0, y1, z_eave - 0.15), (ax1, y1, z_eave - 0.15), (xm, y1, z_ridge),
    ]
    st = len(m.verts)
    m.verts.extend(verts)
    m.add_faces(st, [(0, 1, 2), (3, 5, 4)], mat_gable)
    m.add_faces(st, [(0, 2, 5, 3), (2, 1, 4, 5), (1, 0, 3, 4)], mat_roof)
    if crest is not None and z_ridge > z_eave:
        y = y0 + 0.6
        while y < y1 - 0.4:
            m.block(xm, y, z_ridge - 0.02, 0.20, 0.24, 0.36, crest)
            y += 1.4


def _round_window(m, cx, cy, z, r, nx, ny, mat_void, mat_trim, lod):
    tx, ty = -ny, nx
    n = (16, 10, 8)[lod]
    pts = [(cx + nx * 0.10 + tx * r * math.cos(math.tau * i / n),
            cy + ny * 0.10 + ty * r * math.cos(math.tau * i / n),
            z + r * math.sin(math.tau * i / n)) for i in range(n)]
    m.add(pts, [tuple(range(n))], mat_void)
    if lod == 0:
        for i in range(n):
            a0 = math.tau * i / n
            a1 = math.tau * (i + 1) / n
            p = (cx + nx * 0.18 + tx * (r + 0.24) * math.cos(a0),
                 cy + ny * 0.18 + ty * (r + 0.24) * math.cos(a0),
                 z + (r + 0.24) * math.sin(a0))
            q = (cx + nx * 0.18 + tx * (r + 0.24) * math.cos(a1),
                 cy + ny * 0.18 + ty * (r + 0.24) * math.cos(a1),
                 z + (r + 0.24) * math.sin(a1))
            m.beam(p, q, 0.12, mat_trim, sides=4)


def _pointed_window(m, cx, cy, z0, w, h, nx, ny, mat_void, mat_trim, lod,
                    *, tracery=True):
    tx, ty = -ny, nx
    hw = w * 0.5
    spring = z0 + h * 0.70
    off = 0.09
    pts = [
        (cx - tx * hw + nx * off, cy - ty * hw + ny * off, z0),
        (cx + tx * hw + nx * off, cy + ty * hw + ny * off, z0),
        (cx + tx * hw + nx * off, cy + ty * hw + ny * off, spring),
        (cx + nx * off, cy + ny * off, z0 + h),
        (cx - tx * hw + nx * off, cy - ty * hw + ny * off, spring),
    ]
    m.add(pts, [(0, 1, 2, 3, 4)], mat_void)
    for a, b in ((pts[0], pts[4]), (pts[4], pts[3]), (pts[3], pts[2]),
                 (pts[2], pts[1])):
        m.beam((a[0] + nx * 0.06, a[1] + ny * 0.06, a[2] + 0.02),
               (b[0] + nx * 0.06, b[1] + ny * 0.06, b[2] + 0.02),
               0.17, mat_trim, sides=4)
    _sill(m, cx + nx * 0.13, cy + ny * 0.13, z0 - 0.14, w + 0.42, nx, ny,
          mat_trim)
    if lod == 0 and tracery:
        m.beam((cx + nx * 0.15, cy + ny * 0.15, z0 + 0.15),
               (cx + nx * 0.15, cy + ny * 0.15, spring + 0.30),
               0.13, mat_trim, sides=4)
        m.beam((cx - tx * hw + nx * 0.15, cy - ty * hw + ny * 0.15,
                z0 + h * 0.42),
               (cx + tx * hw + nx * 0.15, cy + ty * hw + ny * 0.15,
                z0 + h * 0.42), 0.11, mat_trim, sides=4)


def _clock_face(m, cx, cy, cz, r, nx, ny, mat_dial, mat_dark, lod):
    tx, ty = -ny, nx
    n = (20, 12, 8)[lod]
    off = 0.11
    pts = [(cx + nx * off + tx * r * math.cos(math.tau * i / n),
            cy + ny * off + ty * r * math.cos(math.tau * i / n),
            cz + r * math.sin(math.tau * i / n)) for i in range(n)]
    m.add(pts, [tuple(range(n))], mat_dial)
    if lod < 2:
        for a, b in (((0, -r * 0.72), (0, r * 0.30)),
                     ((-r * 0.52, 0), (r * 0.44, 0))):
            p0 = (cx + nx * 0.16 + tx * a[0], cy + ny * 0.16 + ty * a[0],
                  cz + a[1])
            p1 = (cx + nx * 0.16 + tx * b[0], cy + ny * 0.16 + ty * b[0],
                  cz + b[1])
            m.beam(p0, p1, 0.09, mat_dark, sides=4)


def _onion_dome(m, cx, cy, z0, z_top, r_base, mat, mat_rib, mat_orb, lod):
    """Bulbous Welsche Haube with a narrow neck, ribs, orb and spike."""
    segs = (32, 20, 12)[lod]
    rings = (18, 11, 7)[lod]
    h = z_top - z0
    r_max = r_base * 1.22
    profile = []
    for k in range(rings + 1):
        t = k / rings
        zz = z0 + h * t
        if t < 0.42:
            u = t / 0.42
            rr = r_base + (r_max - r_base) * math.sin(u * math.pi * 0.5)
        elif t < 0.90:
            u = (t - 0.42) / 0.48
            rr = r_max * (math.cos(u * math.pi * 0.47) ** 0.66)
        else:
            u = (t - 0.90) / 0.10
            r90 = r_max * (math.cos(0.47 * math.pi) ** 0.66)
            rr = max(0.20, r90 * (1.0 - u) + 0.20 * u)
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
        for j in range(8):
            a = math.tau * j / 8
            ca, sa = math.cos(a), math.sin(a)
            pts = [(cx + (rr + 0.05) * ca, cy + (rr + 0.05) * sa, zz)
                   for zz, rr in profile[:-1]]
            for p, q in zip(pts, pts[1:]):
                m.beam(p, q, 0.15, mat_rib, depth=0.10, sides=4)
    section(m, cx, cy, [(z_top - 0.02, 0.24), (z_top + 0.25, 0.52),
                        (z_top + 0.55, 0.24)], mat_orb, 10)
    m.block(cx, cy, z_top + 0.50, 0.18, 0.18, 0.55, mat_rib)


def _double_cross(m, cx, cy, z0, z_top, mat, lod):
    """Patriarchal double cross, mast split at each bar so the joint welds."""
    h = z_top - z0
    z1 = z0 + h * 0.50
    z2 = z0 + h * 0.72
    m.block(cx, cy, z0, 0.24, 0.24, z1 - z0, mat)
    m.block(cx, cy, z1 + 0.16, 0.24, 0.24, z2 - z1 - 0.16, mat)
    m.block(cx, cy, z2 + 0.16, 0.24, 0.24, z0 + h - 0.16 - (z2 + 0.16), mat)
    m.block(cx, cy, z1, 2.10, 0.16, 0.16, mat)
    m.block(cx, cy, z2, 1.35, 0.16, 0.16, mat)
    if lod < 2:
        for dx in (-1.0, 1.0):
            m.block(cx + dx * 1.02, cy, z1 - 0.11, 0.12, 0.12, 0.38, mat)
    m.block(cx, cy, z0 + h - 0.16, 0.30, 0.30, 0.16, mat)


def _balustrade(m, x0, x1, y0, y1, z, mat_rail, mat_post, lod, *, step=1.9):
    """Straight parapet rail with posts along one edge."""
    _box(m, x0, x1, y0, y1, z, z + 0.12, mat_rail)
    _box(m, x0, x1, y0, y1, z + 0.52, z + 0.62, mat_rail)
    if lod == 0:
        if x1 - x0 >= y1 - y0:
            n = max(2, int((x1 - x0) / step))
            for i in range(n + 1):
                x = x0 + (x1 - x0) * i / n
                m.block(x, 0.5 * (y0 + y1), z + 0.12, 0.16, 0.16, 0.40,
                        mat_post)
        else:
            n = max(2, int((y1 - y0) / step))
            for i in range(n + 1):
                y = y0 + (y1 - y0) * i / n
                m.block(0.5 * (x0 + x1), y, z + 0.12, 0.16, 0.16, 0.40,
                        mat_post)


def _lean_to(m, x_in, x_out, y0, y1, z_low, z_high, mat):
    """Sloping shed roof: high at x_in (nave wall), low at x_out."""
    lo = [(x_out, y0, z_low), (x_out, y1, z_low),
          (x_in, y1, z_high - 0.20), (x_in, y0, z_high - 0.20)]
    hi = [(x_out, y0, z_low + 0.22), (x_out, y1, z_low + 0.22),
          (x_in, y1, z_high), (x_in, y0, z_high)]
    if x_out < x_in:
        lo.reverse()
        hi.reverse()
    m.prism(lo, hi, mat)


def _conch(m, cx, cy, z_base, r, segs, mat):
    """Half-dome roof surface over the eastern (-Y) half of an apse drum."""
    rings = [(z_base, r), (z_base + r * 0.45, r * 0.82),
             (z_base + r * 0.78, 0.02)]
    verts = []
    for zz, rr in rings:
        for i in range(segs + 1):
            a = math.pi + math.pi * i / segs
            verts.append((cx + rr * math.cos(a), cy + rr * math.sin(a), zz))
    faces = []
    for k in range(len(rings) - 1):
        for i in range(segs):
            faces.append((k * (segs + 1) + i, k * (segs + 1) + i + 1,
                          (k + 1) * (segs + 1) + i + 1,
                          (k + 1) * (segs + 1) + i))
    st = len(m.verts)
    m.verts.extend(verts)
    m.add_faces(st, faces, mat)


def _half_drum(m, cx, cy, r, z0, z1, segs, mat):
    """Half-cylinder apse drum projecting east (-Y) of the choir wall."""
    verts = []
    for z in (z0, z1):
        for i in range(segs + 1):
            a = math.pi + math.pi * i / segs
            verts.append((cx + r * math.cos(a), cy + r * math.sin(a), z))
    stride = segs + 1
    faces = []
    for i in range(segs):
        faces.append((i, i + 1, stride + i + 1, stride + i))
    # top and bottom caps as fans around the centre
    for z, base, flip in ((z1, 0, False), (z0, stride, True)):
        c = len(verts)
        verts.append((cx, cy, z))
        for i in range(segs):
            tri = (c, base + i, base + i + 1)
            faces.append(tuple(reversed(tri)) if flip else tri)
    # flat back wall (against the choir face)
    b = len(verts)
    verts += [(cx - r, cy, z0), (cx + r, cy, z0), (cx + r, cy, z1),
              (cx - r, cy, z1)]
    faces += [(b + 3, b + 2, b + 1, b)]
    m.add(verts, faces, mat)


def _radial_window(m, cx, cy, r, ang, z0, z1, w, mat_void, mat_trim, lod):
    """Tall window applied to a faceted circular apse wall."""
    ca, sa = math.cos(ang), math.sin(ang)
    tx, ty = -sa * (w / 2.0), ca * (w / 2.0)
    ox, oy = cx + r * ca, cy + r * sa
    pts = [(ox - tx, oy - ty, z0), (ox + tx, oy + ty, z0),
           (ox + tx, oy + ty, z1), (ox - tx, oy - ty, z1)]
    m.add(pts, [(0, 1, 2, 3)], mat_void)
    for a, b in ((pts[0], pts[1]), (pts[1], pts[2]), (pts[2], pts[3]),
                 (pts[3], pts[0])):
        m.beam((a[0] + ca * 0.06, a[1] + sa * 0.06, a[2] + 0.02),
               (b[0] + ca * 0.06, b[1] + sa * 0.06, b[2] + 0.02),
               0.15, mat_trim, sides=4)


def build(m, lod):
    plaster = material("AlterPeterPlaster", (0.395, 0.378, 0.335), 0.90)
    plaster_d = material("AlterPeterPlasterShade", (0.305, 0.292, 0.258), 0.93)
    trim = material("AlterPeterStoneTrim", (0.415, 0.398, 0.360), 0.88)
    trim_d = material("AlterPeterStoneShade", (0.335, 0.320, 0.288), 0.90)
    brick = material("AlterPeterBrick", (0.285, 0.140, 0.094), 0.92)
    brick_d = material("AlterPeterBrickDark", (0.215, 0.108, 0.074), 0.94)
    roof = material("AlterPeterTileRoof", (0.330, 0.138, 0.078), 0.93)
    roof_d = material("AlterPeterDarkRoof", (0.115, 0.125, 0.115), 0.92)
    copper = material("AlterPeterCopper", (0.085, 0.155, 0.128), 0.78, 0.15)
    copper_rib = material("AlterPeterCopperRib", (0.060, 0.112, 0.092), 0.76,
                          0.20)
    void = material("AlterPeterWindowVoid", (0.026, 0.028, 0.032), 0.97)
    dial = material("AlterPeterClockDial", (0.405, 0.350, 0.150), 0.55, 0.45)
    dial_dark = material("AlterPeterClockDark", (0.055, 0.050, 0.038), 0.85)
    gold = material("AlterPeterGilt", (0.520, 0.400, 0.160), 0.42, 0.62)

    # Hidden below-grade plan fill: matches the OSM ring for the plan check only.
    _ring_prism(m, RING, BASE + 0.2, BASE + 0.8, brick_d)

    # ---- 1. Nave (x -15..+15, y -20..+27), side chapels and buttresses ----
    nx0, nx1 = -15.0, 15.0
    ny0, ny1 = -20.0, 27.0
    _box(m, nx0 - 0.85, nx1 + 0.85, ny0 - 0.04, ny1 + 0.65, BASE, 2.2,
         plaster_d)
    _box(m, nx0, nx1, ny0, ny1, 2.2, 18.0, plaster)

    chapel_bays = ((-18.2, -11.3), (-10.7, -3.3), (-2.7, 4.7),
                   (5.3, 12.7), (13.3, 20.7), (21.3, 25.8))
    for sy0, sy1 in chapel_bays:
        for sgn in (-1, 1):
            x_in = sgn * 15.0
            x_out = sgn * 16.35
            if sgn > 0:
                _box(m, x_in, x_out, sy0, sy1, 2.2, 12.8, plaster)
            else:
                _box(m, x_out, x_in, sy0, sy1, 2.2, 12.8, plaster)
            _lean_to(m, x_in, x_out + sgn * 0.26, sy0 - 0.2, sy1 + 0.2,
                     12.95, 14.55, roof)
            _box(m, x_out - 0.16, x_out + 0.16, sy0 - 0.15, sy1 + 0.15,
                 12.8, 13.65, trim_d)
            if lod < 2:
                _pointed_window(m, sgn * 16.36, 0.5 * (sy0 + sy1), 3.0, 1.95,
                                5.6, sgn, 0.0, void, trim, lod)

    for yy in (-18.5, -11.0, -3.0, 5.0, 13.0, 21.0, 26.0):
        for sgn in (-1, 1):
            x = sgn * 16.15
            _box(m, x - 0.80, x + 0.80, yy - 0.80, yy + 0.80, 2.0, 8.4, trim)
            _box(m, x - 0.58, x + 0.58, yy - 0.58, yy + 0.58, 8.4, 15.4, trim)
            _box(m, x - 0.44, x + 0.44, yy - 0.44, yy + 0.44, 15.4, 17.3,
                 trim_d)
            m.block(x, yy, 17.3, 0.95, 0.95, 0.55, trim, top=(0.30, 0.30))
    _box(m, nx0 - 0.28, nx1 + 0.28, ny0 - 0.10, ny1 + 0.28, 1.85, 3.05, trim)
    _box(m, nx0 - 0.42, nx1 + 0.42, ny0 - 0.42, ny1 + 0.42, 17.55, 18.15,
         trim_d)


    _gable_roof_y(m, nx0 - 0.35, nx1 + 0.35, ny0 - 0.35, ny1 + 0.35,
                  18.0, 27.6, roof, plaster, crest=trim_d)
    if lod == 0:
        for yy in (-15.0, -8.0, -1.0, 6.0, 13.0, 20.0):
            for sgn in (-1, 1):
                dx = sgn * 6.6
                _box(m, dx - 0.95, dx + 0.95, yy - 1.05, yy + 1.05,
                     22.5, 24.5, plaster_d)
                m.block(dx, yy, 24.5, 2.0, 2.2, 1.1, roof, top=(0.2, 1.0))
                _box(m, dx + sgn * 0.92, dx + sgn * 1.00, yy - 0.55, yy + 0.55,
                     23.1, 24.1, void)

    # ---- 2. Three-conch brick choir at the east (-Y) end ----
    cx0, cx1 = -15.0, 15.0
    cy0, cy1 = -30.0, -20.0
    _box(m, cx0 - 0.95, cx1 + 0.95, cy0 - 0.75, cy1 + 0.04, BASE + 0.1, 2.0,
         brick_d)
    _box(m, cx0, cx1, cy0, cy1, 2.0, 16.2, brick)
    _box(m, cx0 - 0.34, cx1 + 0.34, cy0 - 0.30, cy1 - 0.08, 1.95, 2.90, trim)
    drum = (16, 12, 10)[lod]
    _half_drum(m, 0.0, -30.0, 7.9, 2.0, 16.2, drum, brick)
    for sx in (-10.5, 10.5):
        _half_drum(m, sx, -30.5, 4.4, 2.0, 14.6, drum, brick)
    _half_drum(m, 0.0, -29.95, 8.35, 15.9, 16.5, drum, brick_d)
    for sx in (-10.5, 10.5):
        _half_drum(m, sx, -30.45, 4.85, 14.3, 14.9, drum, brick_d)
    # stepped corner buttresses on the choir's east corners
    for sx in (-15.3, 15.3):
        _box(m, sx - 0.5, sx + 0.5, -30.6, -29.0, 2.2, 6.8, brick)
        _box(m, sx - 0.38, sx + 0.38, -30.4, -29.2, 6.8, 12.6, brick)
        _box(m, sx - 0.26, sx + 0.26, -30.2, -29.4, 12.6, 15.4, brick_d)
    _conch(m, 0.0, -30.0, 16.0, 7.9, drum, roof_d)
    _conch(m, -10.5, -30.5, 14.4, 4.4, drum, roof_d)
    _conch(m, 10.5, -30.5, 14.4, 4.4, drum, roof_d)
    if lod < 2:
        for k in (-1, 0, 1):
            ang = -0.5 * math.pi + 0.40 * k
            _radial_window(m, 0.0, -30.0, 7.90 * math.cos(math.pi / drum),
                           ang, 5.6, 12.2, 2.1, void, trim, lod)
        for sx in (-10.5, 10.5):
            for k in (-1, 0, 1):
                ang = -0.5 * math.pi + 0.36 * k
                _radial_window(m, sx, -30.5, 4.45 * math.cos(math.pi / drum),
                               ang, 6.0, 11.8, 1.3, void, trim, lod)
        for sx in (-15.09, 15.09):
            _pointed_window(m, sx, -25.2, 6.4, 1.6, 6.0,
                            1.0 if sx > 0 else -1.0, 0.0, void, trim, lod)

    # ---- 3. West front block and the two early-Gothic tower stumps ----
    _box(m, -13.0, 13.0, ny1 + 0.65, 31.6, BASE, 2.4, plaster_d)
    _box(m, -13.0, 13.0, 26.5, 31.5, 2.4, 20.5, plaster)
    _gable_roof_y(m, -13.2, 13.2, 26.62, 31.6, 20.5, 26.0, roof, plaster,
                  crest=trim_d)
    for sx in (-11.6, -6.0, 6.0, 11.6):
        _box(m, sx - 0.55, sx + 0.55, 31.45, 32.05, 2.2, 19.6, trim)
        _box(m, sx - 0.70, sx + 0.70, 31.40, 32.15, 19.6, 20.1, trim_d)
    _box(m, -13.3, 13.3, 31.45, 31.95, 19.9, 20.6, trim_d)
    _box(m, -2.0, 2.0, 31.45, 32.05, 2.2, 8.4, void)
    for k in range(3):
        yy = 32.10 + 0.10 * k
        top = 8.10 + 0.06 * k
        inner = 1.58 - 0.06 * k
        z0 = 2.2 + 0.04 * k
        _box(m, -2.35 - 0.28 * k, -inner, yy, yy + 0.28, z0, top, trim)
        _box(m, inner, 2.35 + 0.28 * k, yy, yy + 0.28, z0, top, trim)
        m.block(0.0, yy + 0.14, top - 0.05, 4.9 + 0.56 * k, 0.40, 0.55, trim)
    m.block(0.0, 32.0, 8.55, 3.9, 0.5, 1.0, trim_d, top=(2.4, 0.45))
    _round_window(m, 0.0, 32.02, 13.4, 1.35, 0.0, 1.0, void, trim, lod)
    m.block(0.0, 31.75, 26.0, 0.30, 0.30, 1.32, trim_d)
    m.block(0.0, 31.75, 27.44, 0.30, 0.30, 0.96, trim_d)
    m.block(0.0, 31.75, 27.30, 1.10, 0.16, 0.16, trim_d)
    m.block(0.0, 31.75, 27.18, 0.62, 0.42, 0.40, trim_d)
    for sx in (-9.8, 9.8):
        _box(m, sx - 2.3, sx + 2.3, 26.8, 31.2, 2.5, 29.0, plaster)
        _box(m, sx - 2.55, sx + 2.55, 26.55, 31.45, 28.3, 29.1, trim)
        section(m, sx, 29.0, [(29.0, 2.5), (29.6, 2.35), (30.4, 1.7)], brick,
                8, math.pi / 8.0)
        m.beam((sx, 29.0, 30.3), (sx, 29.0, 31.2), 0.14, trim_d, sides=4)
    for sx in (-5.2, 5.2):
        section(m, sx, 31.8, [(2.0, 1.25), (17.0, 1.25)], trim, 8,
                math.pi / 8.0)
        section(m, sx, 31.8, [(17.0, 1.15), (18.6, 0.55)], copper, 8,
                math.pi / 8.0)

    # ---- 4. Alter Peter tower (91 m total apex) ----
    tx, ty = 0.0, 35.4
    _box(m, tx - 7.05, tx + 7.05, ty - 7.05, ty + 7.05, BASE + 0.5, 1.5,
         plaster_d)
    _box(m, tx - 6.8, tx + 6.8, ty - 6.8, ty + 6.8, 1.5, 3.4, plaster_d)
    _box(m, tx - 6.3, tx + 6.3, ty - 6.3, ty + 6.3, 3.4, 57.0, plaster)
    _pointed_window(m, tx, ty + 6.34, 3.9, 2.2, 6.2, 0.0, 1.0, void, trim, lod,
                    tracery=False)
    for sx in (-1, 1):
        for sy in (-1, 1):
            _box(m, tx + sx * 6.3 - 0.58, tx + sx * 6.3 + 0.58,
                 ty + sy * 6.3 - 0.58, ty + sy * 6.3 + 0.58, 2.8, 56.4, trim)
    for zz in (6.0, 14.0, 28.0, 42.0, 50.0, 55.6):
        _box(m, tx - 6.48, tx + 6.48, ty - 6.48, ty + 6.48, zz, zz + 0.7, trim)
    if lod < 2:
        for zz0, hh in ((16.0, 6.0), (30.0, 6.4), (44.0, 5.6)):
            for nx, ny in ((-1, 0), (1, 0), (0, -1), (0, 1)):
                _pointed_window(m, tx + nx * 6.34, ty + ny * 6.34, zz0, 1.5, hh,
                                nx, ny, void, trim, lod)
    # corbelled gallery at 57 m with a balustrade
    for i in range(24):
        a = math.tau * i / 24
        m.block(tx + 6.5 * math.cos(a), ty + 6.5 * math.sin(a), 55.7,
                0.55, 0.55, 1.15, trim_d)
    m.block(tx, ty, 57.0, 12.3, 12.3, 0.75, trim, top=(14.6, 14.6))
    _balustrade(m, tx - 7.05, tx + 7.05, ty - 7.05, ty - 6.85, 57.75,
                trim, trim_d, lod, step=1.6)
    _balustrade(m, tx - 7.05, tx + 7.05, ty + 6.85, ty + 7.05, 57.75,
                trim, trim_d, lod, step=1.6)
    _balustrade(m, tx - 7.05, tx - 6.85, ty - 7.05, ty + 7.05, 57.75,
                trim, trim_d, lod, step=1.6)
    _balustrade(m, tx + 6.85, tx + 7.05, ty - 7.05, ty + 7.05, 57.75,
                trim, trim_d, lod, step=1.6)
    # square belfry stage with arched louvres and gilded dials
    _box(m, tx - 5.6, tx + 5.6, ty - 5.6, ty + 5.6, 57.75, 72.6, plaster)
    for sx in (-1, 1):
        for sy in (-1, 1):
            _box(m, tx + sx * 5.6 - 0.5, tx + sx * 5.6 + 0.5,
                 ty + sy * 5.6 - 0.5, ty + sy * 5.6 + 0.5, 57.2, 72.3, trim_d)
    for zz in (58.1, 71.9):
        _box(m, tx - 5.85, tx + 5.85, ty - 5.85, ty + 5.85, zz, zz + 0.55, trim)
    for nx, ny in ((-1, 0), (1, 0), (0, -1), (0, 1)):
        cx = tx + nx * 5.62
        cy = ty + ny * 5.62
        txv, tyv = -ny, nx
        for s in (-1.6, 1.6):
            _pointed_window(m, cx + txv * s, cy + tyv * s, 58.9, 1.9, 7.2,
                            nx, ny, void, trim, lod, tracery=False)
        if lod < 2:
            _clock_face(m, cx, cy, 69.4, 1.9, nx, ny, dial, dial_dark, lod)
    # octagonal lantern with dials, openings and a cornice
    section(m, tx, ty, [(72.61, 4.75), (72.75, 4.6), (79.0, 4.6), (79.6, 3.9)],
            plaster, 8, math.pi / 8.0)
    section(m, tx, ty, [(72.9, 4.9), (73.5, 4.9)], trim, 8, math.pi / 8.0)
    section(m, tx, ty, [(78.9, 4.75), (79.45, 4.75)], trim, 8, math.pi / 8.0)
    if lod < 2:
        for k in range(8):
            a = math.tau * k / 8 + math.pi / 8.0
            nx, ny = math.cos(a), math.sin(a)
            if lod == 0:
                _clock_face(m, tx + 4.58 * nx, ty + 4.58 * ny, 74.2, 0.90,
                            nx, ny, dial, dial_dark, lod)
            _pointed_window(m, tx + 4.56 * nx, ty + 4.56 * ny, 75.0, 1.3, 3.3,
                            nx, ny, void, trim, lod, tracery=False)
    _onion_dome(m, tx, ty, 79.6, 87.0, 4.05, copper, copper_rib, gold, lod)
    _double_cross(m, tx, ty, 87.7, 91.0, copper_rib, lod)


if __name__ == "__main__":
    export("munich-st-peter", SIZE, build, grade=(0.0, 35.0))
