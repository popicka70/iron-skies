"""The asymmetric eight-pinnacled spires overlooking Old Town Square."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from czech_masonry import CzechMasonry
from gothic import face, pinnacle
from landmark_mesh import export
from masonry import silhouette_spire


SIZE = (61.735, 40.980)


def build(m, lod):
    a = CzechMasonry(m, lod, stone=(.288, .248, .196), roof=(.061, .069, .059))
    a.body(-28.8, 23, 3.0, 30.4, 19.5)
    a.body(-28.8, 23.5, 2.4, 13.5, 30.8)
    a.gable(-29.0, 23.6, 2.4, 14.0, 30.8, 44, mat=a.tile)
    a.apse(22.3, 2.6, 7.1, 14.4, 19.5, 27)
    a.apse(22.9, 2.4, 7.55, 7.0, 30.8, 43.6, bottom=17)
    a.body(9.1, 17.4, -15.8, 7.8, 15.0)
    a.gable(8.7, 17.7, -15.8, 7.9, 15.0, 19.3, mat=a.tile)
    for edge, side in ((-12.3, -1), (18.2, 1)):
        a.gable(-21.5, 21.8, (edge+2.4+side*6.7)*.5, 9.0, 19.5, 24.1,
                mat=a.tile)
    a.bays((-14.7, -7.6, 0, 7.2, 14.9, 20), (-12.3, 18.2), 6.75, 30.8,
           aisle=19.5, window=3.2, centre=2.4)
    for y, width, shoulder, apex in ((-6.65, 10.45, 51.5, 80),
                                     (12.0, 9.6, 51, 79)):
        x = -22.7
        a.stage(x, y, 12.1, width, a.base, 35, window=(21, 11, 1),
                bands=(7.4, 15.6, 30.3))
        a.stage(x, y, 10.7, width*.92, 35, shoulder, window=(37, 11.2, 2),
                bands=(45.8,))
        a.parapet(x, y, 10.75, width*.95, shoulder-.7, merlons=False)
        if lod == 2:
            silhouette_spire(m, x, y, shoulder, apex, width*.5, width*.28, a.roof)
        else:
            a.round_stage(x, y, [(shoulder, width*.57), (shoulder+4, width*.4),
                                 (apex-1.2, .2)], a.roof)
            a.cross(x, y, apex-1.2, 1.2)
        for dx in (-1, 1):
            for dy in (-1, 1):
                pinnacle(m, x+dx*4.4, y+dy*width*.43,
                         shoulder-1, 2.5, 12.8, a.roof, lod)
                pinnacle(m, x+dx*2.45, y+dy*width*.23,
                         shoulder+9.9, 1.39, 8, a.roof, lod)
    f = face(-28.9, 2.7, 0, -1, 0)
    a.window(f, 0, 14.7, 8.6, 19.8, lights=5, pane=a.blue)
    a.front(-29.06, 2.7, 13.8, 32, 47)


if __name__ == "__main__":
    export("prague-tyn", SIZE, build, grade=(-29, 2.7))
