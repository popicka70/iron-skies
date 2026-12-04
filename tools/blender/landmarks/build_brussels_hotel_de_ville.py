"""Brussels Town Hall: asymmetric Grand-Place wings and lantern of St Michael."""

import sys
from pathlib import Path

sys.path.insert(0,str(Path(__file__).resolve().parent))
from batch4_masonry import Masonry
from gothic import face, pinnacle
from landmark_mesh import export, material
from masonry import figure


SIZE = (10.02,10.16)  # The pinned landmark ring is the tower.


def build(m,lod):
    a = Masonry(m,lod,(.274,.239,.193),(.371,.329,.263),(.092,.112,.105),base=-9)
    gilt = material("Dull gilded copper",(.514,.373,.172),.61,.48)
    m.block(0,0,a.base,8.56,8.65,35.9-a.base,a.wall)
    for z,side,h in ((.05,9.45,1.3),(14.6,9.11,.7),(25.3,9.18,.7),
                     (32,9.47,.85),(35.2,9.85,1.05)):
        m.block(0,0,z,side,side,h,a.trim)
    for nx,ny in ((-1,0),(0,1),(1,0),(0,-1)):
        f = face(nx*4.29,ny*4.34,0,nx,ny)
        a.window(f,0,18.1,4.65,12.59,pane=a.dark)
        for u in (-3.14,3.14):
            a.window(f,u,9.2,1.45,6.72,pane=a.dark)
    a.portal(face(-4.4,0,0,-1,0),0,4.62,10.75)
    for sx in (-1,1):
        for sy in (-1,1):
            x,y = sx*4.24,sy*4.38
            m.block(x,y,a.base,1.26,1.29,36.3-a.base,a.trim,top=(1.03,1.04))
            pinnacle(m,x,y,35.8,1.43,10.25,a.trim,lod)
    a.round_stage(0,0,[(35.8,4.5),(37.1,4.53),(39.5,4.09)],a.trim)
    a.cage(0,0,[(39,4.13,.91),(46.7,4.04,.81),(54.8,3.94,.76),(60.9,3.89,.70),
                 (65.5,3.62,.65),(71.1,3.07,.58),(78.0,2.49,.51),
                 (85.6,1.6,.41),(91.0,.48,.33)])
    a.round_stage(0,0,[(90.7,.57),(92.3,.38),(92.95,.28)],a.metal)
    f = face(0,0,0,-1,0)
    figure(m,f,0,93,3,a.metal,lod)
    m.beam(f(-.91,94.25,0),f(.0,94.98,0),.45,gilt,sides=5,end_width=.19)
    m.beam(f(.94,94.25,0),f(.0,94.98,0),.45,gilt,sides=5,end_width=.19)
    m.beam(f(-.6,94.0,.19),f(-.97,95.84,.22),.095,gilt)

    for y1,y2 in ((-30.9,-3.3),(3.3,33.6)):
        w = y2-y1
        mid = (y1+y2)/2
        a.body(-3.85,12.45,mid,w,21.8)
        a.gable(y1-.18,y2+.18,4.30,16.7,21.8,33.2,cross=True,hips=1.35)
        for z in (5.95,12.01,18.15,21.43):
            m.block(-3.53,mid,z,.96,w+.28,.34,a.trim)
        n = round(w/3.3)
        for i in range(n):
            y = y1+w*(i+.5)/n
            f = face(-3.89,y,0,-1,0)
            a.window(f,0,1.08,2.46,4.62,pane=a.dark,lights=1)
            for z in (8,14.05):
                a.window(f,0,z,2.32,3.82,lights=2)
            if lod < 2:
                for z in (7.2,13.24,19.01):
                    a.window(f,1.32,z,.57,1.86,pane=a.dark,lights=1)
                    figure(m,f,1.32,z+.1,1.38,a.trim,lod,i,depth=.17)
            if i%(1,2,3)[lod] == 0:
                m.block(-.73,y,24.8,1.92,1.38,4.0,a.wall)
                a.window(face(-1.7,y,0,-1,0),0,25.9,1.05,1.82,lights=1)
                a.gable(-1.9,.61,y,1.65,28.28,30.18,hips=.17,rolls=False)
            if i%2 == 0:
                pinnacle(m,-3.97,y,21.8,.69,2.31,a.trim,lod)
    for y in (-30.65,33.4):
        a.round_stage(-2.87,y,[(a.base,2),(22.7,2),(25.4,1.79)],a.wall)
        a.round_stage(-2.87,y,[(25.31,1.99),(31.5,.18)],a.roof)
    for lo,hi,y,w in ((11.9,39.7,-23.6,15.1),(11.9,39,26.8,13.4),
                      (29.0,44.8,6.6,45.5)):
        a.body(lo,hi,y,w,17.6)
        if w<20:
            a.gable(lo,hi,y,w+.2,17.6,22.17,hips=1.4)
        else:
            a.gable(y-w/2,y+w/2,(lo+hi)/2,hi-lo+.21,17.6,22.0,cross=True,hips=1.4)
        for s in (-1,1):
            if w<20:
                for x in range(15,round(hi)-1,(3,6,9)[lod]):
                    a.arch(face(x,y+s*w/2,0,0,s),0,9.7,1.47,3.65,flat=True)
            else:
                for yy in range(-14,28,(3,6,9)[lod]):
                    a.arch(face(hi if s>0 else lo,yy,0,s,0),0,9.7,1.47,3.65,flat=True)


if __name__ == "__main__":
    export("brussels-hotel-de-ville",SIZE,build,grade=(-5.2,0))
