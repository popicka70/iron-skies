"""Citadel of Qaitbay, Alexandria — mid-1944 (spec 0025, egypt-delta-1944).

1477 Mamluk coastal fortress on the Pharos headland at Alexandria's Eastern
Harbour: stepped crenellated golden-limestone outer bastion circuit with 9
projecting cylindrical sea towers, tide-darkened battered seawall plinth
(-12 m into harbour), raised sandstone flagstone courtyard (sealing above the
+0.37 m GLO-90 headland crown), arched inner garrison galleries, courtyard
cistern wellhead, and the 3-storey square Mamluk keep with ablaq portal,
pilastered arched windows, four corbelled corner bartizan watch-turrets, and
ribbed octagonal mosque dome.

Anchor: relation/8410048 (Citadel of Qaitbay), 142.782 x 163.503 m envelope,
long edge bearing 64.2298 deg. Sub-anchor: way/602123355 (keep at +23.39, +28.71).
Every light stone tone is calibrated <= 0.43 linear RGB for AgX.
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
    polygon_ground_fill,
    ring_curtain,
    wing_block,
)

SIZE = (142.782, 163.503)
GRADE = (23.39, 28.71)

# 22-point outer defensive wall from relation/8410048 (local metres)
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
    # AgX-calibrated Alexandria golden limestone & Mamluk ablaq palette (<= 0.43 linear RGB)
    stone = material("Qaitbay golden Alexandria limestone", (0.352, 0.282, 0.184), 0.92)
    trim = material("Qaitbay dressed buff limestone", (0.408, 0.342, 0.236), 0.89)
    ablaq = material("Mamluk ablaq ochre-red stone", (0.285, 0.138, 0.088), 0.91)
    plinth = material("Tide-darkened harbour seawall", (0.235, 0.192, 0.138), 0.95)
    paving = material("Courtyard sandstone flagstones", (0.362, 0.296, 0.200), 0.94)
    paving_hi = material("Keep terrace dressed paving", (0.394, 0.330, 0.228), 0.92)
    dome_mat = material("Keep mosque cream stone dome", (0.422, 0.366, 0.272), 0.86)
    water = material("Cistern shaded water", (0.055, 0.155, 0.150), 0.22)
    gold = material("Muted brass crescent finial", (0.470, 0.342, 0.095), 0.44, 0.62)
    dark = material("Recessed casemates and windows", (0.022, 0.020, 0.018), 0.97)

    def flat_z(_x, _y):
        return 0.0

    # 1. Solid seawall headland core (-12 m skirt into harbour) + raised courtyard deck (+0.85 m)
    #    Raising courtyard paving to +0.85 m cleanly seals above the +0.37 m GLO-90 headland crown.
    polygon_ground_fill(m, OUTER_RING, flat_z, plinth, dz=0.25, skirt=12.25, inset=1.5, level_z=0.0)
    polygon_ground_fill(m, OUTER_RING, flat_z, paving, dz=0.85, skirt=1.5, inset=2.1, level_z=0.0)

    # 2. Outer stepped-crenellation fortification curtain with sea-darkened lower revetment & cordon
    ring_curtain(m, OUTER_RING, flat_z, stone, trim, lod,
                 wall_h=10.5, width=3.2, batter=0.88, skirt=12.0,
                 parapet_h=1.25, merlons=(lod == 0), merlon_pitch=2.9, level_z=0.0,
                 base_mat=plinth, dark_mat=dark, cordon=True, embrasures=True,
                 stepped_merlons=True)

    # 3. Projecting cylindrical sea bastions with cordon, embrasures & stepped merlons
    for bx, by, br, bh in BASTIONS:
        bastion_tower(m, bx, by, -12.0, bh, br, stone, trim, lod,
                      sides=(14, 8, 6)[lod], parapet=True, base_mat=plinth,
                      dark_mat=dark)

    # 4. Inner courtyard vaulted garrison gallery wings (west/south/east inner faces)
    wing_block(m, -48.0, -25.0, -1.0, 7.8, 82.0, 8.5, stone, trim, dark, lod,
               yaw_deg=79.0, floors=1, bay_pitch=6.8, arcade_ground=True, parapet_h=0.85,
               z_grade=0.85, band_mat=ablaq, pilasters=True, max_bays=11)
    wing_block(m, 0.0, -68.0, -1.0, 7.8, 86.0, 8.5, stone, trim, dark, lod,
               yaw_deg=0.0, floors=1, bay_pitch=6.8, arcade_ground=True, parapet_h=0.85,
               z_grade=0.85, band_mat=ablaq, pilasters=True, max_bays=11)
    wing_block(m, 49.0, -18.0, -1.0, 7.8, 62.0, 8.5, stone, trim, dark, lod,
               yaw_deg=86.0, floors=1, bay_pitch=6.8, arcade_ground=True, parapet_h=0.85,
               z_grade=0.85, band_mat=ablaq, pilasters=True, max_bays=8)

    # South outer fortified entrance gatehouse (historic harbour approach)
    arched_portal(m, -8.0, -77.6, 0.6, 0.0, 11.5, 11.8, 5.2,
                  stone, ablaq, trim, dark, lod)

    # Central courtyard raised terrace curb & octagonal Mamluk cistern wellhead
    if lod < 2:
        courtyard_fountain(m, 4.0, -16.0, 0.85, 3.4, trim, water, stone, lod)
        # Raised stone flagstone apron & ceremonial steps leading to Keep south portal
        m.block(23.39, 28.71, 0.65, 42.5, 42.5, 0.65, paving_hi)
        if lod == 0:
            for k in range(3):
                m.block(23.39, 8.4 - k * 1.15, 0.85, 11.0, 1.3, 0.55 - k * 0.16, trim)

    # 5. 1477 Mamluk Keep (way/602123355 centred at +23.39, +28.71, yaw 1 deg)
    kx, ky = 23.39, 28.71
    kw = 33.5
    keep_h = 18.2
    wing_block(m, kx, ky, -4.0, keep_h, kw, kw, stone, trim, dark, lod,
               yaw_deg=1.0, floors=3, bay_pitch=6.2, parapet_h=1.4, z_grade=1.2,
               plinth_mat=plinth, band_mat=ablaq, pilasters=True, max_bays=5)
    # Monumental Mamluk ablaq entrance portal on south face of the Keep
    arched_portal(m, kx, ky - kw * 0.5 - 0.6, 1.1, 1.0, 8.2, 10.6, 2.2,
                  trim, ablaq, stone, dark, lod)
    # Four cylindrical Mamluk corner watch-turrets rising above keep roof
    for sx in (-1.0, 1.0):
        for sy in (-1.0, 1.0):
            bastion_tower(m, kx + sx * (kw * 0.49), ky + sy * (kw * 0.49),
                          -2.0, keep_h + 4.4, 3.25, trim, stone, lod,
                          sides=(12, 8, 6)[lod], parapet=True, cap=(lod < 2),
                          base_mat=stone, dark_mat=dark, cap_mat=dome_mat,
                          finial_mat=gold)
    # Central ribbed octagonal mosque lantern & stone dome crowning the keep roof
    ottoman_dome(m, kx, ky, keep_h - 0.2, 4.6, 4.8, dome_mat, trim, stone, dark, lod,
                 drum_h=3.0, finial_mat=gold, ribs=True, n_ribs=12)


if __name__ == "__main__":
    export("alexandria-qaitbay-citadel", SIZE, build, grade=GRADE)
