"""Palace of Westminster, including the bomb-damaged 1944 Commons shell."""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from landmark_mesh import export, material
from london_common import gable_roof, pointed_arch


SIZE = (102.448, 273.186)


def build(mesh, lod):
    stone = material("Anston and Clipsham stone", (.47, .43, .34), .88)
    pale = material("Weathered limestone trim", (.68, .63, .51), .83)
    dark = material("Deep Gothic openings", (.045, .055, .052), .46)
    roof = material("Aged grey slate", (.13, .15, .16), .80, .08)
    copper = material("Patinated copper finials", (.10, .18, .14), .63, .3)
    damage = material("Sooted 1941 Commons shell", (.20, .18, .15), .97)

    def block(x, y, z, w, l, h, mat=stone, **kwargs):
        mesh.block(x, y, z, w, l, h, mat, **kwargs)

    def gothic_window(frame, width=1.7, height=5.0):
        pointed_arch(mesh, frame, width, height, dark, pale, lod)

    # River frontage and the courts/ranges behind it. The palace footprint is
    # almost 280 m long; +Y is north and the Commons shell is at that end.
    block(-30, 0, -5, 39, 248, 21, stone)
    block(8, -22, -5, 43, 191, 25, stone)
    block(28, -73, -5, 20, 91, 18.5, stone)
    block(31, 31, -5, 23, 83, 19, stone)
    block(9, 100, -5, 42, 42, 22, stone)
    gable_roof(mesh, -50.5, -9.5, 0, 124, 21, 31, roof)
    gable_roof(mesh, -13.5, 29.5, -23, 95.5, 25, 34, roof)
    gable_roof(mesh, 18, 38, -73, 45.5, 18.5, 27, roof)
    gable_roof(mesh, 19.5, 42.5, 31, 41.5, 19, 28, roof)

    # The 1941 bomb destroyed the Commons Chamber; in 1944 it remains an open,
    # blackened shell. Rebuilding did not begin until after the war.
    block(-1, 96, -5, 3, 46, 22, damage)
    block(40, 96, -5, 3, 46, 22, damage)
    block(19.5, 119, -5, 39, 3, 22, damage)
    block(19.5, 73, -5, 39, 3, 16, damage)
    for y in (78, 87, 96, 105, 114):
        mesh.beam((1, y, 16), (38, y, 16.8), .55, damage)
    for x in (3, 38):
        for y in (74, 119):
            block(x, y, 17, 3.2, 3.2, (8 if (x+y) % 2 else 5), damage)

    # Victoria Tower at the south end: 98.5 m, square, pinnacled Gothic crown.
    vx, vy = -28.5, -114.5
    block(vx, vy, -5, 23.5, 23.5, 68, stone)
    block(vx, vy, 63, 25.5, 25.5, 14, pale)
    for dx, dy in ((-12.8, -12.8), (12.8, -12.8), (12.8, 12.8), (-12.8, 12.8)):
        block(vx+dx, vy+dy, 72, 4.2, 4.2, 16.5, pale)
        mesh.beam((vx+dx, vy+dy, 88.5), (vx+dx, vy+dy, 94.5), 2.4,
                  copper, sides=8, end_width=.35)
    block(vx, vy, 77, 18, 18, 8.5, stone, top=(14, 14))
    mesh.beam((vx, vy, 85.5), (vx, vy, 98.5), 12.5, pale,
              sides=8, end_width=.8)
    for z in (12, 30, 48, 64, 76):
        block(vx, vy, z, 25, 25, .8, pale)
    if lod < 2:
        for side in (-1, 1):
            for y in (-8, 0, 8):
                gothic_window(lambda u, v, p, y=y, side=side:
                              (vx+side*(11.85+p), vy+y+u, 17+v), 2.4, 9)
            for x in (-8, 0, 8):
                gothic_window(lambda u, v, p, x=x, side=side:
                              (vx+x+u, vy+side*(11.85+p), 17+v), 2.4, 9)

    # River facade: bays, tall traceried windows, buttresses and roof pinnacles.
    bay_step = 8 if lod == 0 else 16 if lod == 1 else 24
    for y in range(-96, 116, bay_step):
        block(-51.0, y, 1.5, 2.5, 4.1, 21.0, pale)
        if lod < 2:
            for z, h in ((3.2, 5.2), (10.5, 7.8)):
                gothic_window(lambda u, v, p, y=y, z=z:
                              (-52.4-p, y+u, z+v), 2.7, h)
            block(-50.3, y, 20.5, 1.0, 3.4, 2.5, pale)
            mesh.beam((-50.3, y, 23), (-50.3, y, 27), .9, copper,
                      sides=8, end_width=.12)
    for y in range(-110, 121, 20 if lod == 0 else 40):
        block(-49.5, y, 31, 2.3, 2.3, 6.0, pale)
        mesh.beam((-49.5, y, 37), (-49.5, y, 43.5), 1.4, copper,
                  sides=8, end_width=.15)

    # The interior ranges carry a restrained rhythm of courts and ridge detail.
    stride = 10 if lod == 0 else 20
    for y in range(-105, 118, stride):
        if lod < 2:
            gothic_window(lambda u, v, p, y=y:
                          (30.4+p, y+u, 3+v), 2.0, 7.8)
        for x in (-7, 31):
            if y > 70:
                continue
            block(x, y, 29 if x < 0 else 23, 1.2, 4.2, 2.8, pale)

    # Westminster Hall's hammerbeam roof survives on the landward side.
    block(39, 42, -5, 22, 88, 19, stone)
    gable_roof(mesh, 27.5, 50.5, 42, 44, 19, 29.5, roof)

    if lod < 2:
        # Deep river parapet and moat-like terrace prevent the long facade from
        # reading as a flat rectangular wall.
        block(-53, 0, -2.2, 7, 273, 2.3, pale)
        for y in range(-130, 132, 4 if lod == 0 else 8):
            block(-56.7, y, 0, 1.3, 1.0, 2.6, stone)

    mesh.verts[:] = [(x+10.6, y-7.1, z) for x, y, z in mesh.verts]


if __name__ == "__main__":
    export("palace-of-westminster", SIZE, build, grade=(-45.9, -7.1))
