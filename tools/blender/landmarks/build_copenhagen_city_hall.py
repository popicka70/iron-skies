"""Copenhagen City Hall (Koebenhavns Raadhus), Copenhagen (spec 0010 R15, denmark-norway-1944).

Martin Nyrop, 1892-1905 (Danish National Romanticism inspired by Siena's Palazzo Pubblico
and medieval Nordic brick architecture): hand-sorted dark red-brown brick over granite
plinth, blue-black slate pitched roofs with stepped crenellated brick ridge parapets,
gilded Bishop Absalon canopy above the Raadhuspladsen entrance, corner copper-capped
oriels, glass-roofed indoor front hall (Raadhushallen), open rear garden courtyard
(Raadhushaven), four slender copper fleches, and the iconic 105.6 m NE Clock Tower.

Mid-1944 state: completely intact under German occupation. Plain architectural exterior
only (no flags or banners).

OSM anchor: relation/52142 in the pinned Denmark extract (denmark-261204.osm.pbf),
7,878.9 m2 net footprint (9,790.7 m2 outer ring minus 1,911.8 m2 open Raadhushaven inner
courtyard), oriented envelope 130.289 x 77.216 m, +X bearing 118.6143 deg (-X WNW facing
Raadhuspladsen, +X ESE rear wing, +Y NNE bearing the 105.6 m Clock Tower).

Height source: europe-30m-tiles-1944 (Copernicus DEM GLO-30; H0 = 3.88 m MSL, 80 m span
2.22..11.49 m MSL). Deep -10.0 m granite footings; no flat apron.
"""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from landmark_mesh import export, material
from masonry import section

SIZE = (130.289, 77.216)
BASE = -10.0


def make_materials():
    return {
        # Noon-calibrated dark Danish hand-molded red-brown brick (never reads pink)
        "brick": material("CphRadhusBrick", (0.20, 0.082, 0.058), 0.88),
        "brick_dark": material("CphRadhusBrickDark", (0.14, 0.058, 0.044), 0.90),
        "granite": material("CphRadhusGranite", (0.14, 0.135, 0.125), 0.92),
        "trim": material("CphRadhusSandstone", (0.40, 0.37, 0.31), 0.85),
        "slate": material("CphRadhusSlate", (0.10, 0.11, 0.13), 0.74),
        "copper": material("CphRadhusCopper", (0.14, 0.31, 0.24), 0.48, metallic=0.34),
        "gold": material("CphRadhusGold", (0.66, 0.49, 0.14), 0.30, metallic=0.82),
        "glass": material("CphRadhusGlass", (0.04, 0.05, 0.07), 0.30),
        "skylight": material("CphRadhusSkylight", (0.13, 0.17, 0.20), 0.28, metallic=0.15),
    }


def add_wing(m, cx, cy, sx, sy, wall_h, roof_h, mats, *, axis="x", hip=0.82):
    """Brick wing with granite plinth, sandstone frieze, cornice and steep slate roof."""
    m.block(cx, cy, BASE, sx + 0.4, sy + 0.4, -BASE + 3.2, mats["granite"])
    m.block(cx, cy, 3.2, sx, sy, wall_h - 3.2, mats["brick"])
    # Decorative pale sandstone attic frieze band below eave (visible in cityhall_2.jpg!)
    m.block(cx, cy, wall_h - 2.6, sx + 0.25, sy + 0.25, 1.5, mats["trim"])
    m.block(cx, cy, wall_h - 0.5, sx + 0.85, sy + 0.85, 0.85, mats["brick_dark"])
    zr = wall_h + 0.35
    if axis == "x":
        top = (sx * hip, max(0.7, sy * 0.08))
    else:
        top = (max(0.7, sx * 0.08), sy * hip)
    m.block(cx, cy, zr, sx + 0.5, sy + 0.5, roof_h, mats["slate"], top=top)


def add_windows(m, x, y, nx, ny, span, count, z_rows, glass, trim, lod):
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
            sx = abs(tx) * w + abs(nx) * 0.24
            sy = abs(ty) * w + abs(ny) * 0.24
            m.block(wx, wy, z0, sx, sy, h, glass)
            if lod == 0:
                # Subtle stone lintel / sill accent
                m.block(wx + nx * 0.04, wy + ny * 0.04, z0 - 0.22, sx * 1.12, sy * 1.12, 0.22, trim)


def add_turret_fleche(m, cx, cy, z0, h_total, mats, lod):
    """Slender brick-and-copper secondary roof fleche (cityhall_1/2/3.jpg)."""
    brick = mats["brick"]
    copper = mats["copper"]
    gold = mats["gold"]
    glass = mats["glass"]
    h_shaft = h_total * 0.38
    m.block(cx, cy, z0, 3.6, 3.6, h_shaft, brick)
    m.block(cx, cy, z0 + h_shaft, 4.1, 4.1, 0.5, mats["brick_dark"])
    # Open copper-roofed lantern
    z1 = z0 + h_shaft + 0.5
    m.block(cx, cy, z1, 2.8, 2.8, 3.6, glass)
    for sx in (-1, 1):
        for sy in (-1, 1):
            m.block(cx + sx * 1.35, cy + sy * 1.35, z1, 0.55, 0.55, 3.6, brick)
    # Steep green-copper needle spire
    z2 = z1 + 3.6
    h_sp = max(4.0, (z0 + h_total) - z2 - 1.2)
    m.block(cx, cy, z2, 3.6, 3.6, h_sp, copper, top=(0.25, 0.25))
    m.beam((cx, cy, z2 + h_sp), (cx, cy, z0 + h_total), 0.16, gold, sides=4, end_width=0.06)


def add_clock_tower(m, tx, ty, mats, lod):
    """Martin Nyrop's 105.6 m NE Clock Tower (Raadhustaarnet)."""
    brick = mats["brick"]
    bdark = mats["brick_dark"]
    granite = mats["granite"]
    trim = mats["trim"]
    copper = mats["copper"]
    gold = mats["gold"]
    glass = mats["glass"]

    # 1. Massive square red-brick tower shaft (10.8 x 10.8 m, z = BASE..57.0 m)
    m.block(tx, ty, BASE, 11.4, 11.4, -BASE + 4.0, granite)
    m.block(tx, ty, 4.0, 10.8, 10.8, 53.0, brick)
    # Recessed vertical brick shaft slit windows
    if lod < 2:
        for wz in (26.0, 35.0, 44.0, 51.0):
            for dx, dy in ((-1, 0), (1, 0), (0, -1), (0, 1)):
                m.block(tx + dx * 5.45, ty + dy * 5.45, wz,
                        0.26 if dx else 1.4, 0.26 if dy else 1.4, 3.6, glass)

    # 2. Corbelled brick gallery & machicolation cornice (z = 56.5..59.8 m)
    m.block(tx, ty, 56.5, 11.6, 11.6, 1.5, bdark, top=(12.2, 12.2))
    m.block(tx, ty, 58.0, 12.2, 12.2, 1.8, brick)

    # 3. Clock & Belfry Stage (z = 59.8..69.6 m) with four gilded-frame clock faces
    m.block(tx, ty, 59.8, 11.4, 11.4, 8.6, brick)
    # Pale sandstone arcade frieze right under the copper eaves (prominent in cityhall_2.jpg!)
    m.block(tx, ty, 68.4, 11.7, 11.7, 1.4, trim)
    # Four clock faces (gold-bordered dark dials — unlit wartime 1944)
    for dx, dy in ((-1, 0), (1, 0), (0, -1), (0, 1)):
        cx_d, cy_d = tx + dx * 5.76, ty + dy * 5.76
        m.block(cx_d, cy_d, 61.6, 0.24 if dx else 4.6, 0.24 if dy else 4.6, 4.6, gold)
        m.block(cx_d + dx * 0.08, cy_d + dy * 0.08, 62.1,
                0.22 if dx else 3.6, 0.22 if dy else 3.6, 3.6, glass)

    # 4. Flared green-copper pyramidal roof stage (z = 69.8..78.5 m)
    m.block(tx, ty, 69.8, 12.6, 12.6, 4.2, copper, top=(8.6, 8.6))
    m.block(tx, ty, 74.0, 8.6, 8.6, 4.5, copper, top=(6.6, 6.6))
    # Small corner gable dormers at z = 71..75 m (LOD0)
    if lod == 0:
        for dx, dy in ((-1, 0), (1, 0), (0, -1), (0, 1)):
            m.block(tx + dx * 5.0, ty + dy * 5.0, 70.8,
                    1.6 if dx else 2.2, 1.6 if dy else 2.2, 3.4, copper,
                    top=(0.8 if dx else 0.6, 0.8 if dy else 0.6))

    # 5. Open copper belfry lantern stage (z = 78.5..85.8 m)
    n_s = (12, 8, 6)[lod]
    section(m, tx, ty, [(78.5, 3.2), (84.8, 2.9)], copper, n_s)
    if lod < 2:
        for k in range(4):
            a = k * math.pi / 2.0
            m.block(tx + 3.0 * math.cos(a), ty + 3.0 * math.sin(a), 79.6,
                    0.35 if abs(math.cos(a)) > 0.5 else 1.8,
                    0.35 if abs(math.sin(a)) > 0.5 else 1.8, 4.2, glass)
    section(m, tx, ty, [(84.8, 3.5), (85.8, 3.5)], copper, n_s)

    # 6. Slender octagonal green-copper needle spire + gilded finial to 105.6 m!
    section(m, tx, ty, [
        (85.8, 3.15), (90.0, 2.25), (96.0, 1.25), (102.0, 0.42), (103.6, 0.18),
    ], copper, n_s)
    # Gilded crown orb & weathervane to exact 105.6 m
    section(m, tx, ty, [(103.5, 0.42), (104.1, 0.42)], gold, 8)
    m.beam((tx, ty, 103.8), (tx, ty, 105.6), 0.18, gold, sides=6, end_width=0.06)


def build(m, lod):
    mats = make_materials()
    brick = mats["brick"]
    bdark = mats["brick_dark"]
    trim = mats["trim"]
    slate = mats["slate"]
    copper = mats["copper"]
    gold = mats["gold"]
    glass = mats["glass"]

    # =========================================================================
    # 1. MAIN FRONT BLOCK FACING RAADHUSPLADSEN (-X = -65.14..-47.0, y = -38.3..+36.9)
    # =========================================================================
    add_wing(m, -56.1, -0.7, 18.1, 75.2, 20.6, 8.8, mats, axis="y", hip=0.88)

    # Iconic stepped crenellated red-brick ridge parapet along front & south front-wing ridges (cityhall_1/2/3.jpg!)
    if lod < 2:
        parapet_x = -52.2
        m.block(parapet_x, -0.7, 25.0, 1.6, 62.0, 5.2, brick)
        n_merlons = 15 if lod == 0 else 8
        for i in range(n_merlons):
            my = -30.0 + (i + 0.5) * (60.0 / n_merlons)
            m.block(parapet_x, my, 30.2, 1.8, 2.0, 2.4, brick)
        # Side parapet returning along south front wing toward cross-gable
        m.block(-34.0, -34.2, 24.4, 34.0, 1.5, 4.4, brick)
        n_sm = 8 if lod == 0 else 4
        for i in range(n_sm):
            mx = -50.0 + (i + 0.5) * (32.0 / n_sm)
            m.block(mx, -34.2, 28.8, 1.9, 1.7, 2.2, brick)
    # Central copper wave crest / shield over front entrance roof
    m.block(-62.0, -0.7, 22.8, 1.2, 7.6, 3.8, copper, top=(1.0, 3.2))

    # Gilded Bishop Absalon statue & copper canopy above the main Raadhuspladsen arched portal
    m.block(-65.4, -0.7, 0.0, 1.0, 6.2, 7.2, bdark)
    m.block(-65.7, -0.7, 0.0, 0.6, 4.0, 5.8, glass)
    # Balcony + Absalon gilded figure + copper baldachin
    m.block(-65.8, -0.7, 8.6, 1.6, 5.8, 0.8, trim)
    m.block(-65.7, -0.7, 9.6, 1.2, 2.2, 4.4, gold)
    m.block(-65.8, -0.7, 14.0, 1.8, 3.0, 1.8, copper, top=(0.5, 0.8))

    # Two projecting corner bay-window oriels with copper pyramidal caps (cityhall_1/2.jpg!)
    for sy in (-1, 1):
        oy = 36.6 if sy > 0 else -38.0
        ox = -64.8
        section(m, ox, oy, [(8.5, 2.1), (14.2, 2.1)], brick, (10, 8, 6)[lod])
        section(m, ox, oy, [(10.2, 2.2), (13.6, 2.2)], glass, (10, 8, 6)[lod])
        section(m, ox, oy, [(14.2, 2.35), (16.8, 0.25)], copper, (10, 8, 6)[lod])

    # =========================================================================
    # 2. FRONT HALL SIDE WINGS + GLASS-ROOFED RAADHUSHALLEN (-47.5 .. -9.1)
    # =========================================================================
    # North side wing (y = 21.0..36.9)
    add_wing(m, -28.3, 28.95, 38.4, 15.9, 20.4, 8.2, mats, axis="x", hip=0.95)
    # South side wing (y = -38.3..-21.0)
    add_wing(m, -28.3, -29.65, 38.4, 17.3, 20.4, 8.2, mats, axis="x", hip=0.95)
    # Indoor glass-covered Raadhushallen court (-47.5..-20.0, y = -21.0..+21.0)
    m.block(-33.8, 0.0, BASE, 27.6, 42.0, -BASE + 17.5, mats["granite"])
    m.block(-33.8, 0.0, 17.5, 26.8, 40.5, 5.2, mats["skylight"], top=(18.0, 4.0))

    # Transverse cross-wing separating the two courtyards (x = -20.2..-9.1, y = -38.3..+36.9)
    add_wing(m, -14.6, -0.7, 11.4, 75.2, 21.0, 8.6, mats, axis="y", hip=0.94)
    # Tall brick cross-gable pavilion on South flank (visible in cityhall_1.jpg!)
    m.block(-14.8, -38.4, BASE, 12.2, 2.2, -BASE + 3.2, mats["granite"])
    m.block(-14.8, -38.4, 3.2, 12.0, 2.0, 18.8, brick)
    m.block(-14.8, -38.4, 22.0, 12.2, 2.2, 9.2, brick, top=(1.0, 2.0))
    m.block(-14.8, -35.0, 22.0, 12.0, 7.6, 8.8, slate, top=(0.8, 7.6))
    if lod < 2:
        # Tall arched staircase hall window on cross-gable front
        m.block(-14.8, -39.5, 7.2, 4.6, 0.28, 11.2, glass)
        m.block(-14.8, -39.5, 23.0, 2.2, 0.28, 4.0, glass)

    # =========================================================================
    # 3. REAR COURTYARD WINGS AROUND OPEN RAADHUSHAVEN (x = -9.1..+65.15)
    # =========================================================================
    # North rear courtyard wing (x = -9.1..+38.0, y = 22.3..36.9)
    add_wing(m, 14.4, 29.6, 47.2, 14.6, 18.2, 7.2, mats, axis="x", hip=0.96)
    # South rear courtyard wing (x = -9.1..+38.0, y = -38.1..-21.2)
    add_wing(m, 14.4, -29.65, 47.2, 16.9, 18.2, 7.2, mats, axis="x", hip=0.96)
    # Rear end wing closing Raadhushaven (x = 37.7..65.15, y = -38.0..+36.9)
    add_wing(m, 51.4, -0.55, 27.5, 74.9, 18.8, 7.8, mats, axis="y", hip=0.86)

    # Row of stepped brick wall-dormers along rear side wings (visible right side of cityhall_1.jpg!)
    if lod < 2:
        for gx in (0.0, 9.5, 19.0, 28.5, 38.0):
            for gy, sgn in ((36.6, 1), (-37.8, -1)):
                m.block(gx, gy, 18.0, 5.4, 1.4, 4.8, brick, top=(0.8, 1.4))
                m.block(gx, gy - sgn * 2.2, 18.2, 5.2, 4.4, 4.5, slate, top=(0.6, 4.4))

    # =========================================================================
    # 4. SKYLINE: 105.6 m CLOCK TOWER + FOUR SLENDER COPPER FLECHES
    # =========================================================================
    # Iconic 105.6 m NE Clock Tower at x = -14.2, y = +32.8 (protruding to y = +38.5 matching OSM!)
    add_clock_tower(m, -14.2, 32.8, mats, lod)

    # Four secondary copper fleches matching cityhall_1/2/3.jpg
    add_turret_fleche(m, -56.0, -34.0, 22.0, 24.0, mats, lod)
    add_turret_fleche(m, -56.0, 32.5, 22.0, 21.0, mats, lod)
    add_turret_fleche(m, -14.8, -34.5, 24.0, 21.0, mats, lod)
    add_turret_fleche(m, 48.0, -33.0, 21.0, 19.0, mats, lod)

    # =========================================================================
    # 5. FACADE WINDOWS (all outer elevations + open Raadhushaven courtyard!)
    # =========================================================================
    z_front = [(4.2, 2.8, 1.8), (8.2, 2.8, 1.8), (12.4, 4.6, 2.2)]
    z_rear = [(4.2, 2.6, 1.7), (8.0, 2.6, 1.7), (11.8, 3.6, 1.9)]
    # Raadhuspladsen West front (-X)
    add_windows(m, -65.15, -0.7, -1, 0, 62.0, 14, z_front, glass, trim, lod)
    # South flank (-Y, H.C. Andersens Blvd side)
    add_windows(m, -37.0, -38.3, 0, -1, 52.0, 11, z_front, glass, trim, lod)
    add_windows(m, 28.0, -38.05, 0, -1, 70.0, 15, z_rear, glass, trim, lod)
    # North flank (+Y, Vester Voldgade side)
    add_windows(m, -42.0, 36.9, 0, 1, 42.0, 9, z_front, glass, trim, lod)
    add_windows(m, 28.0, 36.9, 0, 1, 70.0, 15, z_rear, glass, trim, lod)
    # East rear facade (+X)
    add_windows(m, 65.15, -0.55, 1, 0, 64.0, 14, z_rear, glass, trim, lod)
    # Open Raadhushaven inner courtyard faces
    add_windows(m, 14.4, 22.3, 0, -1, 40.0, 8, z_rear, glass, trim, lod)
    add_windows(m, 14.4, -21.2, 0, 1, 40.0, 8, z_rear, glass, trim, lod)
    add_windows(m, -9.1, 0.5, 1, 0, 36.0, 7, z_rear, glass, trim, lod)
    add_windows(m, 37.7, 0.5, -1, 0, 36.0, 7, z_rear, glass, trim, lod)


if __name__ == "__main__":
    export("copenhagen-city-hall", SIZE, build)
