"""York Minster (Cathedral and Metropolitical Church of St Peter), York (spec 0010 R11, england-wales-1944).

1220-1472 Gothic cathedral in pale warm-grey Yorkshire Magnesian limestone and
weathered lead — one of the largest Gothic cathedrals in northern Europe
(160 m long, 72 m across the transepts). Models the mid-1944 standing cathedral:
the massive 72 m flat-topped Perpendicular central lantern tower, twin 60 m
eight-pinnacled western towers flanking the Great West Window, wide eight-bay
nave, North Transept (Five Sisters lancets), South Transept (circular Rose
Window), eastern choir and Lady Chapel with the Great East Window, south
vestry/Zouche Chapel ranges, and the iconic octagonal Chapter House and
vestibule on the north-east side. Standing intact in mid-1944 (escaped the
29 April 1942 Baedeker raid on York).

OSM anchor: way/28750371 ("York Minster", building=cathedral, historic=cathedral,
wikidata=Q252575, 8,263.0 m2) in the pinned England extract (england-261201.osm.pbf),
oriented envelope 163.938 x 87.955 m with +X bearing 74.8079 deg. Inside this
envelope the cathedral longitudinal axis tilts -12.61 deg clockwise (compass
bearing 87.42 deg: twin west towers at -U, east choir at +U, octagonal Chapter
House at NE +U/+V).

Height source: flat europe-1944 samples the 50 m wales-lake-district-1944 patch
(17.93..21.74 m MSL, env centre 19.65 m, span 3.81 m); europe-30m-tiles-1944
spans 14.09..22.21 m. Deep -9.0 m limestone footings prevent floating on both
terrain sources.
"""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from landmark_mesh import export, material
from masonry import section

SIZE = (163.938, 87.955)
BASE = -9.0
AXIS_TILT = math.radians(-12.61)
CT = math.cos(AXIS_TILT)
ST = math.sin(AXIS_TILT)
VC = -5.80  # Main nave/crossing/choir longitudinal axis in aligned (u, v)


def uv_to_xy(u, v):
    return (u * CT - v * ST, u * ST + v * CT)


def make_materials():
    # Warm cream-buff Yorkshire Magnesian limestone (calibrated in-game to avoid midday glare).
    return {
        "stone": material("MagnesianLimestone", (0.235, 0.212, 0.172), 0.91),
        "stone_dark": material("WeatheredYorkStone", (0.165, 0.148, 0.120), 0.94),
        "trim": material("CarvedYorkLimestone", (0.275, 0.250, 0.205), 0.88),
        "lead": material("MinsterLeadRoof", (0.14, 0.152, 0.165), 0.72, 0.24),
        "glass": material("DarkGothicGlass", (0.04, 0.046, 0.056), 0.40),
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
    add_uv_block(m, u, v, z, w, w, h * 0.44, mat, top=(w * 0.76, w * 0.76))
    add_uv_section(
        m, u, v,
        [(z + h * 0.44, w * 0.48), (z + h * 0.85, w * 0.15), (z + h, 0.04)],
        mat, (8, 6, 4)[lod], math.pi / 4.0,
    )


def build_central_lantern_tower(m, mats, lod):
    """Massive 72 m flat-topped Perpendicular square central lantern tower."""
    stone = mats["stone"]
    dark_st = mats["stone_dark"]
    trim = mats["trim"]
    glass = mats["glass"]

    tu, tv = -0.85, VC
    w = 21.0

    # Broad square lantern tower rising from crossing (z = 26.0 .. 70.0 m)
    add_uv_block(m, tu, tv, 24.0, w, w, 46.0, stone)
    # Mid-stage horizontal stringcourse & upper openwork parapet cornice
    add_uv_block(m, tu, tv, 41.0, w + 0.8, w + 0.8, 0.9, trim)
    add_uv_block(m, tu, tv, 69.2, w + 1.0, w + 1.0, 1.2, trim)
    # Crenellated openwork battlement parapet reaching 72.0 m
    for sx in (-1, 1):
        add_uv_block(m, tu + sx * (w * 0.46), tv, 70.4, 1.0, w, 1.7, trim)
        add_uv_block(m, tu, tv + sx * (w * 0.46), 70.4, w, 1.0, 1.7, trim)

    # Double clasping Perpendicular corner buttresses rising full height to 72.4 m
    for su in (-1, 1):
        for sv in (-1, 1):
            add_uv_block(m, tu + su * (w * 0.48), tv + sv * (w * 0.48),
                         24.0, 3.2, 3.2, 48.4, dark_st, top=(2.8, 2.8))
            add_uv_block(m, tu + su * (w * 0.48), tv + sv * (w * 0.48),
                         71.8, 2.8, 2.8, 0.9, trim)

    # Twin gigantic Perpendicular lantern windows on all 4 faces (z = 42.5 .. 66.5 m)
    if lod < 2:
        for du, dv in ((-1, 0), (1, 0), (0, -1), (0, 1)):
            is_u = du != 0
            for off in (-4.0, 4.0):
                wu = tu + du * (w * 0.5 + 0.1) + (0 if is_u else off)
                wv = tv + dv * (w * 0.5 + 0.1) + (off if is_u else 0)
                add_uv_block(m, wu, wv, 42.5,
                             0.5 if is_u else 4.6,
                             4.6 if is_u else 0.5,
                             21.0, glass)
                add_uv_block(m, wu, wv, 63.5,
                             0.5 if is_u else 4.6,
                             4.6 if is_u else 0.5,
                             3.0, glass, top=(0.5 if is_u else 0.4, 0.4 if is_u else 0.5))
                if lod == 0:
                    add_uv_block(m, wu + du * 0.18, wv + dv * 0.18, 42.5,
                                 0.32 if is_u else 0.38,
                                 0.38 if is_u else 0.32,
                                 22.5, trim)


def build_west_towers(m, mats, lod):
    """Twin 60 m Decorated/Perpendicular west towers with iconic 8-pinnacle crowns."""
    stone = mats["stone"]
    dark_st = mats["stone_dark"]
    trim = mats["trim"]
    glass = mats["glass"]

    tu = -71.5
    w = 13.4
    # South-west tower (V=-18.0) & North-west tower (V=+6.4)
    for tv in (-18.0, 6.4):
        add_uv_block(m, tu, tv, BASE, w + 0.8, w + 0.8, -BASE + 2.0, dark_st)
        add_uv_block(m, tu, tv, 2.0, w, w, 51.0, stone)
        for zb in (18.0, 34.0, 52.2):
            add_uv_block(m, tu, tv, zb, w + 0.8, w + 0.8, 0.8, trim)
        # Openwork parapet (53.0..54.8 m)
        for sx in (-1, 1):
            add_uv_block(m, tu + sx * (w * 0.46), tv, 53.0, 0.85, w, 1.8, trim)
            add_uv_block(m, tu, tv + sx * (w * 0.46), 53.0, w, 0.85, 1.8, trim)
        # Stepped corner buttresses & 8-pinnacle York Minster tower crown reaching 60.2 m!
        for su in (-1, 1):
            for sv in (-1, 1):
                cu, cv = tu + su * (w * 0.48), tv + sv * (w * 0.48)
                add_uv_block(m, cu, cv, BASE, 2.5, 2.5, -BASE + 53.2, dark_st, top=(2.0, 2.0))
                add_pinnacle(m, cu, cv, 53.2, 1.85, 7.0, trim, lod)
        # 4 intermediate face pinnacles (characteristic York Minster 8-pinnacle silhouette!)
        if lod < 2:
            for du, dv in ((-1, 0), (1, 0), (0, -1), (0, 1)):
                add_pinnacle(m, tu + du * (w * 0.48), tv + dv * (w * 0.48),
                             53.5, 1.25, 5.2, trim, lod)
        # Tall louvered Gothic belfry & mid-stage windows on exposed faces
        if lod < 2:
            for du, dv in ((-1, 0), (1, 0), (0, -1), (0, 1)):
                is_u = du != 0
                for z_w, h_w in ((21.0, 10.5), (37.0, 13.0)):
                    add_uv_block(
                        m, tu + du * (w * 0.5 + 0.1),
                        tv + dv * (w * 0.5 + 0.1),
                        z_w, 0.42 if is_u else 4.2, 4.2 if is_u else 0.42, h_w, glass,
                    )

    # Central West Front screen, triple portal, Great West Window ("Heart of Yorkshire") & gable
    add_uv_block(m, tu, VC, BASE, 12.8, 12.0, -BASE + 28.5, stone)
    # Pitched lead roof connecting the West Front gable cleanly into the nave roof
    add_uv_block(m, tu + 0.8, VC, 28.5, 13.6, 12.6, 6.3, mats["lead"], top=(13.6, 0.6))
    add_uv_block(m, tu - 5.8, VC, 28.5, 1.6, 12.6, 7.6, trim, top=(1.6, 1.0))
    if lod < 2:
        add_uv_block(m, tu - 6.6, VC, 13.5, 0.5, 7.6, 13.5, glass)
        add_uv_block(m, tu - 6.6, VC, 27.0, 0.5, 7.6, 4.2, glass, top=(0.5, 0.6))
        add_uv_block(m, tu - 6.6, VC, 0.8, 0.6, 5.2, 8.0, glass)


def build_body_and_transepts(m, mats, lod):
    """Nave, wide North & South Transepts (with Rose Window), Choir & East End."""
    stone = mats["stone"]
    dark_st = mats["stone_dark"]
    trim = mats["trim"]
    lead = mats["lead"]
    glass = mats["glass"]

    # 1. Nave (U in [-64.5, -16.0]) & Choir/Lady Chapel (U in [+14.4, +81.0])
    for ua, ub, n_bays in ((-64.5, -16.0, 7), (14.4, 81.0, 9)):
        ul = ub - ua
        uc = 0.5 * (ua + ub)
        # Wide lower aisles (37.6 m total width: V in [-24.6, +13.0])
        add_uv_block(m, uc, VC, BASE, ul, 37.6, -BASE + 16.5, stone)
        for sy in (-1, 1):
            add_uv_block(m, uc, VC + sy * 14.0, 16.5, ul, 9.6, 3.6, lead, top=(ul, 1.2))
        # Tall wide clerestory & pitched lead roof (ridge at 34.8 m)
        add_uv_block(m, uc, VC, 16.5, ul, 18.6, 12.0, stone)
        add_uv_block(m, uc, VC, 28.5, ul, 19.0, 6.3, lead, top=(ul - 1.2, 0.6))
        # Tall buttresses with pinnacles & Gothic windows along aisles & clerestory
        if lod < 2:
            for k in range(n_bays):
                wu = ua + (k + 0.5) * (ul / n_bays)
                for sy in (-1, 1):
                    add_uv_block(m, wu, VC + sy * 18.9, 5.0, 3.4, 0.4, 9.5, glass)
                    add_uv_block(m, wu, VC + sy * 9.4, 19.8, 3.2, 0.4, 7.2, glass)
                if k > 0:
                    bu = ua + k * (ul / n_bays)
                    for sy in (-1, 1):
                        add_uv_block(m, bu, VC + sy * 19.5, BASE, 1.4, 2.2, -BASE + 17.5, dark_st)
                        if lod == 0:
                            add_pinnacle(m, bu, VC + sy * 19.5, 17.5, 1.3, 4.8, trim, lod)

    # Projecting Eastern Choir Transept bays (U in [+47, +55], V = +16.4 & -29.0)
    for tv_e in (14.5, -26.5):
        add_uv_block(m, 51.0, tv_e, BASE, 8.2, 6.0, -BASE + 28.0, stone)
        add_uv_block(m, 51.0, tv_e, 28.0, 8.0, 5.8, 4.5, lead, top=(1.0, 4.8))

    # Grand Flat Perpendicular East Wall & Great East Window (at U = +81.0)
    add_uv_block(m, 80.5, VC, 28.5, 1.8, 19.0, 7.2, trim, top=(1.8, 1.2))
    for sv in (-1, 1):
        add_uv_block(m, 80.5, VC + sv * 18.8, BASE, 3.4, 3.4, -BASE + 34.0, dark_st)
        add_pinnacle(m, 80.5, VC + sv * 18.8, 34.0, 2.4, 9.5, trim, lod)
        add_pinnacle(m, 80.5, VC + sv * 9.5, 29.0, 2.0, 8.0, trim, lod)
    if lod < 2:
        # Huge Great East Window (largest expanse of medieval stained glass in Britain!)
        add_uv_block(m, 81.2, VC, 6.0, 0.5, 10.2, 18.5, glass)
        add_uv_block(m, 81.2, VC, 24.5, 0.5, 10.2, 4.0, glass, top=(0.5, 0.8))

    # 2. Great North & South Transepts (U in [-16.1, +14.4], V in [-41.8, +30.5] = 72.3 m!)
    tu_tr = -0.85
    add_uv_block(m, tu_tr, VC, BASE, 30.5, 72.3, -BASE + 16.8, stone)
    # Central tall transept clerestory & pitched lead roof (ridge along V at 34.8 m)
    add_uv_block(m, tu_tr, VC, 16.8, 18.6, 72.3, 11.7, stone)
    add_uv_block(m, tu_tr, VC, 28.5, 19.0, 72.0, 6.3, lead, top=(0.6, 70.0))
    # Lean-to transept aisle roofs
    for su in (-1, 1):
        add_uv_block(m, tu_tr + su * 12.2, VC, 16.8, 6.2, 72.0, 3.2, lead, top=(1.0, 71.0))

    # South Transept Facade (V=-41.8): Iconic Circular Rose Window + steep gable + turrets!
    add_uv_block(m, tu_tr, -41.4, 28.5, 19.0, 1.5, 7.6, trim, top=(1.2, 1.5))
    for su in (-1, 1):
        add_uv_block(m, tu_tr + su * 9.6, -41.4, BASE, 3.0, 3.0, -BASE + 31.0, dark_st)
        add_pinnacle(m, tu_tr + su * 9.6, -41.4, 31.0, 2.2, 9.0, trim, lod)
        add_pinnacle(m, tu_tr + su * 15.0, -41.4, 18.0, 1.8, 7.0, trim, lod)
    if lod < 2:
        # Three lancets below + circular 7 m South Rose Window!
        for lu in (-4.4, 0.0, 4.4):
            add_uv_block(m, tu_tr + lu, -42.0, 10.0, 2.5, 0.5, 11.5, glass)
        rn = (16, 10)[lod]
        rb, rf = [], []
        for k in range(rn):
            a = math.tau * k / rn
            pu = tu_tr + 3.6 * math.cos(a)
            pz = 26.8 + 3.6 * math.sin(a)
            rb.append((*uv_to_xy(pu, -41.7), pz))
            rf.append((*uv_to_xy(pu, -42.25), pz))
        m.prism(rb, rf, glass)

    # North Transept Facade (V=+30.5): Iconic Five Sisters tall narrow lancets!
    add_uv_block(m, tu_tr, 30.1, 28.5, 19.0, 1.5, 7.6, trim, top=(1.2, 1.5))
    for su in (-1, 1):
        add_pinnacle(m, tu_tr + su * 9.6, 30.1, 30.0, 2.2, 8.5, trim, lod)
    if lod < 2:
        for lu in (-5.2, -2.6, 0.0, 2.6, 5.2):
            add_uv_block(m, tu_tr + lu, 30.65, 5.0, 1.5, 0.45, 18.5, glass)

    # 3. South Vestry / Zouche Chapel / Treasury annexes (matching OSM south projections)
    add_uv_block(m, -24.0, -31.8, BASE, 16.0, 14.2, -BASE + 10.5, stone)
    add_uv_block(m, -24.0, -31.8, 10.5, 15.8, 14.0, 2.8, lead, top=(12.0, 0.8))
    add_uv_block(m, 22.0, -28.8, BASE, 15.0, 9.2, -BASE + 11.2, stone)
    add_uv_block(m, 22.0, -28.8, 11.2, 14.8, 9.0, 2.6, lead, top=(12.0, 0.8))
    add_uv_block(m, 38.4, -26.5, BASE, 18.0, 5.4, -BASE + 10.5, dark_st)

    # 4. Iconic Octagonal Chapter House & L-shaped Vestibule (NE side!)
    # Vestibule connecting North Transept to Chapter House (U in [5.8, 22.4], V in [30.5, 44.2])
    add_uv_block(m, 14.0, 37.2, BASE, 16.5, 13.6, -BASE + 15.5, stone)
    add_uv_block(m, 14.0, 37.2, 15.5, 16.2, 13.4, 4.2, lead, top=(13.5, 0.8))
    # Octagonal Chapter House (centred at U=+33.4, V=+40.0, radius 11.5 m, conical roof 35.5 m!)
    add_uv_section(m, 33.4, 40.0, [(BASE, 11.8), (19.5, 11.5)], stone, 8, math.pi / 8.0)
    add_uv_section(m, 33.4, 40.0, [(19.5, 11.8), (20.4, 11.8)], trim, 8, math.pi / 8.0)
    add_uv_section(m, 33.4, 40.0, [(20.4, 11.4), (35.5, 0.35)], lead, 8, math.pi / 8.0)
    # Eight projecting Gothic buttresses & pinnacles around the Chapter House octagon
    for k in range(8):
        a = math.pi / 8.0 + k * math.tau / 8.0
        bu = 33.4 + 11.8 * math.cos(a)
        bv = 40.0 + 11.8 * math.sin(a)
        add_uv_block(m, bu, bv, BASE, 1.8, 1.8, -BASE + 20.5, dark_st)
        if lod < 2:
            add_pinnacle(m, bu, bv, 20.5, 1.35, 5.8, trim, lod)
            af = k * math.tau / 8.0
            add_uv_block(m, 33.4 + 11.2 * math.cos(af), 40.0 + 11.2 * math.sin(af),
                         6.0, 2.2, 2.2, 11.5, glass)


def build(m, lod):
    mats = make_materials()
    build_body_and_transepts(m, mats, lod)
    build_central_lantern_tower(m, mats, lod)
    build_west_towers(m, mats, lod)


if __name__ == "__main__":
    export("york-minster", SIZE, build, grade=uv_to_xy(-0.85, VC))
