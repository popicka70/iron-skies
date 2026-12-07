"""Liverpool Cathedral (Anglican), mid-1944 construction state (spec 0010 R11, england-wales-1944).

Sir Giles Gilbert Scott's monumental Gothic Revival Cathedral Church of Christ on
St James's Mount in deep red Woolton sandstone and verdigris copper. Aligned N-S
(+X north = liturgical west; -X south = liturgical east).

Mid-1944 construction state: the Lady Chapel (1910), Choir, Octagonal Chapter
House, Eastern Transepts (1924), Under-Tower Central Space, Western Transepts,
and the monumental 101 m central Vestey Tower (masonry completed 1941-42) stood
complete, while wartime restrictions froze work on the western Nave (resumed
only in 1948, completed 1978). The model therefore depicts the completed eastern
two-thirds and 101 m Vestey Tower closed off at X=+47.2 m by the temporary
wartime brick bulkhead wall, with only low foundation footings and stone-yard
walls on the unbuilt northern nave plot.

OSM anchor: way/263988289 ("Liverpool Cathedral", building=cathedral,
wikidata=Q1866506) in the pinned England extract (england-261201.osm.pbf),
8,713.9 m2 modern completed footprint, oriented envelope 185.583 x 71.604 m with
+X bearing 358.9427 deg (north toward the unbuilt nave).

Height source: flat europe-1944 samples the 50 m wales-lake-district-1944 patch
(44.33..54.79 m MSL, env centre 49.09 m, span 10.45 m); europe-30m-tiles-1944
spans 42.32..55.47 m. Deep -11.0 m Woolton sandstone footings seat the cathedral
solidly on St James's Mount.
"""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from landmark_mesh import export, material
from masonry import section

SIZE = (185.583, 71.604)
BASE = -11.0
YC = -5.55  # Cathedral main nave/choir/tower longitudinal axis in OSM frame


def make_materials():
    # Deep Woolton red-brown sandstone (Liverpool's signature stone), darkened for noon sun.
    return {
        "stone": material("WooltonRedSandstone", (0.195, 0.102, 0.062), 0.93),
        "stone_dark": material("WeatheredRedSandstone", (0.125, 0.068, 0.044), 0.95),
        "trim": material("DressedRedSandstone", (0.24, 0.135, 0.082), 0.90),
        "copper": material("PatinaCopperRoof", (0.12, 0.21, 0.172), 0.64, 0.32),
        "brick": material("WartimeTemporaryBrick", (0.165, 0.075, 0.045), 0.95),
        "earth": material("ConstructionSiteFloor", (0.125, 0.11, 0.095), 0.96),
        "glass": material("DarkCathedralGlass", (0.038, 0.044, 0.052), 0.38),
    }


def add_pinnacle(m, x, y, z, w, h, mat, lod):
    m.block(x, y, z, w, w, h * 0.45, mat, top=(w * 0.78, w * 0.78))
    section(m, x, y, [(z + h * 0.45, w * 0.50), (z + h * 0.86, w * 0.16), (z + h, 0.05)],
            mat, (8, 6, 4)[lod], math.pi / 4.0)


def build_vestey_tower(m, mats, lod):
    """Monumental 101 m square-to-octagonal Vestey Tower (X in [2.8, 27.5], Y in [-18.1, 6.7])."""
    stone = mats["stone"]
    dark_st = mats["stone_dark"]
    trim = mats["trim"]
    glass = mats["glass"]

    tx, ty = 15.15, -5.7
    w = 24.6

    # Deep foundations + massive lower crossing tower body (z = -11 .. 62 m)
    m.block(tx, ty, BASE, w + 1.0, w + 1.0, -BASE + 44.0, dark_st)
    m.block(tx, ty, 44.0, w, w, 18.0, stone, top=(w * 0.96, w * 0.96))
    # Stepped battered upper belfry stage (z = 62.0 .. 90.0 m)
    m.block(tx, ty, 62.0, w * 0.95, w * 0.95, 28.0, stone, top=(w * 0.89, w * 0.89))

    # Massive stepped corner octagonal buttress turrets rising to z = 91.5 m (OSM h=90)
    for sx in (-1, 1):
        for sy in (-1, 1):
            cx = tx + sx * 10.6
            cy = ty + sy * 10.6
            m.block(cx, cy, 40.0, 4.6, 4.6, 47.0, dark_st, top=(3.8, 3.8))
            add_pinnacle(m, cx, cy, 87.0, 3.4, 7.5, trim, lod)

    # Tall recessed triple-lancet louvered belfry windows on all 4 faces (z = 60 .. 87 m)
    if lod < 2:
        for face_x, face_y in ((-1, 0), (1, 0), (0, -1), (0, 1)):
            is_x = face_x != 0
            for off in (-4.4, 0.0, 4.4):
                wx = tx + face_x * 11.4 + (0.0 if is_x else off)
                wy = ty + face_y * 11.4 + (off if is_x else 0.0)
                m.block(wx, wy, 61.0,
                        0.7 if is_x else 2.5,
                        2.5 if is_x else 0.7,
                        24.0, glass)
                # Pointed Gothic head
                m.block(wx, wy, 85.0,
                        0.7 if is_x else 2.5,
                        2.5 if is_x else 0.7,
                        2.6, glass, top=(0.7 if is_x else 0.3, 0.3 if is_x else 0.7))
            # Tall sandstone piers separating the triple belfry lancets (LOD0)
            if lod == 0:
                for off_p in (-6.6, -2.2, 2.2, 6.6):
                    px = tx + face_x * 11.55 + (0.0 if is_x else off_p)
                    py = ty + face_y * 11.55 + (off_p if is_x else 0.0)
                    m.block(px, py, 44.0,
                            1.1 if is_x else 1.25,
                            1.25 if is_x else 1.1,
                            46.0, trim)

    # Iconic octagonal/chamfered upper lantern parapet crown (z = 90.0 .. 97.5 m)
    section(m, tx, ty, [(89.5, 11.6), (96.2, 11.2), (97.2, 11.6)], trim, 8, math.pi / 8.0)
    # Recessed dark lantern roof cap inside parapet
    section(m, tx, ty, [(95.5, 9.8), (96.2, 9.8)], mats["copper"], 8, math.pi / 8.0)

    # Eight tall crown pinnacles reaching 101.0 m + delicate battlement merlons around lantern
    for k in range(8):
        a = math.pi / 8.0 + k * math.tau / 8.0
        px = tx + 11.1 * math.cos(a)
        py = ty + 11.1 * math.sin(a)
        add_pinnacle(m, px, py, 95.6, 1.45, 5.4, trim, lod)
        if lod == 0:
            am = a + math.tau / 16.0
            m.block(tx + 10.7 * math.cos(am), ty + 10.7 * math.sin(am), 96.4, 1.8, 1.8, 1.6, trim)


def build_transept_pair(m, x_center, mats, lod):
    """Pair of massive 37 m Gothic transept wings flanking the central space."""
    stone = mats["stone"]
    dark_st = mats["stone_dark"]
    trim = mats["trim"]
    copper = mats["copper"]
    glass = mats["glass"]

    # North/East (-Y: Y in [-35.8, -20.0]) and South/West (+Y: Y in [9.0, 25.6]) wings
    for y_center, sy in ((-27.9, -1), (17.3, 1)):
        m.block(x_center, y_center, BASE, 18.2, 16.4, -BASE + 34.5, stone)
        # Steep gable roof running transversely (ridge along Y)
        m.block(x_center, y_center, 34.5, 17.6, 15.8, 4.8, copper, top=(1.2, 14.5))
        # Outer gable end wall with tall Gothic lancet window
        fy = y_center + sy * 8.1
        m.block(x_center, fy - sy * 0.4, 34.5, 18.0, 1.2, 4.4, trim, top=(3.0, 1.2))
        if lod < 2:
            m.block(x_center, fy + sy * 0.15, 10.0, 6.2, 0.5, 20.0, glass)
            m.block(x_center, fy + sy * 0.15, 30.0, 6.2, 0.5, 3.2, glass, top=(0.5, 0.5))
            if lod == 0:
                for off_m in (-1.5, 1.5):
                    m.block(x_center + off_m, fy + sy * 0.35, 10.0, 0.36, 0.32, 21.5, trim)
        # Pair of corner staircase buttress turrets on outer transept corners (OSM h=37)
        for sx in (-1, 1):
            m.block(x_center + sx * 8.8, fy - sy * 0.6, BASE, 2.8, 2.8, -BASE + 38.5, dark_st)
            if lod < 2:
                add_pinnacle(m, x_center + sx * 8.8, fy - sy * 0.6, 38.5, 2.1, 4.5, trim, lod)


def build(m, lod):
    mats = make_materials()
    stone = mats["stone"]
    dark_st = mats["stone_dark"]
    trim = mats["trim"]
    copper = mats["copper"]
    brick = mats["brick"]
    earth = mats["earth"]
    glass = mats["glass"]

    # =========================================================================
    # 1. COMPLETED CHOIR & CENTRAL SPACE (X in [-58.8, +47.2], Y in [-20.1, +9.0])
    # =========================================================================
    # Main monumental body from east choir end (-58.8) to west side of western transepts (+47.2)
    body_l = 47.2 - (-58.8)  # 106.0 m completed length in 1944!
    body_cx = 0.5 * (-58.8 + 47.2)  # -5.8 m
    m.block(body_cx, YC, BASE, body_l, 29.1, -BASE + 37.5, stone)
    # Pitched verdigris-copper main choir & central-space roof (z = 37.5 .. 46.2 m)
    m.block(body_cx, YC, 37.5, body_l - 0.6, 26.5, 8.7, copper, top=(body_l - 4.0, 0.8))
    # Stone crenellated roof parapets along both flanks
    for sy in (-1, 1):
        m.block(body_cx, YC + sy * 14.1, 37.2, body_l, 1.1, 2.2, trim)

    # Heavy Choir buttresses & tall Gothic aisle windows along Choir (X in [-58, -16])
    for bx in (-54.2, -41.1, -28.8):
        for sy in (-1, 1):
            by = YC + sy * 15.8
            m.block(bx, by, BASE, 2.4, 3.6, -BASE + 38.2, dark_st, top=(2.0, 2.6))
            if lod < 2:
                add_pinnacle(m, bx, by - sy * 0.3, 38.2, 1.8, 4.8, trim, lod)
    if lod < 2:
        for wx in (-47.6, -34.9, -22.5):
            for sy in (-1, 1):
                wy = YC + sy * 14.65
                m.block(wx, wy, 9.5, 5.2, 0.45, 22.0, glass)
                m.block(wx, wy, 31.5, 5.2, 0.45, 3.0, glass, top=(0.5, 0.45))
                if lod == 0:
                    m.block(wx, wy + sy * 0.22, 9.5, 0.38, 0.32, 23.2, trim)

    # Twin Eastern Choir Turrets (X=-55.1, Y=-16.5 & +5.3, h=51 m in OSM!)
    for ty_e in (-16.5, 5.3):
        m.block(-55.1, ty_e, BASE, 6.2, 6.2, -BASE + 46.0, dark_st, top=(5.4, 5.4))
        section(m, -55.1, ty_e, [(46.0, 2.7), (51.5, 0.25)], trim, (8, 6, 4)[lod])

    # East Choir Gable & Great East Window (at X = -58.8)
    m.block(-58.8, YC, 37.5, 1.8, 28.5, 8.8, stone, top=(1.8, 3.0))
    if lod < 2:
        m.block(-59.0, YC, 12.0, 0.5, 12.0, 20.0, glass)
        m.block(-59.0, YC, 32.0, 0.5, 12.0, 5.2, glass, top=(0.5, 0.8))

    # Low East Ambulatory / Vestries behind Choir (X in [-64, -58.8], h=14 m)
    m.block(-61.3, YC, BASE, 5.2, 29.0, -BASE + 14.0, dark_st)
    m.block(-68.9, -11.2, BASE, 10.2, 40.4, -BASE + 7.5, dark_st)

    # =========================================================================
    # 2. MONUMENTAL 101 m VESTEY CENTRAL TOWER (completed 1941-42!)
    # =========================================================================
    build_vestey_tower(m, mats, lod)

    # =========================================================================
    # 3. EASTERN & WESTERN TRANSEPTS + RANKIN/WELSFORD PORCHES (completed 1941)
    # =========================================================================
    build_transept_pair(m, -7.35, mats, lod)   # Eastern transepts (1924)
    build_transept_pair(m, 38.05, mats, lod)   # Western transepts (1941)

    # Rankin & Welsford Entrance Porches between the transept pairs (X in [1.5, 29.0])
    for py_p, sy, pw in ((16.8, 1, 15.6), (-27.2, -1, 14.4)):
        m.block(15.2, py_p, BASE, 27.4, pw, -BASE + 20.5, dark_st)
        m.block(15.2, py_p, 20.5, 26.8, pw - 0.8, 3.2, copper, top=(24.0, 1.0))
        # Monumental pointed Gothic porch archway & gablet facing out
        fy_p = py_p + sy * (pw * 0.5 + 0.15)
        if lod < 2:
            m.block(15.2, fy_p, 0.5, 7.6, 0.6, 12.5, glass)
            m.block(15.2, fy_p, 13.0, 7.6, 0.6, 3.8, glass, top=(0.6, 0.6))
            m.block(15.2, fy_p - sy * 0.2, 20.5, 11.5, 1.4, 5.2, trim, top=(1.6, 1.4))

    # =========================================================================
    # 4. LADY CHAPEL (1910, SE wing X in [-91.5, -52.8], Y in [+8.9, +22.4], h=24 m)
    # =========================================================================
    m.block(-71.8, 15.6, BASE, 38.5, 13.5, -BASE + 19.5, stone)
    # Steep copper pitched roof + polygonal south apse end of Lady Chapel
    m.block(-71.8, 15.6, 19.5, 37.5, 12.8, 5.0, copper, top=(33.0, 0.6))
    section(m, -88.5, 15.6, [(BASE, 6.6), (19.5, 6.4)], stone, (8, 6, 4)[lod])
    section(m, -88.5, 15.6, [(19.5, 6.4), (24.4, 0.3)], copper, (8, 6, 4)[lod])
    # Lady Chapel connecting porch (X in [-60.3, -52.8], Y in [22.4, 28.2])
    m.block(-56.5, 25.0, BASE, 7.5, 6.2, -BASE + 19.5, dark_st)
    if lod < 2:
        for wx in (-82.0, -75.0, -68.0, -61.0):
            m.block(wx, 22.45, 5.5, 3.2, 0.4, 11.5, glass)
            m.block(wx, 8.75, 5.5, 3.2, 0.4, 11.5, glass)

    # =========================================================================
    # 5. OCTAGONAL CHAPTER HOUSE (1924, NE X=-64.0, Y=-30.4, h=27 m)
    # =========================================================================
    section(m, -64.0, -30.4, [(BASE, 5.6), (17.5, 5.4)], stone, 8, math.pi / 8.0)
    section(m, -64.0, -30.4, [(17.5, 5.6), (27.2, 0.25)], copper, 8, math.pi / 8.0)
    m.block(-64.0, -24.2, BASE, 8.5, 7.5, -BASE + 11.0, dark_st)

    # =========================================================================
    # 6. MID-1944 UNFINISHED NAVE END (X >= +47.2 m: temporary wartime brick wall!)
    # =========================================================================
    # Wartime temporary closing bulkhead across the open west arch of the Central Space
    m.block(47.6, YC, BASE, 1.8, 28.8, -BASE + 36.8, brick)
    m.block(47.6, YC, 36.8, 1.8, 26.2, 8.2, brick, top=(1.8, 1.0))
    # External brick/timber bracing buttresses on the temporary closing wall
    if lod < 2:
        for by in (-15.5, -10.5, -5.5, -0.5, 4.5):
            m.block(49.1, by, 0.0, 1.6, 0.9, 26.0, dark_st, top=(0.5, 0.9))

    # Excavated 1944 nave foundation site (X in [+47.5, +88.0]: low sandstone plinths &
    # unfinished aisle-pier stubs — NO post-1948 nave walls or roofs!)
    m.block(67.5, YC, BASE, 40.0, 29.0, -BASE + 0.6, earth)
    # Low perimeter nave foundation wall stubs (z = 0.6 .. 3.2 m)
    for sy in (-1, 1):
        m.block(67.5, YC + sy * 13.6, 0.5, 39.0, 2.2, 2.4, dark_st)
    # Unfinished nave bay pier bases ready for 1948 resumption
    for px in (58.0, 71.0, 83.5):
        for sy in (-1, 1):
            m.block(px, YC + sy * 15.2, BASE, 2.6, 3.2, -BASE + 3.6, stone)
            m.block(px, YC + sy * 7.2, 0.5, 2.4, 2.4, 2.6, stone)


if __name__ == "__main__":
    export("liverpool-cathedral", SIZE, build, grade=(15.15, -5.7))
