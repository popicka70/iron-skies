"""Rochester Cathedral, with its Norman westwork and 1904 central spire."""

import sys
from pathlib import Path

sys.path.insert(0,str(Path(__file__).resolve().parent))
from batch5_masonry import Church
from gothic import face, pinnacle
from landmark_mesh import export
from masonry import silhouette_spire


SIZE = (103.722,43.444)
GRADE = (-51,2)


def build(m,lod):
    a = Church(m,lod,(.242,.223,.181),(.336,.308,.249),(.071,.087,.086),base=-10)
    a.body(-51,-1,1,21.4,12.6)
    a.body(-49.8,34,1,11.5,21)
    a.gable(-50,35,1,11.7,21,30.1)
    a.body(-10,16,-.6,34.8,13.4)
    a.body(-10,11,-.5,35,20.8)
    a.gable(-17.7,17,0.5,21,20.8,29.8,cross=True)
    a.body(8,33,.2,25.6,14.8)
    a.body(30,49,-6.7,14.6,18.2)
    a.gable(30,50,-6.7,14.8,18.2,26.1)
    a.hip_range([(-26,-19.7),(50,-21.5),(50,-13),(-25,-11)],8.3,13.2)
    a.bays((-43,-37,-31,-25,-19,-13,17,23,29),(-9.65,11.65),5.75,21,
           centre=1,aisle=12.6,window=2.7,sill=3.4)
    for y in (-17.9,17):
        a.front(y,.5,20.6,20.8,29.8,cross=True,rose=(17.2,3.05))
    f = face(-51.05,1,0,-1,0)
    for i in range((5,3,2)[lod]):
        g = lambda u,z,p: f(u,z,p+.184*i)
        a.arch(g,0,.1,4.15+.72*i,6.8+.49*i,pane=a.dark)
    a.window(f,0,12.5,5.5,7.15,lights=4)
    for y in (-8.4,10.7):
        a.round_stage(-48,y,[(a.base,1.83),(23.1,1.8)],a.trim,8)
        pinnacle(m,-48,y,23,2.8,6.3,a.trim,lod)
    a.stage(-1,1,11.5,11.5,24,39.6,window=(30,7.4,2),bands=(28.3,37.8))
    for dx in (-5.15,5.15):
        for dy in (-5.15,5.15):
            pinnacle(m,-1+dx,1+dy,38.5,1.47,5,a.trim,lod)
    if lod == 2:
        silhouette_spire(m,-1,1,39,50,4.3,2.09,a.roof)
    else:
        a.round_stage(-1,1,[(39,4.49),(42,3.5),(49.3,.18)],a.roof)
        a.cross(-1,1,49.3,.7)


if __name__ == "__main__":
    export("rochester-cathedral",SIZE,build,grade=GRADE)
