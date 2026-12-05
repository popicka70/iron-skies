"""Vysehrad's Gothic Revival basilica and the riverward bastion just below it."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from czech_masonry import CzechMasonry
from gothic import face, pinnacle
from landmark_mesh import export, material


SIZE = (57.196, 31.098)
GRADE = (-26, -1)


def build(m, lod):
    a = CzechMasonry(m, lod, base=-9, stone=(.306, .246, .187))
    a.body(-26.8, 16.2, -1.0, 28.6, 16.0)
    a.body(-26.2, 19.5, -1.0, 13.8, 25.0)
    a.gable(-26.5, 19.1, -1, 14.5, 25, 32, mat=a.tile)
    a.apse(18.3, -1.2, 9.6, 5.5, 25, 32, bottom=-6)
    a.body(12.0, 20.8, 8.8, 8.9, 12.3)
    a.gable(12.0, 20.9, 8.8, 9.4, 12.3, 17.4, mat=a.tile)
    for y in (-10.4, 8.6):
        a.spired_tower(-22.3, y, 9.3, 9.0, 35.7, 58.0)
    a.front(-26.95, -1, 10.1, 24, 34, rose=(18.3, 2.12))
    a.bays((-13.7, -5.8, 2.8, 11.2), (-15.4, 13.2), 6.9, 25,
           aisle=16, window=2.9, centre=-1.0)
    for side in (-1, 1):
        a.gable(-16, 14.8, -1+side*10.7, 7.7, 16, 20.1, mat=a.tile)
        f = face(-27.0, -1+side*8.6, 0, -1, 0)
        a.portal(f, 0, 2.6, 5.2)
        pinnacle(m, 18, side*7.4, 23, 1.2, 5.2, a.trim, lod)

    # The ground does the bulk of the cliff; this is only its masonry facing.
    a.wall = material("Vysehrad brick rampart", (.28, .14, .081), .96)
    a.precinct_wall([(-88,-55,-9), (-85,-37,-7.3), (-76,-32,-6.0),
                     (-68,-22,-4.8), (-76,-7,-4), (-69,2,-4.7),
                     (-87,48,-5.1), (-79,51,-4.8), (-85,84,-7.8)],
                    bottom=-27, width=2.1)


if __name__ == "__main__":
    export("vysehrad-basilica", SIZE, build, grade=GRADE)
