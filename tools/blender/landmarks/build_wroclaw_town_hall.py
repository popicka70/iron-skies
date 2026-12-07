"""Wroclaw Old Town Hall (Ratusz we Wroclawiu / Breslauer Rathaus)
(spec 0010 R16b, poland-west-1944).

13th-16th c. Late Gothic / Renaissance civic masterpiece on the Rynek of
Wroclaw (Breslau):
  - Main Central Hall (49 x 16 m) with steep red clay-tile gabled roof (28.5 m),
    crowned at the east end (+X) by the iconic richly ornamented Late Gothic
    golden-ochre plastered tracery gable with stepped pinnacles and the 1580
    astronomical clock.
  - Parallel South Burghers' Wing (49 x 10 m, 21.5 m ridge) articulated by three
    ornate projecting bay-window turrets with steep patinated green-copper
    pyramidal spires (the large SE corner oriel turret rises to 32.5 m) and
    stepped ochre dormer gables along the south eave.
  - North Aldermen's Wing (18 x 8 m, 21.5 m gabled roof + east stepped gable)
    and NW rear masonry range enclosing the compact courtyard.
  - 66 m Clock Tower at the NW corner (8.0 x 8.2 m): massive red-brick shaft
    with four corner bartizan turrets, octagonal Renaissance clock stage, and
    multi-tier patinated green-copper Baroque cupola + open lantern helmet.

Mid-1944 state: intact (unlike most of Breslau, the Town Hall survived the 1945
siege with relatively light damage; intact in mid-1944). Plain architectural
exterior only (no occupation flags, banners or insignia).

OSM anchor: way/859819576 in pinned dolnoslaskie-261201.osm.pbf; oriented
envelope 53.280 x 36.000 m, +X bearing 97.8342 deg (East toward the iconic
astronomical-clock east gable; -Y South facing the Rynek).

Height source: europe-30m-tiles-1944 (30 m Copernicus GLO-30; 126.89 m MSL,
urban DSM span 125.35..127.43 m). -10.0 m brick footings.
"""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from landmark_mesh import export, material
from masonry import section

SIZE = (53.280, 36.000)
BASE = -10.0


def make_materials():
    return {
        # Rich Silesian red brick (linear RGB calibrated to avoid pink in Godot sun)
        "brick": material("WroclawRatuszBrick", (0.23, 0.082, 0.052), 0.90),
        "brick_dk": material("WroclawRatuszBrickDark", (0.15, 0.054, 0.036), 0.92),
        # Warm golden-ochre Renaissance/Gothic gable plaster & carved sandstone trim
        "ochre": material("WroclawRatuszOchreGable", (0.46, 0.34, 0.19), 0.88),
        "stone": material("WroclawRatuszSandstone", (0.44, 0.39, 0.31), 0.88),
        # Warm red clay-tile roofs
        "tile": material("WroclawRatuszClayTile", (0.32, 0.105, 0.052), 0.84),
        # Patinated green-copper tower helmet and bay-window spires
        "copper": material("WroclawRatuszCopper", (0.10, 0.29, 0.21), 0.46, metallic=0.38),
        "gold": material("WroclawRatuszClockGold", (0.76, 0.56, 0.14), 0.25, metallic=0.86),
        "dark": material("WroclawRatuszWindow", (0.025, 0.028, 0.035), 0.72),
    }


def add_gable_prism_x(m, x0, x1, cy, z0, w, rise, mat):
    hw = w / 2.0
    m.prism([(x0, cy - hw, z0), (x0, cy + hw, z0), (x0, cy, z0 + rise)],
            [(x1, cy - hw, z0), (x1, cy + hw, z0), (x1, cy, z0 + rise)], mat)


def add_gable_prism_y(m, cx, y0, y1, z0, w, rise, mat):
    hw = w / 2.0
    m.prism([(cx - hw, y0, z0), (cx + hw, y0, z0), (cx, y0, z0 + rise)],
            [(cx - hw, y1, z0), (cx + hw, y1, z0), (cx, y1, z0 + rise)], mat)


def add_ornate_gable_x(m, gx, cy, z0, span, rise, thick, face_mat, trim_mat, dark, lod, has_clock=False, gold=None):
    """Late Gothic Silesian stepped & pinnacled gable perpendicular to X."""
    tiers = [(1.0, 0.0, 0.32), (0.76, 0.32, 0.62), (0.48, 0.62, 0.86), (0.20, 0.86, 1.0)]
    for frac, t0, t1 in tiers:
        zb = z0 + t0 * rise
        hh = (t1 - t0) * rise
        m.block(gx, cy, zb, thick, span * frac, hh, face_mat)
    # Vertical brick/stone tracery ribs & tall spire pinnacles
    if lod < 2:
        for s in (-0.44, -0.30, -0.15, 0.0, 0.15, 0.30, 0.44):
            h_p = rise * max(0.28, 1.04 - abs(s) * 1.48)
            py = cy + s * span
            m.block(gx + 0.18, py, z0, 0.48, 0.55, h_p + 1.8, trim_mat, top=(0.24, 0.24))
            m.block(gx + 0.18, py, z0 + h_p + 1.8, 0.38, 0.38, 1.6, trim_mat, top=(0.08, 0.08))
    if has_clock and gold is not None:
        # Famous 1580 astronomical clock centred on the east gable
        cz = z0 + rise * 0.24
        m.block(gx + thick * 0.5 + 0.15, cy, cz - 1.75, 0.35, 3.5, 3.5, dark)
        # Gold sun dial & outer frame
        m.block(gx + thick * 0.5 + 0.32, cy, cz - 1.85, 0.18, 3.7, 0.26, gold)
        m.block(gx + thick * 0.5 + 0.32, cy, cz + 1.60, 0.18, 3.7, 0.26, gold)
        m.block(gx + thick * 0.5 + 0.32, cy - 1.75, cz - 1.85, 0.18, 0.26, 3.7, gold)
        m.block(gx + thick * 0.5 + 0.32, cy + 1.75, cz - 1.85, 0.18, 0.26, 3.7, gold)
        m.block(gx + thick * 0.5 + 0.36, cy, cz - 0.65, 0.22, 1.3, 1.3, gold)


def add_bay_turret(m, x0, x1, y0, y1, z_wall, z_spire, brick, stone, copper, gold, dark, lod, ornate_se=False):
    """Projecting Gothic bay-window turret on the south flank with steep green-copper spire."""
    cx = 0.5 * (x0 + x1)
    cy = 0.5 * (y0 + y1)
    w = x1 - x0
    d = y1 - y0
    m.block(cx, cy, BASE, w, d, -BASE + z_wall, brick)
    # Carved sandstone frieze & window belt
    m.block(cx, cy, z_wall - 1.2, w + 0.45, d + 0.45, 1.25, stone)
    m.block(cx, cy, 4.5, w + 0.30, d + 0.30, 0.55, stone)
    m.block(cx, cy, 9.2, w + 0.30, d + 0.30, 0.55, stone)
    if lod < 2:
        # Dark Gothic windows on south face
        m.block(cx, y0 - 0.12, 5.4, w * 0.58, 0.30, 3.2, dark)
        m.block(cx, y0 - 0.12, 10.0, w * 0.58, 0.30, 3.0, dark)
    # Steep green-copper pyramidal/hipped spire
    spire_h = z_spire - z_wall
    if ornate_se:
        # Prominent SE corner oriel turret with multi-stage copper spire & mini-lantern
        m.block(cx, cy, z_wall, w + 0.25, d + 0.25, spire_h * 0.48, copper, top=(w * 0.32, d * 0.32))
        n_s = (10, 8, 6)[lod]
        r_mid = min(w, d) * 0.24
        section(m, cx, cy, [
            (z_wall + spire_h * 0.44, r_mid * 1.1),
            (z_wall + spire_h * 0.62, r_mid * 0.85),
            (z_wall + spire_h * 0.68, r_mid * 1.05),
            (z_spire - 1.8, 0.14),
        ], copper, n_s)
        m.beam((cx, cy, z_spire - 1.9), (cx, cy, z_spire), 0.12, gold, sides=4, end_width=0.04)
        if lod < 2:
            # Corner sandstone pinnacles at base of spire
            for sx in (-1, 1):
                for sy in (-1, 1):
                    m.block(cx + sx * w * 0.44, cy + sy * d * 0.44, z_wall, 0.65, 0.65, 3.2, stone, top=(0.15, 0.15))
    else:
        m.block(cx, cy, z_wall, w + 0.25, d + 0.25, spire_h - 1.0, copper, top=(0.25, 0.25))
        m.beam((cx, cy, z_spire - 1.1), (cx, cy, z_spire), 0.10, gold, sides=4, end_width=0.04)


def build(m, lod):
    mats = make_materials()
    brick = mats["brick"]
    brick_dk = mats["brick_dk"]
    ochre = mats["ochre"]
    stone = mats["stone"]
    tile = mats["tile"]
    copper = mats["copper"]
    gold = mats["gold"]
    dark = mats["dark"]

    # --- 1. Main Central Hall (way/101134805: x=-26.0..+23.1, y=-6.2..+9.8, ridge 28.5 m) ---
    eave_main = 14.8
    rise_main = 13.7  # ridge 28.5 m
    m.block(-1.45, 1.8, BASE, 49.1, 16.0, -BASE + eave_main, brick)
    # Stone stringcourse & plinth moulding
    m.block(-1.45, 1.8, 0.0, 49.4, 16.3, 1.4, stone)
    m.block(-1.45, 1.8, eave_main - 0.5, 49.5, 16.4, 0.65, stone)
    # Steep red clay-tile roof
    add_gable_prism_x(m, -25.8, 22.9, 1.8, eave_main, 16.4, rise_main, tile)
    # Iconic ornate golden-ochre Late Gothic East Gable + astronomical clock (x=+22.9)
    add_ornate_gable_x(m, 22.9, 1.8, eave_main - 0.2, 16.0, rise_main + 1.4, 1.1,
                       ochre, brick, dark, lod, has_clock=True, gold=gold)
    # East wall Gothic windows & warm ochre sandstone portal frame (no bright white slab)
    if lod < 2:
        m.block(23.15, 1.8, 0.0, 0.45, 15.6, 1.4, stone)
        m.block(23.15, 1.8, 7.6, 0.45, 15.6, 0.55, ochre)
        for wy in (-4.0, -1.3, 1.8, 4.9, 7.6):
            m.block(23.22, wy, 3.0, 0.35, 1.75, 4.1, ochre)
            m.block(23.38, wy, 3.2, 0.35, 1.35, 3.6, dark)
            m.block(23.22, wy, 8.6, 0.35, 1.75, 4.5, ochre)
            m.block(23.38, wy, 8.8, 0.35, 1.35, 4.0, dark)
    # West stepped brick gable (x=-25.8)
    add_ornate_gable_x(m, -25.8, 1.8, eave_main - 0.2, 16.0, rise_main + 0.6, 1.0,
                       brick, brick_dk, dark, lod, has_clock=False)
    # Slender central ridge fleche (green copper)
    n_f = (8, 6, 6)[lod]
    section(m, 5.0, 1.8, [(27.5, 0.95), (31.5, 0.85), (32.5, 1.05), (37.2, 0.10)], copper, n_f)
    m.beam((5.0, 1.8, 37.0), (5.0, 1.8, 38.5), 0.09, gold, sides=4, end_width=0.03)

    # --- 2. South Wing (way/369084422: x=-26.0..+23.0, y=-15.5..-5.4, ridge 21.5 m) ---
    eave_s = 12.8
    rise_s = 8.7  # ridge 21.5 m
    m.block(-1.5, -10.45, BASE, 49.0, 10.1, -BASE + eave_s, brick)
    m.block(-1.5, -10.45, 0.0, 49.3, 10.4, 1.3, stone)
    m.block(-1.5, -10.45, eave_s - 0.5, 49.3, 10.4, 0.6, stone)
    add_gable_prism_x(m, -25.8, 22.8, -10.45, eave_s, 10.4, rise_s, tile)
    # Ornate east gable of south wing (continuation of the iconic east facade!)
    add_ornate_gable_x(m, 22.8, -10.45, eave_s - 0.2, 10.0, rise_s + 1.0, 0.95,
                       ochre, brick, dark, lod, has_clock=False)
    add_ornate_gable_x(m, -25.8, -10.45, eave_s - 0.2, 10.0, rise_s + 0.5, 0.90,
                       brick, brick_dk, dark, lod, has_clock=False)
    # South facade rhythmic Late Gothic windows & three ochre stepped dormer gables
    if lod < 2:
        for wx in (-15.5, -11.8, -8.2, 4.5, 8.5, 12.8):
            m.block(wx, -15.55, 3.0, 1.6, 0.35, 3.5, dark)
            m.block(wx, -15.55, 8.0, 1.7, 0.35, 3.6, dark)
        for dx in (-11.8, 8.5):
            # Ochre-plastered stepped Gothic dormer gable on the south roof slope
            m.block(dx, -15.0, eave_s - 0.2, 5.2, 0.9, 4.8, ochre)
            m.block(dx, -15.0, eave_s + 4.4, 3.0, 0.9, 2.8, ochre)
            m.block(dx, -15.0, eave_s + 7.0, 1.1, 0.9, 1.8, ochre, top=(0.3, 0.4))
            add_gable_prism_y(m, dx, -15.0, -10.5, eave_s, 5.2, 6.2, tile)

    # Three projecting Gothic bay-window turrets along the South facade (exact OSM rings!)
    # SE corner oriel turret (way/369084429: x=16.7..26.5, y=-17.3..-12.5) + east annex (way/101134839)
    add_bay_turret(m, 16.8, 26.4, -17.3, -12.5, 14.5, 32.5, brick, stone, copper, gold, dark, lod, ornate_se=True)
    m.block(24.75, -11.5, BASE, 3.7, 2.4, -BASE + 12.5, brick)
    m.block(24.75, -11.5, 12.5, 3.9, 2.6, 4.8, copper, top=(0.5, 0.5))
    # Mid-South bay turret (way/369084425: x=-4.9..+1.2, y=-17.8..-15.2)
    add_bay_turret(m, -4.9, 1.2, -17.8, -15.0, 14.0, 25.5, brick, stone, copper, gold, dark, lod)
    # SW corner bay turret (way/369084431: x=-26.5..-18.4, y=-18.0..-14.9)
    add_bay_turret(m, -26.4, -18.5, -18.0, -14.8, 13.8, 25.0, brick, stone, copper, gold, dark, lod)

    # --- 3. North Wing (way/369084430: x=+4.8..+23.2, y=+9.5..+17.3, ridge 21.5 m) ---
    eave_n = 12.8
    rise_n = 8.7
    m.block(14.0, 13.4, BASE, 18.4, 7.8, -BASE + eave_n, brick)
    m.block(14.0, 13.4, 0.0, 18.7, 8.1, 1.3, stone)
    add_gable_prism_x(m, 4.8, 23.0, 13.4, eave_n, 8.2, rise_n, tile)
    add_ornate_gable_x(m, 23.0, 13.4, eave_n - 0.2, 7.8, rise_n + 0.9, 0.9,
                       ochre, brick, dark, lod, has_clock=False)

    # --- 4. NW Rear Range (way/859819577 + way/859819578 + way/101138074) ---
    # Historic solid brick rear range filling x=-19.2..+4.9, y=+9.0..+17.5
    m.block(-7.15, 13.25, BASE, 24.1, 8.5, -BASE + 14.2, brick)
    m.block(-7.15, 13.25, 0.0, 24.4, 8.8, 1.3, stone)
    add_gable_prism_x(m, -19.2, 4.9, 13.25, 14.2, 8.8, 6.4, tile)
    # NW stair/passage annex (x=-25.4..-19.2, y=+8.3..+11.9)
    m.block(-22.3, 10.1, BASE, 6.2, 3.6, -BASE + 15.0, brick)
    m.block(-22.3, 10.1, 15.0, 6.4, 3.8, 3.2, tile, top=(2.4, 0.4))
    if lod < 2:
        for wx in (-15.0, -10.5, -6.0, -1.5, 9.0, 14.0, 18.8):
            m.block(wx, 17.45, 3.2, 1.5, 0.35, 3.2, dark)
            m.block(wx, 17.45, 8.2, 1.5, 0.35, 3.2, dark)

    # --- 5. Iconic 66 m Clock Tower (way/101131441: x=-25.4..-17.4, y=+0.9..+9.1) ---
    tx, ty = -21.4, 5.0
    # Massive square red-brick lower shaft (BASE..33.5 m)
    m.block(tx, ty, BASE, 8.2, 8.2, -BASE + 33.5, brick)
    # Stone quoin bands & Gothic recessed blind-arch panels on all four faces
    m.block(tx, ty, 24.5, 8.6, 8.6, 0.8, stone)
    m.block(tx, ty, 33.2, 9.0, 9.0, 1.1, stone)
    if lod < 2:
        # Four slender corner bartizan turrets at top of square brick shaft (32.5..39.5 m)
        for sx in (-1, 1):
            for sy in (-1, 1):
                bx = tx + sx * 4.05
                by = ty + sy * 4.05
                m.block(bx, by, 31.8, 1.75, 1.75, 4.5, stone)
                m.block(bx, by, 36.3, 1.95, 1.95, 3.4, copper, top=(0.15, 0.15))
        # Tall vertical dark recessed lancets on tower shaft
        for s in (-1.6, 1.6):
            m.block(tx + s, ty - 4.15, 16.0, 1.0, 0.25, 14.5, brick_dk)
            m.block(tx + s, ty + 4.15, 16.0, 1.0, 0.25, 14.5, brick_dk)
            m.block(tx - 4.15, ty + s, 16.0, 0.25, 1.0, 14.5, brick_dk)
            m.block(tx + 4.15, ty + s, 16.0, 0.25, 1.0, 14.5, brick_dk)

    # Octagonal Renaissance clock stage (34.0..42.8 m)
    n_t = (12, 8, 6)[lod]
    section(m, tx, ty, [(33.8, 4.2), (42.5, 4.0)], ochre, n_t)
    section(m, tx, ty, [(42.3, 4.45), (43.1, 4.45)], stone, n_t)
    # Four gilded clock dials on the octagonal clock stage (z = 38.5 m)
    if lod < 2:
        for dx, dy, w, d in ((0, -3.95, 2.4, 0.28), (0, 3.95, 2.4, 0.28),
                             (-3.95, 0, 0.28, 2.4), (3.95, 0, 0.28, 2.4)):
            m.block(tx + dx, ty + dy, 37.3, w, d, 2.4, dark)
            m.block(tx + dx * 1.02, ty + dy * 1.02, 37.9, max(0.22, w * 0.5), max(0.22, d * 0.5), 1.2, gold)

    # Iconic multi-tier patinated green-copper Baroque/Renaissance helmet (43.0..66.0 m)
    # 1. Lower onion/bell cupola (43.0..50.2 m)
    section(m, tx, ty, [
        (43.0, 4.25),
        (44.6, 4.35),
        (46.8, 3.60),
        (49.0, 2.15),
        (50.2, 2.35),
    ], copper, n_t)
    # 2. Open colonnaded octagonal lantern (50.2..55.4 m)
    section(m, tx, ty, [(50.2, 1.85), (55.2, 1.80)], dark, n_t)
    if lod < 2:
        for i in range(8):
            ang = i * math.tau / 8.0
            m.beam((tx + math.cos(ang) * 2.15, ty + math.sin(ang) * 2.15, 50.2),
                   (tx + math.cos(ang) * 2.15, ty + math.sin(ang) * 2.15, 55.3),
                   0.30, stone, sides=4)
    # 3. Upper onion cupola + slender needle spire (55.2..64.0 m)
    section(m, tx, ty, [
        (55.2, 2.45),
        (56.6, 2.55),
        (58.4, 1.85),
        (59.8, 0.90),
        (61.0, 0.95),
        (64.0, 0.16),
    ], copper, n_t)
    # Gilded orb & finial spire to 66.0 m
    m.beam((tx, ty, 63.8), (tx, ty, 66.0), 0.14, gold, sides=4, end_width=0.04)
    section(m, tx, ty, [(64.3, 0.36), (64.7, 0.52), (65.1, 0.36)], gold, 6)


if __name__ == "__main__":
    export("wroclaw-town-hall", SIZE, build)
