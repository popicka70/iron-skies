"""Flakturm I Zoo — G-Tower (Gefechtsturm), Berlin (spec 0010 R09, germany-north-1944).

Friedrich Tamms, built Oct 1940 - Apr 1941 (Generation-1 heavy reinforced-concrete
anti-aircraft fortress, 70.5 x 70.5 m footprint, ~39 m roof deck, walls 2.5-3.5 m
thick, roof 3.5-5 m thick, four corner heavy gun bastions carrying twin 12.8 cm
FlaK 40 Zwilling mounts, wrap-around cantilevered light-flak gallery).

Mid-1944 state: fully operational and intact (demolished by British Royal Engineers
in 1947-48; absent from modern OSM). Plain utilitarian wartime concrete only — no
flags, banners or regime markings.

Placement: manual rectangle (the Grodno/Brest pattern) at the historical Zoo north
site (52.50955 N, 13.33670 E, 70.5 x 70.5 m, heading 355 deg), paired with the
detached L-Tower (flakturm-zoo-l) ~195 m north across the Landwehrkanal.

Height source: europe-30m-tiles-1944 (Copernicus DEM GLO-30; H0 = 41.41 m MSL,
local urban/tree DSM span ~14.9 m). Deep -14.0 m concrete footings with no flat apron.
"""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from landmark_mesh import export, material
from masonry import section

SIZE = (70.500, 70.500)
BASE = -14.0


def make_materials():
    return {
        "conc": material("FlakConcrete", (0.18, 0.18, 0.17), 0.94),
        "conc_dark": material("FlakConcreteDark", (0.13, 0.13, 0.12), 0.95),
        "conc_top": material("FlakConcreteTop", (0.22, 0.22, 0.20), 0.92),
        "plinth": material("FlakPlinth", (0.11, 0.11, 0.10), 0.96),
        "steel": material("FlakSteel", (0.08, 0.09, 0.09), 0.56, metallic=0.58),
        "dark": material("ShutterRecess", (0.04, 0.04, 0.05), 0.84),
    }


def add_twin_flak40(m, cx, cy, z0, yaw_rad, steel, lod):
    """Schematic 12.8 cm FlaK 40 Zwilling twin heavy AA gun mount on turret deck."""
    c, s = math.cos(yaw_rad), math.sin(yaw_rad)

    def pt(u, v, z):
        return (cx + u * c - v * s, cy + u * s + v * c, z)

    # Turntable base & armored splinter shield box
    section(m, cx, cy, [(z0, 2.5), (z0 + 0.7, 2.3)], steel, (12, 8, 6)[lod])
    lo = [pt(-1.8, -2.0, z0 + 0.7), pt(1.5, -2.0, z0 + 0.7),
          pt(1.5, 2.0, z0 + 0.7), pt(-1.8, 2.0, z0 + 0.7)]
    hi = [pt(-1.6, -1.8, z0 + 2.5), pt(1.2, -1.8, z0 + 2.5),
          pt(1.2, 1.8, z0 + 2.5), pt(-1.6, 1.8, z0 + 2.5)]
    m.prism(lo, hi, steel)
    # Twin long elevated 12.8 cm barrels (angled upward ~42 deg toward outer quadrant)
    for side in (-0.65, +0.65):
        a = pt(0.5, side, z0 + 1.9)
        b = pt(5.8, side, z0 + 6.4)
        m.beam(a, b, 0.28, steel, sides=(8, 6, 4)[lod], end_width=0.18)
        if lod < 2:
            # Recoil recuperator housing under each barrel
            m.beam(pt(0.2, side, z0 + 1.55), pt(2.2, side, z0 + 3.25), 0.36, steel, sides=4)


def build(m, lod):
    mats = make_materials()
    conc = mats["conc"]
    dark_c = mats["conc_dark"]
    top_c = mats["conc_top"]
    plinth = mats["plinth"]
    steel = mats["steel"]
    dark = mats["dark"]

    # --- 1. Deep reinforced-concrete foundation & battered base plinth ---
    m.block(0.0, 0.0, BASE, 62.0, 62.0, -BASE + 4.5, plinth)
    # Four corner bastion bases extending to the full 70.5 x 70.5 m footprint
    corner_c = 25.4   # corner bastion centre at (+-25.4, +-25.4), radius 9.8 -> reaches +-35.2
    for sx in (-1, 1):
        for sy in (-1, 1):
            m.block(sx * corner_c, sy * corner_c, BASE, 19.6, 19.6, -BASE + 4.5, plinth)

    # --- 2. Main monolithic concrete body (60.4 x 60.4 m, z = 4.5 .. 34.5) ---
    m.block(0.0, 0.0, 4.5, 60.4, 60.4, 30.0, conc)
    # Heavy horizontal concrete formwork belt courses at z = 12, 20, 27
    for zb in (11.5, 19.5, 26.8):
        m.block(0.0, 0.0, zb, 61.0, 61.0, 0.65, dark_c)

    # Recessed armored steel-shuttered slit windows along all 4 main facades (4 stories)
    for z_win in (7.8, 13.8, 19.8, 24.4):
        for u in (-12.0, -7.2, -2.4, +2.4, +7.2, +12.0):
            for sgn in (-1, 1):
                # North/South faces (+Y/-Y)
                m.block(u, sgn * 30.32, z_win, 1.35, 0.25, 1.95, steel)
                # East/West faces (+X/-X)
                m.block(sgn * 30.32, u, z_win, 0.25, 1.35, 1.95, steel)

    # Armored entrance bunker hoods at ground level (north and south faces)
    for sy in (-1, 1):
        m.block(0.0, sy * 31.6, BASE, 9.6, 3.6, -BASE + 6.8, dark_c)
        m.block(0.0, sy * 33.45, 0.2, 4.4, 0.3, 4.4, dark)

    # --- 3. Four Massive Corner Bastions / Heavy Gun Towers (z = 4.5 .. 39.0 m) ---
    # Octagonal/chamfered concrete towers matching Maj 1945 Zoo G-Tower photo
    c_sides = (16, 12, 8)[lod]
    for sx in (-1, 1):
        for sy in (-1, 1):
            bx, by = sx * corner_c, sy * corner_c
            # Lower square-chamfered shaft (z = 4.5 .. 27.2)
            section(m, bx, by, [(4.5, 10.6), (27.2, 10.4)], conc, c_sides, math.pi / c_sides)
            # Cantilevered wrap-around light-flak gallery ("Schwalbennest") sweeping around each corner!
            section(m, bx, by, [
                (27.2, 10.4), (28.0, 12.6), (29.8, 12.6), (30.0, 11.4),
            ], dark_c, c_sides, math.pi / c_sides)
            # Gallery parapet rim (hollow look via darker floor inside)
            section(m, bx, by, [(29.8, 11.2), (30.05, 11.2)], top_c, c_sides, math.pi / c_sides)

            # Upper heavy gun bastion turret rising to z = 39.0 m (visible above gallery in May 1945 photo!)
            section(m, bx, by, [(29.8, 9.8), (38.4, 9.7)], conc, c_sides, math.pi / c_sides)
            # Thick armored concrete circular gun-tub parapet rim (z = 38.4 .. 39.3)
            section(m, bx, by, [(38.4, 9.9), (39.1, 9.9)], top_c, c_sides, math.pi / c_sides)
            # Ready-use ammunition locker bunkers flanking the gun tub rim
            if lod < 2:
                m.block(bx - sx * 6.5, by, 35.0, 3.2, 5.2, 3.6, dark_c)
                m.block(bx, by - sy * 6.5, 35.0, 5.2, 3.2, 3.6, dark_c)
            # Twin 12.8 cm FlaK 40 Zwilling gun mount pointing outward atop gun deck
            yaw = math.atan2(sy, sx)
            add_twin_flak40(m, bx, by, 39.05, yaw, steel, lod)

    # --- 4. Cantilevered Wrap-Around Light-Flak Gallery along all 4 curtain faces (z = 27.2 .. 30.0) ---
    for sgn in (-1, 1):
        # Along X (y = +-31.8)
        m.block(0.0, sgn * 31.6, 27.2, 42.0, 3.8, 1.3, dark_c)
        m.block(0.0, sgn * 33.1, 28.5, 42.0, 0.85, 1.5, conc)
        # Along Y (x = +-31.8)
        m.block(sgn * 31.6, 0.0, 27.2, 3.8, 42.0, 1.3, dark_c)
        m.block(sgn * 33.1, 0.0, 28.5, 0.85, 42.0, 1.5, conc)
        # Projecting rectangular light-flak (2 cm / 3.7 cm) sponsons at curtain midpoints
        m.block(0.0, sgn * 34.4, 27.5, 8.8, 2.4, 2.5, conc)
        m.block(sgn * 34.4, 0.0, 27.5, 2.4, 8.8, 2.5, conc)

    # --- 5. Main Roof Deck (z = 34.5 .. 37.2) & Central Concrete Command/Ammo Blockhouse ---
    m.block(0.0, 0.0, 34.5, 58.0, 58.0, 0.6, top_c)
    # Perimeter roof parapet walls between corner bastions
    for sgn in (-1, 1):
        m.block(0.0, sgn * 29.5, 34.5, 36.0, 1.4, 2.1, conc)
        m.block(sgn * 29.5, 0.0, 34.5, 1.4, 36.0, 2.1, conc)
    # Central armored command / ammunition hoist roof penthouse (z = 35.0 .. 38.8)
    m.block(0.0, 0.0, 35.0, 20.0, 20.0, 3.6, conc)
    m.block(0.0, 0.0, 38.6, 20.8, 20.8, 0.5, top_c)
    # Concrete blast partition walls dividing the upper deck
    m.block(0.0, 0.0, 35.0, 32.0, 1.2, 2.2, dark_c)
    m.block(0.0, 0.0, 35.0, 1.2, 32.0, 2.2, dark_c)


if __name__ == "__main__":
    export("flakturm-zoo-g", SIZE, build)
