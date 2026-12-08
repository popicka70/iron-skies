"""St Mark's Church (Crkva sv. Marka), Zagreb — mid-1944 state (spec 0010, yugoslavia-nw-1944).

13th-15th century Gothic three-nave hall church in Zagreb's Upper Town (Gornji
Grad), restored 1876-1882 by Friedrich von Schmidt and Hermann Bollé with its
iconic steep polychromatic glazed ceramic tile roof (geometric red-white-blue
checkerboard pattern and two bold coloured coat-of-arms colour patches — kept
strictly as coloured tile patterns with no regime emblems) and 1725/1841 NE
Baroque bell tower topped by a dark patinated copper onion-and-lantern spire.
Published dimensions: ~35 m body length (~41.2 m overall incl. apse/buttresses),
~16-20 m hall width, bell tower apex ~44.5 m.

Mid-1944 state: standing intact on St Mark's Square in Zagreb's Upper Town; plain
architectural exterior with no flags, banners or regime insignia.

OSM anchor: way/734790615 in croatia-261204.osm.pbf (899.9 m2, oriented envelope
41.212 x 29.241 m, long edge bearing 81.8564 deg; +X ENE toward the polygonal
choir apse, -X WSW west facade, +Y NNW NE bell tower way/1583849504, -Y SSE
south Gothic portal). Height source: europe-30m-tiles-1944 (centre 163.52 m MSL,
ring 162.46..165.18 m, 2.72 m span). Deep stone plinth footings; Grade at
the south Gothic portal.

Wave 29A (model-only): the glazed roof becomes a true 3D diamond-tile field with
stepped red/white/blue courses, raised abstract shield borders and ridge tiles;
the south portal is carved as a deep recess with nested Flamboyant archivolts,
colonnettes and empty niche canopies; the Gothic windows gain stone mullions and
tracery; the flanks get two-stage stepped buttresses with weathered caps; and the
NE bell tower gains corner pilasters, belt courses, recessed louvered belfry
arches, framed clock dials, a balustrade and a ribbed onion cupola with lantern.
The -8.0 m foundation skirt seats the whole church on the sloping ring.
"""
from __future__ import annotations

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from landmark_mesh import export, material

SIZE = (41.212, 29.241)
BASE = -8.0


def _box(m, x0: float, x1: float, y0: float, y1: float, z0: float, z1: float, mat):
    m.block(0.5 * (x0 + x1), 0.5 * (y0 + y1), z0, x1 - x0, y1 - y0, z1 - z0, mat)


def _poly(m, pts, z0: float, z1: float, mat):
    m.prism([(x, y, z0) for x, y in pts], [(x, y, z1) for x, y in pts], mat)


def _ccw(ring):
    area = 0.0
    for (u0, z0), (u1, z1) in zip(ring, ring[1:] + ring[:1]):
        area += u0 * z1 - u1 * z0
    return ring if area > 0.0 else list(reversed(ring))


def _extrude(m, frame, ring, d0, d1, mat):
    ring = _ccw(list(ring))
    m.prism([frame(u, z, d0) for u, z in ring],
            [frame(u, z, d1) for u, z in ring], mat)


def _revolve(m, cx: float, cy: float, levels, sides: int, mat, *, smooth: bool = False):
    rings = [
        [(cx + r * math.cos(i * math.tau / sides),
          cy + r * math.sin(i * math.tau / sides), z)
         for i in range(sides)]
        for z, r in levels
    ]
    top = tuple(range((len(rings) - 1) * sides, len(rings) * sides))
    faces = [tuple(reversed(range(sides))), top]
    for k in range(len(rings) - 1):
        for i in range(sides):
            j = (i + 1) % sides
            faces.append((k * sides + i, k * sides + j, (k + 1) * sides + j, (k + 1) * sides + i))
    s = len(m.verts)
    m.verts.extend(p for ring in rings for p in ring)
    m.add_faces(s, faces, mat, smooth=smooth)


# ---------------- facade helpers (u along the wall, d outward) ----------------

def _frame(cx, cy, nx, ny):
    tx, ty = -ny, nx

    def f(u, z, d=0.0):
        return (cx + tx * u + nx * d, cy + ty * u + ny * d, z)

    return f


def _round_outline(u0, z0, w, h, segs):
    half = w * 0.5
    spring = z0 + h - half
    pts = [(u0 - half, z0), (u0 - half, spring)]
    for i in range(1, segs):
        a = math.pi - math.pi * i / segs
        pts.append((u0 + half * math.cos(a), spring + half * math.sin(a)))
    pts += [(u0 + half, spring), (u0 + half, z0)]
    return pts


def _pointed_outline(u0, z0, w, h, segs):
    half = w * 0.5
    spring = z0 + h * 0.63
    pts = [(u0 - half, z0), (u0 - half, spring)]
    for i in range(1, segs):
        a = math.pi - (math.pi / 3.0) * i / segs
        pts.append((u0 + 2.0 * half * math.cos(a) + half, spring + 2.0 * half * math.sin(a)))
    pts.append((u0, spring + 1.7320508 * half))
    for i in range(1, segs):
        a = (math.pi / 3.0) * (1.0 - i / segs)
        pts.append((u0 + 2.0 * half * math.cos(a) - half, spring + 2.0 * half * math.sin(a)))
    pts += [(u0 + half, spring), (u0 + half, z0)]
    return pts


def _arch_band(m, frame, u0, z0, w, h, band, d0, d1, mat, kind="pointed", segs=6):
    outline = _pointed_outline if kind == "pointed" else _round_outline
    outer = outline(u0, z0, w, h, segs)
    inner = outline(u0, z0, w - 2.0 * band, h - band, segs)
    _extrude(m, frame, outer + list(reversed(inner)), d0, d1, mat)


def _circle(m, frame, u0, z0, r, mat, segs, d):
    pts = [(u0 + r * math.cos(math.tau * i / segs),
            z0 + r * math.sin(math.tau * i / segs)) for i in range(segs)]
    m.add([frame(u, z, d) for u, z in pts], [tuple(range(segs))], mat)


def _gothic_window(m, cx, cy, z0, w, h, nx, ny, void, stone, lod, *,
                   mullion=True, tracery=True, louvers=0, recess=0.0, depth=1.0):
    """Pointed window on a wall with outward normal (nx, ny)."""
    frame = _frame(cx, cy, nx, ny)
    outline = _pointed_outline(0.0, z0, w, h, 6 if lod == 0 else 4)
    m.add([frame(u, z, 0.035 * depth + recess) for u, z in outline],
          [tuple(range(len(outline)))], void)
    if lod > 1:
        return
    _arch_band(m, frame, 0.0, z0, w, h, 0.19, 0.0, 0.16 * depth, stone, "pointed",
               6 if lod == 0 else 4)
    half = w * 0.5
    spring = z0 + h * 0.63
    for s in (-1, 1):
        uu = s * (half + 0.10)
        _extrude(m, frame, [(uu - 0.11, z0), (uu + 0.11, z0),
                            (uu + 0.11, spring), (uu - 0.11, spring)],
                 0.0, 0.20 * depth, stone)
    sill = [(-half - 0.14, z0 - 0.20), (half + 0.14, z0 - 0.20),
            (half + 0.14, z0), (-half - 0.14, z0)]
    _extrude(m, frame, sill, 0.0, 0.28 * depth, stone)
    if mullion:
        _extrude(m, frame, [(-0.09, z0), (0.09, z0), (0.09, spring + h * 0.05),
                            (-0.09, spring + h * 0.05)], 0.06 * depth,
                 0.24 * depth, stone)
    if tracery and lod == 0:
        r = min(0.52, w * 0.19)
        _circle(m, frame, 0.0, spring + h * 0.20, r + 0.12, stone, 10, 0.22 * depth)
        _circle(m, frame, 0.0, spring + h * 0.20, r, void, 10, 0.25 * depth)
    if louvers:
        for i in range(louvers):
            zz = z0 + 0.8 + (spring - z0 - 0.8) * i / max(1, louvers - 1)
            _extrude(m, frame, [(-half * 0.72, zz), (half * 0.72, zz),
                                (half * 0.72, zz + 0.10), (-half * 0.72, zz + 0.10)],
                     0.16 * depth, 0.30 * depth, stone)


def _niche(m, frame, u0, z0, w, h, void, stone, lod):
    _arch_band(m, frame, u0, z0, w, h, 0.16, -0.30, -0.02, stone, "pointed", 5)
    pts = _pointed_outline(u0, z0, w - 0.32, h - 0.30, 5)
    m.add([frame(u, z, -0.16) for u, z in pts],
          [tuple(range(len(pts)))], void)
    # empty carved canopy and finial above the niche (recessed into the wall)
    apex = z0 + h + 0.55
    gable = [(u0 - w * 0.62, z0 + h + 0.15), (u0 + w * 0.62, z0 + h + 0.15),
             (u0, apex)]
    m.prism([frame(u, z, -0.30) for u, z in gable],
            [frame(u, z, -0.02) for u, z in gable], stone)
    m.beam(frame(u0, apex, -0.16), frame(u0, apex + 0.55, -0.16), 0.14, stone, sides=4)


def _gable_x(m, x0: float, x1: float, y0: float, y1: float,
             z_eave: float, z_ridge: float, mat_roof, mat_gable):
    ym = 0.5 * (y0 + y1)
    verts = [
        (x0, y0, z_eave), (x0, y1, z_eave), (x0, ym, z_ridge),
        (x1, y0, z_eave), (x1, y1, z_eave), (x1, ym, z_ridge),
    ]
    s = len(m.verts)
    m.verts.extend(verts)
    m.add_faces(s, [(0, 2, 1), (3, 4, 5), (1, 4, 3, 0)], mat_gable)
    m.add_faces(s, [(0, 3, 5, 2), (2, 5, 4, 1)], mat_roof)


# ---------------- glazed-tile roof ----------------

def _slope_point(side, x0, y0, y1, z_eave, z_ridge, x, f, lift):
    half_y = 0.5 * (y1 - y0)
    rise = z_ridge - z_eave
    slen = math.hypot(half_y, rise)
    ny_s = rise / slen
    nz_s = half_y / slen
    ya = (y0 if side < 0 else y1) - side * (f * half_y)
    za = z_eave + f * rise
    return (x, ya + side * ny_s * lift, za + nz_s * lift)


def _slope_normal(side, y0, y1, z_eave, z_ridge):
    half_y = 0.5 * (y1 - y0)
    rise = z_ridge - z_eave
    slen = math.hypot(half_y, rise)
    return (0.0, side * rise / slen, half_y / slen)


def _tile_on_slope(m, side, geo, pts, lift0, lift1, mat):
    x0, x1, y0, y1, z_eave, z_ridge = geo
    base = [_slope_point(side, x0, y0, y1, z_eave, z_ridge, x, f, lift0)
            for x, f in pts]
    top = [_slope_point(side, x0, y0, y1, z_eave, z_ridge, x, f, lift1)
           for x, f in pts]
    nx, ny, nz = _slope_normal(side, y0, y1, z_eave, z_ridge)
    a = (top[1][0] - top[0][0], top[1][1] - top[0][1], top[1][2] - top[0][2])
    b = (top[2][0] - top[0][0], top[2][1] - top[0][1], top[2][2] - top[0][2])
    cx = a[1] * b[2] - a[2] * b[1]
    cy = a[2] * b[0] - a[0] * b[2]
    cz = a[0] * b[1] - a[1] * b[0]
    if cx * nx + cy * ny + cz * nz < 0.0:
        base.reverse()
        top.reverse()
    m.prism(base, top, mat)


def _strip_on_slope(m, side, geo, xa, xb, fa, fb, lift0, lift1, mat):
    pts = [(xa, fa), (xb, fa), (xb, fb), (xa, fb)]
    _tile_on_slope(m, side, geo, pts, lift0, lift1, mat)


def _shield_colour(mats, xc, fc, r, c, lod):
    # left abstract shield: chequered red/white over blue and gold quarters
    if -14.2 <= xc <= -6.2:
        if fc > 0.56:
            if xc < -10.2:
                return mats["tile_red"] if (r + c) % 2 == 0 else mats["tile_white"]
            return mats["tile_blue"] if (r + c) % 3 != 0 else mats["tile_gold"]
        return mats["tile_blue"] if r % 2 == 0 else mats["tile_red"]
    # right abstract shield: crimson ground with a stepped white geometric band
    if 0.42 <= fc <= 0.62 and -1.0 <= xc <= 4.2:
        return mats["tile_white"]
    if fc < 0.42 and -0.4 <= xc <= 3.6:
        return mats["tile_dark"] if (r + c) % 2 == 0 else mats["tile_white"]
    return mats["tile_red"]


def _build_patterned_nave_roof(m, x0: float, x1: float, y0: float, y1: float,
                               z_eave: float, z_ridge: float, mats, lod: int):
    """Iconic St Mark's steep glazed-tile roof: red/white/blue pattern + two coloured shield zones."""
    _gable_x(m, x0, x1, y0, y1, z_eave, z_ridge, mats["tile_dark"], mats["wall"])
    if lod == 2:
        ym = 0.5 * (y0 + y1)
        _gable_x(m, x0 + 0.1, x1 - 0.1, y0 - 0.05, y1 + 0.05, z_eave + 0.06,
                 z_ridge + 0.06, mats["tile_red"], mats["wall"])
        return

    geo = (x0, x1, y0, y1, z_eave, z_ridge)
    width = x1 - x0 - 1.4
    cols = 21 if lod == 0 else 12
    rows = 8 if lod == 0 else 5
    dx = width / cols
    f0, f1 = 0.075, 0.94
    df = (f1 - f0) / rows
    lift0 = 0.035 if lod == 0 else 0.05
    lift1 = 0.085 if lod == 0 else 0.075

    for side in (-1, 1):
        # dark-charcoal + gold + blue ornamental eaves courses
        _strip_on_slope(m, side, geo, x0 + 0.3, x1 - 0.3, 0.015, 0.045,
                        lift0, lift1 + 0.02, mats["tile_dark"])
        _strip_on_slope(m, side, geo, x0 + 0.3, x1 - 0.3, 0.045, 0.075,
                        lift0, lift1 + 0.02, mats["tile_gold"])
        _strip_on_slope(m, side, geo, x0 + 0.3, x1 - 0.3, 0.075, 0.105,
                        lift0, lift1 + 0.02, mats["tile_blue"])
        # diamond tile field
        for r in range(rows):
            fc = f0 + (r + 0.5) * df
            for c in range(cols):
                xc = x0 + 0.7 + (c + 0.5) * dx + (0.5 * dx if r % 2 else 0.0)
                if xc - dx * 0.5 < x0 + 0.45 or xc + dx * 0.5 > x1 - 0.45:
                    continue
                pts = [(xc, fc - df * 0.5), (xc + dx * 0.5, fc),
                       (xc, fc + df * 0.5), (xc - dx * 0.5, fc)]
                if side == -1 and 0.28 <= fc <= 0.84 and (
                        -14.2 <= xc <= -6.2 or -2.2 <= xc <= 5.4):
                    mat = _shield_colour(mats, xc, fc, r, c, lod)
                else:
                    k = (r + 2 * c) % 3
                    mat = (mats["tile_red"] if k == 0 else
                           mats["tile_blue"] if k == 1 else mats["tile_white"])
                _tile_on_slope(m, side, geo, pts, lift0, lift1, mat)
        # upper ridge accent course
        _strip_on_slope(m, side, geo, x0 + 0.3, x1 - 0.3, 0.94, 0.975,
                        lift0, lift1 + 0.03, mats["tile_red"])
        if lod == 0:
            # raised gold shield border courses (south slope)
            if side == -1:
                for xa, xb, fa, fb in ((-14.35, -6.05, 0.265, 0.30),
                                       (-14.35, -6.05, 0.82, 0.855),
                                       (-14.35, -14.05, 0.27, 0.85),
                                       (-6.35, -6.05, 0.27, 0.85),
                                       (-2.35, 5.55, 0.265, 0.30),
                                       (-2.35, 5.55, 0.82, 0.855),
                                       (-2.35, -2.05, 0.27, 0.85),
                                       (5.25, 5.55, 0.27, 0.85)):
                    _strip_on_slope(m, side, geo, xa, xb, fa, fb, 0.06, 0.15,
                                    mats["tile_gold"])
            # stepped ridge tiles along the apex
            ym = 0.5 * (y0 + y1)
            step = 0.72
            xx = x0 + 0.5
            i = 0
            while xx < x1 - 0.4:
                mat = (mats["tile_red"], mats["tile_white"], mats["tile_blue"])[i % 3]
                m.block(xx, ym, z_ridge - 0.12, step * 0.72, 0.56, 0.38, mat)
                xx += step
                i += 1

    # Raised stone coping parapets at the west & east gable ends.
    _gable_x(m, x0 - 0.15, x0 + 0.55, y0 - 0.1, y1 + 0.1, z_eave + 0.3, z_ridge + 0.65,
             mats["stone"], mats["wall"])
    _gable_x(m, x1 - 0.55, x1 + 0.15, y0 - 0.1, y1 + 0.1, z_eave + 0.3, z_ridge + 0.65,
             mats["stone"], mats["wall"])


# ---------------- NE bell tower ----------------

def _build_bell_tower(m, mats, lod: int):
    """NE Square Bell Tower (way/1583849504, x = 7.3..16.4, y = 4.65..14.5) with 1841 copper onion spire."""
    cx, cy = 11.85, 9.58
    hx, hy = 4.55, 4.90
    wall = mats["wall"]
    stone = mats["stone"]
    plinth = mats["plinth"]
    copper = mats["copper"]
    copper_rib = mats["copper_rib"]
    void = mats["void"]
    clock_red = mats["tile_red"]
    gold = mats["gold"]

    # Tower masonry shaft
    _box(m, cx - hx, cx + hx, cy - hy, cy + hy, BASE, 1.4, plinth)
    _box(m, cx - hx - 0.10, cx + hx + 0.10, cy - hy - 0.10, cy + hy + 0.10, 0.4, 1.5, stone)
    _box(m, cx - hx, cx + hx, cy - hy, cy + hy, 1.4, 27.6, wall)
    # Horizontal stone string courses & crowning cornice
    for hz in (9.2, 16.4, 23.6):
        _box(m, cx - hx - 0.10, cx + hx + 0.10, cy - hy - 0.10, cy + hy + 0.10, hz, hz + 0.45, stone)
    _box(m, cx - hx - 0.12, cx + hx + 0.12, cy - hy - 0.12, cy + hy + 0.12, 27.2, 28.1, stone)
    # Corner pilasters with bases and capitals (all four corners)
    if lod < 2:
        for sx in (-1, 1):
            for sy in (-1, 1):
                x0, x1 = sorted((cx + sx * (hx - 0.55), cx + sx * (hx + 0.06)))
                y0, y1 = sorted((cy + sy * (hy - 0.55), cy + sy * (hy + 0.06)))
                _box(m, x0, x1, y0, y1, 1.4, 26.9, stone)
                _box(m, x0 - 0.06, x1 + 0.06, y0 - 0.06, y1 + 0.06, 1.4, 2.2, stone)
                _box(m, x0 - 0.06, x1 + 0.06, y0 - 0.06, y1 + 0.06, 25.9, 26.9, stone)

    # Lower and mid arched windows on all four faces
    if lod < 2:
        faces = (((0, -1), (cx, cy - hy)), ((0, 1), (cx, cy + hy)),
                 ((-1, 0), (cx - hx, cy)), ((1, 0), (cx + hx, cy)))
        for (nx, ny), (px, py) in faces:
            _gothic_window(m, px, py, 10.6, 1.4, 2.8, nx, ny, void, stone, lod,
                           mullion=False, tracery=False, depth=0.45)
            _gothic_window(m, px, py, 17.6, 1.8, 2.6, nx, ny, void, stone, lod,
                           mullion=False, tracery=False, depth=0.45)
            # clock stage: stone-framed square with a red ground and a white dial
            if ny <= 0 or nx != 0:
                tx, ty = -ny, nx
                cw, ch = 1.55, 1.55
                zc = 21.85
                pts = [(-cw, zc - ch), (cw, zc - ch), (cw, zc + ch), (-cw, zc + ch)]
                _extrude(m, _frame(px, py, nx, ny), pts, 0.10, 0.34, stone)
                pts = [(-cw + 0.18, zc - ch + 0.18), (cw - 0.18, zc - ch + 0.18),
                       (cw - 0.18, zc + ch - 0.18), (-cw + 0.18, zc + ch - 0.18)]
                _extrude(m, _frame(px, py, nx, ny), pts, 0.34, 0.40, clock_red)
                frame = _frame(px, py, nx, ny)
                segs = 12 if lod == 0 else 8
                _circle(m, frame, 0.0, zc, 1.02, mats["tile_white"], segs, 0.43)
                _circle(m, frame, 0.0, zc, 0.90, mats["tile_white"], segs, 0.45)
                if lod == 0:
                    # hands and hour marks, in the dial plane
                    m.beam(frame(0.0, zc, 0.47), frame(0.0, zc + 0.72, 0.47), 0.10,
                           mats["tile_dark"], sides=4)
                    m.beam(frame(0.0, zc, 0.47), frame(0.58, zc - 0.28, 0.47), 0.09,
                           mats["tile_dark"], sides=4)
            # upper belfry: deep recessed louvered arch over a dark chamber
            _gothic_window(m, px, py, 23.9, 2.25, 3.6, nx, ny, void, stone, lod,
                           mullion=False, tracery=False, louvers=6 if lod == 0 else 3,
                           recess=0.0, depth=0.45)

    # Gallery balustrade round the tower top (z = 27.2..28.6)
    if lod < 2:
        for s, (nx, ny) in enumerate(((0, -1), (0, 1), (-1, 0), (1, 0))):
            tx, ty = -ny, nx
            span = hx if nx != 0 else hy
            for i in range(7 if lod == 0 else 4):
                u = -span + 0.20 + (2.0 * span - 0.40) * i / (6 if lod == 0 else 3)
                px = cx + nx * (hx + 0.04) + tx * u
                py = cy + ny * (hy + 0.04) + ty * u
                _box(m, px - 0.07, px + 0.07, py - 0.07, py + 0.07, 28.1, 28.85, stone)
            # top and bottom rails
            for z0, z1 in ((28.05, 28.25), (28.70, 28.95)):
                _box(m, cx + nx * (hx + 0.04) - (hx if nx == 0 else 0.06),
                     cx + nx * (hx + 0.04) + (hx if nx == 0 else 0.06),
                     cy + ny * (hy + 0.04) - (hy if ny == 0 else 0.06),
                     cy + ny * (hy + 0.04) + (hy if ny == 0 else 0.06), z0, z1, stone)

    # 1841 Baroque dark verdigris-copper bulbous dome + octagonal lantern + onion cap
    sides_b = (16, 12, 8)[lod]
    # low copper drum inside the gallery balustrade, then the bulbous dome
    _revolve(m, cx, cy, [
        (28.10, 4.30), (29.10, 4.22), (30.30, 3.78), (31.40, 3.20), (32.35, 2.35),
    ], sides_b, copper, smooth=True)
    _revolve(m, cx, cy, [(32.35, 2.25), (36.50, 2.15), (36.80, 2.45)], 8, copper,
             smooth=False)
    if lod < 2:
        # eight lantern colonnettes and their capitals
        for k in range(8):
            a = k * math.tau / 8
            px, py = cx + 2.16 * math.cos(a), cy + 2.16 * math.sin(a)
            _box(m, px - 0.10, px + 0.10, py - 0.10, py + 0.10, 32.7, 36.4, copper_rib)
            _box(m, px - 0.16, px + 0.16, py - 0.16, py + 0.16, 36.3, 36.7, copper_rib)
        for k in range(8):
            a = (k + 0.5) * math.tau / 8
            _gothic_window(m, cx + 2.22 * math.cos(a), cy + 2.22 * math.sin(a),
                           33.1, 0.72, 2.3, math.cos(a), math.sin(a), void, copper,
                           lod, mullion=False, tracery=False)
    # Upper Baroque onion cap & needle finial
    _revolve(m, cx, cy, [
        (36.7, 2.38), (37.5, 2.48), (38.5, 2.15), (39.6, 1.32),
        (40.8, 0.55), (42.2, 0.16),
    ], sides_b, copper, smooth=True)
    if lod == 0:
        # eight ribs over the onion
        profile = [(36.7, 2.38), (37.5, 2.48), (38.5, 2.15), (39.6, 1.32),
                   (40.8, 0.55), (42.2, 0.16)]
        for k in range(8):
            a = k * math.tau / 8
            path = [(cx + rr * math.cos(a), cy + rr * math.sin(a), zz)
                    for zz, rr in profile]
            for p, q in zip(path, path[1:]):
                m.beam(p, q, 0.09, copper_rib, sides=4)
    # Gilded orb & cross (apex 44.5 m)
    _revolve(m, cx, cy, [(42.1, 0.16), (42.5, 0.42), (42.9, 0.16)], 8, gold, smooth=True)
    m.beam((cx, cy, 42.8), (cx, cy, 44.5), 0.16, gold, sides=4)
    m.beam((cx - 0.65, cy, 43.9), (cx + 0.65, cy, 43.9), 0.15, gold, sides=4)


# ---------------- body ----------------

def _buttress(m, bx, by, mats, lod):
    stone = mats["stone"]
    plinth = mats["plinth"]
    _box(m, bx - 0.64, bx + 0.64, by - 0.64, by + 0.64, BASE, 4.4, plinth)
    if lod < 2:
        _box(m, bx - 0.50, bx + 0.50, by - 0.50, by + 0.50, 4.4, 8.9, stone)
        _box(m, bx - 0.44, bx + 0.44, by - 0.44, by + 0.44, 8.9, 9.1, stone)
        m.block(bx, by, 9.1, 0.86, 0.86, 1.35, stone, top=(0.38, 0.38))
        if lod == 0:
            m.block(bx, by, 10.35, 0.48, 0.48, 0.75, stone, top=(0.08, 0.08))
    else:
        m.block(bx, by, 4.4, 0.86, 0.86, 5.8, stone, top=(0.46, 0.46))


def build(m, lod: int):
    mats = {
        "wall": material("StMarksPlaster", (0.40, 0.37, 0.31), 0.88),
        "stone": material("StMarksLimestone", (0.31, 0.28, 0.22), 0.86),
        "plinth": material("StMarksPlinth", (0.20, 0.18, 0.15), 0.94),
        "tile_red": material("StMarksTileRed", (0.285, 0.048, 0.032), 0.38),
        "tile_blue": material("StMarksTileBlue", (0.045, 0.085, 0.255), 0.38),
        "tile_white": material("StMarksTileWhite", (0.56, 0.53, 0.47), 0.42),
        "tile_gold": material("StMarksTileGold", (0.46, 0.32, 0.08), 0.40),
        "tile_dark": material("StMarksTileDark", (0.085, 0.085, 0.088), 0.46),
        "copper": material("StMarksCopper", (0.07, 0.14, 0.11), 0.48, metallic=0.38),
        "copper_rib": material("StMarksCopperRib", (0.035, 0.075, 0.060), 0.42,
                               metallic=0.45),
        "void": material("StMarksWindowVoid", (0.030, 0.032, 0.040), 0.82, double_sided=True),
        "gold": material("StMarksGilt", (0.66, 0.52, 0.18), 0.32, metallic=0.80),
    }

    # 1. Main three-nave hall body (x = -19.5..+7.3, y = -13.12..+5.62)
    _box(m, -19.50, 7.30, -13.12, 5.62, BASE, 1.3, mats["plinth"])
    _box(m, -19.50, 7.30, -13.12, 5.62, 1.3, 11.4, mats["wall"])
    _box(m, -19.66, 7.42, -13.28, -13.10, 1.2, 1.75, mats["stone"])
    _box(m, -19.66, 7.42, 5.60, 5.78, 1.2, 1.75, mats["stone"])
    # Steep polychromatic glazed-tile nave roof (eave 11.4 m, ridge 23.6 m)
    _build_patterned_nave_roof(m, -19.65, 7.45, -13.35, 5.85, 11.4, 23.6, mats, lod)

    # 2. North side chapel / sacristy wing (x = -13.80..+7.30, y = +5.60..+12.72)
    _box(m, -13.80, 7.30, 5.60, 12.72, BASE, 1.3, mats["plinth"])
    _box(m, -13.80, 7.30, 5.60, 12.72, 1.3, 10.6, mats["wall"])
    # Sloped shed/gable tile roof joining into north slope of main nave
    lo = [(-13.9, 5.5, 14.8), (7.4, 5.5, 14.8), (7.4, 12.9, 10.4), (-13.9, 12.9, 10.4)]
    hi = [(-13.9, 5.5, 15.3), (7.4, 5.5, 15.3), (7.4, 12.9, 10.8), (-13.9, 12.9, 10.8)]
    m.prism(lo, hi, mats["tile_red"])
    if lod < 2:
        # Glazed tile checkerboard strip along the north aisle roof
        nx_cols = 10 if lod == 0 else 6
        ndx = (7.2 - (-13.7)) / nx_cols
        for c in range(nx_cols):
            xa = -13.7 + c * ndx
            xb = xa + ndx
            for r in range(3):
                fa, fb = 0.10 + r * 0.26, 0.32 + r * 0.26
                ya, yb = 12.8 - fa * 7.2, 12.8 - fb * 7.2
                za, zb = 10.86 + fa * 4.5, 10.86 + fb * 4.5
                k = (r + 2 * c) % 3
                if k == 1:
                    mat = mats["tile_blue"]
                elif k == 2:
                    mat = mats["tile_white"]
                else:
                    continue
                pts = [(xa, ya, za), (xb, ya, za), (xb, yb, zb), (xa, yb, zb)]
                pts2 = [(xa, ya, za + 0.05), (xb, ya, za + 0.05),
                        (xb, yb, zb + 0.05), (xa, yb, zb + 0.05)]
                m.prism(pts, pts2, mat)
    # Small north side gable over chapel bay (matching OSM x = -13.8..+5.2)
    _box(m, -13.80, 5.20, 11.6, 12.72, 10.6, 11.2, mats["stone"])

    # 3. Iconic South Gothic Portal Porch (x = -9.25..-2.98, y = -14.62..-13.0)
    # Carved as two cheeks plus a lintel wall, leaving a deep portal recess.
    _box(m, -9.25, -2.98, -14.62, -13.0, BASE, 1.3, mats["plinth"])
    _box(m, -9.25, -8.55, -14.60, -13.0, 1.3, 11.6, mats["wall"])
    _box(m, -3.68, -2.98, -14.60, -13.0, 1.3, 11.6, mats["wall"])
    _box(m, -8.55, -3.68, -14.60, -13.0, 8.4, 11.6, mats["wall"])
    _box(m, -8.55, -3.68, -13.55, -13.0, 1.3, 8.4, mats["stone"])
    if lod < 2:
        # nested Flamboyant archivolts stepping inward from the porch face
        fr = _frame(-6.115, -14.60, 0.0, -1.0)
        for k, (w, h, band) in enumerate(((5.25, 6.90, 0.28), (4.55, 6.20, 0.25),
                                          (3.85, 5.50, 0.22))):
            _arch_band(m, fr, 0.0, 1.35, w, h, band, -0.02 - 0.15 * (k + 1),
                       -0.02 - 0.15 * k, mats["stone"], "pointed",
                       7 if lod == 0 else 5)
        # dark door leaf at the back of the recess
        m.add([fr(u, z, -0.95) for u, z in _pointed_outline(0.0, 1.35, 2.9, 4.6, 6)],
              [tuple(range(13))], mats["void"])
        if lod == 0:
            # colonnettes between the orders
            for s in (-1, 1):
                for k in range(3):
                    uu = s * (1.35 + 0.55 * k)
                    _box(m, uu - 0.10, uu + 0.10, -14.58, -14.40, 1.35, 5.0, mats["stone"])
                    _box(m, uu - 0.16, uu + 0.16, -14.60, -14.38, 1.35, 1.75, mats["stone"])
                    _box(m, uu - 0.16, uu + 0.16, -14.60, -14.38, 4.85, 5.15, mats["stone"])
            # empty carved niche canopies on the porch cheeks
            for uu in (-8.90, -3.33):
                _niche(m, _frame(uu, -14.60, 0.0, -1.0), 0.0, 3.7, 0.62, 2.3,
                       mats["void"], mats["stone"], lod)
    # Steep triangular limestone gable rising cleanly into the tiled roof
    p_g = [
        (-9.35, -14.58, 11.6), (-2.88, -14.58, 11.6), (-6.12, -14.58, 17.8),
        (-9.35, -8.20, 11.6), (-2.88, -8.20, 11.6), (-6.12, -8.20, 17.8),
    ]
    sg = len(m.verts)
    m.verts.extend(p_g)
    m.add_faces(sg, [(0, 1, 2), (3, 5, 4), (1, 0, 3, 4)], mats["wall"])
    m.add_faces(sg, [(0, 2, 5, 3), (2, 1, 4, 5)], mats["stone"])
    if lod < 2:
        # crockets on the gable edges and a finial at the apex
        for k in range(6):
            t = (k + 1) / 7.0
            for s in (-1, 1):
                x = -6.12 + s * 3.23 * (1 - t)
                z = 11.6 + 6.2 * t
                m.block(x, -14.54, z, 0.34, 0.16, 0.34, mats["stone"], top=(0.06, 0.06))
        m.block(-6.12, -14.52, 17.8, 0.55, 0.20, 0.80, mats["stone"], top=(0.06, 0.06))
        if lod == 0:
            # small dark tympanum and a traceried oculus in the porch gable
            fr = _frame(-6.12, -14.58, 0.0, -1.0)
            _circle(m, fr, 0.0, 14.6, 0.95, mats["stone"], 12, -0.06)
            _circle(m, fr, 0.0, 14.6, 0.72, mats["void"], 12, -0.12)

    # 4. Main Polygonal Eastern Choir Apse (x = +7.2..+19.1, y = -8.4..+0.35, centred y = -4.0)
    choir_pts = [
        (7.20, -8.41), (16.10, -8.41), (18.97, -6.07),
        (18.84, -2.85), (16.98, -0.09), (15.60, 0.28),
        (11.72, 0.34), (11.77, 3.76), (7.20, 4.70),
    ]
    _poly(m, choir_pts, BASE, 1.3, mats["plinth"])
    _poly(m, choir_pts, 1.3, 11.4, mats["wall"])
    # Steep faceted polychrome choir roof (ridge x = 7.2..14.8, y = -4.0, z = 19.6 m)
    ce = [(7.2, -8.6), (16.2, -8.6), (19.2, -6.1), (19.1, -2.8), (17.1, 0.1), (11.6, 0.5), (7.2, 4.8)]
    cv = [(x, y, 11.4) for x, y in ce] + [(7.2, -4.0, 19.8), (14.6, -4.0, 19.4)]
    sc_v = len(m.verts)
    m.verts.extend(cv)
    m.add_faces(sc_v, [
        (0, 1, 8, 7), (1, 2, 8), (2, 3, 8), (3, 4, 8), (4, 5, 8), (5, 6, 7, 8),
    ], mats["tile_red"])
    if lod < 2:
        # Gold-and-blue decorative lower band on choir roof
        _poly(m, [(x, y) for x, y in ce], 11.4, 12.1, mats["tile_gold"])

    # 5. Small SE Polygonal Side Apse (x = 7.2..11.42, y = -12.86..-8.4)
    se_pts = [(7.20, -12.86), (9.52, -12.86), (11.42, -11.76), (11.42, -8.87), (7.20, -8.40)]
    _poly(m, se_pts, BASE, 1.3, mats["plinth"])
    _poly(m, se_pts, 1.3, 9.2, mats["wall"])
    sv = [(x, y, 9.2) for x, y in se_pts] + [(7.5, -10.7, 14.2)]
    s_se = len(m.verts)
    m.verts.extend(sv)
    m.add_faces(s_se, [(0, 1, 5), (1, 2, 5), (2, 3, 5), (3, 4, 5), (4, 0, 5)], mats["tile_dark"])

    # 6. Stepped flank buttresses matching the OSM teeth
    for bx, by in (
        (-19.9, -13.4), (-19.8, 6.2), (-14.1, 13.0), (-6.5, 13.1), (1.0, 13.0),
        (6.8, -13.9), (17.2, -9.2), (19.9, -6.1), (19.6, -1.6), (16.8, 1.2),
    ):
        _buttress(m, bx, by, mats, lod)

    # 7. Traceried Gothic windows on the south nave, SE side apse and east choir
    if lod < 2:
        for wx in (-14.5, 1.4):
            _gothic_window(m, wx, -13.12, 2.8, 2.5, 6.8, 0, -1,
                           mats["void"], mats["stone"], lod)
        _gothic_window(m, 9.5, -12.86, 2.4, 1.6, 5.2, 0, -1,
                       mats["void"], mats["stone"], lod)
        _gothic_window(m, 11.42, -10.3, 2.4, 1.5, 5.2, 1, 0,
                       mats["void"], mats["stone"], lod)
        _gothic_window(m, 13.8, -8.41, 2.8, 2.2, 7.2, 0, -1,
                       mats["void"], mats["stone"], lod)
        _gothic_window(m, 17.6, -7.2, 2.8, 1.8, 7.2, 0.65, -0.76,
                       mats["void"], mats["stone"], lod)
        _gothic_window(m, 18.9, -4.4, 2.8, 2.0, 7.2, 1.0, 0.0,
                       mats["void"], mats["stone"], lod)
        for wx in (-10.0, -2.5):
            _gothic_window(m, wx, 12.72, 2.8, 2.2, 6.2, 0, 1,
                           mats["void"], mats["stone"], lod)
        # small west portal and rose on the west bay face
        _gothic_window(m, -19.62, -3.5, 1.8, 2.6, 5.4, -1, 0,
                       mats["void"], mats["stone"], lod)
        if lod == 0:
            _circle(m, _frame(-19.62, -3.5, -1, 0), 0.0, 9.2, 0.95, mats["stone"], 12, 0.12)
            _circle(m, _frame(-19.62, -3.5, -1, 0), 0.0, 9.2, 0.72, mats["void"], 12, 0.16)

    # 8. North-East Bell Tower with 1841 copper Baroque onion spire
    _build_bell_tower(m, mats, lod)


if __name__ == "__main__":
    export("zagreb-st-marks", SIZE, build, grade=(-6.12, -14.0))
