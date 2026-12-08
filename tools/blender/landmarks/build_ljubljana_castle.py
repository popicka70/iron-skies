"""Ljubljana Castle (Ljubljanski grad) — mid-1944 state (spec 0010, yugoslavia-nw-1944).

15th-century Habsburg hilltop fortress on Castle Hill (Grajski grič, 376 m MSL)
rebuilt under Emperor Frederick III, with St George's Chapel (1489), the
Palatium and Estates Hall ranges enclosing a central courtyard (~35 x 25 m),
corner defensive towers (Erasmus Tower, Frederick's Tower, Pentagonal Tower,
Pipers' Tower), and the iconic 1848 stone Observation/Clock Tower (Razgledni
stolp, ~31 m above courtyard prior to its 1982 +1.2 m height increase).

Mid-1944 state:
- Intact hilltop fortress (served as a penitentiary 1813-1945) with plain
  architectural exteriors (no occupation flags, banners or insignia).
- Modern post-war/2006 glass funicular upper station (way/270479187) omitted.

OSM anchor: way/5821190 in slovenia-261204.osm.pbf (6,925.4 m2, oriented
envelope 116.262 x 92.626 m, long edge bearing 16.0957 deg; +X NNE along the
castle hill ridge, +Y WNW overlooking the Ljubljanica & Old Town). Subparts
traced from the pinned extract: inner courtyard way/174281987, Clock Tower
way/174383028, St George's Chapel way/896673641.
Height source: europe-30m-tiles-1944 (centre 376.57 m MSL, ring 368.57..374.83 m,
6.26 m span on steep hilltop). Seated with ground_fit = "max_skirt" and flared
battered stone retaining walls (BASE = -18.0 m) covering the runtime skirt.
"""
from __future__ import annotations

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from landmark_mesh import export, material
from masonry import section

SIZE = (116.262, 92.626)
BASE = -18.0

# Exact outer perimeter from way/5821190 (CCW in OBB-local metres)
OUTER_RING = [
    (-38.49, 28.06), (-42.39, 30.40), (-45.45, 30.03), (-47.61, 28.48),
    (-51.60, 23.19), (-58.13, 13.65), (-50.34, -2.06), (-40.97, -13.00),
    (-35.21, -8.52), (-24.61, -25.71), (-15.53, -32.24), (-18.89, -38.64),
    (-15.82, -46.31), (-7.90, -43.74), (-5.24, -39.03), (5.32, -39.90),
    (34.05, -44.62), (45.81, -46.31), (48.68, -45.59), (50.66, -43.57),
    (51.39, -40.77), (50.58, -37.90), (48.58, -35.92), (47.26, -35.31),
    (54.97, 0.86), (57.35, 2.80), (58.13, 5.54), (57.30, 8.29),
    (55.13, 10.16), (52.29, 10.55), (50.91, 10.13), (39.88, 31.02),
    (15.22, 41.96), (6.22, 46.31), (2.09, 37.72), (-35.58, 25.35),
]

# Simplified courtyard polygon from way/174281987 (for dark gravel courtyard slab)
COURT_RING = [
    (39.8, -34.2), (31.8, -31.8), (9.9, -25.2), (5.7, -37.2),
    (-3.9, -36.2), (-12.5, -31.4), (-8.4, -21.6), (-23.2, -4.2),
    (-29.2, -7.2), (-36.3, -2.6), (-47.4, 14.4), (-52.8, 11.4),
    (-54.8, 15.1), (-49.8, 21.8), (-46.5, 19.4), (-40.2, 9.6),
    (-36.2, 8.6), (-33.5, 10.6), (-33.3, 14.5), (-34.6, 16.4),
    (-3.5, 26.6), (6.1, 25.6), (38.0, 13.3), (44.4, 11.2), (48.4, 2.2),
]


def _rot(cx: float, cy: float, ang: float, lx: float, ly: float) -> tuple[float, float]:
    c, s = math.cos(ang), math.sin(ang)
    return (cx + lx * c - ly * s, cy + lx * s + ly * c)


def _poly_prism(m, pts, z0: float, z1: float, mat, *, flare0: float = 1.0, flare1: float = 1.0):
    cx = sum(p[0] for p in pts) / len(pts)
    cy = sum(p[1] for p in pts) / len(pts)
    lo = [(cx + (x - cx) * flare0, cy + (y - cy) * flare0, z0) for x, y in pts]
    hi = [(cx + (x - cx) * flare1, cy + (y - cy) * flare1, z1) for x, y in pts]
    m.prism(lo, hi, mat)


def _ring_block(m, cx: float, cy: float, r: float, a: float, half: float,
                thick: float, z0: float, z1: float, mat):
    """A small tangential block (merlon, corbel) on a circular tower rim."""
    p0 = (cx + (r - thick) * math.cos(a - half), cy + (r - thick) * math.sin(a - half))
    p1 = (cx + (r - thick) * math.cos(a + half), cy + (r - thick) * math.sin(a + half))
    p2 = (cx + r * math.cos(a + half), cy + r * math.sin(a + half))
    p3 = (cx + r * math.cos(a - half), cy + r * math.sin(a - half))
    m.prism([(x, y, z0) for x, y in (p0, p1, p2, p3)],
            [(x, y, z1) for x, y in (p0, p1, p2, p3)], mat)


def _wing_window(m, cx, cy, ang, side, u, z, mats, lod, *, timber_shutter=False):
    """Recessed arched courtyard/outer window with stone sill, mullion and shutter."""
    tx, ty = math.cos(ang), math.sin(ang)
    nx, ny = -side * math.sin(ang), side * math.cos(ang)

    def at(dx, dz, out):
        return (cx + u * tx + dx * tx + nx * out, cy + u * ty + dx * ty + ny * out, z + dz)

    w = 0.58
    zs = 1.65
    n = 6
    pts = [at(-w, 0.0, 0.03), at(w, 0.0, 0.03), at(w, zs, 0.03)]
    for i in range(1, n):
        a = math.pi * i / n
        pts.append(at(w * math.cos(a), zs + w * math.sin(a), 0.03))
    for i in range(n - 1, -1, -1):
        a = math.pi * i / n
        pts.append(at(-w * math.cos(a), zs + w * math.sin(a), 0.03))
    m.add(pts, [tuple(range(len(pts)))], mats["void"])
    if lod < 2:
        # Projecting sill and one stone mullion read the reveal at distance.
        m.beam(at(-w - 0.16, -0.06, 0.12), at(w + 0.16, -0.06, 0.12), 0.22, mats["trim"], depth=0.30)
        m.beam(at(0.0, 0.10, 0.09), at(0.0, 1.45, 0.09), 0.10, mats["trim"], depth=0.16)
        if lod == 0:
            if timber_shutter:
                m.beam(at(-w - 0.36, 0.12, 0.07), at(-w - 0.36, zs + 0.25, 0.07),
                       0.48, mats["timber"], depth=0.15)
            else:
                m.beam(at(0.0, 0.10, 0.13), at(0.0, 1.45, 0.13), 0.05, mats["iron"], sides=4)


def _wing_range(m, p0: tuple[float, float], p1: tuple[float, float],
                width: float, z_wall: float, z_ridge: float,
                mats, lod: int,
                *, stone: str = "stone", roof: str = "roof",
                inset_hip: float = 2.8, windows_both: bool = True,
                oriels: bool = False, dormers: bool = True):
    """Build one distinct castle wing block along p0->p1 with its own pitched/hipped roof."""
    dx, dy = p1[0] - p0[0], p1[1] - p0[1]
    L = math.hypot(dx, dy)
    if L < 1.0:
        return
    ang = math.atan2(dy, dx)
    cx, cy = 0.5 * (p0[0] + p1[0]), 0.5 * (p0[1] + p1[1])
    hl = 0.5 * L
    hw = 0.5 * width
    mat_wall = mats[stone]
    mat_roof = mats[roof]
    mat_trim = mats["trim"]

    def rect(hw_, hl_, off=0.0):
        return [_rot(cx, cy, ang, x, y) for x, y in
                ((-hl_ - off, -hw_ - off), (hl_ + off, -hw_ - off),
                 (hl_ + off, hw_ + off), (-hl_ - off, hw_ + off))]

    # Stone foundation & main masonry body
    pts = rect(hw, hl)
    m.prism([(x, y, BASE) for x, y in pts], [(x, y, 0.2) for x, y in pts], mats["stone_dark"])
    m.prism([(x, y, 0.2) for x, y in pts], [(x, y, z_wall) for x, y in pts], mat_wall)
    # Battered plinth band and mid-wall string course.
    pp = rect(hw, hl, 0.12)
    m.prism([(x, y, 0.2) for x, y in pp], [(x, y, 1.25) for x, y in pp], mat_trim)
    sp = rect(hw, hl, 0.10)
    zsc = z_wall * 0.55
    m.prism([(x, y, zsc) for x, y in sp], [(x, y, zsc + 0.32) for x, y in sp], mat_trim)
    # Stone cornice band at eave
    pe = rect(hw, hl, 0.3)
    m.prism([(x, y, z_wall - 0.6) for x, y in pe], [(x, y, z_wall + 0.2) for x, y in pe], mat_trim)

    # Steep hipped roof over this wing
    hi_l = max(0.5, hl - inset_hip)
    r_lo = [(x, y, z_wall + 0.15) for x, y in pe]
    r_hi = [
        (*_rot(cx, cy, ang, -hi_l, -0.12), z_ridge),
        (*_rot(cx, cy, ang, hi_l, -0.12), z_ridge),
        (*_rot(cx, cy, ang, hi_l, 0.12), z_ridge),
        (*_rot(cx, cy, ang, -hi_l, 0.12), z_ridge),
    ]
    m.prism(r_lo, r_hi, mat_roof)
    # Clay-tile ridge, courses and eaves (attached to the roof planes).
    m.beam(_rot(cx, cy, ang, -hi_l, 0.0) + (z_ridge + 0.10,),
           _rot(cx, cy, ang, hi_l, 0.0) + (z_ridge + 0.10,),
           0.42, mats["roof_dark"], depth=0.35, sides=4)
    if lod < 2:
        m.beam(_rot(cx, cy, ang, -hl, -(hw + 0.28)) + (z_wall + 0.12,),
               _rot(cx, cy, ang, hl, -(hw + 0.28)) + (z_wall + 0.12,),
               0.18, mat_trim, depth=0.24, sides=4)
        m.beam(_rot(cx, cy, ang, -hl, hw + 0.28) + (z_wall + 0.12,),
               _rot(cx, cy, ang, hl, hw + 0.28) + (z_wall + 0.12,),
               0.18, mat_trim, depth=0.24, sides=4)
    if L > 10.0:
        # Horizontal clay-tile courses parallel to the ridge (2-3 per slope).
        courses = (0.30, 0.58, 0.84) if lod == 0 else (0.46, 0.76)
        for t in courses:
            v = (hw + 0.24) + (0.12 - (hw + 0.24)) * t
            z = (z_wall + 0.18) + (z_ridge - (z_wall + 0.18)) * t
            for side in (-1, 1):
                m.beam(_rot(cx, cy, ang, -hl + 0.2, side * v) + (z,),
                       _rot(cx, cy, ang, hl - 0.2, side * v) + (z,),
                       0.07, mats["roof_tile"], depth=0.05, sides=4)

    # Dormers on both roof slopes.
    if dormers and lod < 2 and L > 15.0 and z_ridge - z_wall > 3.2:
        n_d = max(1, int(L / 8.0))
        for i in range(n_d):
            u = -hl + (i + 0.5) * L / n_d
            for side in (-1, 1):
                v_face = side * (hw * 0.62)
                v_back = v_face - side * 1.55
                t = (abs(v_face) - 0.12) / max(0.1, (hw + 0.3 - 0.12))
                z_surf = z_ridge + (z_wall + 0.15 - z_ridge) * t
                z_b = z_surf - 0.18
                z_t = z_b + 1.35
                front = [_rot(cx, cy, ang, u + a, v) for a, v in
                         ((-0.82, v_face), (0.82, v_face), (0.82, v_back), (-0.82, v_back))]
                m.prism([(x, y, z_b) for x, y in front], [(x, y, z_t) for x, y in front], mat_wall)
                # Small gabled dormer roof, ridge running into the slope.
                ridge = [_rot(cx, cy, ang, -0.08, v_face + side * 0.12),
                         _rot(cx, cy, ang, 0.08, v_face + side * 0.12),
                         _rot(cx, cy, ang, 0.08, v_back), _rot(cx, cy, ang, -0.08, v_back)]
                m.prism([(x, y, z_t) for x, y in front], [(x, y, z_t + 0.80) for x, y in ridge],
                        mats["roof_dark"])
                # Dark dormer window on the outward face.
                if side > 0:
                    face_pts = [_rot(cx, cy, ang, u - 0.38, v_face + 0.03),
                                _rot(cx, cy, ang, u + 0.38, v_face + 0.03)]
                else:
                    face_pts = [_rot(cx, cy, ang, u + 0.38, v_face - 0.03),
                                _rot(cx, cy, ang, u - 0.38, v_face - 0.03)]
                fx0, fy0 = face_pts[0]
                fx1, fy1 = face_pts[1]
                m.add([(fx0, fy0, z_b + 0.15), (fx1, fy1, z_b + 0.15),
                       (fx1, fy1, z_t - 0.15), (fx0, fy0, z_t - 0.15)], [(0, 1, 2, 3)], mats["void"])

    # Windows & brick-trimmed bay oriels along facade (ref_3.jpg!)
    if lod < 2 and L > 10.0:
        n_win = max(2, int(L / 6.5))
        sides = (-1, 1) if windows_both else (1,)
        for side in sides:
            for i in range(n_win):
                u = -hl + (i + 0.5) * L / n_win
                for wz in (z_wall - 3.6, z_wall - 7.4):
                    if wz < 1.5:
                        continue
                    _wing_window(m, cx, cy, ang, side, u, wz, mats, lod,
                                 timber_shutter=(i % 2 == 1))
                # Corbelled brick-plaster oriels on the upper outer wall (ref_3.jpg!)
                if oriels and side == 1 and lod == 0 and i % 2 == 1:
                    ox, oy = _rot(cx, cy, ang, u, hw + 0.55)
                    ob = [_rot(ox, oy, ang, lx, ly) for lx, ly in
                          ((-1.2, -0.6), (1.2, -0.6), (1.2, 0.6), (-1.2, 0.6))]
                    m.prism([(x, y, z_wall - 4.4) for x, y in ob],
                            [(x, y, z_wall - 0.8) for x, y in ob], mat_trim)
                    m.prism([(x, y, z_wall - 0.8) for x, y in ob],
                            [(x, y, z_wall + 0.05) for x, y in ob], mats["roof_dark"])
                    wx0, wy0 = _rot(cx, cy, ang, u, hw + 1.16)
                    m.add([(wx0 - math.cos(ang) * 0.45, wy0 - math.sin(ang) * 0.45, z_wall - 3.5),
                           (wx0 + math.cos(ang) * 0.45, wy0 + math.sin(ang) * 0.45, z_wall - 3.5),
                           (wx0 + math.cos(ang) * 0.45, wy0 + math.sin(ang) * 0.45, z_wall - 1.4),
                           (wx0 - math.cos(ang) * 0.45, wy0 - math.sin(ang) * 0.45, z_wall - 1.4)],
                          [(0, 1, 2, 3)], mats["void"])


def _round_bastion(m, cx: float, cy: float, r: float, z_wall: float, z_apex: float,
                   mats, lod: int):
    """Cylindrical rubble-stone corner tower (Erasmus / Frederick's) with steep conical roof."""
    segs = (16, 12, 8)[lod]
    stone = mats["stone_dark"]
    trim = mats["trim"]
    section(m, cx, cy, [(BASE, r * 1.14), (0.0, r * 1.05), (5.0, r * 1.01), (z_wall, r)], stone, segs)
    # Three string courses and a corbelled crenellated gallery under the cone.
    for z in (5.0, z_wall * 0.55, z_wall - 2.6):
        section(m, cx, cy, [(z, r + 0.20), (z + 0.28, r + 0.20)], trim, segs)
    section(m, cx, cy, [(z_wall - 1.35, r + 0.02), (z_wall - 0.85, r + 0.55),
                        (z_wall - 0.35, r + 0.62)], trim, segs)
    if lod < 2:
        nm = 12 if lod == 0 else 8
        for k in range(nm):
            _ring_block(m, cx, cy, r + 0.62, k * math.tau / nm, math.pi / nm * 0.62,
                        0.55, z_wall - 0.35, z_wall + 0.35, trim)
        # Two tiers of deep-set arrow loops.
        for tier, (za, zb) in enumerate(((z_wall - 4.6, z_wall - 2.9),
                                         (z_wall * 0.52, z_wall * 0.52 + 1.5))):
            for k in range(4):
                a = k * math.tau / 4 + 0.4
                ca, sa = math.cos(a), math.sin(a)
                tx, ty = -sa * 0.42, ca * 0.42
                ox, oy = cx + (r + 0.03) * ca, cy + (r + 0.03) * sa
                m.add([(ox - tx, oy - ty, za), (ox + tx, oy + ty, za),
                       (ox + tx, oy + ty, zb), (ox - tx, oy - ty, zb)], [(0, 1, 2, 3)], mats["void"])
                m.beam((ox - tx * 1.25, oy - ty * 1.25, za - 0.12),
                       (ox + tx * 1.25, oy + ty * 1.25, za - 0.12), 0.16, trim, depth=0.22, sides=4)
    section(m, cx, cy, [(z_wall + 0.25, r + 0.48), (z_apex, 0.12)], mats["roof_dark"], segs)


def _clock_tower(m, mats, lod: int):
    """Iconic 1848 stone Observation / Clock Tower (way/174383028, ~31 m pre-1982 height)."""
    # Exact centre and orientation from way/174383028: (-47.2, 23.6), ~6.5 x 6.5 m square
    cx, cy = -47.2, 23.6
    ang = math.radians(-37.0)
    hw = 3.55
    stucco = mats["tower_stucco"]
    stone = mats["stone_dark"]
    trim = mats["trim"]
    void = mats["void"]
    clock_white = mats["clock_white"]

    def sq(h, off=0.0):
        return [_rot(cx, cy, ang, x, y) for x, y in
                ((-h - off, -h - off), (h + off, -h - off), (h + off, h + off), (-h - off, h + off))]

    # Lower rubble-stone base integrated into SW bastion (z = BASE..11.5 m)
    pts_b = sq(hw, 0.3)
    m.prism([(x, y, BASE) for x, y in pts_b], [(x, y, 11.5) for x, y in pts_b], stone)
    # Tall pale-cream stucco shaft rising prominently above the castle roofs (z = 11.5..30.0 m)
    pts_s = sq(hw)
    m.prism([(x, y, 11.5) for x, y in pts_s], [(x, y, 30.0) for x, y in pts_s], stucco)
    # Corner pilasters, belt courses and a moulded cornice.
    if lod < 2:
        for sx in (-1, 1):
            for sy in (-1, 1):
                q = [_rot(cx, cy, ang, x, y) for x, y in
                     ((sx * hw - 0.34, sy * hw - 0.34), (sx * hw + 0.34, sy * hw - 0.34),
                      (sx * hw + 0.34, sy * hw + 0.34), (sx * hw - 0.34, sy * hw + 0.34))]
                m.prism([(x, y, 12.0) for x, y in q], [(x, y, 29.6) for x, y in q], trim)
        for zz in (17.4, 23.2):
            q = sq(hw, 0.14)
            m.prism([(x, y, zz) for x, y in q], [(x, y, zz + 0.30) for x, y in q], trim)

    # Recessed louvered bell arches on the four faces below the clock stage.
    if lod < 2:
        for side in range(4):
            p_a = pts_s[side]
            p_b = pts_s[(side + 1) % 4]
            ex, ey = p_b[0] - p_a[0], p_b[1] - p_a[1]
            el = math.hypot(ex, ey)
            tx, ty = ex / el, ey / el
            nx, ny = ty, -tx
            mx, my = 0.5 * (p_a[0] + p_b[0]), 0.5 * (p_a[1] + p_b[1])
            for off in (-0.95, 0.95):
                bx, by = mx + tx * off, my + ty * off
                pts = [(bx - tx * 0.38 + nx * 0.03, by - ty * 0.38 + ny * 0.03, 19.6),
                       (bx + tx * 0.38 + nx * 0.03, by + ty * 0.38 + ny * 0.03, 19.6),
                       (bx + tx * 0.38 + nx * 0.03, by + ty * 0.38 + ny * 0.03, 22.4),
                       (bx + tx * 0.30 + nx * 0.03, by + ty * 0.30 + ny * 0.03, 22.9),
                       (bx + nx * 0.03, by + ny * 0.03, 23.35),
                       (bx - tx * 0.30 + nx * 0.03, by - ty * 0.30 + ny * 0.03, 22.9),
                       (bx - tx * 0.38 + nx * 0.03, by - ty * 0.38 + ny * 0.03, 22.4)]
                m.add(pts, [tuple(range(len(pts)))], void)
                for zz in (20.2, 20.9, 21.6, 22.3):
                    m.beam((bx - tx * 0.30 + nx * 0.08, by - ty * 0.30 + ny * 0.08, zz),
                           (bx + tx * 0.30 + nx * 0.08, by + ty * 0.30 + ny * 0.08, zz),
                           0.10, trim, depth=0.15, sides=4)
                m.beam((bx - tx * 0.48 + nx * 0.10, by - ty * 0.48 + ny * 0.10, 19.45),
                       (bx + tx * 0.48 + nx * 0.10, by + ty * 0.48 + ny * 0.10, 19.45),
                       0.16, trim, depth=0.22, sides=4)

    # Corbelled machicolated gallery & crenellated parapet crown (z = 30.0..32.8 m)
    pts_c = sq(hw, 0.65)
    m.prism([(x, y, 29.4) for x, y in pts_s], [(x, y, 30.4) for x, y in pts_c], trim)
    if lod < 2:
        # Corbels under the machicolation.
        for side in range(4):
            p_a = pts_s[side]
            p_b = pts_s[(side + 1) % 4]
            for k in range(5):
                t = (k + 0.5) / 5.0
                mx = p_a[0] + (p_b[0] - p_a[0]) * t
                my = p_a[1] + (p_b[1] - p_a[1]) * t
                m.block(mx, my, 29.5, 0.4, 0.55, 0.9, trim)
    m.prism([(x, y, 30.4) for x, y in pts_c], [(x, y, 32.0) for x, y in pts_c], stucco)
    # Merlons around top parapet (plain viewing platform — NO flags in 1944!)
    if lod < 2:
        for side in range(4):
            a0 = pts_c[side]
            a1 = pts_c[(side + 1) % 4]
            for k in range(4):
                t0 = (k + 0.15) / 4.0
                t1 = (k + 0.65) / 4.0
                mx0 = a0[0] + (a1[0] - a0[0]) * t0
                my0 = a0[1] + (a1[1] - a0[1]) * t0
                mx1 = a0[0] + (a1[0] - a0[0]) * t1
                my1 = a0[1] + (a1[1] - a0[1]) * t1
                m.beam((mx0, my0, 32.4), (mx1, my1, 32.4), 0.72, stucco, depth=0.9, sides=4)

    # Four white circular clock faces (z = 26.8 m) + paired arched windows below (z = 22.0 m)
    if lod < 2:
        for side in range(4):
            p_a = pts_s[side]
            p_b = pts_s[(side + 1) % 4]
            ex, ey = p_b[0] - p_a[0], p_b[1] - p_a[1]
            el = math.hypot(ex, ey)
            tx, ty = ex / el, ey / el
            nx, ny = ty, -tx  # outward normal for CCW pts_s
            mx, my = 0.5 * (p_a[0] + p_b[0]), 0.5 * (p_a[1] + p_b[1])
            # White round clock disc with a projecting stone ring and hour marks.
            segs = 16 if lod == 0 else 10
            r_c = 1.45
            p_clk = [
                (mx + nx * 0.10 + tx * r_c * math.cos(i * math.tau / segs),
                 my + ny * 0.10 + ty * r_c * math.cos(i * math.tau / segs),
                 26.8 + r_c * math.sin(i * math.tau / segs))
                for i in range(segs)
            ]
            m.add(p_clk, [tuple(range(segs))], clock_white)
            rp0, rp1 = [], []
            for i in range(segs):
                a = math.tau * i / segs
                rp0.append((mx + nx * 0.08 + tx * r_c * math.cos(a),
                            my + ny * 0.08 + ty * r_c * math.cos(a),
                            26.8 + r_c * math.sin(a)))
                rp1.append((mx + nx * 0.14 + tx * (r_c + 0.14) * math.cos(a),
                            my + ny * 0.14 + ty * (r_c + 0.14) * math.cos(a),
                            26.8 + (r_c + 0.14) * math.sin(a)))
            m.prism(rp0, rp1, trim)
            if lod == 0:
                m.beam((mx + nx * 0.17, my + ny * 0.17, 26.8),
                       (mx + nx * 0.17, my + ny * 0.17, 27.9), 0.16, void, sides=4)
                m.beam((mx + nx * 0.17, my + ny * 0.17, 26.8),
                       (mx + nx * 0.17 + tx * 0.9, my + ny * 0.17 + ty * 0.9, 27.0), 0.16, void, sides=4)
            # Paired dark arched windows below clock
            for off in (-0.65, 0.65):
                wx, wy = mx + nx * 0.08 + tx * off, my + ny * 0.08 + ty * off
                m.add([
                    (wx - tx * 0.36, wy - ty * 0.36, 21.4),
                    (wx + tx * 0.36, wy + ty * 0.36, 21.4),
                    (wx + tx * 0.36, wy + ty * 0.36, 23.3),
                    (wx + tx * 0.22, wy + ty * 0.22, 23.8),
                    (wx, wy, 24.0),
                    (wx - tx * 0.22, wy - ty * 0.22, 23.8),
                    (wx - tx * 0.36, wy - ty * 0.36, 23.3),
                ], [(0, 1, 2, 3, 4, 5, 6)], void)
                m.beam((wx - tx * 0.45 + nx * 0.10, wy - ty * 0.45 + ny * 0.10, 21.3),
                       (wx + tx * 0.45 + nx * 0.10, wy + ty * 0.45 + ny * 0.10, 21.3),
                       0.14, trim, depth=0.20, sides=4)


def _chapel_apse(m, ccx, ccy, ang, uc, r, z_wall, z_ap, mats, lod):
    """Half-octagonal Gothic chapel apse protruding from the chapel's east end."""
    n = 6

    def pt(u, v):
        return _rot(ccx, ccy, ang, u, v)

    arc = [pt(uc + r * math.cos(-math.pi / 2 + math.pi * i / n),
              r * math.sin(-math.pi / 2 + math.pi * i / n)) for i in range(n + 1)]
    pts = [pt(uc, -r + 0.1)] + arc
    m.prism([(x, y, BASE) for x, y in pts], [(x, y, z_wall) for x, y in pts], mats["stone"])
    # Facet buttresses and lancet recesses.
    if lod < 2:
        for i in range(1, n, 2):
            t = -math.pi / 2 + math.pi * i / n
            bx, by = pt(uc + (r + 0.02) * math.cos(t), (r + 0.02) * math.sin(t))
            tx, ty = -math.sin(t + ang), math.cos(t + ang)
            m.beam((bx - tx * 0.28, by - ty * 0.28, BASE + 1.0),
                   (bx - tx * 0.28, by - ty * 0.28, z_wall + 0.6),
                   0.55, mats["trim"], depth=0.5, sides=4)
            m.add([(bx - tx * 0.26, by - ty * 0.26, z_wall - 3.6),
                   (bx + tx * 0.26, by + ty * 0.26, z_wall - 3.6),
                   (bx + tx * 0.26, by + ty * 0.26, z_wall - 0.6),
                   (bx - tx * 0.26, by - ty * 0.26, z_wall - 0.6)], [(0, 1, 2, 3)], mats["void"])
    # Faceted stone apse roof.
    apex = pt(uc, 0.0)
    rr0 = [pt(uc + (r + 0.25) * math.cos(-math.pi / 2 + math.pi * i / n),
              (r + 0.25) * math.sin(-math.pi / 2 + math.pi * i / n)) for i in range(n + 1)]
    rr1 = [(apex[0] + (x - apex[0]) * 0.20, apex[1] + (y - apex[1]) * 0.20) for x, y in rr0]
    m.prism([(x, y, z_wall) for x, y in rr0], [(x, y, z_ap) for x, y in rr1], mats["roof_dark"])


def build(m, lod: int):
    mats = {
        # Weathered Carniolan grey-brown rubble stone (ref_2.jpg & ref_3.jpg)
        "stone": material("LjubljanaCastleStone", (0.31, 0.28, 0.23), 0.90),
        "stone_dark": material("LjubljanaCastleRubble", (0.23, 0.20, 0.16), 0.93),
        "trim": material("LjubljanaCastleQuoin", (0.38, 0.35, 0.29), 0.88),
        # Warm muted cream stucco for the 1848 Clock Tower (reads clean against dark roofs/hills)
        "tower_stucco": material("LjubljanaTowerStucco", (0.42, 0.39, 0.33), 0.86),
        "clock_white": material("LjubljanaClockDial", (0.72, 0.70, 0.64), 0.80),
        # Dark brown-terracotta pitched castle roofs (ref_2.jpg & ref_3.jpg)
        "roof": material("LjubljanaCastleRoof", (0.28, 0.15, 0.11), 0.78),
        "roof_dark": material("LjubljanaTowerRoof", (0.22, 0.13, 0.10), 0.76),
        "roof_tile": material("LjubljanaRoofTileCourses", (0.30, 0.165, 0.125), 0.82),
        # Muted grey-ochre stone/gravel courtyard deck (no bright glare)
        "court": material("LjubljanaCourtyard", (0.28, 0.27, 0.24), 0.96),
        "void": material("LjubljanaWindowVoid", (0.04, 0.04, 0.05), 0.82),
        "timber": material("LjubljanaWindowShutter", (0.20, 0.15, 0.11), 0.88),
        "iron": material("LjubljanaWindowBars", (0.10, 0.10, 0.10), 0.72, 0.25),
    }

    # 1. Flared battered hillside retaining podium covering the exact OSM outer ring
    #    (flared 1.045 at BASE=-18 m -> 1.015 at z=-0.05 so it encloses BuildLandmarkSkirt)
    _poly_prism(m, OUTER_RING, BASE, -0.05, mats["stone_dark"], flare0=1.045, flare1=1.015)
    # Coursed Carniolan ashlar bands on the battered retaining wall.
    if lod < 2:
        for k in range(6):
            z = BASE + 1.8 + k * 2.7
            if z > -0.6:
                break
            t = (z - BASE) / (-0.05 - BASE)
            flare = 1.045 + (1.015 - 1.045) * t + 0.006
            _poly_prism(m, OUTER_RING, z, z + 0.34, mats["trim"], flare0=flare, flare1=flare)
        # Battered buttress ribs rooted in the hillside.
        for i in range(2, len(OUTER_RING), 3):
            x, y = OUTER_RING[i]
            cx = sum(p[0] for p in OUTER_RING) / len(OUTER_RING)
            cy = sum(p[1] for p in OUTER_RING) / len(OUTER_RING)
            dx, dy = x - cx, y - cy
            dl = math.hypot(dx, dy)
            nx, ny = dx / dl, dy / dl
            m.beam((cx + dx * 1.055, cy + dy * 1.055, BASE),
                   (cx + dx * 1.025, cy + dy * 1.025, -0.5),
                   2.1, mats["stone_dark"], depth=1.3, sides=4)
    # Dark muted gravel/cobble courtyard floor slab covering the castle plateau cleanly
    _poly_prism(m, OUTER_RING, -0.05, 0.35, mats["court"], flare0=1.00, flare1=1.00)
    if lod == 0:
        # Radial cobble joint lines on the courtyard.
        for i in range(14):
            a = math.tau * i / 14
            m.beam((2.0 * math.cos(a), -2.0 * math.sin(a), 0.37),
                   (11.0 * math.cos(a), -11.0 * math.sin(a), 0.37), 0.10, mats["stone_dark"], sides=4)

    # 2. Separate perimeter castle wing ranges, each with its own pitched/hipped roof:
    # A. West / NW Palatium & Estates Hall wing (facing Old Town; with brick-trimmed bay oriels!)
    _wing_range(m, (-35.5, 22.8), (6.5, 36.2), 11.2, 13.6, 20.4, mats, lod, oriels=True)
    # NW Corner Pipers' Tower / projecting gable block at (6.2, 46.3)
    _wing_range(m, (4.0, 34.0), (14.5, 37.5), 14.5, 14.8, 22.2, mats, lod,
                roof="roof_dark", inset_hip=2.0)
    # B. North wing (from Pipers' Tower toward NE Frederick's bastion)
    _wing_range(m, (13.0, 35.5), (41.5, 23.0), 12.0, 13.2, 19.8, mats, lod)
    _wing_range(m, (39.0, 23.5), (50.5, 8.5), 11.0, 12.2, 18.2, mats, lod)
    # C. East Casemates / Rampart range (between NE bastion and SE Erasmus Tower)
    _wing_range(m, (51.5, 2.5), (44.5, -36.5), 10.2, 11.4, 17.0, mats, lod)
    # D. South-East Curtain & Entrance Gatehouse range (way/1365945709 entrance at +36, -44)
    _wing_range(m, (44.5, -40.5), (5.5, -35.0), 10.5, 11.8, 17.8, mats, lod)
    # Gatehouse tower over main SE bridge entry
    _wing_range(m, (31.0, -40.5), (40.5, -41.8), 11.0, 14.2, 20.5, mats, lod,
                stone="stone_dark", roof="roof_dark", inset_hip=1.8)
    # E. South-East Pentagonal Tower (Peterokotni stolp) & South curtain
    _wing_range(m, (5.5, -37.2), (-12.0, -35.8), 9.0, 11.0, 16.2, mats, lod)
    _wing_range(m, (-16.8, -36.0), (-11.2, -43.5), 9.6, 15.6, 22.4, mats, lod,
                stone="stone_dark", roof="roof_dark", inset_hip=1.8)
    # F. South-West Barracks / Prison Wing (curving along SW cliff face)
    _wing_range(m, (-14.5, -30.0), (-33.5, -13.0), 10.2, 12.4, 18.6, mats, lod)
    _wing_range(m, (-36.0, -10.0), (-53.5, 11.5), 11.0, 13.0, 19.4, mats, lod)

    # Pentagonal Tower projecting from the south range (distinct five-sided drum).
    if lod < 2:
        px, py = -3.0, -37.0
        prism5 = []
        for k in range(5):
            a = -math.pi / 2 + math.tau * k / 5
            prism5.append((px + 6.6 * math.cos(a), py + 6.6 * math.sin(a)))
        m.prism([(x, y, BASE) for x, y in prism5], [(x, y, 16.6) for x, y in prism5], mats["stone_dark"])
        m.prism([(x, y, 16.6) for x, y in prism5],
                [(px + (x - px) * 0.12, py + (y - py) * 0.12, 19.2) for x, y in prism5],
                mats["roof_dark"])
        for k in range(5):
            a = -math.pi / 2 + math.tau * k / 5
            if k in (0, 1, 4):
                ca, sa = math.cos(a), math.sin(a)
                m.add([(px + (6.63) * ca - 0.5, py + (6.63) * sa - 0.5, 10.2),
                       (px + (6.63) * ca + 0.5, py + (6.63) * sa + 0.5, 10.2),
                       (px + (6.63) * ca + 0.5, py + (6.63) * sa + 0.5, 13.2),
                       (px + (6.63) * ca - 0.5, py + (6.63) * sa - 0.5, 13.2)], [(0, 1, 2, 3)], mats["void"])

    # 3. St George's Chapel (Grajska kapela sv. Jurija, 1489, way/896673641, height 21 m)
    _wing_range(m, (-44.5, 20.8), (-35.0, 11.8), 8.2, 13.8, 21.0, mats, lod,
                roof="roof_dark", inset_hip=2.0, dormers=False)
    if lod < 2:
        ch_ang = math.atan2(11.8 - 20.8, -35.0 + 44.5)
        ch_cx, ch_cy = 0.5 * (-44.5 - 35.0), 0.5 * (20.8 + 11.8)
        # Two-stage buttresses on both chapel flanks.
        for t in (-0.30, 0.0, 0.30):
            for side in (-1, 1):
                u = t * math.hypot(9.5, -9.0)
                v0, v1 = side * 4.1, side * 5.45
                q = [_rot(ch_cx, ch_cy, ch_ang, x, y) for x, y in
                     ((u - 0.55, v0), (u + 0.55, v0), (u + 0.55, v1), (u - 0.55, v1))]
                m.prism([(x, y, BASE) for x, y in q], [(x, y, 9.8) for x, y in q], mats["stone"])
                q2 = [_rot(ch_cx, ch_cy, ch_ang, x, y) for x, y in
                      ((u - 0.48, v0), (u + 0.48, v0), (u + 0.48, side * 5.0), (u - 0.48, side * 5.0))]
                m.prism([(x, y, 9.8) for x, y in q2], [(x, y, 13.6) for x, y in q2], mats["stone"])
                m.prism([(x, y, 9.8) for x, y in q], [(x, y, 10.15) for x, y in q], mats["trim"])
        # Lancet windows on the flanks.
        for t in (-0.18, 0.15):
            for side in (-1, 1):
                u = t * math.hypot(9.5, -9.0)
                wx, wy = _rot(ch_cx, ch_cy, ch_ang, u, side * 4.14)
                tx, ty = math.cos(ch_ang), math.sin(ch_ang)
                nx, ny = -side * math.sin(ch_ang), side * math.cos(ch_ang)
                m.add([(wx - tx * 0.42 + nx * 0.03, wy - ty * 0.42 + ny * 0.03, 5.4),
                       (wx + tx * 0.42 + nx * 0.03, wy + ty * 0.42 + ny * 0.03, 5.4),
                       (wx + tx * 0.42 + nx * 0.03, wy + ty * 0.42 + ny * 0.03, 10.8),
                       (wx + nx * 0.03, wy + ny * 0.03, 11.58),
                       (wx - tx * 0.42 + nx * 0.03, wy - ty * 0.42 + ny * 0.03, 10.8)],
                      [(0, 1, 2, 3, 4)], mats["void"])
        # Apse on the east end.
        _chapel_apse(m, ch_cx, ch_cy, ch_ang, 6.0, 3.6, 12.6, 18.2, mats, lod)
        # Ridge bell-cote.
        bc = _rot(ch_cx, ch_cy, ch_ang, 1.9, 0.0)
        m.block(bc[0], bc[1], 20.2, 1.5, 1.5, 2.2, mats["stone"])
        m.block(bc[0], bc[1], 21.0, 0.8, 1.6, 1.2, mats["void"])
        m.prism([(bc[0] - 0.9, bc[1] - 0.9, 22.4), (bc[0] + 0.9, bc[1] - 0.9, 22.4),
                 (bc[0] + 0.9, bc[1] + 0.9, 22.4), (bc[0] - 0.9, bc[1] + 0.9, 22.4)],
                [(bc[0] - 0.1, bc[1] - 0.1, 23.4), (bc[0] + 0.1, bc[1] - 0.1, 23.4),
                 (bc[0] + 0.1, bc[1] + 0.1, 23.4), (bc[0] - 0.1, bc[1] + 0.1, 23.4)],
                mats["roof_dark"])

    # 4. Cylindrical corner bastions traced from the exact OSM arcs
    # SE Erasmus Tower (Erazmov stolp) at (46.8, -40.6)
    _round_bastion(m, 46.8, -40.6, 5.4, 16.5, 23.8, mats, lod)
    # NE Frederick's Bastion at (53.2, 5.5)
    _round_bastion(m, 53.2, 5.5, 5.2, 15.8, 22.6, mats, lod)
    # SW Bastion beside Clock Tower at (-43.2, 26.2)
    _round_bastion(m, -43.2, 26.2, 4.6, 13.6, 19.6, mats, lod)

    # 5. Iconic 1848 Observation / Clock Tower (Razgledni stolp, way/174383028)
    _clock_tower(m, mats, lod)

    # 6. Courtyard wellhead and a few stone benches (attached to the courtyard slab).
    if lod < 2:
        section(m, 12.0, -12.0, [(0.35, 0.95), (1.15, 0.95)], mats["stone"], 8)
        section(m, 12.0, -12.0, [(1.15, 0.72), (1.35, 0.72)], mats["trim"], 8)
        m.beam((11.2, -12.0, 1.35), (12.8, -12.0, 1.35), 0.22, mats["timber"], depth=0.22, sides=4)
        for bx, by in ((-2.0, 8.0), (18.0, -4.0), (-18.0, -8.0)):
            m.block(bx, by, 0.35, 2.4, 0.55, 0.45, mats["stone"])


if __name__ == "__main__":
    export("ljubljana-castle", SIZE, build)
