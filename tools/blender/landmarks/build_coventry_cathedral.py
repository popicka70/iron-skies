"""Coventry Cathedral (St Michael's) 1944 ruin (spec 0010 R11, england-wales-1944).

14th-15th century Perpendicular Gothic parish church (cathedral from 1918) in
weathered red-brown Warwickshire sandstone. Gutted by incendiary and high-explosive
bombs on the night of 14 November 1940 (Operation Moonlight Sonata): the timber roof,
vaults, interior arcades and window glazing burned away completely, leaving the
roofless outer aisle walls, empty Gothic window tracery, five-sided eastern apse,
and the intact 90 m west tower, octagonal lantern with flying buttresses, and tall
slender stone spire standing through mid-1944. Sir Basil Spence's modern cathedral
(1956-62) did not exist in 1944 and is omitted.

OSM anchor: relation/11528001 ("The Ruined Cathedral Church of St Michael") in the
pinned England extract (england-261201.osm.pbf), 2,444.1 m2 outer ring, oriented
envelope 89.069 x 41.158 m with +X bearing 100.641 deg. Inside this envelope the
medieval church axis tilts +6.00 deg counter-clockwise (compass bearing 94.64 deg,
west tower at -U, polygonal east apse at +U).

Height source: flat europe-1944 samples the 50 m wales-lake-district-1944 patch
(88.48..92.56 m MSL, span 4.08 m, centre 90.03 m); europe-30m-tiles-1944 spans
87.55..94.74 m (span 7.19 m). Deep -7.0 m sandstone footings prevent floating on
both terrain sources with no bright outer apron.
"""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from landmark_mesh import export, material
from masonry import section

SIZE = (89.069, 41.158)
BASE = -7.0
AXIS_TILT = math.radians(6.00)
CT = math.cos(AXIS_TILT)
ST = math.sin(AXIS_TILT)


def uv_to_xy(u, v):
    """Rotate cathedral-aligned (u, v) into model-local (x, y) metres."""
    return (u * CT - v * ST, u * ST + v * CT)


def make_materials():
    # Weathered Coventry red-brown Warwickshire sandstone, darkened for midday sun
    # so it reads authentic red-brown/grey-brown stone rather than pink or bright tan.
    return {
        "stone": material("WarwickshireSandstone", (0.27, 0.165, 0.12), 0.92),
        "stone_dark": material("SootWeatheredStone", (0.175, 0.115, 0.09), 0.94),
        "trim": material("SandstoneDressings", (0.33, 0.215, 0.155), 0.89),
        "soot": material("FireScorchedStone", (0.095, 0.082, 0.075), 0.96),
        "floor": material("RuinFlagstoneFloor", (0.135, 0.125, 0.115), 0.95),
        "rubble": material("BurntRubble", (0.115, 0.10, 0.092), 0.97),
        "plinth": material("StoneFootings", (0.11, 0.10, 0.095), 0.96),
        "dark": material("BelfryLouvreDark", (0.038, 0.038, 0.045), 0.88),
        "gold": material("WeathercockBronze", (0.58, 0.45, 0.16), 0.36, 0.82),
    }


def add_uv_block(m, u, v, z, du, dv, h, mat, *, top=None):
    """Axis-aligned block in cathedral (u, v) frame transformed cleanly to model (x, y)."""
    tu, tv = top if top is not None else (du, dv)

    def ring(zz, w, l):
        pts = [
            (u - w / 2.0, v - l / 2.0),
            (u + w / 2.0, v - l / 2.0),
            (u + w / 2.0, v + l / 2.0),
            (u - w / 2.0, v + l / 2.0),
        ]
        return [(*uv_to_xy(pu, pv), zz) for pu, pv in pts]

    m.prism(ring(z, du, dv), ring(z + h, tu, tv), mat)


def add_uv_poly_prism(m, uv_pts, z0, z1, mat):
    """Extrude a CCW polygon in (u, v) coordinates from z0 to z1."""
    lo = [(*uv_to_xy(u, v), z0) for u, v in uv_pts]
    hi = [(*uv_to_xy(u, v), z1) for u, v in uv_pts]
    m.prism(lo, hi, mat)


def add_uv_section(m, u, v, levels, mat, sides=8, phase=0.0):
    cx, cy = uv_to_xy(u, v)
    section(m, cx, cy, levels, mat, sides, phase + AXIS_TILT)


def add_uv_beam(m, a_uvz, b_uvz, width, mat, *, depth=None, sides=4, end_width=None):
    ax, ay = uv_to_xy(a_uvz[0], a_uvz[1])
    bx, by = uv_to_xy(b_uvz[0], b_uvz[1])
    m.beam((ax, ay, a_uvz[2]), (bx, by, b_uvz[2]), width, mat,
           depth=depth, sides=sides, end_width=end_width)


def add_pinnacle(m, u, v, z, w, h, stone, trim, lod):
    """Slender English Perpendicular Gothic pinnacle."""
    add_uv_block(m, u, v, z, w, w, h * 0.42, stone, top=(w * 0.78, w * 0.78))
    add_uv_section(
        m, u, v,
        [(z + h * 0.42, w * 0.50), (z + h * 0.52, w * 0.52),
         (z + h * 0.88, w * 0.14), (z + h, 0.04)],
        trim, (8, 6, 4)[lod], math.pi / 4.0,
    )


def add_pierced_wall_bay(m, p0, p1, z_base, z_sill, z_win_top, z_top, thick,
                         mats, lod, *, mullions=3, buttress_start=True,
                         buttress_end=False, pinnacle_h=3.6, crenellated=True,
                         damaged_tracery=False):
    """One Gothic ruin wall bay with a REAL open pointed window void (see-through!)."""
    u0, v0 = p0
    u1, v1 = p1
    du, dv = u1 - u0, v1 - v0
    L = max(1e-4, math.hypot(du, dv))
    tx, ty = du / L, dv / L
    # Outward normal (right-hand of CCW p0->p1)
    nx, ny = ty, -tx
    ht = thick / 2.0

    def seg(s0, s1, za, zb, mat, t_half=ht, out_shift=0.0):
        ax, ay = u0 + tx * s0, v0 + ty * s0
        bx, by = u0 + tx * s1, v0 + ty * s1
        ox, oy = nx * out_shift, ny * out_shift
        pts = [
            (ax - nx * t_half + ox, ay - ny * t_half + oy),
            (bx - nx * t_half + ox, by - ny * t_half + oy),
            (bx + nx * t_half + ox, by + ny * t_half + oy),
            (ax + nx * t_half + ox, ay + ny * t_half + oy),
        ]
        add_uv_poly_prism(m, pts, za, zb, mat)

    stone = mats["stone"]
    dark_st = mats["stone_dark"]
    trim = mats["trim"]
    soot = mats["soot"]
    plinth = mats["plinth"]

    # Deep foundation footing + lower solid dado wall up to window sill
    seg(0.0, L, z_base, 0.2, plinth, ht + 0.20)
    seg(0.0, L, 0.2, z_sill, stone)
    # Stone sill stringcourse
    if lod < 2:
        seg(0.0, L, z_sill - 0.35, z_sill + 0.10, trim, ht + 0.14)

    # Side jamb piers framing the open window void
    pier_w = max(0.75, L * 0.18)
    win_a = pier_w
    win_b = L - pier_w
    if win_b - win_a < 1.0 or lod == 2:
        # Solid wall at coarse LOD2 (keeps silhouette crisp and low-poly)
        seg(0.0, L, z_sill, z_top, stone)
    else:
        seg(0.0, win_a, z_sill, z_top, stone)
        seg(win_b, L, z_sill, z_top, stone)

        # Pointed Gothic arch spandrels above window spring line
        win_w = win_b - win_a
        arch_rise = min(win_w * 0.44, (z_win_top - z_sill) * 0.30)
        z_spring = z_win_top - arch_rise
        steps = 4 if lod == 0 else 2
        for k in range(steps):
            t0 = k / steps
            t1 = (k + 1) / steps
            # Left and right stepped spandrel infill curving inward toward apex
            inset0 = (win_w * 0.5) * (1.0 - math.sqrt(max(0.0, 1.0 - t0 * t0)))
            inset1 = (win_w * 0.5) * (1.0 - math.sqrt(max(0.0, 1.0 - t1 * t1)))
            za = z_spring + arch_rise * t0
            zb = z_spring + arch_rise * t1
            in_avg = 0.5 * (inset0 + inset1)
            if in_avg > 0.08:
                seg(win_a, win_a + in_avg, za, zb, stone)
                seg(win_b - in_avg, win_b, za, zb, stone)

        # Wall head above window apex up to parapet cornice
        seg(win_a, win_b, z_win_top, z_top, stone)
        # Scorched top crest inside ruined wall
        seg(0.0, L, z_top - 0.15, z_top + 0.20, soot, ht * 0.88)

        # Open Perpendicular stone mullions & transom bars (hollow sky behind!)
        if lod == 0 and mullions > 0:
            for j in range(1, mullions + 1):
                if damaged_tracery and j == (mullions // 2 + 1):
                    # One shattered mullion stub for wartime bomb realism
                    s_m = win_a + win_w * j / (mullions + 1)
                    seg(s_m - 0.11, s_m + 0.11, z_sill, z_sill + 1.8, trim, 0.14)
                    continue
                s_m = win_a + win_w * j / (mullions + 1)
                # Pointed height of mullion under the arch
                frac = abs((j / (mullions + 1)) - 0.5) * 2.0
                z_m_top = z_spring + arch_rise * math.sqrt(max(0.0, 1.0 - frac * frac))
                seg(s_m - 0.11, s_m + 0.11, z_sill, z_m_top, trim, 0.14)
            # Horizontal transom bar across tall windows
            if z_spring - z_sill > 4.2 and not damaged_tracery:
                z_tr = z_sill + (z_spring - z_sill) * 0.52
                seg(win_a, win_b, z_tr - 0.12, z_tr + 0.12, trim, 0.14)

    # Crenellated parapet (iconic Coventry battlements)
    if lod < 2:
        seg(0.0, L, z_top - 0.35, z_top + 0.05, trim, ht + 0.16)
        if crenellated:
            n_merl = max(2, int(round(L / 1.55)))
            step_l = L / n_merl
            for j in range(n_merl):
                s_c = (j + 0.5) * step_l
                seg(s_c - step_l * 0.28, s_c + step_l * 0.28, z_top, z_top + 1.05, stone, ht * 0.72)

    # Exterior stepped Gothic buttress + tall pinnacle at bay divisions
    for flag, s_pos in ((buttress_start, 0.0), (buttress_end, L)):
        if not flag:
            continue
        bu = u0 + tx * s_pos + nx * (ht + 0.55)
        bv = v0 + ty * s_pos + ny * (ht + 0.55)
        # Footing + lower buttress + stepped upper buttress
        add_uv_block(m, bu, bv, z_base, 1.35, 1.35, -z_base + z_top * 0.52, dark_st)
        add_uv_block(m, bu - nx * 0.18, bv - ny * 0.18, z_top * 0.52,
                     1.05, 1.05, z_top * 0.48 + 0.9, stone)
        if lod < 2 and pinnacle_h > 0:
            add_pinnacle(m, bu - nx * 0.25, bv - ny * 0.25, z_top + 0.9,
                         0.82, pinnacle_h, stone, trim, lod)


def build_tower_and_spire(m, mats, lod):
    """Iconic 90 m St Michael's west tower, octagonal lantern, flying buttresses & spire."""
    stone = mats["stone"]
    dark_st = mats["stone_dark"]
    trim = mats["trim"]
    plinth = mats["plinth"]
    dark = mats["dark"]
    gold = mats["gold"]

    # Tower centred at u=-38.8, v=-4.5 (10.4 x 10.2 m square matching OSM relation)
    tu, tv = -38.8, -4.5
    w_u, w_v = 10.4, 10.2

    # Deep footings + stepped plinth
    add_uv_block(m, tu, tv, BASE, w_u + 1.0, w_v + 1.0, -BASE + 1.2, plinth)
    add_uv_block(m, tu, tv, 1.2, w_u + 0.4, w_v + 0.4, 2.2, dark_st, top=(w_u, w_v))

    # 4-stage Perpendicular Gothic square tower shaft (z = 3.4 .. 41.8 m)
    add_uv_block(m, tu, tv, 3.4, w_u, w_v, 11.6, stone)
    add_uv_block(m, tu, tv, 15.0, w_u * 0.97, w_v * 0.97, 12.0, stone)
    add_uv_block(m, tu, tv, 27.0, w_u * 0.94, w_v * 0.94, 14.8, dark_st)

    # Horizontal stage stringcourses & cornice mouldings
    for z_band, bw, bh in ((14.8, 10.7, 0.55), (26.8, 10.4, 0.55), (41.2, 10.4, 0.75)):
        add_uv_block(m, tu, tv, z_band, bw, bw * (w_v / w_u), bh, trim)

    # Crenellated tower parapet (z = 41.95 .. 43.5 m)
    parapet_w = w_u * 0.95
    parapet_v = w_v * 0.95
    for sx in (-1, 1):
        add_uv_block(m, tu + sx * (parapet_w * 0.45), tv, 41.95, 0.95, parapet_v, 1.55, stone)
        add_uv_block(m, tu, tv + sx * (parapet_v * 0.45), 41.95, parapet_w, 0.95, 1.55, stone)

    # Four monumental stepped corner buttresses & corner octagonal turrets/pinnacles
    for su in (-1, 1):
        for sv in (-1, 1):
            cu = tu + su * (w_u * 0.49)
            cv = tv + sv * (w_v * 0.49)
            add_uv_block(m, cu, cv, BASE, 2.35, 2.35, -BASE + 16.0, dark_st)
            add_uv_block(m, cu - su * 0.15, cv - sv * 0.15, 16.0, 2.05, 2.05, 14.0, stone)
            add_uv_block(m, cu - su * 0.25, cv - sv * 0.25, 30.0, 1.75, 1.75, 12.2, dark_st)
            # Tall corner octagonal turret + spirelet pinnacle rising to z = 53.5 m
            pu = cu - su * 0.30
            pv = cv - sv * 0.30
            add_uv_section(
                m, pu, pv,
                [(42.0, 1.10), (45.2, 1.05), (46.0, 1.18), (46.6, 0.95),
                 (51.8, 0.28), (53.5, 0.05)],
                trim, (8, 6, 4)[lod], math.pi / 8.0,
            )
            # Iconic flying buttress arching from corner pinnacle to octagonal lantern!
            if lod < 2:
                lu = tu + su * 2.55
                lv = tv + sv * 2.55
                add_uv_beam(m, (pu, pv, 44.2), (lu, lv, 50.8), 0.58, trim, depth=0.72)
                if lod == 0:
                    add_uv_beam(m, (pu, pv, 46.8), (lu, lv, 52.6), 0.36, stone, depth=0.48)

    # Dark Gothic belfry & stage windows with pointed stone hoods & mullions on all 4 faces
    if lod < 2:
        for face_idx, (du, dv, span) in enumerate((
            (-w_u * 0.495, 0.0, w_v),
            (w_u * 0.495, 0.0, w_v),
            (0.0, -w_v * 0.495, w_u),
            (0.0, w_v * 0.495, w_u),
        )):
            is_u_face = abs(du) > 0.1
            for off in (-2.0, +2.0):
                # Upper twin louvered belfry lancets (z = 28.8 .. 39.2 m)
                wu = tu + du * 0.97 + (0.0 if is_u_face else off)
                wv = tv + dv * 0.97 + (off if is_u_face else 0.0)
                add_uv_block(m, wu, wv, 28.8,
                             0.48 if is_u_face else 1.85,
                             1.85 if is_u_face else 0.48,
                             8.8, dark)
                add_uv_block(m, wu, wv, 37.6,
                             0.48 if is_u_face else 1.85,
                             1.85 if is_u_face else 0.48,
                             1.6, dark, top=(0.48 if is_u_face else 0.25, 0.25 if is_u_face else 0.48))
                # Central stone mullion + pointed gablet hood in LOD0
                if lod == 0:
                    add_uv_block(m, wu + (0.12 if du > 0 else -0.12 if du < 0 else 0.0),
                                 wv + (0.12 if dv > 0 else -0.12 if dv < 0 else 0.0),
                                 28.8,
                                 0.30 if is_u_face else 0.22,
                                 0.22 if is_u_face else 0.30,
                                 9.4, trim)
                    add_uv_block(m, wu, wv, 39.1,
                                 0.55 if is_u_face else 2.25,
                                 2.25 if is_u_face else 0.55,
                                 1.35, trim, top=(0.55 if is_u_face else 0.22, 0.22 if is_u_face else 0.55))
                # Middle stage tall windows (z = 16.5 .. 24.8 m)
                add_uv_block(m, wu, wv, 16.5,
                             0.48 if is_u_face else 1.65,
                             1.65 if is_u_face else 0.48,
                             7.0, dark)
                add_uv_block(m, wu, wv, 23.5,
                             0.48 if is_u_face else 1.65,
                             1.65 if is_u_face else 0.48,
                             1.3, dark, top=(0.48 if is_u_face else 0.22, 0.22 if is_u_face else 0.48))
            # West portal / great lower window on west (-U) and east (+U) faces
            if is_u_face:
                wu_p = tu + du * 1.01
                add_uv_block(m, wu_p, tv, 1.4, 0.55, 3.6, 8.8, dark)
                add_uv_block(m, wu_p, tv, 10.2, 0.55, 3.6, 2.2, dark, top=(0.55, 0.35))
                if lod == 0:
                    add_uv_block(m, wu_p, tv, 12.2, 0.70, 4.2, 1.4, trim, top=(0.70, 0.30))

    # Octagonal lantern stage (z = 41.8 .. 55.2 m)
    oct_n = 8
    add_uv_section(
        m, tu, tv,
        [(41.8, 4.15), (43.2, 3.95), (53.6, 3.85), (54.4, 4.15), (55.3, 4.05)],
        stone, oct_n, math.pi / 8.0,
    )
    # Dark lantern belfry openings on 8 faces + 8 octagonal buttress piers & pinnacles
    if lod < 2:
        for k in range(8):
            a = k * math.tau / 8.0
            ca, sa = math.cos(a), math.sin(a)
            # Window slit on each face
            lu = tu + 3.72 * ca
            lv = tv + 3.72 * sa
            add_uv_block(m, lu, lv, 44.4, 0.75, 1.15, 7.6, dark)
            # Corner buttress rib + small pinnacle around lantern parapet
            a_c = (k + 0.5) * math.tau / 8.0
            pu = tu + 3.92 * math.cos(a_c)
            pv = tv + 3.92 * math.sin(a_c)
            add_pinnacle(m, pu, pv, 54.5, 0.55, 3.6, dark_st, trim, lod)

    # Slender tall octagonal stone spire (z = 55.0 .. 89.2 m) + weathercock to 90.0 m
    spire_levels = [
        (55.0, 3.60),
        (60.5, 3.12),
        (61.0, 3.22),  # subtle ornamental band
        (61.5, 3.04),
        (71.5, 2.15),
        (72.0, 2.22),
        (72.5, 2.08),
        (82.0, 1.18),
        (88.8, 0.30),
        (89.3, 0.14),
    ] if lod < 2 else [(55.0, 3.60), (72.0, 2.15), (89.3, 0.16)]
    add_uv_section(m, tu, tv, spire_levels, dark_st, oct_n, math.pi / 8.0)

    # Small projecting lucarne spire lights on cardinal faces at 2 levels
    if lod == 0:
        for z_luc, r_luc, lh in ((57.5, 3.35, 3.2), (65.5, 2.65, 2.5)):
            for k in range(4):
                a = k * math.tau / 4.0
                lu = tu + r_luc * math.cos(a)
                lv = tv + r_luc * math.sin(a)
                add_uv_block(m, lu, lv, z_luc, 0.85, 0.85, lh, trim, top=(0.35, 0.35))

    # Bronze/gilded weathercock & finial cross reaching 90.0 m
    add_uv_section(m, tu, tv, [(89.1, 0.12), (90.0, 0.04)], gold, 6)
    if lod < 2:
        add_uv_block(m, tu, tv, 89.65, 0.85, 0.14, 0.16, gold)


def build_ruined_walls(m, mats, lod):
    """Roofless gutted outer aisle walls, chapels, and five-sided eastern apse."""
    stone = mats["stone"]
    dark_st = mats["stone_dark"]
    soot = mats["soot"]
    floor = mats["floor"]
    rubble = mats["rubble"]
    plinth = mats["plinth"]
    trim = mats["trim"]

    # -------------------------------------------------------------------------
    # 1. Ruined flagstone interior floor & footings strictly inside OSM footprint
    # -------------------------------------------------------------------------
    # Main nave/aisle interior slab (u=-31.4..31.0, v=-13.8..13.8)
    add_uv_block(m, -0.2, 0.0, BASE, 62.6, 27.8, -BASE + 0.25, floor)
    # West annex north of tower (u=-36.6..-30.8, v=0.5..5.6)
    add_uv_block(m, -33.7, 3.05, BASE, 6.0, 5.2, -BASE + 0.25, floor)
    # North outer chapels (Mercers'/Drapers': u=-31.5..+1.4, v=13.5..19.8)
    add_uv_block(m, -15.05, 16.65, BASE, 33.0, 6.4, -BASE + 0.25, floor)
    # NE vestry projection (u=+26.2..30.2, v=13.5..17.2)
    add_uv_block(m, 28.2, 15.35, BASE, 4.2, 3.8, -BASE + 0.25, floor)
    # South Porch & Cappers' Room (trapezoid matching OSM outer corner)
    south_porch_uv = [(-25.3, -13.6), (-25.3, -17.3), (1.8, -20.5), (1.8, -13.6)]
    add_uv_poly_prism(m, south_porch_uv, BASE, 0.25, floor)
    # Polygonal East Apse interior slab
    apse_uv = [
        (30.5, -8.8), (38.0, -7.6), (42.8, -2.9),
        (43.4, 1.8), (42.2, 6.0), (39.4, 8.6), (30.5, 8.8),
    ]
    add_uv_poly_prism(m, apse_uv, BASE, 0.35, floor)

    # -------------------------------------------------------------------------
    # 2. South Aisle Wall (u=-31.2 -> +31.0 along v=-13.5, 9 Gothic ruin bays)
    # -------------------------------------------------------------------------
    # West section behind South Porch (solid/pierced inner wall) + East exposed 5 bays
    south_pts = [(-31.2 + i * (62.2 / 9.0), -13.5) for i in range(10)]
    for i in range(9):
        in_porch = (1 <= i <= 4)
        add_pierced_wall_bay(
            m, south_pts[i], south_pts[i + 1], BASE,
            z_sill=3.2, z_win_top=10.8, z_top=12.8, thick=1.15,
            mats=mats, lod=lod,
            mullions=3 if not in_porch else 2,
            buttress_start=(i > 0 and not in_porch),
            buttress_end=(i == 8),
            pinnacle_h=3.6 if not in_porch else 0.0,
            damaged_tracery=(i in (5, 7)),
        )

    # South Porch & Cappers' Room outer walls (u=-25.3..+1.8, v=-17.3..-20.5)
    sp_chain = [(-25.3, -13.5), (-25.3, -17.3), (-16.2, -18.4), (-7.2, -19.5), (1.8, -20.5), (1.8, -13.5)]
    for i in range(len(sp_chain) - 1):
        add_pierced_wall_bay(
            m, sp_chain[i], sp_chain[i + 1], BASE,
            z_sill=2.8, z_win_top=8.8, z_top=10.6, thick=1.05,
            mats=mats, lod=lod, mullions=2,
            buttress_start=(i > 0), buttress_end=False, pinnacle_h=2.4,
        )

    # -------------------------------------------------------------------------
    # 3. East End Return Walls & Iconic Five-Sided Polygonal Eastern Apse
    # -------------------------------------------------------------------------
    # South-east choir aisle return wall (v=-13.5 -> -8.6 at u=31.0)
    add_pierced_wall_bay(
        m, (31.0, -13.5), (31.0, -8.6), BASE,
        z_sill=3.0, z_win_top=10.8, z_top=12.8, thick=1.15,
        mats=mats, lod=lod, mullions=2, buttress_start=False, buttress_end=True,
        pinnacle_h=3.4,
    )
    # Five-sided Polygonal Apse (taller walls 15.2 m + soaring Perpendicular mullions!)
    apse_chain = [
        (31.0, -8.6),
        (38.0, -7.5),
        (42.7, -2.9),
        (43.3, 1.8),
        (42.1, 6.0),
        (39.3, 8.6),
        (30.2, 8.6),
    ]
    for i in range(len(apse_chain) - 1):
        add_pierced_wall_bay(
            m, apse_chain[i], apse_chain[i + 1], BASE,
            z_sill=3.4, z_win_top=13.2, z_top=15.2, thick=1.20,
            mats=mats, lod=lod, mullions=3,
            buttress_start=(i > 0), buttress_end=(i == len(apse_chain) - 2),
            pinnacle_h=4.2, damaged_tracery=(i == 2),
        )
    # North-east choir aisle return wall (v=+8.6 -> +14.2 at u=30.2)
    add_pierced_wall_bay(
        m, (30.2, 8.6), (30.2, 14.2), BASE,
        z_sill=3.0, z_win_top=10.8, z_top=12.8, thick=1.15,
        mats=mats, lod=lod, mullions=2, buttress_start=False, buttress_end=True,
        pinnacle_h=3.4,
    )

    # -------------------------------------------------------------------------
    # 4. North Choir Wall & North Outer Chapels (Mercers' / Drapers')
    # -------------------------------------------------------------------------
    # NE vestry projection ruined outer walls (around u=26.2..30.2, v=14.2..17.2)
    for pa, pb in (((30.2, 14.2), (30.2, 17.2)), ((30.2, 17.2), (26.2, 17.2)), ((26.2, 17.2), (26.2, 14.2))):
        add_pierced_wall_bay(
            m, pa, pb, BASE,
            z_sill=2.8, z_win_top=8.0, z_top=9.8, thick=0.95,
            mats=mats, lod=lod, mullions=1, buttress_start=False, buttress_end=False,
            pinnacle_h=0.0,
        )
    # North choir wall (u=+30.2 -> +1.4 along v=+14.2, 4 bays)
    n_east = [(30.2 - i * (28.8 / 4.0), 14.2) for i in range(5)]
    for i in range(4):
        add_pierced_wall_bay(
            m, n_east[i], n_east[i + 1], BASE,
            z_sill=3.2, z_win_top=10.8, z_top=12.8, thick=1.15,
            mats=mats, lod=lod, mullions=3,
            buttress_start=(i > 0), buttress_end=False, pinnacle_h=3.6,
            damaged_tracery=(i == 1),
        )
    # Step north to outer chapel line (u=+1.4, v=+14.2 -> +19.8)
    add_pierced_wall_bay(
        m, (1.4, 14.2), (1.4, 19.8), BASE,
        z_sill=3.0, z_win_top=9.6, z_top=11.6, thick=1.05,
        mats=mats, lod=lod, mullions=2, buttress_start=False, buttress_end=True,
        pinnacle_h=2.8,
    )
    # North outer chapel facade (u=+1.4 -> -31.5 along v=+19.8, 5 bays)
    n_west = [(1.4 - i * (32.9 / 5.0), 19.8) for i in range(6)]
    for i in range(5):
        add_pierced_wall_bay(
            m, n_west[i], n_west[i + 1], BASE,
            z_sill=3.0, z_win_top=9.6, z_top=11.6, thick=1.10,
            mats=mats, lod=lod, mullions=3,
            buttress_start=(i > 0), buttress_end=(i == 4), pinnacle_h=3.0,
            damaged_tracery=(i in (1, 3)),
        )

    # -------------------------------------------------------------------------
    # 5. West End Walls flanking the 90 m Tower
    # -------------------------------------------------------------------------
    # North-west wall from chapel corner to west annex (u=-31.5, v=+19.8 -> +5.8)
    add_pierced_wall_bay(
        m, (-31.5, 19.8), (-31.5, 12.8), BASE,
        z_sill=3.0, z_win_top=9.6, z_top=11.6, thick=1.10,
        mats=mats, lod=lod, mullions=2, buttress_start=False, buttress_end=True,
        pinnacle_h=2.8,
    )
    add_pierced_wall_bay(
        m, (-31.5, 12.8), (-31.5, 5.8), BASE,
        z_sill=3.0, z_win_top=10.6, z_top=12.6, thick=1.15,
        mats=mats, lod=lod, mullions=3, buttress_start=False, buttress_end=False,
        pinnacle_h=0.0,
    )
    # Small west annex walls north of tower
    add_pierced_wall_bay(
        m, (-31.5, 5.8), (-36.5, 5.8), BASE,
        z_sill=2.8, z_win_top=8.8, z_top=10.5, thick=1.00,
        mats=mats, lod=lod, mullions=1, buttress_start=False, buttress_end=False,
        pinnacle_h=0.0,
    )
    add_pierced_wall_bay(
        m, (-36.5, 5.8), (-36.5, 0.5), BASE,
        z_sill=2.8, z_win_top=8.8, z_top=10.5, thick=1.00,
        mats=mats, lod=lod, mullions=1, buttress_start=False, buttress_end=False,
        pinnacle_h=0.0,
    )
    # South-west return wall from tower south face to south aisle corner
    add_pierced_wall_bay(
        m, (-31.2, -7.5), (-31.2, -13.5), BASE,
        z_sill=3.0, z_win_top=10.6, z_top=12.6, thick=1.15,
        mats=mats, lod=lod, mullions=2, buttress_start=False, buttress_end=True,
        pinnacle_h=3.2,
    )

    # -------------------------------------------------------------------------
    # 6. Gutted Ruin Interior: Broken Nave Arcade Pier Stumps, Rubble & Altar
    # -------------------------------------------------------------------------
    # Six bays of shattered octagonal nave/choir arcade column bases
    pier_heights = [
        (2.8, 2.1), (3.4, 1.9), (2.2, 3.1),
        (1.8, 2.6), (3.0, 2.2), (2.4, 2.9),
    ]
    for idx, pu in enumerate((-23.0, -14.0, -5.0, 4.0, 13.0, 22.0)):
        h_s, h_n = pier_heights[idx]
        for pv, ph in ((-5.0, h_s), (5.5, h_n)):
            add_uv_section(
                m, pu, pv,
                [(0.2, 1.05), (0.9, 0.88), (ph, 0.72)],
                dark_st, (8, 6, 4)[lod],
            )
            if lod < 2:
                add_uv_section(m, pu, pv, [(ph, 0.70), (ph + 0.25, 0.45)], soot, 6)

    # Standing inner transverse masonry stubs (broken chancel arch piers at u=+27)
    for sv in (-6.5, +7.0):
        add_uv_block(m, 27.5, sv, 0.2, 2.2, 2.6, 8.2, stone, top=(1.6, 2.0))
        add_uv_block(m, 27.5, sv, 8.4, 1.5, 1.8, 0.6, soot)

    # Simple stone rubble altar platform & scorched debris heaps (1944 memorial state)
    add_uv_block(m, 36.2, 0.4, 0.3, 4.2, 6.2, 0.75, trim)
    add_uv_block(m, 37.0, 0.4, 1.05, 1.3, 3.2, 1.05, soot)
    if lod < 2:
        for ru, rv, rw, rl, rh in (
            (-18.0, -10.8, 4.8, 2.4, 1.2),
            (6.0, -11.0, 5.2, 2.2, 1.0),
            (-10.0, 11.2, 5.5, 2.4, 1.1),
            (16.0, 11.4, 4.6, 2.0, 0.9),
            (-24.0, 16.5, 5.0, 2.6, 1.3),
            (-12.0, -16.2, 4.5, 2.2, 1.1),
        ):
            add_uv_block(m, ru, rv, 0.2, rw, rl, rh, rubble, top=(rw * 0.45, rl * 0.45))


def build(m, lod):
    mats = make_materials()
    build_tower_and_spire(m, mats, lod)
    build_ruined_walls(m, mats, lod)


if __name__ == "__main__":
    export("coventry-cathedral", SIZE, build, grade=(-38.8 * CT - (-4.5) * ST, -38.8 * ST + (-4.5) * CT))
