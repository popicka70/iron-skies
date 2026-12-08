"""Arenes de Nimes — June 1944 (spec 0010, provence-1944).

The pinned PACA extract maps the amphitheatre as way/157160090
(historic=amphitheatre, leisure=stadium, Q179656): a 134.66 x 103.94 m oriented
envelope at 235.9809 deg (the real ellipse is 133 x 101 m).  The Roman
amphitheatre of Nemausus, built c. 70 AD, has two arcaded storeys, about 60
arches per level, 21 m high and seating 24,000.  It was cleared and restored in
the 19th century and was a bullring in 1944; it is intact.

Frame: model_placement's oriented-envelope frame, origin = envelope centre,
+X bearing 235.9809 deg.  The two-tier arcade fills the OSM ellipse, with the
stepped cavea and the arena floor inside.  The 30 m tile set samples 45.6-51.1
m over the footprint (46.3 m at the centre); the model base is at 0 and the
arena floor 3.5 m below, matching the real sunken arena.

Round 11 (model-only polish, wave 21A): the two-tier 60-bay facade is rebuilt
with deep recessed round-arched openings behind a dark ambulatory, projecting
Tuscan/Doric engaged columns with bases and capitals, moulded entablature
string-courses and attic console blocks, and a warmer golden Nimes ashlar; the
cavea gains stepped seating with worn nosings, radial stairways, deep
vomitoria portals and a podium wall around the arena, at the craft level of the
Arena di Verona.

Run:
  flock /tmp/iron-skies-blender.lock blender -b --threads 6 --python-exit-code 1 \
      --python tools/blender/landmarks/build_arenes_de_nimes.py
"""
from __future__ import annotations

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from landmark_mesh import export, material

SIZE = (134.66, 103.94)
A = SIZE[0] / 2          # 67.33
B = SIZE[1] / 2          # 51.97
DEPTH = 2.6
WALL_H = 21.8
ATTIC = 0.9
BAYS = 60
CAVEA_IN = (26.0, 23.0)
BASE = -4.0


def _pt(a, b, ang, z=0.0):
    return (a * math.cos(ang), b * math.sin(ang), z)


def _sector(m, ao, bo, ai, bi, a0, a1, z0, z1, mat):
    """Solid curved wedge between two ellipses and two angles (CCW plan)."""
    lo = [
        (ao * math.cos(a0), bo * math.sin(a0), z0),
        (ao * math.cos(a1), bo * math.sin(a1), z0),
        (ai * math.cos(a1), bi * math.sin(a1), z0),
        (ai * math.cos(a0), bi * math.sin(a0), z0),
    ]
    hi = [(x, y, z1) for x, y, _ in lo]
    m.prism(lo, hi, mat)


def _annulus(m, a0, b0, z0, a1, b1, z1, segs, mat, *, smooth=False):
    """Single elliptical ring surface from (a0,b0,z0) to (a1,b1,z1)."""
    start = len(m.verts)
    for i in range(segs):
        ang = math.tau * i / segs
        m.verts.append(_pt(a0, b0, ang, z0))
    for i in range(segs):
        ang = math.tau * i / segs
        m.verts.append(_pt(a1, b1, ang, z1))
    faces = []
    for i in range(segs):
        j = (i + 1) % segs
        faces.append((i, j, segs + j, segs + i))
    m.add_faces(start, faces, mat, smooth=smooth)


def _shell(m, a_in, b_in, a_out, b_out, z_bot, z_top, segs, mat):
    """Thick closed hollow elliptical wall (outer, inner, top and bottom caps)."""
    _annulus(m, a_out, b_out, z_bot, a_out, b_out, z_top, segs, mat)
    _annulus(m, a_in, b_in, z_top, a_in, b_in, z_bot, segs, mat)
    _annulus(m, a_out, b_out, z_top, a_in, b_in, z_top, segs, mat)
    _annulus(m, a_in, b_in, z_bot, a_out, b_out, z_bot, segs, mat)


def _arch_panel(m, a0, a1, zb0, zb1, z_top, ao, bo, ai, bi, mat):
    """A wall wedge whose lower edge follows the arch intrados."""
    lo = [
        (ao * math.cos(a0), bo * math.sin(a0), zb0),
        (ao * math.cos(a1), bo * math.sin(a1), zb1),
        (ai * math.cos(a1), bi * math.sin(a1), zb1),
        (ai * math.cos(a0), bi * math.sin(a0), zb0),
    ]
    hi = [(x, y, z_top) for x, y, _ in lo]
    m.prism(lo, hi, mat)


def _column(m, cx, cy, r, z0, z1, sides, mat):
    lo = [(cx + r * math.cos(math.tau * i / sides),
           cy + r * math.sin(math.tau * i / sides), z0) for i in range(sides)]
    hi = [(x, y, z1) for x, y, _ in lo]
    m.prism(lo, hi, mat)


def _cavea_surface(t):
    aa = CAVEA_IN[0] + (A - DEPTH - 0.3 - CAVEA_IN[0]) * t
    bb = CAVEA_IN[1] + (B - DEPTH - 0.3 - CAVEA_IN[1]) * t
    zz = 0.55 + 17.45 * t
    return aa, bb, zz


def _cavea_frame(t, ang):
    aa, bb, zz = _cavea_surface(t)
    c, s = math.cos(ang), math.sin(ang)
    p = (aa * c, bb * s, zz)
    u = (-aa * s, bb * c, 0.0)
    lu = math.hypot(u[0], u[1])
    u = (u[0] / lu, u[1] / lu, 0.0)
    da = (A - DEPTH - 0.3 - CAVEA_IN[0])
    db = (B - DEPTH - 0.3 - CAVEA_IN[1])
    v = (da * c, db * s, 17.45)
    lv = math.sqrt(v[0] ** 2 + v[1] ** 2 + v[2] ** 2)
    v = (v[0] / lv, v[1] / lv, v[2] / lv)
    n = (v[1] * u[2] - v[2] * u[1], v[2] * u[0] - v[0] * u[2],
         v[0] * u[1] - v[1] * u[0])
    return p, u, v, n


def _panel(m, origin, u, v, n, poly, d0, d1, mat):
    def pt(pu, pv, dd):
        return (origin[0] + u[0] * pu + v[0] * pv + n[0] * dd,
                origin[1] + u[1] * pu + v[1] * pv + n[1] * dd,
                origin[2] + u[2] * pu + v[2] * pv + n[2] * dd)
    m.prism([pt(pu, pv, d1) for pu, pv in poly],
            [pt(pu, pv, d0) for pu, pv in poly], mat)


def _arch_outline(w, hs, segs=5):
    pts = [(-w / 2, 0.0), (w / 2, 0.0), (w / 2, hs)]
    for i in range(1, segs):
        a = math.pi * i / segs
        pts.append((w / 2 * math.cos(a), hs + w / 2 * math.sin(a)))
    pts += [(-w / 2, hs)]
    return pts


def _arch_band(w, hs, thick, segs=5):
    r, rr = w / 2, w / 2 + thick
    pts = [(r * math.cos(math.pi * i / segs),
            hs + r * math.sin(math.pi * i / segs)) for i in range(segs + 1)]
    pts += [(rr * math.cos(math.pi * i / segs),
             hs + rr * math.sin(math.pi * i / segs))
            for i in range(segs, -1, -1)]
    return list(reversed(pts))


def _vomitorium(m, ang, mat_wall, mat_trim, mat_dark, lod):
    """Deep round-headed portal on the seating slope with jambs and archivolts."""
    origin, u, v, n = _cavea_frame(0.52, ang)
    _panel(m, origin, u, v, n,
           [(-2.45, -0.45), (2.45, -0.45), (2.45, 4.35), (-2.45, 4.35)],
           0.0, 0.13, mat_wall)
    _panel(m, origin, u, v, n, _arch_outline(2.65, 2.25), 0.13, 0.16,
           mat_dark)
    for s in (-1, 1):
        _panel(m, origin, u, v, n,
               [(s * 1.32, 0.0), (s * 1.63, 0.0), (s * 1.63, 2.25),
                (s * 1.32, 2.25)], 0.13, 0.48, mat_trim)
    _panel(m, origin, u, v, n, _arch_band(2.65, 2.25, 0.22), 0.13, 0.44,
           mat_trim)
    _panel(m, origin, u, v, n,
           [(-1.75, -0.45), (1.75, -0.45), (1.75, 0.10), (-1.75, 0.10)],
           0.13, 0.42, mat_trim)
    if lod == 0:
        _panel(m, origin, u, v, n, _arch_band(2.65, 2.25, 0.46), 0.13, 0.28,
               mat_wall)
        _panel(m, origin, u, v, n,
               [(-0.17, 2.22), (0.17, 2.22), (0.22, 2.66),
                (0.0, 2.80), (-0.22, 2.66)], 0.13, 0.52, mat_trim)


def _facade(m, lod, wall, ashlar, trim, dark, shadow):
    if lod >= 2:
        _shell(m, A - DEPTH, B - DEPTH, A, B, 0.0, WALL_H, 48, wall)
        _shell(m, A - DEPTH, B - DEPTH, A + 0.25, B + 0.25,
               WALL_H - .35, WALL_H, 48, trim)
        _shell(m, A - DEPTH, B - DEPTH, A + 0.15, B + 0.15,
               WALL_H - .95, WALL_H - .55, 48, trim)
        _shell(m, A - DEPTH, B - DEPTH, A, B, WALL_H, WALL_H + ATTIC, 48,
               wall)
        _shell(m, A - DEPTH, B - DEPTH, A + 0.32, B + 0.32,
               WALL_H + ATTIC - .38, WALL_H + ATTIC, 48, trim)
        return

    n = BAYS if lod == 0 else 30
    dth = math.tau / n
    mean = (A + B) * 0.5
    pier = 0.95 / mean
    nseg = 3 if lod == 0 else 2
    storey_h = 10.4
    spring = storey_h * 0.52
    crown = storey_h * 0.80
    shadow_a, shadow_b = A - 2.25, B - 2.25
    # dark ambulatory wall seen through the arcade openings
    _shell(m, shadow_a - .2, shadow_b - .2, shadow_a, shadow_b, 0.0,
           WALL_H * 0.94, 72 if lod == 0 else 36, shadow)

    for s in range(2):
        z0 = s * storey_h
        z1 = (s + 1) * storey_h
        zs = z0 + spring
        zc = z0 + crown
        for i in range(n):
            a0 = i * dth
            a1 = (i + 1) * dth
            # pier between two bays
            _sector(m, A, B, A - DEPTH, B - DEPTH,
                    a0 - pier, a0 + pier, 0.0, WALL_H, wall)
            op0, op1 = a0 + pier, a1 - pier
            for k in range(nseg):
                u0, u1 = k / nseg, (k + 1) / nseg
                aa0 = op0 + (op1 - op0) * u0
                aa1 = op0 + (op1 - op0) * u1
                zb0 = zs + (zc - zs) * math.sin(math.pi * u0)
                zb1 = zs + (zc - zs) * math.sin(math.pi * u1)
                _arch_panel(m, aa0, aa1, zb0, zb1, z1, A, B,
                            A - DEPTH, B - DEPTH, wall)
                if lod == 0:
                    # pale voussoir ring on the outer face
                    _arch_panel(m, aa0, aa1, zb0, zb1, min(z1, zb1 + .42),
                                A + .06, B + .06, A - .55, B - .55, trim)
            # keystone
            mid = (op0 + op1) * .5
            _sector(m, A + .10, B + .10, A - .7, B - .7,
                    mid - .6 / mean, mid + .6 / mean, zc - .1, zc + .55,
                    trim)
            # engaged Tuscan/Doric column on the pier
            ang = a0
            px, py, _ = _pt(A, B, ang)
            nx, ny = math.cos(ang) / A, math.sin(ang) / B
            ln = math.hypot(nx, ny)
            px += nx / ln * .10
            py += ny / ln * .10
            sides = 6 if lod == 0 else 4
            _column(m, px, py, .34, z0 + .30, z1 - .85, sides, trim)
            # base and capital blocks
            m.block(px, py, z0 + .05, .92, .92, .34, trim)
            m.block(px, py, z1 - .90, .96, .96, .40, trim)
        # entablature at the storey line
        if s == 0:
            _shell(m, A - DEPTH, B - DEPTH, A + .10, B + .10,
                   z1 - .10, z1 + .28, 72 if lod == 0 else 36, trim)
            _shell(m, A - DEPTH, B - DEPTH, A + .20, B + .20,
                   z1 + .28, z1 + .58, 72 if lod == 0 else 36, ashlar)

    # main top entablature and attic
    _shell(m, A - DEPTH, B - DEPTH, A + .12, B + .12,
           WALL_H - .45, WALL_H - .05, 72 if lod == 0 else 36, trim)
    _shell(m, A - DEPTH, B - DEPTH, A + .24, B + .24,
           WALL_H - .05, WALL_H + .35, 72 if lod == 0 else 36, trim)
    _shell(m, A - DEPTH, B - DEPTH, A, B, WALL_H + .35,
           WALL_H + ATTIC - .35, 72 if lod == 0 else 36, wall)
    # attic console blocks above every second pier
    if lod == 0:
        for i in range(0, n, 2):
            a = i * dth
            _sector(m, A + .34, B + .34, A, B, a - .55 / mean,
                    a + .55 / mean, WALL_H + .42, WALL_H + ATTIC - .5, trim)
    _shell(m, A - DEPTH, B - DEPTH, A + .30, B + .30,
           WALL_H + ATTIC - .35, WALL_H + ATTIC, 72 if lod == 0 else 36, trim)


def _cavea(m, lod, cavea, riser, stair, trim, sand, wall, dark):
    steps = 14 if lod == 0 else (8 if lod == 1 else 4)
    segs = 72 if lod == 0 else 48
    r_in = (CAVEA_IN[0], CAVEA_IN[1], 0.55)
    r_out = (A - DEPTH, B - DEPTH, 18.0)
    rings = []
    for k in range(steps + 1):
        t = k / steps
        rings.append((r_in[0] + (r_out[0] - r_in[0]) * t,
                      r_in[1] + (r_out[1] - r_in[1]) * t,
                      r_in[2] + (r_out[2] - r_in[2]) * t))
    for k in range(1, steps + 1):
        aa0, bb0, z0 = rings[k - 1]
        aa1, bb1, z1 = rings[k]
        # tread and its inner riser
        _annulus(m, aa1, bb1, z1, aa0, bb0, z1, segs, cavea)
        _annulus(m, aa0, bb0, z1, aa0, bb0, z0, segs, riser)
        if lod == 0:
            nose = .24
            _annulus(m, aa0 + nose, bb0 + nose * B / A, z1 + .02,
                     aa0, bb0, z1 + .02, segs, trim)
    # radial stair flights dividing the cavea into cunei
    if lod < 2:
        n_stair = 12 if lod == 0 else 6
        da = .58 / ((CAVEA_IN[0] + r_out[0]) * .5)
        for s in range(n_stair):
            ang = math.tau * (s + .5) / n_stair
            a0, a1 = ang - da, ang + da
            for k in range(1, steps + 1):
                aa0, bb0, z0 = rings[k - 1]
                aa1, bb1, z1 = rings[k]
                _sector(m, aa1, bb1, aa0, bb0, a0, a1, z1 + .015,
                        z1 + .09, stair)

    # vomitoria portals on the upper seating
    if lod < 2:
        n_vom = 8 if lod == 0 else 4
        for i in range(n_vom):
            _vomitorium(m, math.tau * (i + .5) / n_vom, wall, trim, dark, lod)

    # podium wall around the arena, with dark gates and a moulded coping
    _shell(m, CAVEA_IN[0], CAVEA_IN[1], CAVEA_IN[0] + .55,
           CAVEA_IN[1] + .55, -3.5, 0.55, segs, wall)
    _shell(m, CAVEA_IN[0] - .05, CAVEA_IN[1] - .05,
           CAVEA_IN[0] + .15, CAVEA_IN[1] + .15, 0.55, 0.80, segs, trim)
    if lod < 2:
        for i in range(8):
            a = math.tau * i / 8
            half = .95 / ((CAVEA_IN[0] + CAVEA_IN[1]) * .5)
            _sector(m, CAVEA_IN[0] + .56, CAVEA_IN[1] + .56,
                    CAVEA_IN[0] + .50, CAVEA_IN[1] + .50,
                    a - half, a + half, -3.15, -0.75, dark)
            _sector(m, CAVEA_IN[0] + .58, CAVEA_IN[1] + .58,
                    CAVEA_IN[0] + .54, CAVEA_IN[1] + .54,
                    a - half - .10, a - half, -3.15, -0.55, trim)
            _sector(m, CAVEA_IN[0] + .58, CAVEA_IN[1] + .58,
                    CAVEA_IN[0] + .54, CAVEA_IN[1] + .54,
                    a + half, a + half + .10, -3.15, -0.55, trim)
    # arena floor and perimeter footings
    floor_pts = [(CAVEA_IN[0] * math.cos(math.tau * i / segs),
                  CAVEA_IN[1] * math.sin(math.tau * i / segs), -3.5)
                 for i in range(segs)]
    base_pts = [(x, y, -3.8) for x, y, _ in floor_pts]
    m.prism(base_pts, floor_pts, sand)
    _shell(m, A - DEPTH - .1, B - DEPTH - .1, A, B, BASE, 0.0, segs, wall)


def build(m, lod):
    wall = material("Nimes golden limestone", (.340, .258, .132), .92)
    ashlar = material("Nimes ashlar facing", (.305, .232, .118), .93)
    trim = material("Nimes pale dressings", (.430, .338, .192), .90)
    cavea = material("Nimes cavea seating", (.275, .210, .112), .93)
    riser = material("Nimes cavea risers", (.128, .100, .062), .95)
    stair = material("Nimes radial stairs", (.215, .166, .092), .94)
    sand = material("1944 arena sand", (.310, .250, .152), .97)
    dark = material("Nimes arch shadow", (.030, .028, .025), .98)
    shadow = material("Nimes ambulatory shadow", (.070, .060, .044), .97)
    _facade(m, lod, wall, ashlar, trim, dark, shadow)
    _cavea(m, lod, cavea, riser, stair, trim, sand, wall, dark)


if __name__ == "__main__":
    export("arenes-de-nimes", SIZE, build, grade=(0.0, 0.0))
