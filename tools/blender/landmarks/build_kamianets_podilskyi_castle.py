"""Kamianets-Podilskyi Castle (Old Castle & Zamkovyi Bridge) — mid-1944 state (spec 0010).

Medieval Podolian fortress perched on a limestone rock peninsula in the Smotrych
River canyon, with 11 defensive towers, terraced curtain walls, courtyard
barracks, the Water Tower on the north cliff, and the fortified Zamkovyi
("Turkish") Bridge spanning the Smotrych gorge to the Old Town.

1944 state: Kamianets-Podilskyi was liberated by the Red Army on 26 March 1944
during the Kamianets-Podilskyi pocket; the Old Castle's medieval stone walls and
towers survived intact. Iconic red-brick corbelled machicolation drums and tall
conical shingled spires crown Rozhanka, Lanckoronska, and Tenchynska towers;
Papska (Karmelyuk), Kovpak, Lyatska (White), Nova Skhidna, and Vodyana (Water)
towers carry conical/hipped roofs; Denna and Nova Zakhidna remain open-topped
crenellated stone bastions.

OSM anchor: way/274749273 ("Стара фортеця", 24,102.4 m², size 303.166 x 162.084 m,
heading 84.0658°, GLO-90 H_env_c = 176.65 m MSL, relief 150.68..179.37 m).
Every tower, curtain wall, outer bastion, courtyard building, Water Tower
(way/234868863), and Zamkovyi Bridge span (way/807920687) is placed at its exact
local GLO-90 ground offset (dz = h - 176.65) with deep limestone footings
extending 12–16 m below local grade so the fortress hugs the steep Smotrych
canyon without floating or burial.
"""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from landmark_mesh import export, material

SIZE = (303.166, 162.084)
FOOTING = 14.0  # Deep limestone foundation into Smotrych canyon rock

# ── Circular/polygonal towers: (name, x, y, dz, r, wall_h, style, roof_h) ──
# styles: 'brick_spire' (red-brick machicolation + tall conical spire),
#         'brick_open'  (small turret with red-brick corbel parapet, open top),
#         'cone_stone'  (limestone cylinder + conical slate roof),
#         'cone_white'  (whitewashed cylinder + overhanging conical roof)
ROUND_TOWERS = [
    ("Papska",        32.36, -25.30, -12.51, 6.2, 22.0, "cone_stone",  7.0),
    ("Kovpak",        -7.34, -27.48,  -5.63, 4.1, 17.5, "cone_stone",  4.8),
    ("Tenchynska",   -58.69, -23.35,  -1.89, 4.9, 16.0, "brick_spire", 11.2),
    ("Lyatska",      -92.57,  -9.75,  -0.58, 7.0, 16.5, "cone_white",  5.8),
    ("Rozhanka",     -84.62,  46.95,  -1.43, 6.2, 17.5, "brick_spire", 12.5),
    ("Komendantska", -55.47,  36.31,  -1.27, 2.7, 15.0, "brick_open",  0.0),
    ("Lanckoronska", -25.74,  33.18,  -0.01, 6.1, 18.5, "brick_spire", 13.5),
    ("Vodyana",      -47.04,  95.85, -12.60, 5.9, 16.5, "cone_stone",  5.0),
]

# ── Polygonal towers (exact OSM rings in local metres) ──
POLY_DENNA = [
    (-111.03, 6.65), (-102.63, 22.41), (-105.21, 23.61), (-116.34, 28.78),
    (-118.97, 24.35), (-122.50, 18.44), (-120.96, 14.21), (-119.91, 13.41),
]
POLY_NOVA_ZAKHIDNA = [
    (-119.91, 13.41), (-128.93, 11.03), (-133.99, 12.18), (-138.59, 14.66),
    (-141.77, 18.23), (-142.44, 21.43), (-142.00, 25.72), (-139.23, 29.92),
    (-135.39, 32.54), (-129.56, 33.85), (-123.49, 30.46), (-118.97, 24.35),
    (-122.50, 18.44), (-120.96, 14.21),
]
POLY_NOVA_SKHIDNA = [
    (37.28, 30.50), (39.87, 26.77), (43.50, 21.50),
    (54.34, 22.39), (59.06, 36.82), (46.88, 41.35),
]

# ── Inner curtain walls (list of (x, y, dz)) with wall-walk roof ──
INNER_CURTAINS = [
    # North main curtain: Nova Skhidna -> Lanckoronska -> Rozhanka
    [(24.8, 32.4, -3.5), (-18.1, 38.5, -0.9), (-25.5, 41.0, -1.5),
     (-32.4, 40.7, -1.6), (-59.3, 54.1, -3.6), (-75.7, 62.2, -3.6), (-85.0, 53.2, -1.9)],
    [(-31.1, 31.0, 0.1), (-53.0, 35.7, -1.2)],
    [(-57.9, 36.9, -1.3), (-80.0, 42.9, -1.4)],
    # West curtains: Rozhanka -> Denna -> Lyatska
    [(-90.5, 48.9, -1.1), (-105.8, 39.7, 0.2), (-116.3, 28.8, 0.6)],
    [(-90.8, 37.9, -0.5), (-97.8, 33.7, -0.1), (-105.2, 23.6, 0.1)],
    [(-121.0, 14.2, 0.0), (-119.9, 13.4, -0.1), (-111.0, 6.6, -0.6), (-96.8, -4.2, -0.6)],
    # South curtain: Lyatska -> Tenchynska -> Kovpak -> Papska
    [(-85.8, -8.0, 0.1), (-78.4, -14.2, -0.1), (-73.3, -16.5, -0.4), (-61.0, -19.1, -1.0)],
    [(-54.5, -21.1, -1.5), (-44.9, -24.7, -2.7), (-43.2, -25.3, -2.9),
     (-28.6, -27.6, -4.2), (-11.0, -25.9, -4.9)],
    [(-3.6, -26.0, -5.5), (9.7, -28.5, -8.5), (21.3, -28.3, -10.9), (27.0, -28.3, -12.1)],
    # East curtain: Papska -> Gate -> Nova Skhidna
    [(38.5, -24.6, -13.6), (47.6, -22.7, -15.0), (46.5, -9.7, -12.3),
     (45.8, -2.5, -10.7), (44.8, 10.0, -8.1), (43.5, 21.5, -5.7)],
    # Inner north stub
    [(22.9, 19.5, -1.3), (21.9, 16.4, -1.7), (15.8, 20.3, 0.3), (6.7, 21.9, 0.9)],
]

# ── Outer terraced scarp / casemate / barbican walls (open crenellated parapet) ──
OUTER_WALLS = [
    # South lower casemate bastion (way/274748061, prominent in ref_02)
    (9.5, 2.8, [(-44.9, -24.7, -2.7), (-55.1, -49.7, -7.1), (-32.1, -70.4, -13.0),
                (-28.0, -71.2, -13.6), (-1.8, -59.2, -14.2), (35.6, -60.6, -20.8),
                (47.4, -26.1, -15.7), (47.6, -22.7, -15.0)]),
    # North outer scarp wall (way/807922777)
    (8.5, 2.4, [(84.1, 57.0, -17.5), (59.0, 52.9, -12.5), (55.8, 50.6, -11.5),
                (30.6, 53.7, -9.2), (27.6, 54.8, -9.2), (14.9, 56.1, -8.3),
                (1.8, 56.4, -7.2), (-64.7, 77.3, -6.9), (-73.7, 80.5, -6.4), (-78.5, 81.0, -5.9)]),
    # Water tower connecting wall (way/274741662)
    (7.5, 2.2, [(-64.7, 77.3, -6.9), (-59.0, 89.8, -9.8), (-55.0, 87.7, -9.9), (-51.5, 91.9, -11.2)]),
    # East barbican approach north wall (way/274741661)
    (9.0, 2.4, [(146.9, 81.0, -25.8), (130.1, 73.6, -24.6), (124.7, 72.4, -24.3),
                (119.6, 74.1, -24.0), (114.6, 70.7, -23.6), (113.9, 65.8, -23.4),
                (94.7, 56.9, -19.6), (84.1, 57.0, -17.5)]),
    # East barbican approach south wall (way/807922782 + way/274748052)
    (9.0, 2.4, [(45.8, -2.5, -10.7), (49.7, -5.9, -12.2), (61.4, 5.4, -12.7),
                (75.6, 18.0, -14.9), (92.5, 35.2, -17.9), (98.2, 40.8, -19.1),
                (105.0, 40.4, -21.0), (107.6, 47.4, -21.4), (134.7, 64.0, -24.7),
                (151.6, 71.0, -26.0), (172.7, 84.7, -27.4)]),
]

# ── Zamkovyi ("Turkish") Bridge centreline: (x, y, dz_ground, z_deck) ──
# Massive solid-wall stone bridge carrying Zamkova Street across Smotrych gorge
BRIDGE_PTS = [
    (116.2,  58.5, -23.2, -14.8),
    (130.7,  66.4, -24.5, -14.0),
    (151.0,  77.5, -26.0, -13.2),
    (170.9,  88.3, -27.2, -12.8),
    (187.6,  96.0, -27.5, -12.6),
    (204.5, 102.9, -27.8, -12.6),
    (219.9, 108.5, -28.0, -12.8),
    (231.1, 112.4, -27.8, -13.2),
    (252.0, 119.8, -24.8, -14.4),
    (272.0, 126.5, -21.8, -15.6),
]

# ── Courtyard barracks & gatehouse blocks: (cx, cy, L, W, yaw_deg, dz, wall_h, roof_h, wall_kind) ──
COURTYARD_BUILDINGS = [
    # North-east barracks (way/274743141)
    (-5.0,  18.5, 38.5, 10.5, -11.5,  1.2,  6.2, 3.2, "stucco"),
    # North-west barracks (way/274743143)
    (-56.5, 29.5, 48.0, 10.2, -13.0, -0.6,  6.2, 3.2, "stucco"),
    # White Gatehouse Pavilion behind Nova Skhidna (way/274743146, visible in ref_01)
    (31.2,  25.5, 13.5, 11.8, -12.0, -2.4, 13.0, 4.2, "stucco"),
    # South casemate barracks (way/274746007)
    (8.5,  -24.2, 24.5,  7.6,  -3.5, -7.3,  6.8, 3.0, "stucco"),
    # SE corner bastion-house beside Papska (way/274746009)
    (40.0, -16.8, 13.2, 12.5,  -5.0, -12.4, 14.5, 3.4, "stone"),
    # NW small guardhouse beside Rozhanka (way/274743147)
    (-85.0, 39.5,  9.5,  6.2, -14.0, -0.8,  6.5, 2.6, "stone"),
]


def _quad(m, a, b, c, d, mat):
    m.add([a, b, c, d], [(0, 1, 2, 3)], mat)


def _tri(m, a, b, c, mat):
    m.add([a, b, c], [(0, 1, 2)], mat)


def _poly_centroid(pts):
    return (sum(p[0] for p in pts) / len(pts), sum(p[1] for p in pts) / len(pts))


def add_oriented_box(m, cx, cy, z0, z1, wx, wy, yaw, mat, taper=1.0):
    """Axis-oriented box in the horizontal plane (yaw rotates local +X)."""
    c, s = math.cos(yaw), math.sin(yaw)
    hx, hy = wx * 0.5, wy * 0.5
    corners = [(-hx, -hy), (hx, -hy), (hx, hy), (-hx, hy)]
    bot = [(cx + x * c - y * s, cy + x * s + y * c, z0) for x, y in corners]
    top = [(cx + (x * c - y * s) * taper, cy + (x * s + y * c) * taper, z1)
           for x, y in corners]
    m.prism(bot, top, mat)


def add_corbel_ring(m, cx, cy, z0, z1, r, n, mat, lod):
    """Projecting masonry corbels under a machicolation drum."""
    if lod >= 2:
        return
    for k in range(n):
        a = math.tau * k / n
        add_oriented_box(m, cx + math.cos(a) * r, cy + math.sin(a) * r,
                         z0, z1, 0.95, 0.5, a, mat)


def add_shingle_rings(m, cx, cy, r0, z0, z1, segs, mat, lod, rings=4):
    """Thin overlapping shingle courses up a conical spire."""
    if lod >= 2:
        return
    for k in range(1, rings):
        z = z0 + (z1 - z0) * k / rings
        r = r0 * (z1 - z) / (z1 - z0)
        add_frustum(m, cx, cy, max(0.05, r - 0.04), r + 0.10, z, z + 0.10,
                    segs, mat, cap_top=False)


def add_poly_band(m, pts, z0, z1, mat, scale0=0.972, scale1=1.02):
    pts = _ensure_ccw(pts)
    cx, cy = _poly_centroid(pts)
    lo = [(cx + (x - cx) * scale0, cy + (y - cy) * scale0) for x, y in pts]
    hi = [(cx + (x - cx) * scale1, cy + (y - cy) * scale1) for x, y in pts]
    # explicit ring from the inner lower ring to the outer upper ring
    n = len(pts)
    for i in range(n):
        j = (i + 1) % n
        _quad(m, (lo[i][0], lo[i][1], z0), (lo[j][0], lo[j][1], z0),
              (hi[j][0], hi[j][1], z1), (hi[i][0], hi[i][1], z1), mat)


def add_poly_merlons(m, pts, z_top, mat, lod, count=None):
    """Open crenellated parapet around a polygonal bastion rim."""
    if lod >= 2:
        return
    pts = _ensure_ccw(pts)
    for i in range(len(pts)):
        p0, p1 = pts[i], pts[(i + 1) % len(pts)]
        dx, dy = p1[0] - p0[0], p1[1] - p0[1]
        seg = math.hypot(dx, dy)
        if seg < 1.5:
            continue
        n = count or max(2, int(seg // 2.8))
        yaw = math.atan2(dy, dx)
        for k in range(n):
            t = (k + 0.5) / n
            x = p0[0] + dx * t
            y = p0[1] + dy * t
            add_oriented_box(m, x, y, z_top - 0.10, z_top + 1.05,
                             seg / n * 0.62, 0.55, yaw, mat)


def _ensure_ccw(pts):
    area = 0.0
    for i in range(len(pts)):
        x0, y0 = pts[i]
        x1, y1 = pts[(i + 1) % len(pts)]
        area += x0 * y1 - x1 * y0
    return list(pts) if area >= 0 else list(reversed(pts))


def add_extruded_poly(m, pts, z0, z1, mat, cap_top=True, cap_bot=False, taper=1.0):
    """Extrude a 2D polygon from z0 to z1 with optional inward top taper."""
    pts = _ensure_ccw(pts)
    cx, cy = _poly_centroid(pts)
    n = len(pts)
    bot = [(x, y, z0) for x, y in pts]
    top = [(cx + (x - cx) * taper, cy + (y - cy) * taper, z1) for x, y in pts]
    for i in range(n):
        j = (i + 1) % n
        _quad(m, bot[i], bot[j], top[j], top[i], mat)
    if cap_top and n >= 3:
        center = (cx, cy, z1)
        for i in range(n):
            j = (i + 1) % n
            _tri(m, center, top[i], top[j], mat)
    if cap_bot and n >= 3:
        center = (cx, cy, z0)
        for i in range(n):
            j = (i + 1) % n
            _tri(m, center, bot[j], bot[i], mat)


def add_poly_roof(m, pts, z_eave, z_peak, mat, overhang=0.55):
    """Pyramidal / hipped roof over an arbitrary 2D polygon."""
    pts = _ensure_ccw(pts)
    cx, cy = _poly_centroid(pts)
    n = len(pts)
    eave = []
    for x, y in pts:
        dx, dy = x - cx, y - cy
        d = math.hypot(dx, dy) or 1.0
        eave.append((x + dx / d * overhang, y + dy / d * overhang, z_eave))
    apex = (cx, cy, z_peak)
    for i in range(n):
        j = (i + 1) % n
        _tri(m, eave[i], eave[j], apex, mat)


def add_pitched_box(m, cx, cy, length, width, yaw_deg, z_bot, z_eave, roof_h,
                    wall_mat, roof_mat, dark_mat, lod):
    """Rotated rectangular wing with separate pitched roof & window recesses."""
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
    # battered stone plinth at grade and a moulded eaves band
    pl0 = [to_w(x + (0.35 if x > 0 else -0.35),
                y + (0.35 if y > 0 else -0.35), z_bot + 8.0)
           for x, y in corners]
    pl1 = [to_w(x, y, z_bot + 9.1) for x, y in corners]
    for i in range(4):
        j = (i + 1) % 4
        _quad(m, pl0[i], pl0[j], pl1[j], pl1[i], wall_mat)
    _quad(m, top[0], top[1], top[2], top[3], wall_mat)

    # Pitched hipped/gabled roof with modest eave overhang
    oh = 0.45
    rl = max(0.5, hl - hw * 0.55)
    e0 = to_w(-hl - oh, -hw - oh, z_eave - 0.15)
    e1 = to_w(hl + oh, -hw - oh, z_eave - 0.15)
    e2 = to_w(hl + oh, hw + oh, z_eave - 0.15)
    e3 = to_w(-hl - oh, hw + oh, z_eave - 0.15)
    r0 = to_w(-rl, 0.0, z_eave + roof_h)
    r1 = to_w(rl, 0.0, z_eave + roof_h)
    _quad(m, e0, e1, r1, r0, roof_mat)
    _quad(m, e2, e3, r0, r1, roof_mat)
    _tri(m, e1, e2, r1, roof_mat)
    _tri(m, e3, e0, r0, roof_mat)

    if lod == 0 and length > 11.0:
        n_win = max(2, int(length // 5.2))
        wz0 = z_eave - 3.6
        wz1 = z_eave - 1.5
        if wz0 > z_bot + 1.0:
            for side in (-1.0, 1.0):
                wy = side * (hw + 0.08)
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
                    # pale stone sill and lintel around each window
                    sxp, syp, _ = to_w(wx, side * (hw + 0.15), 0.0)
                    add_oriented_box(m, sxp, syp, wz0 - 0.20, wz0 - 0.02,
                                     1.55, 0.30, rad, wall_mat)
                    add_oriented_box(m, sxp, syp, wz1 + 0.04, wz1 + 0.24,
                                     1.55, 0.30, rad, wall_mat)
        # stone ridge and a chimney on each long roof
        m.beam(r0, r1, 0.36, wall_mat, depth=0.34)
        chx, chy, _ = to_w(-hl * 0.55, hw * 0.32, 0.0)
        add_oriented_box(m, chx, chy, z_eave + roof_h * 0.55,
                         z_eave + roof_h + 1.35, 0.78, 0.78, rad, wall_mat)
        add_oriented_box(m, chx, chy, z_eave + roof_h + 1.35,
                         z_eave + roof_h + 1.55, 0.95, 0.95, rad, wall_mat)


def add_frustum(m, cx, cy, r0, r1, z0, z1, segs, mat, cap_top=True):
    """Tapered cylinder frustum from (r0, z0) to (r1, z1)."""
    b = []
    t = []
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
    """Conical spire from (r, z0) to apex (cx, cy, z1)."""
    apex = (cx, cy, z1)
    ring = []
    for i in range(segs):
        a = 2.0 * math.pi * i / segs
        ring.append((cx + math.cos(a) * r, cy + math.sin(a) * r, z0))
    for i in range(segs):
        j = (i + 1) % segs
        _tri(m, ring[i], ring[j], apex, mat)


def add_round_tower(m, x, y, dz, r, wall_h, style, roof_h, lod,
                    stone, stone_dark, stucco, brick, roof_slate, dark, iron):
    """Build one circular Kamianets tower with deep canyon footing & optional brick crown."""
    segs = 18 if lod == 0 else (12 if lod == 1 else 8)
    z_bot = dz - FOOTING
    z_plinth = dz + 2.5
    z_top = dz + wall_h

    # Battered limestone foundation into canyon rock
    add_frustum(m, x, y, r * 1.18, r * 1.04, z_bot, z_plinth, segs, stone_dark, cap_top=False)
    # Main tower shaft
    shaft_mat = stucco if style == "cone_white" else stone
    add_frustum(m, x, y, r * 1.04, r * 0.96, z_plinth, z_top, segs, shaft_mat, cap_top=(style != "brick_open"))

    # Weathered ashlar string courses up the shaft (straddle the tapered face)
    if lod < 2:
        for frac in (0.30, 0.58, 0.84):
            z = z_plinth + (z_top - z_plinth) * frac
            rs = r * (1.04 - 0.08 * frac)
            add_frustum(m, x, y, rs - 0.06, rs + 0.12, z, z + 0.28,
                        segs, stone_dark, cap_top=False)

    # Subtle stone string course / arrow slits at LOD0
    if lod == 0:
        n_slits = 6 if r >= 5.0 else 4
        for tier in (0.45, 0.72):
            zt = dz + wall_h * tier
            for k in range(n_slits):
                ang = (k + (0.5 if tier > 0.6 else 0.0)) * 2.0 * math.pi / n_slits
                ca, sa = math.cos(ang), math.sin(ang)
                tx, ty = -sa, ca
                rr = r * 1.01
                sw = 0.32
                sh = 1.15
                p0 = (x + ca * rr - tx * sw, y + sa * rr - ty * sw, zt - sh * 0.5)
                p1 = (x + ca * rr + tx * sw, y + sa * rr + ty * sw, zt - sh * 0.5)
                p2 = (x + ca * rr + tx * sw, y + sa * rr + ty * sw, zt + sh * 0.5)
                p3 = (x + ca * rr - tx * sw, y + sa * rr - ty * sw, zt + sh * 0.5)
                _quad(m, p0, p1, p2, p3, dark)

    if style == "brick_spire":
        # Corbelled stone ring + projecting red-brick machicolation drum
        z_corb = z_top + 0.9
        z_drum = z_corb + 3.1
        add_frustum(m, x, y, r * 0.96, r * 1.12, z_top, z_corb, segs, stone_dark, cap_top=False)
        add_corbel_ring(m, x, y, z_top - 0.15, z_corb + 0.1, r * 1.02,
                        max(10, segs), stone_dark, lod)
        add_frustum(m, x, y, r * 1.12, r * 1.14, z_corb, z_drum, segs, brick, cap_top=True)
        # red-brick machicolation band and stone cordon under the spire
        add_frustum(m, x, y, r * 1.145, r * 1.145, z_drum - 0.45,
                    z_drum - 0.10, segs, brick, cap_top=False)
        add_frustum(m, x, y, r * 1.20, r * 1.20, z_drum, z_drum + 0.22,
                    segs, stone_dark, cap_top=False)
        # Arched embrasures around red-brick drum (LOD0/LOD1)
        if lod <= 1:
            n_emb = 12 if lod == 0 else 8
            for k in range(n_emb):
                ang = k * 2.0 * math.pi / n_emb
                ca, sa = math.cos(ang), math.sin(ang)
                tx, ty = -sa, ca
                rr = r * 1.16
                ew = 0.42
                p0 = (x + ca * rr - tx * ew, y + sa * rr - ty * ew, z_corb + 0.7)
                p1 = (x + ca * rr + tx * ew, y + sa * rr + ty * ew, z_corb + 0.7)
                p2 = (x + ca * rr + tx * ew, y + sa * rr + ty * ew, z_drum - 0.5)
                p3 = (x + ca * rr - tx * ew, y + sa * rr - ty * ew, z_drum - 0.5)
                _quad(m, p0, p1, p2, p3, dark)
        # Tall concave-bell-flared steep conical shingle spire (2 stages for crisp flair)
        z_mid = z_drum + roof_h * 0.20
        z_apex = z_drum + roof_h
        # stone soffit plugs the drum-to-spire gap so the roof is welded on
        add_frustum(m, x, y, r * 1.10, r * 1.24, z_drum - 0.35, z_drum - 0.20,
                    segs, stone_dark, cap_top=False)
        add_frustum(m, x, y, r * 1.24, r * 0.84, z_drum - 0.2, z_mid, segs, roof_slate, cap_top=False)
        add_cone(m, x, y, r * 0.84, z_mid, z_apex, segs, roof_slate)
        add_shingle_rings(m, x, y, r * 0.84, z_mid, z_apex, segs,
                          roof_slate, lod, rings=4)
        # Finial mast (no flags or banners in the mid-1944 state)
        if lod <= 1:
            add_frustum(m, x, y, 0.14, 0.06, z_apex - 0.3, z_apex + 3.2, 6, iron)
            add_frustum(m, x, y, 0.20, 0.20, z_apex + 1.3, z_apex + 1.55, 6, iron)

    elif style == "brick_open":
        # Small watch-turret with projecting red-brick corbelled parapet (roofless)
        z_corb = z_top + 0.65
        z_drum = z_corb + 2.0
        add_frustum(m, x, y, r * 0.96, r * 1.14, z_top, z_corb, segs, stone_dark, cap_top=False)
        add_frustum(m, x, y, r * 1.14, r * 1.15, z_corb, z_drum, segs, brick, cap_top=True)
        # Recessed dark inner well
        add_frustum(m, x, y, r * 0.82, r * 0.82, z_corb + 0.2, z_drum + 0.05, segs, dark, cap_top=True)

    elif style in ("cone_stone", "cone_white"):
        oh = 1.26 if style == "cone_white" else 1.18
        # sloped stone soffit grounds the cone on the shaft, then shingle courses
        add_frustum(m, x, y, r * 0.94, r * oh + 0.08,
                    z_top - 0.45, z_top - 0.25, segs, stone_dark, cap_top=False)
        add_cone(m, x, y, r * oh, z_top - 0.25, z_top + roof_h, segs, roof_slate)
        add_shingle_rings(m, x, y, r * oh, z_top - 0.25, z_top + roof_h,
                          segs, roof_slate, lod, rings=3)
        if lod == 0:
            add_frustum(m, x, y, 0.12, 0.05, z_top + roof_h - 0.2, z_top + roof_h + 1.6, 6, iron)


def add_wall_chain(m, pts, wall_h, wall_w, roofed, lod,
                   stone, stone_dark, roof_slate, dark, gate_mid=False):
    """Build a terrain-following curtain wall chain with deep footings."""
    hw = wall_w * 0.5
    for i in range(len(pts) - 1):
        x0, y0, z0 = pts[i]
        x1, y1, z1 = pts[i + 1]
        dx, dy = x1 - x0, y1 - y0
        seg = math.hypot(dx, dy)
        if seg < 0.8:
            continue
        ux, uy = dx / seg, dy / seg
        nx, ny = -uy, ux
        # Slight longitudinal overlap so corners join cleanly
        ov = min(0.8, hw * 0.65)
        ax, ay = x0 - ux * ov, y0 - uy * ov
        bx, by = x1 + ux * ov, y1 + uy * ov

        zb0, zb1 = z0 - FOOTING, z1 - FOOTING
        zp0, zp1 = z0 + 2.2, z1 + 2.2
        zt0, zt1 = z0 + wall_h, z1 + wall_h

        # Battered lower stone plinth & main wall (outward CCW normals:
        # u x +z = (-nx, -ny), so side < 0 uses (a->b->top) and side > 0 uses (b->a->top))
        bw = hw * 1.28
        for side in (-1.0, 1.0):
            s0 = (ax + nx * bw * side, ay + ny * bw * side, zb0)
            s1 = (bx + nx * bw * side, by + ny * bw * side, zb1)
            t0 = (ax + nx * hw * side, ay + ny * hw * side, zp0)
            t1 = (bx + nx * hw * side, by + ny * hw * side, zp1)
            u0 = (ax + nx * hw * side, ay + ny * hw * side, zt0)
            u1 = (bx + nx * hw * side, by + ny * hw * side, zt1)
            if side < 0:
                _quad(m, s0, s1, t1, t0, stone_dark)
                _quad(m, t0, t1, u1, u0, stone)
            else:
                _quad(m, s1, s0, t0, t1, stone_dark)
                _quad(m, t1, t0, u0, u1, stone)

        # End caps (outward normals -u at a, +u at b)
        _quad(m, (ax + nx * hw, ay + ny * hw, zb0), (ax - nx * hw, ay - ny * hw, zb0),
              (ax - nx * hw, ay - ny * hw, zt0), (ax + nx * hw, ay + ny * hw, zt0), stone)
        _quad(m, (bx - nx * hw, by - ny * hw, zb1), (bx + nx * hw, by + ny * hw, zb1),
              (bx + nx * hw, by + ny * hw, zt1), (bx - nx * hw, by - ny * hw, zt1), stone)

        if roofed:
            # Pitched dark-shingle wall-walk roof over inner curtain (outward normals)
            rw = hw + 0.55
            rh = 2.0
            c0 = (ax, ay, zt0 + rh)
            c1 = (bx, by, zt1 + rh)
            l0 = (ax + nx * rw, ay + ny * rw, zt0 - 0.1)
            l1 = (bx + nx * rw, by + ny * rw, zt1 - 0.1)
            r0 = (ax - nx * rw, ay - ny * rw, zt0 - 0.1)
            r1 = (bx - nx * rw, by - ny * rw, zt1 - 0.1)
            _quad(m, l1, l0, c0, c1, roof_slate)
            _quad(m, r0, r1, c1, c0, roof_slate)
            _tri(m, l0, r0, c0, roof_slate)
            _tri(m, r1, l1, c1, roof_slate)
        else:
            # Flat stone wall walk top (+z normal: CCW around a_r -> b_r -> b_l -> a_l)
            _quad(m, (ax - nx * hw, ay - ny * hw, zt0), (bx - nx * hw, by - ny * hw, zt1),
                  (bx + nx * hw, by + ny * hw, zt1), (ax + nx * hw, ay + ny * hw, zt0), stone_dark)
            # crenellated merlons on the open outer parapet
            if lod < 2:
                n_mer = max(2, int(seg // 3.4))
                myaw = math.atan2(dy, dx)
                for k in range(n_mer):
                    t = (k + 0.5) / n_mer
                    zc = z0 + (z1 - z0) * t + wall_h
                    add_oriented_box(m, x0 + dx * t, y0 + dy * t, zc - 0.10,
                                     zc + 1.05, seg / n_mer * 0.60, 0.55,
                                     myaw, stone)
            # protruding weathered string course on both wall faces
            if lod < 2:
                off = hw + 0.07
                for side in (-1.0, 1.0):
                    z0m = z0 + wall_h * 0.55
                    z1m = z1 + wall_h * 0.55
                    q0 = (ax + nx * off * side, ay + ny * off * side, z0m - 0.16)
                    q1 = (bx + nx * off * side, by + ny * off * side, z1m - 0.16)
                    q2 = (bx + nx * off * side, by + ny * off * side, z1m + 0.16)
                    q3 = (ax + nx * off * side, ay + ny * off * side, z0m + 0.16)
                    if side < 0:
                        _quad(m, q0, q1, q2, q3, stone_dark)
                    else:
                        _quad(m, q1, q0, q3, q2, stone_dark)

        # Loopholes / gunports along longer segments (LOD0)
        if lod == 0 and seg > 8.0:
            n_ports = max(1, int(seg // 6.5))
            for k in range(n_ports):
                frac = (k + 0.5) / n_ports
                px = x0 + dx * frac
                py = y0 + dy * frac
                pz = z0 + (z1 - z0) * frac + wall_h * 0.72
                w_p = 0.55 if not roofed else 0.35
                h_p = 1.0 if not roofed else 0.75
                for side in (-1.0, 1.0):
                    off = (hw + 0.08) * side
                    q0 = (px - ux * w_p + nx * off, py - uy * w_p + ny * off, pz - h_p * 0.5)
                    q1 = (px + ux * w_p + nx * off, py + uy * w_p + ny * off, pz - h_p * 0.5)
                    q2 = (px + ux * w_p + nx * off, py + uy * w_p + ny * off, pz + h_p * 0.5)
                    q3 = (px - ux * w_p + nx * off, py - uy * w_p + ny * off, pz + h_p * 0.5)
                    if side < 0:
                        _quad(m, q0, q1, q2, q3, dark)
                    else:
                        _quad(m, q1, q0, q3, q2, dark)

        # East castle arched gateway portal (around x~45.3, y~3.5)
        if gate_mid and x0 > 40.0 and min(y0, y1) < 5.0 < max(y0, y1):
            mx, my = (x0 + x1) * 0.5, (y0 + y1) * 0.5
            mz = (z0 + z1) * 0.5
            for side in (-1.0, 1.0):
                off = (hw + 0.15) * side
                g0 = (mx - ux * 2.1 + nx * off, my - uy * 2.1 + ny * off, mz - 0.5)
                g1 = (mx + ux * 2.1 + nx * off, my + uy * 2.1 + ny * off, mz - 0.5)
                g2 = (mx + ux * 2.1 + nx * off, my + uy * 2.1 + ny * off, mz + 4.4)
                g3 = (mx - ux * 2.1 + nx * off, my - uy * 2.1 + ny * off, mz + 4.4)
                if side < 0:
                    _quad(m, g0, g1, g2, g3, dark)
                else:
                    _quad(m, g1, g0, g3, g2, dark)


def add_zamkovyi_bridge(m, lod, stone, stone_dark, road_mat, dark):
    """Zamkovyi ('Turkish') Bridge spanning the Smotrych gorge (x = +116..+272)."""
    hw_top = 4.6
    hw_bot = 6.6
    parapet_h = 1.4
    parapet_w = 0.65
    z_river_foot = -42.0  # 134.6 m MSL — well below 148.6 m GLO-90 riverbed

    for i in range(len(BRIDGE_PTS) - 1):
        x0, y0, zg0, zd0 = BRIDGE_PTS[i]
        x1, y1, zg1, zd1 = BRIDGE_PTS[i + 1]
        dx, dy = x1 - x0, y1 - y0
        seg = math.hypot(dx, dy)
        if seg < 1.0:
            continue
        ux, uy = dx / seg, dy / seg
        nx, ny = -uy, ux
        ax, ay = x0 - ux * 0.6, y0 - uy * 0.6
        bx, by = x1 + ux * 0.6, y1 + uy * 0.6

        # Solid battered masonry wall-bridge sides down to canyon floor (outward CCW)
        for side in (-1.0, 1.0):
            b0 = (ax + nx * hw_bot * side, ay + ny * hw_bot * side, z_river_foot)
            b1 = (bx + nx * hw_bot * side, by + ny * hw_bot * side, z_river_foot)
            t0 = (ax + nx * hw_top * side, ay + ny * hw_top * side, zd0)
            t1 = (bx + nx * hw_top * side, by + ny * hw_top * side, zd1)
            p_out0 = (ax + nx * hw_top * side, ay + ny * hw_top * side, zd0 + parapet_h)
            p_out1 = (bx + nx * hw_top * side, by + ny * hw_top * side, zd1 + parapet_h)
            p_in0 = (ax + nx * (hw_top - parapet_w) * side, ay + ny * (hw_top - parapet_w) * side, zd0 + parapet_h)
            p_in1 = (bx + nx * (hw_top - parapet_w) * side, by + ny * (hw_top - parapet_w) * side, zd1 + parapet_h)
            d_in0 = (ax + nx * (hw_top - parapet_w) * side, ay + ny * (hw_top - parapet_w) * side, zd0)
            d_in1 = (bx + nx * (hw_top - parapet_w) * side, by + ny * (hw_top - parapet_w) * side, zd1)
            if side < 0:
                _quad(m, b0, b1, t1, t0, stone_dark)
                _quad(m, t0, t1, p_out1, p_out0, stone)
                _quad(m, p_out0, p_out1, p_in1, p_in0, stone)
                _quad(m, d_in1, d_in0, p_in0, p_in1, stone)
            else:
                _quad(m, b1, b0, t0, t1, stone_dark)
                _quad(m, t1, t0, p_out0, p_out1, stone)
                _quad(m, p_in0, p_in1, p_out1, p_out0, stone)
                _quad(m, d_in0, d_in1, p_in1, p_in0, stone)

        # Cobble road deck (+z normal)
        _quad(m, (ax - nx * (hw_top - parapet_w), ay - ny * (hw_top - parapet_w), zd0),
              (bx - nx * (hw_top - parapet_w), by - ny * (hw_top - parapet_w), zd1),
              (bx + nx * (hw_top - parapet_w), by + ny * (hw_top - parapet_w), zd1),
              (ax + nx * (hw_top - parapet_w), ay + ny * (hw_top - parapet_w), zd0),
              road_mat)

        # Recessed tall relieving / flood arches on the battered outer faces
        if lod <= 1 and seg > 8.0:
            mx, my = (x0 + x1) * 0.5, (y0 + y1) * 0.5
            zd_m = (zd0 + zd1) * 0.5
            aw = min(seg * 0.30, 7.5)
            z_bot = zd_m - 15.0
            z_spring = zd_m - 8.0
            z_top = zd_m - 2.6
            if z_bot > z_river_foot + 6.0:
                for side in (-1.0, 1.0):
                    pts = [(-aw, z_bot), (aw, z_bot), (aw, z_spring),
                           (0.0, z_top), (-aw, z_spring)]
                    if side > 0:
                        pts = list(reversed(pts))
                    poly = []
                    for u, zz in pts:
                        t = (zz - z_river_foot) / max(1.0, zd_m - z_river_foot)
                        w = hw_bot + (hw_top - hw_bot) * t + 0.07
                        poly.append((mx + ux * u + nx * w * side,
                                     my + uy * u + ny * w * side, zz))
                    m.add(poly, [tuple(range(len(poly)))], dark)
                    if lod == 0:
                        for (ua, za), (ub, zb) in zip(pts, pts[1:] + pts[:1]):
                            ta = (za - z_river_foot) / max(1.0, zd_m - z_river_foot)
                            tb = (zb - z_river_foot) / max(1.0, zd_m - z_river_foot)
                            wa = hw_bot + (hw_top - hw_bot) * ta + 0.14
                            wb = hw_bot + (hw_top - hw_bot) * tb + 0.14
                            m.beam((mx + ux * ua + nx * wa * side,
                                    my + uy * ua + ny * wa * side, za),
                                   (mx + ux * ub + nx * wb * side,
                                    my + uy * ub + ny * wb * side, zb),
                                   0.24, stone, depth=0.34)

        # Heavy masonry buttress piers + recessed relieving arches (LOD0/LOD1)
        if lod <= 1:
            bw = 1.6
            proj = 1.6
            for side in (-1.0, 1.0):
                px = x0 + nx * (hw_top + 0.9) * side
                py = y0 + ny * (hw_top + 0.9) * side
                px_out = x0 + nx * (hw_bot + proj) * side
                py_out = y0 + ny * (hw_bot + proj) * side
                f0 = (px_out - ux * bw, py_out - uy * bw, z_river_foot)
                f1 = (px_out + ux * bw, py_out + uy * bw, z_river_foot)
                f2 = (px + ux * (bw * 0.85), py + uy * (bw * 0.85), zd0 - 0.6)
                f3 = (px - ux * (bw * 0.85), py - uy * (bw * 0.85), zd0 - 0.6)
                i0 = (x0 - ux * bw + nx * (hw_bot - 0.5) * side, y0 - uy * bw + ny * (hw_bot - 0.5) * side, z_river_foot)
                i1 = (x0 + ux * bw + nx * (hw_bot - 0.5) * side, y0 + uy * bw + ny * (hw_bot - 0.5) * side, z_river_foot)
                i2 = (x0 + ux * (bw * 0.85) + nx * (hw_top - 0.4) * side, y0 + uy * (bw * 0.85) + ny * (hw_top - 0.4) * side, zd0 - 0.6)
                i3 = (x0 - ux * (bw * 0.85) + nx * (hw_top - 0.4) * side, y0 - uy * (bw * 0.85) + ny * (hw_top - 0.4) * side, zd0 - 0.6)
                if side < 0:
                    _quad(m, f0, f1, f2, f3, stone)
                    _quad(m, i0, f0, f3, i3, stone_dark)
                    _quad(m, f1, i1, i2, f2, stone_dark)
                    _quad(m, f3, f2, i2, i3, stone)
                else:
                    _quad(m, f1, f0, f3, f2, stone)
                    _quad(m, f0, i0, i3, f3, stone_dark)
                    _quad(m, i1, f1, f2, i2, stone_dark)
                    _quad(m, i3, i2, f2, f3, stone)

    # Fortified gatehouse where the bridge meets the Smotrych barbican
    gx, gy = 123.6, 62.6
    yaw = math.atan2(66.4 - 58.5, 130.7 - 116.2)
    gz = -14.4
    add_oriented_box(m, gx, gy, z_river_foot, gz + 1.0, 10.4, 9.8, yaw,
                     stone, taper=0.88)
    add_oriented_box(m, gx, gy, gz + 1.0, gz + 8.6, 9.4, 8.8, yaw, stone)
    if lod < 2:
        add_oriented_box(m, gx, gy, gz + 2.8, gz + 3.1, 9.6, 9.0, yaw, stone_dark)
        add_oriented_box(m, gx, gy, gz + 7.9, gz + 8.4, 9.9, 9.3, yaw, stone_dark)
        cu, su = math.cos(yaw), math.sin(yaw)
        nu, nv = -su, cu
        # pointed carriage passage on both faces
        for side in (-1.0, 1.0):
            pts = [(-3.4, gz + 0.10), (3.4, gz + 0.10), (3.4, gz + 3.9),
                   (0.0, gz + 5.1), (-3.4, gz + 3.9)]
            if side > 0:
                pts = list(reversed(pts))
            poly = [(gx + cu * u + nu * 4.55 * side,
                     gy + su * u + nv * 4.55 * side, zz) for u, zz in pts]
            m.add(poly, [tuple(range(len(poly)))], dark)
        # merlons and corbels around the crown
        for side in (-1.0, 1.0):
            for k in range(4):
                u = -3.4 + (k + 0.5) * 1.7
                add_oriented_box(m, gx + cu * u + nu * 4.55 * side,
                                 gy + su * u + nv * 4.55 * side,
                                 gz + 8.6, gz + 9.8, 0.95, 0.6, yaw, stone)
                v = -3.4 + (k + 0.5) * 1.7
                add_oriented_box(m, gx + nu * 4.55 * side + cu * v,
                                 gy + nv * 4.55 * side + su * v,
                                 gz + 8.6, gz + 9.8, 0.95, 0.6, yaw, stone)
            for k in range(5):
                u = -3.8 + k * 1.9
                add_oriented_box(m, gx + cu * u + nu * 4.75 * side,
                                 gy + su * u + nv * 4.75 * side,
                                 gz + 7.9, gz + 8.4, 0.6, 0.7, yaw, stone_dark)


def build(m, lod):
    # Linear RGB tuned for midday Godot PBR sun (avoids bright chalky stone)
    stone      = material("PodolianLimestone", (0.27, 0.24, 0.18), roughness=0.92)
    stone_dark = material("CanyonFootStone",   (0.18, 0.16, 0.13), roughness=0.95)
    stucco     = material("BarracksStucco",    (0.40, 0.38, 0.345), roughness=0.88)
    brick      = material("MachicolationBrick",(0.29, 0.10, 0.06), roughness=0.88)
    roof_slate = material("ShingleSpireRoof",  (0.11, 0.105, 0.10), roughness=0.84)
    roof_brown = material("BastionTileRoof",   (0.19, 0.10, 0.065), roughness=0.86)
    road_mat   = material("BridgeCobble",      (0.19, 0.18, 0.16), roughness=0.94)
    dark       = material("EmbrasureDark",     (0.035, 0.03, 0.03), roughness=0.95)
    iron       = material("FinialIron",        (0.09, 0.09, 0.10), metallic=0.45, roughness=0.55)

    # 1. Eight circular towers (incl. Water Tower on north cliff)
    for _name, tx, ty, dz, r, wh, style, rh in ROUND_TOWERS:
        add_round_tower(m, tx, ty, dz, r, wh, style, rh, lod,
                        stone, stone_dark, stucco, brick, roof_slate, dark, iron)

    # 2. Three polygonal towers: Denna, Nova Zakhidna, Nova Skhidna
    # Denna Tower (open crenellated masonry, dz = +0.07, h = 15.5 m)
    add_extruded_poly(m, POLY_DENNA, 0.07 - FOOTING, 0.07 + 2.5, stone_dark, cap_top=False)
    add_extruded_poly(m, POLY_DENNA, 0.07 + 2.5, 0.07 + 15.5, stone, cap_top=True, taper=0.97)
    add_poly_band(m, POLY_DENNA, 0.07 + 7.0, 0.07 + 7.3, stone_dark)
    add_poly_band(m, POLY_DENNA, 0.07 + 12.0, 0.07 + 12.3, stone_dark)
    add_poly_merlons(m, POLY_DENNA, 0.07 + 15.5, stone, lod)
    # Nova Zakhidna bastion-tower (open massive D-shaped bastion, dz = +1.11, h = 14.0 m)
    add_extruded_poly(m, POLY_NOVA_ZAKHIDNA, 1.11 - FOOTING, 1.11 + 2.8, stone_dark, cap_top=False)
    add_extruded_poly(m, POLY_NOVA_ZAKHIDNA, 1.11 + 2.8, 1.11 + 14.0, stone, cap_top=True, taper=0.96)
    add_poly_band(m, POLY_NOVA_ZAKHIDNA, 1.11 + 6.5, 1.11 + 6.8, stone_dark)
    add_poly_band(m, POLY_NOVA_ZAKHIDNA, 1.11 + 10.8, 1.11 + 11.1, stone_dark)
    add_poly_merlons(m, POLY_NOVA_ZAKHIDNA, 1.11 + 14.0, stone, lod)
    # Nova Skhidna (Black) Tower (5-sided bastion with hipped brown-shingle roof, dz = -5.59)
    add_extruded_poly(m, POLY_NOVA_SKHIDNA, -5.59 - FOOTING, -5.59 + 2.5, stone_dark, cap_top=False)
    add_extruded_poly(m, POLY_NOVA_SKHIDNA, -5.59 + 2.5, -5.59 + 14.5, stone, cap_top=False, taper=0.97)
    add_poly_band(m, POLY_NOVA_SKHIDNA, -5.59 + 7.5, -5.59 + 7.8, stone_dark)
    add_poly_band(m, POLY_NOVA_SKHIDNA, -5.59 + 12.0, -5.59 + 12.3, stone_dark)
    add_poly_roof(m, POLY_NOVA_SKHIDNA, -5.59 + 14.4, -5.59 + 19.6, roof_brown, overhang=0.6)

    # 3. Inner curtain walls (roofed wall-walk)
    for idx, chain in enumerate(INNER_CURTAINS):
        is_east = (idx == 9)
        add_wall_chain(m, chain, wall_h=11.5, wall_w=3.2, roofed=True, lod=lod,
                       stone=stone, stone_dark=stone_dark, roof_slate=roof_slate,
                       dark=dark, gate_mid=is_east)

    # 4. Outer terraced casemate bastion, north scarp, Water Tower wall & east barbican
    for wh, ww, chain in OUTER_WALLS:
        add_wall_chain(m, chain, wall_h=wh, wall_w=ww, roofed=False, lod=lod,
                       stone=stone, stone_dark=stone_dark, roof_slate=roof_slate,
                       dark=dark, gate_mid=False)

    # 5. Courtyard barracks, White Gatehouse Pavilion & SE corner bastion-house
    for cx, cy, l, w, yaw, dz, wh, rh, kind in COURTYARD_BUILDINGS:
        wmat = stucco if kind == "stucco" else stone
        rmat = roof_brown if kind == "stucco" else roof_slate
        add_pitched_box(m, cx, cy, l, w, yaw, dz - 8.0, dz + wh, rh,
                        wmat, rmat, dark, lod)

    # 6. Zamkovyi ("Turkish") Bridge spanning Smotrych gorge
    add_zamkovyi_bridge(m, lod, stone, stone_dark, road_mat, dark)


if __name__ == "__main__":
    export("kamianets-podilskyi-castle", SIZE, build)
