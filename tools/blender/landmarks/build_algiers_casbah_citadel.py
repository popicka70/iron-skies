"""Citadel of Algiers (Casbah / Dar Es-Soltane) — mid-1944 (spec 0025, algeria-morocco-1944).

Ottoman Dey's Citadel perched atop the steep whitewashed Casbah hillside:
polygonal stone/limewashed bastion circuit descending 15.8 m from the SW
uphill rampart (126.5 m MSL) to the NE downhill nose (108.9 m MSL) with a
deep -16 m battered downhill plinth so zero hover occurs on slope, housing
the 3-tier arcaded Dey's Palace (relation/5838710) with glazed green & clay
tile roofs, the Dey's Mosque with octagonal minaret, and stepped Janissary
barracks wings.

Anchor: way/26250727 (historic=citadel), 183.880 x 120.409 m envelope, long
edge bearing 113.8805 deg (+X = ESE downhill toward bay, +Y = NNE).
Sub-anchor: relation/5838710 (Dey's Palace at -37.17, +34.94, 124.05 m MSL).
"""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from landmark_mesh import export, material
from maghreb_masonry import (
    bastion_tower,
    make_terrain_sampler,
    ottoman_dome,
    pencil_minaret,
    polygon_ground_fill,
    ring_curtain,
    wing_block,
)

SIZE = (183.880, 120.409)
GRADE = (-37.17, 34.94)

# 13x9 Copernicus GLO-90 elevation grid (m MSL) across [-91.9..91.9] x [-60.2..60.2]
_DEM_XS = (-91.9, -76.6, -61.3, -46.0, -30.6, -15.3, 0.0, 15.3, 30.6, 46.0, 61.3, 76.6, 91.9)
_DEM_YS = (-60.2, -45.2, -30.1, -15.1, 0.0, 15.1, 30.1, 45.2, 60.2)
_DEM_GRID = (
    (126.50, 126.19, 126.26, 126.21, 126.04, 125.77, 125.39, 123.96, 121.49, 118.80, 115.93, 112.87, 109.58),
    (126.09, 126.13, 126.26, 126.29, 126.20, 126.01, 125.66, 123.51, 121.16, 118.61, 115.88, 112.95, 110.26),
    (125.49, 125.87, 126.30, 126.48, 126.47, 126.35, 125.25, 123.24, 121.03, 118.61, 116.01, 113.23, 110.69),
    (125.10, 125.43, 125.83, 126.28, 126.79, 126.73, 125.04, 123.16, 121.08, 118.79, 116.33, 113.60, 110.93),
    (124.64, 124.94, 125.30, 125.71, 126.18, 125.91, 125.01, 123.26, 121.32, 119.17, 116.79, 113.79, 110.98),
    (124.13, 124.40, 124.71, 125.09, 125.42, 124.61, 123.74, 122.81, 121.75, 119.73, 116.92, 113.79, 110.85),
    (123.58, 123.80, 124.08, 124.42, 124.14, 123.36, 122.53, 121.65, 120.71, 119.57, 116.86, 113.60, 110.53),
    (122.96, 123.15, 123.39, 123.59, 122.90, 122.17, 121.37, 120.53, 119.62, 117.86, 115.45, 112.87, 110.02),
    (122.16, 122.44, 122.65, 122.38, 121.73, 121.03, 120.28, 119.47, 118.47, 116.33, 114.03, 111.57, 108.94),
)

terrain_z = make_terrain_sampler(_DEM_XS, _DEM_YS, _DEM_GRID, GRADE)

# 16-point simplified outer bastion perimeter from way/26250727 (local metres)
OUTER_RING = (
    (89.71, -44.15), (91.94, -37.69), (64.56, 12.91), (1.13, 42.25),
    (5.89, 52.63), (-9.13, 59.45), (-13.82, 48.73), (-51.66, 60.20),
    (-74.48, -30.03), (-91.77, -34.39), (-91.94, -44.74), (-87.68, -51.97),
    (-73.38, -60.20), (-58.08, -57.63), (-51.87, -41.99), (-13.19, -60.20),
)


def _rot(x, y, cx, cy, ang_deg):
    a = math.radians(ang_deg)
    ca, sa = math.cos(a), math.sin(a)
    return (cx + x * ca - y * sa, cy + x * sa + y * ca)


def build(m, lod):
    whitewash = material("Casbah Mediterranean limewash", (0.642, 0.620, 0.578), 0.90)
    cream_stone = material("Casbah dressed sandstone trim", (0.545, 0.482, 0.372), 0.90)
    battered_base = material("Citadel weathered stone escarpment", (0.372, 0.332, 0.268), 0.95)
    paving = material("Citadel terrace limestone paving", (0.495, 0.448, 0.365), 0.93)
    green_tile = material("Glazed Maghrebi green roof tile", (0.082, 0.215, 0.112), 0.62)
    clay_tile = material("Algiers terracotta hipped roof", (0.285, 0.098, 0.045), 0.89)
    gold = material("Ottoman brass crescent finial", (0.540, 0.398, 0.115), 0.44, 0.58)
    dark = material("Recessed gallery arches & windows", (0.025, 0.024, 0.022), 0.97)

    # 1. Hillside-conforming courtyard terrace fill & -16 m downhill stone plinth (exact polygon fill)
    polygon_ground_fill(m, OUTER_RING, terrain_z, battered_base, dz=-0.3, skirt=16.0, inset=1.5)
    polygon_ground_fill(m, OUTER_RING, terrain_z, paving, dz=0.35, skirt=1.5, inset=2.2)

    # 2. Outer Ottoman curtain walls & -16 m downhill battered plinth around steep hillside
    ring_curtain(m, OUTER_RING, terrain_z, whitewash, cream_stone, lod,
                 wall_h=10.5, width=3.2, batter=1.1, skirt=16.0,
                 parapet_h=1.2, merlons=(lod == 0))

    # 3. Projecting corner bastions & downhill eastern artillery nose
    for bx, by, br, bh in (
        (86.0, -39.0, 8.2, 13.5),   # Steep eastern downhill artillery bastion
        (-87.0, -44.0, 8.0, 14.0),  # SW upper corner bastion
        (-50.0, 56.0, 6.8, 13.0),   # NW Dey's Palace bastion
        (-3.0, 51.0, 6.2, 13.0),    # North gate bastion
    ):
        tz = terrain_z(bx, by)
        bastion_tower(m, bx, by, tz - 16.0, tz + bh, br, whitewash, cream_stone,
                      lod, sides=(10, 8, 6)[lod], parapet=True)

    # 4. Palace of the Dey (Dar Es-Soltane, relation/5838710 at -37.17, +34.94, yaw 16 deg)
    px, py = -37.17, 34.94
    pyaw = 16.0
    pz = terrain_z(px, py)
    # 4-wing 3-tier whitewashed courtyard palace (approx 44 x 46 m)
    for u, v, l, w, rmat in (
        (0.0, 18.0, 44.0, 10.5, green_tile),
        (0.0, -18.0, 44.0, 10.5, clay_tile),
        (-17.5, 0.0, 10.5, 36.0, green_tile),
        (17.5, 0.0, 10.5, 36.0, clay_tile),
    ):
        wx, wy = _rot(u, v, px, py, pyaw)
        wing_block(m, wx, wy, pz - 6.0, pz + 13.5, l, w, whitewash, cream_stone,
                   dark, lod, yaw_deg=pyaw, roof_mat=rmat, roof_h=2.4,
                   floors=3, bay_pitch=5.5, arcade_ground=True)

    # 5. Mosque of the Dey & octagonal minaret (centre-west terrace)
    mx, my = -22.0, -10.0
    mz = terrain_z(mx, my)
    wing_block(m, mx, my, mz - 6.0, mz + 9.5, 24.0, 20.0, whitewash, cream_stone,
               dark, lod, yaw_deg=16.0, floors=1, bay_pitch=5.5, arcade_ground=True, parapet_h=0.9)
    ottoman_dome(m, mx, my, mz + 9.5, 5.2, 5.8, whitewash, cream_stone, paving,
                 dark, lod, drum_h=2.4, finial_mat=gold, ribs=True)
    pencil_minaret(m, mx - 10.0, my + 8.0, mz + 1.0, 27.0, 1.35, whitewash, cream_stone,
                   green_tile, gold, lod, balconies=1)

    # 6. Stepped Janissary Barracks & Powder Magazine descending the eastern slope
    for bx, by, bl, bw, bh, yaw in (
        (16.0, -16.0, 38.0, 13.0, 10.5, -22.0),
        (48.0, -24.0, 30.0, 12.0, 9.5, -22.0),
        (-56.0, -22.0, 28.0, 14.0, 11.0, 16.0),
    ):
        bz = terrain_z(bx, by)
        wing_block(m, bx, by, bz - 12.0, bz + bh, bl, bw, whitewash, cream_stone,
                   dark, lod, yaw_deg=yaw, roof_mat=clay_tile, roof_h=2.2,
                   floors=2, bay_pitch=6.0, arcade_ground=True, z_grade=bz)


if __name__ == "__main__":
    export("algiers-casbah-citadel", SIZE, build, grade=GRADE)
