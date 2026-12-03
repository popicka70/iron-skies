"""St Paul's Cathedral in its 1944-surviving Wren silhouette."""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from landmark_mesh import export, material
from london_common import dome, gable_roof, pointed_arch


FOUNDATION = -9.0
SIZE = (157.362, 85.342)


def build(mesh, lod):
    stone = material("Portland stone", (.57, .55, .49), .88)
    pale = material("Carved Portland stone", (.69, .66, .58), .84)
    shadow = material("Sheltered masonry", (.32, .30, .25), .94)
    lead = material("Weathered lead", (.18, .20, .21), .67, .24)
    glass = material("Dark cathedral glazing", (.045, .065, .078), .30, .15,
                     double_sided=True)
    bronze = material("Oxidised cross and finials", (.12, .19, .16), .58, .42)

    def block(x, y, z, w, l, h, mat=stone, **kwargs):
        mesh.block(x, y, z, w, l, h, mat, **kwargs)

    def facade_window(x, y, z, width=2.2, height=8.0, east=True):
        sign = 1 if east else -1
        pointed_arch(
            mesh,
            lambda u, v, p: (x+sign*p, y+u, z+v),
            width, height, glass, pale if lod < 2 else None, lod)

    # Cruciform base, aisles, screen walls and the high nave.
    block(-8, 0, FOUNDATION, 139, 31, 27.5)
    block(-6, -20, FOUNDATION, 130, 12, 18.5)
    block(-6, 20, FOUNDATION, 130, 12, 18.5)
    block(7, 0, FOUNDATION, 27, 72, 28.5)
    block(60, 0, FOUNDATION, 34, 24, 20.5)
    gable_roof(mesh, -72, 55, 0, 15.5, 27.5, 36.5, lead)
    for sign in (-1, 1):
        gable_roof(mesh, -69, 53, sign*20, 6, 18.5, 25.5, lead)
        block(-5, sign*33, FOUNDATION, 133, 2.4, 19.5, pale)
        if lod < 2:
            for x in range(-57, 50, 9 if lod == 0 else 18):
                block(x, sign*33.5, 12, 2.1, 3.0, 8.2, stone)
                facade_window(x, sign*26.4, 9.0, 2.0, 8.0, sign > 0)
    gable_roof(mesh, -7, 21, 0, 36, 28.5, 36.8, lead)
    gable_roof(mesh, 55, 74, 0, 12, 20.5, 29.0, lead)

    # West front: paired towers, layered portico and the 12-column peristyle.
    for y in (-25.0, 25.0):
        block(-64, y, FOUNDATION, 22, 19.5, 43.0, stone)
        block(-64, y, 34.0, 20.5, 18.2, 24.0, pale)
        block(-64, y, 56.0, 18.6, 16.6, 2.4, stone)
        dome(mesh, -64, y, 58.4, 8.1, 7.2, lead, lod)
        block(-64, y, 65.6, 1.7, 1.7, 2.4, bronze)
        mesh.beam((-64, y, 65.6), (-64, y, 68.0), .8, bronze, sides=8)
        for side in (-1, 1):
            block(-64+side*10.35, y, 14, .75, 20.8, 39, pale)
        for z in (13.0, 31.5, 50.5):
            block(-64, y, z, 23.2, 20.7, .85, pale)
        if lod < 2:
            for side in (-1, 1):
                facade_window(-64+side*9.9, y, 41.5, 2.5, 10.5, side > 0)
                facade_window(-64, y+side*9.2, 41.5, 2.5, 10.5, side > 0)
    block(-74.5, 0, FOUNDATION, 11, 34, 36, pale)
    block(-79.2, 0, 11, 6.2, 31.5, 18.5, stone)
    block(-81.0, 0, 29.5, 8.0, 35.0, 2.1, pale)
    block(-80.4, 0, 31.6, 5.2, 31.0, 1.9, stone)
    for y in (-13.2, -8.8, -4.4, 0, 4.4, 8.8, 13.2):
        block(-80.4, y, 1.5, 2.2, 1.3, 25.5, pale)
        if lod == 0:
            block(-81.6, y, 26.0, 2.8, 1.8, .8, shadow)
    gable_roof(mesh, -82, -70, 0, 17.5, 33.5, 39.5, lead)
    for z in (12, 24):
        block(-77.4, 0, z, 1.0, 27, .55, pale)
    pointed_arch(mesh, lambda u, v, p: (-82.2-p, u, .5+v),
                 11, 17, glass, pale, lod)

    # A repeated classical buttress rhythm gives the nave and aisles their screen.
    stride = 8 if lod == 0 else 15 if lod == 1 else 30
    for x in range(-50, 53, stride):
        for y in (-18.7, 18.7):
            block(x, y, FOUNDATION, 2.8, 3.8, 20.5, pale)
            if lod < 2:
                block(x, y, 19.5, 2.2, 3.0, 2.0, stone, top=(1.5, 2.0))

    # Wren's peristyle drum: a solid inner drum, open dark arcade and dome.
    block(7, 0, 30, 43, 43, 6.5, pale)
    dome(mesh, 7, 0, 36.5, 21.5, 4.5, stone, lod)
    columns = 32 if lod == 0 else 20 if lod == 1 else 12
    for i in range(columns):
        a = math.tau*i/columns
        x, y = 7+18.2*math.cos(a), 18.2*math.sin(a)
        mesh.beam((x, y, 39), (x, y, 58.0), 1.15, pale,
                  sides=8 if lod < 2 else 6)
        if lod == 0:
            block(x, y, 38.2, 2.1, 2.1, .8, shadow)
    block(7, 0, 57.5, 39, 39, 2.5, pale)
    dome(mesh, 7, 0, 60, 18.9, 31.0, lead, lod)
    # Lantern, ball and cross close the 111 m apex.
    block(7, 0, 89.8, 9.5, 9.5, 2.2, pale)
    for i in range(8):
        a = math.tau*i/8
        x, y = 7+3.7*math.cos(a), 3.7*math.sin(a)
        mesh.beam((x, y, 92), (x*.98+0.14, y*.98, 102.2), .70, pale,
                  sides=8)
    block(7, 0, 92, 7.2, 7.2, 11.0, shadow, top=(5.3, 5.3))
    dome(mesh, 7, 0, 103, 3.2, 4.3, bronze, lod)
    mesh.beam((7, 0, 106.5), (7, 0, 111), .28, bronze, sides=8)
    mesh.beam((5.9, 0, 109.2), (8.1, 0, 109.2), .18, bronze, sides=6)

    # The south and north clerestory windows remain legible from 300 m.
    if lod < 2:
        for x in range(-50, 48, 9 if lod == 0 else 18):
            for y in (-15.5, 15.5):
                facade_window(x, y, 19.0, 2.2, 11.0, y > 0)

    # The OSM polygon's detailed transepts place its area centroid slightly
    # east/north of the fitted envelope centre. Preserve that asymmetry.
    mesh.verts[:] = [(x+5.0, y+2.15, z) for x, y, z in mesh.verts]


if __name__ == "__main__":
    export("st-pauls-cathedral", SIZE, build, grade=(-77.2, 2.15))
