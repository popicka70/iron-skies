"""St Bartholomew's broad hall church and single tall northwest spire."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from czech_masonry import CzechMasonry
from gothic import face, pinnacle
from landmark_mesh import export
from masonry import silhouette_spire


SIZE = (64.090, 37.911)


def build(m, lod):
    a = CzechMasonry(m, lod, base=-5, stone=(.323, .277, .214), roof=(.067, .079, .067))
    a.body(-29.5, 21.1, 1.15, 26.9, 22.7)
    a.gable(-29.9, 21.2, 1.15, 27.6, 22.7, 40.0, hips=0)
    a.apse(20.9, 1.45, 9.55, 7.1, 22.7, 39.8)
    a.body(-12.8, -2.5, 15.9, 5.6, 16.8)
    a.gable(-13.2, -2.4, 15.9, 5.9, 16.8, 21.5)
    a.body(-10.4, -4.8, -14.3, 7.8, 14.7)
    a.gable(-10.8, -4.7, -14.3, 8.1, 14.7, 20.1, mat=a.tile, hips=2.3)
    for edge, side in ((-12.3,-1),(14.6,1)):
        for x in (-24, -17.4, -11, -4.4, 2.7, 9.4, 16.0):
            a.window(face(x, edge, 0, 0, side), 0, 5.15, 3.5, 15.3, lights=4, pane=a.blue)
            pier = x+3.25
            m.block(pier, edge+side*.9, a.base, 1.45, 2.9, 23.5-a.base, a.wall,
                    top=(.91, 1.54))
            pinnacle(m, pier, edge+side*.9, 22.4, 1.0, 3.9, a.trim, lod)
    a.front(-29.7, 1.1, 14.3, 22.7, 40, rose=(19.1, 3.5))
    x, y = -23.75, 8.2
    a.stage(x, y, 11.55, 12.4, a.base, 38.8, window=(20, 13.0, 1),
            bands=(8, 19.1, 30.9))
    a.stage(x, y, 10.55, 11.2, 38.8, 58.5, window=(44, 10.9, 2),
            bands=(40.4, 55.7))
    a.parapet(x, y, 11.1, 11.6, 57.9, merlons=False)
    for dx in (-4.65, 4.65):
        for dy in (-4.8, 4.8):
            pinnacle(m, x+dx, y+dy, 56.3, 1.9, 10.4, a.trim, lod)
    if lod == 2:
        silhouette_spire(m, x, y, 58.5, 102.26, 5.1, 2.42, a.roof)
    else:
        a.round_stage(x, y, [(58.5, 5.45), (66, 4.2), (100.66, .14)], a.roof)
        a.cross(x, y, 100.66, 1.6)


if __name__ == "__main__":
    export("plzen-st-bartholomew", SIZE, build, grade=(-29.7, 0))
