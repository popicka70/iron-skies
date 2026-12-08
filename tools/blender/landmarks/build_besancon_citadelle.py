"""Citadelle de Besançon — the Vauban fortress above the Doubs loop, June 1944.

way/678700046 in the pinned France extract (historic=castle,
castle_type=citadel, heritage=2, wikidata Q1329976) is the mapped enceinte.
The citadel covers 11 ha on the summit of mont Saint-Étienne, about 130 m
above the Doubs; its ramparts reach 15-20 m high and 5-6 m thick (fr.wikipedia
"Citadelle de Besançon").  Vauban's 1668-1711 works, the Front Royal, the
bastioned fronts, the chapel Saint-Étienne and the barracks stood in 1944
(the site was a military prison and depot).

Frame: model_placement's oriented-envelope frame (origin = envelope centre,
+X bearing 321.63 deg along the ridge).  The mapped ring's oriented envelope is
652.22 x 288.30 m; the authored model is the wall band along the ring (a
bastioned scarp with a coping and wall-walk), the Front Royal gatehouse, the
chapel, two barracks ranges and the parade ground on the high western half.
The ring samples 315-365 m MSL, so the walls are carried down 100 m and the
plan slab sits below the lowest interior ground; the landmark uses the single
contact at the highest ring point (no max_skirt), which lets the terrain hide
the lower scarp exactly as the rock does.

Colours are an interpretation of the weathered Vauban limestone, dark slate
and the turf parade ground; no third-party art is embedded.
"""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from concave_cap import prism_ring
from landmark_mesh import export, material

SIZE = (652.222, 288.297)
BASE = -100.0
WALL_TOP = 18.0

OFF_E, OFF_N = -2.71, -21.719
_A = math.radians(90 - 321.6336)
OX = OFF_E * math.cos(_A) + OFF_N * math.sin(_A)
OY = -OFF_E * math.sin(_A) + OFF_N * math.cos(_A)

RING_L = [
    (220.4, -123.0), (232.9, -128.5), (235.4, -124.9), (242.1, -39.1),
    (243.0, -26.8), (304.0, -0.7), (263.2, 52.4), (260.9, 60.7),
    (310.8, 159.8), (298.3, 155.4), (276.9, 149.2), (253.8, 141.7),
    (242.4, 151.9), (231.7, 137.4), (200.1, 130.5), (192.9, 122.9),
    (170.5, 125.9), (156.1, 122.6), (121.0, 97.1), (98.4, 93.7),
    (69.1, 77.2), (32.2, 64.0), (8.5, 65.0), (-4.6, 49.5),
    (-20.4, 43.3), (-31.8, 42.0), (-39.6, 39.7), (-43.5, 45.9),
    (-49.8, 39.0), (-65.4, 41.1), (-71.9, 42.5), (-74.4, 43.2),
    (-101.4, 50.1), (-103.9, 50.7), (-118.0, 40.0), (-139.2, 45.1),
    (-148.4, 52.1), (-155.5, 52.3), (-164.1, 52.7), (-164.7, 57.2),
    (-183.4, 60.8), (-190.0, 65.3), (-191.6, 63.1), (-210.7, 74.5),
    (-229.8, 84.7), (-233.3, 93.5), (-267.6, 117.9), (-273.6, 117.7),
    (-285.3, 122.6), (-289.4, 127.1), (-296.8, 127.8), (-313.6, 139.9),
    (-314.6, 143.9), (-318.7, 147.9), (-335.3, 159.8), (-333.4, 153.9),
    (-329.5, 139.0), (-326.8, 123.5), (-318.4, 124.5), (-312.3, 66.6),
    (-311.4, 51.5), (-324.0, 49.9), (-341.5, 24.3), (-329.1, 16.3),
    (-323.1, 10.6), (-312.4, -2.4), (-284.0, -28.5), (-279.4, -29.2),
    (-282.5, -39.7), (-283.0, -41.6), (-285.6, -43.5), (-290.3, -37.7),
    (-292.0, -38.1), (-294.6, -40.0), (-296.5, -42.6), (-295.9, -58.9),
    (-291.5, -98.2), (-289.5, -100.0), (-283.7, -105.1), (-278.3, -103.5),
    (-255.9, -96.7), (-245.8, -94.5), (-242.0, -92.0), (-224.7, -89.8),
    (-220.8, -92.1), (-208.5, -89.0), (-185.1, -83.2), (-176.0, -81.0),
    (-170.5, -76.6), (-153.2, -77.0), (-148.1, -77.1), (-133.1, -85.1),
    (-123.4, -87.2), (-91.4, -82.4), (-62.3, -92.5), (-54.1, -94.9),
    (-39.0, -102.0), (-24.5, -114.8), (-24.3, -120.1), (-11.8, -120.5),
    (-12.6, -113.7), (-5.8, -112.7), (12.0, -105.4), (18.9, -102.5),
    (21.8, -102.4), (22.8, -104.1), (27.7, -103.6), (28.7, -105.6),
    (49.6, -106.4), (55.7, -103.1), (81.6, -103.5), (93.1, -107.5),
    (94.8, -115.9), (133.8, -116.4), (135.9, -116.4), (141.5, -118.5),
    (146.5, -111.5), (158.1, -112.6), (202.1, -116.7), (207.7, -117.2),
]
RING = [(x - OX, y - OY) for x, y in RING_L]


def box(m, x0, y0, x1, y1, z0, z1, mat):
    m.add([(x0, y0, z0), (x1, y0, z0), (x1, y1, z0), (x0, y1, z0),
           (x0, y0, z1), (x1, y0, z1), (x1, y1, z1), (x0, y1, z1)],
          [(0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7),
           (4, 5, 6, 7)], mat)


def gable_x(m, x0, x1, y0, y1, z_eave, z_ridge, mat):
    ym = (y0 + y1) / 2
    m.add([(x0, y0, z_eave), (x1, y0, z_eave), (x1, ym, z_ridge),
           (x0, ym, z_ridge), (x0, y1, z_eave), (x1, y1, z_eave)],
          [(0, 1, 2, 3), (3, 2, 5, 4), (0, 3, 4), (1, 2, 5)], mat)


def wall_band(m, ring, z0, z1, thickness, mat, dress, dark, lod):
    """A continuous rampart band inside the CCW ring, with a coping."""
    n = len(ring)
    for i in range(n):
        ax, ay = ring[i]
        bx, by = ring[(i + 1) % n]
        dx, dy = bx - ax, by - ay
        length = math.hypot(dx, dy)
        if length < .5:
            continue
        nx, ny = -dy / length, dx / length      # inward for a CCW ring
        ix, iy = ax + nx * thickness, ay + ny * thickness
        jx, jy = bx + nx * thickness, by + ny * thickness
        # outer face, top band, inner face
        m.add([(ax, ay, z0), (bx, by, z0), (bx, by, z1), (ax, ay, z1)],
              [(0, 1, 2, 3)], mat)
        m.add([(ax, ay, z1), (bx, by, z1), (jx, jy, z1), (ix, iy, z1)],
              [(0, 1, 2, 3)], mat)
        m.add([(ix, iy, z0), (jx, jy, z0), (jx, jy, z1), (ix, iy, z1)],
              [(0, 1, 2, 3)], mat)
        # coping (a slightly wider band at the wall head)
        m.add([(ax - 0 * nx, ay - 0 * ny, z1), (bx, by, z1),
               (bx, by, z1 + .8), (ax, ay, z1 + .8)],
              [(0, 1, 2, 3)], dress)
        if lod == 0 and i % 2 == 0:
            # simple crenellation / wall-walk posts
            m.add([(ix, iy, z1), (jx, jy, z1), (jx, jy, z1 + 1.2),
                   (ix, iy, z1 + 1.2)], [(0, 1, 2, 3)], mat)
        # cordon and a shallow pier every fourth edge break the long curtain
        if lod < 2:
            m.add([(ax - nx * .25, ay - ny * .25, 12.0),
                   (bx - nx * .25, by - ny * .25, 12.0),
                   (bx - nx * .25, by - ny * .25, 12.6),
                   (ax - nx * .25, ay - ny * .25, 12.6)],
                  [(0, 1, 2, 3)], dress)
        if lod == 0 and i % 4 == 0:
            m.add([(ax - nx * .6, ay - ny * .6, z0),
                   (ax - nx * .6, ay - ny * .6, 14.0),
                   (ax, ay, 14.0), (ax, ay, z0)], [(0, 1, 2, 3)], mat)
        if lod < 2 and i % 3 == 0:
            # casemate rows and cordons on the tall outer scarp
            for zz in (-4.0, -16.0, -30.0):
                m.add([(ax - nx * .06, ay - ny * .06, zz),
                       (bx - nx * .06, by - ny * .06, zz),
                       (bx - nx * .06, by - ny * .06, zz + 3.4),
                       (ax - nx * .06, ay - ny * .06, zz + 3.4)],
                      [(0, 1, 2, 3)], dark)
                m.add([(ax - nx * .12, ay - ny * .12, zz + 2.6),
                       (bx - nx * .12, by - ny * .12, zz + 2.6),
                       (bx - nx * .12, by - ny * .12, zz + 3.0),
                       (ax - nx * .12, ay - ny * .12, zz + 3.0)],
                      [(0, 1, 2, 3)], dress)


def tower(m, cx, cy, r, z0, top, roof_z, stone, dress, roof_mat, lod,
          *, sides=8):
    ring = [(cx + r * math.cos(math.tau * i / sides + math.pi / sides),
             cy + r * math.sin(math.tau * i / sides + math.pi / sides))
            for i in range(sides)]
    m.prism([(x, y, z0) for x, y in ring], [(x, y, top) for x, y in ring],
            stone)
    m.add([(x, y, top) for x, y in ring] + [(cx, cy, top + .8)],
          [(i, (i + 1) % sides, sides) for i in range(sides)], dress)
    m.add([(x, y, top + .8) for x, y in ring] + [(cx, cy, roof_z)],
          [(i, (i + 1) % sides, sides) for i in range(sides)], roof_mat)


def outward_bastion(m, ring, index, depth, z0, z1, mat):
    """A triangular bastion projecting outside the ring at one vertex."""
    n = len(ring)
    ax, ay = ring[index - 1]
    vx, vy = ring[index]
    bx, by = ring[(index + 1) % n]
    dx1, dy1 = vx - ax, vy - ay
    dx2, dy2 = bx - vx, by - vy
    l1, l2 = math.hypot(dx1, dy1), math.hypot(dx2, dy2)
    if l1 < .5 or l2 < .5:
        return
    n1x, n1y = -dy1 / l1, dx1 / l1
    n2x, n2y = -dy2 / l2, dx2 / l2
    p1 = (vx - n1x * depth, vy - n1y * depth)
    p2 = (vx - n2x * depth, vy - n2y * depth)
    poly = [(ax, ay), p1, (vx - (n1x + n2x) * .35 * depth,
                          vy - (n1y + n2y) * .35 * depth), p2, (bx, by)]
    m.prism([(x, y, z0) for x, y in poly], [(x, y, z1) for x, y in poly],
            mat)


def build(mesh, lod):
    stone = material("Vauban limestone", (.14, .13, .11), .93,
                     double_sided=True)
    dress = material("Cut stone dressings", (.22, .20, .17), .90,
                     double_sided=True)
    roof = material("Dark slate", (.19, .20, .22), .86, double_sided=True)
    dark = material("Recesses", (.055, .055, .05), .97, double_sided=True)
    turf = material("Parade ground turf", (.20, .26, .13), .97,
                    double_sided=True)
    m = mesh

    prism_ring(m, RING, BASE, BASE + .1, turf)

    # Rampart band: 5 m thick, top at 18 m, carried 100 m down.
    wall_band(m, RING, BASE, WALL_TOP, 5.0, stone, dress, dark, lod)

    # Vauban bastions projecting from the curtain on the long fronts.
    for index in (8, 33, 56, 88, 108):
        outward_bastion(m, RING, index, 14.0, BASE, WALL_TOP, stone)

    # Three bastion towers on the salients (silhouette markers).
    for cx, cy, r, roof_h in ((-305.0, 130.0, 9.0, 24.0),
                              (-300.0, -60.0, 8.0, 22.0),
                              (250.0, 50.0, 10.0, 26.0)):
        tower(m, cx, cy, r, BASE, WALL_TOP + 4.0, roof_h, stone, dress, roof, lod,
              sides=8)

    # Front Royal gatehouse on the east front.
    gx, gy = 278.0, -6.0
    box(m, gx - 14, gy - 9, gx + 14, gy + 9, BASE, 24.0, stone)
    box(m, gx - 14.5, gy - 9.5, gx + 14.5, gy + 9.5, 22.6, 24.0, dress)
    for sy in (-1, 1):
        tower(m, gx + 10, gy + sy * 7, 3.4, BASE, 26.0, 31.0, stone, dress, roof, lod,
              sides=6)
    if lod < 2:
        # pointed gate void on the outer face
        m.add([(gx - 5, gy + 9.1, 0.2), (gx + 5, gy + 9.1, 0.2),
               (gx + 5, gy + 9.1, 8.0), (gx, gy + 9.1, 12.0),
               (gx - 5, gy + 9.1, 8.0)], [(0, 1, 2, 3, 4)], dark)

    # Chapel Saint-Étienne and its bell tower on the high western half.
    cx, cy = -215.0, 5.0
    box(m, cx - 16, cy - 8, cx + 16, cy + 8, -25.0, 13.0, stone)
    gable_x(m, cx - 16.4, cx + 16.4, cy - 8.4, cy + 8.4, 13.0, 18.0, roof)
    tower(m, cx + 12, cy, 4.2, -25.0, 26.0, 31.0, stone, dress, roof, lod,
          sides=8)
    if lod < 2:
        for x in (cx - 10, cx - 2, cx + 6):
            for sy in (-1, 1):
                m.add([(x - .9, cy + sy * 8.05, 4.0),
                       (x + .9, cy + sy * 8.05, 4.0),
                       (x + .9, cy + sy * 8.05, 8.0),
                       (x, cy + sy * 8.05, 9.4),
                       (x - .9, cy + sy * 8.05, 8.0)],
                      [(0, 1, 2, 3, 4)], dark)

    # Two barracks ranges and the officers' pavilion.
    for x0, x1, y0, y1, top in ((-190.0, -130.0, -52.0, -38.0, 13.0),
                                (-190.0, -130.0, 40.0, 54.0, 13.0),
                                (-120.0, -96.0, -8.0, 8.0, 15.0)):
        box(m, x0, y0, x1, y1, -25.0, top, stone)
        gable_x(m, x0 - .3, x1 + .3, y0 - .3, y1 + .3, top, top + 4.2, roof)
        if lod < 2:
            for x in range(round(x0 + 4), round(x1 - 2), 6):
                for sy in (-1, 1):
                    yy = y0 if sy < 0 else y1
                    m.add([(x - 1.0, yy + sy * .05, 2.5),
                           (x + 1.0, yy + sy * .05, 2.5),
                           (x + 1.0, yy + sy * .05, 7.5),
                           (x, yy + sy * .05, 8.6),
                           (x - 1.0, yy + sy * .05, 7.5)],
                          [(0, 1, 2, 3, 4)], dark)

    # Parade ground and the well head.
    if lod < 2:
        box(m, -275, -30, -140, 32, -10.0, .15, turf)
        tower(m, -150.0, 0.0, 2.6, 0.0, 2.2, 2.6, stone, dress, roof, lod,
          sides=8)


if __name__ == "__main__":
    export("besancon-citadelle", SIZE, build, grade=(-205.4, -107.7))
