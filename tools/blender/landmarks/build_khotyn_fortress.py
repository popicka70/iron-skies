"""Khotyn Fortress (Inner Medieval Citadel on the Dniester) — mid-1944 state (spec 0010).

14th–16th c. Moldavian-Ruthenian stone citadel perched on the rocky right bank
of the Dniester River: soaring 30–40 m warm buff-limestone walls inlaid with
characteristic Moldavian red-brick geometric ornament bands and deep rectangular
battlements, five steeply roofed dark-shingle towers (massive square Northern
Keep, slender round Western/Commandant's Tower, stout round SW Tower, broad
square South Entrance Gatehouse with wooden moat bridge, and tall square
Dniester-side Eastern Tower), plus the inner Commandant's Palace, Castle Church,
Garrison Barracks, and Castle Well Pavilion.

1944 state: Khotyn was liberated on 3 April 1944; the massive medieval stone
citadel survived WW2 standing on the Dniester bluff with its walls and towers
intact.

OSM anchor: way/199498120 ("Північна башта" / Northern Tower, 573.1 m²,
size 25.478 x 24.468 m, heading 135.0692°, GLO-90 H_env_c = 126.69 m MSL).
Following playbook section 7 (Smolensk / Bruges anchor pattern), the Northern
Keep anchors the model while the mesh places the complete medieval citadel
(walls, 5 towers, inner buildings, wooden entrance bridge) at exact OSM local
coordinates and GLO-90 bluff elevations (125..145 m MSL, ~20 m river-to-moat
slope) with deep battered foundations down to z = -15 m (111.7 m MSL) so no
wall or tower floats on the Dniester slope.
"""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from landmark_mesh import export, material

SIZE = (25.478, 24.468)
Z_FOOT = -15.0  # 111.7 m MSL — deep below Dniester bank & ravine floor

# ── Exact OSM polygons (local metres in way/199498120 frame, +X SE, +Y Dniester NE) ──
POLY_NORTH_TOWER = [
    (11.97, -10.50), (6.72, -11.00), (-6.42, -12.23), (-9.08, -11.15),
    (-11.16, -9.04), (-12.74, -4.39), (-12.11, 11.78), (6.89, 12.23),
    (12.74, 12.23),
]
POLY_SOUTH_GATE = [
    (136.49, -22.40), (128.31, -20.87), (123.60, -20.01),
    (125.98, -7.33), (129.34, -7.95), (138.86, -9.72),
]
POLY_EAST_TOWER = [
    (79.02, 10.94), (79.29, 18.91), (70.95, 19.17), (70.67, 11.21),
]

# ── Curtain wall centrelines: (width_m, z_top, red_ornament, points[(x,y)]) ──
# West wall curving from Northern Tower -> Western Tower -> SW Tower (soaring 35-40m bluff face)
WALL_NW = [
    (9.5, -10.8), (11.5, -15.0), (15.0, -21.0), (19.0, -24.8), (23.5, -26.8), (27.5, -27.2),
]
WALL_WEST_CURVE = [
    (34.5, -31.8), (43.0, -35.5), (53.2, -39.1), (68.4, -42.7),
    (79.0, -43.5), (88.3, -43.2), (96.5, -41.2), (102.5, -39.5),
]
# South entrance curtain: SW Tower -> SE corner -> Gate Tower
WALL_SOUTH_W = [
    (111.5, -39.2), (122.8, -42.0), (124.2, -31.0), (126.0, -20.2),
]
# South-east curtain: Gate Tower -> Dniester river bluff (way/199498162)
WALL_SOUTH_E = [
    (127.6, -7.6), (128.9, 4.0), (130.2, 15.8),
]
# Dniester riverbank curtain: Northern Tower -> Castle Church -> Eastern Tower -> SE wall
WALL_RIVER = [
    (7.0, 11.0), (34.0, 12.2), (59.5, 12.6), (71.0, 14.5),
    (79.0, 14.0), (101.0, 11.5), (129.8, 15.2),
]


def _quad(m, a, b, c, d, mat):
    m.add([a, b, c, d], [(0, 1, 2, 3)], mat)


def _tri(m, a, b, c, mat):
    m.add([a, b, c], [(0, 1, 2)], mat)


def _ensure_ccw(pts):
    area = 0.0
    for i in range(len(pts)):
        x0, y0 = pts[i]
        x1, y1 = pts[(i + 1) % len(pts)]
        area += x0 * y1 - x1 * y0
    return list(pts) if area >= 0 else list(reversed(pts))


def _poly_centroid(pts):
    return (sum(p[0] for p in pts) / len(pts), sum(p[1] for p in pts) / len(pts))


def add_frustum(m, cx, cy, r0, r1, z0, z1, segs, mat, cap_top=True):
    b, t = [], []
    for i in range(segs):
        a = 2.0 * math.pi * i / segs
        ca, sa = math.cos(a), math.sin(a)
        b.append((cx + ca * r0, cy + sa * r0, z0))
        t.append((cx + ca * r1, cy + sa * r1, z1))
    for i in range(segs):
        j = (i + 1) % segs
        _quad(m, b[i], b[j], t[j], t[i], mat)
    if cap_top and r1 > 1e-4:
        c = (cx, cy, z1)
        for i in range(segs):
            j = (i + 1) % segs
            _tri(m, c, t[i], t[j], mat)


def add_cone(m, cx, cy, r, z0, z1, segs, mat):
    apex = (cx, cy, z1)
    ring = [(cx + math.cos(2.0 * math.pi * i / segs) * r,
             cy + math.sin(2.0 * math.pi * i / segs) * r, z0) for i in range(segs)]
    for i in range(segs):
        j = (i + 1) % segs
        _tri(m, ring[i], ring[j], apex, mat)


def add_extruded_poly(m, pts, z0, z1, mat, cap_top=True, taper_bot=1.0, taper_top=1.0):
    pts = _ensure_ccw(pts)
    cx, cy = _poly_centroid(pts)
    n = len(pts)
    bot = [(cx + (x - cx) * taper_bot, cy + (y - cy) * taper_bot, z0) for x, y in pts]
    top = [(cx + (x - cx) * taper_top, cy + (y - cy) * taper_top, z1) for x, y in pts]
    for i in range(n):
        j = (i + 1) % n
        _quad(m, bot[i], bot[j], top[j], top[i], mat)
    if cap_top:
        c = (cx, cy, z1)
        for i in range(n):
            j = (i + 1) % n
            _tri(m, c, top[i], top[j], mat)


def add_pyramidal_roof(m, pts, z_eave, z_peak, mat, overhang=1.4, flared=True):
    """Steep overhanging Moldavian wooden-shingle roof over a polygonal tower."""
    pts = _ensure_ccw(pts)
    cx, cy = _poly_centroid(pts)
    n = len(pts)
    eave = []
    for x, y in pts:
        dx, dy = x - cx, y - cy
        d = math.hypot(dx, dy) or 1.0
        eave.append((x + dx / d * overhang, y + dy / d * overhang, z_eave))
    if flared:
        z_mid = z_eave + (z_peak - z_eave) * 0.22
        mid = [(cx + (p[0] - cx) * 0.72, cy + (p[1] - cy) * 0.72, z_mid) for p in eave]
        for i in range(n):
            j = (i + 1) % n
            _quad(m, eave[i], eave[j], mid[j], mid[i], mat)
        apex = (cx, cy, z_peak)
        for i in range(n):
            j = (i + 1) % n
            _tri(m, mid[i], mid[j], apex, mat)
    else:
        apex = (cx, cy, z_peak)
        for i in range(n):
            j = (i + 1) % n
            _tri(m, eave[i], eave[j], apex, mat)


def add_pitched_building(m, cx, cy, length, width, yaw_deg, z_bot, z_eave, roof_h,
                         wall_mat, roof_mat, dark_mat, lod):
    rad = math.radians(yaw_deg)
    ca, sa = math.cos(rad), math.sin(rad)

    def to_w(lx, ly, z):
        return (cx + lx * ca - ly * sa, cy + lx * sa + ly * ca, z)

    hl, hw = length * 0.5, width * 0.5
    corners = [(-hl, -hw), (hl, -hw), (hl, hw), (-hl, hw)]
    bot = [to_w(x, y, z_bot) for x, y in corners]
    top = [to_w(x, y, z_eave) for x, y in corners]
    for i in range(4):
        j = (i + 1) % 4
        _quad(m, bot[i], bot[j], top[j], top[i], wall_mat)

    oh = 0.65
    rl = max(0.6, hl - hw * 0.52)
    e0 = to_w(-hl - oh, -hw - oh, z_eave - 0.25)
    e1 = to_w(hl + oh, -hw - oh, z_eave - 0.25)
    e2 = to_w(hl + oh, hw + oh, z_eave - 0.25)
    e3 = to_w(-hl - oh, hw + oh, z_eave - 0.25)
    r0 = to_w(-rl, 0.0, z_eave + roof_h)
    r1 = to_w(rl, 0.0, z_eave + roof_h)
    _quad(m, e0, e1, r1, r0, roof_mat)
    _quad(m, e2, e3, r0, r1, roof_mat)
    _tri(m, e1, e2, r1, roof_mat)
    _tri(m, e3, e0, r0, roof_mat)

    if lod == 0 and length > 10.0:
        n_win = max(2, int(length // 4.8))
        for tier_off in (3.2, 7.0):
            wz0 = z_eave - tier_off - 1.7
            wz1 = z_eave - tier_off
            if wz0 < 12.0:
                continue
            for side in (-1.0, 1.0):
                wy = side * (hw + 0.09)
                for k in range(n_win):
                    wx = -hl + (k + 0.5) * (length / n_win)
                    p0 = to_w(wx - 0.55, wy, wz0)
                    p1 = to_w(wx + 0.55, wy, wz0)
                    p2 = to_w(wx + 0.55, wy, wz1)
                    p3 = to_w(wx - 0.55, wy, wz1)
                    if side < 0:
                        _quad(m, p0, p1, p2, p3, dark_mat)
                    else:
                        _quad(m, p1, p0, p3, p2, dark_mat)


def add_citadel_wall(m, pts, wall_w, z_top, ornament_side, lod,
                     stone, stone_dark, brick_orn, dark, postern_end=False):
    """Build towering battered Khotyn citadel wall with battlements & red-brick bands.

    ornament_side: -1 (outer right / SW ravine face), +1 (left), 0 (none).
    """
    hw_top = wall_w * 0.5
    hw_bot = hw_top + 1.5
    z_split = 4.0
    merlon_h = 2.0

    for i in range(len(pts) - 1):
        x0, y0 = pts[i]
        x1, y1 = pts[i + 1]
        dx, dy = x1 - x0, y1 - y0
        seg = math.hypot(dx, dy)
        if seg < 0.8:
            continue
        ux, uy = dx / seg, dy / seg
        nx, ny = -uy, ux
        ov = min(1.0, hw_top * 0.65)
        ax, ay = x0 - ux * ov, y0 - uy * ov
        bx, by = x1 + ux * ov, y1 + uy * ov

        for side in (-1.0, 1.0):
            b0 = (ax + nx * hw_bot * side, ay + ny * hw_bot * side, Z_FOOT)
            b1 = (bx + nx * hw_bot * side, by + ny * hw_bot * side, Z_FOOT)
            s0 = (ax + nx * (hw_top + 0.5) * side, ay + ny * (hw_top + 0.5) * side, z_split)
            s1 = (bx + nx * (hw_top + 0.5) * side, by + ny * (hw_top + 0.5) * side, z_split)
            t0 = (ax + nx * hw_top * side, ay + ny * hw_top * side, z_top)
            t1 = (bx + nx * hw_top * side, by + ny * hw_top * side, z_top)
            if side < 0:
                _quad(m, b0, b1, s1, s0, stone_dark)
                _quad(m, s0, s1, t1, t0, stone)
            else:
                _quad(m, b1, b0, s0, s1, stone_dark)
                _quad(m, s1, s0, t0, t1, stone)

        # Wall-walk top (+z normal)
        _quad(m, (ax - nx * hw_top, ay - ny * hw_top, z_top),
              (bx - nx * hw_top, by - ny * hw_top, z_top),
              (bx + nx * hw_top, by + ny * hw_top, z_top),
              (ax + nx * hw_top, ay + ny * hw_top, z_top), stone_dark)

        # End caps
        _quad(m, (ax + nx * hw_top, ay + ny * hw_top, Z_FOOT), (ax - nx * hw_top, ay - ny * hw_top, Z_FOOT),
              (ax - nx * hw_top, ay - ny * hw_top, z_top), (ax + nx * hw_top, ay + ny * hw_top, z_top), stone)
        _quad(m, (bx - nx * hw_top, by - ny * hw_top, Z_FOOT), (bx + nx * hw_top, by + ny * hw_top, Z_FOOT),
              (bx + nx * hw_top, by + ny * hw_top, z_top), (bx - nx * hw_top, by - ny * hw_top, z_top), stone)

        # Rectangular battlements (merlons) along outer edge (LOD0/LOD1)
        if lod <= 1:
            outer = -1.0 if ornament_side <= 0 else 1.0
            mw = 0.85
            step = 3.6 if lod == 0 else 5.2
            n_m = max(1, int(seg // step))
            for k in range(n_m):
                f0 = (k + 0.15) / n_m
                f1 = (k + 0.72) / n_m
                mx0, my0 = x0 + dx * f0, y0 + dy * f0
                mx1, my1 = x0 + dx * f1, y0 + dy * f1
                o_out = hw_top * outer
                o_in = (hw_top - mw) * outer
                p00 = (mx0 + nx * o_out, my0 + ny * o_out, z_top)
                p10 = (mx1 + nx * o_out, my1 + ny * o_out, z_top)
                p11 = (mx1 + nx * o_out, my1 + ny * o_out, z_top + merlon_h)
                p01 = (mx0 + nx * o_out, my0 + ny * o_out, z_top + merlon_h)
                q00 = (mx0 + nx * o_in, my0 + ny * o_in, z_top)
                q10 = (mx1 + nx * o_in, my1 + ny * o_in, z_top)
                q11 = (mx1 + nx * o_in, my1 + ny * o_in, z_top + merlon_h)
                q01 = (mx0 + nx * o_in, my0 + ny * o_in, z_top + merlon_h)
                if outer < 0:
                    _quad(m, p00, p10, p11, p01, stone)
                    _quad(m, q10, q00, q01, q11, stone)
                    _quad(m, p01, p11, q11, q01, stone)
                    _quad(m, q00, p00, p01, q01, stone)
                    _quad(m, p10, q10, q11, p11, stone)
                else:
                    _quad(m, p10, p00, p01, p11, stone)
                    _quad(m, q00, q10, q11, q01, stone)
                    _quad(m, q01, q11, p11, p01, stone)
                    _quad(m, p00, q00, q01, p01, stone)
                    _quad(m, q10, p10, p11, q11, stone)

        # Signature Moldavian red-brick geometric ornament bands on the tall west face!
        if ornament_side != 0 and lod <= 1:
            side = float(ornament_side)
            # 3 horizontal terracotta-brick mosaic registers + stepped pyramid accents
            for z_band, h_band in ((12.5, 1.3), (16.5, 1.8), (20.8, 1.3)):
                if z_band + h_band >= z_top - 2.0:
                    continue
                t0_b = (z_band - z_split) / max(1.0, z_top - z_split)
                t1_b = (z_band + h_band - z_split) / max(1.0, z_top - z_split)
                off0 = (hw_top + 0.5 * (1.0 - t0_b) + 0.14) * side
                off1 = (hw_top + 0.5 * (1.0 - t1_b) + 0.14) * side
                # Alternating geometric brick plaques along the segment
                n_pl = max(2, int(seg // 3.4))
                for k in range(n_pl):
                    f0 = (k + 0.12) / n_pl
                    f1 = (k + 0.88) / n_pl
                    px0, py0 = x0 + dx * f0, y0 + dy * f0
                    px1, py1 = x0 + dx * f1, y0 + dy * f1
                    q0 = (px0 + nx * off0, py0 + ny * off0, z_band)
                    q1 = (px1 + nx * off0, py1 + ny * off0, z_band)
                    q2 = (px1 + nx * off1, py1 + ny * off1, z_band + h_band)
                    q3 = (px0 + nx * off1, py0 + ny * off1, z_band + h_band)
                    if side < 0:
                        _quad(m, q0, q1, q2, q3, brick_orn)
                    else:
                        _quad(m, q1, q0, q3, q2, brick_orn)

        # Riverside postern archway at end of SE wall (visible in ref_05 right)
        if postern_end and i == len(pts) - 2:
            mx, my = (x0 + x1) * 0.5, (y0 + y1) * 0.5
            for side in (-1.0, 1.0):
                off = (hw_top + 0.35) * side
                g0 = (mx - ux * 1.8 + nx * off, my - uy * 1.8 + ny * off, 12.0)
                g1 = (mx + ux * 1.8 + nx * off, my + uy * 1.8 + ny * off, 12.0)
                g2 = (mx + ux * 1.8 + nx * off, my + uy * 1.8 + ny * off, 17.0)
                g3 = (mx - ux * 1.8 + nx * off, my - uy * 1.8 + ny * off, 17.0)
                if side < 0:
                    _quad(m, g0, g1, g2, g3, dark)
                else:
                    _quad(m, g1, g0, g3, g2, dark)


def add_round_khotyn_tower(m, cx, cy, r, z_top, spire_h, lod,
                           stone, stone_dark, roof_shingle, dark, iron, brick_orn=None):
    segs = 18 if lod == 0 else (12 if lod == 1 else 8)
    add_frustum(m, cx, cy, r * 1.16, r * 1.04, Z_FOOT, 4.0, segs, stone_dark, cap_top=False)
    add_frustum(m, cx, cy, r * 1.04, r * 0.98, 4.0, z_top, segs, stone, cap_top=True)

    # Optional red-brick ornament belt (Western / Commandant's Tower in ref_00/01)
    if brick_orn is not None and lod <= 1:
        for zb, hb in ((13.0, 1.4), (17.2, 1.6)):
            add_frustum(m, cx, cy, r * 1.04, r * 1.04, zb, zb + hb, segs, brick_orn, cap_top=False)

    # Recessed top defence embrasures right under eaves (clearly visible in ref_00 & ref_05)
    if lod <= 1:
        n_emb = 10 if lod == 0 else 6
        for k in range(n_emb):
            ang = 2.0 * math.pi * k / n_emb
            ca, sa = math.cos(ang), math.sin(ang)
            tx, ty = -sa, ca
            rr = r * 1.00
            ew = 0.45
            p0 = (cx + ca * rr - tx * ew, cy + sa * rr - ty * ew, z_top - 2.6)
            p1 = (cx + ca * rr + tx * ew, cy + sa * rr + ty * ew, z_top - 2.6)
            p2 = (cx + ca * rr + tx * ew, cy + sa * rr + ty * ew, z_top - 0.5)
            p3 = (cx + ca * rr - tx * ew, cy + sa * rr - ty * ew, z_top - 0.5)
            _quad(m, p0, p1, p2, p3, dark)

    # Flared overhanging conical dark wooden-shingle roof
    z_mid = z_top + spire_h * 0.22
    z_apex = z_top + spire_h
    add_frustum(m, cx, cy, r * 1.32, r * 0.90, z_top - 0.35, z_mid, segs, roof_shingle, cap_top=False)
    add_cone(m, cx, cy, r * 0.90, z_mid, z_apex, segs, roof_shingle)

    if lod <= 1:
        add_frustum(m, cx, cy, 0.14, 0.05, z_apex - 0.2, z_apex + 3.0, 6, iron)


def add_entrance_bridge(m, lod, timber, stone_dark):
    """Wooden entrance bridge crossing the dry moat into South Gate Tower (way/199498096)."""
    x0, y0, z0 = 136.0, -18.0, 15.0
    x1, y1, z1 = 160.5, -22.6, 17.6
    dx, dy = x1 - x0, y1 - y0
    seg = math.hypot(dx, dy)
    ux, uy = dx / seg, dy / seg
    nx, ny = -uy, ux
    hw = 2.2
    deck_t = 0.6

    # Bridge deck box
    for side in (-1.0, 1.0):
        b0 = (x0 + nx * hw * side, y0 + ny * hw * side, z0 - deck_t)
        b1 = (x1 + nx * hw * side, y1 + ny * hw * side, z1 - deck_t)
        t0 = (x0 + nx * hw * side, y0 + ny * hw * side, z0)
        t1 = (x1 + nx * hw * side, y1 + ny * hw * side, z1)
        r0 = (x0 + nx * hw * side, y0 + ny * hw * side, z0 + 1.2)
        r1 = (x1 + nx * hw * side, y1 + ny * hw * side, z1 + 1.2)
        if side < 0:
            _quad(m, b0, b1, t1, t0, timber)
            _quad(m, t0, t1, r1, r0, timber)
        else:
            _quad(m, b1, b0, t0, t1, timber)
            _quad(m, t1, t0, r0, r1, timber)
    _quad(m, (x0 - nx * hw, y0 - ny * hw, z0), (x1 - nx * hw, y1 - ny * hw, z1),
          (x1 + nx * hw, y1 + ny * hw, z1), (x0 + nx * hw, y0 + ny * hw, z0), timber)

    # Three stone-footed timber trestle piers down into moat
    if lod <= 1:
        for frac in (0.25, 0.55, 0.82):
            px = x0 + dx * frac
            py = y0 + dy * frac
            pz = z0 + (z1 - z0) * frac
            add_frustum(m, px, py, 1.4, 1.1, 4.0, pz - deck_t, 6, stone_dark, cap_top=True)


def build(m, lod):
    # Warm golden-buff Dniester limestone (linear RGB tuned for midday Godot PBR sun)
    stone        = material("DniesterLimestone",  (0.32, 0.26, 0.17), roughness=0.92)
    stone_dark   = material("BluffFootStone",     (0.22, 0.18, 0.12), roughness=0.95)
    brick_orn    = material("MoldavianBrickBand", (0.28, 0.11, 0.06), roughness=0.90)
    stucco       = material("PalaceStucco",       (0.48, 0.46, 0.41), roughness=0.88)
    roof_shingle = material("DarkWoodShingle",    (0.075, 0.065, 0.055), roughness=0.86)
    roof_warm    = material("WeatheredShingle",   (0.12, 0.09, 0.07), roughness=0.86)
    timber       = material("BridgeTimber",       (0.16, 0.11, 0.07), roughness=0.90)
    dark         = material("PortalEmbrasure",    (0.03, 0.025, 0.025), roughness=0.95)
    iron         = material("FinialIron",         (0.09, 0.09, 0.10), metallic=0.45, roughness=0.55)

    # 1. Massive Northern Keep (way/199498120, anchor at origin)
    add_extruded_poly(m, POLY_NORTH_TOWER, Z_FOOT, 4.0, stone_dark, cap_top=False, taper_bot=1.08, taper_top=1.01)
    add_extruded_poly(m, POLY_NORTH_TOWER, 4.0, 32.5, stone, cap_top=True, taper_bot=1.01, taper_top=0.98)
    # Recessed dark timber hoarding band under massive pyramidal roof
    add_extruded_poly(m, POLY_NORTH_TOWER, 30.2, 32.3, dark, cap_top=False, taper_bot=0.995, taper_top=0.995)
    add_pyramidal_roof(m, POLY_NORTH_TOWER, 32.0, 47.0, roof_shingle, overhang=2.2, flared=True)
    if lod <= 1:
        add_frustum(m, 0.0, 0.0, 0.16, 0.06, 46.8, 50.0, 6, iron)

    # 2. Western (Commandant's) Round Tower (way/235176312, (30.3, -30.2), r=6.3 m)
    add_round_khotyn_tower(m, 30.3, -30.2, 6.3, 34.5, 10.2, lod,
                           stone, stone_dark, roof_shingle, dark, iron, brick_orn=brick_orn)

    # 3. South-Western Round Tower (way/235176316, (106.8, -36.2), r=6.9 m)
    add_round_khotyn_tower(m, 106.8, -36.2, 6.9, 33.5, 12.0, lod,
                           stone, stone_dark, roof_shingle, dark, iron, brick_orn=None)

    # 4. South (Entrance Gate) Tower (way/199498151, (132.3, -16.5))
    add_extruded_poly(m, POLY_SOUTH_GATE, Z_FOOT, 12.0, stone_dark, cap_top=False, taper_bot=1.06, taper_top=1.01)
    add_extruded_poly(m, POLY_SOUTH_GATE, 12.0, 27.2, stone, cap_top=True, taper_bot=1.01, taper_top=0.99)
    add_pyramidal_roof(m, POLY_SOUTH_GATE, 26.8, 35.2, roof_warm, overhang=1.4, flared=True)
    # Large arched entrance portal on SE face (+X) toward moat bridge
    _quad(m, (137.8, -20.0, 14.5), (138.6, -15.2, 14.5),
          (138.6, -15.2, 19.8), (137.8, -20.0, 19.8), dark)
    if lod <= 1:
        add_frustum(m, 131.5, -15.6, 0.13, 0.05, 35.0, 37.6, 6, iron)

    # 5. Eastern Dniester-side Square Tower (way/235176318, (74.9, +14.0))
    add_extruded_poly(m, POLY_EAST_TOWER, Z_FOOT, 4.0, stone_dark, cap_top=False, taper_bot=1.08, taper_top=1.01)
    add_extruded_poly(m, POLY_EAST_TOWER, 4.0, 33.5, stone, cap_top=True, taper_bot=1.01, taper_top=0.98)
    add_extruded_poly(m, POLY_EAST_TOWER, 31.0, 33.2, dark, cap_top=False, taper_bot=0.995, taper_top=0.995)
    add_pyramidal_roof(m, POLY_EAST_TOWER, 33.0, 43.2, roof_shingle, overhang=1.5, flared=True)
    if lod <= 1:
        add_frustum(m, 75.0, 15.0, 0.13, 0.05, 43.0, 45.8, 6, iron)

    # 6. Soaring citadel curtain walls with Moldavian red-brick bands on west face & battlements
    add_citadel_wall(m, WALL_NW, 4.4, 31.5, ornament_side=-1, lod=lod,
                     stone=stone, stone_dark=stone_dark, brick_orn=brick_orn, dark=dark)
    add_citadel_wall(m, WALL_WEST_CURVE, 5.0, 31.8, ornament_side=-1, lod=lod,
                     stone=stone, stone_dark=stone_dark, brick_orn=brick_orn, dark=dark)
    add_citadel_wall(m, WALL_SOUTH_W, 4.5, 28.2, ornament_side=0, lod=lod,
                     stone=stone, stone_dark=stone_dark, brick_orn=brick_orn, dark=dark)
    add_citadel_wall(m, WALL_SOUTH_E, 3.8, 27.5, ornament_side=0, lod=lod,
                     stone=stone, stone_dark=stone_dark, brick_orn=brick_orn, dark=dark, postern_end=True)
    add_citadel_wall(m, WALL_RIVER, 4.2, 28.5, ornament_side=0, lod=lod,
                     stone=stone, stone_dark=stone_dark, brick_orn=brick_orn, dark=dark)

    # 7. Inner courtyard buildings (separate wings with steep dark shingle hipped roofs)
    # Commandant's Palace (way/199498123) + annex (way/235176320)
    add_pitched_building(m, 35.5, -16.8, 22.0, 11.8, -86.0, 2.0, 25.0, 7.8,
                         stucco, roof_shingle, dark, lod)
    add_pitched_building(m, 45.8, -11.8, 9.5, 9.5, -4.0, 2.0, 22.0, 5.0,
                         stucco, roof_warm, dark, lod)
    # Castle Church (way/235176311) — tall steep dark hipped roof beside Eastern Tower
    add_pitched_building(m, 65.0, 0.5, 24.5, 11.2, 88.0, 2.0, 25.5, 9.2,
                         stucco, roof_shingle, dark, lod)
    # Garrison Barracks (way/235176314) — long range along east/SE courtyard
    add_pitched_building(m, 86.0, 2.0, 29.5, 17.0, -2.0, 2.0, 22.8, 6.8,
                         stucco, roof_warm, dark, lod)
    # Courtyard Well Pavilion (way/199498129)
    add_pitched_building(m, 85.5, -22.3, 7.8, 7.5, -2.0, 8.0, 17.5, 4.2,
                         stone, roof_warm, dark, lod)
    # Small guard annex inside SW corner (way/235176319)
    add_pitched_building(m, 105.2, -26.0, 8.5, 5.8, -5.0, 10.0, 19.5, 3.4,
                         stone, roof_warm, dark, lod)

    # 8. Wooden moat entrance bridge
    add_entrance_bridge(m, lod, timber, stone_dark)


if __name__ == "__main__":
    export("khotyn-fortress", SIZE, build)
