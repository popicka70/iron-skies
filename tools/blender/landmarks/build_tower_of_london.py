"""Tower of London enceinte and the 27 m Norman White Tower."""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from landmark_mesh import export, material
from london_common import hip_roof, pointed_arch


SIZE = (243.812, 209.352)


def build(mesh, lod):
    stone = material("Kentish rag and Caen stone", (.52, .49, .40), .94)
    pale = material("White Tower pale ashlar", (.69, .66, .56), .88)
    roof = material("Castle lead roofs", (.12, .15, .16), .73, .18)
    dark = material("Castle apertures", (.05, .06, .05), .63)
    timber = material("Brown medieval timber", (.20, .13, .08), .91)
    court = material("Tower courtyard paving", (.27, .26, .22), .98)

    def tower(x, y, radius, height, sides=12):
        mesh.beam((x, y, -5), (x, y, height), radius*2, stone,
                  sides=sides)
        mesh.beam((x, y, height), (x, y, height+1.5), radius*2.45, pale,
                  sides=sides)
        if lod < 2:
            for i in range(sides):
                a = math.tau*(i+.5)/sides
                mesh.block(x+radius*math.cos(a)*1.02,
                           y+radius*math.sin(a)*1.02,
                           height+1.1, 1.8, 1.8, 2.2, pale)
        for z in (2.5, height*.45):
            if lod < 2:
                pointed_arch(mesh,
                    lambda u, v, p, x=x, y=y, z=z:
                    (x+u, y-radius-p, z+v), 1.3, 4.0, dark, pale, lod)

    # Inner and outer curtain walls follow the ring as an octagonal enceinte.
    outline = [(x, y) for x, y in
               ((-116,-76),(-83,-101),(72,-94),(112,-59),(112,61),(70,96),
                (-76,98),(-116,57))]
    # The OSM footprint is the whole enceinte, including its paved courtyards.
    # A sub-grade courtyard surface carries the fit without inventing walls
    # over the open ward.
    mesh.prism([(x, y, -.35) for x, y in outline],
               [(x, y, 0) for x, y in outline], court)
    for i, (x, y) in enumerate(outline):
        nx, ny = outline[(i+1) % len(outline)]
        length = math.hypot(nx-x, ny-y)
        ux, uy = (nx-x)/length, (ny-y)/length
        segments = max(1, math.ceil(length/12))
        for j in range(segments):
            t0, t1 = j/segments, (j+1)/segments
            a, b = (x+(nx-x)*t0, y+(ny-y)*t0), (x+(nx-x)*t1, y+(ny-y)*t1)
            wall = ((a[0]+b[0])/2, (a[1]+b[1])/2)
            angle = math.atan2(uy, ux)
            width = math.hypot(b[0]-a[0], b[1]-a[1])+.2
            # A rotated box is represented by a very short beam.
            mesh.beam((*a, 4.2), (*b, 4.2), 3.4, stone, depth=12.0, sides=4)
            if lod < 2 and j % 2 == 0:
                mesh.beam((a[0], a[1], 10.8), (b[0], b[1], 10.8),
                          1.5, pale)
    for i, (x, y) in enumerate(outline):
        tower(x, y, 5.4 if i % 2 else 6.2, 13.5)

    # The inner ward and the 27 m White Tower, kept above its four corner turrets.
    mesh.block(0, 0, -5, 41, 34, 28.5, pale)
    mesh.block(0, 0, 23.5, 38, 31, 1.2, stone)
    hip_roof(mesh, 0, 0, 24.7, 34, 25, 2.3, roof, inset=.12)
    for x, y in ((-19,-15),(19,-15),(19,15),(-19,15)):
        mesh.beam((x, y, -5), (x, y, 24.5), 5.8, pale, sides=8)
        mesh.beam((x, y, 24.5), (x, y, 27), 6.6, roof,
                  sides=8, end_width=4.0)
    for z in (5.5, 11.5, 17.5):
        if lod < 2:
            for side in (-1, 1):
                for offset in (-11, 0, 11):
                    pointed_arch(mesh,
                        lambda u, v, p, z=z, side=side, offset=offset:
                        (offset+u, side*(17.2+p), z+v),
                        1.8, 3.6, dark, pale, lod)
                    pointed_arch(mesh,
                        lambda u, v, p, z=z, side=side, offset=offset:
                        (side*(20.7+p), offset+u, z+v),
                        1.8, 3.6, dark, pale, lod)

    # Bloody Tower, Beauchamp Tower and domestic ranges inside the walls.
    tower(-82, 8, 6.4, 16.5)
    tower(73, 18, 6.0, 17)
    mesh.block(-58, 52, -5, 45, 15, 12, stone)
    gable = 10 if lod < 2 else 6
    hip_roof(mesh, -58, 52, 7, 48, 16, gable, roof)
    mesh.block(55, -55, -5, 41, 18, 14, stone)
    hip_roof(mesh, 55, -55, 9, 43, 20, 8, roof)
    mesh.block(-20, -78, -5, 68, 12, 10, stone)
    hip_roof(mesh, -20, -78, 5, 70, 14, 7, roof)
    # Timber river gate and its drawbridge slot.
    mesh.block(0, -103, -5, 18, 5, 12.5, stone)
    mesh.block(0, -105.8, -2, 9, 1.0, 8.5, timber)

    if lod == 0:
        for x, y in ((-58, 52),(55,-55),(-20,-78)):
            for dx in range(-9, 10, 6):
                mesh.block(x+dx, y, 1.5, 1.0, 1.0, 2.4, dark)


if __name__ == "__main__":
    export("tower-of-london", SIZE, build, grade=(0, -106))
