"""Citadel of Algiers (Casbah / Dar Es-Soltane) — mid-1944 (spec 0025, algeria-morocco-1944).

Ottoman Dey's Citadel perched atop the steep Casbah hillside: weathered
warm Mediterranean limewashed ramparts over a deep battered sandstone hillside
escarpment descending 15.8 m from the SW uphill rampart (126.5 m MSL) to the
NE downhill nose (108.9 m MSL) with projecting cordon moulding, gun embrasures
& stepped Maghrebi crenellations, housing the 3-tier horseshoe-arcaded Dey's
Palace (relation/5838710) with glazed emerald-green & terracotta hipped tile
roofs and courtyard fountain, the Dey's Mosque with ribbed dome & ceramic-
banded Maghrebi square minaret, and stepped Janissary barracks wings.

Anchor: way/26250727 (historic=citadel), 183.880 x 120.409 m envelope, long
edge bearing 113.8805 deg (+X = ESE downhill toward bay, +Y = NNE).
Sub-anchor: relation/5838710 (Dey's Palace at -37.17, +34.94, 124.05 m MSL).
Every light limewash/stone tone is calibrated <= 0.43 linear RGB for AgX.
"""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from landmark_mesh import export, material
from maghreb_masonry import (
    arched_portal,
    bastion_tower,
    courtyard_fountain,
    make_terrain_sampler,
    ottoman_dome,
    polygon_ground_fill,
    ring_curtain,
    square_minaret,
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

# 16-point outer bastion perimeter from way/26250727 (local metres)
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
    # AgX-calibrated Algiers Casbah Mediterranean palette (all <= 0.43 linear RGB; no white glare)
    whitewash = material("Casbah aged Mediterranean limewash", (0.416, 0.396, 0.354), 0.90)
    cream_stone = material("Casbah dressed warm sandstone", (0.374, 0.318, 0.232), 0.90)
    ochre_band = material("Maghrebi ochre arch trim", (0.328, 0.228, 0.140), 0.91)
    battered_base = material("Citadel weathered stone escarpment", (0.268, 0.234, 0.184), 0.95)
    paving = material("Citadel terrace limestone paving", (0.358, 0.316, 0.246), 0.93)
    green_tile = material("Glazed Maghrebi emerald roof tile", (0.068, 0.198, 0.104), 0.56)
    clay_tile = material("Algiers terracotta hipped roof", (0.262, 0.088, 0.042), 0.89)
    water = material("Dey courtyard turquoise basin", (0.062, 0.185, 0.176), 0.18)
    gold = material("Ottoman brass crescent finial", (0.478, 0.346, 0.095), 0.43, 0.60)
    dark = material("Recessed gallery arches & windows", (0.022, 0.020, 0.018), 0.97)

    # 1. Hillside-conforming courtyard terrace fill & -16 m downhill battered stone plinth
    polygon_ground_fill(m, OUTER_RING, terrain_z, battered_base, dz=0.0, skirt=16.0, inset=1.5)
    polygon_ground_fill(m, OUTER_RING, terrain_z, paving, dz=1.45, skirt=2.4, inset=1.7)
    # Stepped interior limestone courtyard slabs bridging the convex mid-hill dome so zero
    # hillside dirt pokes through the downhill eastern parade ground.
    if lod < 2:
        for sx, sy, sl, sw, yaw in (
            (18.0, -28.0, 56.0, 34.0, -18.0),
            (54.0, -34.0, 42.0, 24.0, -22.0),
        ):
            sz_c = max(terrain_z(sx, sy), terrain_z(sx - 12.0, sy), terrain_z(sx + 12.0, sy))
            wing_block(m, sx, sy, sz_c - 6.0, sz_c + 0.95, sl, sw, paving, cream_stone,
                       dark, lod, yaw_deg=yaw, parapet_h=0.0, bay_pitch=999.0)

    # 2. Outer Ottoman curtain walls with dark battered hillside escarpment, cordon & embrasures
    ring_curtain(m, OUTER_RING, terrain_z, whitewash, cream_stone, lod,
                 wall_h=10.5, width=3.2, batter=1.15, skirt=16.0,
                 parapet_h=1.25, merlons=(lod == 0), merlon_pitch=2.9,
                 base_mat=battered_base, dark_mat=dark, cordon=True,
                 embrasures=True, stepped_merlons=True)

    # 3. Projecting corner bastions & downhill eastern artillery nose
    for bx, by, br, bh in (
        (86.0, -39.0, 8.2, 13.5),   # Steep eastern downhill artillery bastion
        (-87.0, -44.0, 8.0, 14.0),  # SW upper corner bastion
        (-50.0, 56.0, 6.8, 13.0),   # NW Dey's Palace bastion
        (-3.0, 51.0, 6.2, 13.0),    # North gate bastion
    ):
        tz = terrain_z(bx, by)
        bastion_tower(m, bx, by, tz - 16.0, tz + bh, br, whitewash, cream_stone,
                      lod, sides=(12, 8, 6)[lod], parapet=True,
                      base_mat=battered_base, dark_mat=dark)

    # Fortified North Citadel entry portal beside the North gate bastion
    gz_n = terrain_z(-11.5, 53.5)
    arched_portal(m, -11.5, 53.5, gz_n - 1.5, 22.0, 9.5, 11.2, 4.4,
                  whitewash, ochre_band, cream_stone, dark, lod)

    # 4. Palace of the Dey (Dar Es-Soltane, relation/5838710 at -37.17, +34.94, yaw 16 deg)
    px, py = -37.17, 34.94
    pyaw = 16.0
    pz = terrain_z(px, py)
    # Paved raised inner palace court & central marble ablution fountain
    wing_block(m, px, py, pz - 4.0, pz + 0.65, 36.0, 36.0, paving, cream_stone, dark, lod,
               yaw_deg=pyaw, parapet_h=0.0, bay_pitch=999.0)
    courtyard_fountain(m, px, py, pz + 0.65, 2.8, whitewash, water, cream_stone, lod)

    # 4-wing 3-tier horseshoe-arcaded courtyard palace with alternating emerald & clay tile roofs
    for u, v, l, w, rmat in (
        (0.0, 18.0, 44.0, 10.5, green_tile),
        (0.0, -18.0, 44.0, 10.5, clay_tile),
        (-17.5, 0.0, 10.5, 36.0, green_tile),
        (17.5, 0.0, 10.5, 36.0, clay_tile),
    ):
        wx, wy = _rot(u, v, px, py, pyaw)
        wing_block(m, wx, wy, pz - 6.0, pz + 13.5, l, w, whitewash, cream_stone,
                   dark, lod, yaw_deg=pyaw, roof_mat=rmat, roof_h=2.5,
                   floors=3, bay_pitch=5.8, arcade_ground=True, z_grade=pz + 0.6,
                   plinth_mat=battered_base, band_mat=ochre_band,
                   horseshoe=True, pilasters=True, max_bays=7)

    # 5. Mosque of the Dey & ceramic-banded Maghrebi square minaret (centre-west terrace)
    mx, my = -22.0, -10.0
    mz = terrain_z(mx, my)
    wing_block(m, mx, my, mz - 6.0, mz + 9.5, 24.0, 20.0, whitewash, cream_stone,
               dark, lod, yaw_deg=16.0, floors=1, bay_pitch=5.5, arcade_ground=True,
               parapet_h=0.95, z_grade=mz + 0.5, band_mat=ochre_band,
               horseshoe=True, pilasters=True, max_bays=4)
    ottoman_dome(m, mx, my, mz + 9.5, 5.2, 5.8, whitewash, cream_stone, paving,
                 dark, lod, drum_h=2.4, finial_mat=gold, ribs=True, n_ribs=12)
    square_minaret(m, mx - 10.0, my + 8.0, mz + 0.5, 4.2, 27.5, whitewash, cream_stone,
                   green_tile, dark, gold, lod, yaw_deg=16.0, accent_mat=green_tile)

    # 6. Stepped Janissary Barracks & Powder Magazine descending the eastern slope
    for bx, by, bl, bw, bh, yaw in (
        (16.0, -16.0, 38.0, 13.0, 10.5, -22.0),
        (48.0, -24.0, 30.0, 12.0, 9.5, -22.0),
        (-56.0, -22.0, 28.0, 14.0, 11.0, 16.0),
    ):
        bz = terrain_z(bx, by)
        wing_block(m, bx, by, bz - 12.0, bz + bh, bl, bw, whitewash, cream_stone,
                   dark, lod, yaw_deg=yaw, roof_mat=clay_tile, roof_h=2.3,
                   floors=2, bay_pitch=6.2, arcade_ground=True, z_grade=bz + 0.4,
                   plinth_mat=battered_base, band_mat=ochre_band,
                   horseshoe=True, pilasters=True, max_bays=6)


if __name__ == "__main__":
    export("algiers-casbah-citadel", SIZE, build, grade=GRADE)
