"""Westminster Abbey with its two 69 m west towers."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from landmark_mesh import export, material
from london_common import gable_roof, pointed_arch


SIZE = (160.715, 70.933)


def build(mesh, lod):
    stone = material("Westminster grey-beige stone", (.48, .47, .42), .91)
    pale = material("Weathered carved stone", (.68, .66, .57), .86)
    lead = material("Aged abbey lead", (.13, .15, .17), .72, .18)
    glass = material("Wartime dark glazing", (.025, .045, .065), .34, .1,
                     double_sided=True)
    shadow = material("Deep Gothic recesses", (.12, .13, .13), .95)

    mesh.block(-3, 0, -6, 136, 30, 25, stone)
    mesh.block(0, -20, -6, 125, 12, 19.5, stone)
    mesh.block(0, 20, -6, 125, 12, 19.5, stone)
    mesh.block(10, 0, -6, 24, 60, 25.5, stone)
    mesh.block(66, 0, -6, 25, 27, 21.5, stone)
    gable_roof(mesh, -75, 62, 0, 15, 25, 38.5, lead)
    for sign in (-1, 1):
        gable_roof(mesh, -70, 58, sign*20, 6, 19.5, 27.5, lead)
    gable_roof(mesh, -2, 22, 0, 30, 25.5, 38.5, lead)
    gable_roof(mesh, 54, 78, 0, 13.5, 21.5, 30.5, lead)

    def lancet(frame, width, height):
        pointed_arch(mesh, frame, width, height, glass, pale, lod)

    # Flat-topped Perpendicular west towers, 69 m to the pinnacles.
    for y in (-18.5, 18.5):
        mesh.block(-66, y, -6, 19.5, 19.5, 54.5, stone)
        mesh.block(-66, y, 48.5, 20.8, 20.8, 10.5, pale)
        mesh.block(-66, y, 59, 19.8, 19.8, 8.0, stone)
        mesh.block(-66, y, 67, 21, 21, 1.2, pale)
        for dx, dy in ((-8.3,-8.3),(8.3,-8.3),(8.3,8.3),(-8.3,8.3)):
            mesh.block(-66+dx, y+dy, 60, 2.3, 2.3, 8.0, pale)
            mesh.beam((-66+dx, y+dy, 68), (-66+dx, y+dy, 69.2),
                      1.2, lead, sides=8, end_width=.1)
        if lod < 2:
            for side in (-1, 1):
                lancet(lambda u, v, p, y=y, side=side:
                       (-66+side*(9.85+p), y+u, 29+v), 2.8, 10.5)
                lancet(lambda u, v, p, y=y, side=side:
                       (-66+u, y+side*(9.85+p), 49.5+v), 3.1, 12.0)
        for z in (12, 27, 48.5, 59):
            mesh.block(-66, y, z, 20.7, 20.7, .7, pale)

    # West rose, deep portal and buttressed frontispiece.
    mesh.block(-77.5, 0, -6, 5.5, 23, 46, stone)
    lancet(lambda u, v, p: (-80.3-p, u, 2+v), 10.5, 18)
    rose = (22, 14, 8)[lod]
    for i in range(rose):
        a, b = i/rose*6.283185, (i+1)/rose*6.283185
        r = 6.4
        for rr in (r, r*.72, r*.42):
            mesh.beam((-80.55, rr*__import__("math").cos(a), 31+rr*__import__("math").sin(a)),
                      (-80.55, rr*__import__("math").cos(b), 31+rr*__import__("math").sin(b)),
                      .24, pale)
        mesh.add([(-80.35, 0, 31),
                  (-80.35, r*.98*__import__("math").cos(a), 31+r*.98*__import__("math").sin(a)),
                  (-80.35, r*.98*__import__("math").cos(b), 31+r*.98*__import__("math").sin(b))],
                 [(0,1,2)], glass)

    # Long nave buttresses, aisled clerestory and the Henry VII chapel rhythm.
    stride = 8 if lod == 0 else 15 if lod == 1 else 30
    for x in range(-54, 58, stride):
        for side in (-1, 1):
            mesh.block(x, side*18, -6, 2.8, 4.5, 25.5, pale)
            if lod < 2:
                lancet(lambda u, v, p, x=x, side=side:
                       (x+u, side*(14.9+p), 9+v), 2.6, 9.5)
                mesh.block(x, side*25.8, -2, 2.1, 2.0, 19.5, stone)
    for side in (-1, 1):
        mesh.block(66, side*20.5, -6, 26, 4.5, 22.5, stone)
        if lod < 2:
            for x in range(56, 78, 7):
                lancet(lambda u, v, p, x=x, side=side:
                       (x+u, side*(18.9+p), 7+v), 2.2, 8.5)

    # Wartime darkened clerestory (the roof and quire were damaged in 1941;
    # the outer 1944 silhouette is retained rather than modelling repairs).
    for x in range(-48, 56, 8 if lod == 0 else 16):
        for side in (-1, 1):
            if lod < 2:
                lancet(lambda u, v, p, x=x, side=side:
                       (x+u, side*(15.05+p), 19.5+v), 2.5, 13.0)


if __name__ == "__main__":
    export("westminster-abbey", SIZE, build, grade=(-80.3, 0))
