"""Riga Cathedral (Rigas Doms) — Riga, Latvia (spec 0010 R20a, baltics-1944).

Largest medieval church in the Baltic states (founded 1211): Romanesque east
choir and transept, 14th-15th century Baltic Brick Gothic three-aisled
basilica with dark nave roof and red clay-tile side aisles, and the massive
red-brick west tower crowned by the 1776 Baroque dark-copper double cupola,
open colonnaded belfry lantern, clock dials, and gilded rooster weathervane
reaching 90.0 m.

Mid-1944 state: standing intact (survived both the 1941 and 1944 Riga battles
structurally unscathed, becoming the dominant surviving spire on Riga's skyline
after St Peter's spire burnt in June 1941). Plain architectural exterior only.

OSM anchor: way/45105364 (Rigas Doms) in latvia-261204.osm.pbf; oriented
envelope 90.388 x 46.203 m, long-edge bearing 77.8252 deg (+X ENE toward the
east choir apse, -X WSW toward the west tower).

Height source: europe-30m-tiles-1944 (tile 53,12; H0 = 10.87 m MSL, ring
range 8.15..14.67 m MSL). Deep -7.0 m footings, grounded at west entrance
(-44.0, -1.2).
"""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from landmark_mesh import export, material

SIZE = (90.388, 46.203)
BASE = -7.0
CY = -1.2  # Nave and west tower centerline inside way/45105364


def make_materials():
    return {
        # Deep Baltic crimson-brown red brick (linear RGB calibrated from in-game noon capture)
        "brick": material("RigaDomBrick", (0.195, 0.038, 0.019), 0.91),
        "brick_dark": material("RigaDomBrickDark", (0.125, 0.028, 0.015), 0.94),
        # Muted pale lime-plaster blind Gothic niches & window dressings
        "plaster": material("RigaDomNichePlaster", (0.38, 0.345, 0.285), 0.90),
        "plinth": material("RigaDomPlinth", (0.115, 0.10, 0.085), 0.95),
        # Dark oxidized copper / charcoal slate (central nave roof & Baroque cupolas)
        "copper_dark": material("RigaDomDarkCopper", (0.085, 0.090, 0.088), 0.56, metallic=0.40),
        # Verdigris green patinated copper (gallery cornice & lantern collar)
        "copper_green": material("RigaDomGreenCopper", (0.095, 0.235, 0.185), 0.54, metallic=0.35),
        # Red clay-tile side aisle roofs (per Brotze/historic views)
        "tile": material("RigaDomClayTile", (0.24, 0.052, 0.020), 0.84),
        "gold": material("RigaDomGold", (0.66, 0.50, 0.17), 0.30, metallic=0.82),
        "dark": material("RigaDomWindow", (0.032, 0.035, 0.042), 0.80),
    }


def add_revolved_smooth(m, cx, cy, profile, mat, sides, *, phase=0.0):
    """Smooth-shaded revolved cupola/dome with separate flat caps so rims never smear."""
    verts = []
    for zz, rr in profile:
        for i in range(sides):
            a = phase + math.tau * i / sides
            verts.append((cx + rr * math.cos(a), cy + rr * math.sin(a), zz))
    faces = []
    for k in range(len(profile) - 1):
        for i in range(sides):
            j = (i + 1) % sides
            faces.append((k * sides + i, k * sides + j,
                          (k + 1) * sides + j, (k + 1) * sides + i))
    st = len(m.verts)
    m.verts.extend(verts)
    m.add_faces(st, faces, mat, smooth=True)
    for idx, rev in ((0, True), (-1, False)):
        zz, rr = profile[idx]
        if rr > 0.04:
            cap = [(cx + rr * math.cos(phase + math.tau * i / sides),
                    cy + rr * math.sin(phase + math.tau * i / sides), zz) for i in range(sides)]
            m.add(cap, [tuple(reversed(range(sides))) if rev else tuple(range(sides))], mat)


def add_pitched_roof(m, cx, cy, z0, z1, lx, ly, mat, *, axis="x", hip_inset=0.0):
    hx, hy = lx / 2.0, ly / 2.0
    lo = [(cx - hx, cy - hy, z0), (cx + hx, cy - hy, z0),
          (cx + hx, cy + hy, z0), (cx - hx, cy + hy, z0)]
    if axis == "x":
        rx = max(0.2, hx - hip_inset)
        hi = [(cx - rx, cy - 0.16, z1), (cx + rx, cy - 0.16, z1),
              (cx + rx, cy + 0.16, z1), (cx - rx, cy + 0.16, z1)]
    else:
        ry = max(0.2, hy - hip_inset)
        hi = [(cx - 0.16, cy - ry, z1), (cx + 0.16, cy - ry, z1),
              (cx + 0.16, cy + ry, z1), (cx - 0.16, cy + ry, z1)]
    m.prism(lo, hi, mat)


def add_pointed_window(m, cx, cy, z0, w, h, nx, ny, mat, trim_mat=None):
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


def add_clock_dial(m, cx, cy, z, r, nx, ny, dark_mat, gold_mat, lod):
    tx, ty = -ny, nx
    n = 16 if lod == 0 else 10
    pts = [(cx + nx * 0.25 + tx * r * math.cos(math.tau * i / n),
            cy + ny * 0.25 + ty * r * math.sin(math.tau * i / n),
            z + r * math.sin(math.tau * i / n) * 0.0 + r * math.cos(0)) for i in range(n)]
    # Correct vertical circle in plane perpendicular to (nx, ny)
    pts = [(cx + nx * 0.22 + tx * r * math.cos(math.tau * i / n),
            cy + ny * 0.22 + ty * r * math.sin(math.tau * i / n),
            z + r * math.sin(math.tau * i / n)) for i in range(n)]
    # Wait: u = cos(a) along (tx, ty), v = sin(a) along Z!
    pts = [(cx + nx * 0.22 + tx * (r * math.cos(math.tau * i / n)),
            cy + ny * 0.22 + ty * (r * math.cos(math.tau * i / n)),
            z + r * math.sin(math.tau * i / n)) for i in range(n)]
    m.add(pts, [tuple(range(n))], dark_mat)
    # Gold ring & hands
    if lod == 0:
        for i in range(n):
            j = (i + 1) % n
            a, b = pts[i], pts[j]
            m.beam((a[0] + nx * 0.06, a[1] + ny * 0.06, a[2]),
                   (b[0] + nx * 0.06, b[1] + ny * 0.06, b[2]), 0.14, gold_mat, sides=4)
        c0 = (cx + nx * 0.30, cy + ny * 0.30, z)
        m.beam(c0, (c0[0], c0[1], z + r * 0.72), 0.13, gold_mat, sides=4)
        m.beam(c0, (c0[0] + tx * r * 0.55, c0[1] + ty * r * 0.55, z + r * 0.2), 0.13, gold_mat, sides=4)


def build(m, lod):
    mats = make_materials()
    brick = mats["brick"]
    brick_d = mats["brick_dark"]
    plaster = mats["plaster"]
    plinth = mats["plinth"]
    cu_dark = mats["copper_dark"]
    cu_green = mats["copper_green"]
    tile = mats["tile"]
    gold = mats["gold"]
    dark = mats["dark"]

    # --- 1. Massive Square Red-Brick West Tower (x = -45.0..-29.8, y = -9.0..+6.6, z = 0..46.0 m) ---
    tx, ty = -37.4, CY
    tw, tl = 15.2, 15.6
    m.block(tx, ty, BASE, tw + 0.6, tl + 0.6, -BASE + 2.8, plinth)
    m.block(tx, ty, 2.8, tw, tl, 42.8, brick)
    # Moulded brick stringcourses and green-patinated copper gallery balustrade at z = 45.6..47.4 m
    m.block(tx, ty, 26.5, tw + 0.5, tl + 0.5, 0.7, plaster)
    m.block(tx, ty, 36.5, tw + 0.5, tl + 0.5, 0.7, plaster)
    m.block(tx, ty, 45.4, tw + 1.0, tl + 1.0, 0.9, brick_d)
    m.block(tx, ty, 46.3, tw + 1.2, tl + 1.2, 1.35, cu_green)
    # Blind Gothic brick niches & belfry lancets on all 4 faces (per historic views)
    if lod < 2:
        add_pointed_window(m, tx - tw / 2, ty, 0.5, 4.4, 12.5, -1, 0, dark, plaster)
        for off in (-3.6, 0.0, +3.6):
            add_pointed_window(m, tx - tw / 2, ty + off, 28.0, 2.1, 7.2, -1, 0, plaster)
            add_pointed_window(m, tx + off, ty - tl / 2, 28.0, 2.1, 7.2, 0, -1, plaster)
            add_pointed_window(m, tx + off, ty + tl / 2, 28.0, 2.1, 7.2, 0, +1, plaster)
            add_pointed_window(m, tx - tw / 2, ty + off, 38.0, 2.0, 6.4, -1, 0, dark, plaster)
            add_pointed_window(m, tx + off, ty - tl / 2, 38.0, 2.0, 6.4, 0, -1, dark, plaster)
            add_pointed_window(m, tx + off, ty + tl / 2, 38.0, 2.0, 6.4, 0, +1, dark, plaster)
            add_pointed_window(m, tx + tw / 2, ty + off, 38.0, 2.0, 6.4, +1, 0, dark, plaster)

    # --- 2. 1776 Baroque Copper Tower Crown (z = 47.4..90.0 m, matching photo behind St Peter's!) ---
    segs = (24, 16, 10)[lod]
    # Lower bulbous dark-copper Baroque bell cupola (z = 47.4..61.8 m, smooth with no folding)
    lower_cup = [
        (47.4, 7.20), (49.2, 7.45), (51.5, 7.35), (54.2, 6.80),
        (56.8, 5.75), (59.2, 4.35), (61.0, 3.25), (61.8, 3.10),
    ]
    add_revolved_smooth(m, tx, ty, lower_cup, cu_dark, segs)
    # Four round black-and-gold clock dials at z = 53.0 m on N/S/E/W of the lower cupola
    if lod < 2:
        for nx, ny in ((-1, 0), (1, 0), (0, -1), (0, 1)):
            add_clock_dial(m, tx + nx * 6.95, ty + ny * 6.95, 53.2, 2.05, nx, ny, dark, gold, lod)
    # Verdigris-green cornice collar + open octagonal colonnaded belfry lantern (z = 61.8..70.4 m)
    add_revolved_smooth(m, tx, ty, [(61.6, 3.55), (62.8, 3.55)], cu_green, 8, phase=math.pi / 8)
    add_revolved_smooth(m, tx, ty, [(62.8, 1.85), (69.8, 1.85)], dark, 8, phase=math.pi / 8)
    for k in range(8):
        a = math.tau * k / 8.0 + math.pi / 8.0
        px, py = tx + 3.05 * math.cos(a), ty + 3.05 * math.sin(a)
        m.beam((px, py, 62.6), (px, py, 70.0), 0.56, cu_dark, sides=6)
    add_revolved_smooth(m, tx, ty, [(69.8, 3.60), (70.8, 3.60)], cu_dark, 8, phase=math.pi / 8)
    # Upper Baroque ogee/pear-shaped dark-copper dome (z = 70.8..82.0 m)
    upper_cup = [
        (70.8, 3.45), (72.2, 3.65), (74.2, 3.55), (76.2, 2.90),
        (78.0, 1.95), (79.8, 1.15), (81.4, 0.72), (82.4, 0.92),
        (83.6, 0.45), (87.4, 0.12),
    ]
    add_revolved_smooth(m, tx, ty, upper_cup, cu_dark, segs)
    # Gilded orb & Riga weathercock finial reaching 90.0 m
    add_revolved_smooth(m, tx, ty, [
        (87.2, 0.20), (87.8, 0.52), (88.4, 0.20), (89.9, 0.08),
    ], gold, (8, 6, 4)[lod])
    # Stylised weathercock profile at 89.2..90.0 m
    m.block(tx, ty, 89.35, 1.30, 0.16, 0.55, gold)

    # South-west corner vestibule wing flanking tower (x = -45.0..-29.5, y = -19.9..-9.0)
    m.block(-37.2, -14.45, BASE, 15.5, 10.9, -BASE + 16.5, brick)
    add_pitched_roof(m, -37.2, -14.45, 16.5, 22.8, 15.8, 11.2, tile, axis="x", hip_inset=2.0)

    # --- 3. High Central Brick Gothic Basilica Nave (x = -30.0..+27.5, y = -9.6..+7.2) ---
    m.block(-1.25, CY, BASE, 57.5, 16.8, -BASE + 24.4, brick)
    m.block(-1.25, CY, 24.1, 58.0, 17.3, 0.65, plaster)
    # Steep dark copper/slate central nave roof (z = 24.7..35.2 m, exact match to historic view!)
    add_pitched_roof(m, -1.25, CY, 24.7, 35.2, 58.2, 17.6, cu_dark, axis="x", hip_inset=1.2)
    if lod < 2:
        for xw in (-22.0, -14.0, -6.0, +2.0, +10.0, +18.0):
            m.block(xw, +7.28, 20.8, 2.2, 0.25, 2.2, dark)
            m.block(xw, -9.68, 20.8, 2.2, 0.25, 2.2, dark)

    # --- 4. Wide South and North Side Aisles & Chapels (red clay-tile roofs, per historic view!) ---
    # South aisle & side chapels (x = -30.0..+26.8, y = -22.8..-9.6)
    m.block(-1.6, -16.2, BASE, 56.8, 13.2, -BASE + 16.2, brick)
    m.block(-1.6, -16.2, 16.0, 57.2, 13.6, 0.5, plaster)
    add_pitched_roof(m, -1.6, -16.2, 16.4, 22.8, 57.4, 13.8, tile, axis="x", hip_inset=2.5)
    # North aisle & side chapels (x = -30.5..+27.0, y = +7.2..+20.8)
    m.block(-1.75, +14.0, BASE, 57.5, 13.6, -BASE + 16.2, brick)
    m.block(-1.75, +14.0, 16.0, 57.9, 14.0, 0.5, plaster)
    add_pitched_roof(m, -1.75, +14.0, 16.4, 22.8, 58.0, 14.2, tile, axis="x", hip_inset=3.0)

    # Tall pointed Gothic windows & stepped brick buttresses along both aisles
    for xb in (-26.5, -18.5, -10.5, -2.5, +5.5, +13.5, +21.5):
        m.block(xb, -23.0, BASE, 1.35, 1.4, -BASE + 15.6, brick_d, top=(1.1, 0.85))
        m.block(xb, +21.1, BASE, 1.35, 1.4, -BASE + 15.6, brick_d, top=(1.1, 0.85))
    if lod < 2:
        for xw in (-22.5, -14.5, -6.5, +1.5, +9.5, +17.5):
            add_pointed_window(m, xw, -22.8, 3.2, 2.8, 11.2, 0, -1, dark, plaster)
            add_pointed_window(m, xw, +20.8, 3.2, 2.8, 11.2, 0, +1, dark, plaster)

    # --- 5. Romanesque/Gothic Transept Gables (x = +14.0..+27.5, y = -22.8..+20.8) ---
    m.block(+20.75, CY, BASE, 13.5, 42.8, -BASE + 22.6, brick)
    add_pitched_roof(m, +20.75, CY, 22.6, 33.2, 13.8, 43.2, cu_dark, axis="y", hip_inset=0.8)
    # Baroque/stepped north & south transept brick gables
    for sy in (-1, 1):
        gy = CY + sy * 21.0
        m.block(+20.75, gy, 22.5, 12.6, 1.1, 10.6, brick, top=(2.4, 1.0))

    # --- 6. East Romanesque Choir & Semicircular Apse (x = +27.0..+45.2, y = -11.0..+8.0) ---
    m.block(+34.2, -1.5, BASE, 14.4, 18.8, -BASE + 21.8, brick)
    m.block(+34.2, -1.5, 21.5, 14.8, 19.2, 0.55, plaster)
    add_pitched_roof(m, +34.2, -1.5, 22.0, 31.4, 14.8, 19.4, cu_dark, axis="x", hip_inset=2.2)
    # East semicircular apse reaching x = +45.2 m
    ap_segs = (16, 10, 6)[lod]
    add_revolved_smooth(m, +39.0, -1.2, [(BASE, 6.2), (18.5, 6.0)], brick, ap_segs)
    add_revolved_smooth(m, +39.0, -1.2, [(18.5, 6.3), (19.1, 6.3)], plaster, ap_segs)
    add_revolved_smooth(m, +39.0, -1.2, [(19.1, 6.25), (25.2, 0.25)], cu_dark, ap_segs)
    if lod < 2:
        for ang in (-0.85, -0.30, +0.30, +0.85):
            ax, ay = 39.0 + 6.08 * math.cos(ang), -1.2 + 6.08 * math.sin(ang)
            m.beam((ax, ay, 6.5), (ax, ay, 14.5), 1.45, dark, depth=0.30, sides=4)


if __name__ == "__main__":
    export("riga-cathedral", SIZE, build, grade=(-44.0, CY))
