"""Citadel of Cairo & Mosque of Muhammad Ali — mid-1944 (spec 0025, egypt-delta-1944).

Saladin's Mokattam bluff citadel curtain walls, semicircular Ayyubid/Mamluk
towers, Bab al-Azab twin-towered western gateway, and the crowning alabaster-
limestone Mosque of Muhammad Ali (grand lead-clad central dome, 4 half-domes,
4 corner cupolas, twin 84 m Ottoman pencil minarets, colonnaded Sahn courtyard
with domed Shadirvan pavilion & brass-capped Clock Tower), plus the Mosque of
al-Nasir Muhammad, Al-Gawhara Palace, and Mosque of Sulayman Pasha.

Anchor: way/24908286 (Salah El Din Citadel), 915.065 x 686.449 m envelope,
long edge bearing 75.3725 deg. Local GLO-90 relief spans 48.10 m from the
western Bab al-Azab approach (48.9 m MSL) up to the Mokattam crest (97.1 m MSL).
Every wall, tower, and courtyard samples the embedded 19x15 DEM grid relative
to GRADE (-242.5, -49.5) on the Mosque of Muhammad Ali terrace, with -14 m
battered limestone escarpment skirts down the bluff.
"""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from landmark_mesh import export, material
from maghreb_masonry import (
    bastion_tower,
    half_dome,
    make_terrain_sampler,
    ottoman_dome,
    pencil_minaret,
    polygon_ground_fill,
    ring_curtain,
    square_minaret,
    wing_block,
)

SIZE = (915.065, 686.449)
GRADE = (-242.49, -49.51)

# 19x15 Copernicus GLO-90 elevation grid (m MSL) across [-457.5..457.5] x [-343.2..343.2]
_DEM_XS = (-457.5, -406.7, -355.9, -305.0, -254.2, -203.3, -152.5, -101.7, -50.8, 0.0,
           50.8, 101.7, 152.5, 203.3, 254.2, 305.0, 355.9, 406.7, 457.5)
_DEM_YS = (-343.2, -294.2, -245.2, -196.1, -147.1, -98.1, -49.0, 0.0, 49.0, 98.1,
           147.1, 196.1, 245.2, 294.2, 343.2)
_DEM_GRID = (
    (43.87, 47.13, 51.33, 56.58, 61.85, 67.42, 72.13, 76.38, 74.88, 73.02, 69.68, 67.76, 68.39, 68.51, 68.12, 69.50, 71.71, 82.88, 94.96),
    (44.56, 47.83, 53.85, 62.65, 70.04, 76.74, 80.04, 82.84, 79.79, 76.63, 72.35, 69.71, 69.70, 69.29, 68.54, 69.90, 71.98, 84.82, 97.28),
    (45.14, 48.54, 56.88, 69.22, 78.41, 86.38, 87.91, 88.54, 84.22, 79.97, 75.43, 72.60, 71.84, 70.93, 69.92, 71.23, 73.14, 83.63, 92.52),
    (45.25, 49.41, 60.11, 74.80, 83.58, 91.06, 91.19, 90.67, 86.66, 82.66, 78.72, 76.05, 74.66, 73.15, 71.65, 72.61, 74.55, 82.01, 87.16),
    (45.48, 50.38, 63.66, 80.63, 88.10, 93.94, 92.64, 91.03, 87.78, 84.88, 82.46, 80.75, 79.61, 77.95, 76.19, 76.12, 76.64, 79.62, 81.39),
    (46.38, 52.97, 66.48, 82.60, 89.51, 94.88, 93.79, 92.25, 89.84, 87.89, 86.52, 85.40, 84.47, 82.71, 80.72, 79.44, 78.12, 76.56, 75.74),
    (47.54, 55.91, 68.94, 83.22, 89.75, 95.00, 94.93, 94.43, 93.29, 92.12, 91.01, 89.60, 88.16, 87.24, 86.18, 84.87, 82.50, 77.87, 74.91),
    (48.20, 56.41, 68.37, 80.72, 88.79, 94.74, 95.45, 95.85, 95.89, 95.63, 95.14, 93.67, 91.78, 91.90, 91.70, 90.65, 87.45, 80.79, 76.58),
    (48.64, 56.10, 66.36, 76.97, 87.06, 93.95, 94.92, 95.39, 95.42, 95.49, 95.50, 94.69, 93.77, 94.18, 94.36, 93.85, 90.68, 84.02, 79.28),
    (48.79, 56.04, 64.88, 74.15, 84.58, 91.57, 93.13, 94.26, 94.81, 95.42, 95.94, 95.82, 95.66, 96.07, 96.27, 96.01, 93.19, 87.79, 83.16),
    (48.84, 56.09, 63.92, 71.97, 80.37, 85.65, 87.21, 89.79, 92.62, 94.69, 96.42, 95.95, 95.80, 96.56, 97.06, 97.19, 95.22, 91.49, 86.65),
    (49.00, 55.95, 62.59, 69.35, 76.05, 80.01, 81.49, 85.65, 90.75, 94.13, 96.79, 95.82, 95.46, 96.47, 97.19, 97.58, 96.76, 95.05, 89.40),
    (49.22, 55.57, 60.68, 66.23, 72.18, 76.10, 78.60, 82.40, 86.71, 89.95, 92.60, 92.10, 92.44, 94.32, 95.79, 96.88, 97.29, 97.47, 91.07),
    (49.67, 55.51, 59.29, 63.49, 68.33, 72.35, 75.85, 79.03, 82.27, 85.00, 87.06, 86.81, 87.80, 90.44, 92.62, 94.48, 94.99, 95.16, 87.49),
    (50.62, 56.71, 60.49, 63.58, 66.39, 69.60, 72.90, 74.92, 77.11, 79.74, 81.65, 81.90, 83.23, 85.88, 88.65, 91.39, 92.16, 92.20, 83.81),
)

terrain_z = make_terrain_sampler(_DEM_XS, _DEM_YS, _DEM_GRID, GRADE)

# Outer Citadel enclosure ring from way/24908286 (40 vertices, local metres)
CURTAIN_RING = (
    (-88.86, 233.06), (-127.55, 217.63), (-154.07, 228.88), (-210.49, 299.51),
    (-280.63, 343.22), (-316.92, 275.10), (-363.25, 301.38), (-405.61, 261.75),
    (-424.16, 215.73), (-457.46, 188.14), (-421.37, 179.27), (-446.02, 60.74),
    (-426.89, -51.74), (-403.55, -123.26), (-345.16, -123.24), (-305.92, -105.85),
    (-309.74, -141.01), (-304.18, -177.66), (-284.62, -238.68), (-227.38, -250.52),
    (-188.63, -285.26), (-184.12, -306.60), (-130.49, -306.98), (-97.94, -327.54),
    (-44.74, -343.20), (-32.33, -165.54), (-54.74, -26.82), (28.98, 5.24),
    (167.27, -13.10), (244.72, -7.55), (322.65, -25.38), (354.11, 42.19),
    (384.97, 154.58), (394.72, 210.69), (416.69, 256.76), (457.53, 289.07),
    (429.32, 343.22), (377.90, 304.76), (336.18, 286.11), (297.98, 335.59),
    (201.86, 311.29), (123.01, 284.28), (67.91, 274.04), (-39.99, 308.91),
)

# Named Ayyubid/Mamluk curtain towers inside way/24908286
BASTION_TOWERS = (
    (-405.0, 261.0, 8.5, 16.0),
    (-281.0, 340.0, 9.0, 16.5),
    (-426.0, -52.0, 9.5, 16.0),
    (-306.0, -141.0, 9.0, 17.5),
    (-201.0, -266.0, 8.5, 16.0),
    (-45.0, -341.0, 10.5, 19.0),
    (322.0, -24.0, 9.5, 17.0),   # Burg al-Tarfa
    (430.0, 336.0, 10.5, 19.5),  # Burg al-Ramla / al-Haddad NE corner
    (298.0, 333.0, 9.5, 17.5),   # Burg al-Saharaa
    (112.0, 289.0, 9.0, 16.5),
    (-98.0, 236.0, 8.5, 16.0),   # Middle curtain tower
)


def _rot(x, y, cx, cy, ang_deg):
    a = math.radians(ang_deg)
    ca, sa = math.cos(a), math.sin(a)
    return (cx + x * ca - y * sa, cy + x * sa + y * ca)


def _build_muhammad_ali_mosque(m, lod, stone, alabaster, trim, lead, lead_rib,
                               dark, gold, marble):
    """Mosque of Muhammad Ali on relation/446128 (centre -242.5, -49.5, yaw -38 deg)."""
    cx, cy = -242.49, -49.51
    yaw = -38.0
    tz = 1.5  # Mosque terrace sits +1.5 m above GRADE on battered escarpment plinth

    # Massive -14 m battered limestone escarpment plinth under entire 122 x 62 m footprint
    px, py = _rot(-4.0, 0.0, cx, cy, yaw)
    wing_block(m, px, py, tz - 15.5, tz, 124.0, 64.0, stone, trim, dark, lod,
               yaw_deg=yaw, parapet_h=1.2)
    # Marble courtyard paving
    sx, sy = _rot(-30.0, 0.0, cx, cy, yaw)
    wing_block(m, sx, sy, tz - 0.5, tz + 0.35, 58.0, 56.0, marble, trim, dark, lod,
               yaw_deg=yaw, parapet_h=0.0)

    # Prayer hall (SE half, local u = +22 m): 45 x 48 m alabaster hall (h = 22 m)
    hx, hy = _rot(24.0, 0.0, cx, cy, yaw)
    wing_block(m, hx, hy, tz - 2.0, tz + 21.5, 45.0, 48.0, alabaster, trim, dark, lod,
               yaw_deg=yaw, floors=2, bay_pitch=7.2, parapet_h=1.1)

    # Grand central Ottoman lead dome (radius 11.2 m, drum + dome apex +52 m above terrace)
    ottoman_dome(m, hx, hy, tz + 21.5, 11.2, 17.5, lead, alabaster, lead_rib, dark, lod,
                 drum_h=11.0, finial_mat=gold, ribs=True)

    # 4 grand half-domes flanking the central dome + 4 corner cupolas
    for ang_offset in (0.0, 90.0, 180.0, 270.0):
        dx, dy = _rot(24.0 + 11.2 * math.cos(math.radians(ang_offset)),
                      11.2 * math.sin(math.radians(ang_offset)), cx, cy, yaw)
        half_dome(m, dx, dy, tz + 20.5, 9.6, 10.5, yaw + ang_offset, lead, lead_rib, lod)
    for su in (-15.5, 15.5):
        for sv in (-16.5, 16.5):
            qx, qy = _rot(24.0 + su, sv, cx, cy, yaw)
            ottoman_dome(m, qx, qy, tz + 21.5, 4.4, 4.8, lead, alabaster, lead_rib,
                         dark, lod, drum_h=2.0, finial_mat=gold, ribs=False, small=True)

    # Twin slender 84 m Ottoman pencil minarets on NW/SW prayer-hall corners
    for sv in (-22.5, 22.5):
        mx, my = _rot(4.0, sv, cx, cy, yaw)
        pencil_minaret(m, mx, my, tz + 4.0, 80.0, 2.55, alabaster, trim, lead,
                       gold, lod, balconies=3)

    # Colonnaded Sahn courtyard wings (3 sides around NW half, u = -56..+2 m)
    for sv in (-24.5, 24.5):
        rx, ry = _rot(-28.0, sv, cx, cy, yaw)
        wing_block(m, rx, ry, tz - 1.0, tz + 10.5, 58.0, 7.2, alabaster, trim, dark, lod,
                   yaw_deg=yaw, floors=1, bay_pitch=6.5, arcade_ground=True, parapet_h=0.8)
        if lod == 0:
            for k in range(7):
                du = -52.0 + k * 8.0
                dx, dy = _rot(du, sv, cx, cy, yaw)
                ottoman_dome(m, dx, dy, tz + 10.6, 3.1, 2.8, lead, alabaster, lead_rib,
                             dark, lod, drum_h=0.8, ribs=False, small=True)
    # NW courtyard front & Clock Tower (centre NW facade)
    wx, wy = _rot(-56.0, 0.0, cx, cy, yaw)
    wing_block(m, wx, wy, tz - 1.0, tz + 10.5, 7.2, 56.0, alabaster, trim, dark, lod,
               yaw_deg=yaw, floors=1, bay_pitch=6.5, arcade_ground=True, parapet_h=0.8)
    # Brass-domed Clock Tower gifted by King Louis-Philippe
    wing_block(m, wx, wy, tz + 10.5, tz + 30.0, 6.2, 6.2, trim, alabaster, dark, lod,
               yaw_deg=yaw, floors=2, bay_pitch=5.0, parapet_h=0.9)
    ottoman_dome(m, wx, wy, tz + 30.2, 2.8, 3.6, gold, trim, lead_rib, dark, lod,
                 drum_h=2.5, finial_mat=gold, ribs=False, small=True)

    # Shadirvan octagonal ablution pavilion at centre of Sahn (-276.1, -22.1)
    sx2, sy2 = -276.1, -22.1
    wing_block(m, sx2, sy2, tz, tz + 5.8, 9.0, 9.0, marble, trim, dark, lod,
               yaw_deg=yaw, floors=1, bay_pitch=4.5, arcade_ground=True, parapet_h=0.6)
    ottoman_dome(m, sx2, sy2, tz + 6.0, 4.4, 4.6, lead, alabaster, lead_rib, dark, lod,
                 drum_h=1.4, finial_mat=gold, ribs=False, small=True)


def build(m, lod):
    stone = material("Mokattam warm buff limestone", (0.458, 0.378, 0.252), 0.94)
    trim = material("Citadel dressed pale stone", (0.565, 0.488, 0.352), 0.90)
    alabaster = material("Muhammad Ali cream alabaster", (0.648, 0.585, 0.468), 0.82)
    marble = material("Sahn courtyard pale marble", (0.680, 0.635, 0.545), 0.78)
    ochre = material("Mamluk/Ottoman ochre plaster", (0.525, 0.388, 0.232), 0.92)
    lead = material("Ottoman lead-clad domes", (0.145, 0.158, 0.172), 0.55, 0.35)
    lead_rib = material("Lead dome seam ribs", (0.105, 0.115, 0.128), 0.62, 0.28)
    green_tile = material("Al-Nasir green glazed dome", (0.095, 0.265, 0.148), 0.52)
    clay_tile = material("Gawhara terracotta tile roof", (0.285, 0.095, 0.042), 0.90)
    gold = material("Gilded crescent finials", (0.560, 0.415, 0.115), 0.42, 0.65)
    dark = material("Recessed arches and openings", (0.024, 0.022, 0.020), 0.97)

    # 1. Outer Citadel curtain wall & -14 m battered Mokattam escarpment plinth
    # (sub-grade solid fill preserves polygon envelope while natural Mokattam hill shows inside)
    polygon_ground_fill(m, CURTAIN_RING, terrain_z, stone, dz=-3.5, skirt=14.0, inset=3.5)
    ring_curtain(m, CURTAIN_RING, terrain_z, stone, trim, lod,
                 wall_h=11.5, width=3.4, batter=1.2, skirt=14.0,
                 parapet_h=1.35, merlons=False)

    # 2. Ayyubid & Mamluk flanking bastion towers
    for tx, ty, tr, th in BASTION_TOWERS:
        tz = terrain_z(tx, ty)
        bastion_tower(m, tx, ty, tz - 12.0, tz + th, tr, stone, trim, lod, parapet=True)

    # Bab al-Azab twin-towered gatehouse on the lower NW cliff (-437.2, 198.8)
    baz_z = terrain_z(-437.2, 198.8)
    for dy in (-10.5, 10.5):
        bastion_tower(m, -441.0, 198.8 + dy, baz_z - 10.0, baz_z + 18.0, 6.2,
                      stone, trim, lod, parapet=True)
    wing_block(m, -438.0, 198.8, baz_z - 6.0, baz_z + 13.5, 10.0, 16.0, stone, trim,
               dark, lod, yaw_deg=0.0, floors=1, bay_pitch=6.0, arcade_ground=True)

    # 3. Mosque of Muhammad Ali (crowning centerpiece)
    _build_muhammad_ali_mosque(m, lod, stone, alabaster, trim, lead, lead_rib,
                               dark, gold, marble)

    # 4. Mosque of Al-Nasir Muhammad (relation/446129 at -136.3, -2.2)
    nz = terrain_z(-136.28, -2.20)
    nyaw = -33.0
    for u, v, l, w in ((-22.0, 0.0, 14.0, 56.0), (22.0, 0.0, 18.0, 56.0),
                       (0.0, -23.0, 52.0, 12.0), (0.0, 23.0, 52.0, 12.0)):
        rx, ry = _rot(u, v, -136.28, -2.20, nyaw)
        wing_block(m, rx, ry, nz - 6.0, nz + 11.5, l, w, ochre, trim, dark, lod,
                   yaw_deg=nyaw, floors=1, bay_pitch=6.5, arcade_ground=True, parapet_h=1.1)
    # Green glazed dome over mihrab + twin Mamluk minarets
    mx, my = _rot(22.0, 0.0, -136.28, -2.20, nyaw)
    ottoman_dome(m, mx, my, nz + 11.5, 6.2, 7.8, green_tile, ochre, trim, dark, lod,
                 drum_h=3.2, finial_mat=gold, ribs=False, small=True)
    for mu, mv, mh in ((-24.0, 24.0, 34.0), (24.0, -24.0, 31.0)):
        tx, ty = _rot(mu, mv, -136.28, -2.20, nyaw)
        square_minaret(m, tx, ty, nz, 4.6, mh, ochre, trim, green_tile, dark,
                       gold, lod, yaw_deg=nyaw)

    # 5. Al-Gawhara Palace (relation/16886994 at -184.8, -230.4)
    gz = terrain_z(-184.8, -230.4)
    wing_block(m, -145.0, -258.0, gz - 10.0, gz + 12.5, 110.0, 28.0, ochre, trim, dark, lod,
               yaw_deg=-9.0, roof_mat=clay_tile, roof_h=3.8, floors=2, bay_pitch=10.5)
    wing_block(m, -235.0, -205.0, gz - 10.0, gz + 12.0, 55.0, 32.0, ochre, trim, dark, lod,
               yaw_deg=-4.0, roof_mat=clay_tile, roof_h=3.6, floors=2, bay_pitch=10.5)

    # 6. Mosque of Sulayman Pasha (relation/16841663 at 233.9, 270.4)
    sz = terrain_z(233.94, 270.36)
    wing_block(m, 233.94, 270.36, sz - 8.0, sz + 9.0, 34.0, 30.0, stone, trim, dark, lod,
               yaw_deg=44.0, floors=1, bay_pitch=7.5, arcade_ground=True, parapet_h=0.9)
    ottoman_dome(m, 238.0, 274.0, sz + 9.0, 5.2, 6.2, green_tile, stone, trim, dark, lod,
                 drum_h=2.5, finial_mat=gold, ribs=False, small=True)
    pencil_minaret(m, 224.0, 260.0, sz + 2.0, 32.0, 1.45, trim, alabaster, lead,
                   gold, lod, balconies=2)

    # 7. Bab al-Qulla inner partition wall & Northern Enclosure Harem Palace / Garrison
    inner_ring = (
        (-42.0, 225.0), (-36.0, 120.0), (-25.0, 25.0), (-45.0, -52.0),
    )
    for (ax, ay), (bx, by) in zip(inner_ring[:-1], inner_ring[1:]):
        mx, my = (ax + bx) * 0.5, (ay + by) * 0.5
        iz = terrain_z(mx, my)
        seg = math.hypot(bx - ax, by - ay)
        iyaw = math.degrees(math.atan2(by - ay, bx - ax))
        wing_block(m, mx, my, iz - 8.0, iz + 11.0, seg, 3.6, stone, trim, dark, lod,
                   yaw_deg=iyaw, floors=1, bay_pitch=999.0, parapet_h=0.9)

    # Harem Palace (now National Military Museum) quadrangle in Northern Enclosure
    hz = terrain_z(155.0, 155.0)
    hyaw = 14.0
    for hu, hv, hl, hw in ((0.0, -44.0, 128.0, 20.0), (0.0, 44.0, 128.0, 20.0),
                           (-54.0, 0.0, 20.0, 108.0), (54.0, 0.0, 20.0, 108.0)):
        rx, ry = _rot(hu, hv, 155.0, 155.0, hyaw)
        wing_block(m, rx, ry, hz - 8.0, hz + 12.5, hl, hw, ochre, trim, dark, lod,
                   yaw_deg=hyaw, roof_mat=clay_tile, roof_h=3.2, floors=2, bay_pitch=14.0)
    # Eastern administrative barracks & middle ward hall
    bz = terrain_z(305.0, 130.0)
    wing_block(m, 305.0, 130.0, bz - 8.0, bz + 10.5, 92.0, 26.0, stone, trim, dark, lod,
               yaw_deg=72.0, roof_mat=clay_tile, roof_h=2.8, floors=2, bay_pitch=14.0)
    wing_block(m, -82.0, 135.0, terrain_z(-82.0, 135.0) - 6.0, terrain_z(-82.0, 135.0) + 10.5,
               74.0, 22.0, stone, trim, dark, lod,
               yaw_deg=-18.0, floors=2, bay_pitch=14.0, parapet_h=0.8)


if __name__ == "__main__":
    export("cairo-citadel", SIZE, build, grade=GRADE)
