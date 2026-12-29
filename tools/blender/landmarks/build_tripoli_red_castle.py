"""Tripoli Red Castle (Assaraya al-Hamra) — mid-1944 (spec 0025, libya-1944).

Warm weathered terracotta-ochre plastered multi-courtyard bastioned citadel
overlooking Tripoli's Eastern Harbour waterfront: battered dark stone seawall
revetment with projecting buff-limestone cordon moulding, gun embrasures &
stepped crenellations, St George & St James polygonal corner bastions, stepped
multi-courtyard palace ranges with horseshoe-arched loggias, hipped terracotta
tile roofs & courtyard marble fountain, monumental harbour gateway, and a
domed Ottoman Citadel Mosque & slender minaret.

Anchor: way/100827834 (The Red Castle), 164.055 x 163.251 m envelope, long
edge bearing 123.5782 deg (+X = ESE seaward, +Y = NNE harbour front).
Every light stone/limewash tone is calibrated <= 0.43 linear RGB for AgX.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from landmark_mesh import export, material
from maghreb_masonry import (
    arched_portal,
    bastion_tower,
    courtyard_fountain,
    ottoman_dome,
    pencil_minaret,
    polygon_ground_fill,
    ring_curtain,
    wing_block,
)

SIZE = (164.055, 163.251)
GRADE = (0.0, 0.0)

# 30-point outer perimeter traced from way/100827834 (local metres)
OUTER_RING = (
    (-82.03, -58.71), (-51.32, -62.80), (-49.57, -54.04), (47.96, -65.47),
    (47.12, -71.80), (82.03, -81.63), (74.23, -34.01), (64.06, -35.33),
    (53.80, 15.92), (55.55, 30.06), (63.90, 30.72), (63.16, 46.78),
    (52.39, 56.41), (53.84, 64.75), (41.70, 81.63), (19.64, 75.51),
    (13.51, 78.76), (8.79, 71.30), (-8.34, 59.81), (-31.99, 56.21),
    (-32.42, 60.32), (-51.12, 57.98), (-51.23, 52.34), (-75.80, 48.97),
    (-75.71, 41.04), (-82.03, 40.30), (-81.29, 19.86), (-75.07, 20.33),
    (-70.05, -19.67), (-79.03, -20.77),
)

# 9x9 GLO-90 elevation grid (m MSL) across [-82..82] x [-81.6..81.6]
_DEM_XS = (-82.0, -61.5, -41.0, -20.5, 0.0, 20.5, 41.0, 61.5, 82.0)
_DEM_YS = (-81.6, -61.2, -40.8, -20.4, 0.0, 20.4, 40.8, 61.2, 81.6)
_DEM_GRID = (
    (7.67, 8.35, 8.94, 9.06, 8.97, 8.60, 7.76, 6.64, 5.25),
    (7.78, 8.47, 9.10, 9.67, 9.56, 9.02, 8.20, 7.11, 5.75),
    (7.96, 8.65, 9.28, 9.85, 10.18, 9.72, 8.93, 7.86, 6.51),
    (8.18, 8.88, 9.52, 9.75, 10.07, 10.51, 9.92, 8.87, 7.00),
    (8.47, 9.16, 9.34, 9.55, 9.86, 10.28, 10.82, 9.27, 6.91),
    (8.40, 8.95, 9.04, 9.23, 9.54, 9.95, 9.66, 8.40, 6.40),
    (7.49, 8.30, 8.62, 8.81, 9.10, 8.93, 7.79, 6.53, 5.17),
    (6.82, 7.66, 8.11, 8.28, 8.19, 7.16, 6.02, 4.78, 3.42),
    (6.53, 7.40, 7.89, 7.73, 6.51, 5.49, 4.37, 3.13, 1.78),
)


def build(m, lod):
    # AgX-calibrated Tripoli Assaraya al-Hamra terracotta-ochre palette (<= 0.43 linear RGB)
    red_plaster = material("Assaraya weathered terracotta plaster", (0.345, 0.168, 0.100), 0.92)
    warm_ochre = material("Citadel sun-baked ochre stucco", (0.388, 0.228, 0.136), 0.91)
    revetment = material("Battered red-brown lower seawall", (0.242, 0.122, 0.076), 0.95)
    trim = material("Tripoli dressed buff limestone", (0.402, 0.336, 0.236), 0.89)
    paving = material("Courtyard sandstone flagstones", (0.352, 0.280, 0.186), 0.94)
    whitewash = material("Ottoman aged limewash dome", (0.418, 0.392, 0.346), 0.87)
    clay_tile = material("Terracotta hipped roof tiles", (0.268, 0.090, 0.042), 0.90)
    water = material("Courtyard fountain turquoise", (0.064, 0.185, 0.178), 0.20)
    gold = material("Muted brass crescent finial", (0.475, 0.344, 0.096), 0.44, 0.60)
    dark = material("Recessed loggias and embrasures", (0.022, 0.020, 0.018), 0.97)

    def flat_z(_x, _y):
        return 0.0

    # 1. Solid -10 m seawall plinth & stepped courtyard deck (above the +0.96 m GLO-90 crown)
    polygon_ground_fill(m, OUTER_RING, flat_z, revetment, dz=0.0, skirt=10.0, inset=1.5, level_z=0.0)
    polygon_ground_fill(m, OUTER_RING, flat_z, paving, dz=1.10, skirt=1.8, inset=2.1, level_z=0.0)

    # 2. Outer crenellated terracotta-ochre curtain wall with battered stone base, cordon & embrasures
    ring_curtain(m, OUTER_RING, flat_z, red_plaster, trim, lod,
                 wall_h=11.0, width=3.4, batter=1.05, skirt=10.0,
                 parapet_h=1.25, merlons=(lod == 0), merlon_pitch=2.9, level_z=0.0,
                 base_mat=revetment, dark_mat=dark, cordon=True, embrasures=True,
                 stepped_merlons=True)

    # 3. Projecting Spanish/Knights-of-St-John/Ottoman corner bastions
    for bx, by, br, bh in (
        (-77.0, -54.0, 9.5, 14.2),   # SW bastion
        (72.0, -72.0, 10.5, 14.5),   # SE harbour bastion (St James)
        (46.0, 66.0, 10.0, 14.5),    # NE sea bastion (St George)
        (-74.0, 44.0, 9.0, 14.0),    # NW gate bastion
        (-42.0, 56.0, 6.5, 13.5),    # North flank turret
    ):
        bastion_tower(m, bx, by, -10.0, bh, br, red_plaster, trim, lod,
                      sides=(12, 8, 6)[lod], parapet=True, base_mat=revetment,
                      dark_mat=dark)

    # Monumental arched harbour gateway on the north-west rampart
    arched_portal(m, -63.0, 50.6, 0.8, -8.0, 10.5, 11.4, 4.8,
                  red_plaster, trim, warm_ochre, dark, lod)

    # 4. Multi-courtyard palace & museum wings with horseshoe-arched loggias & hipped tile roofs
    wing_block(m, -48.0, -8.0, -2.0, 12.2, 76.0, 16.0, warm_ochre, trim, dark, lod,
               yaw_deg=86.0, roof_mat=clay_tile, roof_h=2.5, floors=2, bay_pitch=6.8,
               arcade_ground=True, z_grade=1.1, plinth_mat=revetment, band_mat=trim,
               horseshoe=True, pilasters=True, max_bays=10)
    wing_block(m, -8.0, -48.0, -2.0, 11.8, 72.0, 15.0, red_plaster, trim, dark, lod,
               yaw_deg=-7.0, floors=2, bay_pitch=6.6, arcade_ground=True, parapet_h=1.1,
               z_grade=1.1, plinth_mat=revetment, band_mat=trim, horseshoe=True,
               pilasters=True, max_bays=10)
    wing_block(m, 38.0, -14.0, -2.0, 11.5, 70.0, 15.0, warm_ochre, trim, dark, lod,
               yaw_deg=82.0, floors=2, bay_pitch=6.6, arcade_ground=True, parapet_h=1.1,
               z_grade=1.1, plinth_mat=revetment, band_mat=trim, horseshoe=True,
               pilasters=True, max_bays=10)
    wing_block(m, -6.0, 38.0, -2.0, 12.0, 68.0, 14.0, warm_ochre, trim, dark, lod,
               yaw_deg=-8.0, roof_mat=clay_tile, roof_h=2.3, floors=2, bay_pitch=6.8,
               arcade_ground=True, z_grade=1.1, plinth_mat=revetment, band_mat=trim,
               horseshoe=True, pilasters=True, max_bays=9)
    # Inner courtyard colonnade divider
    wing_block(m, -6.0, -4.0, -1.0, 9.8, 52.0, 11.0, red_plaster, trim, dark, lod,
               yaw_deg=85.0, floors=2, bay_pitch=6.0, arcade_ground=True, parapet_h=0.9,
               z_grade=1.1, band_mat=trim, horseshoe=True, pilasters=True, max_bays=8)

    # Central courtyard octagonal marble fountain & garden terrace plinth
    courtyard_fountain(m, -26.0, -6.0, 1.10, 3.2, whitewash, water, trim, lod)
    courtyard_fountain(m, 16.0, -20.0, 1.10, 2.8, whitewash, water, trim, lod)

    # 5. Domed Citadel Mosque pavilion & Ottoman minaret turret (NE inner terrace)
    wing_block(m, 18.0, 18.0, -1.0, 11.2, 22.0, 20.0, whitewash, trim, dark, lod,
               yaw_deg=0.0, floors=1, bay_pitch=5.5, arcade_ground=True, parapet_h=0.9,
               z_grade=1.1, band_mat=red_plaster, horseshoe=True, pilasters=True, max_bays=4)
    ottoman_dome(m, 18.0, 18.0, 11.4, 5.2, 5.8, whitewash, trim, warm_ochre, dark, lod,
                 drum_h=2.6, finial_mat=gold, ribs=True, n_ribs=12)
    pencil_minaret(m, 30.0, 28.0, 2.0, 26.0, 1.35, whitewash, trim, revetment,
                   gold, lod, balconies=1, dark_mat=dark)


if __name__ == "__main__":
    export("tripoli-red-castle", SIZE, build, grade=GRADE)
