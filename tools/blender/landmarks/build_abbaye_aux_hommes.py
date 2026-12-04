"""Saint-Étienne de Caen, its cloister and the attached conventual ranges."""

import math
import sys
from pathlib import Path

sys.path.insert(0,str(Path(__file__).resolve().parent))
from batch4_masonry import Masonry
from gothic import face, pinnacle
from landmark_mesh import export, material
from masonry import pediment


SIZE = (109.97,41.64)


def build(m,lod):
    a = Masonry(m,lod,(.361,.315,.249),(.469,.418,.334),(.085,.102,.098),base=-13)
    darkstone = material("Weathered recess stone",(.285,.266,.217),.96)
    a.body(-54.6,34,-.4,26.8,13.25)
    a.body(-50.7,36,-.25,12.85,23.4)
    a.gable(-52,36,-.25,13.15,23.35,29.3)
    a.apse(34.15,-.15,20.72,17.14,13.1,17.5)
    a.apse(31.5,-.15,13.72,7.39,23.39,29.3,bottom=12)
    for s in (-1,1):
        a.gable(-47,33,-.25+s*9.98,7.04,13.23,17.85)
        for x in (-44,-37,-30,-23,-16,-9,-2,19,24.5,30.7):
            a.arch(face(x,-.25+s*6.43,0,0,s),0,17.15,2.52,4.76)
            a.arch(face(x,-.4+s*13.4,0,0,s),0,5.75,2.12,4.97)
            if x>16:
                a.flyers((x+1.6,s*6.75),(x+1.6,s*17.65),17,h1=18.2,h2=22.3,width=1.46)
            else:
                m.block(x+3.1,-.4+s*13.4,a.base,1.05,1.2,15-a.base,a.wall,top=(.72,.69))
        y = 18.34*s
        f = face(10,y,0,0,s)
        a.arch(f,0,10.2,3.8,8.5)
        pediment(m,f,7.45,22.95,6.35,a.wall,a.trim,.46)
        for x in (3.3,17):
            m.block(x,y+s*1.1,a.base,2.15,2.34,25-a.base,a.wall,top=(1.34,1.41))
            pinnacle(m,x,y+s*1.1,24.5,1.09,3.8,a.trim,lod)
    a.body(2.6,17.45,-.02,36.64,23.03)
    a.gable(-18.38,18.38,10.02,15.1,23.03,29.3,cross=True)
    for i in range(-2,3):
        t = i*.58
        nx,ny = math.cos(t),math.sin(t)
        a.arch(face(34.15+20.65*nx,-.15+17.04*ny,0,nx,ny),0,4.9,1.75,6.67)
        a.window(face(31.5+13.66*nx,-.15+7.35*ny,0,nx,ny),0,17.1,2.05,5.25)
    a.round_stage(9.8,-.25,[(24.4,4.22),(35.5,4.13),(36,4.22)],a.wall,8)
    a.round_stage(9.8,-.25,[(36,4.34),(37.4,3.04),(43.3,.24)],a.roof)
    a.cross(9.8,-.25,43.25,1.11)

    a.body(-54.9,-46.0,-.52,27.56,35.9)
    front = face(-54.95,-.52,0,-1,0)
    for u in (-8.98,0,8.98):
        a.arch(front,u,0,3.06 if u else 4.62,6.61,pane=a.dark)
        for z,h in ((10.8,5.52),(20,6.17),(28.92,4.47)):
            a.arch(front,u,z,2.52 if u else 3.42,h)
    pediment(m,front,4.42,35.7,4.05,a.wall,a.trim,.46)
    for u in (-12.7,-4.59,4.59,12.7):
        xx,yy,_ = front(u,0,.51)
        m.block(xx,yy,a.base,1.44,1.28,37-a.base,darkstone,top=(1.10,1.04))
    for z in (8.7,17.9,26.94,35.55):
        m.block(-54.43,-.52,z,1.95,27.79,.30,a.trim)
    for y,top in ((-9.17,80.0),(7.98,82.0)):
        x = -50.29
        for h,h2,d in ((32.75,43.2,8.79),(43,51.58,8.48)):
            m.block(x,y,h,d,d,h2-h,a.wall,top=(d*.985,d*.985))
            m.block(x,y,h2-.44,d+.28,d+.28,.5,a.trim)
            for nx,ny in ((-1,0),(0,1),(1,0),(0,-1)):
                f = face(x+nx*d/2,y+ny*d/2,0,nx,ny)
                for u in (-1.71,1.71):
                    a.arch(f,u,h+1.13,2.16,h2-h-2.37,pane=a.dark)
        a.round_stage(x,y,[(51.41,4.78),(55.0,4.37),(61.8,3.27),
                            (top-2.7,.35),(top-2.14,.28)],a.wall)
        for sx in (-1,1):
            for sy in (-1,1):
                pinnacle(m,x+sx*3.67,y+sy*3.67,50.9,1.72,9.45,a.trim,lod)
        for i in range(8):
            t = math.pi/8+i*math.tau/8
            u,v = math.cos(t),math.sin(t)
            if lod < 2:
                for j in range((8,4)[lod]):
                    q = j/(8,4)[lod]
                    r,z = 3.33*(1-q)+.18,59.7+(top-62.4)*q
                    m.beam((x+u*r,y+v*r,z),(x+u*(r+.18),y+v*(r+.18),z+.61),
                           .22,a.trim,sides=6,end_width=.08)
        a.cross(x,y,top-2.15,2.15)

    # The low cloister galleries and the taller convent enclose two open courts.
    for x1,x2,y,w,h,peak,cross in (
            (-43,-38.5,-37.9,48,5.25,8.35,True),(-39,1,-59.2,5.25,5.25,8.4,False),
            (-1,3.8,-37.8,47,5.25,8.4,True),(-39,1,-16.3,5.25,5.25,8.3,False),
            (-54.5,-42.5,-68.5,107.3,15.1,23.5,True),
            (2.5,15.2,-70.9,100.8,16.0,24.5,True),
            (-43.8,4.4,-69.43,14.4,15.6,22.95,False),
            (-43,15.65,-116.6,11.44,15.65,23.15,False)):
        a.body(x1,x2,y,w,h)
        if cross:
            a.gable(y-w/2,y+w/2,(x1+x2)/2,x2-x1+.27,h,peak,cross=True,hips=1.75)
            for i in range(1,int(w/3.6)):
                yy = y-w/2+i*3.6
                for x,nx in ((x1,-1),(x2,1)):
                    f = face(x,yy,0,nx,0)
                    for z in ((1.05,) if h<6 else (2.1,7.05,11.85)):
                        a.arch(f,0,z,1.72,3.05,flat=z>3)
        else:
            a.gable(x1,x2,y,w+.28,h,peak,hips=1.6)
            for x in range(round(x1+3),round(x2-2),(4,5,7)[lod]):
                for s in (-1,1):
                    f = face(x,y+s*w/2,0,0,s)
                    for z in ((1.05,) if h<6 else (2.12,7.05,11.85)):
                        a.arch(f,0,z,1.66,3.03,flat=z>3)
    for y in (-40,-65,-92,-116):
        for x in (-49.1,9.18):
            m.block(x,y,21,1.28,1.41,5.25,a.wall)
            m.block(x,y,25.89,1.55,1.64,.52,a.trim)


if __name__ == "__main__":
    export("abbaye-aux-hommes",SIZE,build,grade=(-55.45,-.52))
