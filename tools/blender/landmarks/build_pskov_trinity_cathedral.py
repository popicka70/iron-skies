"""Pskov Trinity Cathedral — summer 1944.

The five-domed cathedral (1699-c.1700) on the Krom: about 72 m to the central
cross, whitewashed walls, a seven-tier iconostasis.  Pskov was occupied from
8-9 July 1941 and liberated on 23 July 1944.  The 1945 damage act records
damage mainly to the windows, roof and cupola coverings; mines damaged the
lower iconostasis and nearby explosions damaged the cupola tops, but the
building stood and was one of the first monuments restored (1944-46) (Pskov
eparchy; Pskov regional library; Big Russian Encyclopaedia).  The model shows
the standing white body with weathered copper domes, one damaged side cupola
and a patched roof, not the post-1987 regilding.

Anchor: way/39012954 (building=cathedral, Q2256084).  59.727 x 40.355 m
oriented envelope, long edge bearing 53.0520 deg; the ring includes the west
porch and the side galleries, so the body, porch and apses fill it.
"""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from landmark_mesh import export, material
from masonry import section

SIZE = (59.727, 40.355)
BASE = -9.0


def box(m, x0, x1, y0, y1, z0, z1, mat):
    m.prism([(x0, y0, z0), (x1, y0, z0), (x1, y1, z0), (x0, y1, z0)],
            [(x0, y0, z1), (x1, y0, z1), (x1, y1, z1), (x0, y1, z1)], mat)


def drum(m, x, y, z, r, h, mat, lod):
    section(m, x, y, [(z, r), (z+h, r)], mat, (20, 14, 8)[lod])


def onion(m, x, y, z, r, h, mat, lod):
    section(m, x, y, [(z, r), (z+h*0.30, r*1.04), (z+h*0.62, r*0.82),
                      (z+h*0.85, r*0.38), (z+h, r*0.10)], mat, (20, 14, 8)[lod])


def build(mesh, lod):
    wall = material("Pskov whitewashed walls", (0.50, 0.49, 0.455), 0.92)
    wall_dark = material("Weathered plaster patches", (0.30, 0.26, 0.21), 0.94)
    copper = material("Weathered copper-green domes", (0.115, 0.175, 0.145), 0.78, 0.12)
    roof = material("Dark patched roof", (0.055, 0.06, 0.055), 0.84)
    gold = material("Dull ochre-toned central cupola", (0.46, 0.32, 0.09), 0.5, 0.4)
    dark = material("Dark windows", (0.02, 0.022, 0.024), 0.98, double_sided=True)
    m = mesh

    # Body, west porch and three apses fill the mapped ring.
    box(m, -12.8, 29.8, -20.1, 20.1, BASE, 21.0, wall)
    box(m, -29.8, -12.8, -4.1, 5.0, BASE, 16.0, wall)
    for k in (-1, 0, 1):
        section(m, 29.8, k*9.0, [(BASE, 4.0), (16.0, 3.8)], wall, (16, 10, 6)[lod])
    # Gabled roof with a damaged patch over the north aisle.
    m.prism([(-12.8, -20.1, 21.0), (29.8, -20.1, 21.0), (29.8, 20.1, 21.0), (-12.8, 20.1, 21.0)],
            [(-12.8, 0.0, 26.5), (29.8, 0.0, 26.5)], roof)
    box(m, -2.0, 8.0, -20.4, -12.0, 20.8, 21.2, wall_dark)

    # Five drums and cupolas: central 72 m, four at 47 m; the north-east one
    # has lost its cupola covering.
    drum(m, 2.0, 0.0, 26.5, 4.4, 7.0, wall, lod)
    onion(m, 2.0, 0.0, 33.5, 4.6, 9.5, gold, lod)
    section(m, 2.0, 0.0, [(43.0, 0.5), (44.0, 0.3)], gold, 8)
    m.beam((2.0, 0.0, 44.0), (2.0, 0.0, 47.0), 0.35, gold, sides=6)
    for sx, sy, broken in ((-10.0, 10.0, False), (-10.0, -10.0, True),
                           (14.0, 10.0, False), (14.0, -10.0, False)):
        drum(m, sx, sy, 25.0, 2.8, 4.0, wall, lod)
        if broken:
            m.add([(sx-2.2, sy-2.2, 29.2), (sx+2.2, sy-2.2, 29.2), (sx+2.2, sy+2.2, 29.2),
                   (sx-2.2, sy+2.2, 29.2)], [(0, 1, 2, 3)], dark)
        else:
            onion(m, sx, sy, 29.0, 2.9, 6.0, copper, lod)
            m.beam((sx, sy, 35.0), (sx, sy, 37.0), 0.18, copper, sides=5)

    # Windows on the south, west and north faces (near LOD).
    if lod == 0:
        for x in range(-9, 30, 5):
            box(m, x-0.9, x+0.9, -20.22, -20.02, 6.0, 14.0, dark)
            box(m, x-0.9, x+0.9, 20.02, 20.22, 6.0, 14.0, dark)
        for y in range(-3, 4, 3):
            box(m, -29.92, -29.72, y-0.9, y+0.9, 5.0, 12.0, dark)


if __name__ == "__main__":
    export("pskov-trinity-cathedral", SIZE, build, grade=(0.0, 0.0))
