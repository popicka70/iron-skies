"""Malbork Castle (Ordensburg Marienburg), Pomerania (spec 0010 R16b, poland-west-1944).

13th-15th century Teutonic Order Brick Gothic fortress on the eastern bank of
the Nogat River — the largest brick castle in Europe:
  - High Castle (Zamek Wysoki, 1276-1344): four-storey square monastic convent
    quadrangle around the cloister courtyard, Church of the Blessed Virgin Mary
    with ornate stepped Gothic gables, massive square crenellated Main Keep
    Tower (~54 m above castle terrace), and the freestanding Gdanisko (Dansker)
    defensive tower linked by a tall arched brick bridge toward the Nogat.
  - Grand Master's Palace (Palac Wielkich Mistrzow, 1330-1399): towering Brick
    Gothic riverfront palace with slender vertical buttress piers, recessed
    Summer/Winter Refectory windows, machicolated corner turret and huge steep
    hipped terracotta roof.
  - Middle Castle (Zamek Sredni): vast U-shaped Brick Gothic ranges (Grand
    Refectory west wing, Infirmary east wing, north gatehouse range) enclosing
    the wide Middle Castle courtyard.
  - Outer Defensive Brick Curtain Walls & Bastions along the Nogat waterfront
    and east moat, including the iconic paired conical-roofed Bridge Gate
    Towers (Baszty Mostowe), timber-roofed hurdycje galleries, and corner
    flanking towers.

Mid-1944 state: fully intact following Conrad Steinbrecht's 1882-1944
restoration (over 50% was later destroyed in the Jan-Mar 1945 siege). Plain
architectural exterior only — no occupation flags, banners or insignia.

OSM anchor: relation/6436433 ('Zamek w Malborku') in pinned
pomorskie-261201.osm.pbf; oriented envelope 281.846 x 176.131 m, +X bearing
22.693 deg (NNE along the Nogat riverfront), +Y bearing 292.69 deg (WNW toward
the Nogat).

Height source: europe-30m-tiles-1944 (30 m Copernicus GLO-30; High Castle
terrace ~25.4 m MSL, Middle Castle ~22.2 m, Nogat bank 10.0..14.3 m). Grade
datum set at the High Castle courtyard (-32, -28) with the Nogat outer ramparts
and Bridge Towers stepped down -9 m onto the lower riverbank terrace and
-24.0 m deep brick footings throughout to eliminate floating on the river bluff.
"""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from landmark_mesh import export, material
from masonry import section

SIZE = (281.846, 176.131)
BASE = -24.0

# Simplified exterior perimeter of relation/6436433 in local metres (CCW)
OUTER_RING = [
    (-129.6, 61.1), (-135.5, 52.4), (-140.9, 36.1), (-138.9, 12.4),
    (-116.5, 10.6), (-95.2, 16.0), (-89.1, -14.2), (-75.0, -81.7),
    (-69.5, -85.5), (-16.3, -88.0), (44.7, -85.9), (140.5, -75.0),
    (139.0, -27.0), (140.5, 22.0), (124.5, 24.0), (123.5, 45.0),
    (118.4, 67.3), (109.4, 76.1), (87.0, 80.3), (-11.0, 80.3),
    (-16.2, 87.4), (-21.0, 80.5), (-30.5, 80.0), (-36.1, 87.4),
    (-40.2, 79.2), (-107.4, 69.9),
]


def make_materials():
    return {
        # Authentic deep Baltic Teutonic red brick (calibrated on Godot midday capture!)
        "brick": material("MalborkBrick", (0.145, 0.046, 0.030), 0.92),
        "brick_dk": material("MalborkBrickDark", (0.095, 0.030, 0.020), 0.94),
        "brick_lt": material("MalborkBrickWarm", (0.18, 0.060, 0.038), 0.90),
        "tile": material("MalborkClayTile", (0.20, 0.058, 0.028), 0.85),
        "timber": material("MalborkTimberWall", (0.09, 0.065, 0.045), 0.92),
        "stone": material("MalborkStoneTrim", (0.34, 0.32, 0.28), 0.91),
        "copper": material("MalborkPatinaCopper", (0.09, 0.25, 0.19), 0.50, metallic=0.35),
        "earth": material("MalborkCourtGround", (0.16, 0.145, 0.115), 0.96),
        "dark": material("MalborkWindow", (0.028, 0.030, 0.036), 0.78),
    }


def add_gable_roof(m, cx, cy, z0, length, width, rise, along_x, mat, *, hip_frac=0.92):
    if along_x:
        m.block(cx, cy, z0, length, width, rise, mat, top=(length * hip_frac, 0.35))
    else:
        m.block(cx, cy, z0, width, length, rise, mat, top=(0.35, length * hip_frac))


def add_gothic_gable_wall(m, cx, cy, z0, span, thick, rise, along_x, mat, trim, lod):
    """Brick Gothic stepped gable with vertical blind-tracery pinnacles."""
    tiers = [(1.0, 0.0, 0.36), (0.72, 0.36, 0.68), (0.42, 0.68, 0.92), (0.18, 0.92, 1.0)]
    for frac, t0, t1 in tiers:
        zb = z0 + t0 * rise
        hh = (t1 - t0) * rise
        w = span * frac
        if along_x:
            m.block(cx, cy, zb, w, thick, hh, mat)
        else:
            m.block(cx, cy, zb, thick, w, hh, mat)
    if lod == 0:
        for s in (-0.42, -0.22, 0.0, 0.22, 0.42):
            h_pin = rise * (1.05 - abs(s) * 1.45)
            px = cx + (s * span if along_x else 0.0)
            py = cy + (0.0 if along_x else s * span)
            m.block(px, py, z0 + h_pin, 0.75, 0.75, 2.2, trim)


def add_windows_along(m, x0, y0, x1, y1, nx, ny, z_levels, count, w, h, dark, lod):
    if lod >= 2:
        return
    dx, dy = x1 - x0, y1 - y0
    yaw = math.atan2(dy, dx)
    ca, sa = math.cos(yaw), math.sin(yaw)
    hw, hd = w / 2.0, 0.16
    for i in range(count):
        f = (i + 0.5) / count
        px = x0 + dx * f + nx * 0.14
        py = y0 + dy * f + ny * 0.14
        for z in z_levels:
            corners = [(-1, -1), (1, -1), (1, 1), (-1, 1)]
            low = [(px + ca * u * hw - sa * v * hd, py + sa * u * hw + ca * v * hd, z) for u, v in corners]
            high = [(px + ca * u * hw - sa * v * hd, py + sa * u * hw + ca * v * hd, z + h) for u, v in corners]
            m.prism(low, high, dark)


def build(m, lod):
    mats = make_materials()
    brick = mats["brick"]
    brick_dk = mats["brick_dk"]
    brick_lt = mats["brick_lt"]
    tile = mats["tile"]
    timber = mats["timber"]
    stone = mats["stone"]
    copper = mats["copper"]
    earth = mats["earth"]
    dark = mats["dark"]

    # --- 1. Outer Defensive Brick Curtain Wall Circuit & Terraced Castle Grounds ---
    # Curtain wall crest steps smoothly from lower Nogat bank (z=-1.5) to upper east moat (z=+3.5)
    n_r = len(OUTER_RING)
    wall_t = 2.6
    # Hidden earth ground plate at BASE+1 to keep relation/6436433 plan fit solid without bright aprons
    m.add([(x, y, BASE) for x, y in OUTER_RING] + [(x, y, BASE + 1.0) for x, y in OUTER_RING],
          [tuple(reversed(range(n_r))), tuple(range(n_r, 2 * n_r))], earth)
    # Build brick outer curtain wall segments with roofed wall-walk (hurdycje)
    for i in range(n_r):
        x0, y0 = OUTER_RING[i]
        x1, y1 = OUTER_RING[(i + 1) % n_r]
        seg = math.hypot(x1 - x0, y1 - y0)
        if seg < 1.0:
            continue
        mx, my = (x0 + x1) / 2.0, (y0 + y1) / 2.0
        # Riverfront (+Y > 40) sits on lower Nogat terrace; east moat (-Y) sits higher
        z_top = -0.5 if my > 45.0 else (2.5 if my > -15.0 else 4.0)
        yaw = math.atan2(y1 - y0, x1 - x0)
        ca, sa = math.cos(yaw), math.sin(yaw)
        hl, hw = seg / 2.0 + 0.3, wall_t / 2.0
        corners = [(-1, -1), (1, -1), (1, 1), (-1, 1)]
        low = [(mx + ca * u * hl - sa * v * hw, my + sa * u * hl + ca * v * hw, BASE) for u, v in corners]
        high = [(mx + ca * u * hl - sa * v * hw, my + sa * u * hl + ca * v * hw, z_top) for u, v in corners]
        m.prism(low, high, brick)
        # Red-tile wall-walk coping roof along curtain walls
        top_r = [(mx + ca * u * hl - sa * v * 0.25, my + sa * u * hl + ca * v * 0.25, z_top + 1.8) for u, v in corners]
        m.prism(high, top_r, tile)

    # Muted courtyard ground slabs inside High Castle & Middle Castle (no terrain poke-through)
    m.block(-32.0, -28.0, -3.0, 56.0, 56.0, 3.0, earth)   # High Castle courtyard (z = 0.0)
    m.block(84.0, -28.0, -5.0, 82.0, 74.0, 2.5, earth)   # Middle Castle courtyard (z = -2.5)

    # --- 2. HIGH CASTLE (Zamek Wysoki, x=-68..+2, y=-62..+6) ---
    # 4-wing brick monastic convent enclosing inner courtyard (-50..-14, -44..-12)
    hc_eave = 19.5
    hc_rise = 12.5
    # West wing (facing Nogat, x=-68..-10, y=-12..+6)
    m.block(-34.0, -3.0, BASE, 68.0, 16.5, -BASE + hc_eave, brick)
    add_gable_roof(m, -34.0, -3.0, hc_eave, 68.4, 17.0, hc_rise, True, tile, hip_frac=0.96)
    add_windows_along(m, -63.0, 5.3, -4.0, 5.3, 0.0, 1.0, (5.0, 11.5, 16.0), 10, 1.8, 3.4, dark, lod)
    # South wing (x=-68..-50, y=-62..+5)
    m.block(-59.0, -29.0, BASE, 17.5, 65.0, -BASE + hc_eave, brick)
    add_gable_roof(m, -59.0, -29.0, hc_eave, 65.4, 18.0, hc_rise, False, tile, hip_frac=0.96)
    add_gothic_gable_wall(m, -59.0, -61.5, hc_eave, 17.8, 1.3, hc_rise + 1.8, True, brick_lt, brick_dk, lod)
    add_gothic_gable_wall(m, -59.0, 5.2, hc_eave, 17.8, 1.3, hc_rise + 1.8, True, brick_lt, brick_dk, lod)
    # East wing (x=-66..+2, y=-62..-44)
    m.block(-32.0, -53.0, BASE, 66.0, 17.5, -BASE + hc_eave, brick)
    add_gable_roof(m, -32.0, -53.0, hc_eave, 66.4, 18.0, hc_rise, True, tile, hip_frac=0.96)
    # North wing (connecting toward Middle Castle, x=-16..+2, y=-62..+5)
    m.block(-7.0, -29.0, BASE, 17.5, 65.0, -BASE + hc_eave, brick)
    add_gable_roof(m, -7.0, -29.0, hc_eave, 65.4, 18.0, hc_rise, False, tile, hip_frac=0.96)
    add_gothic_gable_wall(m, -7.0, 5.2, hc_eave, 17.8, 1.3, hc_rise + 1.8, True, brick_lt, brick_dk, lod)

    # 2a. Church of the Blessed Virgin Mary (projecting NE choir, x=-10..+24, y=-76..-48)
    m.block(6.0, -61.0, BASE, 32.0, 19.0, -BASE + 22.0, brick_lt)
    add_gable_roof(m, 6.0, -61.0, 22.0, 32.4, 19.6, 13.0, True, tile, hip_frac=0.94)
    section(m, 22.0, -61.0, [(BASE, 9.4), (22.0, 9.4)], brick_lt, 6)
    section(m, 22.0, -61.0, [(22.0, 9.6), (34.8, 0.25)], tile, 6)
    add_gothic_gable_wall(m, -9.8, -61.0, 22.0, 19.4, 1.3, 14.2, False, brick_lt, brick_dk, lod)
    add_windows_along(m, -6.0, -70.6, 18.0, -70.6, 0.0, -1.0, (9.0,), 5, 2.2, 10.5, dark, lod)

    # 2b. High Castle Main Keep Tower (Wieza Glowna, x=-13, y=-51, rising to 52 m!)
    # Massive crenellated brick watchtower dominating Malbork's skyline (malbork_flickr1.jpg!)
    kx, ky = -13.5, -51.5
    m.block(kx, ky, BASE, 12.8, 12.8, -BASE + 40.5, brick)
    m.block(kx, ky, 40.2, 13.6, 13.6, 1.2, brick_dk)
    # Upper crenellated watch stage (41.4 .. 49.5 m)
    m.block(kx, ky, 41.4, 10.6, 10.6, 8.2, brick_lt)
    m.block(kx, ky, 49.4, 11.4, 11.4, 0.9, brick_dk)
    # Corner merlons & crenellations atop the Main Tower (49.5..51.8 m)
    if lod < 2:
        for dx in (-4.8, 0.0, 4.8):
            for dy in (-4.8, 4.8):
                m.block(kx + dx, ky + dy, 50.3, 1.6, 1.1, 1.6, brick)
        for dy in (-1.8, 1.8):
            for dx in (-4.8, 4.8):
                m.block(kx + dx, ky + dy, 50.3, 1.1, 1.6, 1.6, brick)
        for u in (-2.4, 2.4):
            for dx, dy, wx, wy in ((u, -5.4, 1.4, 0.3), (u, 5.4, 1.4, 0.3),
                                   (-5.4, u, 0.3, 1.4), (5.4, u, 0.3, 1.4)):
                m.block(kx + dx, ky + dy, 43.2, wx, wy, 3.6, dark)

    # 2c. Gdanisko / Dansker Tower (x=-92, y=+23.5, massive freestanding brick tower!)
    # Connected to High Castle by the tall arched defensive gallery bridge (x=-85..-58, y=+6..+18)
    dx_t, dy_t = -92.0, 23.5
    m.block(dx_t, dy_t, BASE, 14.5, 15.0, -BASE + 16.5, brick_dk)
    m.block(dx_t, dy_t, 16.2, 15.6, 16.0, 3.8, brick)  # overhanging machicolated top storey
    m.block(dx_t, dy_t, 20.0, 16.0, 16.4, 12.2, tile, top=(4.5, 0.4))
    add_windows_along(m, dx_t - 6.0, dy_t + 8.1, dx_t + 6.0, dy_t + 8.1, 0.0, 1.0, (17.2,), 4, 1.2, 1.8, dark, lod)
    # Tall brick arched gallery bridge linking Gdanisko to High Castle
    byaw = math.atan2(6.0 - 20.0, -56.0 - (-85.0))
    ca, sa = math.cos(byaw), math.sin(byaw)
    bmx, bmy = -71.0, 13.0
    blen, bw = 34.0, 5.2
    corners = [(-1, -1), (1, -1), (1, 1), (-1, 1)]
    # Bridge gallery upper deck (z = 11..16.5 m) + steep tile roof (16.5..21.5 m)
    low = [(bmx + ca * u * blen / 2 - sa * v * bw / 2, bmy + sa * u * blen / 2 + ca * v * bw / 2, 11.0) for u, v in corners]
    high = [(bmx + ca * u * blen / 2 - sa * v * bw / 2, bmy + sa * u * blen / 2 + ca * v * bw / 2, 16.5) for u, v in corners]
    top_b = [(bmx + ca * u * blen / 2 - sa * v * 0.2, bmy + sa * u * blen / 2 + ca * v * 0.2, 21.5) for u, v in corners]
    m.prism(low, high, brick)
    m.prism(high, top_b, tile)
    # Four heavy brick bridge piers descending to BASE
    for f in (-0.36, -0.12, 0.12, 0.36):
        px, py = bmx + ca * f * blen, bmy + sa * f * blen
        m.block(px, py, BASE, 3.8, 4.6, -BASE + 12.0, brick_dk)

    # --- 3. GRAND MASTER'S PALACE (Palac Wielkich Mistrzow, x=+27..+53, y=-2..+52) ---
    # Jewel of secular Brick Gothic overlooking the Nogat (left of malbork_flickr1.jpg!)
    gx, gy = 40.0, 26.0
    m.block(gx, gy, BASE, 25.5, 50.0, -BASE + 21.0, brick_lt)
    # Tall slender Gothic facade buttress piers along the Nogat riverfront (+Y = +51 m)
    if lod < 2:
        for bx in (29.5, 34.0, 38.5, 43.0, 47.5, 51.5):
            m.block(bx, 51.4, BASE, 1.35, 1.9, -BASE + 21.2, brick)
            if bx < 50.0:
                m.block(bx + 2.25, 51.1, 6.5, 2.4, 0.35, 12.5, dark)
    # Overhanging machicolated wall-walk cornice & huge steep hipped terracotta roof (to 35 m!)
    m.block(gx, gy, 20.6, 26.8, 51.4, 1.2, brick_dk)
    add_gable_roof(m, gx, gy, 21.8, 52.0, 27.2, 13.5, False, tile, hip_frac=0.52)
    # Slender corner watch turret on the Palace riverfront (visible in malbork_nogat.jpg!)
    section(m, 27.5, 50.5, [(BASE, 3.6), (22.5, 3.6), (24.5, 4.1)], brick, (12, 8, 6)[lod])
    section(m, 27.5, 50.5, [(24.5, 4.2), (33.0, 0.15)], tile, (12, 8, 6)[lod])

    # --- 4. MIDDLE CASTLE (Zamek Sredni, x=+38..+130, y=-80..+24) ---
    mc_eave = 15.5
    mc_rise = 10.5
    # West Wing — Grand Refectory (x=+52..+130, y=+1..+24)
    m.block(91.0, 12.5, BASE, 78.0, 21.5, -BASE + mc_eave + 1.5, brick)
    add_gable_roof(m, 91.0, 12.5, mc_eave + 1.5, 78.6, 22.0, mc_rise + 1.0, True, tile, hip_frac=0.95)
    add_gothic_gable_wall(m, 130.0, 12.5, mc_eave + 1.5, 21.8, 1.3, mc_rise + 2.2, False, brick_lt, brick_dk, lod)
    add_windows_along(m, 58.0, 23.4, 124.0, 23.4, 0.0, 1.0, (4.5, 10.5), 11, 2.0, 3.8, dark, lod)
    # East Wing — Infirmary & Guest Quarters (x=+38..+130, y=-80..-60)
    m.block(84.0, -70.0, BASE, 91.0, 18.5, -BASE + mc_eave, brick)
    add_gable_roof(m, 84.0, -70.0, mc_eave, 91.4, 19.0, mc_rise, True, tile, hip_frac=0.95)
    add_gothic_gable_wall(m, 129.5, -70.0, mc_eave, 18.8, 1.2, mc_rise + 1.8, False, brick_lt, brick_dk, lod)
    add_gothic_gable_wall(m, 38.5, -70.0, mc_eave, 18.8, 1.2, mc_rise + 1.8, False, brick_lt, brick_dk, lod)
    # North Closing Wing / Gatehouse Range (x=+114..+130, y=-62..+5)
    m.block(122.0, -28.0, BASE, 16.0, 68.0, -BASE + 13.5, brick)
    add_gable_roof(m, 122.0, -28.0, 13.5, 68.4, 16.4, 8.5, False, tile, hip_frac=0.92)

    # --- 5. ICONIC PERIMETER TOWERS ON THE NOGAT & MOAT ---
    # 5a. Twin Bridge Gate Towers (Baszty Mostowe, x=-35 & -16, y=+83 — dead center in malbork_nogat.jpg!)
    n_t = (16, 12, 8)[lod]
    for bx in (-35.5, -16.0):
        section(m, bx, 83.2, [(BASE, 5.4), (-10.0, 5.2), (1.8, 5.0)], brick, n_t)
        section(m, bx, 83.2, [(1.6, 5.3), (2.3, 5.3)], brick_dk, n_t)
        # Tall steep conical terracotta roofs (z = 2.3 .. 14.8 m, 24 m above Nogat riverbank!)
        section(m, bx, 83.2, [(2.3, 5.5), (14.8, 0.15)], tile, n_t)
    # Connecting brick gatehouse arch between the twin Bridge Towers
    m.block(-25.8, 81.5, BASE, 10.5, 6.5, -BASE + 3.2, brick_dk)
    m.block(-25.8, 81.5, 3.2, 11.0, 7.0, 3.2, tile, top=(10.5, 0.3))

    # 5b. Perimeter Corner Bastion Towers (Sperlinek, Dietricha, Klesza, NE bastion)
    for tx, ty, r_t, z_eave, z_tip, is_round in [
        (-122.0, 5.5, 5.0, 8.5, 17.5, False),    # Baszta Sperlinek (SW)
        (-70.0, -77.0, 4.4, 11.0, 19.5, False),  # Baszta Dietricha (SE)
        (22.5, -72.0, 5.5, 13.5, 22.5, False),   # Wieza Klesza (East)
        (114.5, 67.5, 5.2, 5.5, 15.5, True),     # NW Nogat bastion tower
        (138.5, 21.0, 4.5, 9.5, 17.0, True),     # North moat flank tower
        (138.5, -73.5, 4.5, 11.0, 18.5, False),  # NE corner tower
    ]:
        if is_round:
            section(m, tx, ty, [(BASE, r_t), (z_eave, r_t)], brick, n_t)
            section(m, tx, ty, [(z_eave, r_t * 1.08), (z_tip, 0.15)], tile, n_t)
        else:
            m.block(tx, ty, BASE, r_t * 1.85, r_t * 1.85, -BASE + z_eave, brick)
            m.block(tx, ty, z_eave, r_t * 2.0, r_t * 2.0, z_tip - z_eave, tile, top=(0.25, 0.25))


if __name__ == "__main__":
    export("malbork-castle", SIZE, build, grade=(-32.0, -28.0))
