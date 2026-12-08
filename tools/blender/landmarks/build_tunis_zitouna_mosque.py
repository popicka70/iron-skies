"""Al-Zaytuna Mosque (Grand Mosque of Tunis) — mid-1944 (spec 0025, tunisia-1944).

Heart of the Tunis Medina (founded 732 CE, 1894 Almohad-revival square minaret):
cream/ochre Medina stone perimeter (-7 m plinth), open sunlit marble courtyard
(Sahn) enclosed by three hipped terracotta-tiled portico galleries (riwaqs) on
horseshoe-arched colonnades, the broad SE hypostyle prayer hall crowned by the
ribbed Qubbat al-Bahw courtyard dome & mihrab dome, and the 43 m square Almohad/
Ziri stone minaret on the NW corner.

Anchor: relation/1552764 (Zaytuna Mosque), 75.940 x 79.678 m envelope, long edge
bearing 46.6796 deg (+X = NE toward prayer hall/qibla flank, +Y = NW).
Sub-anchor: way/521318798 (43 m square minaret at -27.41, +35.02).
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from landmark_mesh import export, material
from maghreb_masonry import (
    ottoman_dome,
    ring_curtain,
    square_minaret,
    wing_block,
)

SIZE = (75.940, 79.678)
GRADE = (-27.41, 35.02)

# 15-point perimeter ring from relation/1552764 (local metres)
OUTER_RING = (
    (-36.95, 34.65), (-37.97, 18.22), (-31.41, 17.66), (-33.45, -39.84),
    (37.70, -37.50), (37.97, -31.09), (33.16, -30.57), (37.97, 28.54),
    (0.33, 35.18), (0.81, 39.00), (-5.60, 39.64), (-6.00, 36.19),
    (-23.02, 39.64), (-31.63, 39.84), (-31.71, 35.41),
)


def build(m, lod):
    stone = material("Tunis Medina warm cream stone", (0.555, 0.482, 0.365), 0.92)
    trim = material("Zaytuna carved ivory limestone", (0.648, 0.585, 0.468), 0.88)
    limewash = material("Whitewashed courtyard wall", (0.665, 0.630, 0.565), 0.90)
    marble = material("Sahn courtyard pale stone paving", (0.615, 0.575, 0.495), 0.84)
    clay_tile = material("Tunisian glazed terracotta portico roof", (0.335, 0.125, 0.052), 0.88)
    green_tile = material("Qubbat al-Bahw green-ochre dome", (0.125, 0.255, 0.145), 0.60)
    gold = material("Gilded three-sphere jamur finial", (0.560, 0.415, 0.115), 0.42, 0.65)
    dark = material("Recessed horseshoe arches & windows", (0.025, 0.022, 0.020), 0.97)

    def flat_z(_x, _y):
        return 0.0

    # 1. -7 m solid Medina stone plinth & sunken marble Sahn courtyard floor
    m.block(1.0, -1.5, -7.0, 68.0, 72.0, 7.2, stone, top=(67.0, 71.0))
    m.block(-12.0, -2.0, -0.5, 36.0, 48.0, 0.85, marble)

    # 2. Outer Medina enclosing wall (9.5 m tall, -7 m skirt)
    ring_curtain(m, OUTER_RING, flat_z, stone, trim, lod,
                 wall_h=9.2, width=2.2, batter=0.25, skirt=7.0,
                 parapet_h=0.95, merlons=(lod == 0), level_z=0.0)

    # 3. Hypostyle Prayer Hall (+X side, x = +8..+35.5, y = -36..+29)
    wing_block(m, 21.8, -3.5, -2.0, 9.5, 65.0, 27.5, limewash, trim, dark, lod,
               yaw_deg=89.0, floors=1, bay_pitch=6.5, arcade_ground=True, parapet_h=1.1)
    # Raised central nave aisle (x = 8..35, y = -2) leading to the Mihrab
    wing_block(m, 21.8, -3.5, 9.2, 11.6, 26.5, 9.0, stone, trim, dark, lod,
               yaw_deg=0.0, roof_mat=clay_tile, roof_h=1.8, floors=1, bay_pitch=6.0)
    # Qubbat al-Bahw (ribbed dome on octagonal drum overlooking courtyard)
    ottoman_dome(m, 9.5, -3.5, 11.4, 4.6, 5.4, green_tile, trim, stone, dark, lod,
                 drum_h=3.4, finial_mat=gold, ribs=True)
    # Mihrab dome near SE qibla wall
    ottoman_dome(m, 31.5, -3.5, 11.4, 4.2, 4.8, stone, trim, limewash, dark, lod,
                 drum_h=2.8, finial_mat=gold, ribs=True)

    # 4. Three hipped terracotta-tiled portico galleries (riwaqs) framing the Sahn
    # North gallery (+Y)
    wing_block(m, -12.0, 29.0, -1.0, 7.6, 40.0, 8.8, limewash, trim, dark, lod,
               yaw_deg=0.0, roof_mat=clay_tile, roof_h=2.4, floors=1, bay_pitch=4.8, arcade_ground=True)
    # South gallery (-Y)
    wing_block(m, -12.0, -32.5, -1.0, 7.6, 42.0, 9.5, limewash, trim, dark, lod,
               yaw_deg=0.0, roof_mat=clay_tile, roof_h=2.4, floors=1, bay_pitch=4.8, arcade_ground=True)
    # West gallery (-X)
    wing_block(m, -28.0, -2.0, -1.0, 7.6, 54.0, 8.6, limewash, trim, dark, lod,
               yaw_deg=90.0, roof_mat=clay_tile, roof_h=2.4, floors=1, bay_pitch=4.8, arcade_ground=True)

    # Courtyard arcade columns along the Sahn gallery fronts (LOD0)
    if lod == 0:
        for ky in range(-22, 23, 4):
            m.block(-23.2, ky, 0.2, 0.72, 0.72, 5.2, trim)
            m.block(7.5, ky, 0.2, 0.85, 0.85, 6.4, trim)
        for kx in range(-21, 6, 4):
            m.block(kx, 24.2, 0.2, 0.72, 0.72, 5.2, trim)
            m.block(kx, -27.2, 0.2, 0.72, 0.72, 5.2, trim)

    # 5. Square Almohad/Ziri Minaret (way/521318798 at -27.41, +35.02, 43.0 m apex)
    square_minaret(m, -27.41, 35.02, -4.0, 8.6, 47.0, stone, trim, green_tile,
                   dark, gold, lod, yaw_deg=1.0)


if __name__ == "__main__":
    export("tunis-zitouna-mosque", SIZE, build, grade=GRADE)
