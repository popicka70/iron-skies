"""Fort Saint-Nicolas, Marseille — mid-June 1944 state (spec 0010 R14 follow-up).

Clerville's citadel (1660-64) on the south side of the Vieux-Port passe, built
of pink La Couronne limestone: the Haut Fort, a diamond of four corner
bastions with demi-lunes around a small plateau, and the Bas Fort with Vauban's
fausse braye and swallow-tail work stepped down toward the harbour. The 1862
boulevard Charles Livon cut the two works apart; the fort remained a military
prison until the end of the war. Mid-June 1944 state: intact German-garrisoned
masonry, plain exterior, zero insignia.

OSM anchor: way/27254413 in provence-alpes-cote-d-azur-261203.osm.pbf
(16,792.1 m2, 171.069 x 171.293 m envelope; local +X north, +Y west). The OSM
ring covers both works; the model follows the surveyed ring and its terrain
profile (local z offsets sampled from europe-30m-tiles-1944, 22.26-39.26 m
MSL over the ring, grade 44.83 m MSL at the envelope centre). The hidden
plan-fill slab lies below the lowest ring terrain and never renders.

Wave 43F (model-only): inside the unchanged frame, ring, grade, footings and
height envelope the enceinte becomes a battered two-batter revetment with a
plinth course, ashlar string bands, a projecting cordon (torus), a crenellated
parapet with embrasures, a dry-ditch apron and arched casemate outlets; the ten
bastions and demi-lunes gain battered faces, cordons, merlons and corbelled
corner sentry *echauguettes*; the north gate becomes a machicolated gatehouse
with an arched portal and a three-arch ditch bridge; and the interior is
rebuilt as vaulted casemate barracks with arcaded faces, tile roofs, chimneys,
the chapel with its bell gable, a barrel-vaulted powder magazine, terrace
retaining walls, stairs and a paved court. Pink La Couronne limestone is capped
at <=0.43 linear RGB; 0 textures.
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

SIZE = (171.069, 171.293)
BASE = -26.0

# OSM ring in model-local metres; z is sampled ground relative to the grade
# point at local (0, 0) (europe-30m-tiles-1944, 44.83 m MSL).
RING = [
    (85.54, -26.13, -15.96), (63.37, -8.33, -8.37), (57.97, -7.13, -6.52),
    (71.13, 27.14, -13.75), (34.67, 25.01, -6.11), (26.93, 35.49, -6.34),
    (25.81, 36.72, -6.41), (24.37, 39.02, -6.64), (16.98, 49.96, -7.88),
    (24.43, 55.16, -9.59), (27.29, 57.25, -10.31), (25.90, 59.65, -10.58),
    (10.80, 85.65, -14.58), (-15.20, 68.07, -9.43), (-10.46, 56.99, -7.41),
    (-28.12, 45.44, -5.56), (-78.56, 56.29, -13.14), (-75.87, 47.91, -11.34),
    (-61.66, 3.43, -7.12), (-68.06, 1.34, -9.32), (-85.53, -19.10, -16.09),
    (-63.78, -37.08, -10.31), (-56.95, -38.25, -8.38), (-58.18, -54.74, -11.56),
    (-59.38, -70.92, -16.32), (-47.30, -69.47, -13.85), (-26.79, -67.91, -11.01),
    (-25.89, -62.11, -8.17), (-15.07, -60.32, -6.42), (-2.39, -85.65, -20.14),
    (17.24, -65.77, -8.33), (38.43, -72.13, -12.18), (37.21, -79.05, -15.85),
    (73.78, -85.65, -22.57), (60.48, -49.66, -6.50), (66.88, -46.08, -8.88),
]

WALL_H = 8.0
WALL_T = 4.0
# Battered revetment cross-section (n = metres inward from the OSM ring,
# z = metres above the sampled ground at that ring vertex): outer plinth,
# battered scarp, projecting cordon, parapet, wall-walk, inner face.
CURTAIN = [
    (0.00, -3.40), (0.00, 1.20), (0.66, 5.00),
    (0.50, 5.06), (0.50, 5.36), (0.74, 5.48),
    (0.74, WALL_H + 0.12), (WALL_T + 1.20, WALL_H + 0.12),
    (WALL_T + 1.20, -3.40),
]
PARAPET_N = 1.14


def _obox(m, cx, cy, z0, length, width, height, ang, mat, top=(1.0, 1.0)):
    """Oriented box: length along ``ang``, width across, from z0 up."""
    co, si = math.cos(ang), math.sin(ang)

    def ring(z, sl, sw):
        return [(cx + co*(sx*length*sl/2) - si*(sy*width*sw/2),
                 cy + si*(sx*length*sl/2) + co*(sy*width*sw/2), z)
                for sx, sy in ((-1, -1), (1, -1), (1, 1), (-1, 1))]

    m.prism(ring(z0, 1, 1), ring(z0 + height, top[0], top[1]), mat)


def _hip(m, cx, cy, z, length, width, ang, rise, mat, *, over=0.7, ridge=0.10):
    """Hipped tile roof with a shallow ridge, axis along ``ang``."""
    co, si = math.cos(ang), math.sin(ang)

    def ring(sl, sw, zz):
        return [(cx + co*(sx*length*sl/2) - si*(sy*width*sw/2),
                 cy + si*(sx*length*sl/2) + co*(sy*width*sw/2), zz)
                for sx, sy in ((-1, -1), (1, -1), (1, 1), (-1, 1))]

    inset = min(length*0.24, width*0.55 + over)
    m.prism(ring(1, 1, z),
            ring(max(0.12, (length - 2*inset)/length), ridge, z + rise), mat)
    return ring


def _seg(a, b):
    dx, dy = b[0] - a[0], b[1] - a[1]
    ln = math.hypot(dx, dy)
    if ln < 1e-9:
        return (1.0, 0.0), (0.0, 1.0), 0.0
    ux, uy = dx/ln, dy/ln
    return (ux, uy), (-uy, ux), ln


def _extrude(m, a, b, profile, mat):
    """Extrude a (n, z) cross-section along the ring segment a->b."""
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
    """Inward offset of the battered outer face at height ``z``."""
    return 0.66 * max(0.0, min(1.0, (z - 1.20) / 3.80))


def _quad(m, a, b, c, d, mat):
    m.add([a, b, c, d], [(0, 1, 2, 3)], mat)


def _face_quad(m, a, b, u, n0, z0, n1, z1, w, mat):
    """Double-sided panel on a battered ring segment (u along, n inward)."""
    (ux, uy), (nx, ny), ln = _seg(a, b)
    if ln < 0.6:
        return

    def p(uu, nn, zz):
        return (a[0] + ux*uu + nx*nn, a[1] + uy*uu + ny*nn, zz)

    za = a[2] + (b[2] - a[2]) * (u / ln)
    if u - w/2 < 0.0 or u + w/2 > ln:
        return
    _quad(m, p(u - w/2, n0, za + z0), p(u + w/2, n0, za + z0),
          p(u + w/2, n1, za + z1), p(u - w/2, n1, za + z1), mat)


def _band(m, a, b, z0, h, mat, *, n=None, w=0.0):
    """Horizontal course band on the scarp, following the batter."""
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
    """Splayed gun embrasure: dark opening, stone sill and lintel."""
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
    """Round-arched opening with a stone surround on a face frame."""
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
    """Battered bastion head with cordon, parapet, merlons and echauguette."""
    section(m, cx, cy, [(z - 3.4, r*0.98), (z + 1.2, r*0.955),
                        (z + height*0.66, r*0.86), (z + height*0.70, r*0.98),
                        (z + height*0.76, r*0.98), (z + height + 0.20, r*0.80)],
            mat, sides, phase)
    section(m, cx, cy, [(z + height*0.74, r*0.965), (z + height*0.80, r*0.965)],
            trim, sides, phase)
    if lod < 2:
        for i in range(sides):
            a = phase + math.tau*(i + 0.5)/sides
            px = cx + r*0.80*math.cos(a)
            py = cy + r*0.80*math.sin(a)
            _obox(m, px, py, z + height + 0.20, 1.35, 0.72, 0.92,
                  a + math.pi/2, trim)
        # embrasures on the seaward faces
        for i in range(sides - 1):
            a = phase + math.tau*(i + 0.5)/sides
            px = cx + r*0.945*math.cos(a)
            py = cy + r*0.945*math.sin(a)
            f = face(px, py, 0, math.cos(a), math.sin(a))
            if lod == 0:
                _arch(m, f, 0.0, z + height*0.30, 1.05, 1.75, void, trim, lod)
            else:
                _window(m, f, 0.0, z + height*0.30, 0.95, 1.6, void, trim, lod)
    if turret and lod < 2:
        a = phase
        tx = cx + r*0.86*math.cos(a)
        ty = cy + r*0.86*math.sin(a)
        top = z + height + 0.20
        # corbelled echauguette: inverted corbel, drum, merlon ring, stone cap
        section(m, tx, ty, [(top - 1.15, 0.34), (top, 1.42), (top + 0.35, 1.46)],
                trim, (10, 8, 6)[lod])
        section(m, tx, ty, [(top + 0.35, 1.30), (top + 2.35, 1.30)], mat,
                (10, 8, 6)[lod])
        section(m, tx, ty, [(top + 1.30, 1.34), (top + 1.52, 1.34)], trim,
                (10, 8, 6)[lod])
        section(m, tx, ty, [(top + 2.35, 1.42), (top + 2.70, 1.10),
                            (top + 3.30, 0.24)], trim, (10, 8, 6)[lod])
        if lod == 0:
            f = face(tx + 1.28*math.cos(a + math.pi), ty + 1.28*math.sin(a + math.pi),
                     0, math.cos(a + math.pi), math.sin(a + math.pi))
            _window(m, f, 0.0, top + 0.75, 0.34, 1.05, void, trim, lod)


def _casemate(m, x, y, length, width, ang, z, height, mat, roof, trim, void,
              lod, *, court=1, arches=4, roof_rise=1.9):
    """Vaulted casemate barracks: battered plinth, arcade, windows, tile roof."""
    co, si = math.cos(ang), math.sin(ang)
    _obox(m, x, y, z - 2.4, length + 0.9, width + 0.9, 1.1, ang, trim)
    _obox(m, x, y, z - 1.5, length, width, height + 1.5, ang, mat)
    _obox(m, x, y, z + height - 0.55, length + 0.55, width + 0.55, 0.55, ang, trim)
    _hip(m, x, y, z + height, length, width, ang, roof_rise, roof)
    if lod < 2:
        # arcaded casemate front toward the court
        nx, ny = -si*court, co*court
        cx, cy = x + nx*(width/2), y + ny*(width/2)
        f = face(cx, cy, 0, nx, ny)
        span = length - 2.0
        for i in range(arches):
            u = span*((i + 0.5)/arches - 0.5)
            aw = min(2.5, span/arches - 0.9)
            _arch(m, f, u, z + 0.15, aw, 3.1, void, trim, lod, sill=1)
            if lod == 0:
                _window(m, f, u, z + height - 2.5, 1.05, 1.55, void, trim, lod)
        # rear elevation windows
        g = face(x - nx*(width/2), y - ny*(width/2), 0, -nx, -ny)
        for i in range(max(2, arches - 1)):
            u = span*((i + 0.5)/max(2, arches - 1) - 0.5)
            for zz in (z + 1.1, z + height - 2.5):
                _window(m, g, u, zz, 0.95, 1.5, void, trim, lod)
    if lod == 0:
        for cx in (-length*0.30, length*0.30):
            px = x + co*cx - si*(width*0.28)
            py = y + si*cx + co*(width*0.28)
            _obox(m, px, py, z + height + roof_rise*0.35, 0.85, 0.85, 2.4, ang,
                  trim)
            _obox(m, px, py, z + height + roof_rise*0.35 + 2.4, 1.12, 1.12, 0.24,
                  ang, trim)


def _chapel(m, x, y, length, width, ang, z, mat, roof, trim, void, lod,
            *, apex=11.5):
    co, si = math.cos(ang), math.sin(ang)
    _obox(m, x, y, z - 2.0, length + 0.8, width + 0.8, 0.9, ang, trim)
    _obox(m, x, y, z - 1.2, length, width, 7.4, ang, mat)
    _obox(m, x, y, z + 6.0, length + 0.5, width + 0.5, 0.5, ang, trim)
    _hip(m, x, y, z + 6.5, length, width, ang, 2.3, roof)
    # gabled west front with a stepped bell gable reaching the model envelope
    fx, fy = x - co*(length/2 + 0.2), y - si*(length/2 + 0.2)
    f = face(fx, fy, 0, -co, -si)
    if lod < 2:
        _arch(m, f, 0.0, z + 0.2, 1.5, 2.9, void, trim, lod, sill=1)
        _window(m, f, 0.0, z + 3.9, 1.0, 1.7, void, trim, lod)
        # stepped bell gable (clocher a peigne): four stages above the ridge
        base = z + 5.4
        stages = ((width*0.62, z + 9.2), (width*0.50, z + 11.2),
                  (width*0.36, z + 13.2), (width*0.22, apex))
        low = base
        for w, top in stages:
            _obox(m, fx, fy, low, w, 0.85, top - low, ang + math.pi/2, mat)
            _obox(m, fx, fy, top - 0.28, w + 0.30, 1.05, 0.28,
                  ang + math.pi/2, trim)
            if lod == 0 and top - low > 1.4:
                g = face(fx - co*0.45, fy - si*0.45, 0, -co, -si)
                _arch(m, g, 0.0, low + 0.35, min(1.0, w*0.5),
                      (top - low) - 0.7, void, trim, lod)
            low = top
    # apse at the east end
    ax, ay = x + co*(length/2), y + si*(length/2)
    section(m, ax, ay, [(z - 1.0, width*0.55), (z + 3.0, width*0.52),
                        (z + 6.2, width*0.40)], mat, (10, 7, 5)[lod])
    section(m, ax, ay, [(z + 6.2, width*0.44), (z + 7.5, 0.12)], roof,
            (10, 7, 5)[lod])


def _magazine(m, x, y, length, width, ang, z, height, mat, dark, trim, lod):
    """Thick-walled powder magazine with a barrel-vaulted stone roof."""
    _obox(m, x, y, z - 2.0, length + 1.0, width + 1.0, 1.0, ang, trim)
    _obox(m, x, y, z - 1.0, length, width, height + 1.0, ang, mat)
    co, si = math.cos(ang), math.sin(ang)
    n = (8, 5, 3)[lod]
    rise = width*0.52
    a = (x - co*length/2, y - si*length/2, z - 1.0)
    b = (x + co*length/2, y + si*length/2, z - 1.0)
    profile = [(0.0, 0.0)]
    profile += [(width/2 - (width/2)*math.cos(math.pi*i/n),
                 height + 1.1 + rise*math.sin(math.pi*i/n))
                for i in range(n + 1)]
    profile += [(width, 0.0)]
    _extrude(m, a, b, profile, dark)
    if lod < 2:
        f = face(x - si*(width/2), y + co*(width/2), 0, -si, co)
        _window(m, f, 0.0, z + 0.9, 1.0, 1.2, dark, trim, lod)
        g = face(x + si*(width/2), y - co*(width/2), 0, si, -co)
        _window(m, g, 0.0, z + 0.9, 1.0, 1.2, dark, trim, lod)


def _retaining(m, a, b, z_top, height, mat, trim, lod):
    """Terrace retaining wall between two plan points at a given crest."""
    (ux, uy), (nx, ny), ln = _seg((a[0], a[1], 0), (b[0], b[1], 0))
    if ln < 1.0:
        return
    _extrude(m, (a[0], a[1], z_top), (b[0], b[1], z_top),
             [(0.0, -height), (0.0, 0.0), (0.55, 0.0), (0.55, 0.55),
              (1.3, 0.55), (1.3, -height)], mat)
    if lod == 0:
        m.beam((a[0], a[1], z_top + 0.55), (b[0], b[1], z_top + 0.55), 0.32,
               trim, depth=1.0)


def _stairs(m, x, y, ang, width, z0, z1, steps, mat, trim):
    co, si = math.cos(ang), math.sin(ang)
    run = 3.4
    for i in range(steps):
        t = (i + 0.5)/steps
        zz = z0 + (z1 - z0)*t
        px = x + co*run*(t - 0.5)
        py = y + si*run*(t - 0.5)
        _obox(m, px, py, zz - 0.30, run/steps + 0.08, width,
              zz - z0 + 0.42, ang, mat if i % 2 else trim)
    for s in (-1, 1):
        px = x - si*(width/2 + 0.3)*s
        py = y + co*(width/2 + 0.3)*s
        _obox(m, px, py, z0 - 1.0, run + 0.3, 0.62, (z1 - z0) + 1.8, ang, trim,
              top=(1.0, 0.74))


def build(m, lod):
    stone = material("FortNicolasPinkLimestone", (0.400, 0.315, 0.268), 0.92)
    stone_d = material("FortNicolasWeatheredStone", (0.318, 0.246, 0.210), 0.94)
    trim = material("FortNicolasDressedStone", (0.428, 0.372, 0.325), 0.89)
    roof = material("FortNicolasTileRoof", (0.355, 0.168, 0.112), 0.93)
    roof_d = material("FortNicolasDarkRoof", (0.112, 0.118, 0.118), 0.90)
    timber = material("FortNicolasTimber", (0.140, 0.095, 0.058), 0.85)
    void = material("FortNicolasWindow", (0.026, 0.026, 0.030), 0.96,
                    double_sided=True)
    earth = material("FortNicolasDitchEarth", (0.205, 0.180, 0.128), 0.97)

    # Hidden below-grade plan fill (below the lowest ring terrain).
    m.prism([(x, y, BASE) for x, y, _ in RING],
            [(x, y, BASE + 0.8) for x, y, _ in RING], stone_d)

    # ---- 1. Battered curtain revetment following the surveyed ring --------
    for i in range(len(RING)):
        a = RING[i]
        b = RING[(i + 1) % len(RING)]
        _extrude(m, a, b, CURTAIN, stone)
        _extrude(m, (a[0], a[1], a[2] - 0.02), (b[0], b[1], b[2] - 0.02),
                 [(0.0, -0.9), (0.0, 0.55), (0.16, 0.55), (0.16, -0.9)],
                 stone_d)
        _band(m, a, b, 1.35, 0.34, trim)
        _band(m, a, b, 3.35, 0.30, trim)
        if lod == 0:
            _band(m, a, b, 4.85, 0.14, stone_d)
        if lod < 2:
            _merlons(m, a, b, PARAPET_N, WALL_H + 0.12,
                     (2.55, 3.6)[lod], trim)
        ln = _seg(a, b)[2]
        if ln > 5.0:
            count = max(1, int(ln // 7.0))
            for k in range(count):
                u = ln*(k + 0.5)/count
                _embrasure(m, a, b, u, 2.25, 1.35, 1.25, void, trim)
        # dry-ditch apron just inside the wall foot
        (ux, uy), (nx, ny), _ = _seg(a, b)
        if ln > 2.0:
            inner = 4.8
            _quad(m, (a[0] + nx*inner, a[1] + ny*inner, a[2] + 0.02),
                  (b[0] + nx*inner, b[1] + ny*inner, b[2] + 0.02),
                  (b[0] + nx*(inner + 3.2), b[1] + ny*(inner + 3.2), b[2] + 0.02),
                  (a[0] + nx*(inner + 3.2), a[1] + ny*(inner + 3.2), a[2] + 0.02),
                  earth)

    # ---- 2. Corner bastions, demi-lunes and echauguettes ------------------
    for cx, cy, z, r, sides, h, turret in (
            (85.54, -26.13, -15.96, 12.0, 5, 9.0, True),
            (10.80, 85.65, -14.58, 12.0, 5, 9.0, True),
            (-85.53, -19.10, -16.09, 12.0, 5, 9.0, True),
            (-2.39, -85.65, -20.14, 12.0, 5, 9.0, True),
            (71.13, 27.14, -13.75, 9.0, 5, 8.0, True),
            (24.43, 55.16, -9.59, 9.0, 5, 8.0, False),
            (-78.56, 56.29, -13.14, 10.0, 5, 8.0, True),
            (-58.18, -54.74, -11.56, 9.0, 5, 8.0, False),
            (37.21, -79.05, -15.85, 9.0, 5, 8.0, False),
            (60.48, -49.66, -6.50, 9.0, 5, 8.0, True)):
        phase = math.atan2(cy, cx)
        _bastion(m, cx, cy, z, r, stone, trim, void, lod, sides=sides,
                 phase=phase - math.pi/sides, height=h, turret=turret)

    # ---- 3. North gatehouse and ditch bridge ------------------------------
    # The entrance is on the north front (ring point 10.80, 85.65).
    _obox(m, 10.8, 79.8, -16.5, 15.0, 11.0, 14.5, 0.0, stone, top=(0.94, 0.94))
    _obox(m, 10.8, 79.8, -16.5, 16.0, 12.0, 1.1, 0.0, trim)
    _obox(m, 10.8, 79.8, -3.4, 15.6, 11.6, 0.9, 0.0, trim)
    if lod < 2:
        f = face(10.8, 85.35, 0, 0, 1)
        _arch(m, f, 0.0, -15.4, 4.2, 6.4, void, trim, lod)
        for u in (-4.6, 4.6):
            _window(m, f, u, -9.0, 1.05, 1.6, void, trim, lod)
        for i in range(6):
            _obox(m, 4.2 + i*2.6, 85.42, -3.9, 1.2, 1.0, 0.9, 0.0, trim)
        # three-arch bridge across the ditch, inward from the gate
        for i, bx in enumerate((-5.0, 0.0, 5.0)):
            _arch(m, face(bx, 75.2, 0, 0, 1), 0.0, -16.2, 3.2, 3.6,
                  void, trim, lod)
        _obox(m, 10.8, 73.4, -12.9, 17.0, 6.0, 0.8, 0.0, stone)
        for s in (-1, 1):
            _obox(m, 10.8 + s*8.0, 73.4, -12.9, 0.7, 6.0, 1.15, 0.0, trim)

    # ---- 4. Haut Fort interior: terraces, casemates, chapel, magazine -----
    _retaining(m, (-30.0, -30.0, 0), (14.0, -34.0, 0), -0.9, 5.0, stone_d,
               trim, lod)
    _retaining(m, (14.0, -34.0, 0), (30.0, -4.0, 0), -0.9, 5.0, stone_d,
               trim, lod)
    _retaining(m, (-58.0, 4.0, 0), (-32.0, -28.0, 0), -2.4, 4.4, stone_d,
               trim, lod)
    if lod < 2:
        _stairs(m, 2.0, -36.0, math.radians(90), 3.2, -4.6, -0.8, 9, stone,
                trim)

    _casemate(m, -6.0, -8.0, 34.0, 10.0, math.radians(8), -2.2, 9.0,
              stone, roof, trim, void, lod, court=1, arches=5)
    _casemate(m, 20.0, 4.0, 26.0, 9.0, math.radians(98), -2.0, 8.0,
              stone, roof, trim, void, lod, court=-1, arches=4)
    _casemate(m, -22.0, 18.0, 24.0, 9.0, math.radians(8), -3.5, 7.0,
              stone, roof, trim, void, lod, court=1, arches=4)
    _casemate(m, -38.0, 22.0, 20.0, 8.0, math.radians(98), -5.2, 6.4,
              stone, roof, trim, void, lod, court=-1, arches=3)
    _chapel(m, -7.0, 21.5, 13.0, 7.0, math.radians(90), -3.0, stone, roof,
            trim, void, lod)
    _magazine(m, 12.0, -23.0, 10.0, 7.0, math.radians(8), -4.0, 2.6, stone,
              roof_d, trim, lod)
    # paved upper court
    if lod < 2:
        _quad(m, (-26.0, -26.0, 0.04), (8.0, -29.0, 0.04),
              (11.0, -3.0, 0.04), (-23.0, 0.0, 0.04), stone_d)

    # ---- 5. Bas Fort: stepped casemates toward the harbour ----------------
    _casemate(m, 67.0, -17.0, 24.0, 8.0, math.radians(8), -11.0, 7.0,
              stone, roof, trim, void, lod, court=-1, arches=4)
    _casemate(m, 62.0, -38.0, 20.0, 8.0, math.radians(98), -10.0, 6.5,
              stone, roof, trim, void, lod, court=1, arches=3)
    _casemate(m, 0.0, -55.0, 26.0, 9.0, math.radians(8), -9.0, 7.0,
              stone, roof, trim, void, lod, court=1, arches=4)
    _casemate(m, -40.0, -55.0, 22.0, 8.0, math.radians(98), -12.0, 6.5,
              stone, roof, trim, void, lod, court=-1, arches=3)
    _magazine(m, -20.0, -48.0, 9.0, 6.0, math.radians(98), -11.0, 2.2, stone,
              roof_d, trim, lod)
    # low Vauban outworks along the seaward (south-east) front, inside the ring
    if lod < 2:
        for x0, y0, x1, y1 in ((30.0, -66.0, 44.0, -72.0),
                               (45.0, -72.0, 62.0, -79.0)):
            _extrude(m, (x0, y0, -13.5), (x1, y1, -13.5),
                     [(0.0, -2.6), (0.0, 1.6), (0.9, 1.9), (2.0, 1.9),
                      (2.0, -2.6)], stone)
            if lod == 0:
                _merlons(m, (x0, y0, -13.5), (x1, y1, -13.5), 0.9, 1.9, 2.6,
                         trim)
    if lod == 0:
        for i in range(4):
            _obox(m, 34.0 + i*6.0, -69.8, -11.6, 1.1, 0.9, 1.0, 0.05, trim)


if __name__ == "__main__":
    export("fort-saint-nicolas-marseille", SIZE, build, grade=(0.0, 0.0))
