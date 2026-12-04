"""Laon's five towers, square chevet and episcopal close."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from batch5_masonry import Church
from gothic import face
from landmark_mesh import export


SIZE = (121.953, 64.542)
GRADE = (-61, 0)


def ox(m, x, y, z, mat):
    m.block(x+.15,y,z+.45,1.25,.48,.66,mat,top=(1.34,.42))
    for u in (-.36,.62):
        for v in (-.17,.17):
            m.beam((x+u,y+v,z),(x+u,y+v,z+.55),.14,mat,sides=5)
    m.beam((x-.30,y,z+.78),(x-.83,y,z+.94),.40,mat,sides=6,end_width=.30)
    for s in (-1,1):
        m.beam((x-.76,y+s*.12,z+1),(x-.92,y+s*.40,z+1.31),.105,mat,
               sides=5,end_width=.042)


def tower(a, x, y, w, d, top, *, west=False):
    m = a.m
    a.stage(x,y,w,d,a.base,32,window=(16,11,1),bands=(2,12,22))
    a.stage(x,y,w*.91,d*.92,32,44,window=(33.2,9.3,2),bands=(38.6,))
    a.round_stage(x,y,[(43.4,w*.42),(top-1.3,w*.38)],a.wall)
    a.round_stage(x,y,[(top-1.3,w*.43),(top,w*.43)],a.trim)
    for i in (-1,1):
        for j in (-1,1):
            xx, yy = x+i*w*.34, y+j*d*.34
            a.cage(xx,yy,[(42,1.43,.44),(top-3,1.33,.40)],
                   n=4,phase=0,brace=False)
            a.round_stage(xx,yy,[(top-3,1.54),(top-.4,.89),(top,.32)],a.trim,4,0)
            if west and a.lod < 2:
                ox(m,xx-.89,yy,top-7.5,a.trim)


def build(m, lod):
    a = Church(m,lod,(.235,.208,.169),(.305,.269,.216),(.081,.095,.095),base=-9)
    a.body(-59,56,.15,30.5,17.4)
    a.body(-59,59,.05,14.4,29.3)
    a.gable(-59,59,.05,14.7,29.2,36.1)
    for s in (-1,1):
        a.gable(-53,57,s*10.99,8.35,17.4,22.0)
    a.bays((-38,-33,-28,-23,-18,32,38,44,50),(-15.1,15.4),7.2,29.3,
           aisle=17.4,window=2.65)

    a.body(-9,22,.15,57.4,18.3)
    a.body(-6,13,.1,58,28.6)
    a.gable(-29,29,3.5,19,28.5,36,cross=True)
    for y in (-29,29):
        a.front(y,3.5,19,28.5,36,cross=True,rose=(22.4,4.0))
    for y, top in ((22.5,56),(-22.5,60.5)):
        tower(a, 16.4,y,11.3,13.2,top)
    a.stage(3.5,0,13.8,13.8,33,41.1,window=(35.1,4.9,2),corners=False)
    a.parapet(3.5,0,14.1,14.1,40.5,merlons=False)
    a.gable(-3.3,10.3,0,13.6,41.1,42,hips=2.9)

    a.body(-61,-48,0,27.1,29)
    for y in (-8.4,8.4):
        tower(a,-54.4,y,12.5,10.6,56,west=True)
    f = face(-61,0,0,-1,0)
    for u in (-8.1,0,8.1):
        a.portal(f,u,5.3,9.6 if u==0 else 8.3)
    a.rose(f,0,23.5,4.35)
    a.body(51.5,58.4,-.1,33.2,17.6)
    east = face(59,0,0,1,0)
    for u in (-4.2,0,4.2):
        a.window(east,u,11,3.15,10.8,lights=2)
    a.rose(east,0,25.8,4.1)

    a.hip_range([(-44,-25),(-32,-25),(-32,-14.5),(-44,-14.5)],16.4,21.4)
    a.hip_range([(-27,-27),(-12,-27),(-12,-15),(-27,-15)],11.4,15.2)
    a.precinct_wall([(-48,37,3),(-24,43,3.7),(1,47,3),(24,49,1.6),
                     (44,48,1),(66,41,1),(69,31,2)])


if __name__ == "__main__":
    export("laon-cathedral",SIZE,build,grade=GRADE)
