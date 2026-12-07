"""Frauenkirche Dresden, Saxony (spec 0010 R22, germany-central-1944).

George Baehr, 1726-1743 (Lutheran High Baroque Elbe sandstone; 50.02 x 41.96 m
footprint, 26.15 m diameter 'Steinerne Glocke' stone bell dome, four corner
stair towers, semicircular eastern choir apse, total height 91.23 m to the
gilded cross).

Mid-1944 state: standing completely intact (destroyed in the 13-15 February 1945
firestorm). Coloured as soot-darkened 18th-century Saxon Elbe sandstone per the
pre-war Dresden Elbe panorama photochrom (darkened charcoal-ochre / warm soot-
grey stone, not the pale honey sandstone of the 2005 reconstruction). Plain
architectural exterior only.

OSM anchor: way/23040893 in the pinned Saxony extract (sachsen-261201.osm.pbf),
1,828.4 m2 footprint, oriented envelope 51.570 x 44.087 m with +X bearing
90.0527 deg (+X east out the semicircular choir apse, -X west toward Neumarkt,
square church and Stone Bell dome centered at x = -3.6 m).

Height source: europe-30m-tiles-1944 (Copernicus DEM GLO-30; H0 = 118.26 m MSL,
local urban DSM span 13.86 m). Deep -14.0 m stone footings with no flat apron.
"""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from landmark_mesh import export, material
from masonry import section

SIZE = (51.570, 44.087)
BASE = -14.0
CX = -3.60  # Center of square body and Stone Bell dome inside way/23040893


def make_materials():
    return {
        # Soot-darkened 1944 Elbe sandstone (per pre-1945 photochroms & photos)
        "stone": material("DresdenSootStone", (0.33, 0.30, 0.25), 0.90),
        "stone_dark": material("DresdenBellSoot", (0.24, 0.22, 0.19), 0.92),
        "trim": material("DresdenTrimStone", (0.41, 0.37, 0.31), 0.88),
        "plinth": material("DresdenPlinth", (0.22, 0.21, 0.19), 0.95),
        "copper": material("DresdenPatinaCopper", (0.19, 0.29, 0.24), 0.56, metallic=0.32),
        "gold": material("DresdenGiltCross", (0.64, 0.50, 0.18), 0.34, metallic=0.78),
        "dark": material("DresdenWindow", (0.08, 0.08, 0.09), 0.80),
    }


def add_radial_window(m, cx, cy, r, ang, z0, z1, width, mat):
    ca, sa = math.cos(ang), math.sin(ang)
    tx, ty = -sa * (width / 2.0), ca * (width / 2.0)
    ox, oy = cx + r * ca, cy + r * sa
    m.add([
        (ox - tx, oy - ty, z0), (ox + tx, oy + ty, z0),
        (ox + tx, oy + ty, z1), (ox - tx, oy - ty, z1),
    ], [(0, 1, 2, 3)], mat)


def add_stone_bell_dome(m, cx, cy, z0, z_neck, r_base, r_mid, r_neck, mat, rib_mat, win_mat, lod):
    """George Baehr's iconic 'Steinerne Glocke' (concave-to-convex stone bell dome).

    Uses a smooth cubic bell curve with zero folding or visible faceting.
    """
    segs = (36, 24, 14)[lod]
    rings = (14, 9, 5)[lod]
    profile = []
    for k in range(rings + 1):
        t = k / rings
        zz = z0 + (z_neck - z0) * t
        if t < 0.20:
            # Concave flare joining square roof attic to bell waist
            u = t / 0.20
            rr = r_base - (r_base - r_mid) * (1.0 - (1.0 - u) ** 2.2)
        else:
            # Convex stone bell dome curving gracefully up to the lantern collar
            u = (t - 0.20) / 0.80
            rr = r_neck + (r_mid - r_neck) * (math.cos(u * math.pi / 2.0) ** 0.78)
        profile.append((zz, rr))

    verts = []
    for zz, rr in profile:
        for i in range(segs):
            a = math.tau * i / segs
            verts.append((cx + rr * math.cos(a), cy + rr * math.sin(a), zz))
    faces = []
    for k in range(len(profile) - 1):
        for i in range(segs):
            j = (i + 1) % segs
            faces.append((k * segs + i, k * segs + j,
                          (k + 1) * segs + j, (k + 1) * segs + i))
    top_s = (len(profile) - 1) * segs
    faces.append(tuple(range(top_s, top_s + segs)))
    start = len(m.verts)
    m.verts.extend(verts)
    m.add_faces(start, faces, mat, smooth=True)

    # Eight prominent stone bell ribs + curved dormer/lucarne windows around the lower bell
    n_ribs = 8
    for j in range(n_ribs):
        a = math.tau * j / n_ribs + math.pi / 8.0
        ca, sa = math.cos(a), math.sin(a)
        pts = [(cx + (rr + 0.18) * ca, cy + (rr + 0.18) * sa, zz) for zz, rr in profile]
        for p, q in zip(pts, pts[1:]):
            m.beam(p, q, 0.36 if lod == 0 else 0.44, rib_mat, depth=0.32, sides=4)
        # Baroque dormer/lucarne window nestled between ribs at z = 38..43 m
        if lod < 2:
            da = a + math.pi / n_ribs
            dca, dsa = math.cos(da), math.sin(da)
            dx, dy = cx + 13.5 * dca, cy + 13.5 * dsa
            m.beam((dx, dy, 38.0), (dx, dy, 43.2), 2.5, rib_mat, depth=2.0, sides=4)
            add_radial_window(m, cx, cy, 14.65, da, 38.8, 42.3, 1.45, win_mat)


def add_corner_turret(m, cx, cy, mats, lod):
    """Slender Baroque corner stair tower with arched belfry and bulbous copper hood (~51 m)."""
    stone = mats["stone"]
    trim = mats["trim"]
    copper = mats["copper"]
    gold = mats["gold"]
    dark = mats["dark"]
    plinth = mats["plinth"]

    # Corner turret shaft rising cleanly out of the chamfered corner of the square church
    m.block(cx, cy, BASE, 7.6, 7.6, -BASE + 26.8, stone)
    m.block(cx, cy, BASE, 8.2, 8.2, -BASE + 3.2, plinth)
    m.block(cx, cy, 26.6, 8.4, 8.4, 1.1, trim)

    # Octagonal upper belfry turret stage (z = 27.7 .. 41.2)
    n_s = (12, 8, 6)[lod]
    section(m, cx, cy, [(27.7, 3.65), (33.5, 3.45), (41.2, 3.30)], stone, n_s)
    section(m, cx, cy, [(33.5, 3.85), (34.3, 3.85)], trim, n_s)
    section(m, cx, cy, [(40.8, 3.70), (41.6, 3.70)], trim, n_s)
    if lod < 2:
        for k in range(4):
            a = math.tau * k / 4
            add_radial_window(m, cx, cy, 3.42, a, 35.0, 39.8, 1.45, dark)

    # Smooth Baroque ogee/bell copper hood + slender finial (z = 41.6 .. 51.5 m)
    hood_levels = [
        (41.6, 3.45), (43.2, 3.15), (44.8, 2.05),
        (46.2, 1.55), (47.8, 1.05), (49.2, 0.35),
    ]
    verts = []
    for zz, rr in hood_levels:
        for i in range(n_s):
            a = math.tau * i / n_s
            verts.append((cx + rr * math.cos(a), cy + rr * math.sin(a), zz))
    faces = []
    for k in range(len(hood_levels) - 1):
        for i in range(n_s):
            j = (i + 1) % n_s
            faces.append((k * n_s + i, k * n_s + j,
                          (k + 1) * n_s + j, (k + 1) * n_s + i))
    top_s = (len(hood_levels) - 1) * n_s
    faces.append(tuple(range(top_s, top_s + n_s)))
    st = len(m.verts)
    m.verts.extend(verts)
    m.add_faces(st, faces, copper, smooth=True)
    # Gilded spire finial
    m.beam((cx, cy, 49.0), (cx, cy, 51.8), 0.18, gold, sides=6, end_width=0.06)


def build(m, lod):
    mats = make_materials()
    stone = mats["stone"]
    dark_st = mats["stone_dark"]
    trim = mats["trim"]
    plinth = mats["plinth"]
    copper = mats["copper"]
    gold = mats["gold"]
    dark = mats["dark"]

    # --- 1. Square Main Church Body (~42 x 42 m, centered at CX = -3.6, y = 0.0) ---
    # Deep footing & rusticated plinth (-14.0 .. +3.4)
    m.block(CX, 0.0, BASE, 42.4, 42.4, -BASE + 3.4, plinth)
    # Main Baroque walls (z = 3.4 .. 26.5)
    m.block(CX, 0.0, 3.4, 41.6, 41.6, 23.1, stone)
    # Heavy projecting Baroque cornice & attic balustrade (z = 26.5 .. 28.8)
    m.block(CX, 0.0, 26.5, 43.2, 43.2, 1.3, trim)
    m.block(CX, 0.0, 27.8, 42.0, 42.0, 1.1, dark_st)

    # Curved Baroque central risalits / portal bays on West (-X), North (+Y), South (-Y)
    # (Matches OSM pt[114]=(-25.71, +0.30) and y = +-21.9)
    m.block(CX - 21.2, 0.0, BASE, 2.2, 18.0, -BASE + 27.2, stone)
    m.block(CX - 21.4, 0.0, 26.5, 2.8, 19.0, 1.3, trim)
    # Arched pediment gables crowning the 4 facade midpoints (z = 27.8 .. 33.8)
    m.block(CX - 20.4, 0.0, 27.8, 2.8, 17.5, 5.8, stone, top=(2.6, 2.0))
    m.block(CX + 20.0, 0.0, 27.8, 2.8, 17.5, 5.8, stone, top=(2.6, 2.0))
    for sy in (-1, 1):
        m.block(CX, sy * 20.4, 27.8, 17.5, 2.8, 5.8, stone, top=(2.0, 2.6))

    # Tall Baroque arched windows across West, North and South facades (2 tiers)
    for u in (-12.5, -7.5, -2.5, +2.5, +7.5, +12.5):
        for sy in (-1, 1):
            m.block(CX + u, sy * 20.92, 5.5, 2.1, 0.28, 7.5, dark)
            m.block(CX + u, sy * 20.92, 15.2, 2.1, 0.28, 8.2, dark)
        m.block(CX - 22.35 if abs(u) < 8.5 else CX - 20.92, u, 5.5, 0.28, 2.1, 7.5, dark)
        m.block(CX - 22.35 if abs(u) < 8.5 else CX - 20.92, u, 15.2, 0.28, 2.1, 8.2, dark)

    # --- 2. Semicircular Eastern Choir Apse (+X, extending to x = +25.3 m!) ---
    # Matches OSM pt[54]=(+25.30, -1.21) & pt[60]=(+25.33, +2.89)
    apse_cx, apse_r = 16.5, 8.8
    n_ap = (20, 12, 8)[lod]
    section(m, apse_cx, 0.0, [(BASE, apse_r + 0.35), (3.4, apse_r + 0.35)], plinth, n_ap)
    section(m, apse_cx, 0.0, [(3.4, apse_r), (25.2, apse_r)], stone, n_ap)
    section(m, apse_cx, 0.0, [(25.2, apse_r + 0.55), (26.4, apse_r + 0.55)], trim, n_ap)
    # Conical/domed apse roof
    section(m, apse_cx, 0.0, [(26.4, apse_r * 0.96), (30.5, 5.2), (32.8, 0.8)], dark_st, n_ap)
    if lod < 2:
        for k in (-2, -1, 0, 1, 2):
            ang = k * 0.42
            add_radial_window(m, apse_cx, 0.0, apse_r + 0.12, ang, 6.0, 13.0, 2.0, dark)
            add_radial_window(m, apse_cx, 0.0, apse_r + 0.12, ang, 15.5, 22.8, 2.0, dark)

    # --- 3. Four Corner Baroque Stair Towers (~51.8 m each) ---
    for sx in (-1, 1):
        for sy in (-1, 1):
            add_corner_turret(m, CX + sx * 17.5, sy * 17.5, mats, lod)

    # --- 4. Transitional Pitched Roof Deck & Iconic "Steinerne Glocke" (Stone Bell Dome, z = 27.5 .. 62.5 m) ---
    m.block(CX, 0.0, 27.5, 39.0, 39.0, 1.5, dark_st, top=(34.0, 34.0))
    add_stone_bell_dome(m, CX, 0.0, 27.8, 62.5, 17.8, 14.0, 5.2, dark_st, trim, dark, lod)

    # --- 5. Tall Open Baroque Stone Lantern, Copper Hood & Gilded Cross (z = 62.5 .. 91.23 m!) ---
    # Lantern gallery collar (z = 62.0 .. 64.5)
    n_l = (20, 14, 8)[lod]
    section(m, CX, 0.0, [(61.8, 5.8), (63.4, 6.1), (64.5, 5.4)], trim, n_l)
    # Open colonnaded 8-pier stone lantern (z = 64.5 .. 77.6)
    lan_r = 4.60
    section(m, CX, 0.0, [(64.5, lan_r * 0.68), (77.4, lan_r * 0.68)], dark, n_l)
    for k in range(8):
        a = math.tau * k / 8
        px, py = CX + lan_r * 0.94 * math.cos(a), lan_r * 0.94 * math.sin(a)
        m.beam((px, py, 64.5), (px, py, 77.4), 0.82, stone, sides=6)
    # Lantern entablature cornice (z = 77.4 .. 78.8)
    section(m, CX, 0.0, [(77.4, lan_r * 1.18), (78.8, lan_r * 1.18)], trim, n_l)

    # Smooth Baroque ogee copper lantern hood (z = 78.8 .. 85.4)
    cup_levels = [
        (78.8, 4.30), (80.5, 4.05), (82.4, 2.75),
        (84.0, 1.55), (85.4, 0.55),
    ]
    verts = []
    for zz, rr in cup_levels:
        for i in range(n_l):
            a = math.tau * i / n_l
            verts.append((CX + rr * math.cos(a), rr * math.sin(a), zz))
    faces = []
    for k in range(len(cup_levels) - 1):
        for i in range(n_l):
            j = (i + 1) % n_l
            faces.append((k * n_l + i, k * n_l + j,
                          (k + 1) * n_l + j, (k + 1) * n_l + i))
    top_s = (len(cup_levels) - 1) * n_l
    faces.append(tuple(range(top_s, top_s + n_l)))
    st = len(m.verts)
    m.verts.extend(verts)
    m.add_faces(st, faces, copper, smooth=True)

    # Obelisk finial, gilded orb and cross reaching exactly 91.23 m!
    section(m, CX, 0.0, [
        (85.2, 0.72), (87.0, 0.36), (87.8, 0.88), (88.8, 0.30), (91.23, 0.14),
    ], gold, (12, 8, 6)[lod])
    m.block(CX, 0.0, 89.9, 2.2, 0.30, 0.32, gold)


if __name__ == "__main__":
    export("frauenkirche-dresden", SIZE, build)
