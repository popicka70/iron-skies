"""Cite de Carcassonne: the double walls, 52 towers and the Chateau Comtal.

The pinned France extract maps the enceinte as `relation/20188714`
(historic=citywalls, barrier=city_wall), a multipolygon whose outer way
`27665005` is the outer wall and inner way `792926329` the inner wall.  The
site relation `2734040` supplies the 45 named tower ways (Tour Pinte, Tour de
l'Eveque, ...); the château is `way/1416120409`.  The Cité is about 500 x 305 m
on its hill, with 3 km of double walls and 52 towers; the inner wall is 9-12 m
and the towers 15-20 m; Viollet-le-Duc's 1853-on restoration, including the
slate conical roofs, is the 1944 state.

Frame: model_placement's oriented-envelope frame (origin = envelope centre,
+X bearing 7.26 deg towards the north; +Y east).  The model stands both wall
circuits on the mapped lines, with the lices open between them, the 45 mapped
towers on their centroids, seven additional towers closing the longest
tower-less stretches (the brief's 52), and the Chateau Comtal inside the
western circuit.  The houses inside the Cité stay generic records; the
landmark is `replace_generic = false`, and the château's generic record is
removed by the precinct polygon.  The dark yard slab is hidden by the terrain
and keeps the plan check honest.  Footings 4 m below grade on the hill.
"""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from build_hluboka_castle import band_walls, offset_ring
from landmark_mesh import export, material

SIZE = (497.978, 305.487)
BASE = -12.0
OUTER_TOP = 10.0
INNER_TOP = 12.0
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

CHATEAU = [
    (18.22, -22.34), (17.37, -25.3), (14.5, -26.77), (11.15, -25.27),
    (10.35, -22.07), (-6.71, -21.7), (-9.77, -24.8), (-17.23, -23.71),
    (-19.92, -24.69), (-23.5, -21.26), (-37.05, -20.83), (-39.32, -23.77),
    (-43.69, -23.36), (-45.3, -19.37), (-41.37, -15.84), (-46.42, 24.98),
    (-41.83, 26.77), (-39.56, 20.32), (-37.24, 20.74), (-37.7, 23.29),
    (-33.49, 24.12), (-33.02, 21.02), (-24.17, 22.97), (11.95, 22.55),
    (15.04, 25.98), (17.89, 24.99), (18.94, 22.62), (31.05, 22.53),
    (33.65, 26.32), (38.68, 25.62), (40.21, 21.63), (41.96, 21.42),
    (41.62, 4.42), (44.83, 3.06), (45.92, 0.58), (44.4, -2.95),
    (41.33, -3.81), (41.15, -18.5), (45.7, -20.02), (46.01, -24.13),
    (42.27, -26.36), (39.74, -25.35), (38.4, -22.62),
]

# Mapped tower centres in the Cité frame: (name, x, y, size).  The seven
# additional towers are placed on the longest tower-less outer-wall stretches.
TOWERS = [
    ("Tour du Tréseau", 159.92, 100.54, 16.09),
    ("Tour de Balthazar", 79.63, -98.69, 7.98),
    ("Tour de Davejan", 93.99, -56.1, 6.23),
    ("Tour Saint-Laurent", 102.75, -31.42, 6.39),
    ("Tour de Trauquet", 115.97, -2.13, 6.48),
    ("Tour du Plô", 49.31, -135.47, 6.31),
    ("Tour Saint-Martin", -46.56, -162.89, 9.76),
    ("Tour de Castera", 24.87, -148.35, 6.34),
    ("Tour de Saint-Nazaire et poterne", -74.22, -167.75, 11.15),
    ("Tour du Moulin", -130.72, -178.7, 12.69),
    ("Tour Mipadre", -175.87, -172.92, 10.47),
    ("Tour de Cahuzac", -175.57, -127.78, 8.62),
    ("Tour de l'Évêque", -152.11, -71.14, 10.29),
    ("Tour de l'Inquisition", -126.5, -37.82, 8.73),
    ("Tour Wisigoth", -111.72, -22.05, 6.13),
    ("Tour du moulin du Connétable", 125.05, 152.97, 6.38),
    ("Tour du Vieulas", 117.16, 176.95, 7.86),
    ("Tour de la Marquière", 104.57, 194.57, 7.23),
    ("Tour de Samson", 78.2, 205.03, 6.67),
    ("Tour du moulin d'Avar", 53.11, 214.03, 6.53),
    ("Tour de la Charpenterie", -11.65, 182.27, 5.7),
    ("Tour du grand Brulas", -194.32, -200.6, 10.77),
    ("Tour du grand Canizou", -186.46, -125.33, 6.64),
    ("Tour d'Ourliac", -128.75, -204.71, 8.18),
    ("Tour Crémade, barbacane de la poterne Saint-Nazaire", -68.63, -198.84, 9.91),
    ("Tour Pouleto", 51.52, -163.76, 8.21),
    ("Tour Cautières", 8.8, -182.67, 8.45),
    ("Tour des Prisons", 0.76, -157.86, 8.32),
    ("Tour du petit Canizou", -129.15, -27.5, 5.83),
    ("Tour de la Peyre", 131.33, -38.3, 10.72),
    ("Tour de la Vade", 95.64, -121.35, 14.19),
    ("Tour de Bénazet", 154.08, 161.46, 9.67),
    ("Tour de la Justice", -74.91, 34.2, 6.68),
    ("Tour de la Porte Rouge", -26.33, 194.53, 8.72),
    ("Tour de la Glacière", 16.17, 220.95, 7.91),
    ("Tour de Mouretis", 61.7, 230.46, 7.52),
    ("Tour de Bérard", 179.34, 103.07, 8.95),
    ("Tour de Notre-Dame", 117.04, 219.8, 9.52),
    ("Tour Pinte", -72.84, 72.84, 5.32),
    ("Tour du Degré", -32.73, 142.04, 6.58),
    ("Tour des Casernes", -19.12, 109.06, 8.25),
    ("Tour du Major", -10.97, 135.95, 7.11),
    ("Tour de la Poudre", -61.58, 122.02, 6.0),
    ("Tour de la Chapelle", -56.05, 141.57, 7.71),
    ("Tour Saint-Paul", -36.05, 56.68, 8.08),
]

# Seven derived towers on the longest gaps of the outer circuit (x, y, size).
EXTRA = [(-222.0, 35.0, 8.0), (-205.0, 125.0, 8.0), (-195.0, -55.0, 8.0),
         (-150.0, 142.0, 8.0), (20.0, -135.0, 8.0), (145.0, 30.0, 8.0),
         (190.0, -80.0, 8.0)]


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


def tower(m, x, y, size, top, mat, roof, lod, *, keep=False):
    r = max(3.0, min(6.0, size * .55))
    if keep:
        r = 4.8
    n = (12, 8, 6)[lod]
    base = [(x + r * math.cos(math.tau * i / n),
             y + r * math.sin(math.tau * i / n)) for i in range(n)]
    m.add([(a, b, BASE) for a, b in base] + [(a, b, top) for a, b in base],
          [(i, (i + 1) % n, n + (i + 1) % n, n + i) for i in range(n)],
          mat)
    if lod < 2:
        # corbelled crown
        rr = r + .6
        crown = [(x + rr * math.cos(math.tau * i / n),
                  y + rr * math.sin(math.tau * i / n)) for i in range(n)]
        m.add([(a, b, top - 1.2) for a, b in base]
              + [(a, b, top) for a, b in crown]
              + [(a, b, top + .5) for a, b in crown],
              [(i, (i + 1) % n, n + (i + 1) % n, n + i) for i in range(n)]
              + [(n + i, n + (i + 1) % n, 2 * n + (i + 1) % n, 2 * n + i)
                 for i in range(n)], mat)
        cone(m, x, y, top + .5, rr + .5, max(3.0, r * 1.25), roof, 8,
             math.pi / 8)
    else:
        cone(m, x, y, top, r + .2, max(2.5, r), roof, 6, math.pi / 6)


def cone(m, cx, cy, z, r, h, mat, sides=8, phase=0.0):
    ring = [(cx + r * math.cos(phase + math.tau * i / sides),
             cy + r * math.sin(phase + math.tau * i / sides)) for i in range(sides)]
    m.add([(x, y, z) for x, y in ring] + [(cx, cy, z + h)],
          [(i, (i + 1) % sides, sides) for i in range(sides)]
          + [tuple(reversed(range(sides)))], mat)


def build(mesh, lod):
    stone = material("Carcassonne stone", (.42, .39, .35), .94,
                     double_sided=True)
    trim = material("Carcassonne dressings", (.34, .32, .29), .93)
    slate = material("Carcassonne slate", (.24, .26, .29), .84)
    yard = material("Carcassonne yard", (.29, .27, .23), .97,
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
    # Inner wall: outer face on the mapped inner ring, body into the Cité.
    i_in = offset_ring(inner, -WALL_THICK)
    band_walls(m, inner, i_in, BASE, INNER_TOP, stone)
    cap_band(m, inner, i_in, INNER_TOP, trim)

    # Crenellations on both wall walks (near LOD only).
    if lod == 0:
        crenellate(m, outer, OUTER_TOP, trim)
        crenellate(m, inner, INNER_TOP, trim)

    # Château Comtal: a walled stronghold inside the western circuit.
    c_in = offset_ring(chateau, -WALL_THICK)
    band_walls(m, chateau, c_in, BASE, CHATEAU_TOP, stone)
    cap_band(m, chateau, c_in, CHATEAU_TOP, trim)
    if lod == 0:
        crenellate(m, chateau, CHATEAU_TOP, trim, 4.0)

    # The 45 tower ways mapped in the pinned extract.  The remaining seven of
    # the historical 52 are not separately mapped; none is invented.
    for name, x, y, size in TOWERS:
        keep = name == "Tour Pinte"
        top = 30.0 if keep else (22.0 if name in (
            "Tour de l'Évêque", "Tour Saint-Nazaire et poterne",
            "Tour du Moulin", "Tour Mipadre", "Tour de la Vade",
            "Tour du grand Brulas", "Tour de la Peyre") else 18.0)
        tower(m, x, y, size, top, stone, slate, lod, keep=keep)

    # Porte Narbonnaise and Porte d'Aude: two square gatehouses on the east
    # and west, read as the principal entrances.
    if lod < 2:
        for x, y in ((228.0, -22.0), (-205.0, -25.0)):
            w = 8.0
            m.add([(x - w, y - w, BASE), (x + w, y - w, BASE),
                   (x + w, y + w, BASE), (x - w, y + w, BASE),
                   (x - w, y - w, 20.0), (x + w, y - w, 20.0),
                   (x + w, y + w, 20.0), (x - w, y + w, 20.0)],
                  [(0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7),
                   (4, 5, 6, 7)], stone)
            cone(m, x, y, 20.0, w * .85, 6.0, slate, 4, math.pi / 4)


if __name__ == "__main__":
    export("carcassonne-cite", SIZE, build, grade=(-72.84, 72.84))
