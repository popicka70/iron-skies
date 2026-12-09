"""Kronborg Castle (Kronborg Slot), Helsingoer (spec 0010 R15, denmark-norway-1944).

King Frederick II's Northern European Renaissance fortress-palace (Hans Hendrik van
Paesschen & Anthonis van Obbergen, 1574-1585; restored after the 1629 fire under
Christian IV): four quadrangular Gotland-sandstone wings enclosing the central courtyard,
steep dark patinated-copper roofs with stepped Dutch-Renaissance sandstone dormers, the
massive flat-topped SW Cannon Tower (Kanontaarnet), NW octagonal spire tower, SE Baroque
corner tower, NE Lighthouse Tower (Fyrtaarnet), and the towering 62.0 m Trumpeter's Tower
(Trompetertaarnet) on the courtyard side of the South wing, surrounded by battered
red-brick and grass-topped star artillery bastions on the Oeresund headland.

Mid-1944 state: intact under German occupation. Plain exterior only (no flags/banners).

OSM anchor: relation/1588209 in the pinned Denmark extract (denmark-261204.osm.pbf),
3,836.6 m2 net castle quadrangle (6,723.3 m2 outer ring minus 2,886.7 m2 open central
courtyard), oriented envelope 82.742 x 81.286 m, +X bearing 351.9957 deg (+X NNW North
wing, -X SSE South wing, +Y WSW West wing, -Y ENE East wing facing the Oeresund).

Height source: europe-30m-tiles-1944 (Copernicus DEM GLO-30; H_centre = 16.92 m MSL over
the castle, dropping to 3..7 m MSL on the surrounding headland). Uses ground_fit = "max_skirt"
with deep -18.0 m battered red-brick star bastions descending cleanly into the headland.

Round 43C (wave 43C, model-only): the intact Renaissance castle gains a yellowish-ochre
Gotland-sandstone ashlar with tone bands, steep patinated verdigris-copper roofs with
standing seams and ridge cresting, stepped/scrolled Dutch-Renaissance gables and sandstone
dormers with volutes, recessed cross-mullioned windows in stone surrounds, a courtyard
portal with pediment and a tiered fountain in the cobbled courtyard, a richer flat-topped
Cannon Tower (27.6 m), a 62 m Trumpeter's Tower with a balustraded gallery, open lantern
columns and a gilded vane, corner-tower pinnacles, and star bastions with stone cordons,
embrasures, grassy ramparts and a ravelin descending to -18 m.  Footprint/centroid,
-max_skirt seating and all heights are unchanged.
"""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from landmark_mesh import export, material
from masonry import section

SIZE = (82.742, 81.286)
BASE = -18.0


def make_materials():
    return {
        # Yellowish-ochre Gotland sandstone (kronborg_1.jpg), darkened for noon sun.
        "sandstone": material("KronborgSandstone", (0.330, 0.275, 0.176), 0.89),
        "sandstone_light": material("KronborgAshlarCourse", (0.395, 0.335, 0.215), 0.88),
        "sandstone_dark": material("KronborgPlinth", (0.235, 0.205, 0.150), 0.92),
        "trim": material("KronborgTrim", (0.430, 0.375, 0.262), 0.86),
        # Steep patinated verdigris-copper roofs of the main castle wings.
        "roof": material("KronborgVerdigrisRoof", (0.125, 0.230, 0.192), 0.63, metallic=0.30),
        "roof_seam": material("KronborgRoofSeam", (0.082, 0.170, 0.140), 0.60, metallic=0.30),
        # Brighter verdigris-green Baroque copper spires.
        "spire": material("KronborgVerdigris", (0.135, 0.310, 0.238), 0.48, metallic=0.36),
        "bronze": material("KronborgBronze", (0.175, 0.128, 0.098), 0.50, metallic=0.40),
        "brick": material("KronborgBastionBrick", (0.150, 0.056, 0.036), 0.92),
        "brick_light": material("KronborgBastionBrickCourse", (0.185, 0.072, 0.046), 0.92),
        "cordon": material("KronborgBastionCordon", (0.285, 0.270, 0.235), 0.92),
        "turf": material("KronborgRampartTurf", (0.090, 0.140, 0.058), 0.96),
        "gold": material("KronborgGold", (0.700, 0.520, 0.150), 0.28, metallic=0.85),
        "glass": material("KronborgGlass", (0.040, 0.050, 0.070), 0.30),
        "water": material("KronborgFountainWater", (0.055, 0.085, 0.095), 0.18, metallic=0.15),
    }


def add_smooth_rot(m, cx, cy, levels, mat, sides=16, phase=0.0, smooth=True):
    verts = []
    for zz, rr in levels:
        for i in range(sides):
            a = phase + math.tau * i / sides
            verts.append((cx + rr * math.cos(a), cy + rr * math.sin(a), zz))
    caps = [tuple(reversed(range(sides))),
            tuple(range((len(levels) - 1) * sides, len(levels) * sides))]
    wall = []
    for k in range(len(levels) - 1):
        for i in range(sides):
            j = (i + 1) % sides
            wall.append((k * sides + i, k * sides + j,
                         (k + 1) * sides + j, (k + 1) * sides + i))
    st = len(m.verts)
    m.verts.extend(verts)
    m.add_faces(st, caps, mat, smooth=False)
    m.add_faces(st, wall, mat, smooth=smooth)


def add_window(m, x, y, nx, ny, z, w, h, mats, lod, *, cross=True, surround=True):
    """Recessed cross-mullioned window with a stone surround."""
    tx, ty = -ny, nx
    glass = mats["glass"]
    trim = mats["trim"]

    def box(u, v, zz, wu, wv, hh, mat):
        m.block(x + tx*u + nx*v, y + ty*u + ny*v, zz,
                abs(tx)*wu + abs(nx)*wv, abs(ty)*wu + abs(ny)*wv, hh, mat)

    box(0.0, -0.16, z, w, 0.26, h + 0.10, glass)
    if surround:
        for s in (-1.0, 1.0):
            box(s*(w*0.5 + 0.14), 0.05, z - 0.12, 0.30, 0.20, h + 0.24, trim)
        box(0.0, 0.05, z - 0.24, w + 0.58, 0.28, 0.22, trim)
        box(0.0, 0.05, z + h + 0.02, w + 0.58, 0.28, 0.22, trim)
    if cross:
        box(0.0, 0.015, z, 0.16, 0.26, h, trim)
        box(0.0, 0.015, z + h*0.52, w, 0.24, 0.13, trim)


def add_wing(m, cx, cy, sx, sy, wall_h, roof_h, mats, *, axis="y", hip=0.88, lod=0):
    stone = mats["sandstone"]
    light = mats["sandstone_light"]
    dark = mats["sandstone_dark"]
    trim = mats["trim"]
    roof = mats["roof"]
    seam = mats["roof_seam"]
    m.block(cx, cy, BASE, sx + 0.6, sy + 0.6, -BASE + 2.5, dark)
    m.block(cx, cy, 2.5, sx, sy, wall_h - 2.5, stone)
    # ashlar tone bands
    for z in (5.0, 8.0, 11.0, 14.0):
        m.block(cx, cy, z, sx + 0.06, sy + 0.06, 0.10, light)
    m.block(cx, cy, wall_h - 0.5, sx + 0.8, sy + 0.8, 0.85, trim)
    zr = wall_h + 0.35
    top = (sx * hip, max(0.7, sy * 0.08)) if axis == "x" else (max(0.7, sx * 0.08), sy * hip)
    m.block(cx, cy, zr, sx + 0.4, sy + 0.4, roof_h, roof, top=top)
    # standing seams and ridge cresting
    if lod < 2:
        if axis == "x":
            for i in range(7 if lod == 0 else 4):
                yy = cy - sy*0.40 + sy*0.80*i/(6 if lod == 0 else 3)
                m.beam((cx - sx*0.42, yy, zr + 0.15), (cx, yy, zr + roof_h - 0.25),
                       0.13, seam, depth=0.10)
                m.beam((cx + sx*0.42, yy, zr + 0.15), (cx, yy, zr + roof_h - 0.25),
                       0.13, seam, depth=0.10)
            for i in range(12 if lod == 0 else 6):
                xx = cx - sx*0.42 + sx*0.84*i/(11 if lod == 0 else 5)
                m.block(xx, cy, zr + roof_h - 0.10, 0.55, 0.65, 0.50, seam)
        else:
            for i in range(7 if lod == 0 else 4):
                xx = cx - sx*0.40 + sx*0.80*i/(6 if lod == 0 else 3)
                m.beam((xx, cy - sy*0.42, zr + 0.15), (xx, cy, zr + roof_h - 0.25),
                       0.13, seam, depth=0.10)
                m.beam((xx, cy + sy*0.42, zr + 0.15), (xx, cy, zr + roof_h - 0.25),
                       0.13, seam, depth=0.10)
            for i in range(12 if lod == 0 else 6):
                yy = cy - sy*0.42 + sy*0.84*i/(11 if lod == 0 else 5)
                m.block(cx, yy, zr + roof_h - 0.10, 0.65, 0.55, 0.50, seam)


def add_dormer(m, x, y, nx, ny, z_eave, mats, lod):
    """Stepped Dutch-Renaissance sandstone roof dormer with scroll volutes."""
    if lod == 2:
        return
    sand = mats["sandstone"]
    light = mats["sandstone_light"]
    trim = mats["trim"]
    roof = mats["roof"]
    glass = mats["glass"]
    sx_f = 1.7 if nx else 5.2
    sy_f = 1.7 if ny else 5.2
    m.block(x + nx * 0.4, y + ny * 0.4, z_eave, sx_f, sy_f, 4.4, sand)
    # Stepped gable crest
    m.block(x + nx * 0.4, y + ny * 0.4, z_eave + 4.4,
            sx_f if nx else 3.4, sy_f if ny else 3.4, 2.0, trim)
    m.block(x + nx * 0.4, y + ny * 0.4, z_eave + 6.4,
            sx_f if nx else 1.8, sy_f if ny else 1.8, 1.4, trim)
    # scroll volutes at the gable shoulders
    if lod == 0:
        for s in (-1.0, 1.0):
            bx = x + nx*0.4 + (0.0 if nx else s*2.4)
            by = y + ny*0.4 + (s*2.4 if nx else 0.0)
            m.block(bx, by, z_eave + 3.5, 0.65 if nx else 0.9,
                    0.9 if nx else 0.65, 0.9, trim)
            m.block(bx, by, z_eave + 4.3, 0.45 if nx else 0.55,
                    0.55 if nx else 0.45, 0.8, light)
    # Pitched dormer back roof tying into main roof slope
    bx, by = x - nx * 2.2, y - ny * 2.2
    m.block(bx, by, z_eave, 5.0 if nx else 4.8, 5.0 if ny else 4.8, 5.4, roof,
            top=(5.0 if nx else 0.5, 5.0 if ny else 0.5))
    m.block(x + nx * 1.25, y + ny * 1.25, z_eave + 1.0,
            0.22 if nx else 2.2, 0.22 if ny else 2.2, 2.6, glass)
    if lod == 0:
        # small pediment over the dormer light
        m.block(x + nx * 1.28, y + ny * 1.28, z_eave + 3.6,
                0.34 if nx else 2.7, 2.7 if nx else 0.34, 0.30, trim)


def add_windows(m, x, y, nx, ny, span, count, z_rows, mats, lod):
    if lod == 2:
        return
    tx, ty = -ny, nx
    use = count if lod == 0 else max(2, count // 2)
    step = span / max(1, use)
    for z0, h, w in z_rows:
        for i in range(use):
            u = -span / 2.0 + (i + 0.5) * step
            wx = x + tx * u + nx * 0.14
            wy = y + ty * u + ny * 0.14
            add_window(m, wx, wy, nx, ny, z0, w, h, mats, lod)


def add_trumpeters_tower(m, tx, ty, mats, lod):
    """62.0 m Trumpeter's Tower (Trompetertaarnet) on the courtyard side of the South wing."""
    sand = mats["sandstone"]
    sdark = mats["sandstone_dark"]
    trim = mats["trim"]
    spire = mats["spire"]
    gold = mats["gold"]
    glass = mats["glass"]
    n_s = (16, 12, 8)[lod]

    # Square-to-octagonal sandstone shaft (z = BASE..31.8 m)
    m.block(tx, ty, BASE, 9.2, 9.2, -BASE + 18.0, sdark)
    add_smooth_rot(m, tx, ty, [(18.0, 4.7), (31.2, 4.4)], sand, 8, math.pi / 8)
    add_smooth_rot(m, tx, ty, [(31.2, 5.1), (32.4, 5.1)], trim, 8, math.pi / 8)
    # string courses and a lower balustraded gallery
    add_smooth_rot(m, tx, ty, [(22.0, 4.75), (22.35, 4.85)], trim, 8, math.pi / 8)
    if lod < 2:
        add_smooth_rot(m, tx, ty, [(28.9, 4.9), (29.2, 5.5), (29.9, 5.5)], trim, 8, math.pi / 8)
        for k in range(12 if lod == 0 else 6):
            a = math.tau*k/(12 if lod == 0 else 6)
            m.block(tx + 5.35*math.cos(a), ty + 5.35*math.sin(a), 29.9, 0.30, 0.30, 0.75, trim)
        add_smooth_rot(m, tx, ty, [(30.65, 5.45), (30.9, 5.45)], trim, 8, math.pi / 8)
        for k in range(4):
            a = k * math.pi / 2.0
            m.block(tx + 4.55 * math.cos(a), ty + 4.55 * math.sin(a), 24.5,
                    0.28 if abs(math.cos(a)) > 0.5 else 1.5,
                    0.28 if abs(math.sin(a)) > 0.5 else 1.5, 4.2, glass)
            add_window(m, tx + 4.5*math.cos(a), ty + 4.5*math.sin(a),
                       math.cos(a), math.sin(a), 19.0, 1.3, 2.4, mats, lod,
                       cross=False, surround=False)

    # Lower Baroque bulbous green-copper dome (z = 32.4..39.2 m)
    add_smooth_rot(m, tx, ty, [
        (32.4, 4.5), (34.2, 4.8), (36.5, 4.1), (38.2, 3.0), (39.2, 2.5),
    ], spire, n_s)
    # Gilded crown collar + first open octagonal lantern (z = 39.2..47.0 m)
    add_smooth_rot(m, tx, ty, [(39.2, 2.9), (40.0, 2.9)], gold, n_s)
    add_smooth_rot(m, tx, ty, [(40.0, 1.9), (46.2, 1.8)], glass, n_s)
    for k in range(8 if lod == 0 else 4):
        a = math.tau * k / (8 if lod == 0 else 4)
        m.beam((tx + 2.45 * math.cos(a), ty + 2.45 * math.sin(a), 40.0),
               (tx + 2.35 * math.cos(a), ty + 2.35 * math.sin(a), 46.2), 0.34, spire, sides=4)
    add_smooth_rot(m, tx, ty, [(46.2, 2.8), (47.0, 2.8)], spire, n_s)

    # Second Baroque copper bulb + upper lantern + needle spire to exact 62.0 m!
    add_smooth_rot(m, tx, ty, [
        (47.0, 2.6), (48.4, 2.7), (50.0, 1.9), (51.2, 1.3),
    ], spire, n_s)
    add_smooth_rot(m, tx, ty, [(51.2, 1.35), (54.4, 1.15)], spire, n_s)
    add_smooth_rot(m, tx, ty, [(54.4, 1.5), (56.2, 0.9), (59.6, 0.18)], spire, n_s)
    add_smooth_rot(m, tx, ty, [(59.5, 0.42), (60.2, 0.42)], gold, 8)
    m.beam((tx, ty, 60.0), (tx, ty, 62.0), 0.16, gold, sides=6, end_width=0.06)
    if lod == 0:
        # gilded weather vane: arrow and pennant on the spire
        m.beam((tx - 0.55, ty, 61.35), (tx + 0.55, ty, 61.35), 0.10, gold, depth=0.06)
        m.add([(tx + 0.30, ty - 0.05, 61.35), (tx + 0.55, ty - 0.05, 61.35),
               (tx + 0.50, ty, 61.75), (tx + 0.30, ty, 61.55)],
              [(0, 1, 2, 3)], gold)


def add_nw_spire_tower(m, tx, ty, mats, lod):
    """49.0 m NW Octagonal Sandstone & Green-Copper Spire Tower (kronborg_1.jpg left)."""
    sand = mats["sandstone"]
    light = mats["sandstone_light"]
    trim = mats["trim"]
    spire = mats["spire"]
    gold = mats["gold"]
    glass = mats["glass"]
    n_s = (16, 12, 8)[lod]

    add_smooth_rot(m, tx, ty, [(BASE, 6.2), (4.0, 6.2)], mats["sandstone_dark"], 8, math.pi / 8)
    add_smooth_rot(m, tx, ty, [(4.0, 5.8), (27.5, 5.5)], sand, 8, math.pi / 8)
    # Stone string courses & projecting Renaissance balustrade gallery (z = 27.5..31.8 m)
    add_smooth_rot(m, tx, ty, [(15.5, 6.0), (16.2, 6.0)], trim, 8, math.pi / 8)
    add_smooth_rot(m, tx, ty, [(27.5, 6.3), (28.6, 6.3), (28.6, 5.6), (31.8, 5.4)], trim, 8, math.pi / 8)
    if lod < 2:
        for k in range(12 if lod == 0 else 6):
            a = math.tau * k / (12 if lod == 0 else 6)
            m.block(tx + 5.85 * math.cos(a), ty + 5.85 * math.sin(a), 28.6,
                    0.28, 0.28, 0.75, trim)
        for k in range(8 if lod == 0 else 4):
            a = math.tau * k / (8 if lod == 0 else 4)
            for wz in (18.5, 23.0):
                m.block(tx + 5.7 * math.cos(a), ty + 5.7 * math.sin(a), wz,
                        0.28 if abs(math.cos(a)) > 0.5 else 1.4,
                        0.28 if abs(math.sin(a)) > 0.5 else 1.4, 2.8, glass)
    # Bulbous green-copper dome + golden finial spheres + lantern & spire (31.8..49.0 m)
    add_smooth_rot(m, tx, ty, [
        (31.8, 5.2), (33.5, 5.0), (35.5, 3.8), (37.2, 2.6),
    ], spire, n_s)
    add_smooth_rot(m, tx, ty, [(37.2, 2.9), (38.0, 2.9)], gold, n_s)
    add_smooth_rot(m, tx, ty, [(38.0, 2.1), (42.8, 1.9)], spire, n_s)
    add_smooth_rot(m, tx, ty, [(42.8, 2.3), (44.8, 1.1), (47.4, 0.2)], spire, n_s)
    m.beam((tx, ty, 47.2), (tx, ty, 49.0), 0.16, gold, sides=6, end_width=0.06)
    if lod == 0:
        for k in range(8):
            a = math.tau*k/8.0
            m.block(tx + 5.55*math.cos(a), ty + 5.55*math.sin(a), 26.9,
                    0.6, 0.6, 0.5, light)


def add_east_corner_tower(m, tx, ty, h_total, cap_mat, mats, lod):
    """SE Baroque bronze-capped tower (39.5 m) and NE Lighthouse Tower (42.0 m)."""
    sand = mats["sandstone"]
    light = mats["sandstone_light"]
    trim = mats["trim"]
    gold = mats["gold"]
    n_s = (12, 8, 6)[lod]

    add_smooth_rot(m, tx, ty, [(BASE, 5.0), (4.0, 5.0)], mats["sandstone_dark"], 8, math.pi / 8)
    add_smooth_rot(m, tx, ty, [(4.0, 4.6), (27.5, 4.3)], sand, 8, math.pi / 8)
    add_smooth_rot(m, tx, ty, [(15.0, 4.65), (15.3, 4.72)], trim, 8, math.pi / 8)
    add_smooth_rot(m, tx, ty, [(27.5, 5.0), (28.8, 5.0)], trim, 8, math.pi / 8)
    if lod < 2:
        for k in range(10 if lod == 0 else 5):
            a = math.tau*k/(10 if lod == 0 else 5)
            m.block(tx + 4.8*math.cos(a), ty + 4.8*math.sin(a), 18.0,
                    0.30 if abs(math.cos(a)) > 0.5 else 1.2,
                    0.30 if abs(math.sin(a)) > 0.5 else 1.2, 3.0, mats["glass"])
        for k in range(10 if lod == 0 else 5):
            a = math.tau*k/(10 if lod == 0 else 5)
            m.block(tx + 4.4*math.cos(a), ty + 4.4*math.sin(a), 28.8,
                    0.26, 0.26, 0.72, trim)
    # Upper lantern & Baroque dome/spire
    add_smooth_rot(m, tx, ty, [(28.8, 3.2), (33.5, 2.9)], trim, n_s)
    add_smooth_rot(m, tx, ty, [
        (33.5, 3.3), (35.0, 2.8), (h_total - 2.0, 0.35),
    ], cap_mat, n_s)
    m.beam((tx, ty, h_total - 2.2), (tx, ty, h_total), 0.16, gold, sides=6, end_width=0.06)
    if lod == 0:
        for k in range(8):
            a = math.tau*k/8.0
            m.block(tx + 4.05*math.cos(a), ty + 4.05*math.sin(a), 26.0,
                    0.55, 0.55, 0.45, light)


def add_star_bastions(m, mats, lod):
    """Battered red-brick & earthen turf star-fortress bastions wrapping Kronborg on the Oeresund.

    Sits cleanly below the 16.92 m MSL castle courtyard datum (z = -2.2..-18.0 m) so the
    inner castle sits unburied while the bastions descend deep into the 3..7 m headland.
    """
    brick = mats["brick"]
    brick_light = mats["brick_light"]
    cordon = mats["cordon"]
    turf = mats["turf"]

    z_bot = BASE
    z_wall = -2.4
    z_turf = -0.3
    # 1. Main battered brick scarp base (-54..+54 x -53..+53)
    m.block(0.0, 0.0, z_bot, 114.0, 112.0, z_wall - z_bot, brick, top=(108.0, 106.0))

    def width_at(z):
        f = (z - z_bot) / (z_wall - z_bot)
        return 114.0 + (108.0 - 114.0) * f, 112.0 + (106.0 - 112.0) * f

    # stone cordon bands wrapping the battered brick scarp
    for z in (-15.5, -11.5, -7.5, -4.0):
        ww, ll = width_at(z)
        m.block(0.0, 0.0, z, ww + 0.18, ll + 0.18, 0.42, cordon)
        wl, lll = width_at(z + 0.55)
        m.block(0.0, 0.0, z + 0.5, wl + 0.05, lll + 0.05, 0.30, brick_light)
    # dark embrasures/loopholes along the scarp faces
    if lod < 2:
        n_step = 12 if lod == 0 else 6
        for k in range(n_step):
            x = -48.0 + k * 96.0 / n_step
            for sy in (-1.0, 1.0):
                ww, ll = width_at(-13.0)
                m.block(x, sy * (ll*0.5 + 0.10), -13.2, 0.55, 0.22, 0.9,
                        mats["sandstone_dark"])
                m.block(x, sy * (ll*0.5 + 0.12), -12.95, 0.85, 0.16, 0.14, cordon)
            for sx in (-1.0, 1.0):
                ww, ll = width_at(-7.0)
                m.block(sx * (ww*0.5 + 0.10), x*0.78, -7.2, 0.22, 0.55, 0.9,
                        mats["sandstone_dark"])
    # Sloped green turf rampart rim along all 4 sides around the castle (keeps courtyard at z=0 open!)
    for sx, sy, wx, wy in (
        (0.0, -47.0, 108.0, 12.0), (0.0, 47.0, 108.0, 12.0),
        (-47.5, 0.0, 13.0, 82.0), (47.5, 0.0, 13.0, 82.0),
    ):
        m.block(sx, sy, z_wall, wx, wy, z_turf - z_wall, turf, top=(wx * 0.92, wy * 0.80))
    # stone retaining edge between the turf and the brick scarp
    for sx, sy, wx, wy in (
        (0.0, -52.4, 108.0, 0.9), (0.0, 52.4, 108.0, 0.9),
        (-52.4, 0.0, 0.9, 82.0), (52.4, 0.0, 0.9, 82.0),
    ):
        m.block(sx, sy, z_wall - 0.2, wx, wy, 1.1, cordon)

    # 2. Four sharp projecting angular artillery bastions at the 4 corners
    for sx in (-1, 1):
        for sy in (-1, 1):
            pts = [
                (sx * 40.0, sy * 40.0),
                (sx * 64.0, sy * 38.0),
                (sx * 74.0, sy * 72.0),
                (sx * 38.0, sy * 64.0),
            ]
            if sx * sy < 0:
                pts.reverse()
            cx_b = sum(p[0] for p in pts) / 4.0
            cy_b = sum(p[1] for p in pts) / 4.0
            low = [(p[0] + (p[0] - cx_b) * 0.14, p[1] + (p[1] - cy_b) * 0.14, z_bot) for p in pts]
            mid = [(p[0], p[1], z_wall) for p in pts]
            top = [(cx_b + (p[0] - cx_b) * 0.78, cy_b + (p[1] - cy_b) * 0.78, z_turf) for p in pts]
            m.prism(low, mid, brick)
            m.prism(mid, top, turf)
            if lod < 2:
                # battered stone cordon rings and gun embrasures on the bastion face
                for fz in (0.28, 0.55, 0.80):
                    ring = [(p[0] + (p[0]-cx_b)*(0.14*(1-fz)),
                             p[1] + (p[1]-cy_b)*(0.14*(1-fz)), z_bot + (z_wall-z_bot)*fz)
                            for p in pts]
                    ring2 = [(cx_b + (x-cx_b)*1.008, cy_b + (y-cy_b)*1.008, z + 0.42)
                             for x, y, z in ring]
                    m.prism(ring, ring2, cordon)
                for k in range(3):
                    f = (k + 0.5) / 3.0
                    px = pts[1][0] + (pts[2][0]-pts[1][0]) * f
                    py = pts[1][1] + (pts[2][1]-pts[1][1]) * f
                    m.block(px, py, -12.0, 0.7, 0.7, 1.0, mats["sandstone_dark"])

    # 3. Ravelin: low turf-topped outwork in front of the SSE curtain.
    rav = [(-18.0, -70.0), (0.0, -55.0), (18.0, -70.0)]
    m.prism([(x, y, z_bot) for x, y in rav], [(x, y, -3.0) for x, y in rav], brick)
    m.prism([(x, y, -3.0) for x, y in rav],
            [(x*0.88, y - 2.0, z_turf) for x, y in rav], turf)
    if lod == 0:
        # cordoned ravelin face and a small guard step
        m.block(0.0, -65.5, -9.0, 26.0, 0.6, 0.5, cordon)
        m.block(-6.0, -62.0, z_turf - 1.4, 4.0, 1.2, 1.4, cordon)


def build(m, lod):
    mats = make_materials()
    sand = mats["sandstone"]
    sdark = mats["sandstone_dark"]
    trim = mats["trim"]
    glass = mats["glass"]

    # =========================================================================
    # 1. FOUR QUADRANGULAR RENAISSANCE SANDSTONE WINGS (relation/1588209)
    # =========================================================================
    # South Wing (-X: x = -41.35..-22.47, y = -40.64..+40.64, ballroom & chapel)
    add_wing(m, -31.9, 0.0, 18.9, 81.3, 17.5, 9.3, mats, axis="y", hip=0.90, lod=lod)
    # West Wing (+Y: x = -41.37..+41.35, y = +24.12..+40.64, royal apartments)
    add_wing(m, 0.0, 32.4, 82.7, 16.5, 17.5, 9.3, mats, axis="x", hip=0.90, lod=lod)
    # North Wing (+X: x = +29.65..+41.37, y = -40.64..+40.64)
    add_wing(m, 35.5, 0.0, 11.7, 81.3, 17.0, 8.5, mats, axis="y", hip=0.90, lod=lod)
    # East Wing (-Y, facing Oeresund: x = -41.34..+41.37, y = -40.64..-33.03)
    add_wing(m, 0.0, -36.8, 82.7, 7.6, 14.5, 5.8, mats, axis="x", hip=0.92, lod=lod)

    # Ornate Dutch-Renaissance stepped sandstone dormers along the main roof faces!
    for dy in (-22.0, -2.0, 16.0):
        add_dormer(m, -41.2, dy, -1, 0, 17.6, mats, lod)
    for dx in (-16.0, 2.0, 18.0):
        add_dormer(m, dx, 40.5, 0, 1, 17.6, mats, lod)
    for dy in (-18.0, 4.0, 20.0):
        add_dormer(m, 41.2, dy, 1, 0, 17.1, mats, lod)
    add_dormer(m, 0.0, -40.5, 0, -1, 14.6, mats, lod)

    # Stepped/scrolled Dutch gables on the main outer facades
    if lod < 2:
        for gy, hh in ((-31.0, 5.4), (27.0, 5.4)):
            m.block(-41.3, gy, 17.5, 1.0, 6.6, hh, trim, top=(0.8, 3.2))
            m.block(-41.3, gy, 17.5 + hh, 0.8, 2.6, 2.2, trim)
        for gx in (-22.0, 22.0):
            m.block(gx, 40.5, 17.5, 6.6, 1.0, 5.0, trim, top=(3.2, 0.8))
            m.block(gx, 40.5, 22.5, 2.6, 0.8, 2.0, trim)
        m.block(41.3, 0.0, 17.0, 1.0, 6.6, 4.6, trim, top=(0.8, 3.0))

    # Facade windows (outer + inner courtyard)
    z_out = [(5.2, 3.2, 1.8), (11.2, 3.6, 1.9)]
    add_windows(m, -41.35, -3.0, -1, 0, 56.0, 11, z_out, mats, lod)
    add_windows(m, 0.0, 40.64, 0, 1, 56.0, 11, z_out, mats, lod)
    add_windows(m, 41.37, 0.0, 1, 0, 58.0, 11, z_out, mats, lod)
    add_windows(m, 0.0, -40.64, 0, -1, 58.0, 11, [(5.0, 2.8, 1.6), (9.8, 2.8, 1.6)], mats, lod)
    # Inner courtyard faces
    add_windows(m, -22.47, -4.5, 1, 0, 44.0, 8, z_out, mats, lod)
    add_windows(m, 3.5, 24.12, 0, -1, 44.0, 8, z_out, mats, lod)
    add_windows(m, 29.65, -4.5, -1, 0, 44.0, 8, z_out, mats, lod)
    add_windows(m, 3.5, -33.03, 0, 1, 44.0, 8, [(5.0, 2.8, 1.6), (9.8, 2.8, 1.6)], mats, lod)

    # =========================================================================
    # 2. ALL SIX SIGNATURE TOWERS & SPIRES
    # =========================================================================
    # 2a. SW Corner: Massive flat-topped Square Cannon Tower (Kanontaarnet, 27.6 m)
    m.block(-34.2, 33.4, BASE, 15.8, 15.8, -BASE + 4.0, sdark)
    m.block(-34.2, 33.4, 4.0, 15.4, 15.4, 22.4, sand)
    # coursing, embrasures, corbelled parapet
    for z in (8.0, 12.0, 16.0, 20.0, 24.0):
        m.block(-34.2, 33.4, z, 15.46, 15.46, 0.12, mats["sandstone_light"])
    if lod < 2:
        for fz in (6.5, 12.5):
            for s in (-1.0, 1.0):
                m.block(-34.2 + s*7.75, 33.4, fz, 0.14, 2.2, 1.4, mats["glass"])
                m.block(-34.2, 33.4 + s*7.75, fz, 2.2, 0.14, 1.4, mats["glass"])
        for k in range(8):
            a = math.tau*k/8.0
            m.block(-34.2 + 7.5*math.cos(a), 33.4 + 7.5*math.sin(a), 26.4,
                    1.0, 1.0, 0.6, trim)
    m.block(-34.2, 33.4, 26.4, 16.4, 16.4, 1.2, trim)
    if lod == 0:
        # cannon embrasure row and a gilded weathervane stub
        for k in range(4):
            m.block(-41.4, 33.4 - 5.0 + k*3.4, 25.4, 0.4, 1.4, 1.2, mats["sandstone_dark"])
        m.beam((-34.2, 33.4, 27.6), (-34.2, 33.4, 29.2), 0.12, mats["gold"], sides=4)
    # Recessed weathered stone courtyard paving inside the quadrangle (hides brick bastion slab below)
    m.block(3.5, -4.5, -2.6, 54.0, 58.0, 2.75, sdark)
    # cobbled courtyard pattern and fountain court
    if lod < 2:
        for k in range(6):
            m.block(3.5, -24.0 + k*8.0, 0.16, 50.0, 0.28, 0.10, mats["sandstone_dark"])
            m.block(-12.0 + k*7.0, -4.5, 0.16, 0.28, 54.0, 0.10, mats["sandstone_dark"])
        # tiered fountain at the courtyard centre
        fx, fy = 3.5, -4.5
        section(m, fx, fy, [(0.2, 3.0), (0.55, 3.0), (0.55, 2.7), (1.2, 2.7)], trim, 12)
        section(m, fx, fy, [(1.2, 0.7), (1.5, 0.55), (1.5, 1.6), (2.3, 1.5)], trim, 12)
        section(m, fx, fy, [(2.3, 2.4), (2.55, 2.35), (2.55, 2.2), (2.8, 2.2)], trim, 12)
        m.block(fx, fy, 2.2, 0.9, 0.9, 1.2, trim)
        if lod == 0:
            section(m, fx, fy, [(0.56, 2.55), (0.60, 2.55)], mats["water"], 12)
            section(m, fx, fy, [(1.56, 1.30), (1.60, 1.30)], mats["water"], 12)
            m.beam((fx, fy, 3.4), (fx, fy, 4.3), 0.16, mats["gold"], sides=6)

    # 2b. NW Corner: Tall Octagonal Spire Tower (49.0 m)
    add_nw_spire_tower(m, 35.8, 35.0, mats, lod)

    # 2c. SE Corner: Octagonal Sandstone & Bronze Baroque Tower (39.5 m)
    add_east_corner_tower(m, -36.5, -36.5, 39.5, mats["bronze"], mats, lod)

    # 2d. NE Corner: Octagonal Lighthouse / Queen's Tower (Fyrtaarnet, 42.0 m)
    add_east_corner_tower(m, 36.8, -36.5, 42.0, mats["spire"], mats, lod)

    # 2e. South Courtyard: 62.0 m Trumpeter's Tower (Trompetertaarnet — OSM bump 1!)
    add_trumpeters_tower(m, -20.2, -1.5, mats, lod)

    # 2f. North Courtyard: Slender Stair Turret (34.5 m — OSM bump 2!)
    add_smooth_rot(m, 27.6, -19.5, [(BASE, 3.2), (24.5, 3.0)], sand, (10, 8, 6)[lod])
    add_smooth_rot(m, 27.6, -19.5, [(24.5, 3.4), (27.2, 2.8), (33.5, 0.25)], mats["spire"], (10, 8, 6)[lod])
    m.beam((27.6, -19.5, 33.4), (27.6, -19.5, 34.8), 0.14, mats["gold"], sides=4)

    # 2g. Courtyard portal in the South Wing inner face
    if lod < 2:
        px, py = -22.42, 3.0
        m.block(px + 0.06, py, 0.2, 0.36, 3.2, 4.6, mats["sandstone_dark"])
        m.block(px + 0.10, py, 0.0, 0.30, 4.0, 0.5, trim)
        for s in (-1.0, 1.0):
            m.block(px + 0.10, py + s*1.9, 0.2, 0.30, 0.5, 4.8, trim)
        m.block(px + 0.12, py, 4.9, 0.34, 4.6, 0.45, trim)
        # pediment above the portal
        m.add([(px + 0.28, py - 2.2, 5.35), (px + 0.28, py + 2.2, 5.35),
               (px + 0.52, py + 2.2, 5.35), (px + 0.52, py - 2.2, 5.35)], [(0, 1, 2, 3)], trim)
        m.block(px + 0.40, py, 5.35, 0.30, 4.4, 0.6, trim)
        m.block(px + 0.40, py, 5.95, 0.26, 2.6, 0.5, trim)

    # =========================================================================
    # 3. BATTERED RED-BRICK & TURF STAR-FORTRESS BASTIONS ON THE OERESUND
    # =========================================================================
    add_star_bastions(m, mats, lod)


if __name__ == "__main__":
    export("kronborg-castle", SIZE, build)
