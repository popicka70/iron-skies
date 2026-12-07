"""Edinburgh Castle, Scotland (spec 0010 R19, scotland-north-england-1944).

Historic Scottish royal fortress crowning Castle Rock above central Edinburgh.
Models the mid-1944 ensemble in weathered dark Scottish whinstone/sandstone and
dark grey-blue slate: the Crown Square citadel (curved 1573-88 Half-Moon Battery,
1615 Royal Palace with stair/clock turret, 1511 Great Hall, 1708 Queen Anne
Building, 1927 Scottish National War Memorial, and 12th-c. St Margaret's Chapel),
the monumental six-storey 1796-99 New Barracks on the western crest, Portcullis
Gate & Argyle Tower, Forewall and Argyle Batteries, 1888 Gatehouse facing the
Esplanade, Governor's House, Hospital, National War Museum (Ordnance Store),
Military Prison, and terrain-conforming outer curtain walls and bartizans.
Intact in mid-1944 (served as military barracks and headquarters).

OSM anchor: way/4301292 ("Edinburgh Castle", historic=castle, wikidata=Q212065)
in the pinned Scotland extract (scotland-261201.osm.pbf), 27,428.9 m2 enceinte,
oriented envelope 277.469 x 151.195 m with +X bearing 103.8333 deg (ESE toward
the Esplanade and Royal Mile, -X WNW toward Western Defences).

Height source: flat europe-1944 samples the 50 m uk-highlands-1944 patch
(62.70..111.33 m MSL across the ring, env centre 88.99 m, 48.6 m relief);
europe-30m-tiles-1944 spans 57.32..114.58 m (env centre 83.78 m). Because the
50 m DEM peaks at the NE ridge (+21.9 m) while smoothing the southern crag lower
(-15..-18 m), outer curtain walls and lower-ward buildings follow their exact
per-feature uk-highlands-1944 local offsets dz while the Crown Square summit
citadel stands on battered basalt/masonry retaining vaults (+14.0 m to -24.0 m)
so nothing floats or buries on Castle Rock.
"""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from landmark_mesh import export, material
from masonry import section

SIZE = (277.469, 151.195)

# Simplified 34-point way/4301292 outer curtain perimeter with exact uk-highlands-1944
# local terrain offsets dz relative to env centre (88.99 m MSL).
CURTAIN_PTS = [
    (-46.66,  65.63,  +2.02),
    (-47.91,  61.97,  +1.34),
    (-84.71,  74.10,  -7.12),
    (-88.43,  69.91,  -8.60),
    (-113.57, 75.49, -13.72),
    (-126.16, 56.83, -19.57),
    (-130.73, 57.90, -20.47),
    (-128.42, 49.33, -21.30),
    (-138.72,  7.43, -26.29),
    (-109.20, -18.70, -22.26),
    (-112.69, -23.86, -23.03),
    (-41.52, -71.23, -17.38),
    (-18.35, -75.60, -18.57),
    ( 12.65, -56.07, -14.68),
    ( 35.56, -65.04, -17.57),
    ( 91.89, -46.08, -15.42),
    ( 94.19, -36.86, -13.36),
    ( 88.36, -20.09,  -8.57),
    (138.73,   4.27,  -6.39),
    (118.42,  12.93,  -1.26),
    (109.26,  37.07,  +7.18),
    (117.37,  54.94,  +9.97),
    (114.33,  58.10, +11.18),
    ( 86.36,  43.75, +12.35),
    ( 84.51,  46.92, +13.37),
    ( 57.97,  46.15, +15.96),
    ( 47.86,  55.12, +19.00),
    ( 43.28,  47.88, +17.58),
    ( 24.76,  59.34, +21.93),
    (  8.70,  63.79, +18.52),
    (  3.75,  75.60, +16.02),
    ( -7.23,  69.76, +13.22),
    (-17.16,  74.34, +10.39),
    (-32.73,  59.69,  +5.79),
]


def make_materials():
    # Weathered dark Scottish whinstone/ashlar & blue-grey slate (calibrated in-game for noon sun).
    return {
        "stone": material("ScottishAshlarStone", (0.145, 0.132, 0.115), 0.93),
        "stone_dark": material("WeatheredWhinstone", (0.095, 0.088, 0.078), 0.95),
        "stone_warm": material("PalaceSandstone", (0.19, 0.16, 0.125), 0.91),
        "trim": material("DressedStoneTrim", (0.195, 0.18, 0.158), 0.89),
        "basalt": material("CastleRockBasalt", (0.072, 0.070, 0.062), 0.97),
        "slate": material("ScottishSlateRoof", (0.078, 0.086, 0.104), 0.80),
        "cobble": material("CastleCobbleCourt", (0.115, 0.11, 0.102), 0.96),
        "win": material("DarkCastleWindow", (0.036, 0.040, 0.048), 0.45),
    }


def add_rot_block(m, cx, cy, z, length, width, height, rot_deg, mat, *, top=None):
    """Rotated rectangular prism centred at (cx, cy), length along local +u, width along +v."""
    rad = math.radians(rot_deg)
    ca, sa = math.cos(rad), math.sin(rad)
    tl, tw = top if top is not None else (length, width)

    def ring(zz, l, w):
        hl, hw = l * 0.5, w * 0.5
        return [
            (cx + (-hl * ca - (-hw) * sa), cy + (-hl * sa + (-hw) * ca), zz),
            (cx + ( hl * ca - (-hw) * sa), cy + ( hl * sa + (-hw) * ca), zz),
            (cx + ( hl * ca - ( hw) * sa), cy + ( hl * sa + ( hw) * ca), zz),
            (cx + (-hl * ca - ( hw) * sa), cy + (-hl * sa + ( hw) * ca), zz),
        ]

    m.prism(ring(z, length, width), ring(z + height, tl, tw), mat)


def add_pitched_building(m, cx, cy, z_foot, z_floor, length, width, eave_h, roof_h,
                         rot_deg, mats, lod, *, wall_mat=None, hipped=False,
                         windows=True, chimneys=2, parapet=False, dormers=0):
    """Distinct Scottish stone wing with pitched slate roof, chimneys & windows."""
    wmat = wall_mat or mats["stone"]
    dark_st = mats["stone_dark"]
    trim = mats["trim"]
    slate = mats["slate"]
    win = mats["win"]

    # Deep stone footing / battered volcanic basalt foundation plunging into Castle Rock
    drop = max(0.0, z_floor - z_foot)
    batter = min(4.2, drop * 0.22)
    z_split = z_floor - min(4.5, drop * 0.45)
    if z_split > z_foot + 0.5:
        add_rot_block(m, cx, cy, z_foot, length + 0.8 + batter, width + 0.8 + batter,
                      z_split - z_foot, rot_deg, mats["basalt"],
                      top=(length + 0.6 + batter * 0.35, width + 0.6 + batter * 0.35))
        add_rot_block(m, cx, cy, z_split, length + 0.6 + batter * 0.35, width + 0.6 + batter * 0.35,
                      z_floor - z_split + 0.3, rot_deg, dark_st, top=(length + 0.2, width + 0.2))
    else:
        add_rot_block(m, cx, cy, z_foot, length + 0.8, width + 0.8,
                      z_floor - z_foot + 0.3, rot_deg, dark_st, top=(length + 0.2, width + 0.2))
    # Main wall body
    add_rot_block(m, cx, cy, z_floor, length, width, eave_h, rot_deg, wmat)
    # Eave cornice stringcourse
    if lod < 2:
        add_rot_block(m, cx, cy, z_floor + eave_h - 0.35, length + 0.4, width + 0.4, 0.4, rot_deg, trim)

    # Pitched or hipped dark Scottish slate roof (ridge along length)
    z_eave = z_floor + eave_h
    ridge_l = length * 0.72 if hipped else length * 0.98
    add_rot_block(m, cx, cy, z_eave, length + 0.5, width + 0.5, roof_h, rot_deg,
                  slate, top=(ridge_l, 0.35))

    # Gable end stone triangles (Scottish crow-stepped silhouette feel) when gabled
    if not hipped:
        rad = math.radians(rot_deg)
        ca, sa = math.cos(rad), math.sin(rad)
        for end in (-1, 1):
            gx = cx + end * (length * 0.5 - 0.35) * ca
            gy = cy + end * (length * 0.5 - 0.35) * sa
            add_rot_block(m, gx, gy, z_eave, 0.85, width, roof_h + 0.45, rot_deg,
                          wmat, top=(0.85, 0.9))

    # Optional crenellated parapet wall
    if parapet and lod < 2:
        rad = math.radians(rot_deg)
        ca, sa = math.cos(rad), math.sin(rad)
        for sy in (-1, 1):
            px = cx - sy * (width * 0.48) * sa
            py = cy + sy * (width * 0.48) * ca
            add_rot_block(m, px, py, z_eave, length + 0.2, 0.65, 1.25, rot_deg, trim)

    # Tall Scottish stone chimney stacks along ridge or gable ends
    if lod < 2 and chimneys > 0:
        rad = math.radians(rot_deg)
        ca, sa = math.cos(rad), math.sin(rad)
        for k in range(chimneys):
            frac = 0.0 if chimneys == 1 else (k / (chimneys - 1) - 0.5) * 0.84
            chx = cx + frac * length * ca
            chy = cy + frac * length * sa
            add_rot_block(m, chx, chy, z_eave + roof_h * 0.65, 1.35, 1.9,
                          roof_h * 0.55 + 2.4, rot_deg, trim)

    # Windows on both long facades (LOD0/LOD1)
    if windows and lod < 2:
        rad = math.radians(rot_deg)
        ca, sa = math.cos(rad), math.sin(rad)
        n_cols = max(2, min(11, int(round(length / 4.2))))
        n_rows = max(1, min(5, int(round(eave_h / 3.6))))
        if lod == 1:
            n_cols = max(2, n_cols // 2)
        for sy in (-1, 1):
            off_v = sy * (width * 0.50 + 0.06)
            for r in range(n_rows):
                wz = z_floor + 1.4 + r * ((eave_h - 2.6) / max(1, n_rows))
                for c in range(n_cols):
                    u_w = ((c + 0.5) / n_cols - 0.5) * (length * 0.86)
                    wx = cx + u_w * ca - off_v * sa
                    wy = cy + u_w * sa + off_v * ca
                    add_rot_block(m, wx, wy, wz, 1.15, 0.22, 1.85, rot_deg, win)

    # Roof dormers (LOD0)
    if dormers > 0 and lod == 0:
        rad = math.radians(rot_deg)
        ca, sa = math.cos(rad), math.sin(rad)
        for sy in (-1, 1):
            off_v = sy * (width * 0.34)
            for k in range(dormers):
                u_d = ((k + 0.5) / dormers - 0.5) * (length * 0.76)
                dx = cx + u_d * ca - off_v * sa
                dy = cy + u_d * sa + off_v * ca
                add_rot_block(m, dx, dy, z_eave + 0.4, 1.9, 1.8, 2.2, rot_deg, trim, top=(1.4, 0.4))


def build_half_moon_battery(m, mats, lod):
    """Iconic 1573-88 curved eastern artillery bastion wrapping David's Tower."""
    stone = mats["stone"]
    dark_st = mats["stone_dark"]
    trim = mats["trim"]
    cobble = mats["cobble"]
    basalt = mats["basalt"]

    # Centred around (+83.0, -5.0), bulging eastward (+X, +Y) toward (+102, +1)
    # Follows OSM way/714452595 (c=(+92.5, -0.3), L=41.3, W=18.0)
    cx, cy = 82.0, -4.5
    z_top = 14.5
    z_base = -22.0
    n_arc = (16, 10, 6)[lod]
    # Sweeping curved arc from south (-72 deg) around east (0 deg) to north (+78 deg)
    ang0, ang1 = math.radians(-78.0), math.radians(82.0)
    r_out_base = 22.8
    r_out_top = 20.6
    r_in = 16.5

    # Build thick curved masonry bastion shell with visible horizontal stone stringcourses
    for i in range(n_arc):
        a0 = ang0 + (ang1 - ang0) * i / n_arc
        a1 = ang0 + (ang1 - ang0) * (i + 1) / n_arc
        ca0, sa0 = math.cos(a0), math.sin(a0)
        ca1, sa1 = math.cos(a1), math.sin(a1)
        # Lower dark basalt & battered foundation skirt (-22 .. +1.5 m)
        lo = [
            (cx + r_in * ca0, cy + r_in * sa0, z_base),
            (cx + r_out_base * ca0, cy + r_out_base * sa0, z_base),
            (cx + r_out_base * ca1, cy + r_out_base * sa1, z_base),
            (cx + r_in * ca1, cy + r_in * sa1, z_base),
        ]
        mid = [
            (cx + r_in * ca0, cy + r_in * sa0, 1.5),
            (cx + (r_out_base - 1.1) * ca0, cy + (r_out_base - 1.1) * sa0, 1.5),
            (cx + (r_out_base - 1.1) * ca1, cy + (r_out_base - 1.1) * sa1, 1.5),
            (cx + r_in * ca1, cy + r_in * sa1, 1.5),
        ]
        m.prism(lo, mid, basalt)
        # Upper coursed masonry curved battery wall (+1.5 .. +14.5 m)
        hi = [
            (cx + r_in * ca0, cy + r_in * sa0, z_top),
            (cx + r_out_top * ca0, cy + r_out_top * sa0, z_top),
            (cx + r_out_top * ca1, cy + r_out_top * sa1, z_top),
            (cx + r_in * ca1, cy + r_in * sa1, z_top),
        ]
        m.prism(mid, hi, stone)
        # Parapet merlons with gun embrasures on top of Half-Moon Battery
        if lod < 2 and i % 2 == 0:
            am = 0.5 * (a0 + a1)
            r_p = r_out_top - 0.9
            p_lo = [
                (cx + (r_p - 1.2) * ca0, cy + (r_p - 1.2) * sa0, z_top),
                (cx + r_out_top * ca0, cy + r_out_top * sa0, z_top),
                (cx + r_out_top * ca1, cy + r_out_top * sa1, z_top),
                (cx + (r_p - 1.2) * ca1, cy + (r_p - 1.2) * sa1, z_top),
            ]
            p_hi = [(p[0], p[1], z_top + 1.55) for p in p_lo]
            m.prism(p_lo, p_hi, trim)

    # Interior Half-Moon Battery gun platform deck at z = +13.6 m
    deck_pts = [(cx, cy)] + [
        (cx + (r_out_top - 0.8) * math.cos(ang0 + (ang1 - ang0) * i / n_arc),
         cy + (r_out_top - 0.8) * math.sin(ang0 + (ang1 - ang0) * i / n_arc))
        for i in range(n_arc + 1)
    ]
    lo_d = [(x, y, z_base) for x, y in deck_pts]
    hi_d = [(x, y, z_top - 0.8) for x, y in deck_pts]
    m.prism(lo_d, hi_d, cobble)

    # Projecting stone stringcourses on the curved face (very prominent in photos!)
    if lod < 2:
        for z_band, r_b in ((6.2, r_out_top + 0.7), (10.4, r_out_top + 0.5), (14.1, r_out_top + 0.35)):
            for i in range(n_arc):
                a0 = ang0 + (ang1 - ang0) * i / n_arc
                a1 = ang0 + (ang1 - ang0) * (i + 1) / n_arc
                m.beam((cx + r_b * math.cos(a0), cy + r_b * math.sin(a0), z_band),
                       (cx + r_b * math.cos(a1), cy + r_b * math.sin(a1), z_band),
                       0.65, trim, sides=4)


def build_curtain_walls(m, mats, lod):
    """Terrain-conforming outer curtain wall circuit around all 34 OSM perimeter vertices."""
    stone = mats["stone"]
    dark_st = mats["stone_dark"]
    trim = mats["trim"]
    basalt = mats["basalt"]

    n = len(CURTAIN_PTS)
    thick = 2.4
    for i in range(n):
        x0, y0, dz0 = CURTAIN_PTS[i]
        x1, y1, dz1 = CURTAIN_PTS[(i + 1) % n]
        dx, dy = x1 - x0, y1 - y0
        L = max(1e-4, math.hypot(dx, dy))
        nx, ny = dy / L * (thick * 0.5), -dx / L * (thick * 0.5)

        # Keep curtain walls 7..10 m above local terrain, plunging -18 m into Castle Rock
        z_bot0, z_bot1 = dz0 - 18.0, dz1 - 18.0
        # Raise south cliff curtain around Crown Square to join the rock vault smoothly
        wall_h0 = 10.5 if (x0 > 10 and y0 < -25) else 8.0
        wall_h1 = 10.5 if (x1 > 10 and y1 < -25) else 8.0
        z_top0, z_top1 = dz0 + wall_h0, dz1 + wall_h1

        lo = [(x0 - nx, y0 - ny, z_bot0), (x1 - nx, y1 - ny, z_bot1),
              (x1 + nx, y1 + ny, z_bot1), (x0 + nx, y0 + ny, z_bot0)]
        mid = [(x0 - nx, y0 - ny, dz0 - 0.5), (x1 - nx, y1 - ny, dz1 - 0.5),
               (x1 + nx, y1 + ny, dz1 - 0.5), (x0 + nx, y0 + ny, dz0 - 0.5)]
        hi = [(x0 - nx, y0 - ny, z_top0), (x1 - nx, y1 - ny, z_top1),
              (x1 + nx, y1 + ny, z_top1), (x0 + nx, y0 + ny, z_top0)]
        m.prism(lo, mid, basalt)
        m.prism(mid, hi, dark_st if i % 3 == 0 else stone)

        # Crenellated wall parapet & corner bartizan sentry turrets
        if lod < 2:
            m.beam((x0, y0, z_top0 + 0.2), (x1, y1, z_top1 + 0.2), 1.3, trim, sides=4)
            if i in (0, 4, 8, 12, 15, 18, 21, 26, 30):
                section(m, x0, y0, [(z_top0 - 2.5, 1.5), (z_top0 + 2.2, 1.95),
                                    (z_top0 + 2.6, 2.15), (z_top0 + 5.2, 0.15)],
                        trim, (8, 6)[lod])


def build(m, lod):
    mats = make_materials()
    stone = mats["stone"]
    warm = mats["stone_warm"]
    dark_st = mats["stone_dark"]
    trim = mats["trim"]
    slate = mats["slate"]
    cobble = mats["cobble"]
    basalt = mats["basalt"]

    # =========================================================================
    # 1. CROWN SQUARE SUMMIT CITADEL (z_crown = +14.0 m over basalt vaults)
    # =========================================================================
    z_crown = 14.0
    # Solid Crown Square summit vault platform & paved courtyard
    add_rot_block(m, 55.2, -27.3, -24.0, 58.0, 50.0, 24.0 + z_crown, -160.0, basalt,
                  top=(52.0, 46.0))
    add_rot_block(m, 55.2, -27.3, z_crown - 0.3, 46.0, 42.0, 0.4, -160.0, cobble)

    # Half-Moon Battery (curved eastern artillery bastion)
    build_half_moon_battery(m, mats, lod)

    # Royal Palace (1615, east range of Crown Square, overlooking Half-Moon Battery)
    add_pitched_building(
        m, 80.9, -30.6, -24.0, z_crown, 39.5, 18.0, 14.8, 5.2, 109.1,
        mats, lod, wall_mat=warm, hipped=False, chimneys=3, dormers=3,
    )
    # Iconic Royal Palace octagonal stair/clock turret rising above the Palace roof!
    section(m, 81.5, -23.0, [(z_crown + 12.0, 2.4), (z_crown + 22.8, 2.25),
                             (z_crown + 23.4, 2.55), (z_crown + 24.2, 2.4)],
            trim, (10, 8, 6)[lod])
    section(m, 81.5, -23.0, [(z_crown + 24.2, 2.2), (z_crown + 26.8, 0.25)],
            slate, (10, 8, 6)[lod])

    # The Great Hall (1511, south edge of Crown Square towering over the Grassmarket cliff!)
    add_pitched_building(
        m, 59.9, -48.6, -24.0, z_crown, 28.5, 13.0, 12.8, 5.8, 17.3,
        mats, lod, wall_mat=warm, hipped=False, chimneys=2, parapet=True,
    )

    # Queen Anne Building (1708, west side of Crown Square)
    add_pitched_building(
        m, 34.9, -42.8, -24.0, z_crown, 37.5, 15.5, 12.2, 4.6, 110.3,
        mats, lod, wall_mat=stone, hipped=True, chimneys=2, dormers=3,
    )

    # Scottish National War Memorial (1927, north side of Crown Square; intact 1944)
    add_pitched_building(
        m, 47.4, -7.0, -18.0, z_crown, 36.0, 16.5, 11.8, 5.4, -158.4,
        mats, lod, wall_mat=warm, hipped=False, chimneys=0, parapet=True,
    )
    # Projecting north shrine apse & slender bronze/slate flèche on War Memorial
    add_rot_block(m, 45.0, 2.5, z_crown, 10.5, 9.5, 13.5, -158.4, warm)
    section(m, 45.0, 2.5, [(z_crown + 13.5, 2.2), (z_crown + 21.5, 0.15)], slate, (8, 6, 4)[lod])

    # St Margaret's Chapel (tiny 12th-century Norman stone chapel beside Half-Moon Battery)
    add_pitched_building(
        m, 68.5, 4.5, 0.0, z_crown, 10.5, 5.5, 4.8, 2.6, 17.0,
        mats, lod, wall_mat=dark_st, hipped=False, windows=False, chimneys=0,
    )

    # =========================================================================
    # 2. NEW BARRACKS (1796-99, monumental 6-storey barracks on the western crest)
    # =========================================================================
    # Sits on high battered basement above south-west cliff (z_floor = +4.0 m -> eave +24.5 m)
    add_pitched_building(
        m, -38.1, -41.3, -24.0, 4.0, 63.5, 22.0, 20.5, 5.2, 142.6,
        mats, lod, wall_mat=stone, hipped=True, chimneys=5, dormers=0,
    )
    # Central projecting pedimented pavilion on New Barracks front & back (with matching Georgian windows)
    add_rot_block(m, -38.1, -41.3, 4.0, 14.5, 23.6, 21.8, 142.6, warm)
    add_rot_block(m, -38.1, -41.3, 25.8, 14.5, 23.6, 3.6, 142.6, trim, top=(1.0, 23.6))
    if lod < 2:
        rad_nb = math.radians(142.6)
        ca_nb, sa_nb = math.cos(rad_nb), math.sin(rad_nb)
        for sy in (-1, 1):
            ov = sy * (23.6 * 0.5 + 0.08)
            for r in range(5):
                wz = 5.6 + r * 3.8
                for u_w in (-4.0, 0.0, 4.0):
                    wx = -38.1 + u_w * ca_nb - ov * sa_nb
                    wy = -41.3 + u_w * sa_nb + ov * ca_nb
                    add_rot_block(m, wx, wy, wz, 1.15, 0.22, 1.85, 142.6, mats["win"])

    # =========================================================================
    # 3. GATEHOUSE, PORTCULLIS GATE, BATTERIES & NORTH RIDGE (exact local dz!)
    # =========================================================================
    # 1888 Gatehouse facing the Esplanade (dz = +5.0 m)
    add_pitched_building(
        m, 109.0, 23.5, -15.0, 5.0, 34.0, 9.8, 9.5, 2.5, 111.7,
        mats, lod, wall_mat=dark_st, hipped=True, chimneys=0, parapet=True,
    )
    # Twin Gatehouse bartizan turrets & central arched portal surround
    add_rot_block(m, 109.0, 23.5, 5.0, 8.5, 11.4, 12.8, 111.7, trim)

    # Portcullis Gate & Argyle Tower (high NE crest, dz = +17.4 m!)
    add_pitched_building(
        m, 35.4, 44.6, -5.0, 17.4, 15.5, 9.2, 13.5, 4.8, 59.9,
        mats, lod, wall_mat=warm, hipped=False, chimneys=1, parapet=True,
    )
    # North Range / Tea Room along the high NE ridge (dz = +14.7 m)
    add_pitched_building(
        m, 64.6, 43.4, -5.0, 14.7, 46.0, 13.5, 7.2, 3.4, -12.6,
        mats, lod, wall_mat=stone, hipped=True, chimneys=2,
    )
    # Forewall & Argyle Battery embrasured stone gun-terrace walls (flush with local ridge)
    add_rot_block(m, 53.4, 26.7, -8.0, 35.0, 3.8, 21.2, -28.9, dark_st)
    add_rot_block(m, 53.4, 26.7, 13.2, 35.4, 4.2, 1.0, -28.9, trim)
    add_rot_block(m, -9.6, 55.4, -6.0, 28.0, 3.8, 20.4, -162.8, dark_st)
    add_rot_block(m, -9.6, 55.4, 14.4, 28.4, 4.2, 1.0, -162.8, trim)

    # =========================================================================
    # 4. LOWER WESTERN & MIDDLE WARDS (seated at exact local h50 dz!)
    # =========================================================================
    lower_wings = [
        # (cx, cy, dz, L, W, eave_h, roof_h, rot_deg, hipped, chimneys)
        (-42.2,  -0.6,  -7.4, 36.5, 11.5, 10.5, 3.8, -50.2, False, 2),  # Governor's House
        (-82.5,   2.5, -15.4, 34.0, 18.0,  9.5, 3.6, -158.6, True, 2),  # National War Museum
        (-86.7,  32.5, -13.5, 36.0, 18.0, 10.2, 3.8,  21.1, True, 2),   # Hospital
        (-51.6,  42.1,  -2.0, 27.0, 13.5,  7.8, 3.2,  60.2, False, 1),  # Cartsheds
        ( 13.3, -30.0,  -7.8, 21.5, 16.5, 10.0, 3.6, -69.7, True, 1),   # Royal Scots Museum
        (  5.1, -49.1, -12.8, 17.5, 13.0,  9.5, 3.2,  27.0, True, 1),   # Military Prison
        (-63.1, -49.8, -15.8, 42.0,  8.5,  7.5, 2.8, -37.3, False, 1),  # SW Barracks Annex
        ( -0.9,  -2.6,  -0.9, 14.5, 13.0,  8.5, 3.2, 176.5, True, 1),   # Inner West Bldg 1
        ( -2.0,  14.2,  +3.6, 20.5, 10.5,  8.5, 3.2, -91.9, True, 1),   # Inner West Bldg 2
    ]
    for cx, cy, dz, L, W, eh, rh, rot, hip, ch in lower_wings:
        add_pitched_building(
            m, cx, cy, dz - 16.0, dz, L, W, eh, rh, rot,
            mats, lod, wall_mat=stone, hipped=hip, chimneys=ch,
        )

    # =========================================================================
    # 5. TERRAIN-CONFORMING OUTER CURTAIN WALLS & BARTIZANS
    # =========================================================================
    build_curtain_walls(m, mats, lod)


if __name__ == "__main__":
    export("edinburgh-castle", SIZE, build, grade=(0.0, 0.0))
