"""Sint-Niklaaskerk, Scheldt Gothic crossing tower west of the Belfort."""

import sys
from pathlib import Path

sys.path.insert(0,str(Path(__file__).resolve().parent))
from batch5_masonry import Church
from gothic import face, pinnacle
from landmark_mesh import export


SIZE = (92.363,33.709)


def build(m,lod):
    a = Church(m,lod,(.213,.217,.205),(.287,.286,.260),(.070,.086,.084),base=-7)
    a.body(-44,28,-.35,28.1,16.4)
    a.body(-43,30,-.3,13.3,24.2)
    a.gable(-44,30,-.3,13.6,24.2,34.3)
    a.apse(28,-.8,16.4,12.5,16.4,22.3)
    a.apse(28,-.3,10.1,6.7,24.2,34.3,bottom=14)
    a.bays((-36,-30,-24,-18,-12,7,13,19,25),(-14.35,14.9),6.65,24.2,
           centre=-.3,aisle=16.4,window=2.65)
    a.front(-43,-.3,13.3,24.2,34.3,rose=(17.2,3.0))
    a.stage(-4,-.3,13.5,13.5,27,51.3,window=(35,13.8,2),bands=(31,42))
    a.parapet(-4,-.3,14.1,14.1,50.2)
    for x in (-10.2,2.2):
        for y in (-6.5,5.9):
            pinnacle(m,x,y,49.7,2.1,9.6,a.trim,lod)
    a.round_stage(-4,-.3,[(51,6.1),(54,4.85),(61,.3)],a.roof)
    for y in (-10.5,10.5):
        a.round_stage(-38,y,[(a.base,2),(24,1.8)],a.wall,6)
        pinnacle(m,-38,y,23.7,2.9,8.8,a.roof,lod)


if __name__ == "__main__":
    export("ghent-st-nicholas",SIZE,build,grade=(-43,0))
