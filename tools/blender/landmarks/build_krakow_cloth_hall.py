"""Krakow Cloth Hall (Sukiennice), Rynek Glowny (spec 0010 R16b, poland-west-1944).

1555-1559 Polish Renaissance market hall (Giovanni Maria Padovano & Santi Gucci)
centred on Krakow's Main Market Square (Rynek Glowny), with Tomasz Prylinski's
1875-1879 Neo-Gothic pointed-arch ground-floor arcades running the full length
of both long flanks, projecting central cross-hall Renaissance gables (20 m),
ornate sculpted Renaissance comb parapet/attic, and corner staircase pavilions
capped by patinated verdigris-copper onion domes (16 m).

Mid-1944 state: standing intact (plain architectural exterior, no regime flags).

OSM anchor: way/23256528 ('Sukiennice') in pinned malopolskie-261201.osm.pbf;
oriented envelope 115.675 x 37.366 m, +X bearing 9.5667 deg (NNE along main
market hall axis).

Height source: flat europe-1944 uses carpathians-west-1944 (50 m Copernicus
GLO-30 mountain patch; 216.63 m MSL, 10.7 m local DSM relief). -12.0 m footings.
"""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from landmark_mesh import export, material
from masonry import section

SIZE = (115.675, 37.366)
BASE = -12.0


def make_materials():
    return {
        # Warm Polish ochre-cream stucco (muted for noon sun, never glaring white)
        "stucco": material("SukienniceOchreStucco", (0.45, 0.37, 0.24), 0.90),
        "stone": material("SukienniceTrimStone", (0.37, 0.34, 0.27), 0.91),
        "brick": material("SukienniceBrickAccent", (0.25, 0.095, 0.060), 0.91),
        "roof": material("SukienniceSlateRoof", (0.12, 0.13, 0.14), 0.78),
        "copper": material("SukiennicePatinaCopper", (0.09, 0.26, 0.20), 0.50, metallic=0.38),
        "gold": material("SukienniceFinialGold", (0.74, 0.56, 0.16), 0.30, metallic=0.80),
        "dark": material("SukienniceArcadeShadow", (0.032, 0.035, 0.042), 0.80),
    }


def add_smooth_revolve(m, cx, cy, z0, profile, mat, segs):
    verts = []
    for dz, r in profile:
        for i in range(segs):
            a = math.tau * i / segs
            verts.append((cx + r * math.cos(a), cy + r * math.sin(a), z0 + dz))
    faces = []
    for k in range(len(profile) - 1):
        for i in range(segs):
            j = (i + 1) % segs
            faces.append((k * segs + i, k * segs + j,
                          (k + 1) * segs + j, (k + 1) * segs + i))
    top_s = (len(profile) - 1) * segs
    faces.append(tuple(range(top_s, top_s + segs)))
    st = len(m.verts)
    m.verts.extend(verts)
    m.add_faces(st, faces, mat, smooth=True)


def add_stepped_gable(m, cx, cy, z0, span, thick, rise, along_x, mat, trim, gold, lod):
    """Polish Renaissance stepped scrolled gable with pinnacle finials."""
    tiers = [(1.0, 0.0, 0.35), (0.68, 0.35, 0.70), (0.36, 0.70, 1.0)]
    for frac, t0, t1 in tiers:
        zb = z0 + t0 * rise
        hh = (t1 - t0) * rise
        w = span * frac
        if along_x:
            m.block(cx, cy, zb, w, thick, hh, mat)
            m.block(cx, cy, zb + hh, w + 0.5, thick + 0.35, 0.35, trim)
        else:
            m.block(cx, cy, zb, thick, w, hh, mat)
            m.block(cx, cy, zb + hh, thick + 0.35, w + 0.5, 0.35, trim)
    # Central obelisk/spire finial + flanking corner pinnacles
    if lod < 2:
        m.beam((cx, cy, z0 + rise + 0.3), (cx, cy, z0 + rise + 2.4), 0.22, gold, sides=4, end_width=0.06)
        for s in (-1, 1):
            px = cx + (s * span * 0.44 if along_x else 0.0)
            py = cy + (0.0 if along_x else s * span * 0.44)
            m.block(px, py, z0 + 0.35 * rise, 0.75, 0.75, 1.6, trim)
            m.beam((px, py, z0 + 0.35 * rise + 1.6), (px, py, z0 + 0.35 * rise + 2.8), 0.12, gold, sides=4, end_width=0.04)


def build(m, lod):
    mats = make_materials()
    stucco = mats["stucco"]
    stone = mats["stone"]
    brick = mats["brick"]
    roof = mats["roof"]
    copper = mats["copper"]
    gold = mats["gold"]
    dark = mats["dark"]

    # --- 1. Main Two-Storey Central Hall (x=-55.5..+56.5, y=-11.6..+11.6) ---
    m.block(0.5, 0.0, BASE, 111.0, 23.2, -BASE + 12.6, stucco)
    # Heavy Renaissance attic cornice band (12.4 .. 13.3 m)
    m.block(0.5, 0.0, 12.4, 112.4, 24.4, 0.9, stone)
    # Sculpted Polish Renaissance attic / parapet wall concealing inner roof (13.3 .. 15.6 m)
    for sy in (-1, 1):
        m.block(0.5, sy * 11.4, 13.3, 111.6, 1.0, 2.3, stucco)
        # Rhythmic Renaissance comb cresting / mascaron finials along the parapet
        if lod < 2:
            step = 3.2 if lod == 0 else 6.4
            x = -52.0
            while x <= 52.5:
                m.block(x, sy * 11.4, 15.6, 1.5, 0.9, 1.15, stone, top=(0.6, 0.7))
                x += step
    # Hidden double-pitched roof behind the Renaissance parapet (13.4 .. 17.2 m)
    p0 = [(-54.5, -10.8, 13.4), (-54.5, 10.8, 13.4), (-54.5, 0.0, 17.2)]
    p1 = [(55.5, -10.8, 13.4), (55.5, 10.8, 13.4), (55.5, 0.0, 17.2)]
    m.prism(p0, p1, roof)

    # Upper-floor gallery windows along both long sides above the arcade roof
    if lod < 2:
        for sy in (-1, 1):
            for i in range(16):
                wx = -46.0 + i * 6.1
                if abs(wx) < 5.5:
                    continue
                m.block(wx, sy * 11.72, 9.2, 2.0, 0.28, 2.5, dark)

    # --- 2. Full-Length Pointed-Arch Ground-Floor Loggia Arcades (both long sides!) ---
    # East (-Y) and West (+Y) arcades spanning y = ±11.5 .. ±18.2 (matching OSM exact pillars!)
    for sy in (-1, 1):
        # Solid stone foundation plinth below grade (-12..0 m), dark recessed arcade above (0..7.4 m)
        m.block(0.5, sy * 14.8, BASE, 108.5, 6.8, -BASE + 0.15, stone)
        m.block(0.5, sy * 14.4, 0.15, 106.0, 5.8, 7.25, dark)
        # Arcade upper entablature / terrace parapet (z = 6.2 .. 8.2 m)
        m.block(0.5, sy * 14.8, 6.2, 108.5, 6.8, 1.8, stucco)
        m.block(0.5, sy * 18.0, 7.8, 109.2, 0.9, 0.85, stone)
        # Sloped dark-slate lean-to arcade roof (7.9 .. 9.6 m)
        m.block(0.5, sy * 14.8, 8.0, 108.0, 6.4, 1.6, roof, top=(107.0, 1.6))
        # Rhythmic Gothic/Neo-Gothic arcade piers along y = ±17.9 (18 bays per side)
        n_bays = 18 if lod == 0 else (10 if lod == 1 else 6)
        for i in range(n_bays + 1):
            px = -50.5 + 101.0 * (i / n_bays)
            m.block(px, sy * 17.95, 0.0, 1.15, 1.15, 6.4, stone)
            if lod == 0 and i < n_bays:
                # Pointed arch spandrel bridge between piers
                mx = px + 0.5 * (101.0 / n_bays)
                m.block(mx, sy * 17.95, 5.2, 101.0 / n_bays - 0.6, 0.85, 1.2, stucco)

    # --- 3. Central Transverse Cross-Hall Risalits & 20 m Renaissance Gables (x ≈ 0) ---
    for sy in (-1, 1):
        m.block(0.3, sy * 14.8, BASE, 9.2, 7.6, -BASE + 14.2, stucco)
        m.block(0.3, sy * 18.3, 1.0, 4.4, 0.9, 5.2, dark)  # grand central cross-passage arch
        m.block(0.3, sy * 18.4, 8.6, 3.2, 0.5, 3.6, dark)  # upper gallery window
        m.block(0.3, sy * 14.8, 14.0, 9.8, 8.0, 0.7, stone)
        # Ornate stepped Renaissance gable rising to 20.0 m (matching OSM h=20)
        add_stepped_gable(m, 0.3, sy * 18.0, 14.7, 9.2, 1.2, 5.3, True, stucco, stone, gold, lod)
        # Transverse pitched roof connecting central gable back to main hall
        add_g_x = 0.3
        p0 = [(add_g_x - 4.4, sy * 10.0, 14.2), (add_g_x + 4.4, sy * 10.0, 14.2), (add_g_x, sy * 10.0, 17.8)]
        p1 = [(add_g_x - 4.4, sy * 18.2, 14.2), (add_g_x + 4.4, sy * 18.2, 14.2), (add_g_x, sy * 18.2, 17.8)]
        m.prism(p0, p1, roof)

    # --- 4. North (+X) and South (-X) End Pavilions, Loggias & Copper-Domed Corner Turrets ---
    for sx in (-1, 1):
        ex = sx * 53.5
        # End pavilion block (slightly wider and richly detailed, matching sukiennice_15.jpg)
        m.block(ex, 0.0, BASE, 8.0, 29.0, -BASE + 13.0, stucco)
        # Paired entrance arches + upper Renaissance loggia balcony on the end facade
        for dy in (-3.2, 3.2):
            m.block(ex + sx * 4.05, dy, 0.2, 0.6, 4.2, 5.6, dark)
        m.block(ex + sx * 4.05, 0.0, 6.8, 0.6, 11.0, 3.8, dark)
        m.block(ex + sx * 4.35, 0.0, 6.4, 0.8, 11.6, 1.1, stone)  # loggia balustrade
        # Brick accent gable shoulder + stepped Renaissance end gable to 18.8 m
        m.block(ex - sx * 1.2, 0.0, 13.0, 2.2, 22.0, 2.8, brick, top=(2.0, 16.0))
        add_stepped_gable(m, ex + sx * 3.5, 0.0, 13.0, 15.0, 1.3, 5.8, False, stucco, stone, gold, lod)

        # Corner staircase pavilions with patinated green-copper onion domes (16.0 m!)
        # OSM places domed turrets at (+55.2,-16.2), (-55.7,-15.4), (+57.1,+18.0) and symmetrical NW corner
        for sy in (-1, 1):
            tx, ty = sx * 55.6, sy * 16.2
            m.block(tx, ty, BASE, 4.6, 4.6, -BASE + 10.6, stucco)
            m.block(tx, ty, 10.4, 5.0, 5.0, 0.6, stone)
            add_smooth_revolve(m, tx, ty, 11.0, [
                (0.0, 2.15), (0.9, 1.90), (1.7, 1.30), (2.7, 1.55),
                (3.7, 1.05), (4.6, 0.28), (5.0, 0.08),
            ], copper, (14, 10, 6)[lod])
            m.beam((tx, ty, 15.9), (tx, ty, 17.4), 0.10, gold, sides=4, end_width=0.04)


if __name__ == "__main__":
    export("krakow-cloth-hall", SIZE, build, grade=(0.0, 0.0))
