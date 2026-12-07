"""Riga Castle (Rigas pils) — Riga, Latvia (spec 0010 R20a, baltics-1944).

Livonian Order convent castle on the right bank of the Daugava River (begun
1330, rebuilt 1497-1515, expanded with Classical wings in the 18th-19th c.
and Eizens Laube's Three Star Tower in 1938-1939): two enclosed four-storey
courtyard quadrangles in muted warm cream-ochre plaster under red clay-tile
hipped roofs, flanked by the massive round Holy Spirit Tower (warm ochre,
crenellated flat top) and Lead Tower (off-white, low conical roof), square
Pipera and North corner towers with steep pyramidal tile spires, Erkera
turret, and the soaring ~59 m verdigris-copper Three Star Tower spire.

Mid-1944 state: standing intact (escaped major structural damage in 1941 and
1944; pre-dates the 2013 roof fire). Plain architectural exterior only: no
flags, flagpoles, or occupation banners.

OSM anchor: relation/1393926 (Rigas Pils, historic=castle) in
latvia-261204.osm.pbf; oriented envelope 92.864 x 122.476 m, heading
39.1904 deg (+X NE away from river, -X SW Daugava embankment, +Y NW, -Y SE).

Height source: europe-30m-tiles-1944 (tile 53,12; H0 = 14.50 m MSL, ring
range 8.97..15.55 m MSL). Deep -9.0 m footings over the riverbank slope,
grounded at Pils laukums entrance (+45.0, -20.0).
"""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from landmark_mesh import export, material

SIZE = (92.864, 122.476)
BASE = -9.0


def make_materials():
    return {
        # Warm golden-ochre classical plaster (calibrated in linear RGB from in-game noon capture)
        "plaster": material("RigaCastlePlaster", (0.39, 0.285, 0.155), 0.90),
        # Deeper warm yellow-ochre plaster for the iconic Holy Spirit Tower (per photo)
        "ochre": material("RigaCastleOchre", (0.44, 0.295, 0.105), 0.89),
        "plinth": material("RigaCastlePlinth", (0.15, 0.135, 0.115), 0.95),
        "trim": material("RigaCastleTrim", (0.43, 0.38, 0.295), 0.88),
        # Rich Baltic terracotta clay-tile hipped roofs (linear RGB)
        "tile": material("RigaCastleTile", (0.245, 0.052, 0.020), 0.83),
        # Dark brown-copper conical cap on Lead Tower
        "lead_roof": material("RigaCastleLeadCap", (0.125, 0.075, 0.055), 0.78),
        # Verdigris-green patinated copper (Three Star Tower spire & riverfront turret)
        "copper": material("RigaCastleCopper", (0.095, 0.245, 0.19), 0.52, metallic=0.36),
        "gold": material("RigaCastleGold", (0.66, 0.50, 0.17), 0.30, metallic=0.82),
        "yard": material("RigaCastleCourtyard", (0.145, 0.135, 0.118), 0.96),
        "dark": material("RigaCastleWindow", (0.035, 0.038, 0.045), 0.80),
    }


def add_cylinder_sharp(m, cx, cy, levels, mat, sides, *, phase=0.0, smooth=True):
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
        if rr > 0.04:
            cap = [(cx + rr * math.cos(phase + math.tau * i / sides),
                    cy + rr * math.sin(phase + math.tau * i / sides), zz) for i in range(sides)]
            m.add(cap, [tuple(reversed(range(sides))) if rev else tuple(range(sides))], mat)


def add_wing(m, cx, cy, z_eave, z_ridge, lx, ly, wall_mat, roof_mat, trim_mat, plinth_mat,
             *, axis="x", hip_inset=4.5, windows=True, win_mat=None, lod=0):
    m.block(cx, cy, BASE, lx + 0.4, ly + 0.4, -BASE + 2.4, plinth_mat)
    m.block(cx, cy, 2.4, lx, ly, z_eave - 2.4, wall_mat)
    m.block(cx, cy, z_eave - 0.3, lx + 0.7, ly + 0.7, 0.65, trim_mat)
    hx, hy = lx / 2.0 + 0.45, ly / 2.0 + 0.45
    lo = [(cx - hx, cy - hy, z_eave + 0.3), (cx + hx, cy - hy, z_eave + 0.3),
          (cx + hx, cy + hy, z_eave + 0.3), (cx - hx, cy + hy, z_eave + 0.3)]
    if axis == "x":
        rx = max(0.3, hx - hip_inset)
        hi = [(cx - rx, cy - 0.18, z_ridge), (cx + rx, cy - 0.18, z_ridge),
              (cx + rx, cy + 0.18, z_ridge), (cx - rx, cy + 0.18, z_ridge)]
    else:
        ry = max(0.3, hy - hip_inset)
        hi = [(cx - 0.18, cy - ry, z_ridge), (cx + 0.18, cy - ry, z_ridge),
              (cx + 0.18, cy + ry, z_ridge), (cx - 0.18, cy + ry, z_ridge)]
    m.prism(lo, hi, roof_mat)

    if windows and win_mat is not None and lod < 2:
        step = 4.2 if lod == 0 else 8.4
        z_rows = [3.6, 7.6, 11.6] if z_eave >= 14.5 else [3.4, 7.2, 10.6]
        if axis == "x":
            n = max(1, int((lx - 4.0) / step))
            for i in range(n):
                wx = cx - (lx - 4.0) / 2.0 + (i + 0.5) * ((lx - 4.0) / n)
                for zw in z_rows:
                    m.block(wx, cy - ly / 2.0 - 0.08, zw, 1.45, 0.22, 2.3, win_mat)
                    m.block(wx, cy + ly / 2.0 + 0.08, zw, 1.45, 0.22, 2.3, win_mat)
        else:
            n = max(1, int((ly - 4.0) / step))
            for i in range(n):
                wy = cy - (ly - 4.0) / 2.0 + (i + 0.5) * ((ly - 4.0) / n)
                for zw in z_rows:
                    m.block(cx - lx / 2.0 - 0.08, wy, zw, 0.22, 1.45, 2.3, win_mat)
                    m.block(cx + lx / 2.0 + 0.08, wy, zw, 0.22, 1.45, 2.3, win_mat)


def add_three_star_tower(m, cx, cy, mats, lod):
    """Eizens Laube's 1938-39 Three Star Tower (~59 m) with verdigris copper spire."""
    plaster = mats["plaster"]
    trim = mats["trim"]
    copper = mats["copper"]
    gold = mats["gold"]
    dark = mats["dark"]
    segs = (16, 10, 6)[lod]

    # Square white plastered base shaft rising above castle roofs (z = 0..25.5 m)
    m.block(cx, cy, BASE, 6.4, 6.4, -BASE + 25.5, plaster)
    m.block(cx, cy, 25.2, 7.0, 7.0, 0.9, trim)
    # Baroque verdigris-copper domed transition drum (z = 26.1..31.5 m)
    add_cylinder_sharp(m, cx, cy, [
        (26.1, 3.25), (27.6, 3.35), (29.4, 2.85), (31.0, 2.10), (31.6, 2.25),
    ], copper, segs)
    # Tall slender octagonal copper spire shaft (z = 31.6..47.5 m)
    add_cylinder_sharp(m, cx, cy, [
        (31.6, 2.05), (39.0, 1.62), (47.5, 1.18),
    ], copper, 8, phase=math.pi / 8, smooth=False)
    # Open upper copper lantern cupola (z = 47.5..52.5 m)
    add_cylinder_sharp(m, cx, cy, [(47.5, 1.45), (48.2, 1.45)], copper, 8, phase=math.pi / 8)
    add_cylinder_sharp(m, cx, cy, [(48.2, 0.65), (51.8, 0.65)], dark, 8, phase=math.pi / 8)
    for k in range(4 if lod < 2 else 0):
        a = math.tau * k / 4.0 + math.pi / 4.0
        px, py = cx + 1.15 * math.cos(a), cy + 1.15 * math.sin(a)
        m.beam((px, py, 48.0), (px, py, 51.8), 0.24, copper, sides=4)
    # Slender upper copper pinnacle & gilded 3-star finial reaching 59.0 m
    add_cylinder_sharp(m, cx, cy, [
        (51.8, 1.35), (53.2, 0.85), (56.2, 0.14),
    ], copper, 8, phase=math.pi / 8)
    add_cylinder_sharp(m, cx, cy, [
        (56.0, 0.18), (57.2, 0.38), (58.0, 0.16), (59.2, 0.08),
    ], gold, (8, 6, 4)[lod])


def build(m, lod):
    mats = make_materials()
    plaster = mats["plaster"]
    ochre = mats["ochre"]
    plinth = mats["plinth"]
    trim = mats["trim"]
    tile = mats["tile"]
    lead_r = mats["lead_roof"]
    copper = mats["copper"]
    yard = mats["yard"]
    dark = mats["dark"]

    # --- 1. Inner Convent Quadrangle (around inner 0: x=[-5.6,20.8], y=[-33.6,-6.8]) ---
    # East Pils laukums main facade wing (x = +21.0..+45.6, y = -52.5..+18.0) — the long front in ccby3.jpg!
    add_wing(m, +33.3, -17.25, 16.2, 22.0, 24.6, 70.5, plaster, tile, trim, plinth,
             axis="y", hip_inset=5.0, win_mat=dark, lod=lod)
    # South wing (x = -19.5..+38.5, y = -52.8..-33.5)
    add_wing(m, +9.5, -43.15, 16.0, 21.8, 58.0, 19.3, plaster, tile, trim, plinth,
             axis="x", hip_inset=4.5, win_mat=dark, lod=lod)
    # West river-facing convent wing (x = -23.5..-5.5, y = -50.5..-3.0)
    add_wing(m, -14.5, -26.75, 16.0, 21.8, 18.0, 47.5, plaster, tile, trim, plinth,
             axis="y", hip_inset=4.5, win_mat=dark, lod=lod)
    # Central dividing wing between inner 0 and inner 1 (x = -25.0..+30.0, y = -7.0..+6.0)
    add_wing(m, +2.5, -0.5, 15.8, 21.2, 55.0, 13.0, plaster, tile, trim, plinth,
             axis="x", hip_inset=4.0, win_mat=dark, lod=lod)

    # --- 2. Outer Fore-Castle Quadrangle (around inner 1: x=[-32.3,30.6], y=[5.5,31.6]) ---
    # West Daugava wing (x = -43.5..-31.5, y = +2.5..+41.5)
    add_wing(m, -37.5, +22.0, 14.5, 19.8, 12.0, 39.0, plaster, tile, trim, plinth,
             axis="y", hip_inset=3.8, win_mat=dark, lod=lod)
    # North wing (x = -37.5..+45.5, y = +31.5..+43.0)
    add_wing(m, +4.0, +37.25, 14.8, 20.2, 83.0, 11.5, plaster, tile, trim, plinth,
             axis="x", hip_inset=4.0, win_mat=dark, lod=lod)
    # East fore-castle wing (x = +30.5..+45.5, y = +5.5..+43.0)
    add_wing(m, +38.0, +24.25, 15.5, 21.0, 15.0, 37.5, plaster, tile, trim, plinth,
             axis="y", hip_inset=4.0, win_mat=dark, lod=lod)
    # North-east bastion annex matching OSM projection at (x=+22..+45, y=+43..+60)
    add_wing(m, +33.5, +50.8, 13.8, 18.8, 22.0, 17.5, plaster, tile, trim, plinth,
             axis="x", hip_inset=3.8, win_mat=dark, lod=lod)
    # Riverfront Baroque curved-gable pavilion (matching OSM bump at x=-4..+6, y=+42..+51, seen in ccby25.jpg!)
    add_wing(m, +1.0, +46.5, 11.5, 16.5, 10.5, 9.2, plaster, tile, trim, plinth,
             axis="y", hip_inset=2.0, win_mat=dark, lod=lod)
    # Small Baroque curved gable & green-copper roof turret on the pavilion
    m.block(+1.0, +51.0, 11.5, 9.2, 0.9, 5.2, trim, top=(4.5, 0.9))
    add_cylinder_sharp(m, +1.0, +45.5, [(15.8, 1.35), (19.5, 1.15), (24.2, 0.12)], copper, (8, 6, 4)[lod])

    # Courtyard paving decks inside both enclosed yards (keeps courtyards level over slope)
    m.block(+7.6, -20.2, BASE, 27.5, 27.5, -BASE - 0.15, yard)
    m.block(-0.8, +18.5, BASE, 63.0, 27.0, -BASE - 0.15, yard)

    # --- 3. Iconic Castle Towers (exact OSM positions!) ---
    segs = (24, 16, 10)[lod]

    # A. Holy Spirit Tower (Svetas Gara tornis) at (-28.18, +4.83), r=7.83 m — warm ochre, flat crenellated top!
    hx, hy, hr = -28.18, +4.83, 7.83
    add_cylinder_sharp(m, hx, hy, [(BASE, hr + 0.5), (2.5, hr + 0.2)], plinth, segs)
    add_cylinder_sharp(m, hx, hy, [(2.5, hr), (24.5, hr - 0.15)], ochre, segs)
    add_cylinder_sharp(m, hx, hy, [(24.3, hr + 0.25), (25.1, hr + 0.25)], trim, segs)
    # Recessed flat parapet top with crenels (NO flags!)
    add_cylinder_sharp(m, hx, hy, [(24.2, hr - 0.45), (24.5, hr - 0.45)], plinth, segs)
    if lod < 2:
        for k in range(12 if lod == 0 else 6):
            a = math.tau * k / (12 if lod == 0 else 6)
            mx, my = hx + (hr - 0.2) * math.cos(a), hy + (hr - 0.2) * math.sin(a)
            m.beam((mx, my, 25.0), (mx, my, 26.2), 1.65, ochre, depth=0.75, sides=4)
        for z_w in (10.5, 16.5, 21.0):
            for k in range(6):
                a = math.tau * k / 6.0 + 0.25
                wx, wy = hx + (hr + 0.04) * math.cos(a), hy + (hr + 0.04) * math.sin(a)
                m.beam((wx, wy, z_w), (wx, wy, z_w + 2.2), 1.3, dark, depth=0.25, sides=4)

    # B. Lead Tower (Svina tornis) at (+38.61, -53.35), r=7.82 m — off-white cylinder + low conical dark-brown roof!
    lx_t, ly_t, lr = +38.61, -53.35, 7.82
    add_cylinder_sharp(m, lx_t, ly_t, [(BASE, lr + 0.5), (2.5, lr + 0.2)], plinth, segs)
    add_cylinder_sharp(m, lx_t, ly_t, [(2.5, lr), (25.5, lr - 0.12)], plaster, segs)
    add_cylinder_sharp(m, lx_t, ly_t, [(25.2, lr + 0.4), (26.0, lr + 0.4)], trim, segs)
    add_cylinder_sharp(m, lx_t, ly_t, [(25.9, lr + 0.45), (32.2, 0.28)], lead_r, segs)
    if lod < 2:
        for z_w in (9.0, 15.5, 21.5):
            for k in range(6):
                a = math.tau * k / 6.0
                wx, wy = lx_t + (lr + 0.04) * math.cos(a), ly_t + (lr + 0.04) * math.sin(a)
                m.beam((wx, wy, z_w), (wx, wy, z_w + 2.1), 1.25, dark, depth=0.25, sides=4)

    # C. Three Star Tower (Triju zvaigznu tornis) at (+29.35, +25.84), ~59 m!
    add_three_star_tower(m, +29.35, +25.84, mats, lod)

    # D. Pipera Tower (-18.43, -52.85, 33 m) & North Tower (+30.02, +6.67, 34 m) — square with steep tile pyramids
    for tx_s, ty_s, tw_s, h_wall, h_top in [
        (-18.43, -52.85, 6.2, 23.5, 33.0),
        (+30.02, +6.67, 6.5, 24.5, 34.0),
    ]:
        m.block(tx_s, ty_s, BASE, tw_s, tw_s, -BASE + h_wall, plaster)
        m.block(tx_s, ty_s, h_wall - 0.3, tw_s + 0.5, tw_s + 0.5, 0.6, trim)
        m.block(tx_s, ty_s, h_wall + 0.25, tw_s + 0.65, tw_s + 0.65, h_top - h_wall, tile, top=(0.35, 0.35))

    # E. Erkera corner turret (-36.17, +41.52, 18 m)
    add_cylinder_sharp(m, -36.17, +41.52, [(BASE, 2.2), (16.5, 2.0)], plaster, (12, 8, 6)[lod])
    add_cylinder_sharp(m, -36.17, +41.52, [(16.5, 2.3), (21.5, 0.14)], tile, (12, 8, 6)[lod])


if __name__ == "__main__":
    export("riga-castle", SIZE, build, grade=(+45.0, -20.0))
