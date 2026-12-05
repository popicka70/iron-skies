"""Two west spires and a taller, offset south tower above the Olomouc close."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from czech_masonry import CzechMasonry
from gothic import face, pinnacle
from landmark_mesh import export


SIZE = (88.915, 41.726)


def build(m, lod):
    a = CzechMasonry(m, lod, base=-10, stone=(.352, .306, .235), roof=(.060, .073, .066))
    a.body(-42.2, 32.7, 7.8, 22.9, 22.0)
    a.body(-42.3, 33, 7.1, 14.8, 28.0)
    a.gable(-42.5, 32.9, 7.1, 15.1, 28.0, 39)
    a.apse(32.8, 7.0, 10.2, 11.7, 22.0, 37.5)
    a.body(-20.9, -12.5, -4.65, 5.5, 15)
    a.gable(-21.1, -12.3, -4.65, 6.1, 15, 20.6, mat=a.tile)
    a.body(2.6, 19.15, -10.1, 15.2, 18.3)
    a.gable(2.1, 19.4, -10.1, 15.9, 18.3, 26.7, mat=a.tile)
    for y in (-.4, 15.7):
        a.spired_tower(-38.0, y, 9.1, 8.35, 44.5, 68)
    a.spired_tower(11.5, -12.3, 14.4, 13.3, 66.5, 100.65)
    a.front(-42.4, 7.67, 11.5, 27.8, 40.0, rose=(20.5, 2.98))
    a.bays((-28.2, -21.9, -14.6, -8, -.7, 6.2, 15.6, 23.8, 29.7),
           (-3.55, 19.3), 7.45, 28, aisle=22, window=3.35, centre=7.1)
    for y in (3.7, 11.3):
        pinnacle(m, -41.65, y, 32.5, 1.05, 6.5, a.trim, lod)
    for x in (-26, -17, -7, 3, 15, 24):
        a.gable(x-3.0, x+3.0, 16.45, 5.1, 22.0, 27.7, mat=a.roof)
    f = face(11.5, -17.83, 0, 0, -1)
    a.portal(f, 0, 4.55, 8.1)
    a.window(f, 0, 10.6, 5.55, 7.2, lights=5, pane=a.blue)


if __name__ == "__main__":
    export("olomouc-st-wenceslas", SIZE, build, grade=(-42.4, 7.7))
