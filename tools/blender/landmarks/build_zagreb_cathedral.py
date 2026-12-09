"""Zagreb Cathedral (Cathedral of the Assumption of Mary) — mid-1944 state (spec 0010, yugoslavia-nw-1944).

Neo-Gothic reconstruction by Friedrich von Schmidt and Hermann Bollé (1880-1906)
following the 1880 Zagreb earthquake over the 13th-century Gothic hall church and
triple polygonal east apses. Published dimensions: 77.55 m nave/choir length
(~85.6 m overall incl. west portal & buttresses), 46.20 m width, twin west
openwork neo-Gothic spires 108.4 m (north and south towers both intact in 1944,
long prior to the 2020 earthquake damage).

Mid-1944 state:
- Zagreb stood largely intact in mid-1944 (both 108 m spires complete, no
  scaffolding, plain architectural exterior with no regime flags or banners).
- Roof: Hermann Bollé's 1884-1906 polychromatic glazed-tile nave and apse roof
  (horizontal dark-brown/green lower bands, green and reddish-brown diamond field,
  and muted cream/terracotta upper ridge strips; replaced with copper sheeting
  only in 1961).

OSM anchor: way/101182644 in croatia-261204.osm.pbf (3,175.0 m2, oriented
envelope 85.581 x 50.076 m, long edge bearing 84.2339 deg; +X ENE toward the
triple east apses, -X WSW toward Kaptol Square). Inside the OBB, the nave axis
is rotated -3.45 deg because of the projecting NE sacristy/chapter annex.
Height source: europe-30m-tiles-1944 (GLO-30; centre 142.0 m MSL, ring 135.6..
142.6 m MSL, 7.0 m span). Deep -10.0 m footings; Grade at the west portal.
"""
from __future__ import annotations

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from landmark_mesh import export, material

SIZE = (85.581, 50.076)
BASE = -10.0
THETA = math.radians(-3.45)  # cathedral architectural axis inside the OBB
CT, ST = math.cos(THETA), math.sin(THETA)
VC = -2.20  # longitudinal nave symmetry line in rotated (u, v) frame


def _uv(u: float, v: float) -> tuple[float, float]:
    return (u * CT - v * ST, u * ST + v * CT)


def _uvz(u: float, v: float, z: float) -> tuple[float, float, float]:
    x, y = _uv(u, v)
    return (x, y, z)


def _box_uv(m, u0: float, u1: float, v0: float, v1: float, z0: float, z1: float, mat):
    lo = [_uvz(u0, v0, z0), _uvz(u1, v0, z0), _uvz(u1, v1, z0), _uvz(u0, v1, z0)]
    hi = [_uvz(u0, v0, z1), _uvz(u1, v0, z1), _uvz(u1, v1, z1), _uvz(u0, v1, z1)]
    m.prism(lo, hi, mat)


def _poly_uv(m, pts_uv, z0: float, z1: float, mat):
    lo = [_uvz(u, v, z0) for u, v in pts_uv]
    hi = [_uvz(u, v, z1) for u, v in pts_uv]
    m.prism(lo, hi, mat)


def _taper_uv(m, uc: float, vc: float, levels, sides: int, phase: float, mat):
    rings = [
        [_uvz(uc + r * math.cos(phase + i * math.tau / sides),
              vc + r * math.sin(phase + i * math.tau / sides), z)
         for i in range(sides)]
        for z, r in levels
    ]
    top = tuple(range((len(rings) - 1) * sides, len(rings) * sides))
    faces = [tuple(reversed(range(sides))), top]
    for k in range(len(rings) - 1):
        for i in range(sides):
            j = (i + 1) % sides
            faces.append((k * sides + i, k * sides + j, (k + 1) * sides + j, (k + 1) * sides + i))
    m.add([p for ring in rings for p in ring], faces, mat)


def _pinnacle_uv(m, uc: float, vc: float, z0: float, h: float, w: float, mat, lod: int):
    if lod == 2 and h < 9.0:
        return
    sides = (6, 4, 4)[lod]
    r0 = w * 0.58
    levels = [
        (z0, r0),
        (z0 + h * 0.30, r0 * 0.85),
        (z0 + h * 0.36, r0 * 0.94),
        (z0 + h * 0.90, r0 * 0.14),
        (z0 + h, 0.04),
    ] if lod == 0 else [
        (z0, r0),
        (z0 + h * 0.35, r0 * 0.82),
        (z0 + h, 0.05),
    ]
    _taper_uv(m, uc, vc, levels, sides, math.pi / sides, mat)


def _tympanum_uv(m, uc: float, vc: float, z0: float, r: float, nu: float, nv: float,
                 mat_face, mat_trim, lod: int):
    """Carved semicircular tympanum with two relief arc rings over a portal."""
    tu, tv = -nv, nu
    n = 12 if lod == 0 else 8
    off = 0.17
    pts = [_uvz(uc + nu * off, vc + nv * off, z0)]
    pts += [_uvz(uc + nu * off + tu * r * math.cos(a) + 0 * nv,
                 vc + nv * off + tv * r * math.cos(a), z0 + r * math.sin(a))
            for a in (math.pi * i / n for i in range(n + 1))]
    m.add(pts, [tuple(range(len(pts)))], mat_face)
    for k in (0.48, 0.76):
        prev = _uvz(uc + nu * (off + 0.045) + tu * r * k,
                    vc + nv * (off + 0.045) + tv * r * k, z0)
        for i in range(1, n + 1):
            a = math.pi * i / n
            p = _uvz(uc + nu * (off + 0.045) + tu * r * k * math.cos(a),
                     vc + nv * (off + 0.045) + tv * r * k * math.cos(a),
                     z0 + r * k * math.sin(a))
            m.beam(prev, p, 0.10, mat_trim, sides=4)
            prev = p
    if lod == 0:
        # central relief boss
        m.beam(_uvz(uc + nu * (off + 0.08), vc + nv * (off + 0.08), z0),
               _uvz(uc + nu * (off + 0.08), vc + nv * (off + 0.08), z0 + r * 0.52),
               0.16, mat_trim, sides=6)


def _flyer_uv(m, u: float, v_outer: float, v_wall: float, z_low: float, z_high: float,
               mat, lod: int):
    """A two-strut flying buttress from a pier top to the clerestory wall."""
    if lod >= 2:
        return
    m.beam(_uvz(u, v_outer, z_low), _uvz(u, v_wall, z_high), 0.58, mat, sides=4,
           end_width=0.74)
    m.beam(_uvz(u, v_outer, z_low + 2.1), _uvz(u, v_wall, z_high - 1.5), 0.42,
           mat, sides=4, end_width=0.52)
    if lod == 0:
        m.beam(_uvz(u, v_outer + 0.25, z_low - 0.4),
               _uvz(u, v_outer + 0.25, z_low + 2.4), 0.50, mat, sides=4,
               end_width=0.34)


def _crocket_uv(m, uc: float, vc: float, z: float, s: float, mat, lod: int):
    if lod >= 2:
        return
    m.block(*_uv(uc, vc), z, s, s, s * 1.5, mat, top=(s * 0.4, s * 0.4))


def _pointed_win_uv(m, uc: float, vc: float, z0: float, w: float, h: float,
                    nu: float, nv: float, mat_void, mat_trim, lod: int):
    tu, tv = -nv, nu
    hw = w * 0.5
    spring = z0 + h * 0.72
    off = 0.09
    pts = [
        _uvz(uc - tu * hw + nu * off, vc - tv * hw + nv * off, z0),
        _uvz(uc + tu * hw + nu * off, vc + tv * hw + nv * off, z0),
        _uvz(uc + tu * hw + nu * off, vc + tv * hw + nv * off, spring),
        _uvz(uc + tu * (hw * 0.52) + nu * off, vc + tv * (hw * 0.52) + nv * off, z0 + h * 0.90),
        _uvz(uc + nu * off, vc + nv * off, z0 + h),
        _uvz(uc - tu * (hw * 0.52) + nu * off, vc - tv * (hw * 0.52) + nv * off, z0 + h * 0.90),
        _uvz(uc - tu * hw + nu * off, vc - tv * hw + nv * off, spring),
    ]
    m.add(pts, [(0, 1, 2, 3, 4, 5, 6)], mat_void)
    if lod == 0:
        m.beam(_uvz(uc + nu * 0.13, vc + nv * 0.13, z0),
               _uvz(uc + nu * 0.13, vc + nv * 0.13, z0 + h * 0.90), 0.15, mat_trim, sides=4)


def _gable_prism_u(m, u0: float, u1: float, v0: float, v1: float,
                   z_eave: float, z_ridge: float, mat_roof, mat_gable):
    vm = 0.5 * (v0 + v1)
    verts = [
        _uvz(u0, v0, z_eave), _uvz(u0, v1, z_eave), _uvz(u0, vm, z_ridge),
        _uvz(u1, v0, z_eave), _uvz(u1, v1, z_eave), _uvz(u1, vm, z_ridge),
    ]
    s = len(m.verts)
    m.verts.extend(verts)
    m.add_faces(s, [(0, 2, 1), (3, 4, 5), (1, 4, 3, 0)], mat_gable)
    m.add_faces(s, [(0, 3, 5, 2), (2, 5, 4, 1)], mat_roof)


def _patterned_nave_roof(m, u0: float, u1: float, v0: float, v1: float,
                         z_eave: float, z_ridge: float, mats, lod: int):
    """Bollé's 1884-1961 polychromatic glazed-tile steep roof (diamond field + horizontal bands)."""
    vm = 0.5 * (v0 + v1)
    # Solid base gable prism
    _gable_prism_u(m, u0, u1, v0, v1, z_eave, z_ridge, mats["tile_red"], mats["stone"])
    if lod == 2:
        return
    # Overlay colour-coded glazed-tile strips and diamond tiles slightly proud (+0.06 m normal)
    half_v = 0.5 * (v1 - v0)
    rise = z_ridge - z_eave
    slope_len = math.hypot(half_v, rise)
    ny_s = rise / slope_len
    nz_s = half_v / slope_len
    eps = 0.06

    def quad_on_slope(side: int, ua: float, ub: float, fa: float, fb: float, mat):
        # side = -1 (south slope v0->vm), +1 (north slope v1->vm)
        ve_a = (v0 if side < 0 else v1) - side * (fa * half_v)
        ve_b = (v0 if side < 0 else v1) - side * (fb * half_v)
        za = z_eave + fa * rise
        zb = z_eave + fb * rise
        nv = side * ny_s * eps
        nz = nz_s * eps
        p0 = _uvz(ua, ve_a + nv, za + nz)
        p1 = _uvz(ub, ve_a + nv, za + nz)
        p2 = _uvz(ub, ve_b + nv, zb + nz)
        p3 = _uvz(ua, ve_b + nv, zb + nz)
        face = (0, 1, 2, 3) if side < 0 else (0, 3, 2, 1)
        m.add([p0, p1, p2, p3], [face], mat)

    for side in (-1, 1):
        # Lower horizontal bands: dark brown, green, ochre
        quad_on_slope(side, u0 + 0.3, u1 - 0.3, 0.02, 0.10, mats["tile_dark"])
        quad_on_slope(side, u0 + 0.3, u1 - 0.3, 0.10, 0.18, mats["tile_green"])
        quad_on_slope(side, u0 + 0.3, u1 - 0.3, 0.18, 0.23, mats["tile_ochre"])
        # Upper ridge horizontal accent bands (cream/ochre & dark green)
        quad_on_slope(side, u0 + 0.3, u1 - 0.3, 0.80, 0.86, mats["tile_ochre"])
        quad_on_slope(side, u0 + 0.3, u1 - 0.3, 0.86, 0.94, mats["tile_green"])
        # Main diamond/checkerboard field of green and burgundy-red glazed tiles
        cols = 20 if lod == 0 else 10
        rows = 6 if lod == 0 else 3
        du = (u1 - u0 - 1.2) / cols
        df = (0.78 - 0.25) / rows
        for r in range(rows):
            fa = 0.25 + r * df
            fb = fa + df
            for c in range(cols):
                if (r + c) % 2 == 0:
                    ua = u0 + 0.6 + c * du
                    quad_on_slope(side, ua, ua + du, fa, fb, mats["tile_green"])
                elif lod == 0 and (r + c) % 4 == 1:
                    ua = u0 + 0.6 + c * du
                    quad_on_slope(side, ua + du * 0.2, ua + du * 0.8, fa + df * 0.2, fb - df * 0.2, mats["tile_ochre"])


def _build_tower(m, uc: float, vc: float, mats, lod: int):
    """One 108.4 m neo-Gothic west tower (Bollé 1880-1906, intact 1944)."""
    stone = mats["stone"]
    trim = mats["trim"]
    plinth = mats["plinth"]
    void = mats["void"]
    gold = mats["gold"]

    # Lower square tower base integrated with west facade (z = BASE..40.5 m)
    hw = 6.05
    _box_uv(m, uc - hw, uc + hw, vc - hw, vc + hw, BASE, 1.5, plinth)
    _box_uv(m, uc - hw, uc + hw, vc - hw, vc + hw, 1.5, 40.5, stone)
    # Corner stepped buttress piers on lower tower
    for su in (-1, 1):
        for sv in (-1, 1):
            bu = uc + su * (hw + 0.25)
            bv = vc + sv * (hw + 0.25)
            _box_uv(m, bu - 0.95, bu + 0.95, bv - 0.95, bv + 0.95, BASE, 39.8, trim)
            if lod < 2:
                _pinnacle_uv(m, bu, bv, 39.8, 7.2, 1.45, trim, lod)
    # Horizontal string courses + parapet cornice at z = 40.5 m
    for hz in (13.0, 25.0, 39.6):
        _box_uv(m, uc - hw - 0.55, uc + hw + 0.55, vc - hw - 0.55, vc + hw + 0.55, hz, hz + 0.85, trim)
    _box_uv(m, uc - hw - 0.4, uc + hw + 0.4, vc - hw - 0.4, vc + hw + 0.4, 40.5, 41.8, trim)

    # Square belfry stage (z = 41.0..61.8 m, width 10.2 m)
    bw = 5.10
    _box_uv(m, uc - bw, uc + bw, vc - bw, vc + bw, 41.0, 61.8, stone)
    # Belfry corner pilasters & upper gallery cornice
    for su in (-1, 1):
        for sv in (-1, 1):
            _box_uv(m, uc + su * bw - 0.8, uc + su * bw + 0.8,
                    vc + sv * bw - 0.8, vc + sv * bw + 0.8, 41.0, 62.6, trim)
    _box_uv(m, uc - bw - 0.55, uc + bw + 0.55, vc - bw - 0.55, vc + bw + 0.55, 60.8, 62.5, trim)

    # Tall twin-lancet louvered belfry windows on all 4 faces
    if lod < 2:
        for nu, nv in ((-1, 0), (1, 0), (0, -1), (0, 1)):
            tu, tv = -nv, nu
            for off in (-1.25, 1.25):
                _pointed_win_uv(m, uc + nu * bw + tu * off, vc + nv * bw + tv * off,
                                43.2, 1.85, 15.6, nu, nv, void, trim, lod)
                # horizontal belfry louvre slats read as real timber boards
                for lz in (45.2, 48.0, 50.8, 53.6):
                    a = _uvz(uc + nu * (bw + 0.14) + tu * (off - 0.82),
                             vc + nv * (bw + 0.14) + tv * (off - 0.82), lz)
                    b = _uvz(uc + nu * (bw + 0.14) + tu * (off + 0.82),
                             vc + nv * (bw + 0.14) + tv * (off + 0.82), lz)
                    m.beam(a, b, 0.12, trim, sides=4)

    # Octagonal clock & crown drum (z = 61.8..72.0 m)
    _taper_uv(m, uc, vc, [(61.8, 4.95), (70.8, 4.75), (71.6, 5.10), (72.2, 4.45)],
              8, math.pi / 8, stone)
    if lod < 2:
        # projecting openwork gallery: slab, turned balustrade and top rail
        _taper_uv(m, uc, vc, [(61.55, 5.30), (62.05, 5.55), (62.45, 5.42)],
                  8, math.pi / 8, trim)
        _taper_uv(m, uc, vc, [(62.45, 5.42), (62.72, 5.42)], 8, math.pi / 8, trim)
        _taper_uv(m, uc, vc, [(63.70, 5.42), (63.98, 5.42)], 8, math.pi / 8, trim)
        for k in range(16):
            a = math.pi / 8 + (k + 0.5) * math.tau / 16
            _box_uv(m, uc + 5.30 * math.cos(a) - 0.10,
                    uc + 5.30 * math.cos(a) + 0.10,
                    vc + 5.30 * math.sin(a) - 0.10,
                    vc + 5.30 * math.sin(a) + 0.10, 62.72, 63.70, trim)
    # 8 surrounding tall Gothic crown pinnacles at the base of the spire (z = 61.8..76.8 m)
    for k in range(8):
        a = math.pi / 8 + k * math.tau / 8
        pu, pv = uc + 5.05 * math.cos(a), vc + 5.05 * math.sin(a)
        _pinnacle_uv(m, pu, pv, 61.8, 15.2 if k % 2 == 0 else 12.2, 1.40, trim, lod)

    # Four cardinal round dark-and-gold tower clock faces at z = 66.2 m
    if lod < 2:
        for nu, nv in ((-1, 0), (1, 0), (0, -1), (0, 1)):
            tu, tv = -nv, nu
            r_clk = 1.65
            segs = 12 if lod == 0 else 8
            # Clock disc wound CCW when viewed from outside (+n = (nu, nv, 0); t x +z = (-nv, nu, 0) x (0,0,1) = (nu, nv, 0) -> CCW!)
            pts_d = [_uvz(uc + nu * 4.72 + tu * r_clk * math.cos(i * math.tau / segs),
                          vc + nv * 4.72 + tv * r_clk * math.cos(i * math.tau / segs),
                          66.2 + r_clk * math.sin(i * math.tau / segs))
                     for i in range(segs)]
            m.add(pts_d, [tuple(range(segs))], void)
            if lod < 2:
                # Gilded clock hands and eight cardinal/hour marks
                m.beam(_uvz(uc + nu * 4.82, vc + nv * 4.82, 66.2),
                       _uvz(uc + nu * 4.82, vc + nv * 4.82, 67.5), 0.16, gold, sides=4)
                m.beam(_uvz(uc + nu * 4.82, vc + nv * 4.82, 66.2),
                       _uvz(uc + nu * 4.82 + tu * 1.1, vc + nv * 4.82 + tv * 1.1, 66.5), 0.16, gold, sides=4)
                for km in range(8):
                    a = km * math.tau / 8
                    m.beam(_uvz(uc + nu * 4.84 + tu * 1.26 * math.cos(a),
                               vc + nv * 4.84 + tv * 1.26 * math.cos(a),
                               66.2 + 1.26 * math.sin(a)),
                           _uvz(uc + nu * 4.84 + tu * 1.46 * math.cos(a),
                               vc + nv * 4.84 + tv * 1.46 * math.cos(a),
                               66.2 + 1.46 * math.sin(a)), 0.075, gold, sides=4)
            # Pointed triangular clock gablet above clock
            _pinnacle_uv(m, uc + nu * 4.7, vc + nv * 4.7, 68.5, 4.8, 1.8, trim, lod)

    # Soaring tapered octagonal openwork neo-Gothic spire (z = 72.0..105.6 m)
    if lod == 2:
        _taper_uv(m, uc, vc, [(71.5, 4.45), (84.0, 2.95), (97.0, 1.25), (105.6, 0.25)],
                  8, math.pi / 8, trim)
    else:
        # Dark openwork inner core slightly recessed so exterior stone ribs read as filigree
        _taper_uv(m, uc, vc, [(72.0, 3.85), (84.0, 2.50), (96.5, 1.05), (105.0, 0.22)],
                  8, math.pi / 8, void if lod == 0 else stone)
        # 8 prominent tapered stone corner ribs + horizontal tier bands
        for k in range(8):
            a = math.pi / 8 + k * math.tau / 8
            ca, sa = math.cos(a), math.sin(a)
            p0 = _uvz(uc + 4.35 * ca, vc + 4.35 * sa, 71.8)
            p1 = _uvz(uc + 2.85 * ca, vc + 2.85 * sa, 84.0)
            p2 = _uvz(uc + 1.25 * ca, vc + 1.25 * sa, 96.5)
            p3 = _uvz(uc + 0.30 * ca, vc + 0.30 * sa, 105.4)
            m.beam(p0, p1, 0.62, trim, sides=4, end_width=0.46)
            m.beam(p1, p2, 0.46, trim, sides=4, end_width=0.30)
            m.beam(p2, p3, 0.30, trim, sides=4, end_width=0.16)
        # Horizontal tracery tier collars along spire
        for tz, tr in ((75.5, 3.92), (79.5, 3.45), (84.0, 2.92), (89.0, 2.30), (94.0, 1.65), (99.0, 1.02)):
            _taper_uv(m, uc, vc, [(tz, tr), (tz + 0.65, tr * 0.96)], 8, math.pi / 8, trim)

        def _spire_r(z: float) -> float:
            profile = ((72.0, 3.85), (84.0, 2.50), (96.5, 1.05), (105.0, 0.22))
            for (z0, r0), (z1, r1) in zip(profile, profile[1:]):
                if z <= z1:
                    t = max(0.0, min(1.0, (z - z0) / (z1 - z0)))
                    return r0 + (r1 - r0) * t
            return profile[-1][1]

        # Openwork tracery bays between the stone ribs on every tier.
        tiers = ((72.40, 75.15), (75.90, 79.15), (79.90, 83.55),
                 (84.40, 88.55), (89.40, 93.55), (94.40, 98.55),
                 (99.40, 104.10))
        for tz0, tz1 in tiers:
            for k in range(8):
                a = math.pi / 8 + k * math.tau / 8
                da = math.tau / 8 * 0.30
                r0 = _spire_r(tz0) + 0.07
                r1 = _spire_r(tz1) + 0.07
                zs = tz0 + (tz1 - tz0) * 0.64
                rs = _spire_r(zs) + 0.07
                pts = [
                    _uvz(uc + r0 * math.cos(a - da), vc + r0 * math.sin(a - da), tz0),
                    _uvz(uc + r0 * math.cos(a + da), vc + r0 * math.sin(a + da), tz0),
                    _uvz(uc + rs * math.cos(a + da), vc + rs * math.sin(a + da), zs),
                    _uvz(uc + r1 * math.cos(a), vc + r1 * math.sin(a), tz1),
                    _uvz(uc + rs * math.cos(a - da), vc + rs * math.sin(a - da), zs),
                ]
                m.add(pts, [(0, 1, 2, 3, 4)], void)
        # Crocketed stone crockets climbing every arris.
        for k in range(8):
            a = math.pi / 8 + k * math.tau / 8
            for cz in (76.2, 80.1, 84.6, 88.9, 92.8, 96.4, 100.0, 103.4):
                rr = _spire_r(cz) + 0.24
                _crocket_uv(m, uc + rr * math.cos(a), vc + rr * math.sin(a),
                            cz, 0.22, trim, lod)
        # Stone finial bud & gilded summit cross (z = 105.4..108.4 m)
        _taper_uv(m, uc, vc, [(104.4, 0.16), (105.1, 0.44), (106.0, 0.65), (106.8, 0.20)], 8, 0.0, trim)
    # Gilded cross at 108.4 m (present on all LODs for skyline gleam)
    m.beam(_uvz(uc, vc, 105.6), _uvz(uc, vc, 108.4), 0.24, gold, sides=4)
    m.beam(_uvz(uc, vc - 0.55, 107.4), _uvz(uc, vc + 0.55, 107.4), 0.22, gold, sides=4)


def _build_west_front(m, mats, lod: int):
    """Central west frontispiece, portal porch, rose window, triple lancets & gable."""
    stone = mats["stone"]
    trim = mats["trim"]
    plinth = mats["plinth"]
    void = mats["void"]
    bronze = mats["bronze"]
    gold = mats["gold"]

    # Central front wall linking the two towers (u = -39.7..-27.8, v = -8.98..+4.47)
    _box_uv(m, -39.70, -27.80, -9.05, 4.55, BASE, 1.5, plinth)
    _box_uv(m, -39.70, -27.80, -9.05, 4.55, 1.5, 40.0, stone)
    # Steep triangular neo-Gothic central gable (z = 40.0..52.2 m)
    _gable_prism_u(m, -39.70, -37.20, -9.05, 4.55, 40.0, 52.2, trim, stone)
    _pinnacle_uv(m, -39.50, VC, 51.8, 4.2, 1.0, trim, lod)
    for sv in (-8.8, 4.3):
        _pinnacle_uv(m, -39.50, sv, 40.0, 5.5, 1.2, trim, lod)
    if lod < 2:
        # crocketed gable edges and a gilded cross at the apex
        for side in (-1, 1):
            for i in range(6):
                t = (i + 0.5) / 6
                _crocket_uv(m, -39.74, VC + side * (4.55 + 9.05) * (1 - t) * 0.5,
                            40.0 + (52.2 - 40.0) * t, 0.20, trim, lod)
        m.beam(_uvz(-39.76, VC, 51.9), _uvz(-39.76, VC, 54.4), 0.16, gold, sides=4)
        m.beam(_uvz(-39.76, VC - 0.55, 53.4), _uvz(-39.76, VC + 0.55, 53.4),
               0.13, gold, sides=4)

    # Projecting west portal porch matching OSM vertices (-42.45..-39.70, v = -7.69..+3.62)
    _box_uv(m, -42.45, -39.60, -7.65, 3.60, BASE, 1.5, plinth)
    _box_uv(m, -42.45, -39.60, -7.65, 3.60, 1.5, 14.2, trim)
    _gable_prism_u(m, -42.45, -39.60, -7.65, 3.60, 14.2, 22.8, trim, trim)
    _pinnacle_uv(m, -42.20, VC, 22.4, 3.6, 0.9, trim, lod)
    for sv in (-7.4, 3.35):
        _pinnacle_uv(m, -42.10, sv, 14.2, 6.2, 1.15, trim, lod)

    if lod < 2:
        # Deep three-portal composition with carved tympana (Bollé 1880-1902)
        _box_uv(m, -42.64, -42.52, VC - 1.35, VC + 1.35, 0.2, 4.3, bronze)
        for dv in (-2.55, 2.55):
            _box_uv(m, -42.62, -42.50, VC + dv - 0.74, VC + dv + 0.74,
                    0.2, 3.35, bronze)
        _pointed_win_uv(m, -42.45, VC, 0.2, 2.70, 5.40, -1, 0, void, trim, lod)
        for k, dv in enumerate((-2.55, 2.55)):
            _pointed_win_uv(m, -42.45, VC + dv, 0.2, 1.50, 4.20, -1, 0,
                            void, trim, lod)
        _tympanum_uv(m, -42.45, VC, 3.95, 1.36, -1, 0, trim, trim, lod)
        for dv in (-2.55, 2.55):
            _tympanum_uv(m, -42.45, VC + dv, 3.08, 0.76, -1, 0, trim, trim, lod)
        # Trumeau piers and flanking shaft bases
        for dv in (-1.48, 1.48):
            _box_uv(m, -42.66, -42.40, VC + dv - 0.18, VC + dv + 0.18,
                    0.2, 4.10, trim)

        # Central rose window (z = 24.4 m, radius 3.15 m; wound CCW facing -u!)
        segs = 18 if lod == 0 else 12
        r_rose = 3.15
        pts = [_uvz(-39.78, VC - r_rose * math.cos(i * math.tau / segs),
                    24.4 + r_rose * math.sin(i * math.tau / segs))
               for i in range(segs)]
        m.add(pts, [tuple(range(segs))], void)
        # Circular stone frame, outer hood and inner traceried rings
        for i in range(segs):
            a0 = i * math.tau / segs
            a1 = (i + 1) * math.tau / segs
            m.beam(_uvz(-39.84, VC - (r_rose + 0.22) * math.cos(a0), 24.4 + (r_rose + 0.22) * math.sin(a0)),
                   _uvz(-39.84, VC - (r_rose + 0.22) * math.cos(a1), 24.4 + (r_rose + 0.22) * math.sin(a1)),
                   0.30, trim, sides=4)
            m.beam(_uvz(-39.88, VC - (r_rose + 0.52) * math.cos(a0), 24.4 + (r_rose + 0.52) * math.sin(a0)),
                   _uvz(-39.88, VC - (r_rose + 0.52) * math.cos(a1), 24.4 + (r_rose + 0.52) * math.sin(a1)),
                   0.16, trim, sides=4)
        spokes = 12 if lod == 0 else 8
        for k in range(spokes):
            a = k * math.tau / spokes
            m.beam(_uvz(-39.86, VC - r_rose * 0.16 * math.cos(a),
                        24.4 + r_rose * 0.16 * math.sin(a)),
                   _uvz(-39.86, VC - r_rose * 0.94 * math.cos(a),
                        24.4 + r_rose * 0.94 * math.sin(a)), 0.14, trim, sides=4)
        for rr in (r_rose * 0.36, r_rose * 0.68):
            ring = 12 if lod == 0 else 8
            prev = _uvz(-39.86, VC - rr * math.cos(0.0), 24.4 + rr * math.sin(0.0))
            for i in range(1, ring + 1):
                a = math.tau * i / ring
                p = _uvz(-39.86, VC - rr * math.cos(a), 24.4 + rr * math.sin(a))
                m.beam(prev, p, 0.10, trim, sides=4)
                prev = p
        # Three traceried lancets above the rose (z = 29.4..38.2 m)
        for dv in (-3.2, 0.0, 3.2):
            _pointed_win_uv(m, -39.70, VC + dv, 29.4, 2.2, 8.8, -1, 0, void, trim, lod)
            _box_uv(m, -39.86, -39.62, VC + dv - 1.22, VC + dv + 1.22,
                    29.2, 29.55, trim)
            _box_uv(m, -39.86, -39.62, VC + dv - 1.22, VC + dv + 1.22,
                    38.0, 38.30, trim)


def _build_nave_and_apses(m, mats, lod: int):
    """Three-aisled Gothic hall nave, projecting buttresses, triple east apses & NE sacristy."""
    stone = mats["stone"]
    trim = mats["trim"]
    stone_dark = mats["stone_dark"]
    plinth = mats["plinth"]
    void = mats["void"]
    sac_roof = mats["sac_roof"]

    # Main three-aisled hall nave body (u = -27.80..+24.20, v = -21.95..+16.65)
    _box_uv(m, -27.80, 24.20, -21.95, 16.65, BASE, 1.5, plinth)
    _box_uv(m, -27.80, 24.20, -21.95, 16.65, 1.5, 24.2, stone)
    # Stone eave cornice parapet along nave flanks
    _box_uv(m, -27.80, 24.20, -22.20, -21.60, 23.8, 25.0, trim)
    _box_uv(m, -27.80, 24.20, 16.30, 16.90, 23.8, 25.0, trim)

    # Steep polychromatic glazed-tile hall roof (eave 24.4 m, ridge 43.4 m)
    _patterned_nave_roof(m, -28.00, 24.50, -22.25, 16.95, 24.4, 43.4, mats, lod)

    if lod < 2:
        # cresting along the ridge and a row of slate dormers on both slopes
        for i in range(20 if lod == 0 else 10):
            u = -26.5 + i * (49.5 / (19 if lod == 0 else 9))
            _crocket_uv(m, u, VC, 43.35, 0.22, trim, lod)
        for side in (-1, 1):
            v_eave = -22.25 if side < 0 else 16.95
            for i in range(3):
                u = -18.0 + i * 15.0
                v = v_eave - side * 2.8
                t = (v - v_eave) / (VC - v_eave)
                zr = 24.4 + t * (43.4 - 24.4)
                _box_uv(m, u - 1.0, u + 1.0, v - 0.9, v + 0.9, zr - 0.5,
                        zr + 1.7, trim)
                _gable_prism_u(m, u - 1.1, u + 1.1, v - 1.0, v + 1.0,
                               zr + 1.7, zr + 2.7, mats["tile_red"], trim)
                _pointed_win_uv(m, u, v + side * 0.92, zr + 0.55, 0.85, 1.5,
                                0, side, mats["void"], trim, lod)

    # Coursed string bands and weathered base course along both flanks.
    if lod < 2:
        for zz in (4.8, 9.6, 14.4, 19.2):
            _box_uv(m, -27.8, 24.2, -22.10, -21.86, zz, zz + 0.16, trim)
            _box_uv(m, -27.8, 24.2, 16.54, 16.78, zz, zz + 0.16, trim)
        _box_uv(m, -27.8, 24.2, -22.18, -21.90, 1.5, 2.4, stone_dark)
        _box_uv(m, -27.8, 24.2, 16.62, 16.90, 1.5, 2.4, stone_dark)

    # Projecting stepped Gothic buttresses along south flank (exact OSM teeth)
    south_us = [(-26.72, -25.03), (-19.40, -25.12), (-11.94, -25.22),
                (-4.21, -25.30), (3.45, -24.10), (13.52, -24.02)]
    for bu, bv_out in south_us:
        _box_uv(m, bu - 1.02, bu + 1.02, bv_out, -21.85, BASE, 15.5, trim)
        _box_uv(m, bu - 0.85, bu + 0.85, bv_out + 0.55, -21.85, 15.5, 24.2, trim)
        _pinnacle_uv(m, bu, bv_out + 1.2, 24.0, 6.2, 1.35, trim, lod)
        _flyer_uv(m, bu, bv_out + 0.15, -21.95, 16.8, 23.4, trim, lod)

    # Projecting stepped Gothic buttresses along north flank (west of sacristy)
    for bu in (-26.68, -19.24, -11.65, -4.10):
        _box_uv(m, bu - 0.92, bu + 0.92, 16.55, 18.75, BASE, 15.5, trim)
        _box_uv(m, bu - 0.78, bu + 0.78, 16.55, 18.25, 15.5, 24.2, trim)
        _pinnacle_uv(m, bu, 17.5, 24.0, 6.2, 1.30, trim, lod)
        _flyer_uv(m, bu, 18.35, 16.65, 16.8, 23.4, trim, lod)

    # Tall Gothic lancet windows along both nave flanks, with traceried heads
    if lod < 2:
        for wu in (-23.1, -15.7, -8.1, -0.4, 8.5, 18.5):
            _pointed_win_uv(m, wu, -21.95, 5.5, 3.0, 14.5, 0, -1, void, trim, lod)
            _box_uv(m, wu - 1.65, wu + 1.65, -22.12, -21.90, 5.2, 5.55, trim)
            _box_uv(m, wu - 1.65, wu + 1.65, -22.12, -21.90, 19.8, 20.12, trim)
            m.beam(_uvz(wu, -21.86, 10.0), _uvz(wu, -21.86, 20.0), 0.16, trim, sides=4)
            _pointed_win_uv(m, wu, -21.95, 20.2, 1.35, 3.2, 0, -1, void, trim, lod)
        for wu in (-23.1, -15.5, -7.9, -0.5):
            _pointed_win_uv(m, wu, 16.65, 5.5, 3.0, 14.5, 0, 1, void, trim, lod)
            _box_uv(m, wu - 1.65, wu + 1.65, 16.54, 16.76, 5.2, 5.55, trim)
            _box_uv(m, wu - 1.65, wu + 1.65, 16.54, 16.76, 19.8, 20.12, trim)
            m.beam(_uvz(wu, 16.82, 10.0), _uvz(wu, 16.82, 20.0), 0.16, trim, sides=4)
            _pointed_win_uv(m, wu, 16.65, 20.2, 1.35, 3.2, 0, 1, void, trim, lod)

    # --- Triple Polygonal 13th-Century East Apses ---
    # 1. Central polygonal sanctuary apse (u = 24.0..41.0, v = -11.5..+6.2, vc_apse = -2.65)
    main_apse = [
        (24.0, -11.55), (35.05, -11.55), (40.22, -7.17),
        (41.01, 0.21), (36.73, 5.69), (30.38, 6.26), (24.0, 6.26),
    ]
    _poly_uv(m, main_apse, BASE, 1.5, plinth)
    _poly_uv(m, main_apse, 1.5, 24.2, stone)
    # Steep faceted hipped apse roof (ridge along u = 24.0..34.8 at v = -2.65, z = 42.6 m)
    eave_ring = [(24.0, -11.75), (35.25, -11.75), (40.45, -7.25),
                 (41.25, 0.25), (36.90, 5.90), (30.40, 6.45), (24.0, 6.45)]
    verts = [_uvz(u, v, 24.2) for u, v in eave_ring]
    verts.extend([_uvz(24.0, -2.65, 42.8), _uvz(34.2, -2.65, 41.2)])
    s = len(m.verts)
    m.verts.extend(verts)
    m.add_faces(s, [
        (0, 1, 8, 7), (1, 2, 8), (2, 3, 8), (3, 4, 8), (4, 5, 8), (5, 6, 7, 8),
    ], mats["tile_green"])
    # Polychromatic glazed-tile bands following the faceted apse roof slopes.
    if lod < 2:
        for t, band_mat in ((0.16, mats["tile_dark"]), (0.34, mats["tile_ochre"]),
                            (0.52, mats["tile_green"])):
            pts = []
            for u, v in eave_ring:
                uu = u + (29.0 - u) * t * 0.55
                vv = v + (-2.65 - v) * t
                zz = 24.2 + (42.0 - 24.2) * t
                pts.append(_uvz(uu, vv, zz + 0.09))
            for i in range(len(pts)):
                m.beam(pts[i], pts[(i + 1) % len(pts)], 0.20, band_mat, sides=4)
    # Radiating buttresses around the main apse matching OSM vertices
    for bx, by in ((36.5, -12.6), (41.6, -7.1), (42.0, 1.4), (36.6, 7.2), (29.7, -13.0), (29.7, 7.6)):
        _box_uv(m, bx - 0.9, bx + 0.9, by - 0.9, by + 0.9, BASE, 23.6, trim)
        _pinnacle_uv(m, bx, by, 23.6, 5.2, 1.2, trim, lod)
        if lod < 2:
            dx, dy = bx - 32.5, by + 2.65
            ll = math.hypot(dx, dy)
            wx, wy = bx - 2.8 * dx / ll, by - 2.8 * dy / ll
            m.beam(_uvz(bx, by, 21.6), _uvz(wx, wy, 24.0), 0.56, trim, sides=4,
                   end_width=0.72)
            m.beam(_uvz(bx, by, 18.6), _uvz(wx, wy, 21.7), 0.42, trim, sides=4,
                   end_width=0.54)
    if lod < 2:
        for wu, wv, nu, nv in (
            (30.0, -11.55, 0.0, -1.0), (37.6, -9.4, 0.65, -0.76),
            (40.6, -3.5, 0.99, -0.10), (38.8, 3.0, 0.78, 0.62),
            (32.8, 6.26, -0.10, 0.99), (26.8, 6.26, 0.0, 1.0),
        ):
            _pointed_win_uv(m, wu, wv, 5.5, 2.5, 14.5, nu, nv, void, trim, lod)

    # 2. South side polygonal apse (u = 23.0..27.7, v = -21.8..-13.5)
    s_apse = [
        (23.0, -21.85), (26.86, -18.65), (27.71, -13.65), (24.0, -11.55),
    ]
    _poly_uv(m, s_apse, BASE, 1.5, plinth)
    _poly_uv(m, s_apse, 1.5, 20.6, stone)
    # Faceted hipped roof on south apse tucked cleanly below nave eave/slope
    se = [(24.2, -21.95), (27.0, -18.7), (27.9, -13.6), (24.2, -11.5)]
    sv = [_uvz(u, v, 20.6) for u, v in se] + [_uvz(24.4, -16.8, 25.8)]
    ss = len(m.verts)
    m.verts.extend(sv)
    m.add_faces(ss, [(0, 1, 4), (1, 2, 4), (2, 3, 4), (3, 0, 4)], mats["tile_red"])
    for bx, by in ((24.5, -22.9), (28.7, -18.2)):
        _box_uv(m, bx - 0.85, bx + 0.85, by - 0.85, by + 0.85, BASE, 20.4, trim)

    # 3. North side polygonal apse (u = 24.0..27.7, v = +6.2..+16.2)
    n_apse = [
        (24.0, 6.26), (27.71, 8.35), (27.53, 11.86), (24.21, 16.18),
    ]
    _poly_uv(m, n_apse, BASE, 1.5, plinth)
    _poly_uv(m, n_apse, 1.5, 20.6, stone)
    ne = [(24.2, 6.2), (27.9, 8.3), (27.7, 11.9), (24.2, 16.25)]
    nv_pts = [_uvz(u, v, 20.6) for u, v in ne] + [_uvz(24.4, 11.2, 25.8)]
    ns = len(m.verts)
    m.verts.extend(nv_pts)
    m.add_faces(ns, [(0, 1, 4), (1, 2, 4), (2, 3, 4), (3, 0, 4)], mats["tile_red"])
    _box_uv(m, 27.6, 29.2, 12.1, 13.8, BASE, 20.4, trim)

    # --- NE Sacristy / Treasury & St Stephen Chapel Annex (exact OSM wing) ---
    # Main rectangular range: u = 2.55..24.2, v = 16.4..25.15
    _box_uv(m, 2.55, 24.20, 16.40, 25.15, BASE, 1.5, plinth)
    _box_uv(m, 2.55, 24.20, 16.40, 25.15, 1.5, 14.5, stone)
    _gable_prism_u(m, 2.45, 24.30, 16.20, 25.35, 14.5, 20.2, sac_roof, stone)
    # Eastern stepped sacristy bay: u = 24.0..37.35, v = 15.8..23.8 (chamfered NE/SE corners)
    sac_east = [
        (24.0, 15.85), (35.18, 15.80), (37.42, 18.39),
        (37.23, 21.82), (35.38, 23.51), (24.0, 23.92),
    ]
    _poly_uv(m, sac_east, BASE, 1.5, plinth)
    _poly_uv(m, sac_east, 1.5, 13.8, stone)
    # Hipped roof over eastern sacristy bay
    se_r = [(24.0, 15.7), (35.3, 15.65), (37.6, 18.35), (37.4, 21.9), (35.5, 23.7), (24.0, 24.1)]
    sv_e = [_uvz(u, v, 13.8) for u, v in se_r] + [_uvz(24.0, 19.9, 19.2), _uvz(33.2, 19.8, 19.2)]
    s_se = len(m.verts)
    m.verts.extend(sv_e)
    m.add_faces(s_se, [
        (0, 1, 7, 6), (1, 2, 7), (2, 3, 7), (3, 4, 7), (4, 5, 6, 7),
    ], sac_roof)
    if lod < 2:
        for wu in (6.5, 11.5, 16.5, 21.0, 28.0, 32.5):
            vy = 25.15 if wu < 24.0 else 23.75
            _pointed_win_uv(m, wu, vy, 5.2, 1.9, 6.2, 0, 1, void, trim, lod)


def build(m, lod: int):
    mats = {
        # Warm weathered Medvednica limestone, all channels <=0.43 linear RGB.
        "stone": material("ZagrebLimestone", (0.355, 0.315, 0.245), 0.88),
        "trim": material("ZagrebLimestoneTrim", (0.420, 0.380, 0.300), 0.85),
        "stone_dark": material("ZagrebWeatheredCourse", (0.240, 0.220, 0.180), 0.93),
        "plinth": material("ZagrebPlinth", (0.200, 0.180, 0.150), 0.94),
        # Bollé's 1884-1961 polychromatic glazed roof tiles (rich deep glaze)
        "tile_green": material("ZagrebGlazedGreen", (0.090, 0.210, 0.130), 0.48),
        "tile_red": material("ZagrebGlazedRed", (0.340, 0.120, 0.080), 0.48),
        "tile_ochre": material("ZagrebGlazedOchre", (0.420, 0.355, 0.220), 0.50),
        "tile_dark": material("ZagrebGlazedDark", (0.120, 0.100, 0.090), 0.54),
        "sac_roof": material("ZagrebSacristyTile", (0.400, 0.180, 0.110), 0.78),
        "void": material("ZagrebWindowVoid", (0.040, 0.040, 0.050), 0.82),
        "bronze": material("ZagrebBronzePortal", (0.140, 0.120, 0.100), 0.55, metallic=0.40),
        "gold": material("ZagrebGildedCross", (0.420, 0.335, 0.140), 0.32, metallic=0.80),
    }
    _build_tower(m, -33.75, -15.05, mats, lod)
    _build_tower(m, -33.75, 10.58, mats, lod)
    _build_west_front(m, mats, lod)
    _build_nave_and_apses(m, mats, lod)


if __name__ == "__main__":
    export("zagreb-cathedral", SIZE, build, grade=_uv(-39.5, VC))
