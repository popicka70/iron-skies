"""Gdansk Crane (Brama Zuraw / Krantor), Motlawa waterfront
(spec 0010 R16b, poland-west-1944).

1442-1444 medieval Brick Gothic water gate and largest port crane in medieval
Europe on the western bank of the Motlawa River: two massive D-shaped/rounded
red-brick defensive gate towers (15.5 m shafts, steep conical terracotta tile
roofs to 23.5 m) flanking a towering blackened tarred-oak timber hoisting
structure cantilevered out over the river in two stepped overhangs (total
height ~30.0 m to ridge, 31.6 m to crane finial).

Mid-1944 state: standing intact (the wooden hoisting structure burned in March
1945 during the siege of Danzig and was reconstructed post-war). Plain exterior.

OSM anchor: way/96702317 ('Brama Zuraw') in pinned pomorskie-261201.osm.pbf;
oriented envelope 14.923 x 29.854 m, +X bearing 93.544 deg (East directly over
the Motlawa waterfront).

Height source: europe-30m-tiles-1944 (30 m Copernicus GLO-30; 2.72 m MSL,
range 1.91..5.13 m). -6.0 m brick/stone quay footings.
"""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from landmark_mesh import export, material
from masonry import section

SIZE = (14.923, 29.854)
BASE = -6.0


def make_materials():
    return {
        "brick": material("ZurawBrick", (0.18, 0.060, 0.038), 0.92),
        "brick_dk": material("ZurawBrickDark", (0.12, 0.042, 0.028), 0.94),
        "tile": material("ZurawClayTile", (0.22, 0.065, 0.030), 0.84),
        # Iconic dark tarred-oak crane housing (reads rich dark charcoal-brown, not black void)
        "timber": material("ZurawTarredTimber", (0.048, 0.036, 0.026), 0.90),
        "timber_lt": material("ZurawTimberTrim", (0.085, 0.062, 0.042), 0.88),
        "stone": material("ZurawQuayStone", (0.28, 0.26, 0.23), 0.93),
        "iron": material("ZurawIronVane", (0.07, 0.08, 0.09), 0.55, metallic=0.65),
        "dark": material("ZurawOpening", (0.020, 0.022, 0.026), 0.80),
    }


def add_d_tower(m, cx, cy, r_front, x_back, z_eave, z_tip, brick, brick_dk, tile, dark, lod):
    """D-shaped defensive brick tower (flat landward west face, semicircular riverfront)."""
    n_arc = (14, 10, 6)[lod]
    # Build D-shaped polygon ring: semicircular arc from -pi/2 to +pi/2 on +X, flat wall at x_back
    ring = [(x_back, cy - r_front)]
    for k in range(n_arc + 1):
        a = -math.pi / 2.0 + math.pi * k / n_arc
        ring.append((cx + r_front * math.cos(a), cy + r_front * math.sin(a)))
    ring.append((x_back, cy + r_front))
    # Main brick shaft (BASE .. z_eave)
    low = [(x, y, BASE) for x, y in ring]
    high = [(x, y, z_eave) for x, y in ring]
    m.prism(low, high, brick)
    # Corbelled brick cornice ring
    c_low = [(x_back - 0.15 if x <= x_back + 0.05 else cx + (x - cx) * 1.05,
              cy + (y - cy) * 1.05, z_eave - 0.5) for x, y in ring]
    c_hi = [(x_back - 0.15 if x <= x_back + 0.05 else cx + (x - cx) * 1.05,
             cy + (y - cy) * 1.05, z_eave + 0.3) for x, y in ring]
    m.prism(c_low, c_hi, brick_dk)
    # Steep conical/hipped terracotta clay-tile roof (z_eave .. z_tip)
    r_base = [(x_back - 0.25 if x <= x_back + 0.05 else cx + (x - cx) * 1.08,
               cy + (y - cy) * 1.08, z_eave + 0.25) for x, y in ring]
    r_top = [(x_back + 1.5, cy + (y - cy) * 0.08, z_tip) for x, y in ring]
    m.prism(r_base, r_top, tile)
    # Small arched defensive windows on the curved riverfront
    if lod < 2:
        for z_w in (4.5, 9.5, 13.0):
            for ang in (-0.65, 0.0, 0.65):
                px = cx + (r_front + 0.10) * math.cos(ang)
                py = cy + (r_front + 0.10) * math.sin(ang)
                tx, ty = -math.sin(ang) * 0.45, math.cos(ang) * 0.45
                m.add([
                    (px - tx, py - ty, z_w), (px + tx, py + ty, z_w),
                    (px + tx, py + ty, z_w + 1.5), (px - tx, py - ty, z_w + 1.5),
                ], [(0, 1, 2, 3)], dark)


def build(m, lod):
    mats = make_materials()
    brick = mats["brick"]
    brick_dk = mats["brick_dk"]
    tile = mats["tile"]
    timber = mats["timber"]
    timber_lt = mats["timber_lt"]
    stone = mats["stone"]
    iron = mats["iron"]
    dark = mats["dark"]

    # --- 1. Two Massive Flanking D-Shaped Red-Brick Gate Towers ---
    # South Tower (y = -14.8..-4.2, centre y = -9.6, x = -7.4..+4.1)
    add_d_tower(m, -1.6, -9.6, 5.25, -7.42, 15.2, 23.4, brick, brick_dk, tile, dark, lod)
    # North Tower (y = +4.2..+14.8, centre y = +9.5, x = -7.4..+3.1)
    add_d_tower(m, -2.1, 9.5, 5.20, -7.42, 15.2, 23.4, brick, brick_dk, tile, dark, lod)

    # --- 2. Central Brick Water-Gate Base & Szeroka Street Archway (y=-4.3..+4.3) ---
    # Quay foundation plinth & lower brick gate piers
    m.block(-2.2, 0.0, BASE, 10.6, 9.2, -BASE + 0.25, stone)
    # Open central street gateway flanked by heavy brick piers
    m.block(-3.2, -3.5, 0.0, 8.6, 1.8, 15.2, brick_dk)
    m.block(-3.2, 3.5, 0.0, 8.6, 1.8, 15.2, brick_dk)
    m.block(-3.2, 0.0, 0.0, 8.2, 5.4, 5.8, dark)  # recessed water-gate passage shadow
    m.block(-3.2, 0.0, 5.8, 8.6, 8.4, 9.6, brick)  # upper masonry wall over gate

    # --- 3. Iconic Dark Tarred-Timber Cantilevered Hoisting Housing (y=-4.2..+4.2) ---
    # Lower timber gatehouse porch + pitched red-tile canopy on riverfront (+X)
    m.block(4.0, 0.0, 0.0, 5.6, 8.0, 4.8, dark)
    for sy in (-3.6, 3.6):
        m.block(6.4, sy, BASE, 0.85, 0.85, -BASE + 6.0, timber_lt)
    m.block(4.5, 0.0, 4.6, 6.4, 8.6, 4.6, tile, top=(1.8, 8.2))

    # Main towering blackened-oak central crane body (z = 6.0 .. 24.8 m)
    # Rear section sitting between the two brick towers (x = -7.3 .. +2.5)
    m.block(-2.4, 0.0, 14.8, 9.8, 8.4, 10.0, timber)
    # First riverfront cantilever overhang (x = +1.5 .. +6.9, z = 6.0 .. 24.8 m)
    m.block(4.2, 0.0, 6.0, 5.6, 8.2, 18.8, timber)
    # Diagonal timber knee braces under the lower overhang (visible in crane_front.jpg!)
    if lod < 2:
        for sy in (-3.6, -1.6, 1.6, 3.6):
            m.beam((1.8, sy, 3.2), (6.5, sy, 6.2), 0.42, timber_lt, sides=4)
    # Second upper crane-head overhang cantilevered even further over the Motlawa (x = +5.2 .. +8.4, z = 20.5 .. 25.4 m!)
    m.block(6.8, 0.0, 20.5, 3.4, 7.6, 4.9, timber, top=(4.2, 7.8))
    # Recessed dark vertical hoist-bay slot on the riverfront face (+X)
    m.block(7.05, 0.0, 7.2, 0.35, 3.0, 13.0, dark)
    m.block(8.55, 0.0, 21.0, 0.40, 2.8, 3.6, dark)
    # Horizontal timber tie-beam accents on the dark housing
    if lod < 2:
        for z_b in (9.5, 13.5, 17.5, 21.0):
            m.block(4.2, 0.0, z_b, 5.8, 8.45, 0.38, timber_lt)

    # Steep Red Clay-Tile Saddle Roof crowning the Crane (z = 24.8 .. 30.2 m)
    # Main rear-to-front roof + hipped riverfront crane-head hood!
    m.block(0.8, 0.0, 24.8, 16.8, 8.8, 5.4, tile, top=(13.6, 0.35))
    # Iron crane weathervane at the riverfront roof apex (30.2 .. 32.0 m)
    m.beam((7.2, 0.0, 29.8), (7.2, 0.0, 32.0), 0.14, iron, sides=4, end_width=0.05)


if __name__ == "__main__":
    export("gdansk-crane", SIZE, build, grade=(0.0, 0.0))
