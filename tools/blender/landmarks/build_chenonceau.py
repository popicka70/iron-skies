"""Chenonceau's forecourt, corner turrets and open five-arch gallery."""

import math
import sys
from pathlib import Path

sys.path.insert(0,str(Path(__file__).resolve().parent))
from batch5_masonry import Church
from gothic import face
from landmark_mesh import export
from masonry import pediment


SIZE = (92.744,35.052)
GRADE = (-46,-6)


def build(m,lod):
    a = Church(m,lod,(.362,.298,.212),(.425,.369,.289),(.076,.092,.096),base=-9)
    a.body(-44.4,-20.4,-3.14,25.9,13.3)
    a.gable(-45,-20,-3.14,26.8,13.2,21.6,hips=2.65)
    a.hip_range([(-28,8),(-22,8),(-21.0,12.5),(-25,17)],14,21.7)
    for x,y,r in ((-42.8,-14.5,2.7),(-20.8,-14.3,2.95),
                  (-42.6,12.0,3.8),(-22.8,7.15,2.6)):
        a.round_stage(x,y,[(a.base,r),(11.5,r),(14.6,r*.92)],a.wall,
                      (24,16,10)[lod])
        a.round_stage(x,y,[(14.3,r*1.04),(15.5,r*.91),(21,r*.125)],a.roof,
                      (24,16,10)[lod])
        a.cross(x,y,20.8,.85)
    for side in (-1,1):
        y = -3.14+side*13
        for x in (-37,-32,-27):
            f = face(x,y,0,0,side)
            for z in (4.4,8.35):
                a.arch(f,0,z,2.05,3,flat=True)
            a.arch(f,0,13.1,1.67,2.55,flat=True)
            pediment(m,f,1.35,15.93,1.5,a.wall,a.trim,.42)
    f = face(-44.45,-3,0,-1,0)
    a.arch(f,0,.4,4.0,6.4,pane=a.dark)
    a.arch(f,0,8.55,2.4,3.65,flat=True)
    a.body(-52,-43,-4.2,9.3,.5,bottom=-7)
    a.round_stage(-55,-15.0,[(a.base,4.75),(10.4,4.75),(12,5),
                             (13.5,4.5)],a.wall,(28,16,10)[lod])
    a.round_stage(-55,-15,[(13.5,4.7),(18,3),(20.8,.66),(22.4,.11)],
                  a.roof,(28,16,10)[lod])
    for nx,ny in ((0,-1),(-1,0),(1,0),(0,1)):
        f = face(-55+nx*4.77,-15+ny*4.77,0,nx,ny)
        a.arch(f,0,5.2,1.5,2.75,flat=True)
    a.cross(-55,-15,22.3,.85)

    start = len(m.verts)
    a.body(-16,46.6,0,7.9,13,bottom=4.95)
    a.gable(-16,46.6,0,8.3,13,17.7,hips=1.6)
    for i in range(6):
        x = -14.9+i*11.4
        m.block(x,0,-8,2.41,8.45,13.1,a.wall)
        for s in (-1,1):
            a.round_stage(x,s*4.03,[(-8,1.83),(2.5,1.83),(5.14,1.18)],
                          a.wall,(12,8,6)[lod],math.pi/6)
        if i < 5:
            a.barrel(0,x+5.7,7.94,9.03,.22,4.0,5.13,cross=True)
    m.block(44.3,0,-8,5.0,8.45,13.08,a.wall)
    for side in (-1,1):
        for j in range(17):
            x = -12.8+j*3.47
            f = face(x,side*3.96,0,0,side)
            a.arch(f,0,6.21,1.59,2.56,flat=True)
            a.arch(f,0,10.36,1.43,1.86,flat=True)
            if j%2 == 0:
                a.arch(f,0,13.03,1.36,1.94)
                pediment(m,f,1.14,15.22,1.05,a.wall,a.trim,.36)
    for i in range(start,len(m.verts)):
        x,y,z = m.verts[i]
        m.verts[i] = (x,y-5.8+x*.084,z)


if __name__ == "__main__":
    export("chenonceau",SIZE,build,grade=GRADE)
