"""Tower Bridge with the two 65 m towers and the lowered bascules."""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from landmark_mesh import export, material
from london_common import pointed_arch


SIZE = (321.107, 19.675)


def build(mesh, lod):
    stone = material("Tower Bridge Portland stone", (.61, .60, .53), .90)
    pale = material("Granite and limestone trim", (.75, .72, .63), .86)
    steel = material("Blue-black bridge steel", (.055, .105, .13), .57, .55)
    deck = material("Timber roadway", (.16, .14, .10), .87)
    copper = material("Weathered copper roofs", (.10, .20, .19), .61, .35)
    glass = material("Gothic tower openings", (.035, .055, .055), .44)

    # Approaches and the two central lowered bascule leaves.
    mesh.block(0, 0, 2.5, 315, 14.8, 3.2, steel)
    mesh.block(0, 0, 5.7, 315, 12.8, .6, deck)
    mesh.block(-22, 0, 5.3, 42, 8.8, 3.0, steel)
    mesh.block(22, 0, 5.3, 42, 8.8, 3.0, steel)
    for side in (-1, 1):
        for x in range(-154, 155, 12 if lod == 0 else 24):
            mesh.beam((x, side*6.7, 6), (x+9, side*6.7, 6), .35, pale)
            mesh.beam((x, side*6.7, 6), (x, side*6.7, 9.0), .30, pale)
        mesh.block(0, side*7.3, 7.0, 317, .6, 2.2, steel)
    for x in (-65, 65):
        mesh.block(x, 0, -12, 15.0, 16.5, 18.0, stone)
        mesh.block(x, 0, 5.0, 16.5, 18.0, 2.0, pale)

    # Twin suspension towers at the ends of the opening span.
    for tx in (-43, 43):
        for side in (-1, 1):
            x, y = tx, side*5.8
            mesh.block(x, y, 5.8, 17.2, 5.9, 48.2, stone)
            mesh.block(x, y, 54, 18.7, 7.5, 7.0, pale)
            mesh.block(x, y, 61, 13.5, 6.1, 4.0, stone)
            mesh.beam((x, y, 65), (x, y, 67.5), 7.4, copper,
                      sides=8, end_width=.18)
            for z in (17, 31, 46, 55.5):
                mesh.block(x, y, z, 18.0, 6.7, .8, pale)
            if lod < 2:
                pointed_arch(mesh,
                    lambda u, v, p, x=x, y=y: (x+u, y+side*(3.55+p), 18+v),
                    4.0, 10.5, glass, pale, lod)
                pointed_arch(mesh,
                    lambda u, v, p, x=x, y=y: (x+u, y+side*(3.55+p), 47+v),
                    3.8, 7.5, glass, pale, lod)
        # The central arch is open so aircraft can see the roadway beneath it.
        for side in (-1, 1):
            mesh.block(tx, side*8.0, 5.8, 4.0, 3.0, 20.0, pale)
        for side in (-1, 1):
            mesh.beam((tx+side*3.0, 0, 23), (tx, 0, 43), 4.0, stone)

    # High-level walkways and their two long truss edges.
    mesh.block(0, 0, 43.3, 86, 17.0, 4.3, stone)
    mesh.block(0, 0, 47.6, 88, 16.2, 1.2, pale)
    for side in (-1, 1):
        mesh.beam((-43, side*8.3, 41.8), (43, side*8.3, 41.8), 1.6, steel)
        mesh.beam((-43, side*8.3, 48.0), (43, side*8.3, 48.0), 1.3, steel)
        stride = 7 if lod == 0 else 14
        for x in range(-42, 43, stride):
            mesh.beam((x, side*8.3, 42), (x+stride*.9, side*8.3, 48),
                      .46, steel)
        for x in range(-37, 38, 12):
            mesh.beam((x, side*8.45, 48.5), (x, side*8.45, 53), .24, copper)

    # Suspension chains continue from the walkway to the approach piers.
    links = 12 if lod == 0 else 7
    for sign in (-1, 1):
        start = sign*43
        end = sign*65
        for i in range(links+1):
            t = i/links
            x = start+(end-start)*t
            z = 43-18*(t**2)
            if i < links:
                nt = (i+1)/links
                nx = start+(end-start)*nt
                nz = 43-18*(nt**2)
                for y in (-7.2, 7.2):
                    mesh.beam((x, y, z), (nx, y, nz), .28, steel, sides=6)
            for y in (-7.2, 7.2):
                mesh.beam((x, y, 8), (x, y, z), .18 if lod == 0 else .28,
                          steel, sides=6)

    # Pictorial ironwork beneath the bascules, visible from the river.
    for side in (-1, 1):
        for x in range(-39, 40, 8 if lod == 0 else 16):
            a = (x, side*4.4, 5.7)
            b = (x+5 if x < 0 else x-5, side*4.4, 9.7)
            mesh.beam(a, b, .32, steel)


if __name__ == "__main__":
    export("tower-bridge", SIZE, build, grade=(0, 0))
