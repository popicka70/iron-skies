"""Citadel of Qaitbay, Alexandria — mid-1944 (spec 0025, egypt-delta-1944).

1477 Mamluk coastal fortress on the Pharos headland at Alexandria's Eastern
Harbour: crenellated golden-limestone outer bastion circuit with 9 projecting
cylindrical sea towers, -12 m battered seawall skirt down to the harbour floor,
inner vaulted courtyard galleries, and the 3-storey square Mamluk keep with
four corner watch-turrets and central octagonal mosque lantern/dome.

Anchor: relation/8410048 (Citadel of Qaitbay), 142.782 x 163.503 m envelope,
long edge bearing 64.2298 deg. Sub-anchor: way/602123355 (keep at +23.39, +28.71).
"""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from landmark_mesh import export, material
from maghreb_masonry import (
    alem,
    bastion_tower,
    ottoman_dome,
    polygon_ground_fill,
    ring_curtain,
    wing_block,
)

SIZE = (142.782, 163.503)
GRADE = (23.39, 28.71)

# 36-point outer defensive wall from relation/8410048 (local metres)
OUTER_RING = (
    (-71.39, 31.61), (-65.43, 15.84), (-63.84, -16.73), (-59.37, -39.93),
    (-54.41, -61.61), (-53.52, -77.54), (-45.03, -77.99), (-26.47, -78.19),
    (4.53, -78.30), (41.39, -78.86), (55.24, -74.89), (54.74, -60.68),
    (65.29, -51.50), (71.39, 10.92), (59.93, 12.45), (58.04, 22.72),
    (50.51, 35.03), (47.98, 51.23), (48.27, 74.86), (17.01, 74.19),
    (0.65, 77.12), (-66.25, 39.44),
)

# Projecting cylindrical corner & flank bastions traced from relation/8410048
BASTIONS = (
    (-64.2, 11.5, 4.6, 12.5),
    (-62.5, -21.5, 4.6, 12.5),
    (-58.0, -44.5, 4.8, 12.5),
    (-53.8, -65.0, 5.2, 13.0),
    (-28.8, -77.5, 4.4, 12.5),
    (8.8, -77.5, 4.4, 12.5),
    (46.2, -77.5, 4.6, 13.0),
    (54.5, -64.5, 4.8, 13.0),
    (8.5, 75.5, 7.2, 13.8),  # Main round headland sea bastion
)


def build(m, lod):
    stone = material("Qaitbay golden Alexandria limestone", (0.488, 0.398, 0.268), 0.92)
    trim = material("Qaitbay dressed buff limestone", (0.578, 0.495, 0.355), 0.89)
    plinth = material("Weathered sea-washed seawall", (0.345, 0.285, 0.205), 0.95)
    paving = material("Courtyard sandstone paving", (0.515, 0.435, 0.305), 0.94)
    dome_mat = material("Keep mosque cream stone dome", (0.595, 0.525, 0.405), 0.86)
    gold = material("Muted brass crescent finial", (0.520, 0.385, 0.115), 0.45, 0.60)
    dark = material("Recessed casemates and windows", (0.025, 0.024, 0.022), 0.97)

    def flat_z(_x, _y):
        return 0.0

    # 1. Solid seawall headland core & courtyard terrace (-12 m skirt into harbour, exact polygon fill)
    polygon_ground_fill(m, OUTER_RING, flat_z, plinth, dz=-0.3, skirt=11.7, inset=1.6, level_z=0.0)
    polygon_ground_fill(m, OUTER_RING, flat_z, paving, dz=0.25, skirt=1.2, inset=2.2, level_z=0.0)

    # 2. Outer crenellated fortification curtain & -12 m battered seawall skirt
    ring_curtain(m, OUTER_RING, flat_z, stone, trim, lod,
                 wall_h=10.5, width=3.2, batter=0.85, skirt=12.0,
                 parapet_h=1.25, merlons=(lod == 0), level_z=0.0)

    # 3. Projecting cylindrical bastions
    for bx, by, br, bh in BASTIONS:
        bastion_tower(m, bx, by, -12.0, bh, br, stone, trim, lod, parapet=True)

    # 4. Inner courtyard vaulted gallery wings (west/south/east inner faces)
    wing_block(m, -48.0, -25.0, -1.0, 7.6, 82.0, 8.5, stone, trim, dark, lod,
               yaw_deg=79.0, floors=1, bay_pitch=6.5, arcade_ground=True, parapet_h=0.8)
    wing_block(m, 0.0, -68.0, -1.0, 7.6, 86.0, 8.5, stone, trim, dark, lod,
               yaw_deg=0.0, floors=1, bay_pitch=6.5, arcade_ground=True, parapet_h=0.8)
    wing_block(m, 49.0, -18.0, -1.0, 7.6, 62.0, 8.5, stone, trim, dark, lod,
               yaw_deg=86.0, floors=1, bay_pitch=6.5, arcade_ground=True, parapet_h=0.8)

    # 5. 1477 Mamluk Keep (way/602123355 centred at +23.39, +28.71, yaw 1 deg)
    kx, ky = 23.39, 28.71
    kw = 33.5
    keep_h = 18.2
    wing_block(m, kx, ky, -4.0, keep_h, kw, kw, stone, trim, dark, lod,
               yaw_deg=1.0, floors=3, bay_pitch=6.2, parapet_h=1.4)
    # String course cornice bands on keep
    if lod < 2:
        for bz in (6.2, 12.2):
            m.block(kx, ky, bz, kw + 0.55, kw + 0.55, 0.42, trim)
    # Four cylindrical Mamluk corner watch-turrets rising above keep roof
    for sx in (-1.0, 1.0):
        for sy in (-1.0, 1.0):
            bastion_tower(m, kx + sx * (kw * 0.49), ky + sy * (kw * 0.49),
                          -2.0, keep_h + 4.4, 3.25, trim, stone, lod,
                          parapet=True, cap=(lod < 2))
    # Central octagonal mosque lantern & dome crowning the keep roof
    ottoman_dome(m, kx, ky, keep_h - 0.2, 4.6, 4.8, dome_mat, trim, stone, dark, lod,
                 drum_h=3.0, finial_mat=gold, ribs=False)


if __name__ == "__main__":
    export("alexandria-qaitbay-citadel", SIZE, build, grade=GRADE)
