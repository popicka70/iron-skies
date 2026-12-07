"""Durham Cathedral, County Durham (spec 0010 R19, scotland-north-england-1944).

1093-1133 Norman Romanesque cathedral crowning the wooded peninsula above the
River Wear in warm honey-grey Durham sandstone and weathered lead. Models the
full mid-1944 standing cathedral and monastic cloister complex: the monumental
66 m square central crossing tower with stepped upper belfry stage and corner
pinnacles, twin 44 m battlemented western towers with corner turrets, the
cliff-perched Galilee Chapel (1175) on the west bluff, eight-bay Norman nave,
north and south transepts, choir, eastern Chapel of the Nine Altars (1242-80)
with its rose window, plus the four-sided monastic Cloister Garth, Monks'
Dormitory, Refectory, octagonal Prior's Kitchen, and apsidal Chapter House.
Intact in mid-1944 (escaped wartime bombing).

OSM anchor: relation/3584722 ("Durham Cathedral", building=cathedral,
wikidata=Q746207) in the pinned England extract (england-261201.osm.pbf),
9,891.4 m2 outer footprint with cloister garth inner ring, oriented envelope
152.484 x 112.671 m with +X bearing 88.5696 deg. Inside this envelope the
cathedral longitudinal axis tilts -8.14 deg clockwise (Galilee Chapel at -U,
Chapel of the Nine Altars at +U).

Height source: flat europe-1944 samples the 50 m wales-lake-district-1944 patch
(64.68..75.81 m MSL across the peninsula, env centre 67.24 m, crossing ~71 m);
europe-30m-tiles-1944 spans 63.37..77.73 m. Grade is anchored at the central
crossing tower; -14.0 m sandstone cliff footings prevent floating over the
River Wear bluff on both terrain sources.
"""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from landmark_mesh import export, material
from masonry import section

SIZE = (152.484, 112.671)
BASE = -14.0
AXIS_TILT = math.radians(-8.14)
CT = math.cos(AXIS_TILT)
ST = math.sin(AXIS_TILT)
VC = 28.5  # Cathedral nave/choir/crossing centreline in aligned (u, v)


def uv_to_xy(u, v):
    return (u * CT - v * ST, u * ST + v * CT)


def make_materials():
    # Weathered honey-grey-buff Durham Coal Measures sandstone (darkened for midday sun).
    return {
        "stone": material("DurhamSandstone", (0.215, 0.178, 0.128), 0.92),
        "stone_dark": material("WeatheredDurhamStone", (0.145, 0.120, 0.088), 0.95),
        "trim": material("DressedDurhamAshlar", (0.26, 0.218, 0.158), 0.89),
        "lead": material("CathedralLeadRoof", (0.13, 0.142, 0.155), 0.72, 0.24),
        "slate": material("CloisterSlateRoof", (0.10, 0.108, 0.12), 0.80),
        "glass": material("DarkNormanWindow", (0.04, 0.045, 0.055), 0.42),
    }


def add_uv_block(m, u, v, z, du, dv, h, mat, *, top=None):
    tu, tv = top if top is not None else (du, dv)

    def ring(zz, w, l):
        pts = [
            (u - w * 0.5, v - l * 0.5),
            (u + w * 0.5, v - l * 0.5),
            (u + w * 0.5, v + l * 0.5),
            (u - w * 0.5, v + l * 0.5),
        ]
        return [(*uv_to_xy(pu, pv), zz) for pu, pv in pts]

    m.prism(ring(z, du, dv), ring(z + h, tu, tv), mat)


def add_uv_section(m, u, v, levels, mat, sides=8, phase=0.0):
    cx, cy = uv_to_xy(u, v)
    section(m, cx, cy, levels, mat, sides, phase + AXIS_TILT)


def add_pinnacle(m, u, v, z, w, h, mat, lod):
    add_uv_block(m, u, v, z, w, w, h * 0.45, mat, top=(w * 0.78, w * 0.78))
    add_uv_section(
        m, u, v,
        [(z + h * 0.45, w * 0.50), (z + h * 0.85, w * 0.16), (z + h, 0.05)],
        mat, (8, 6, 4)[lod], math.pi / 4.0,
    )


def build_central_tower(m, mats, lod):
    """Iconic 66 m two-stage Perpendicular-over-Norman square central crossing tower."""
    stone = mats["stone"]
    dark_st = mats["stone_dark"]
    trim = mats["trim"]
    glass = mats["glass"]

    # OSM way/267031742: U in [-0.2, +13.3], V in [+22.0, +35.5] -> 13.5 x 13.5 m
    tu, tv = 6.55, 28.75
    w_lo = 13.6
    w_hi = 11.4

    # Lower lantern stage (z = 26.0 .. 48.0 m)
    add_uv_block(m, tu, tv, 24.0, w_lo, w_lo, 24.0, stone)
    # Prominent mid-tower gallery balustrade & setback cornice at z = 47.5 .. 49.5 m!
    add_uv_block(m, tu, tv, 47.4, w_lo + 1.0, w_lo + 1.0, 1.4, trim)
    # Recessed upper belfry stage (z = 48.8 .. 63.5 m, classic Durham stepped silhouette!)
    add_uv_block(m, tu, tv, 48.8, w_hi, w_hi, 14.7, stone)
    add_uv_block(m, tu, tv, 63.2, w_hi + 0.8, w_hi + 0.8, 1.1, trim)
    # Crenellated battlement parapet (z = 64.2 .. 65.8 m)
    for sx in (-1, 1):
        add_uv_block(m, tu + sx * (w_hi * 0.46), tv, 64.2, 0.9, w_hi, 1.5, stone)
        add_uv_block(m, tu, tv + sx * (w_hi * 0.46), 64.2, w_hi, 0.9, 1.5, stone)

    # Corner octagonal clasping buttresses & 4 corner pinnacles reaching 66.2 m
    for su in (-1, 1):
        for sv in (-1, 1):
            add_uv_block(m, tu + su * 6.5, tv + sv * 6.5, 24.0, 2.3, 2.3, 25.0, dark_st)
            add_pinnacle(m, tu + su * 6.5, tv + sv * 6.5, 49.0, 1.4, 3.8, trim, lod)
            add_uv_block(m, tu + su * 5.6, tv + sv * 5.6, 48.8, 1.9, 1.9, 15.6, dark_st)
            add_pinnacle(m, tu + su * 5.6, tv + sv * 5.6, 64.4, 1.25, 2.4, trim, lod)

    # Twin tall Gothic lantern & belfry windows on all 4 faces
    if lod < 2:
        for du, dv in ((-1, 0), (1, 0), (0, -1), (0, 1)):
            is_u = du != 0
            for off in (-2.5, 2.5):
                # Lower tall lantern lancets (z = 32..45 m)
                add_uv_block(m, tu + du * 6.85 + (0 if is_u else off),
                             tv + dv * 6.85 + (off if is_u else 0),
                             32.0, 0.45 if is_u else 2.2, 2.2 if is_u else 0.45, 12.8, glass)
                # Upper belfry windows (z = 51..61.5 m)
                off2 = off * 0.85
                add_uv_block(m, tu + du * 5.75 + (0 if is_u else off2),
                             tv + dv * 5.75 + (off2 if is_u else 0),
                             51.0, 0.45 if is_u else 2.0, 2.0 if is_u else 0.45, 10.2, glass)


def build_west_towers(m, mats, lod):
    """Twin 44 m Norman western towers with open-work battlements & 4 corner turrets each."""
    stone = mats["stone"]
    dark_st = mats["stone_dark"]
    trim = mats["trim"]
    glass = mats["glass"]

    # OSM ways 266767973/975: U in [-63.4, -49.6], V in [11.3, 24.5] (S) & [31.9, 45.2] (N)
    tu = -56.5
    for tv in (17.9, 38.55):
        w = 13.4
        add_uv_block(m, tu, tv, BASE, w + 0.6, w + 0.6, -BASE + 2.0, dark_st)
        # Multi-stage Norman blind-arcaded shaft (z = 2.0 .. 40.5 m)
        add_uv_block(m, tu, tv, 2.0, w, w, 38.5, stone)
        # Prominent Norman horizontal stringcourses
        for zb in (14.0, 23.0, 31.5, 40.0):
            add_uv_block(m, tu, tv, zb, w + 0.6, w + 0.6, 0.55, trim)
        # Battlemented openwork parapet (z = 40.5 .. 42.2 m)
        for sx in (-1, 1):
            add_uv_block(m, tu + sx * (w * 0.46), tv, 40.5, 0.85, w, 1.6, trim)
            add_uv_block(m, tu, tv + sx * (w * 0.46), 40.5, w, 0.85, 1.6, trim)
        # Four octagonal corner turrets & spires rising to 44.5 m (very iconic in Durham photos!)
        for su in (-1, 1):
            for sv in (-1, 1):
                cu, cv = tu + su * (w * 0.47), tv + sv * (w * 0.47)
                add_uv_block(m, cu, cv, BASE, 2.2, 2.2, -BASE + 40.8, dark_st)
                add_pinnacle(m, cu, cv, 40.8, 1.75, 4.2, trim, lod)
        # Paired arched Norman belfry windows on exposed faces
        if lod < 2:
            for du, dv in ((-1, 0), (1, 0), (0, -1), (0, 1)):
                is_u = du != 0
                for off in (-2.4, 2.4):
                    for z_w, h_w in ((24.5, 5.8), (33.0, 5.8)):
                        add_uv_block(
                            m, tu + du * (w * 0.5 + 0.08) + (0 if is_u else off),
                            tv + dv * (w * 0.5 + 0.08) + (off if is_u else 0),
                            z_w, 0.38 if is_u else 1.8, 1.8 if is_u else 0.38, h_w, glass,
                        )

    # Recessed central west front gable & Great West Window between the twin towers
    add_uv_block(m, tu, VC, BASE, 13.0, 10.0, -BASE + 24.0, stone)
    add_uv_block(m, tu - 5.8, VC, 24.0, 1.4, 10.0, 6.2, trim, top=(1.4, 1.0))
    if lod < 2:
        add_uv_block(m, tu - 6.65, VC, 13.0, 0.45, 5.8, 10.5, glass)


def build_cathedral_body(m, mats, lod):
    """Norman Nave, Transepts, Choir, Galilee Chapel, and Chapel of the Nine Altars."""
    stone = mats["stone"]
    dark_st = mats["stone_dark"]
    trim = mats["trim"]
    lead = mats["lead"]
    glass = mats["glass"]

    # 1. Nave (U in [-50.0, 0.0]) & Choir (U in [+13.0, +56.0]) clerestory + lower aisles
    for ua, ub in ((-50.0, 0.0), (13.0, 56.0)):
        ul = ub - ua
        uc = 0.5 * (ua + ub)
        # Full-width lower aisles (V in [14.5, 42.5] = 28.0 m total width)
        add_uv_block(m, uc, VC, BASE, ul, 28.0, -BASE + 13.8, stone)
        # Lean-to lead aisle roofs (z = 13.8 .. 17.5 m)
        for sy in (-1, 1):
            add_uv_block(m, uc, VC + sy * 10.5, 13.8, ul, 7.2, 3.6, lead, top=(ul, 1.2))
        # Tall Norman clerestory & steep pitched lead roof (z = 13.8 .. 24.5 .. 30.2 m)
        add_uv_block(m, uc, VC, 13.8, ul, 13.6, 10.7, stone)
        add_uv_block(m, uc, VC, 24.5, ul, 14.0, 5.7, lead, top=(ul - 1.5, 0.6))
        # Bay buttresses & aisle/clerestory windows
        if lod < 2:
            n_bays = 7 if ua < 0 else 5
            for k in range(n_bays):
                bu = ua + (k + 0.5) * (ul / n_bays)
                for sy in (-1, 1):
                    add_uv_block(m, bu, VC + sy * 14.1, 4.5, 2.2, 0.4, 7.2, glass)
                    add_uv_block(m, bu, VC + sy * 6.9, 17.8, 2.0, 0.4, 5.2, glass)
                if k > 0:
                    pu = ua + k * (ul / n_bays)
                    for sy in (-1, 1):
                        add_uv_block(m, pu, VC + sy * 14.6, BASE, 1.2, 1.6, -BASE + 14.4, dark_st)

    # 2. Main North & South Transepts (U in [-1.3, +14.1], V in [+1.3, +56.5])
    add_uv_block(m, 6.4, 28.9, BASE, 15.2, 55.2, -BASE + 24.5, stone)
    # East aisle of both transepts (U in [+14.0, +21.3])
    add_uv_block(m, 17.6, 8.2, BASE, 7.4, 13.6, -BASE + 14.8, stone)
    add_uv_block(m, 17.6, 49.4, BASE, 7.4, 14.2, -BASE + 14.8, stone)
    # Pitched lead transept roof (ridge along V!)
    add_uv_block(m, 6.4, 28.9, 24.5, 15.6, 54.8, 5.7, lead, top=(0.6, 52.0))
    # North & South transept gables + tall Norman corner turrets (OSM h=34..37 m)
    for sv, gv in ((-1, 1.6), (1, 56.2)):
        add_uv_block(m, 6.4, gv, 24.5, 15.2, 1.4, 5.8, trim, top=(1.6, 1.4))
        for su in (-1, 1):
            add_uv_block(m, 6.4 + su * 7.2, gv, BASE, 2.6, 2.6, -BASE + 31.5, dark_st)
            add_pinnacle(m, 6.4 + su * 7.2, gv, 31.5, 1.8, 4.8, trim, lod)
        if lod < 2:
            add_uv_block(m, 6.4, gv + sv * 0.75, 10.0, 6.2, 0.45, 12.5, glass)

    # 3. Galilee Chapel (1175, perched dramatically on the west cliff edge U in [-79.1, -63.2])
    add_uv_block(m, -71.1, VC, BASE, 16.0, 24.5, -BASE + 11.2, stone)
    add_uv_block(m, -71.1, VC, 11.2, 15.6, 24.0, 2.6, lead, top=(13.5, 20.0))
    # Heavy battered buttresses clinging to the River Wear cliff under Galilee Chapel!
    for bv in (18.5, 23.5, 28.5, 33.5, 38.5):
        add_uv_block(m, -79.4, bv, BASE, 1.8, 1.6, -BASE + 11.6, dark_st)

    # 4. Chapel of the Nine Altars (eastern transept, U in [+55.5, +70.0], V in [+7.0, +49.5])
    add_uv_block(m, 62.7, 28.5, BASE, 14.6, 42.5, -BASE + 24.2, stone)
    add_uv_block(m, 62.7, 28.5, 24.2, 14.8, 41.8, 5.4, lead, top=(0.8, 39.5))
    # Corner pinnacles, bay buttresses & circular East Rose Window on Chapel of the Nine Altars
    for sv in (-1, 1):
        add_pinnacle(m, 69.6, 28.5 + sv * 20.6, 24.5, 2.2, 6.5, trim, lod)
    for bv in (15.5, 23.0, 34.0, 41.5):
        add_uv_block(m, 70.4, bv, BASE, 1.5, 1.4, -BASE + 24.5, dark_st)
        if lod < 2:
            add_pinnacle(m, 70.4, bv, 24.5, 1.2, 3.2, trim, lod)
    if lod < 2:
        # Three tall eastern lancet windows below the circular East Rose Window
        for lv in (24.5, 28.5, 32.5):
            add_uv_block(m, 70.1, lv, 5.5, 0.45, 2.4, 11.2, glass)
        # Circular 12-sided East Rose Window (radius 3.4 m centred at z=20.8 m)
        rn = (16, 10)[lod]
        r_pts_b, r_pts_f = [], []
        for k in range(rn):
            a = math.tau * k / rn
            pv = VC + 3.4 * math.cos(a)
            pz = 20.6 + 3.4 * math.sin(a)
            r_pts_b.append((*uv_to_xy(69.9, pv), pz))
            r_pts_f.append((*uv_to_xy(70.35, pv), pz))
        m.prism(r_pts_b, r_pts_f, glass)

    # North Galilee Porch (U in [-44.6, -34.3], V in [+42.4, +45.4])
    add_uv_block(m, -39.5, 43.8, BASE, 10.2, 3.6, -BASE + 11.5, dark_st)


def build_cloister_and_monastic_ranges(m, mats, lod):
    """Four-sided Monastic Cloister Garth, Dormitory, Refectory, Kitchen & Chapter House."""
    stone = mats["stone"]
    dark_st = mats["stone_dark"]
    slate = mats["slate"]
    trim = mats["trim"]

    # Cloister Garth inner open court: U in [-38.0, -5.7], V in [-23.8, +9.0]
    # North, South, East, West covered cloister alleys (h=7.2 m)
    add_uv_block(m, -21.8, 11.8, BASE, 42.0, 5.8, -BASE + 6.5, stone)
    add_uv_block(m, -21.8, 11.8, 6.5, 42.0, 5.8, 1.8, slate, top=(41.5, 0.8))
    add_uv_block(m, -21.8, -26.6, BASE, 43.8, 5.8, -BASE + 6.8, stone)
    add_uv_block(m, -21.8, -26.6, 6.8, 43.8, 5.8, 1.8, slate, top=(43.0, 0.8))
    add_uv_block(m, -2.8, -7.5, BASE, 5.8, 38.0, -BASE + 6.8, stone)
    add_uv_block(m, -2.8, -7.5, 6.8, 5.8, 38.0, 1.8, slate, top=(0.8, 37.5))

    # Monks' Dormitory / Library (long tall West Cloister range overlooking Wear bluff!)
    # U in [-53.5, -38.0], V in [-40.5, +14.5]
    add_uv_block(m, -45.8, -13.0, BASE, 15.5, 55.0, -BASE + 13.5, stone)
    add_uv_block(m, -45.8, -13.0, 13.5, 15.8, 54.6, 4.8, slate, top=(0.6, 52.0))

    # Refectory / Old Library (South range: U in [-43.8, +0.1], V in [-40.9, -29.3])
    add_uv_block(m, -21.8, -35.1, BASE, 43.8, 11.6, -BASE + 11.2, stone)
    add_uv_block(m, -21.8, -35.1, 11.2, 44.0, 11.8, 4.0, slate, top=(41.0, 0.6))

    # Octagonal Prior's Kitchen (SW projection: U in [-45, -32], V in [-60, -47])
    add_uv_block(m, -38.5, -44.0, BASE, 11.2, 7.5, -BASE + 7.0, dark_st)
    add_uv_section(m, -38.8, -54.0, [(BASE, 6.8), (11.2, 6.6)], stone, 8, math.pi / 8.0)
    add_uv_section(m, -38.8, -54.0, [(11.2, 6.8), (16.5, 1.2), (18.0, 0.25)], slate, 8, math.pi / 8.0)

    # Deanery / South-East monastic ranges (U in [0, +34], V in [-46, -29])
    add_uv_block(m, 4.5, -33.0, BASE, 9.2, 28.0, -BASE + 10.8, stone)
    add_uv_block(m, 4.5, -33.0, 10.8, 9.4, 27.6, 3.4, slate, top=(0.6, 25.0))
    add_uv_block(m, 17.4, -37.2, BASE, 17.0, 16.2, -BASE + 10.8, dark_st)
    add_uv_block(m, 17.4, -37.2, 10.8, 17.2, 16.0, 3.6, slate, top=(14.0, 0.6))
    add_uv_block(m, 30.0, -36.2, BASE, 9.0, 14.4, -BASE + 12.2, stone)
    add_uv_block(m, 30.0, -36.2, 12.2, 9.2, 14.0, 3.4, slate, top=(0.6, 12.0))

    # The Chapter House (apsidal Norman hall projecting east: U in [-0.4, +19.4], V in [-19.0, -4.7])
    add_uv_block(m, 7.5, -11.8, BASE, 15.8, 14.2, -BASE + 12.2, stone)
    add_uv_block(m, 7.5, -11.8, 12.2, 15.8, 14.4, 4.2, slate, top=(13.0, 0.6))
    add_uv_section(m, 15.2, -11.8, [(BASE, 7.0), (12.2, 6.8)], stone, (10, 8, 6)[lod])
    add_uv_section(m, 15.2, -11.8, [(12.2, 7.0), (16.4, 0.4)], slate, (10, 8, 6)[lod])
    # Parlour / Slype linking Chapter House to South Transept
    add_uv_block(m, 7.3, -1.8, BASE, 15.4, 6.4, -BASE + 10.5, dark_st)


def build(m, lod):
    mats = make_materials()
    build_cathedral_body(m, mats, lod)
    build_central_tower(m, mats, lod)
    build_west_towers(m, mats, lod)
    build_cloister_and_monastic_ranges(m, mats, lod)


if __name__ == "__main__":
    export("durham-cathedral", SIZE, build, grade=uv_to_xy(6.55, 28.75))
