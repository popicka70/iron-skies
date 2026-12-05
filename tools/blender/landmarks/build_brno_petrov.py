"""Petrov: twin needle spires flanking the choir rather than the west entrance."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from czech_masonry import CzechMasonry
from gothic import face, pinnacle
from landmark_mesh import export, material


SIZE = (75.020, 39.243)


def build(m, lod):
    a = CzechMasonry(m, lod, base=-11, stone=(.353, .312, .248), roof=(.061, .076, .066))
    a.body(-32.8, 22.2, -1.8, 25.9, 18.0)
    a.body(-32.9, 26.8, -1.6, 15.4, 27.0)
    a.gable(-33.1, 27.1, -1.6, 16.1, 27, 39.2)
    a.apse(25.7, -1.6, 11.1, 6.9, 27, 39.2, bottom=-10)
    a.apse(-32.4, -2.0, 4.7, 5.5, 15.9, 20.7, mat=a.trim)
    a.body(-9.5, -.6, 14.7, 8.6, 13.2)
    a.gable(-10.2, .1, 14.8, 9.0, 13.2, 17.0)
    a.body(-8.7, -.5, -15.8, 6.2, 15.5)
    a.gable(-9, 0, -15.8, 6.5, 15.5, 19.3)
    for y in (-10.1, 8.9):
        a.spired_tower(14.7, y, 8.2, 8.6, 50.7, 84)
    a.front(-33.1, -.4, 13.6, 27, 40, rose=(19.5, 2.7))
    a.bays((-29.6, -23, -16, -9.5, -1.8, 5.1, 21), (-14.6, 11.1), 7.7,
           27, aisle=18, window=3.2, centre=-1.6)
    for y in (-10, 8):
        pinnacle(m, -32.6, y, 23, 1.37, 7.9, a.trim, lod)
    for side in (-1, 1):
        f = face(27, -1.6+side*6.2, 0, 0, side)
        a.window(f, 0, 11, 3.1, 11.1, lights=3, pane=a.blue)
    a.wall = material("Petrov terrace masonry", (.268, .219, .164), .95)
    a.precinct_wall([(-48,-26,-1), (-32,-25,-.8), (-9,-24,-1),
                     (15,-24,-1.1), (32,-18,-2), (42,-9,-3)],
                    bottom=-15, width=1.5)


if __name__ == "__main__":
    export("brno-petrov", SIZE, build, grade=(-32, 0))
