"""Fort Saint-Jean, Marseille — mid-June 1944 state (spec 0010 R14 follow-up).

Clerville's 1668-71 bastioned fort on the north side of the Vieux-Port passe,
built of pink La Couronne limestone around the Hospitaliers' commanderie. The
lower part holds the square Tour du Roi Rene (1447-52, 28.5 m) and the
commanderie court; the upper part carries the barracks terrace. The round Tour
du Fanal (1644-46) stands at the west tip, and Vauban added the wide ditch and
a low seaward barbette battery. Mid-June 1944 state: intact German-garrisoned
masonry (the ammunition explosion at the Liberation in August 1944 destroyed
several old buildings later); plain exterior, zero insignia.

OSM anchor: way/1096341422 in provence-alpes-cote-d-azur-261203.osm.pbf
(15,353.7 m2, 137.579 x 200.514 m envelope; local +X ENE, +Y SSE). The OSM ring
is the whole promontory fort; the model follows the surveyed ring and its
terrain profile (local z offsets sampled from europe-30m-tiles-1944). A Grade
point at the envelope centre seats the model; the hidden plan-fill slab lies
below the harbour-edge terrain and never renders.

Wave 43F (model-only): inside the unchanged frame, ring, Grade, footings and
height envelope the enceinte gains a battered plinth, ashlar string bands, a
projecting cordon, a crenellated parapet with splayed embrasures and corbelled
corner echauguettes; the square Tour du Roi Rene is rebuilt with ashlar quoins,
a batter, machicolated stages, recessed embrasures and a crenellated crown; the
round Tour du Fanal gains a battered banded shaft, corbelled gallery and stone
dome; and the commanderie court, chapel and barracks terrace are rebuilt as
vaulted arcaded ranges with tile roofs, chimneys and a Vauban barbette battery
along the seaward front. Pink La Couronne limestone is capped at <=0.43 linear
RGB; 0 textures.
"""

from __future__ import annotations

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from concave_cap import ear_clip
from gothic import face
from landmark_mesh import export, material
from masonry import section

SIZE = (137.579, 200.514)
BASE = -21.0

# OSM ring in model-local metres; z is the sampled ground relative to the grade
# point at local (0, 0) (europe-30m-tiles-1944, grade 19.25 m MSL).
RING = [
    (37.33, -96.17, -17.00), (51.65, -100.26, -17.59), (57.71, -86.47, -16.42),
    (57.41, -86.39, -16.40), (59.04, -84.75, -16.33), (68.79, -74.97, -16.12),
    (49.24, -15.79, -5.95), (46.93, -15.56, -5.33), (36.45, -14.52, -2.74),
    (35.06, -14.19, -2.48), (34.51, -13.89, -2.40), (33.32, -12.64, -2.08),
    (32.82, -11.00, -2.17), (32.60, 32.23, -5.83), (32.93, 33.69, -5.95),
    (33.94, 35.09, -6.30), (35.49, 35.88, -6.82), (47.43, 38.36, -10.77),
    (49.51, 38.79, -11.46), (68.79, 100.26, -16.64), (-7.99, 77.95, -7.95),
    (-12.07, 76.84, -7.60), (-36.74, 89.72, -12.06), (-54.08, 62.70, -10.35),
    (-55.19, 62.88, -10.61), (-58.33, 62.84, -11.29), (-61.35, 62.03, -11.86),
    (-64.06, 60.46, -12.27), (-66.26, 58.26, -12.62), (-67.86, 55.56, -13.00),
    (-68.74, 52.56, -13.24), (-68.79, 49.42, -13.34), (-68.07, 46.38, -13.14),
    (-66.58, 43.61, -12.70), (-64.47, 41.33, -12.08), (-61.82, 39.65, -11.31),
    (-58.83, 38.70, -10.46), (-45.47, -10.18, -11.30), (-12.03, -46.30, -11.91),
    (-15.93, -49.86, -13.50), (-13.86, -55.16, -14.45), (-13.07, -54.85, -14.25),
    (-7.39, -67.72, -15.77), (39.13, -90.13, -16.36),
]

WALL_H = 9.0
WALL_T = 4.2
CURTAIN = [
    (0.00, -3.40), (0.00, 1.30), (0.70, 5.60),
    (0.52, 5.66), (0.52, 5.98), (0.78, 6.10),
    (0.78, WALL_H + 0.12), (WALL_T + 1.30, WALL_H + 0.12),
    (WALL_T + 1.30, -3.40),
]
PARAPET_N = 1.18


def _obox(m, cx, cy, z0, length, width, height, ang, mat, top=(1.0, 1.0)):
    co, si = math.cos(ang), math.sin(ang)

    def ring(z, sl, sw):
        return [(cx + co*(sx*length*sl/2) - si*(sy*width*sw/2),
                 cy + si*(sx*length*sl/2) + co*(sy*width*sw/2), z)
                for sx, sy in ((-1, -1), (1, -1), (1, 1), (-1, 1))]

    m.prism(ring(z0, 1, 1), ring(z0 + height, top[0], top[1]), mat)


def _hip(m, cx, cy, z, length, width, ang, rise, mat, *, over=0.7, ridge=0.10):
    co, si = math.cos(ang), math.sin(ang)

    def ring(sl, sw, zz):
        return [(cx + co*(sx*length*sl/2) - si*(sy*width*sw/2),
                 cy + si*(sx*length*sl/2) + co*(sy*width*sw/2), zz)
                for sx, sy in ((-1, -1), (1, -1), (1, 1), (-1, 1))]

    inset = min(length*0.24, width*0.55 + over)
    m.prism(ring(1, 1, z),
            ring(max(0.12, (length - 2*inset)/length), ridge, z + rise), mat)


def _seg(a, b):
    dx, dy = b[0] - a[0], b[1] - a[1]
    ln = math.hypot(dx, dy)
    if ln < 1e-9:
        return (1.0, 0.0), (0.0, 1.0), 0.0
    ux, uy = dx/ln, dy/ln
    return (ux, uy), (-uy, ux), ln


def _extrude(m, a, b, profile, mat):
    (ux, uy), (nx, ny), ln = _seg(a, b)
    if ln < 0.6:
        return
    count = len(profile)
    verts = []
    for u, zb in ((0.0, a[2]), (ln, b[2])):
        verts.extend((a[0] + ux*u + nx*pn, a[1] + uy*u + ny*pn, zb + pz)
                     for pn, pz in profile)
    faces = [(k, count + k, count + (k + 1) % count, (k + 1) % count)
             for k in range(count)]
    for tri in ear_clip(profile):
        faces.append((tri[2], tri[1], tri[0]))
        faces.append((count + tri[0], count + tri[1], count + tri[2]))
    m.add(verts, faces, mat)


def _scarp_n(z):
    return 0.70 * max(0.0, min(1.0, (z - 1.30) / 4.30))


def _quad(m, a, b, c, d, mat):
    m.add([a, b, c, d], [(0, 1, 2, 3)], mat)


def _face_quad(m, a, b, u, n0, z0, n1, z1, w, mat):
    (ux, uy), (nx, ny), ln = _seg(a, b)
    if ln < 0.6 or u - w/2 < 0.0 or u + w/2 > ln:
        return
    za = a[2] + (b[2] - a[2]) * (u / ln)

    def p(uu, nn, zz):
        return (a[0] + ux*uu + nx*nn, a[1] + uy*uu + ny*nn, zz)

    _quad(m, p(u - w/2, n0, za + z0), p(u + w/2, n0, za + z0),
          p(u + w/2, n1, za + z1), p(u - w/2, n1, za + z1), mat)


def _band(m, a, b, z0, h, mat, *, n=None):
    n0 = (_scarp_n(z0) if n is None else n) + 0.04
    n1 = (_scarp_n(z0 + h) if n is None else n) + 0.04
    ln = _seg(a, b)[2]
    if ln < 1.2:
        return
    _face_quad(m, a, b, ln/2, n0, z0, n1, z0 + h, ln - 0.4, mat)


def _merlons(m, a, b, n, z0, pitch, mat, *, size=(1.35, 0.85, 0.95)):
    (ux, uy), _, ln = _seg(a, b)
    count = max(1, int(ln // pitch))
    ang = math.atan2(uy, ux)
    for k in range(count):
        u = ln * (k + 0.5) / count
        cx = a[0] + ux*u
        cy = a[1] + uy*u
        nx, ny = -uy, ux
        zz = a[2] + (b[2] - a[2]) * (u / ln) + z0
        _obox(m, cx + nx*n, cy + ny*n, zz, size[0], size[1], size[2], ang, mat)


def _embrasure(m, a, b, u, z0, w, h, void, trim, *, n=0.0):
    _face_quad(m, a, b, u, _scarp_n(z0) + n + 0.03, z0,
               _scarp_n(z0 + h) + n + 0.03, z0 + h, w, void)
    (ux, uy), (nx, ny), ln = _seg(a, b)
    if ln < 0.6 or u - w/2 < 0.0 or u + w/2 > ln:
        return
    zb = a[2] + (b[2] - a[2]) * (u / ln)
    cx = a[0] + ux*u
    cy = a[1] + uy*u
    ang = math.atan2(uy, ux)
    nn = _scarp_n(z0) + 0.06
    _obox(m, cx + nx*nn, cy + ny*nn, zb + z0 - 0.16, w + 0.55, 0.55, 0.22,
          ang, trim)
    nn = _scarp_n(z0 + h) + 0.06
    _obox(m, cx + nx*nn, cy + ny*nn, zb + z0 + h, w + 0.70, 0.62, 0.24,
          ang, trim)


def _arch(m, f, u, z, w, h, dark, trim, lod, *, sill=0.0):
    r = w / 2
    spring = max(0.2, h - r)
    n = (6, 4, 3)[lod]
    pts = [(-r, 0.0), (r, 0.0), (r, spring)]
    pts += [(r*math.cos(t), spring + r*math.sin(t))
            for t in (math.pi*i/n for i in range(1, n + 1))]
    m.add([f(u + p, z + q, 0.055) for p, q in pts],
          [tuple(range(len(pts)))], dark)
    for a, b in zip(pts, pts[1:] + pts[:1]):
        m.beam(f(u + a[0], z + a[1], 0.10), f(u + b[0], z + b[1], 0.10),
               0.22 if lod == 0 else 0.26, trim)
    if sill:
        m.beam(f(u - r - 0.28, z - 0.02, 0.12), f(u + r + 0.28, z - 0.02, 0.12),
               0.30, trim, depth=0.55)


def _window(m, f, u, z, w, h, dark, trim, lod):
    m.add([f(u - w/2, z, 0.05), f(u + w/2, z, 0.05),
           f(u + w/2, z + h, 0.05), f(u - w/2, z + h, 0.05)],
          [(0, 1, 2, 3)], dark)
    if lod == 0:
        m.beam(f(u - w/2 - 0.22, z - 0.02, 0.09),
               f(u + w/2 + 0.22, z - 0.02, 0.09), 0.20, trim, depth=0.34)
        m.beam(f(u - w/2 - 0.18, z + h + 0.09, 0.09),
               f(u + w/2 + 0.18, z + h + 0.09, 0.09), 0.17, trim, depth=0.30)
        m.beam(f(u, z, 0.08), f(u, z + h, 0.08), 0.09, trim)


def _bastion(m, cx, cy, z, r, mat, trim, void, lod, *,
             sides=5, phase=0.0, height=WALL_H, turret=True):
    section(m, cx, cy, [(z - 3.6, r*0.98), (z + 1.3, r*0.955),
                        (z + height*0.66, r*0.86), (z + height*0.70, r*0.98),
                        (z + height*0.76, r*0.98), (z + height + 0.20, r*0.80)],
            mat, sides, phase)
    section(m, cx, cy, [(z + height*0.74, r*0.965), (z + height*0.80, r*0.965)],
            trim, sides, phase)
    if lod < 2:
        for i in range(sides):
            a = phase + math.tau*(i + 0.5)/sides
            _obox(m, cx + r*0.80*math.cos(a), cy + r*0.80*math.sin(a),
                  z + height + 0.20, 1.35, 0.72, 0.92, a + math.pi/2, trim)
        for i in range(sides):
            a = phase + math.tau*(i + 0.5)/sides
            f = face(cx + r*0.945*math.cos(a), cy + r*0.945*math.sin(a), 0,
                     math.cos(a), math.sin(a))
            if lod == 0:
                _arch(m, f, 0.0, z + height*0.30, 1.05, 1.8, void, trim, lod)
            else:
                _window(m, f, 0.0, z + height*0.30, 0.95, 1.6, void, trim, lod)
    if turret and lod < 2:
        a = phase
        tx = cx + r*0.86*math.cos(a)
        ty = cy + r*0.86*math.sin(a)
        top = z + height + 0.20
        section(m, tx, ty, [(top - 1.20, 0.34), (top, 1.44), (top + 0.35, 1.48)],
                trim, (10, 8, 6)[lod])
        section(m, tx, ty, [(top + 0.35, 1.32), (top + 2.45, 1.32)], mat,
                (10, 8, 6)[lod])
        section(m, tx, ty, [(top + 1.35, 1.36), (top + 1.58, 1.36)], trim,
                (10, 8, 6)[lod])
        section(m, tx, ty, [(top + 2.45, 1.46), (top + 2.80, 1.12),
                            (top + 3.45, 0.24)], trim, (10, 8, 6)[lod])
        if lod == 0:
            f = face(tx + 1.30*math.cos(a + math.pi),
                     ty + 1.30*math.sin(a + math.pi), 0,
                     math.cos(a + math.pi), math.sin(a + math.pi))
            _window(m, f, 0.0, top + 0.80, 0.34, 1.10, void, trim, lod)


def _casemate(m, x, y, length, width, ang, z, height, mat, roof, trim, void,
              lod, *, court=1, arches=4, roof_rise=1.8):
    co, si = math.cos(ang), math.sin(ang)
    _obox(m, x, y, z - 2.6, length + 0.9, width + 0.9, 1.1, ang, trim)
    _obox(m, x, y, z - 1.7, length, width, height + 1.7, ang, mat)
    _obox(m, x, y, z + height - 0.55, length + 0.55, width + 0.55, 0.55, ang, trim)
    _hip(m, x, y, z + height, length, width, ang, roof_rise, roof)
    if lod < 2:
        nx, ny = -si*court, co*court
        f = face(x + nx*(width/2), y + ny*(width/2), 0, nx, ny)
        span = length - 2.0
        for i in range(arches):
            u = span*((i + 0.5)/arches - 0.5)
            aw = min(2.4, span/arches - 0.9)
            _arch(m, f, u, z + 0.15, aw, 3.0, void, trim, lod, sill=1)
            if lod == 0:
                _window(m, f, u, z + height - 2.5, 1.0, 1.5, void, trim, lod)
        g = face(x - nx*(width/2), y - ny*(width/2), 0, -nx, -ny)
        for i in range(max(2, arches - 1)):
            u = span*((i + 0.5)/max(2, arches - 1) - 0.5)
            for zz in (z + 1.1, z + height - 2.5):
                _window(m, g, u, zz, 0.95, 1.5, void, trim, lod)
    if lod == 0:
        for cxx in (-length*0.30, length*0.30):
            px = x + co*cxx - si*(width*0.28)
            py = y + si*cxx + co*(width*0.28)
            _obox(m, px, py, z + height + roof_rise*0.35, 0.85, 0.85, 2.3, ang,
                  trim)
            _obox(m, px, py, z + height + roof_rise*0.35 + 2.3, 1.10, 1.10, 0.24,
                  ang, trim)


def _chapel(m, x, y, length, width, ang, z, mat, roof, trim, void, lod):
    co, si = math.cos(ang), math.sin(ang)
    _obox(m, x, y, z - 2.0, length + 0.8, width + 0.8, 0.9, ang, trim)
    _obox(m, x, y, z - 1.2, length, width, 7.2, ang, mat)
    _obox(m, x, y, z + 5.8, length + 0.5, width + 0.5, 0.5, ang, trim)
    _hip(m, x, y, z + 6.3, length, width, ang, 2.2, roof)
    fx, fy = x - co*(length/2 + 0.2), y - si*(length/2 + 0.2)
    f = face(fx, fy, 0, -co, -si)
    if lod < 2:
        _arch(m, f, 0.0, z + 0.2, 1.4, 2.8, void, trim, lod, sill=1)
        _window(m, f, 0.0, z + 3.8, 0.95, 1.6, void, trim, lod)
        _obox(m, fx, fy, z + 6.3, width + 0.4, 1.0, 2.2, ang + math.pi/2, trim,
              top=(0.5, 1.0))
        if lod == 0:
            _arch(m, face(fx, fy, 0, -co, -si), 0.0, z + 7.1, 0.85, 1.1, void,
                  trim, lod)
    ax, ay = x + co*(length/2), y + si*(length/2)
    section(m, ax, ay, [(z - 1.0, width*0.55), (z + 2.8, width*0.52),
                        (z + 6.0, width*0.40)], mat, (10, 7, 5)[lod])
    section(m, ax, ay, [(z + 6.0, width*0.44), (z + 7.2, 0.12)], roof,
            (10, 7, 5)[lod])


def _square_tower(m, cx, cy, z, side, height, mat, trim, roof, void, lod):
    """Tour du Roi Rene: ashlar-dressed square tower, crown and low cap."""
    hw = side / 2
    # plinth and battered shaft
    _obox(m, cx, cy, z - 3.2, side + 1.2, side + 1.2, 1.2, 0.0, trim)
    m.prism([(cx + sx*hw, cy + sy*hw, z - 2.0) for sx, sy in
             ((-1, -1), (1, -1), (1, 1), (-1, 1))],
            [(cx + sx*(hw - 0.55), cy + sy*(hw - 0.55), z + height*0.72)
             for sx, sy in ((-1, -1), (1, -1), (1, 1), (-1, 1))], mat)
    for zz in (z + 3.0, z + 9.0, z + 15.0):
        _obox(m, cx, cy, zz, side + 0.12, side + 0.12, 0.30, 0.0, trim)
    # ashlar quoins stepping along the battered corners
    if lod == 0:
        for sx, sy in ((-1, -1), (1, -1), (1, 1), (-1, 1)):
            for i in range(6):
                t = (i + 0.5)/6
                q = hw - 0.55 + 0.55*t
                _obox(m, cx + sx*q, cy + sy*q, z + 1.6 + t*(height*0.60),
                      0.72, 0.72, 0.62, 0.0, trim)
    # corbelled machicolation stage
    _obox(m, cx, cy, z + height*0.72, side + 1.4, side + 1.4, 0.55, 0.0, trim)
    _obox(m, cx, cy, z + height*0.80, side + 0.7, side + 0.7,
          height*0.20, 0.0, mat)
    _obox(m, cx, cy, z + height - 0.35, side + 1.1, side + 1.1, 0.35, 0.0, trim)
    # crenellated parapet on the crown (z + height .. z + height + 0.9)
    for dx, dy, w, d in ((0, hw + 0.55, side + 1.8, 0.9),
                         (0, -hw - 0.55, side + 1.8, 0.9),
                         (hw + 0.55, 0, 0.9, side + 1.8),
                         (-hw - 0.55, 0, 0.9, side + 1.8)):
        _obox(m, cx + dx, cy + dy, z + height, w, d, 0.9, 0.0, mat)
    if lod < 2:
        for nx, ny in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            f = face(cx + nx*(hw + 0.36), cy + ny*(hw + 0.36), 0, nx, ny)
            for zz, wh in ((z + 3.0, 2.2), (z + 9.0, 2.2),
                           (z + height*0.84, 1.9)):
                _window(m, f, 0.0, zz, 0.85, wh, void, trim, lod)
    # low pyramidal cap, apex at z + height + 2.4 (unchanged envelope)
    section(m, cx, cy, [(z + height + 0.9, (hw + 0.55)*math.sqrt(2)),
                        (z + height + 2.4, (hw*0.25)*math.sqrt(2))],
            roof, 4, math.pi/4)


def _round_tower(m, cx, cy, z, r, height, mat, trim, dome, void, lod):
    """Tour du Fanal: battered banded shaft, corbelled gallery and stone dome."""
    n = (18, 12, 8)[lod]
    section(m, cx, cy, [(z - 3.2, r*1.04), (z + 0.4, r*1.00),
                        (z + height*0.35, r*0.96), (z + height*0.74, r*0.92)],
            mat, n)
    for zz, rr in ((z + 2.2, 0.99), (z + height*0.40, 0.955),
                   (z + height*0.74, 0.93)):
        section(m, cx, cy, [(zz, r*rr), (zz + 0.28, r*rr)], trim, n)
    section(m, cx, cy, [(z + height*0.74, r*1.12), (z + height*0.79, r*1.12)],
            trim, n)
    section(m, cx, cy, [(z + height*0.79, r*0.82), (z + height, r*0.82)], mat, n)
    section(m, cx, cy, [(z + height, r*0.88), (z + height + 0.25, r*0.90)],
            trim, n)
    # stone dome and lantern
    section(m, cx, cy, [(z + height + 0.25, r*0.90), (z + height + 1.0, r*0.76),
                        (z + height + 2.0, r*0.42), (z + height + 2.6, r*0.12)],
            dome, n)
    section(m, cx, cy, [(z + height + 2.6, 0.26), (z + height + 3.4, 0.14)],
            trim, 6)
    if lod < 2:
        for i in range(8):
            a = math.tau*i/8
            f = face(cx + r*0.95*math.cos(a), cy + r*0.95*math.sin(a), 0,
                     math.cos(a), math.sin(a))
            _window(m, f, 0.0, z + height*0.86, 0.42, 1.25, void, trim, lod)
            f2 = face(cx + r*0.99*math.cos(a), cy + r*0.99*math.sin(a), 0,
                      math.cos(a), math.sin(a))
            _window(m, f2, 0.0, z + height*0.30, 0.30, 0.95, void, trim, lod)


def _barbette(m, a, b, z, mat, trim, void, lod):
    """Low Vauban seaward battery: parapet band, embrasures, gun platforms."""
    (ux, uy), _, ln = _seg(a, b)
    zz = max(a[2], b[2])
    _extrude(m, (a[0], a[1], zz), (b[0], b[1], zz),
             [(0.0, -2.4), (0.0, 0.9), (0.5, 1.1), (2.2, 1.1), (2.2, -2.4)],
             mat)
    if lod < 2:
        count = max(1, int(ln // 6.0))
        for k in range(count):
            u = ln*(k + 0.5)/count
            cx = a[0] + ux*u
            cy = a[1] + uy*u
            ang = math.atan2(uy, ux)
            _obox(m, cx - uy*0.34, cy + ux*0.34, zz + 1.1, 1.25, 0.5, 0.55,
                  ang, trim)
            if lod == 0:
                _obox(m, cx + ux*0, cy + uy*0, zz + 1.1, 1.6, 2.0, 0.35, ang,
                      void)


def build(m, lod):
    stone = material("FortJeanPinkLimestone", (0.402, 0.316, 0.266), 0.92)
    stone_d = material("FortJeanWeatheredStone", (0.320, 0.248, 0.208), 0.94)
    trim = material("FortJeanDressedStone", (0.429, 0.370, 0.322), 0.89)
    roof = material("FortJeanTileRoof", (0.352, 0.166, 0.110), 0.93)
    dome = material("FortJeanStoneDome", (0.300, 0.290, 0.270), 0.90)
    timber = material("FortJeanTimber", (0.140, 0.095, 0.058), 0.85)
    void = material("FortJeanWindow", (0.026, 0.026, 0.030), 0.96,
                    double_sided=True)
    earth = material("FortJeanDitchEarth", (0.200, 0.175, 0.126), 0.97)

    # Hidden below-grade plan fill (below the 1.65 m harbour-edge terrain).
    m.prism([(x, y, BASE) for x, y, _ in RING],
            [(x, y, BASE + 0.8) for x, y, _ in RING], stone_d)

    # ---- 1. Battered curtain following the surveyed promontory ring ------
    for i in range(len(RING)):
        a = RING[i]
        b = RING[(i + 1) % len(RING)]
        _extrude(m, a, b, CURTAIN, stone)
        _extrude(m, (a[0], a[1], a[2] - 0.02), (b[0], b[1], b[2] - 0.02),
                 [(0.0, -1.0), (0.0, 0.60), (0.17, 0.60), (0.17, -1.0)],
                 stone_d)
        _band(m, a, b, 1.45, 0.34, trim)
        _band(m, a, b, 3.65, 0.30, trim)
        if lod == 0:
            _band(m, a, b, 5.45, 0.14, stone_d)
        if lod < 2:
            _merlons(m, a, b, PARAPET_N, WALL_H + 0.12, (2.6, 3.7)[lod], trim)
        ln = _seg(a, b)[2]
        if ln > 5.0:
            count = max(1, int(ln // 7.0))
            for k in range(count):
                u = ln*(k + 0.5)/count
                _embrasure(m, a, b, u, 2.45, 1.30, 1.25, void, trim)
        (ux, uy), (nx, ny), _ = _seg(a, b)
        if ln > 2.0:
            _quad(m, (a[0] + nx*5.0, a[1] + ny*5.0, a[2] + 0.02),
                  (b[0] + nx*5.0, b[1] + ny*5.0, b[2] + 0.02),
                  (b[0] + nx*8.4, b[1] + ny*8.4, b[2] + 0.02),
                  (a[0] + nx*8.4, a[1] + ny*8.4, a[2] + 0.02), earth)

    # ---- 2. Salient bastions around the enceinte --------------------------
    for cx, cy, z, r, sides, turret in (
            (58.0, -86.0, -16.4, 12.0, 5, True),
            (57.0, 20.0, -4.0, 11.0, 5, True),
            (48.0, 36.0, -9.0, 9.0, 5, False),
            (66.0, 80.0, -14.0, 11.0, 5, True),
            (-18.0, 75.0, -8.0, 9.0, 5, False),
            (-52.0, 58.0, -11.0, 12.0, 5, True),
            (-63.0, 39.0, -11.5, 10.0, 5, False),
            (-45.0, -8.0, -11.5, 12.0, 5, True),
            (-10.0, -55.0, -14.0, 10.0, 5, False),
            (0.0, -92.0, -17.0, 11.0, 5, True)):
        phase = math.atan2(cy, cx)
        _bastion(m, cx, cy, z, r, stone, trim, void, lod, sides=sides,
                 phase=phase - math.pi/sides, turret=turret)

    # ---- 3. Tour du Roi Rene (square, 28.5 m) and Tour du Fanal ----------
    _square_tower(m, 45.0, 68.0, -14.0, 10.0, 28.5, stone, trim, roof, void, lod)
    _round_tower(m, -64.0, 51.0, -13.0, 4.6, 25.0, stone, trim, dome, void, lod)

    # ---- 4. Commanderie court, barracks terrace and chapel ----------------
    _casemate(m, 20.0, 20.0, 30.0, 11.0, math.radians(112), -2.0, 8.5,
              stone, roof, trim, void, lod, court=1, arches=4)
    _casemate(m, 24.0, 0.0, 26.0, 10.0, math.radians(22), -3.0, 7.5,
              stone, roof, trim, void, lod, court=-1, arches=4)
    _casemate(m, 48.0, 40.0, 22.0, 9.0, math.radians(112), -10.0, 7.0,
              stone, roof, trim, void, lod, court=1, arches=3)
    _casemate(m, -20.0, 20.0, 24.0, 9.0, math.radians(20), -5.0, 6.5,
              stone, roof, trim, void, lod, court=1, arches=3)
    _casemate(m, -5.0, 45.0, 18.0, 8.0, math.radians(112), -6.0, 6.0,
              stone, roof, trim, void, lod, court=-1, arches=2)
    _chapel(m, 3.0, 9.5, 11.0, 7.0, math.radians(22), -1.0, stone, roof,
            trim, void, lod)
    # commanderie court range on the lower level
    _casemate(m, 36.0, 50.0, 12.0, 10.0, math.radians(112), -12.0, 6.5,
              stone, roof, trim, void, lod, court=1, arches=2)
    if lod < 2:
        _quad(m, (6.0, 6.0, 0.04), (32.0, 14.0, 0.04),
              (38.0, 36.0, 0.04), (6.0, 30.0, 0.04), stone_d)

    # ---- 5. Vauban seaward barbette battery ------------------------------
    for i in range(len(RING)):
        a = RING[i]
        b = RING[(i + 1) % len(RING)]
        if a[1] > 55.0 and b[1] > 55.0:
            _barbette(m, a, b, 0, stone, trim, void, lod)
    if lod == 0:
        for i in range(5):
            _obox(m, 45.0 + i*4.0, 66.0, -13.9 + 21.6, 0.9, 0.9, 0.7, 0.0,
                  stone_d)


if __name__ == "__main__":
    export("fort-saint-jean-marseille", SIZE, build, grade=(0.0, 0.0))
