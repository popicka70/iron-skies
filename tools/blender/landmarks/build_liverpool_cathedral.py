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

Round 43C (wave 43C, model-only): the mid-1944 building gains fine Woolton
ashlar coursing and tone bands, stepped pier buttresses with weatherings and
crocketed pinnacles on the Choir, Transepts and Lady Chapel, deeply recessed
mullioned/traceried lancet bays with pointed heads, hood moulds and sills, an
enriched 101 m Vestey Tower (stepped belfry louvres, corner turret pinnacles,
pierced openwork parapet crown, string courses and blind arcading), verdigris
copper roofs with ridge cresting and standing seams, and quoin/dressed-stone
relief.  The northern Nave stays unbuilt behind the wartime brick bulkhead and
low foundation footings; the -11.0 m footings, Grade (15.15, -5.70) and all
masses/height envelopes are unchanged.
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
        "stone": material("WooltonRedSandstone", (0.198, 0.104, 0.064), 0.93),
        "stone_light": material("WooltonAshlarCourse", (0.232, 0.124, 0.077), 0.92),
        "stone_dark": material("WeatheredRedSandstone", (0.128, 0.070, 0.046), 0.95),
        "trim": material("DressedRedSandstone", (0.246, 0.139, 0.085), 0.90),
        "copper": material("PatinaCopperRoof", (0.115, 0.205, 0.168), 0.64, 0.32),
        "copper_dark": material("CopperRoofSeam", (0.082, 0.150, 0.122), 0.60, 0.30),
        "brick": material("WartimeTemporaryBrick", (0.168, 0.076, 0.046), 0.95),
        "earth": material("ConstructionSiteFloor", (0.125, 0.11, 0.095), 0.96),
        "glass": material("DarkCathedralGlass", (0.036, 0.042, 0.050), 0.38),
        "lead": material("WeatheredLead", (0.145, 0.150, 0.155), 0.66, 0.22),
    }


def add_coursing(m, cx, cy, width, length, z0, z1, step, mats, *, faces="xy"):
    """Thin ashlar tone bands proud of a box wall (no coplanar faces)."""
    for z in [z0 + step * i for i in range(1, int((z1 - z0) / step) + 1)]:
        if "y" in faces:
            m.block(cx, cy, z, width + 0.06, length + 0.06, 0.10, mats["stone_light"])
        else:
            m.block(cx, cy, z, width + 0.06, length + 0.06, 0.10, mats["stone_light"])


def add_pinnacle(m, x, y, z, w, h, mat, lod, crockets=True):
    m.block(x, y, z, w, w, h * 0.45, mat, top=(w * 0.78, w * 0.78))
    section(m, x, y, [(z + h * 0.45, w * 0.50), (z + h * 0.86, w * 0.16), (z + h, 0.05)],
            mat, (8, 6, 4)[lod], math.pi / 4.0)
    if lod == 0 and crockets:
        for i, (fz, ang) in enumerate(((0.55, 0.0), (0.68, math.pi/2),
                                       (0.79, math.pi), (0.88, 3*math.pi/2))):
            r = max(0.05, (w * 0.50) * (1.0 - fz / 0.95))
            m.block(x + r*math.cos(ang), y + r*math.sin(ang), z + h*fz,
                    w*0.20, w*0.20, h*0.10, mat)


def add_buttress(m, x, y, nx, ny, z0, z1, w, depth, mats, lod, *, pinnacle=6.0):
    """Stepped pier buttress with weathered set-backs and a pinnacle."""
    stone = mats["stone"]
    trim = mats["trim"]
    t = (-ny, nx)
    stages = ((0.0, 0.40, 1.0), (0.40, 0.72, 0.80), (0.72, 1.0, 0.62))
    for k, (f0, f1, fw) in enumerate(stages):
        za = z0 + (z1 - z0) * f0
        zb = z0 + (z1 - z0) * f1
        m.block(x + nx * depth * (f0+f1) * 0.5, y + ny * depth * (f0+f1) * 0.5,
                za, abs(t[0])*w*fw + abs(nx)*depth,
                abs(t[1])*w*fw + abs(ny)*depth, zb - za, stone)
        # weathered weathering course on each set-back
        m.block(x + nx * depth * (f1 + 0.06), y + ny * depth * (f1 + 0.06),
                zb - 0.16, abs(t[0])*(w*fw + 0.34) + abs(nx)*depth*1.15,
                abs(t[1])*(w*fw + 0.34) + abs(ny)*depth*1.15, 0.20, trim)
    if lod < 2 and pinnacle:
        px = x + nx * depth * 0.98
        py = y + ny * depth * 0.98
        add_pinnacle(m, px, py, z1 - 0.2, w * 0.62, pinnacle, trim, lod)


def add_lancet(m, ax, ay, nx, ny, z0, w, h, mats, lod, *,
               mullions=2, transom=True, sill=True, hood=True, head=0.85):
    """Deeply recessed pointed lancet with stone jambs, mullions and tracery."""
    glass = mats["glass"]
    trim = mats["trim"]
    stone = mats["stone"]
    tx, ty = -ny, nx

    def box(u, v, z, wu, wv, wh, mat):
        m.block(ax + tx*u + nx*v, ay + ty*u + ny*v, z, wu, wv, wh, mat)

    depth = 0.42
    # dark glazed recess, 0.05 m behind the wall face
    ww = abs(tx)*w + abs(nx)*depth
    wl = abs(ty)*w + abs(ny)*depth
    box(0.0, -depth*0.5 - 0.04, z0, ww, wl, h + head*0.55, glass)
    # pointed arched head (dark glazing framed by the stone hood)
    zh = z0 + h
    # stone jambs, proud of the wall, framing the deep reveal
    for s in (-1.0, 1.0):
        box(s * (w*0.5 + 0.16), 0.09, z0 - 0.15, 0.36, 0.30, h + 0.15, trim)
    if sill:
        box(0.0, 0.10, z0 - 0.34, w + 0.90, 0.50, 0.30, trim)
    # hood mould and sloped gable over the pointed head
    for s in (-1.0, 1.0):
        m.beam((ax + tx*(s*(w*0.5 + 0.42)) + nx*0.12,
                ay + ty*(s*(w*0.5 + 0.42)) + ny*0.12, zh - 0.10),
               (ax + nx*0.12, ay + ny*0.12, zh + head + 0.12),
               0.30, trim, depth=0.26)
    if hood:
        m.block(ax + nx*0.10, ay + ny*0.10, zh + head + 0.02,
                abs(tx)*(w + 1.0) + abs(nx)*0.28,
                abs(ty)*(w + 1.0) + abs(ny)*0.28, 0.22, trim)
    # mullions and transom stand proud inside the reveal
    for i in range(1, mullions + 1):
        u = -w*0.5 + w*i/(mullions + 1)
        box(u, 0.02, z0, 0.20, 0.34, h, trim)
    if transom:
        box(0.0, 0.02, z0 + h*0.45, w, 0.30, 0.16, trim)
    if lod == 0:
        # cusped tracery: a quatrefoil-ish ring of four small blocks in the head
        for k in range(4):
            a = math.tau*k/4.0 + math.pi/4.0
            u = 0.30*w*math.cos(a)
            z = z0 + h + head*0.42 + 0.20*math.sin(a)
            box(u, 0.03, z - 0.08, 0.20, 0.30, 0.18, trim)
        # inner order of the jamb
        for s in (-1.0, 1.0):
            box(s * (w*0.5 + 0.02), -0.16, z0, 0.18, 0.18, h*0.96, stone)


def build_vestey_tower(m, mats, lod):
    """Monumental 101 m square-to-octagonal Vestey Tower (X in [2.8, 27.5], Y in [-18.1, 6.7])."""
    stone = mats["stone"]
    stone_light = mats["stone_light"]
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

    # Ashlar coursing on the tower shaft and belfry stage.
    for z in (48.0, 52.0, 56.0, 60.0):
        m.block(tx, ty, z, w * 0.976 + 0.05, w * 0.976 + 0.05, 0.10, stone_light)
    for z in (64.0, 68.0, 72.0, 76.0, 80.0, 84.0, 87.5):
        m.block(tx, ty, z, w * 0.925 + 0.05, w * 0.925 + 0.05, 0.10, stone_light)
    # String courses at the main stages.
    for z, ww in ((44.0, w + 0.55), (61.4, w * 0.97), (89.4, w * 0.91)):
        m.block(tx, ty, z, ww, ww, 0.34, trim)

    # Corner pilasters on the four angles of the shaft.
    if lod < 2:
        for sx in (-1, 1):
            for sy in (-1, 1):
                m.block(tx + sx*12.15, ty + sy*12.15, 44.0, 1.0, 1.0, 46.0, trim)
                m.block(tx + sx*11.6, ty + sy*11.6, 62.0, 0.9, 0.9, 27.5, trim)

    # Blind lancet arcading on the lower tower stage (44 .. 59 m).
    if lod < 2:
        for fx, fy in ((-1, 0), (1, 0), (0, -1), (0, 1)):
            for off in (-7.0, -3.5, 0.0, 3.5, 7.0):
                ax = tx + fx*(w*0.5 + 0.03) + (0.0 if fx else off)
                ay = ty + fy*(w*0.5 + 0.03) + (off if fx else 0.0)
                m.block(ax, ay, 46.0, 0.10 if fx else 1.35, 1.35 if fx else 0.10,
                        9.5, dark_st)
                m.beam((ax - (0.0 if fx else 0.62), ay - (0.62 if fx else 0.0), 55.6),
                       (ax, ay, 56.4), 0.16, trim, depth=0.16)
                m.beam((ax, ay, 56.4),
                       (ax + (0.0 if fx else 0.62), ay + (0.62 if fx else 0.0), 55.6),
                       0.16, trim, depth=0.16)

    # Massive stepped corner octagonal buttress turrets rising past z = 91.5 m.
    for sx in (-1, 1):
        for sy in (-1, 1):
            cx = tx + sx * 10.6
            cy = ty + sy * 10.6
            m.block(cx, cy, 40.0, 4.6, 4.6, 47.0, dark_st, top=(3.8, 3.8))
            # stepped corner pilasters and weathering
            m.block(cx, cy, 84.0, 4.0, 4.0, 0.60, trim)
            add_pinnacle(m, cx, cy, 87.0, 3.4, 7.5, trim, lod)
            if lod == 0:
                m.block(cx, cy, 88.4, 2.2, 2.2, 3.0, trim)

    # Tall recessed triple-lancet louvered belfry windows on all 4 faces (z = 60 .. 87 m).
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
                # deep stone reveal jambs and hood
                for s in (-1.0, 1.0):
                    m.block(wx + (0.0 if is_x else s*1.45),
                            wy + (s*1.45 if is_x else 0.0), 60.6,
                            0.62 if is_x else 1.0,
                            1.0 if is_x else 0.62, 25.2, trim)
                # stepped louvre slats
                if lod == 0:
                    for z in (63.0 + 1.45*i for i in range(14)):
                        m.block(wx + face_x*0.30, wy + face_y*0.30, z,
                                0.28 if is_x else 2.15,
                                2.15 if is_x else 0.28, 0.20, trim)
                m.block(wx, wy, 59.9,
                        0.95 if is_x else 2.85,
                        2.85 if is_x else 0.95, 0.34, trim)

    # Tall sandstone piers separating the triple belfry lancets (LOD0)
    if lod == 0:
        for face_x, face_y in ((-1, 0), (1, 0), (0, -1), (0, 1)):
            is_x = face_x != 0
            for off_p in (-6.6, -2.2, 2.2, 6.6):
                px = tx + face_x * 11.55 + (0.0 if is_x else off_p)
                py = ty + face_y * 11.55 + (off_p if is_x else 0.0)
                m.block(px, py, 44.0,
                        1.1 if is_x else 1.25,
                        1.25 if is_x else 1.1,
                        46.0, trim)
                m.block(px, py, 60.0,
                        0.85 if is_x else 1.0,
                        1.0 if is_x else 0.85, 0.45, stone)

    # Iconic octagonal/chamfered upper lantern parapet crown (z = 90.0 .. 97.5 m)
    section(m, tx, ty, [(89.5, 11.6), (96.2, 11.2), (97.2, 11.6)], trim, 8, math.pi / 8.0)
    # Recessed dark lantern roof cap inside parapet
    section(m, tx, ty, [(95.5, 9.8), (96.2, 9.8)], mats["copper"], 8, math.pi / 8.0)

    # Openwork parapet crown: pierced arcade between the eight pinnacles.
    if lod < 2:
        for k in range(8):
            a0 = math.pi/8.0 + k*math.tau/8.0
            for j in range(3):
                a = a0 + (j - 1) * math.tau/32.0
                px = tx + 11.15 * math.cos(a)
                py = ty + 11.15 * math.sin(a)
                # alternating pier and open bay
                if j == 1:
                    m.block(px, py, 96.3, 0.42, 0.42, 0.9, trim)
                else:
                    m.block(px, py, 96.3, 0.36, 0.36, 1.5, trim)
                    m.block(px, py, 97.6, 0.55, 0.55, 0.26, trim)
            # pointed open head between the piers
            m.beam((tx + 10.9*math.cos(a0), ty + 10.9*math.sin(a0), 97.4),
                   (tx + 10.9*math.cos(a0 + math.tau/16), ty + 10.9*math.sin(a0 + math.tau/16), 97.9),
                   0.16, trim, depth=0.16)
            m.beam((tx + 10.9*math.cos(a0 + math.tau/16), ty + 10.9*math.sin(a0 + math.tau/16), 97.9),
                   (tx + 10.9*math.cos(a0 + math.tau/8), ty + 10.9*math.sin(a0 + math.tau/8), 97.4),
                   0.16, trim, depth=0.16)

    # Eight tall crown pinnacles reaching exactly 101.0 m + delicate merlons.
    for k in range(8):
        a = math.pi / 8.0 + k * math.tau / 8.0
        px = tx + 11.1 * math.cos(a)
        py = ty + 11.1 * math.sin(a)
        add_pinnacle(m, px, py, 95.6, 1.45, 5.4, trim, lod)
        if lod == 0:
            am = a + math.tau / 16.0
            m.block(tx + 10.7 * math.cos(am), ty + 10.7 * math.sin(am), 96.4,
                    1.8, 1.8, 1.6, trim)
            # small corner bartizans on the parapet
            m.block(tx + 11.35 * math.cos(a), ty + 11.35 * math.sin(a), 89.9,
                    0.8, 0.8, 2.4, stone)
            add_pinnacle(m, tx + 11.35 * math.cos(a), ty + 11.35 * math.sin(a),
                         92.3, 0.7, 1.6, trim, lod, crockets=False)


def build_transept_pair(m, x_center, mats, lod):
    """Pair of massive 37 m Gothic transept wings flanking the central space."""
    stone = mats["stone"]
    stone_light = mats["stone_light"]
    dark_st = mats["stone_dark"]
    trim = mats["trim"]
    copper = mats["copper"]
    copper_dark = mats["copper_dark"]
    glass = mats["glass"]

    # North/East (-Y: Y in [-35.8, -20.0]) and South/West (+Y: Y in [9.0, 25.6]) wings
    for y_center, sy in ((-27.9, -1), (17.3, 1)):
        m.block(x_center, y_center, BASE, 18.2, 16.4, -BASE + 34.5, stone)
        # ashlar coursing on the transept flanks
        for z in (10.0, 16.0, 22.0, 28.0, 32.0):
            m.block(x_center, y_center, z, 18.26, 16.46, 0.10, stone_light)
        # Steep gable roof running transversely (ridge along Y)
        m.block(x_center, y_center, 34.5, 17.6, 15.8, 4.8, copper, top=(1.2, 14.5))
        # Ridge cresting and standing seams
        if lod < 2:
            for k in range(9):
                yy = y_center - 6.6 + k*1.65
                m.block(x_center, yy, 39.3, 0.55, 0.55, 0.55, copper_dark)
            for sxx in (-8.2, -4.1, 0.0, 4.1, 8.2):
                m.beam((x_center + sxx, y_center - 7.6, 34.9),
                       (x_center + sxx*0.35, y_center, 39.3), 0.14, copper_dark, depth=0.10)
        # Outer gable end wall with tall Gothic lancet window
        fy = y_center + sy * 8.1
        m.block(x_center, fy - sy * 0.4, 34.5, 18.0, 1.2, 4.4, trim, top=(3.0, 1.2))
        if lod < 2:
            add_lancet(m, x_center, fy + sy*0.62, 0.0, sy, 10.0, 6.2, 22.0,
                       mats, lod, mullions=3, transom=True, head=1.35)
            # stepped gable shoulders and crockets
            for sgn in (-1.0, 1.0):
                m.block(x_center + sgn*6.8, fy - sy*0.4, 34.5, 2.8, 1.3, 1.6, stone)
        # Pair of corner staircase buttress turrets on outer transept corners
        for sx in (-1, 1):
            m.block(x_center + sx * 8.8, fy - sy * 0.6, BASE, 2.8, 2.8, -BASE + 38.5, dark_st)
            if lod < 2:
                add_pinnacle(m, x_center + sx * 8.8, fy - sy * 0.6, 38.5, 2.1, 4.5, trim, lod)
        # flanking stepped buttresses with pinnacles
        if lod == 0:
            for sx in (-1, 1):
                add_buttress(m, x_center + sx*8.3, y_center - sy*1.2, sx, 0.0,
                             BASE, 38.0, 1.6, 0.9, mats, lod, pinnacle=3.4)


def build(m, lod):
    mats = make_materials()
    stone = mats["stone"]
    stone_light = mats["stone_light"]
    dark_st = mats["stone_dark"]
    trim = mats["trim"]
    copper = mats["copper"]
    copper_dark = mats["copper_dark"]
    brick = mats["brick"]
    earth = mats["earth"]
    glass = mats["glass"]

    # =========================================================================
    # 1. COMPLETED CHOIR & CENTRAL SPACE (X in [-58.8, +47.2], Y in [-20.1, +9.0])
    # =========================================================================
    body_l = 47.2 - (-58.8)  # 106.0 m completed length in 1944!
    body_cx = 0.5 * (-58.8 + 47.2)  # -5.8 m
    m.block(body_cx, YC, BASE, body_l, 29.1, -BASE + 37.5, stone)
    # Pitched verdigris-copper main choir & central-space roof (z = 37.5 .. 46.2 m)
    m.block(body_cx, YC, 37.5, body_l - 0.6, 26.5, 8.7, copper, top=(body_l - 4.0, 0.8))
    # Ridge cresting along the main roof
    if lod < 2:
        for k in range(32 if lod == 0 else 16):
            x = -55.0 + k * (98.0 / (32 if lod == 0 else 16))
            m.block(x, YC, 46.05, 0.55, 0.62, 0.55, copper_dark)
        for sxx in (-46, -32, -18, -4, 10, 24, 38):
            m.beam((sxx, YC - 13.0, 37.8), (sxx, YC, 46.15), 0.15, copper_dark, depth=0.11)
            m.beam((sxx, YC + 13.0, 37.8), (sxx, YC, 46.15), 0.15, copper_dark, depth=0.11)
    # Stone crenellated roof parapets along both flanks
    for sy in (-1, 1):
        m.block(body_cx, YC + sy * 14.1, 37.2, body_l, 1.1, 2.2, trim)
        if lod < 2:
            for k in range(24 if lod == 0 else 12):
                x = -57.0 + k * (104.0 / (24 if lod == 0 else 12))
                m.block(x, YC + sy*14.1, 39.4, 1.3, 1.1, 0.55, trim)
    # Ashlar tone bands on the long flank walls
    for z in (8.0, 14.0, 20.0, 26.0, 32.0):
        m.block(body_cx, YC, z, body_l + 0.06, 29.16, 0.10, stone_light)

    # Heavy Choir buttresses & tall Gothic aisle windows along Choir (X in [-58, -16])
    choir_bays = (-54.6, -44.4, -34.2, -24.0, -15.0)
    for bx in choir_bays:
        for sy in (-1, 1):
            by = YC + sy * 15.8
            m.block(bx, by, BASE, 2.4, 3.6, -BASE + 38.2, dark_st, top=(2.0, 2.6))
            if lod < 2:
                add_pinnacle(m, bx, by - sy * 0.3, 38.2, 1.8, 4.8, trim, lod)
            if lod == 0:
                add_buttress(m, bx, YC + sy*14.55, 0.0, sy, BASE, 37.2, 2.0, 1.1,
                             mats, lod, pinnacle=4.2)
    if lod < 2:
        for wx in (-49.5, -39.3, -29.1, -19.5):
            for sy in (-1, 1):
                wy = YC + sy * 14.55
                add_lancet(m, wx, wy, 0.0, sy, 9.5, 5.0, 21.5, mats, lod,
                           mullions=2, transom=True, head=1.0)

    # Twin Eastern Choir Turrets (X=-55.1, Y=-16.5 & +5.3, h=51 m in OSM!)
    for ty_e in (-16.5, 5.3):
        m.block(-55.1, ty_e, BASE, 6.2, 6.2, -BASE + 46.0, dark_st, top=(5.4, 5.4))
        section(m, -55.1, ty_e, [(46.0, 2.7), (51.5, 0.25)], trim, (8, 6, 4)[lod])
        if lod == 0:
            for k in range(8):
                a = math.tau*k/8.0
                m.block(-55.1 + 3.0*math.cos(a), ty_e + 3.0*math.sin(a), 44.0,
                        0.8, 0.8, 2.2, trim)
        if lod < 2:
            for s in (-1.0, 1.0):
                m.block(-55.1, ty_e + s*2.4, 20.0, 0.5, 0.9, 14.0, dark_st)

    # East Choir Gable & Great East Window (at X = -58.8)
    m.block(-58.8, YC, 37.5, 1.8, 28.5, 8.8, stone, top=(1.8, 3.0))
    if lod < 2:
        add_lancet(m, -59.72, YC, -1.0, 0.0, 12.0, 9.5, 20.0, mats, lod,
                   mullions=3, transom=True, head=1.4)
        # gable shoulders and cross finial
        for sy in (-1.0, 1.0):
            m.block(-58.8, YC + sy*9.5, 37.5, 2.2, 3.0, 4.0, stone)

    # Low East Ambulatory / Vestries behind Choir (X in [-64, -58.8], h=14 m)
    m.block(-61.3, YC, BASE, 5.2, 29.0, -BASE + 14.0, dark_st)
    m.block(-68.9, -11.2, BASE, 10.2, 40.4, -BASE + 7.5, dark_st)
    if lod < 2:
        for sy in (-1.0, 1.0):
            m.block(-68.9, -11.2 + sy*20.2, 6.0, 10.2, 0.9, 2.0, trim)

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
        fy_p = py_p + sy * (pw * 0.5 + 0.02)
        if lod < 2:
            add_lancet(m, 15.2, fy_p, 0.0, sy, 0.5, 8.0, 12.0, mats, lod,
                       mullions=2, transom=False, head=1.2)
            m.block(15.2, fy_p - sy * 0.2, 20.5, 11.5, 1.4, 5.2, trim, top=(1.6, 1.4))
            for sgn in (-1.0, 1.0):
                m.block(15.2 + sgn*5.2, fy_p - sy*0.2, 20.5, 1.4, 1.4, 3.0, stone)

    # =========================================================================
    # 4. LADY CHAPEL (1910, SE wing X in [-91.5, -52.8], Y in [+8.9, +22.4], h=24 m)
    # =========================================================================
    m.block(-71.8, 15.6, BASE, 38.5, 13.5, -BASE + 19.5, stone)
    # Steep copper pitched roof + polygonal south apse end of Lady Chapel
    m.block(-71.8, 15.6, 19.5, 37.5, 12.8, 5.0, copper, top=(33.0, 0.6))
    section(m, -88.5, 15.6, [(BASE, 6.6), (19.5, 6.4)], stone, (8, 6, 4)[lod])
    section(m, -88.5, 15.6, [(19.5, 6.4), (24.4, 0.3)], copper, (8, 6, 4)[lod])
    # Ashlar bands and windows
    for z in (6.0, 11.0, 15.5):
        m.block(-71.8, 15.6, z, 38.56, 13.56, 0.10, stone_light)
    if lod < 2:
        for wx in (-84.0, -76.5, -69.0, -61.5):
            add_lancet(m, wx, 22.35, 0.0, 1.0, 5.5, 3.4, 11.5, mats, lod,
                       mullions=1, transom=True, head=0.8)
            add_lancet(m, wx, 8.85, 0.0, -1.0, 5.5, 3.4, 11.5, mats, lod,
                       mullions=1, transom=True, head=0.8)
    if lod == 0:
        add_buttress(m, -82.0, 22.32, 0.0, 1.0, BASE, 19.0, 1.6, 0.9, mats, lod, pinnacle=3.0)
        add_buttress(m, -68.0, 22.32, 0.0, 1.0, BASE, 19.0, 1.6, 0.9, mats, lod, pinnacle=3.0)
        # ridge cresting
        for k in range(10):
            m.block(-88.0 + k*3.4, 15.6, 24.35, 0.55, 0.60, 0.55, copper_dark)
    # Lady Chapel connecting porch (X in [-60.3, -52.8], Y in [22.4, 28.2])
    m.block(-56.5, 25.0, BASE, 7.5, 6.2, -BASE + 19.5, dark_st)

    # =========================================================================
    # 5. OCTAGONAL CHAPTER HOUSE (1924, NE X=-64.0, Y=-30.4, h=27 m)
    # =========================================================================
    section(m, -64.0, -30.4, [(BASE, 5.6), (17.5, 5.4)], stone, 8, math.pi / 8.0)
    section(m, -64.0, -30.4, [(17.5, 5.6), (27.2, 0.25)], copper, 8, math.pi / 8.0)
    m.block(-64.0, -24.2, BASE, 8.5, 7.5, -BASE + 11.0, dark_st)
    if lod == 0:
        for k in range(8):
            a = math.pi/8.0 + math.tau*k/8.0
            px, py = -64.0 + 5.7*math.cos(a), -30.4 + 5.7*math.sin(a)
            m.block(px, py, 6.0, 1.0, 1.0, 0.14, stone_light)
            m.block(px, py, 11.5, 1.0, 1.0, 0.14, stone_light)
        for k in range(8):
            a = math.pi/8.0 + math.tau*k/8.0
            m.block(-64.0 + 5.15*math.cos(a), -30.4 + 5.15*math.sin(a), 20.6,
                    0.5, 0.5, 0.5, copper_dark)

    # =========================================================================
    # 6. MID-1944 UNFINISHED NAVE END (X >= +47.2 m: temporary wartime brick wall!)
    # =========================================================================
    # Wartime temporary closing bulkhead across the open west arch of the Central Space
    m.block(47.6, YC, BASE, 1.8, 28.8, -BASE + 36.8, brick)
    m.block(47.6, YC, 36.8, 1.8, 26.2, 8.2, brick, top=(1.8, 1.0))
    # Temporary brick courses and steel/timber bracing
    if lod < 2:
        for z in (8.0, 14.0, 20.0, 26.0, 32.0):
            m.block(47.6, YC, z, 1.86, 28.0, 0.10, mats["stone_dark"])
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
    if lod == 0:
        # stacked pallets / stone-yard kerbs on the unbuilt plot
        for k in range(4):
            m.block(56.0 + k*7.5, YC + 3.5, 0.6, 3.0, 1.6, 0.7, stone_light)


if __name__ == "__main__":
    export("liverpool-cathedral", SIZE, build, grade=(15.15, -5.7))
