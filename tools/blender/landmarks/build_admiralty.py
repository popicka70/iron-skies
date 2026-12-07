"""The Admiralty, Leningrad — summer 1944 (siege camouflage on the spire).

Andrey Zakharov's rebuilding of 1806-23 for Peter I's 1704 Admiralty: a
407 m main front with 163 m side wings, two U-shaped (П) ranges set one inside
the other and separated by a 14 m canal (filled in the mid-19th century), the
central tower and 72.5 m gilded spire with the ship (Big Russian Encyclopaedia;
encspb.ru; ru.wikipedia).  The walls were raised from 9.92 m to 16.51 m to take
a third storey (Lavrov/Petrov, *Arkhitektura Admiralteystva*).  The spire is
gold leaf on copper, so in 1941 it was hidden under a half-tonne canvas sheath
and the roof was covered too; the cover was only removed on 30 April 1945
(ru.wikipedia "Главное адмиралтейство"; culture.ru; spb.aif.ru).  Summer 1944
therefore has a matte grey sheathed spire and ship, not gold.

Anchor: relation/2612859 (building=yes, tourism=attraction, Q359185), a single
band 37-43 m deep: the outer and inner П ranges merged with the 14 m canal that
separated them until the mid-19th century (encspb.ru; ru.wikipedia).  The plan
depth is therefore already in the mapped ring; round 2 keeps it, adds the
cornice/window bands and moves the tower from the courtyard onto the garden
front (round 1 had it ~120 m into the yard).  The courtyard generics (the
post-1844 tenement infill) are suppressed by the filled precinct polygon.
Oriented envelope 432.555 x 182.820 m, long edge bearing 23.0003 deg (+X along
the 407 m garden front, +Y towards the Neva; the U opens north).  Footings
10 m.  The hidden yard slab keeps the plan check honest and is buried far
below grade.

Grade datum: model origin at the envelope centre, H0 = 14.899 m MSL
(europe-geodetic-1944, GLO-90); the DSM mound under the building is the game
terrain, so the walls are level and the granite plinth meets it.
"""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from landmark_mesh import export, material
from masonry import section
from nw_walls import band, crenellate, offset_equal, orient_cw

SIZE = (432.555, 182.820)
BASE = -10.0
TOP = 20.0
CORNICE = 16.51       # cited wall height to the cornice (raised from 9.92 m)
RING = [
    (205.79, 85.11), (204.16, 85.09), (202.18, 85.07), (196.83, 85.04), (196.8, 87.82),
    (194.63, 87.81), (194.55, 91.12), (190.64, 91.02), (190.68, 87.76), (182.37, 87.74),
    (174.7, 87.71), (174.64, 91.16), (170.64, 91.19), (170.59, 87.69), (168.33, 87.67),
    (168.35, 85.37), (151.35, 85.47), (151.26, 65.54), (154.04, 65.57), (154.48, 21.31),
    (154.92, -22.87), (97.57, -23.32), (97.48, -14.58), (58.3, -14.89), (58.38, -23.07),
    (4.1, -23.55), (4.34, -48.12), (174.91, -46.72), (174.57, 8.84), (174.45, 16.64),
    (174.32, 64.29), (183.05, 64.36), (190.56, 64.42), (190.61, 16.25), (190.67, 8.34),
    (191.32, -63.26), (15.34, -64.54), (15.3, -61.62), (-0.71, -61.81), (-16.11, -62.0),
    (-16.08, -64.22), (-193.12, -64.73), (-193.56, -18.62), (-193.58, -15.76), (-194.34, 64.1),
    (-186.38, 64.15), (-178.57, 64.22), (-177.81, -16.44), (-177.77, -19.49), (-177.48, -50.3),
    (-5.1, -48.47), (-5.33, -23.58), (-62.46, -24.5), (-62.56, -14.16), (-102.17, -14.48),
    (-102.2, -11.31), (-138.82, -11.6), (-138.7, -23.91), (-157.97, -24.06), (-158.39, 20.4),
    (-158.81, 64.61), (-155.24, 64.63), (-155.33, 70.88), (-155.54, 87.19), (-174.52, 87.29),
    (-174.61, 89.2), (-176.06, 89.2), (-176.23, 91.41), (-178.91, 91.39), (-178.75, 89.18),
    (-187.46, 89.22), (-195.65, 89.19), (-195.77, 91.3), (-198.38, 91.29), (-198.35, 89.18),
    (-200.06, 89.18), (-200.05, 87.44), (-214.13, 87.41), (-214.11, 82.34), (-214.04, 64.29),
    (-210.55, 64.32), (-210.3, 19.36), (-216.28, 19.38), (-216.28, -20.12), (-210.28, -20.11),
    (-209.6, -63.86), (-212.87, -63.89), (-212.74, -75.53), (-212.62, -85.84), (-193.36, -85.61),
    (-193.46, -83.58), (-174.3, -83.47), (-174.2, -91.41), (-160.6, -91.2), (-154.17, -91.1),
    (-147.61, -90.99), (-135.59, -90.8), (-135.63, -83.26), (-115.46, -83.15), (-115.48, -85.82),
    (-96.26, -85.74), (-96.39, -83.05), (-29.7, -82.69), (-26.0, -82.67), (-22.84, -82.63),
    (-15.82, -82.54), (-15.77, -86.71), (-12.56, -86.66), (-5.99, -86.58), (-2.86, -86.54),
    (0.21, -86.51), (3.26, -86.47), (6.47, -86.44), (7.12, -86.42), (13.0, -86.35),
    (15.65, -86.32), (15.59, -82.44), (59.84, -82.2), (96.83, -81.98), (96.86, -84.14),
    (115.54, -84.0), (115.49, -81.88), (134.97, -81.78), (135.22, -89.23), (148.19, -89.12),
    (154.91, -89.06), (161.41, -89.02), (166.32, -88.98), (174.55, -88.92), (174.35, -81.21),
    (193.62, -80.99), (193.74, -83.31), (210.58, -83.18), (210.5, -75.13), (210.49, -73.58),
    (210.47, -71.96), (209.93, -15.64), (216.28, -15.59), (216.15, 23.03), (209.62, 22.99),
    (209.17, 64.81), (213.04, 64.85), (212.85, 85.17), (205.79, 85.11),
]


def windows_along(m, a, b, z0, mat, *, step=9.0, w=1.7, h=2.5, out=0.12, levels=(4.6, 10.6)):
    """Two window bands along one wall segment, facing out of the ring."""
    ax, ay = a
    bx, by = b
    dx, dy = bx-ax, by-ay
    length = math.hypot(dx, dy)
    if length < step * 0.6:
        return
    ux, uy = dx/length, dy/length
    # orient_cw() rings keep the band's exterior on the walker's left
    nx, ny = -uy, ux
    count = max(1, int(length // step))
    for z in levels:
        for k in range(count):
            t = (k + 0.5) * length / count
            cx, cy = ax + ux*t + nx*out, ay + uy*t + ny*out
            m.prism([(cx-ux*w/2, cy-uy*w/2, z0+z), (cx+ux*w/2, cy+uy*w/2, z0+z),
                     (cx+ux*w/2, cy+uy*w/2, z0+z+h), (cx-ux*w/2, cy-uy*w/2, z0+z+h)],
                    [(cx-ux*w/2+nx*0.06, cy-uy*w/2+ny*0.06, z0+z),
                     (cx+ux*w/2+nx*0.06, cy+uy*w/2+ny*0.06, z0+z),
                     (cx+ux*w/2+nx*0.06, cy+uy*w/2+ny*0.06, z0+z+h),
                     (cx-ux*w/2+nx*0.06, cy-uy*w/2+ny*0.06, z0+z+h)], mat)


def build(mesh, lod):
    wall = material("Admiralty ochre-yellow walls", (0.58, 0.47, 0.24), 0.88)
    wall_dark = material("Shaded ochre", (0.44, 0.35, 0.18), 0.9)
    trim = material("White stone and stucco trim", (0.74, 0.72, 0.65), 0.84)
    roof = material("Grey metal roof", (0.05, 0.055, 0.06), 0.72, 0.1)
    canvas = material("Grey camouflage canvas over spire", (0.22, 0.225, 0.22), 0.94)
    dark = material("Dark glazing and arches", (0.03, 0.032, 0.035), 0.95, double_sided=True)
    granite = material("Granite plinth", (0.30, 0.29, 0.27), 0.92)
    m = mesh
    ring = orient_cw(RING)
    n = len(ring)

    # Outer П range: solid perimeter band with the dark metal roof on top.
    v, f = [], []
    for i in range(n):
        j = (i+1) % n
        base = len(v)
        v.extend([(ring[i][0], ring[i][1], BASE), (ring[j][0], ring[j][1], BASE),
                  (ring[j][0], ring[j][1], TOP), (ring[i][0], ring[i][1], TOP)])
        f.append((base, base+1, base+2, base+3))
    m.add(v, f, wall)
    m.add([(x, y, TOP) for x, y in ring], [tuple(range(n))], roof)
    if lod < 2:
        # White cornice at the cited 16.51 m and the granite plinth.
        inner1 = offset_equal(ring, 1.4)
        band(m, ring, inner1, CORNICE, CORNICE+0.9, trim)
        inner2 = offset_equal(ring, 1.8)
        band(m, ring, inner2, BASE, 1.6, granite)
        # Window bands on both the city and courtyard faces of the band.
        step = 9.0 if lod == 0 else 18.0
        for i in range(n):
            windows_along(m, ring[i], ring[(i+1) % n], 0.0, dark, step=step,
                          levels=(4.6, 10.6) if lod == 0 else (7.0,))

    # The single OSM ring is already the merged two-range П (main range 37 m
    # deep, wings 39-43 m: the 14 m canal between the outer and inner ranges
    # was filled by the mid-19th century).  The courtyard is closed by the
    # ranges on three sides and opens to the Neva; the generic tenement infill
    # that filled it after 1844 is suppressed by the filled precinct polygon.

    # Central tower on the garden (south) front, through the main range: its
    # gate passage pierces the band (round 1 had it at y=+84, in the courtyard).
    tx, ty = 0.0, -78.0
    m.block(tx, ty, 0.0, 24.0, 24.0, 34.0, wall)
    m.add([(tx-5.0, ty-12.05, 2.0), (tx+5.0, ty-12.05, 2.0),
           (tx+5.0, ty-12.05, 12.0), (tx-5.0, ty-12.05, 12.0)],
          [(0, 1, 2, 3)], dark)  # entrance arch, simplified
    m.block(tx, ty, 33.5, 26.0, 26.0, 1.6, trim)
    # Ionic colonnade stage.
    m.block(tx, ty, 35.0, 17.0, 17.0, 10.0, wall_dark)
    if lod == 0:
        for i in range(16):
            a = math.tau * i / 16
            cx, cy = tx + 9.4*math.cos(a), ty + 9.4*math.sin(a)
            section(m, cx, cy, ((35.0, 0.7), (36.2, 0.62), (44.2, 0.5), (45.0, 0.75)), trim, 8)
    m.block(tx, ty, 44.6, 19.0, 19.0, 1.4, trim)
    # Dome and its lantern.
    section(m, tx, ty, [(46.0, 8.4), (48.0, 8.8), (52.0, 6.0), (55.0, 2.4)], roof, 16)
    section(m, tx, ty, [(55.0, 2.2), (56.2, 1.9), (58.2, 1.0)], trim, 8)
    # Sheathed 72.5 m needle with the covered ship silhouette.
    section(m, tx, ty, [(58.0, 1.15), (60.0, 1.05), (70.0, 0.42), (72.0, 0.24)], canvas, 8)
    m.beam((tx, ty, 72.0), (tx, ty, 73.4), 0.35, canvas, sides=5)
    m.beam((tx-0.8, ty, 72.6), (tx+0.9, ty, 73.0), 0.26, canvas, sides=5)


if __name__ == "__main__":
    export("admiralty", SIZE, build, grade=(0.0, 0.0))
