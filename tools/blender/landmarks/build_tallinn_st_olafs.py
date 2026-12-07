"""St Olaf's Church (Oleviste kirik) — Tallinn, Estonia (spec 0010 R20a, baltics-1944).

Late Gothic triple-aisled limestone basilica and St Mary's Chapel (1512-1521)
with its soaring 123.7 m west tower and needle spire (tallest building in the
world 1549-1625 at 159 m; rebuilt to 123.7 m after lightning fires in 1625,
1820, and 1931; observation platform at 60 m with four corner green-copper
pinnacles).

Mid-1944 state: standing intact at 123.7 m (survived the 9 March 1944 Soviet
bombing that gutted St Nicholas Church). Plain architectural exterior only; no
post-1944 Soviet surveillance antennas.

OSM anchor: way/26889368 (Oleviste kirik) in estonia-261204.osm.pbf; area
2,428.1 m2, oriented envelope 69.348 x 46.412 m, long-edge bearing 66.9710 deg
(+X ENE toward polygonal choir apse, -X WSW west tower).

Height source: europe-30m-tiles-1944 (tile 52,8; H_centre = 26.54 m MSL, ring
range 22.58..28.84 m MSL). Deep -8.0 m stone footings, grounded at west tower
entrance (-28.0, +4.3).
"""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from landmark_mesh import export, material

SIZE = (69.348, 46.412)
BASE = -8.0


def make_materials():
    return {
        # Plastered off-white Estonian limestone west tower (muted so it never glares at noon)
        "tower_plaster": material("StOlafTowerPlaster", (0.48, 0.455, 0.405), 0.90),
        # Exposed weathered grey-buff limestone for nave, aisles, choir and buttresses
        "limestone": material("StOlafLimestone", (0.265, 0.25, 0.22), 0.94),
        "plinth": material("StOlafPlinth", (0.165, 0.155, 0.14), 0.96),
        "trim": material("StOlafTrim", (0.37, 0.35, 0.31), 0.90),
        # Verdigris green patinated copper (nave roof, pinnacles, spire bands, ridge turrets)
        "copper_green": material("StOlafCopperGreen", (0.11, 0.255, 0.205), 0.54, metallic=0.35),
        # Dark oxidized brown-patinated copper (main 1931 spire cladding & side aisle roofs)
        "copper_dark": material("StOlafCopperDark", (0.115, 0.095, 0.082), 0.58, metallic=0.38),
        "gold": material("StOlafGoldCross", (0.64, 0.48, 0.16), 0.32, metallic=0.80),
        "dark": material("StOlafWindow", (0.032, 0.036, 0.042), 0.80),
        "shutter": material("StOlafBelfryShutter", (0.09, 0.175, 0.145), 0.78),
    }


def add_cylinder_sharp(m, cx, cy, levels, mat, sides, *, phase=0.0, smooth=False):
    verts = []
    for zz, rr in levels:
        for i in range(sides):
            a = phase + math.tau * i / sides
            verts.append((cx + rr * math.cos(a), cy + rr * math.sin(a), zz))
    side_faces = []
    for k in range(len(levels) - 1):
        for i in range(sides):
            j = (i + 1) % sides
            side_faces.append((k * sides + i, k * sides + j,
                               (k + 1) * sides + j, (k + 1) * sides + i))
    st = len(m.verts)
    m.verts.extend(verts)
    m.add_faces(st, side_faces, mat, smooth=smooth)
    for idx, rev in ((0, True), (-1, False)):
        zz, rr = levels[idx]
        cap = [(cx + rr * math.cos(phase + math.tau * i / sides),
                cy + rr * math.sin(phase + math.tau * i / sides), zz) for i in range(sides)]
        m.add(cap, [tuple(reversed(range(sides))) if rev else tuple(range(sides))], mat)


def add_pitched_roof(m, cx, cy, z0, z1, length_x, width_y, mat, *, axis="x", hip_inset=0.0):
    hx, hy = length_x / 2.0, width_y / 2.0
    lo = [(cx - hx, cy - hy, z0), (cx + hx, cy - hy, z0),
          (cx + hx, cy + hy, z0), (cx - hx, cy + hy, z0)]
    if axis == "x":
        rx = max(0.15, hx - hip_inset)
        hi = [(cx - rx, cy - 0.15, z1), (cx + rx, cy - 0.15, z1),
              (cx + rx, cy + 0.15, z1), (cx - rx, cy + 0.15, z1)]
    else:
        ry = max(0.15, hy - hip_inset)
        hi = [(cx - 0.15, cy - ry, z1), (cx + 0.15, cy - ry, z1),
              (cx + 0.15, cy + ry, z1), (cx - 0.15, cy + ry, z1)]
    m.prism(lo, hi, mat)


def add_pointed_window(m, cx, cy, z0, w, h, nx, ny, mat, trim_mat=None):
    """Flat pointed Gothic window flush on an axis-aligned wall with normal (nx, ny)."""
    tx, ty = -ny, nx
    hw = w / 2.0
    spring = z0 + h * 0.68
    pts = [
        (cx - tx * hw, cy - ty * hw, z0),
        (cx + tx * hw, cy + ty * hw, z0),
        (cx + tx * hw, cy + ty * hw, spring),
        (cx + tx * hw * 0.55, cy + ty * hw * 0.55, z0 + h * 0.88),
        (cx, cy, z0 + h),
        (cx - tx * hw * 0.55, cy - ty * hw * 0.55, z0 + h * 0.88),
        (cx - tx * hw, cy - ty * hw, spring),
    ]
    ox, oy = nx * 0.14, ny * 0.14
    m.add([(x + ox, y + oy, z) for x, y, z in pts], [tuple(range(len(pts)))], mat)
    if trim_mat is not None:
        ox2, oy2 = nx * 0.07, ny * 0.07
        hw2 = hw + 0.28
        pts2 = [
            (cx - tx * hw2, cy - ty * hw2, z0 - 0.1),
            (cx + tx * hw2, cy + ty * hw2, z0 - 0.1),
            (cx + tx * hw2, cy + ty * hw2, spring),
            (cx, cy, z0 + h + 0.45),
            (cx - tx * hw2, cy - ty * hw2, spring),
        ]
        m.add([(x + ox2, y + oy2, z) for x, y, z in pts2], [tuple(range(len(pts2)))], trim_mat)


def add_ridge_turret(m, cx, cy, z0, h_shaft, h_spire, r, copper_mat, dark_mat, gold_mat, lod):
    segs = (8, 8, 6)[lod]
    add_cylinder_sharp(m, cx, cy, [(z0, r * 1.15), (z0 + h_shaft, r)], copper_mat, segs, phase=math.pi / 8)
    add_cylinder_sharp(m, cx, cy, [(z0 + h_shaft, r * 0.82), (z0 + h_shaft + 3.2, r * 0.82)], dark_mat, segs, phase=math.pi / 8)
    add_cylinder_sharp(m, cx, cy, [
        (z0 + h_shaft + 3.2, r * 1.15),
        (z0 + h_shaft + 3.2 + h_spire * 0.35, r * 0.65),
        (z0 + h_shaft + 3.2 + h_spire, 0.08),
    ], copper_mat, segs, phase=math.pi / 8)
    m.beam((cx, cy, z0 + h_shaft + 3.2 + h_spire), (cx, cy, z0 + h_shaft + 3.2 + h_spire + 1.4), 0.09, gold_mat, sides=4)


def build(m, lod):
    mats = make_materials()
    plaster = mats["tower_plaster"]
    stone = mats["limestone"]
    plinth = mats["plinth"]
    trim = mats["trim"]
    green = mats["copper_green"]
    dark_cu = mats["copper_dark"]
    gold = mats["gold"]
    dark = mats["dark"]
    shutter = mats["shutter"]

    # --- 1. Massive Square Plastered West Tower (x = -34.67..-20.2, y = -3.6..+12.2, z = 0..60.0 m) ---
    tx, ty = -27.45, +4.30
    tw, tl = 14.45, 15.80
    m.block(tx, ty, BASE, tw + 0.5, tl + 0.5, -BASE + 2.8, plinth)
    m.block(tx, ty, 2.8, tw, tl, 56.6, plaster)
    # Stone cornice & observation platform railing at 60 m
    m.block(tx, ty, 59.4, tw + 1.1, tl + 1.1, 0.9, trim)
    m.block(tx, ty, 60.3, tw + 0.5, tl + 0.5, 0.4, plinth)
    if lod < 2:
        # Dark iron gallery railing along all 4 sides at z = 60.5..61.8 m
        for sy in (-1, 1):
            m.block(tx, ty + sy * (tl / 2 + 0.35), 60.5, tw + 0.8, 0.14, 1.25, dark)
        for sx in (-1, 1):
            m.block(tx + sx * (tw / 2 + 0.35), ty, 60.5, 0.14, tl + 0.8, 1.25, dark)
        # Tall pointed Gothic west portal on -X face + north/south arched entries
        add_pointed_window(m, tx - tw / 2, ty, 0.2, 4.2, 15.5, -1, 0, dark, trim)
        add_pointed_window(m, tx, ty - tl / 2, 1.5, 3.0, 9.5, 0, -1, dark, trim)
        add_pointed_window(m, tx, ty + tl / 2, 1.5, 3.0, 9.5, 0, +1, dark, trim)
        # Paired mid-height lancets on West, South, North faces (z = 26..30.5 m)
        for off in (-2.5, +2.5):
            add_pointed_window(m, tx - tw / 2, ty + off, 25.5, 1.4, 4.4, -1, 0, dark)
            add_pointed_window(m, tx + off, ty - tl / 2, 25.5, 1.4, 4.4, 0, -1, dark)
            add_pointed_window(m, tx + off, ty + tl / 2, 25.5, 1.4, 4.4, 0, +1, dark)
        # Characteristic upper belfry register: 4 green-shuttered pointed arches per face (z = 42.5..50.0 m)
        # plus 3 blind Gothic gable niches above (z = 51.5..57.5 m), matching July 2008 photo!
        for off in (-4.2, -1.4, +1.4, +4.2):
            add_pointed_window(m, tx - tw / 2, ty + off, 42.5, 1.85, 7.2, -1, 0, shutter, trim)
            add_pointed_window(m, tx + off, ty - tl / 2, 42.5, 1.85, 7.2, 0, -1, shutter, trim)
            add_pointed_window(m, tx + off, ty + tl / 2, 42.5, 1.85, 7.2, 0, +1, shutter, trim)
            add_pointed_window(m, tx + tw / 2, ty + off, 42.5, 1.85, 7.2, +1, 0, shutter, trim)
        if lod == 0:
            for off in (-3.8, 0.0, +3.8):
                add_pointed_window(m, tx - tw / 2, ty + off, 51.8, 2.2, 5.4, -1, 0, trim)
                add_pointed_window(m, tx + off, ty - tl / 2, 51.8, 2.2, 5.4, 0, -1, trim)
                add_pointed_window(m, tx + off, ty + tl / 2, 51.8, 2.2, 5.4, 0, +1, trim)

    # --- 2. Four Corner Green-Copper Octagonal Pinnacles (z = 60.3..71.0 m) ---
    for sx in (-1, 1):
        for sy in (-1, 1):
            px = tx + sx * (tw / 2 - 1.15)
            py = ty + sy * (tl / 2 - 1.15)
            add_cylinder_sharp(m, px, py, [
                (60.3, 1.15), (62.5, 0.95), (70.5, 0.08),
            ], green, (8, 6, 4)[lod], phase=math.pi / 8)
            m.beam((px, py, 70.4), (px, py, 71.8), 0.08, gold, sides=4)

    # --- 3. Soaring 123.7 m Octagonal Needle Spire (z = 60.3..123.7 m) ---
    # Built in distinct material bands matching the iconic oxidized brown + verdigris green copper spire!
    s_segs = (16, 10, 8)[lod]
    ph = math.pi / 8
    # Lower flared skirt (verdigris green base transitioning to dark brown copper, z = 60.3..69.0)
    add_cylinder_sharp(m, tx, ty, [
        (60.3, 6.75), (62.8, 5.65), (66.0, 4.75),
    ], green, s_segs, phase=ph)
    # Main lower-mid oxidized dark-copper octagonal spire (z = 66.0..92.5)
    add_cylinder_sharp(m, tx, ty, [
        (66.0, 4.75), (76.0, 3.65), (92.5, 2.38),
    ], dark_cu, s_segs, phase=ph)
    # Mid verdigris green patinated copper band (z = 92.5..100.5)
    add_cylinder_sharp(m, tx, ty, [
        (92.5, 2.38), (100.5, 1.76),
    ], green, s_segs, phase=ph)
    # Upper dark-copper taper (z = 100.5..111.5)
    add_cylinder_sharp(m, tx, ty, [
        (100.5, 1.76), (111.5, 0.95),
    ], dark_cu, s_segs, phase=ph)
    # Upper verdigris green needle tip (z = 111.5..121.0)
    add_cylinder_sharp(m, tx, ty, [
        (111.5, 0.95), (117.5, 0.48), (121.0, 0.16),
    ], green, s_segs, phase=ph)
    # Gilded orb and slender cross reaching 123.7 m!
    add_cylinder_sharp(m, tx, ty, [
        (120.8, 0.22), (121.3, 0.52), (121.8, 0.22), (123.7, 0.08),
    ], gold, (8, 6, 4)[lod])
    m.block(tx, ty, 122.6, 0.14, 1.15, 0.16, gold)
    # Four small triangular gable dormers around the spire base (z = 61..68 m)
    if lod < 2:
        for k in range(4):
            a = k * math.pi / 2.0
            ca, sa = math.cos(a), math.sin(a)
            dx, dy = tx + 5.2 * ca, ty + 5.2 * sa
            m.beam((dx, dy, 61.5), (tx + 4.3 * ca, ty + 4.3 * sa, 68.5), 1.8, green, depth=1.2, sides=4, end_width=0.25)

    # --- 4. High Central Gothic Nave (x = -20.5..+10.5, y = -3.6..+12.4) ---
    m.block(-5.0, +4.4, BASE, 31.0, 16.0, -BASE + 23.2, stone)
    m.block(-5.0, +4.4, 23.0, 31.6, 16.6, 0.6, trim)
    # Iconic steep verdigris green-copper central nave roof (z = 23.5..36.8 m)
    add_pitched_roof(m, -5.0, +4.4, 23.5, 36.8, 31.8, 16.8, green, axis="x", hip_inset=1.5)
    # Clerestory lancet windows above side aisles
    if lod < 2:
        for xw in (-16.0, -10.5, -5.0, +0.5, +6.0):
            add_pointed_window(m, xw, +12.4, 17.5, 1.8, 4.6, 0, +1, dark)
            add_pointed_window(m, xw, -3.6, 17.5, 1.8, 4.6, 0, -1, dark)

    # --- 5. Wide North and South Side Aisles + Buttresses (matching OSM exact notches) ---
    # North aisle: x = -30.5..+24.0, y = +12.2..+22.1
    m.block(-3.25, +17.15, BASE, 54.5, 9.9, -BASE + 16.2, stone)
    m.block(-3.25, +17.15, 16.0, 55.0, 10.3, 0.5, trim)
    add_pitched_roof(m, -3.25, +17.15, 16.4, 22.8, 55.2, 10.6, dark_cu, axis="x", hip_inset=3.0)
    # North stepped buttresses matching OSM notches at y = +23.2
    for xb in (-29.0, -20.7, -13.1, -5.5, +1.0, +9.7, +17.0, +23.5):
        m.block(xb, +22.55, BASE, 1.35, 1.45, -BASE + 15.2, stone, top=(1.1, 0.85))
    # South aisle: x = -30.3..+8.3, y = -14.1..-3.6
    m.block(-11.0, -8.85, BASE, 38.6, 10.5, -BASE + 16.2, stone)
    m.block(-11.0, -8.85, 16.0, 39.0, 10.9, 0.5, trim)
    add_pitched_roof(m, -11.0, -8.85, 16.4, 22.6, 39.2, 11.1, dark_cu, axis="x", hip_inset=2.5)
    # South stepped buttresses matching OSM notches at y = -15.2
    for xb in (-29.6, -21.4, -15.5, +1.3, +8.0):
        m.block(xb, -14.55, BASE, 1.35, 1.45, -BASE + 15.2, stone, top=(1.1, 0.85))
    # South porch / vestibule projecting to y = -23.2 at x = -4.6
    m.block(-4.6, -18.5, BASE, 8.6, 9.4, -BASE + 12.2, stone)
    add_pitched_roof(m, -4.6, -18.5, 12.2, 16.6, 9.0, 9.8, dark_cu, axis="y", hip_inset=1.5)

    # Tall pointed aisle windows between buttresses
    if lod < 2:
        for xw in (-25.0, -17.0, -9.3, -2.2, +5.3, +13.3, +20.2):
            add_pointed_window(m, xw, +22.1, 4.0, 2.2, 10.0, 0, +1, dark)
        for xw in (-25.5, -18.5, -11.5, +4.8):
            add_pointed_window(m, xw, -14.1, 4.0, 2.2, 10.0, 0, -1, dark)

    # --- 6. High East Choir & Polygonal Apse (x = +10.0..+34.6, y = -6.9..+13.0) ---
    m.block(+19.5, +3.05, BASE, 19.0, 19.9, -BASE + 22.4, stone)
    m.block(+19.5, +3.05, 22.2, 19.4, 20.3, 0.6, trim)
    add_pitched_roof(m, +19.5, +3.05, 22.7, 33.8, 19.6, 20.6, dark_cu, axis="x", hip_inset=3.0)
    # Polygonal eastern apse projection reaching x = +34.6 m
    add_cylinder_sharp(m, +27.5, +3.2, [(BASE, 7.6), (21.5, 7.4)], stone, (8, 8, 6)[lod], phase=math.pi / 8)
    add_cylinder_sharp(m, +27.5, +3.2, [(21.5, 7.8), (22.2, 7.8)], trim, (8, 8, 6)[lod], phase=math.pi / 8)
    add_cylinder_sharp(m, +27.5, +3.2, [(22.2, 7.7), (32.8, 0.35)], dark_cu, (8, 8, 6)[lod], phase=math.pi / 8)

    # --- 7. St Mary's Chapel (SE Late Gothic chapel, 1512-1521, x = +8.3..+25.9, y = -20.5..-6.9) ---
    m.block(+16.8, -13.6, BASE, 16.8, 13.4, -BASE + 16.8, stone)
    m.block(+16.8, -13.6, 16.6, 17.2, 13.8, 0.55, trim)
    add_pitched_roof(m, +16.8, -13.6, 17.1, 24.0, 17.4, 14.0, dark_cu, axis="x", hip_inset=4.0)
    # Buttresses along St Mary's Chapel south flank
    for xb in (+8.8, +14.7, +20.9, +25.4):
        m.block(xb, -20.1, BASE, 1.3, 1.3, -BASE + 15.8, stone, top=(1.0, 0.8))
    if lod < 2:
        for xw in (+11.8, +17.8, +23.2):
            add_pointed_window(m, xw, -20.3, 4.5, 2.0, 9.8, 0, -1, dark)

    # --- 8. Two Slender Green-Copper Ridge Turrets (nave east gable & St Mary's Chapel, per photo) ---
    add_ridge_turret(m, +9.5, +4.4, 34.5, 3.8, 11.5, 1.25, green, dark, gold, lod)
    add_ridge_turret(m, +23.5, -13.6, 22.5, 4.5, 14.5, 1.45, green, dark, gold, lod)


if __name__ == "__main__":
    export("tallinn-st-olafs", SIZE, build, grade=(-28.0, +4.3))
