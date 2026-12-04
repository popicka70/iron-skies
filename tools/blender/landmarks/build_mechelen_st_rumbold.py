"""Sint-Romboutskathedraal and its broad unfinished western tower."""

import sys
from pathlib import Path

sys.path.insert(0,str(Path(__file__).resolve().parent))
from batch5_masonry import Church
from gothic import face
from landmark_mesh import export


SIZE = (116.38,53.523)


def build(m,lod):
    a = Church(m,lod,(.237,.216,.186),(.331,.299,.258),(.080,.100,.092),base=-8)
    a.body(-40,37,.1,28,18.6)
    a.body(-41,38,.25,15.4,30.3)
    a.gable(-42,39,.25,15.7,30.3,42.8)
    a.body(3,37,-.3,48,19.3)
    a.apse(35.5,.4,21.5,23,19.3,26)
    a.apse(37,.25,11.5,7.7,30.3,42.8,bottom=16)
    a.body(-3,14,0,49,21.4)
    a.body(0,13,0,50,31)
    a.gable(-25,25,6.5,13.2,31,43,cross=True)
    a.bays((-34,-28,-22,-16,-10),(-13.95,14.1),7.8,30.3,centre=.25,
           aisle=18.6,window=2.95)
    a.bays((16,22,28,34),(-24.4,23.5),7.8,30.3,centre=.25,aisle=19.3,window=3.45)
    for y in (-25,25):
        a.front(y,6.5,13.2,31,43,cross=True,rose=(23.5,3.9))
    a.hip_range([(-36.5,13),(-4,13),(-4,20.2),(-36.5,21.2)],13,17)
    a.flat_tower(-46.7,-.9,21.7,22.8,97)
    a.portal(face(-57.6,-.9,0,-1,0),0,7.2,12.6)


if __name__ == "__main__":
    export("mechelen-st-rumbold",SIZE,build,grade=(-58,0))
