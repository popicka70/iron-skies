"""Sint-Baafskathedraal: broad masonry west tower and radiating chevet."""

import sys
from pathlib import Path

sys.path.insert(0,str(Path(__file__).resolve().parent))
from batch5_masonry import Church
from gothic import face
from landmark_mesh import export


SIZE = (121.765,49.681)


def build(m,lod):
    a = Church(m,lod,(.24,.201,.16),(.33,.282,.229),(.089,.105,.099),base=-8)
    a.body(-57,38,0,32.4,18.7)
    a.body(-52,41,.25,17.4,33.5)
    a.gable(-53,42,.25,17.7,33.5,43.7)
    a.body(-13,10,0,46.6,19.8)
    a.body(-11,9,0,47,33)
    a.gable(-23.5,23.5,-1,20,33,43.4,cross=True)
    a.body(8,33,2.2,39,19.1)
    a.apse(37,.5,22.3,18.7,19.5,26.8)
    a.apse(40,.25,12.0,8.6,33.5,43.7,bottom=17)
    a.bays((-43,-36,-29,-22,-16,15,21,28,34),(-18.1,18.2),8.75,33.5,
           centre=.25,aisle=18.7)
    for y in (-23.5,23.5):
        a.front(y,-1,20,33,43.4,cross=True,rose=(23.2,4.5))
    a.flat_tower(-49.3,0,17,16.5,89)
    a.portal(face(-57.8,0,0,-1,0),0,6.3,11)


if __name__ == "__main__":
    export("ghent-st-bavo",SIZE,build,grade=(-58,0))
