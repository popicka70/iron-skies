"""Berliner Dom (Berlin Cathedral), Berlin (spec 0010 R09, germany-north-1944).

Julius and Otto Raschdorff, 1894-1905 (Neo-Renaissance / Neo-Baroque Silesian
sandstone and patinated copper). Originally 114-116 m to the cross of the tall
1905 baroque lantern and four ornate domed corner bell towers (post-war
reconstruction lowered the dome to 98 m and simplified the four corner towers).

1944-state decision: depicts the iconic 1905 pre-war skyline (114.0 m tall main
dome + open lantern + spire cross and four full-height baroque corner towers)
matching spring 1944 before the 24 May 1944 Allied incendiary bomb collapsed the
dome lantern into the Predigtkirche (per brief: "the 1905 cathedral with the
114 m-ish main dome and four corner towers"). The north Denkmalskirche annex
(demolished 1975) is omitted so the mesh fits the pinned OSM ring cleanly.
Plain architectural exterior only — no flags, banners or regime decorations.

OSM anchor: way/313670734 in the pinned Berlin extract (berlin-261201.osm.pbf),
5,271.9 m2 footprint, oriented envelope 89.167 x 76.331 m with long edge
bearing 316.9160 deg (+X NW, -X SE toward Tauf- und Traukirche, +Y SW out the
grand Lustgarten front portico, -Y NE toward the Spree river and altar apse).

Height source: europe-30m-tiles-1944 (Copernicus DEM GLO-30; H0 = 38.01 m MSL,
local span 5.92 m). Deep -10.0 m stone footings with no bright flat apron.
"""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from landmark_mesh import export, material
from masonry import column, pediment, section

SIZE = (89.167, 76.331)
BASE = -10.0


def make_materials():
    return {
        "stone": material("DomSandstone", (0.26, 0.24, 0.19), 0.89),
        "stone_dark": material("DomWeathered", (0.18, 0.17, 0.14), 0.92),
        "trim": material("DomTrim", (0.32, 0.29, 0.23), 0.87),
        "plinth": material("DomPlinth", (0.14, 0.13, 0.12), 0.95),
        "copper": material("DomCopper", (0.10, 0.24, 0.18), 0.55, metallic=0.34),
        "copper_dark": material("DomCopperRib", (0.07, 0.17, 0.13), 0.50, metallic=0.42),
        "roof": material("DomSlate", (0.12, 0.13, 0.14), 0.80),
        "gold": material("DomGilt", (0.64, 0.50, 0.18), 0.34, metallic=0.78),
        "dark": material("DomWindow", (0.05, 0.05, 0.06), 0.80),
    }


def add_ribbed_dome(m, cx, cy, z0, r, h, mat, rib_mat, lod, *,
                    ribs=16, power=0.80, top_r=0.18):
    """Smooth high-profile Baroque ribbed copper dome (no apex folding)."""
    segs = (36, 24, 14)[lod]
    rings = (12, 8, 5)[lod]
    levels = []
    for k in range(rings + 1):
        t = (math.pi / 2.0) * (k / rings)
        zz = z0 + h * math.sin(t)
        rr = max(r * top_r, r * (math.cos(t) ** power))
        levels.append((zz, rr))

    verts = []
    for zz, rr in levels:
        for i in range(segs):
            a = math.tau * i / segs
            verts.append((cx + rr * math.cos(a), cy + rr * math.sin(a), zz))
    faces = []
    for k in range(len(levels) - 1):
        for i in range(segs):
            j = (i + 1) % segs
            faces.append((k * segs + i, k * segs + j,
                          (k + 1) * segs + j, (k + 1) * segs + i))
    top_s = (len(levels) - 1) * segs
    faces.append(tuple(range(top_s, top_s + segs)))
    start = len(m.verts)
    m.verts.extend(verts)
    m.add_faces(start, faces, mat, smooth=True)

    n_ribs = ribs if lod == 0 else (ribs // 2 if lod == 1 else 0)
    for j in range(n_ribs):
        a = math.tau * j / n_ribs
        ca, sa = math.cos(a), math.sin(a)
        pts = [(cx + (rr + 0.14) * ca, cy + (rr + 0.14) * sa, zz) for zz, rr in levels]
        for p, q in zip(pts, pts[1:]):
            m.beam(p, q, max(0.18, r * 0.022), rib_mat, depth=max(0.16, r * 0.018), sides=4)


def add_corner_tower(m, cx, cy, size, h_total, mats, lod):
    """1905 Raschdorff corner bell tower with arched belfry, copper cupola, lantern & finial."""
    stone = mats["stone"]
    dark_st = mats["stone_dark"]
    trim = mats["trim"]
    plinth = mats["plinth"]
    copper = mats["copper"]
    rib = mats["copper_dark"]
    gold = mats["gold"]
    dark = mats["dark"]

    # Base shaft up to main cathedral cornice (z = BASE .. 28.0)
    m.block(cx, cy, BASE, size + 0.8, size + 0.8, -BASE + 4.5, plinth)
    m.block(cx, cy, 4.5, size, size, 23.5, stone)
    m.block(cx, cy, 27.6, size + 1.4, size + 1.4, 1.4, trim)

    # Lower belfry pedestal stage (z = 29.0 .. 37.5)
    s1 = size * 0.84
    m.block(cx, cy, 29.0, s1, s1, 8.5, stone)
    m.block(cx, cy, 37.5, s1 + 1.0, s1 + 1.0, 1.1, trim)

    # Open arched belfry pavilion (z = 38.6 .. z_bell)
    scale_h = (h_total - 38.6) / 36.4  # 1.0 for 75 m front towers, ~0.75 for 66 m rear towers
    h_bell = 12.0 * scale_h
    z_bell = 38.6 + h_bell
    s2 = size * 0.72
    m.block(cx, cy, 38.6, s2, s2, h_bell, stone)
    # Recessed dark belfry arches on all 4 faces + corner pilasters
    for sgn in (-1, 1):
        m.block(cx, cy + sgn * (s2 / 2 + 0.08), 40.0, s2 * 0.44, 0.25, h_bell * 0.72, dark)
        m.block(cx + sgn * (s2 / 2 + 0.08), cy, 40.0, 0.25, s2 * 0.44, h_bell * 0.72, dark)
    if lod < 2:
        for px in (-1, 1):
            for py in (-1, 1):
                m.block(cx + px * s2 * 0.45, cy + py * s2 * 0.45,
                        38.6, s2 * 0.22, s2 * 0.22, h_bell, dark_st)
    # Belfry entablature cornice + 4 corner pediments/urns
    m.block(cx, cy, z_bell, s2 + 1.2, s2 + 1.2, 1.2, trim)
    z_drum = z_bell + 1.2

    # Octagonal/circular copper cupola (1905 tall baroque profile)
    r_cup = s2 * 0.48
    h_cup = 9.5 * scale_h
    add_ribbed_dome(m, cx, cy, z_drum, r_cup, h_cup, copper, rib, lod,
                    ribs=8, power=0.78, top_r=0.28)
    z_lan = z_drum + h_cup

    # Tall slender 1905 corner-tower lantern (open columns + mini cupola + spire finial)
    h_lan = 6.2 * scale_h
    r_lan = r_cup * 0.34
    section(m, cx, cy, [(z_lan - 0.3, r_lan * 1.15), (z_lan + 0.5, r_lan)], trim, (12, 8, 6)[lod])
    section(m, cx, cy, [(z_lan + 0.5, r_lan * 0.72), (z_lan + h_lan, r_lan * 0.72)], dark, (10, 8, 6)[lod])
    if lod < 2:
        for k in range(6):
            a = math.tau * k / 6
            m.beam((cx + r_lan * 0.92 * math.cos(a), cy + r_lan * 0.92 * math.sin(a), z_lan + 0.4),
                   (cx + r_lan * 0.92 * math.cos(a), cy + r_lan * 0.92 * math.sin(a), z_lan + h_lan),
                   0.30, trim, sides=4)
    z_cap = z_lan + h_lan
    h_cap = 3.2 * scale_h
    section(m, cx, cy, [
        (z_cap, r_lan * 1.15),
        (z_cap + h_cap * 0.55, r_lan * 0.72),
        (z_cap + h_cap, 0.16),
    ], copper, (12, 8, 6)[lod])
    # Spire needle and gilded orb/cross to h_total
    m.beam((cx, cy, z_cap + h_cap - 0.2), (cx, cy, h_total), 0.18, gold, sides=6, end_width=0.06)
    section(m, cx, cy, [(h_total - 2.2, 0.15), (h_total - 1.7, 0.45), (h_total - 1.2, 0.15)], gold, 8)


def build(m, lod):
    mats = make_materials()
    stone = mats["stone"]
    dark_st = mats["stone_dark"]
    trim = mats["trim"]
    plinth = mats["plinth"]
    copper = mats["copper"]
    rib = mats["copper_dark"]
    roof = mats["roof"]
    gold = mats["gold"]
    dark = mats["dark"]

    # --- 1. Main Cathedral Body (Neo-Renaissance sandstone hall, ~74 x 64 m) ---
    # Deep stone plinth footing (-10.0 .. +4.2)
    m.block(-1.0, 0.0, BASE, 74.0, 64.0, -BASE + 4.2, plinth)
    # Main church walls (z = 4.2 .. 27.5)
    m.block(-1.0, 0.0, 4.2, 72.5, 63.0, 23.3, stone)
    # Main entablature cornice + parapet balustrade (z = 27.5 .. 30.2)
    m.block(-1.0, 0.0, 27.5, 74.5, 65.0, 1.5, trim)
    m.block(-1.0, 0.0, 29.0, 73.2, 63.8, 1.2, dark_st)
    # Dark roof deck over main body surrounding the central drum
    m.block(-1.0, 0.0, 29.8, 70.0, 60.0, 0.7, roof)

    # Recessed tall arched facade windows along NW (+X) and SE (-X) flanks
    for sx in (-1, 1):
        fx = -1.0 + sx * 36.35
        for wy in (-14.0, -7.0, 0.0, 7.0, 14.0):
            m.block(fx, wy, 7.5, 0.30, 3.2, 13.5, dark)

    # --- 2. Grand SW Lustgarten Main Portico (+Y, y = +31.5 .. +37.8) ---
    # Projecting colonnade loggia spanning x in [-37, +43] (matches OSM pt[18]=(44.4,32.9) .. pt[60]=(-37.8,34.9))
    m.block(+1.5, 34.4, BASE, 76.0, 6.8, -BASE + 4.2, plinth)
    # Flanking SW corner pavilions/risalits (x = +33..+44 and x = -40..-26, y = +20..+36)
    m.block(+38.5, 28.0, BASE, 11.5, 16.5, -BASE + 27.8, stone)
    m.block(+38.5, 28.0, 27.6, 12.6, 17.5, 1.5, trim)
    m.block(-33.5, 28.0, BASE, 13.0, 16.0, -BASE + 27.8, stone)
    m.block(-33.5, 28.0, 27.6, 14.0, 17.0, 1.5, trim)
    # Central monumental portal recess + 6 giant Corinthian portico columns (x in [-16, +16], y = +36.8)
    m.block(0.0, 33.8, 4.2, 34.0, 5.2, 23.4, dark_st)
    for px in (-8.5, 0.0, 8.5):
        m.block(px, 36.5, 4.8, 4.4, 0.4, 14.5, dark)
    for i in range(6):
        cx = -13.5 + i * 5.4
        column(m, cx, 36.8, 4.2, 23.0, 0.95, stone, trim, lod, ornate=(lod == 0))
    # Portico entablature & monumental Lustgarten triangular pediment (z = 27.5 .. 37.0)
    m.block(0.0, 34.8, 27.2, 37.0, 6.8, 2.0, trim)
    def sw_ped(u, z, p=0.0):
        return (u, 37.5 + p, z)
    pediment(m, sw_ped, 18.8, 29.2, 7.6, stone, trim, depth=1.1)
    # Pitched roof behind the SW pediment
    m.block(0.0, 31.8, 29.2, 34.5, 10.5, 6.8, copper, top=(33.0, 1.2))

    # --- 3. NE Spree Riverfront + Semicircular Altar Apse (-Y, y = -31.5 .. -38.1) ---
    # Semicircular eastern apse centered at (+3.5, -30.5), r = 8.6 m -> reaches y = -38.1!
    n_apse = (20, 12, 8)[lod]
    apse_cx, apse_cy, apse_r = 3.0, -29.8, 8.3
    section(m, apse_cx, apse_cy, [(BASE, apse_r + 0.4), (4.2, apse_r + 0.4)], plinth, n_apse)
    section(m, apse_cx, apse_cy, [(4.2, apse_r), (24.5, apse_r)], stone, n_apse)
    section(m, apse_cx, apse_cy, [(24.5, apse_r + 0.6), (25.8, apse_r + 0.6)], trim, n_apse)
    add_ribbed_dome(m, apse_cx, apse_cy, 25.8, apse_r * 0.96, 6.2, copper, rib, lod,
                    ribs=8, power=0.75, top_r=0.15)
    # Flanking NE sacristy/vestry bays along Spree + arched windows on Spree front and apse
    m.block(-19.0, -32.2, BASE, 22.0, 5.5, -BASE + 25.5, stone)
    m.block(+21.0, -32.0, BASE, 20.0, 5.2, -BASE + 25.5, stone)
    for wx in (-26.0, -19.0, -12.0, +15.0, +21.5, +27.5):
        m.block(wx, -35.02, 8.0, 2.8, 0.28, 12.2, dark)
    for k in (-2, -1, 0, 1, 2):
        ang = -math.pi / 2.0 + k * 0.42
        ax = apse_cx + (apse_r + 0.12) * math.cos(ang)
        ay = apse_cy + (apse_r + 0.12) * math.sin(ang)
        m.beam((ax, ay, 8.5), (ax, ay, 20.5), 2.2, dark, depth=0.35, sides=4)
    # Recessed windows on SW Lustgarten corner pavilions (+Y)
    for px in (-33.5, +38.5):
        for dx in (-2.8, +2.8):
            m.block(px + dx, 36.35, 8.2, 2.4, 0.28, 12.2, dark)
    # Spree-side triangular gable pediment above the apse
    def ne_ped(u, z, p=0.0):
        return (u, -31.8 - p, z)
    pediment(m, ne_ped, 17.5, 29.0, 6.8, stone, trim, depth=0.9)

    # --- 4. SE Tauf- und Traukirche Projection (-X, x = -36 .. -44.0, y = -16 .. +12) ---
    m.block(-40.2, -2.5, BASE, 8.2, 26.0, -BASE + 22.5, stone)
    m.block(-40.2, -2.5, 22.5, 8.9, 26.8, 1.2, trim)
    m.block(-40.2, -2.5, 23.7, 7.8, 25.4, 3.6, copper, top=(2.0, 21.0))

    # --- 5. Four 1905 Corner Bell Towers ---
    # Two grander SW Lustgarten front towers (~74 m) and two NE Spree rear towers (~66 m)
    add_corner_tower(m, +28.5, +25.0, 12.6, 74.5, mats, lod)   # W/NW Lustgarten tower
    add_corner_tower(m, -29.5, +25.0, 12.6, 74.5, mats, lod)   # S/SW Lustgarten tower
    add_corner_tower(m, +26.5, -24.0, 11.4, 66.5, mats, lod)   # N/NE Spree tower
    add_corner_tower(m, -27.5, -24.0, 11.4, 66.5, mats, lod)   # E/SE Spree tower

    # --- 6. Central Monumental Drum, 1905 114 m Dome, Lantern & Cross ---
    dcx, dcy = 0.0, 0.0
    # Heavy octagonal-to-circular square tambour base (z = 29.5 .. 37.0)
    section(m, dcx, dcy, [(29.5, 22.8), (36.8, 22.4)], stone, (24, 16, 12)[lod])
    section(m, dcx, dcy, [(36.8, 23.4), (38.0, 23.4)], trim, (24, 16, 12)[lod])

    # Colonnaded main drum (z = 38.0 .. 54.0, r = 19.6 m, 16 paired Corinthian bays)
    drum_r = 19.4
    section(m, dcx, dcy, [(38.0, drum_r), (53.6, drum_r)], stone, (32, 20, 12)[lod])
    # Dark recessed drum windows + paired engaged Corinthian columns around the drum
    n_bays = 16 if lod < 2 else 8
    for k in range(n_bays):
        ang = math.tau * k / n_bays
        # Recessed tall window centered at angle `ang`
        wa = ang + math.pi / n_bays
        wx, wy = dcx + (drum_r + 0.12) * math.cos(wa), dcy + (drum_r + 0.12) * math.sin(wa)
        m.beam((wx, wy, 40.2), (wx, wy, 51.4), 2.8, dark, depth=0.35, sides=4)
        # Paired engaged pier/columns at angle `ang`
        if lod < 2:
            for d_ang in (-0.045, 0.045):
                ca, sa = math.cos(ang + d_ang), math.sin(ang + d_ang)
                column(m, dcx + (drum_r + 0.55) * ca, dcy + (drum_r + 0.55) * sa,
                       38.0, 15.6, 0.62, stone, trim, lod, ornate=False)
    # Heavy drum entablature cornice + attic gallery ring (z = 53.6 .. 57.5)
    section(m, dcx, dcy, [(53.6, drum_r + 1.8), (55.2, drum_r + 1.8)], trim, (32, 20, 12)[lod])
    section(m, dcx, dcy, [(55.2, drum_r + 0.5), (57.4, drum_r + 0.3)], dark_st, (32, 20, 12)[lod])

    # Eight radial attic dormer frames around the dome springing (visible in 1905 photo!)
    if lod < 2:
        for k in range(8):
            a = math.tau * k / 8
            ca, sa = math.cos(a), math.sin(a)
            px = dcx + (drum_r - 0.5) * ca
            py = dcy + (drum_r - 0.5) * sa
            m.beam((px, py, 55.2), (px, py, 60.2), 3.4, trim, depth=2.6, sides=4)
            wx = dcx + (drum_r + 0.85) * ca
            wy = dcy + (drum_r + 0.85) * sa
            m.beam((wx, wy, 56.0), (wx, wy, 59.3), 1.8, dark, depth=0.35, sides=4)

    # High steep 1905 Baroque ribbed copper outer dome (z = 57.0 .. 84.5 m!)
    add_ribbed_dome(m, dcx, dcy, 57.0, 18.6, 27.5, copper, rib, lod,
                    ribs=16, power=0.76, top_r=0.25)

    # Crowning upper gallery ring at dome apex (z = 83.8 .. 86.2)
    section(m, dcx, dcy, [(83.5, 5.6), (85.0, 5.8), (86.2, 5.2)], trim, (20, 14, 10)[lod])

    # Tall 1905 open colonnaded Baroque lantern (z = 86.2 .. 97.5 m)
    lan_r = 4.4
    section(m, dcx, dcy, [(86.2, lan_r * 0.72), (96.8, lan_r * 0.72)], dark, (16, 12, 8)[lod])
    n_lcols = 8 if lod < 2 else 6
    for k in range(n_lcols):
        a = math.tau * k / n_lcols
        cx_l, cy_l = dcx + lan_r * 0.94 * math.cos(a), dcy + lan_r * 0.94 * math.sin(a)
        m.beam((cx_l, cy_l, 86.2), (cx_l, cy_l, 96.8), 0.75, trim, sides=6)
    section(m, dcx, dcy, [(96.6, lan_r * 1.18), (97.8, lan_r * 1.18)], trim, (16, 12, 8)[lod])

    # Steep 1905 lantern cupola (z = 97.8 .. 104.8 m)
    add_ribbed_dome(m, dcx, dcy, 97.8, lan_r * 0.98, 7.0, copper, rib, lod,
                    ribs=8, power=0.72, top_r=0.20)

    # Slender 1905 crowning spire, gilded orb and cross reaching 114.0 m!
    section(m, dcx, dcy, [
        (104.5, 1.15), (106.5, 0.70), (109.5, 0.35), (110.2, 0.85), (111.2, 0.30), (114.0, 0.14),
    ], gold, (12, 8, 6)[lod])
    # Crossbar at z = 112.7 m
    m.block(dcx, dcy, 112.5, 2.4, 0.32, 0.36, gold)


if __name__ == "__main__":
    export("berliner-dom", SIZE, build)
