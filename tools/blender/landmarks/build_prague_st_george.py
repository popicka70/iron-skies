"""Romanesque double towers behind the brick-red Baroque west front."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from czech_masonry import CzechMasonry
from gothic import face
from landmark_mesh import export, material
from masonry import pediment


SIZE = (49.790, 25.597)


def build(m, lod):
    a = CzechMasonry(m, lod, base=-6, stone=(.432, .381, .278),
                     trim=(.566, .489, .351), roof=(.110, .096, .073))
    red = material("Baroque red ochre limewash", (.355, .095, .048), .94)
    a.body(-24.1, 13.5, 1.2, 15.6, 11.4)
    a.body(-23.6, 15.7, .1, 9.9, 15.2)
    a.gable(-23.6, 16.0, .1, 10.4, 15.2, 21, mat=a.tile)
    a.apse(13.2, .1, 10.1, 5.15, 12.6, 16.8)
    a.body(-24, -16.2, -8.6, 8.3, 10.3)
    a.gable(-24.2, -16.1, -8.6, 8.6, 10.3, 13.6, mat=a.tile, hips=2)
    a.body(3.0, 20.5, -8.5, 7.2, 9.4)
    a.gable(2.75, 20.7, -8.5, 7.3, 9.4, 14.0, mat=a.tile, hips=2)
    for x, y, w, h in ((9.6, -8.2, 7.3, 41), (9.9, 8.9, 6.3, 40)):
        a.stage(x, y, w, w, a.base, 13, bands=(7.4,), corners=False)
        a.stage(x, y, w*.94, w*.94, 13, 33, window=(25.5, 4.2, 2),
                bands=(18, 23), corners=False)
        m.block(x, y, 33, w, w, h-33, a.wall, top=(.10, .10))
        a.cross(x, y, h-.4, .55)
    a.body(-24.6, -22.2, 1.1, 19.1, 17.5, mat=red)
    f = face(-24.64, 1.1, 0, -1, 0)
    pediment(m, f, 7.3, 17.5, 5.9, red, a.trim, .5)
    a.arch(f, 0, .12, 3.0, 5.5, pane=a.dark)
    for u in (-7.2, -3.9, 3.9, 7.2):
        m.beam(f(u, .3, .25), f(u, 17.3, .25), .71, a.trim, depth=.6)
        a.arch(f, u*.78, 9.7, 1.36, 3.3)
    for x in (-18, -13, -8, -3, 2, 14):
        for sign in (-1, 1):
            a.arch(face(x, .1+sign*4.95, 0, 0, sign), 0, 12.0, 1.15, 2.7)


if __name__ == "__main__":
    export("prague-st-george", SIZE, build, grade=(-24.7, 1.1))
