"""Elizabeth Tower (Big Ben), the 1944 96.3 m spired clock tower."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from landmark_mesh import export, material
from london_common import clock_face, pointed_arch


SIZE = (13.963, 13.963)


def build(mesh, lod):
    stone = material("Anston stone", (.47, .43, .34), .87)
    pale = material("Clock tower tracery", (.68, .62, .49), .81)
    dark = material("Bell and clock recesses", (.035, .045, .045), .58)
    face = material("Painted clock face", (.93, .90, .78), .72)
    rim = material("Clock and roof lead", (.13, .18, .15), .45, .35)
    hands = material("Clock hands", (.04, .035, .03), .50, .35)
    glass = material("Belfry shadow", (.025, .04, .035), .65)

    mesh.block(0, 0, -5, 13.9, 13.9, 66, stone)
    mesh.block(0, 0, 61, 13.0, 13.0, 12.5, pale)
    mesh.block(0, 0, 73.5, 11.7, 11.7, 5.2, stone)
    mesh.block(0, 0, 78.7, 9.8, 9.8, 4.0, pale)
    mesh.block(0, 0, 82.7, 7.5, 7.5, 3.0, stone)
    mesh.beam((0, 0, 85.7), (0, 0, 96.3), 6.8, rim,
              sides=8, end_width=.45)
    mesh.beam((0, 0, 96.0), (0, 0, 96.3), .55, hands, sides=8, end_width=.05)

    for z in (8, 20, 34, 48, 60.0, 72.8, 78.2, 83.0):
        mesh.block(0, 0, z, 14.15, 14.15, .62, pale)

    # Four 7.0 m clock faces, one on each side of the stage above 61 m.
    for normal in ((1, 0, 0), (-1, 0, 0), (0, 1, 0), (0, -1, 0)):
        nx, ny, _ = normal
        clock_face(mesh, (nx*6.65, ny*6.65, 67.1), normal, 3.35,
                   face, rim, hands, lod)
        if lod < 2:
            for offset in (-3.8, 0, 3.8):
                if nx:
                    frame = lambda u, v, p, nx=nx, ny=ny, offset=offset: (
                        nx*(6.55+p), offset+u, 7.0+v)
                else:
                    frame = lambda u, v, p, nx=nx, ny=ny, offset=offset: (
                        offset+u, ny*(6.55+p), 7.0+v)
                pointed_arch(mesh, frame, 1.6, 7.5, dark, pale, lod)

    # Bell openings at the upper stage, with the spire's perforated silhouette.
    if lod < 2:
        for side in (-1, 1):
            for offset in (-3.3, 0, 3.3):
                pointed_arch(mesh,
                    lambda u, v, p, side=side, offset=offset:
                    (side*(6.62+p), offset+u, 74.3+v),
                    1.55, 4.0, glass, pale, lod)
                pointed_arch(mesh,
                    lambda u, v, p, side=side, offset=offset:
                    (offset+u, side*(6.62+p), 74.3+v),
                    1.55, 4.0, glass, pale, lod)
    for x, y in ((-6.1, -6.1), (6.1, -6.1), (6.1, 6.1), (-6.1, 6.1)):
        mesh.beam((x, y, 83.0), (x*.72, y*.72, 89.2), .75, pale,
                  sides=8, end_width=.24)

    if lod == 0:
        # Paired lancets and recessed panels keep the tall lower shaft from
        # becoming a featureless slab at close range.
        for side in (-1, 1):
            for z in (10, 24, 38, 50):
                for offset in (-2.8, 2.8):
                    pointed_arch(mesh,
                        lambda u, v, p, side=side, z=z, offset=offset:
                        (side*(6.72+p), offset+u, z+v),
                        1.15, 8.0, glass, pale, lod)
                    pointed_arch(mesh,
                        lambda u, v, p, side=side, z=z, offset=offset:
                        (offset+u, side*(6.72+p), z+v),
                        1.15, 8.0, glass, pale, lod)


if __name__ == "__main__":
    export("elizabeth-tower", SIZE, build, grade=(0, 0))
