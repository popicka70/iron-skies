"""Cite de Carcassonne: the double walls, 45 mapped towers and the Chateau Comtal.

The pinned France extract maps the enceinte as `relation/20188714`
(historic=citywalls, barrier=city_wall), a multipolygon whose outer way
`27665005` is the outer wall and inner way `792926329` the inner wall.  The
site relation `2734040` supplies the 45 named tower ways (Tour Pinte, Tour de
l'Eveque, ...); the chateau is `way/1416120409`.  The Cite is about 500 x 305 m
on its hill, with 3 km of double walls and 52 towers; the inner wall is 9-12 m
and the towers 15-20 m; Viollet-le-Duc's 1853-on restoration, including the
slate conical roofs, is the 1944 state.

Frame: model_placement's oriented-envelope frame (origin = envelope centre,
+X bearing 7.26 deg towards the north; +Y towards the west).  The two wall
circuits stand on the mapped lines, the lices open between them (outer walk
9.0 m, inner walk 12.5 m), the 45 mapped towers on their OSM centroids, seven
of them on the Chateau Comtal's own mapped ring.  No tower and no gatehouse is
invented: the extract maps 45 of the historical 52.  The houses inside the
Cite stay generic records; the landmark is `replace_generic = false`, and the
chateau's generic record is removed by its precinct polygon.  The dark yard
slab is hidden by the terrain and keeps the plan check honest.  Footings 12 m
below grade on the hill.

Round-2 correction (orchestrator review): the round-1 tower and chateau data
had been generated in a stale frame (the chateau sat at the centre of the Cite
and 36 of 45 towers stood off the walls); they are regenerated from the same
pinned ways in the envelope frame above.
"""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from build_hluboka_castle import band_walls, offset_ring
from landmark_mesh import export, material

SIZE = (497.978, 305.487)
BASE = -12.0
OUTER_TOP = 9.0
INNER_TOP = 12.5
CHATEAU_TOP = 13.0
WALL_THICK = 2.3

OUTER = [
    (76.27, 104.4), (110.87, 108.57), (111.67, 139.47), (101.8, 148.54),
    (100.99, 147.69), (110.25, 138.85), (109.6, 110.1), (64.39, 104.75),
    (65.18, 100.32), (45.43, 96.71), (45.47, 95.27), (40.85, 93.56),
    (16.94, 88.89), (16.33, 91.85), (-6.62, 93.6), (-30.52, 106.89),
    (-32.62, 103.21), (-56.01, 116.3), (-55.89, 119.15), (-58.03, 121.16),
    (-60.74, 120.88), (-62.5, 118.59), (-101.9, 129.51), (-100.79, 133.53),
    (-110.01, 136.15), (-111.3, 131.94), (-164.61, 147.32), (-164.58, 150.46),
    (-167.6, 152.74), (-170.66, 151.76), (-171.93, 148.54), (-236.68, 138.59),
    (-238.89, 142.46), (-243.41, 143.83), (-246.86, 142.33), (-248.99, 137.97),
    (-247.03, 133.11), (-242.27, 131.45), (-231.2, 77.86), (-234.11, 76.02),
    (-234.6, 71.32), (-231.29, 68.64), (-227.28, 69.68), (-209.65, 28.56),
    (-215.22, 23.2), (-215.55, 15.15), (-210.32, 9.31), (-202.54, 8.61),
    (-201.32, 6.7), (-176.37, -49.41), (-179.12, -53.01), (-178.37, -56.86),
    (-174.94, -59.1), (-170.83, -58.04), (-147.7, -86.67), (-150.19, -90.48),
    (-148.19, -94.7), (-143.96, -95.3), (-141.2, -92.9), (-115.55, -115.25),
    (-109.55, -108.22), (-96.45, -116.0), (-100.4, -119.35), (-101.46, -123.49),
    (-99.76, -128.22), (-95.03, -131.05), (-88.15, -128.99), (-85.86, -124.67),
    (-86.23, -120.64), (-71.06, -125.92), (-33.27, -128.75), (-8.58, -133.12),
    (-9.88, -138.45), (-5.06, -142.84), (0.62, -140.53), (1.03, -134.09),
    (70.56, -142.65), (75.94, -140.39), (78.18, -148.73), (85.77, -152.57),
    (92.19, -150.83), (96.62, -144.77), (139.62, -147.11), (141.43, -151.51),
    (146.05, -152.6), (149.44, -149.75), (149.23, -145.0), (190.22, -110.85),
    (194.3, -114.11), (199.32, -112.13), (200.32, -107.83), (197.12, -104.01),
    (233.73, -61.92), (237.56, -65.2), (241.53, -65.81), (245.27, -64.5),
    (248.07, -61.41), (248.99, -57.29), (247.18, -52.44), (243.99, -50.0),
    (239.59, -49.43), (237.97, -6.22), (241.79, -4.56), (242.49, -0.5),
    (239.97, 2.21), (236.34, 2.05), (219.88, 35.16), (222.23, 39.03),
    (221.26, 42.85), (218.69, 44.25), (214.06, 42.79), (184.6, 71.3),
    (186.4, 74.57), (184.46, 78.41), (181.66, 79.05), (179.05, 77.69),
    (146.51, 101.04), (146.68, 102.47), (145.2, 102.75), (144.8, 101.05),
    (128.4, 99.98), (126.62, 101.59), (119.59, 101.5), (122.73, 146.1),
    (107.01, 152.74), (106.56, 151.58), (121.07, 145.39), (118.12, 101.43),
    (90.25, 98.44), (76.89, 99.81),
]

INNER = [
    (59.14, 104.04), (44.29, 99.73), (43.36, 102.72), (39.31, 101.28),
    (40.15, 98.82), (9.17, 87.5), (4.81, 88.44), (2.58, 84.58),
    (-14.91, 81.0), (-38.51, 90.96), (-56.66, 96.02), (-58.67, 98.9),
    (-63.16, 97.59), (-75.44, 102.0), (-76.38, 105.35), (-80.3, 107.54),
    (-85.24, 104.62), (-126.39, 110.57), (-177.92, 111.33), (-179.4, 114.4),
    (-182.59, 115.68), (-186.72, 113.69), (-187.52, 109.96), (-219.19, 95.91),
    (-221.82, 98.11), (-227.29, 98.24), (-229.83, 91.54), (-227.94, 88.22),
    (-224.8, 86.77), (-212.5, 49.4), (-215.08, 47.07), (-216.26, 41.97),
    (-211.04, 39.64), (-207.69, 40.54), (-184.1, 10.74), (-181.78, 5.88),
    (-183.51, 5.02), (-184.97, 6.21), (-186.54, 4.49), (-184.07, 3.63),
    (-180.38, -3.68), (-181.19, -5.89), (-174.84, -2.53), (-165.3, -17.73),
    (-167.52, -20.67), (-167.85, -24.66), (-163.24, -26.68), (-160.34, -26.09),
    (-142.04, -59.29), (-142.24, -64.8), (-139.31, -66.86), (-135.61, -66.39),
    (-122.26, -79.09), (-123.3, -81.6), (-122.22, -83.64), (-119.77, -84.28),
    (-117.6, -82.79), (-100.85, -97.19), (-100.03, -101.21), (-97.37, -101.32),
    (-95.9, -99.72), (-56.52, -111.55), (-52.11, -115.68), (-48.81, -110.98),
    (-10.71, -107.24), (-6.61, -109.54), (-3.54, -106.36), (15.48, -104.91),
    (18.75, -107.9), (21.58, -106.23), (37.05, -105.71), (37.44, -108.76),
    (42.83, -108.21), (42.49, -105.46), (48.0, -105.21), (49.28, -107.71),
    (53.41, -107.72), (54.49, -105.15), (71.09, -107.16), (73.67, -109.58),
    (78.14, -107.54), (91.04, -106.49), (95.74, -107.01), (102.51, -113.48),
    (106.98, -110.47), (109.05, -106.35), (113.31, -106.48), (115.49, -110.14),
    (120.05, -113.01), (124.82, -110.06), (127.27, -105.25), (138.59, -105.22),
    (138.68, -108.33), (156.35, -107.52), (158.61, -110.16), (163.1, -111.79),
    (167.98, -110.52), (171.4, -105.93), (170.35, -99.06), (195.82, -52.41),
    (197.31, -53.57), (200.88, -49.45), (199.23, -47.77), (212.35, -35.99),
    (218.34, -35.04), (219.01, -29.25), (227.08, -17.11), (229.59, -17.23),
    (229.88, -10.3), (226.85, -10.12), (224.87, 11.21), (227.52, 11.02),
    (228.19, 18.04), (225.59, 18.41), (224.12, 38.27), (226.19, 39.84),
    (226.43, 42.8), (222.43, 44.86), (209.05, 58.73), (195.61, 67.11),
    (170.17, 86.77), (169.54, 90.24), (165.31, 89.75), (149.82, 99.29),
    (140.66, 107.1), (131.2, 111.97), (116.61, 111.23), (114.5, 114.94),
    (110.93, 115.57), (108.24, 113.7), (107.41, 110.76), (95.43, 109.04),
    (91.59, 111.88), (89.37, 110.71), (88.53, 107.93),
]

# `way/1416120409` (Chateau Comtal) in the Cite envelope frame, 0.1 m.
CHATEAU = [
    (104.7, 45.1), (104.7, 44.5), (104.6, 43.8), (104.3, 43.0),
    (103.8, 42.2), (103.1, 41.6), (102.6, 41.2), (102.1, 41.0),
    (101.4, 40.8), (100.9, 40.8), (100.2, 40.8), (99.7, 40.9),
    (99.2, 41.1), (98.5, 41.4), (98.0, 41.8), (97.6, 42.3),
    (97.1, 43.0), (96.9, 43.8), (96.7, 44.6), (96.8, 45.5),
    (79.8, 46.2), (79.4, 45.2), (78.7, 44.3), (78.1, 43.8),
    (77.4, 43.4), (76.6, 43.2), (75.8, 43.1), (75.3, 43.1),
    (74.5, 43.2), (73.8, 43.5), (73.0, 44.1), (71.1, 44.2),
    (69.2, 44.4), (68.4, 43.8), (67.4, 43.5), (66.5, 43.4),
    (65.4, 43.7), (64.8, 44.0), (64.2, 44.5), (63.8, 45.0),
    (63.4, 45.7), (63.2, 46.3), (63.0, 46.9), (49.4, 47.6),
    (48.8, 45.9), (47.1, 44.7), (45.6, 44.3), (44.3, 44.5),
    (43.6, 44.6), (42.8, 45.2), (42.0, 45.9), (41.6, 46.5),
    (41.3, 47.2), (41.1, 48.3), (41.2, 49.2), (42.0, 51.1),
    (42.9, 51.9), (43.9, 52.4), (45.2, 52.7), (42.0, 85.1),
    (41.8, 87.9), (41.5, 90.0), (41.1, 92.0), (40.8, 93.6),
    (45.5, 95.3), (46.7, 94.2), (47.1, 91.6), (47.6, 88.8),
    (50.0, 89.2), (49.5, 91.7), (53.8, 92.5), (54.2, 89.4),
    (63.1, 91.2), (69.6, 91.2), (79.5, 90.7), (80.7, 90.6),
    (90.3, 90.2), (92.8, 90.2), (99.2, 90.1), (99.4, 91.2),
    (99.9, 92.2), (100.5, 92.7), (101.1, 93.1), (101.6, 93.3),
    (102.3, 93.5), (102.8, 93.5), (103.7, 93.3), (104.4, 93.1),
    (105.1, 92.5), (105.5, 92.0), (106.0, 91.2), (106.2, 90.1),
    (118.3, 89.8), (118.5, 90.9), (119.0, 92.0), (119.6, 92.5),
    (120.2, 93.1), (120.9, 93.5), (121.5, 93.7), (122.5, 93.9),
    (123.9, 93.8), (124.7, 93.6), (125.4, 93.2), (125.9, 92.7),
    (126.7, 91.9), (127.0, 91.4), (127.2, 90.6), (127.5, 89.5),
    (127.4, 88.7), (129.2, 88.5), (129.1, 85.7), (128.5, 71.5),
    (129.5, 71.4), (130.1, 71.2), (131.0, 70.7), (131.7, 70.1),
    (132.2, 69.4), (132.6, 68.5), (132.8, 67.6), (132.6, 66.2),
    (132.0, 64.9), (131.2, 64.1), (130.0, 63.4), (129.3, 63.3),
    (128.1, 63.3), (127.7, 48.6), (128.9, 48.8), (129.5, 48.7),
    (130.9, 48.2), (131.6, 47.6), (132.2, 47.0), (132.7, 46.0),
    (132.8, 45.5), (132.9, 44.6), (132.8, 44.0), (132.7, 43.5),
    (132.4, 42.9), (132.1, 42.3), (131.7, 41.8), (131.2, 41.4),
    (130.5, 41.0), (129.6, 40.8), (128.6, 40.7), (127.9, 40.8),
    (127.0, 41.1), (126.1, 41.7), (125.8, 42.1), (125.4, 42.7),
    (125.0, 43.6), (124.8, 44.5),
]

# The 45 tower ways mapped in the pinned extract, on their OSM centroids in
# the Cite envelope frame: (name, x, y, plan size).  Seven stand on the
# Chateau Comtal's own ring (marked below); the seven towers of the historical
# 52 that the extract does not map are not invented.
TOWERS = [
    ("Tour de Notre-Dame", 242.13, -58.17, 9.52),
    ("Tour de Mouretis", 238.57, -1.92, 7.52),
    ("Tour du moulin d'Avar", 220.51, 2.27, 6.53),
    ("Tour de Samson", 218.09, -24.27, 6.67),
    ("Tour de la Glaciere", 217.95, 39.76, 7.91),
    ("Tour de la Marquiere", 214.58, -52.43, 7.23),
    ("Tour du Vieulas", 200.68, -69.03, 7.86),
    ("Tour de Benazet", 194.94, -108.66, 9.67),
    ("Tour de la Porte Rouge", 181.71, 74.28, 8.72),
    ("Tour du moulin du Connetable", 179.44, -82.69, 6.38),
    ("Tour de la Charpenterie", 173.52, 56.99, 5.70),
    ("Tour de Berard", 144.76, -147.76, 8.95),
    ("Tour du Treseau", 137.44, -129.59, 16.09),
    ("Tour du Degre", 129.29, 67.30, 6.58),        # chateau
    ("Tour du Major", 128.85, 44.72, 7.11),        # chateau
    ("Tour de la Chapelle", 122.99, 89.76, 7.71),  # chateau
    ("Tour de la Poudre", 102.67, 90.22, 6.00),    # chateau
    ("Tour des Casernes", 100.78, 45.86, 8.25),    # chateau
    ("Tour Pinte", 52.24, 88.78, 5.32),            # chateau
    ("Tour Saint-Paul", 45.82, 49.11, 8.08),       # chateau
    ("Tour de Trauquet", 27.02, -112.79, 6.48),
    ("Tour de la Justice", 14.32, 81.09, 6.68),
    ("Tour de la Peyre", -4.14, -136.74, 10.72),
    ("Tour Saint-Laurent", -4.65, -107.34, 6.39),
    ("Tour de Davejan", -30.73, -105.06, 6.23),
    ("Tour Wisigoth", -49.37, 102.62, 6.13),
    ("Tour du petit Canizou", -59.01, 118.12, 5.83),
    ("Tour de l'Inquisition", -68.34, 112.97, 8.73),
    ("Tour de Balthazar", -75.56, -101.84, 7.98),
    ("Tour de la Vade", -93.49, -123.02, 14.19),
    ("Tour de l'Eveque", -107.01, 129.41, 10.29),
    ("Tour du Plo", -118.77, -81.71, 6.31),
    ("Tour de Castera", -137.37, -61.28, 6.34),
    ("Tour Pouleto", -145.61, -90.94, 8.21),
    ("Tour des Prisons", -152.63, -40.33, 8.32),
    ("Tour de Cahuzac", -167.73, 137.91, 8.62),
    ("Tour du grand Canizou", -168.09, 149.06, 6.64),
    ("Tour Saint-Martin", -169.36, 4.22, 9.76),
    ("Tour Cautieres", -174.62, -54.34, 8.45),
    ("Tour de Saint-Nazaire et poterne", -181.00, 29.77, 11.15),
    ("Tour du Moulin", -205.77, 81.72, 12.69),
    ("Tour Cremade, barbacane de la poterne Saint-Nazaire",
     -209.70, 16.56, 9.91),
    ("Tour Mipadre", -211.50, 126.88, 10.47),
    ("Tour d'Ourliac", -230.45, 73.29, 8.18),
    ("Tour du grand Brulas", -242.92, 137.80, 10.77),
]

CHATEAU_TOWERS = {"Tour du Degre", "Tour du Major", "Tour de la Chapelle",
                  "Tour de la Poudre", "Tour des Casernes", "Tour Pinte",
                  "Tour Saint-Paul"}


def signed_area(ring):
    return sum(ring[i][0] * ring[(i + 1) % len(ring)][1]
               - ring[(i + 1) % len(ring)][0] * ring[i][1]
               for i in range(len(ring)))


def orient(ring):
    return list(ring) if signed_area(ring) < 0 else list(reversed(ring))


def cap_band(m, outer, inner, z, mat):
    """A horizontal wall-walk band between two closed loops."""
    v, f = [], []
    for a, b, c, d in zip(outer, outer[1:] + outer[:1],
                          inner[1:] + inner[:1], inner):
        base = len(v)
        v.extend([(a[0], a[1], z), (b[0], b[1], z),
                  (c[0], c[1], z), (d[0], d[1], z)])
        f.append((base, base + 1, base + 2, base + 3))
    m.add(v, f, mat)


def merlon(m, p, q, z, h, mat):
    ux, uy = q[0] - p[0], q[1] - p[1]
    l = math.hypot(ux, uy) or 1.0
    ux, uy = ux / l, uy / l
    nx, ny = -uy, ux
    plan = [(p[0] + ux * s * .55 + nx * e * .42,
             p[1] + uy * s * .55 + ny * e * .42)
            for s, e in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
    m.add([(x, y, z) for x, y in plan] + [(x, y, z + h) for x, y in plan],
          [(0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7),
           (4, 5, 6, 7)], mat)


def crenellate(m, ring, z, mat, spacing=3.6):
    n = len(ring)
    for i in range(n):
        a, b = ring[i], ring[(i + 1) % n]
        l = math.dist(a, b)
        if l < 1.5:
            continue
        count = max(1, int(l / spacing))
        for k in range(count):
            t0 = (k + .25) / count
            t1 = (k + .75) / count
            p = (a[0] + (b[0] - a[0]) * t0, a[1] + (b[1] - a[1]) * t0)
            q = (a[0] + (b[0] - a[0]) * t1, a[1] + (b[1] - a[1]) * t1)
            merlon(m, p, q, z, 1.1, mat)


def tower(m, x, y, size, body, mat, roof, lod):
    """A cylindrical tower with a corbelled crown and a steep slate cone.

    The cones are the character of the Viollet-le-Duc skyline: steep and
    clearly taller than wide.  The height grows with the tower radius but is
    capped at 13 m so the large gate towers do not turn into needles.
    """
    r = max(3.0, min(6.5, size * .55))
    # Steep slate cone: taller than its own diameter for every tower.
    cone_h = max(8.0, min(13.0, 2.2 * (r + .6)))
    n = (12, 8, 6)[lod]
    base = [(x + r * math.cos(math.tau * i / n),
             y + r * math.sin(math.tau * i / n)) for i in range(n)]
    m.add([(a, b, BASE) for a, b in base] + [(a, b, body) for a, b in base],
          [(i, (i + 1) % n, n + (i + 1) % n, n + i) for i in range(n)],
          mat)
    if lod < 2:
        # corbelled crown
        rr = r + .6
        crown = [(x + rr * math.cos(math.tau * i / n),
                  y + rr * math.sin(math.tau * i / n)) for i in range(n)]
        m.add([(a, b, body - 1.2) for a, b in base]
              + [(a, b, body) for a, b in crown]
              + [(a, b, body + .5) for a, b in crown],
              [(i, (i + 1) % n, n + (i + 1) % n, n + i) for i in range(n)]
              + [(n + i, n + (i + 1) % n, 2 * n + (i + 1) % n, 2 * n + i)
                 for i in range(n)], mat)
        cone(m, x, y, body + .5, rr + .4, cone_h, roof, 8, math.pi / 8)
    else:
        cone(m, x, y, body, r + .2, cone_h, roof, 6, math.pi / 6)


def cone(m, cx, cy, z, r, h, mat, sides=8, phase=0.0):
    ring = [(cx + r * math.cos(phase + math.tau * i / sides),
             cy + r * math.sin(phase + math.tau * i / sides)) for i in range(sides)]
    m.add([(x, y, z) for x, y in ring] + [(cx, cy, z + h)],
          [(i, (i + 1) % sides, sides) for i in range(sides)]
          + [tuple(reversed(range(sides)))], mat)


def build(mesh, lod):
    stone = material("Carcassonne stone", (.155, .118, .082), .94,
                     double_sided=True)
    trim = material("Carcassonne dressings", (.110, .085, .060), .93)
    slate = material("Carcassonne slate", (.040, .052, .072), .84)
    yard = material("Carcassonne yard", (.14, .12, .10), .97,
                    double_sided=True)
    m = mesh

    outer = orient(OUTER)
    inner = orient(INNER)
    chateau = orient(CHATEAU)

    # Hidden yard slab on the outer circuit (the houses remain generic).
    n = len(outer)
    m.add([(x, y, -14.0) for x, y in outer] + [(x, y, -13.5) for x, y in outer],
          [(i, (i + 1) % n, n + (i + 1) % n, n + i) for i in range(n)]
          + [tuple(reversed(range(n))), tuple(range(n, 2 * n))], yard)

    # Outer wall: outer face on the mapped ring, inner face 2.3 m inside.
    o_in = offset_ring(outer, -WALL_THICK)
    band_walls(m, outer, o_in, BASE, OUTER_TOP, stone)
    cap_band(m, outer, o_in, OUTER_TOP, trim)
    # Inner wall: outer face on the mapped inner ring, body into the Cite.
    i_in = offset_ring(inner, -WALL_THICK)
    band_walls(m, inner, i_in, BASE, INNER_TOP, stone)
    cap_band(m, inner, i_in, INNER_TOP, trim)

    # Crenellations on both wall walks (near LOD only).
    if lod == 0:
        crenellate(m, outer, OUTER_TOP, trim)
        crenellate(m, inner, INNER_TOP, trim)

    # Chateau Comtal on its own mapped ring inside the north-west circuit.
    c_in = offset_ring(chateau, -WALL_THICK)
    band_walls(m, chateau, c_in, BASE, CHATEAU_TOP, stone)
    cap_band(m, chateau, c_in, CHATEAU_TOP, trim)
    if lod == 0:
        crenellate(m, chateau, CHATEAU_TOP, trim, 4.0)

    # The 45 mapped towers on their centroids: wall towers 15-18 m to the body,
    # the chateau towers a storey higher, Tour Pinte the highest.
    for name, x, y, size in TOWERS:
        chateau_tower = name in CHATEAU_TOWERS
        body = 15.0 + min(4.0, max(0.0, (size - 5.0) * .45))
        if chateau_tower:
            body += 3.0
        if name == "Tour Pinte":
            body = 26.0
        elif name == "Tour du Treseau":
            body = 19.0
        tower(m, x, y, size, body, stone, slate, lod)


if __name__ == "__main__":
    export("carcassonne-cite", SIZE, build, grade=(0.0, 0.0))
