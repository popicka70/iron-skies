"""The roofless Norman keep and surviving curtain above the Medway."""

import math
import sys
from pathlib import Path

sys.path.insert(0,str(Path(__file__).resolve().parent))
from batch5_masonry import Church
from gothic import face
from landmark_mesh import export, material


SIZE = (162.588,127.267)
GRADE = (-58.64,32.84)


def keep(a):
    m = a.m
    flint = material("Exposed rubble core",(.184,.173,.147),.97)
    for sign in (-1,1):
        for cross in (False,True):
            def block(u,v,z,w,d,h,stone):
                x,y = (v,u) if cross else (u,v)
                m.block(x,y,z,d if cross else w,w if cross else d,h,stone)

            height = 24.7 if sign == -1 else 26.1
            block(0,sign*10,a.base,20.2,3.3,14-a.base,a.wall)
            for u,w in ((-7.3,5.6),(0,5.1),(7.3,5.6)):
                block(u,sign*10,14,w,3.3,6.3,a.wall)
            if cross:
                for u in (-3.81,3.81):
                    a.barrel(sign*10,u,3.3,2.1,18.3,1.4,20.31)
            else:
                for u in (-3.81,3.81):
                    a.barrel(sign*10,u,3.3,2.1,18.3,1.4,20.31,cross=True)
            block(0,sign*10,20.31,20.2,3.3,height-20.31,a.wall)
            block(0,sign*10,height-.28,20.2,3.3,.31,flint)
            axis = (sign,0) if cross else (0,sign)
            for u in (-6.2,0,6.2):
                f = face(sign*11.66 if cross else 0,0 if cross else sign*11.66,0,*axis)
                a.arch(f,u,8.8,1.7,3.8,pane=a.dark)
            if a.lod < 2:
                for j,u in enumerate((-8.6,-6.45,-4.3,-2.15,0,2.15,4.3,6.45,8.6)):
                    if (j+sign+cross)%5 != 0:
                        block(u,sign*11.25,height,1.19,.82,.65+j%3*.16,a.wall)
    for x,y,t in ((-9.15,-10,32.3),(-9.15,10,33.3),(9.15,10,34),(9.15,-10,32)):
        round_corner = x > 0 and y < 0
        if round_corner:
            a.round_stage(x,y,[(a.base,2.63),(22,2.63),(t-1.6,2.28)],a.wall,12)
            a.round_stage(x,y,[(t-1.6,2.55),(t,2.55)],a.trim,12)
        else:
            a.stage(x,y,4.35,4.35,a.base,t-1.5,window=(25,4,1),
                    bands=(7,16.3,24),corners=False)
            a.parapet(x,y,4.53,4.53,t-1.5)
    a.body(-11,-7.2,-4.5,9.1,14.4,mat=flint)
    a.arch(face(-11.0,-4.5,0,-1,0),0,3.9,2.3,4.9,pane=a.dark)


def build(m,lod):
    a = Church(m,lod,(.259,.234,.186),(.316,.292,.239),(.106,.117,.109),base=-10)
    keep(a)
    c,s = math.cos(.206),math.sin(.206)
    m.verts[:] = [(GRADE[0]+x*c-y*s,GRADE[1]+x*s+y*c,z) for x,y,z in m.verts]
    a.precinct_wall([(-73.6,-34,3),(-76,-16,4.5),(-76,1,6.5),
                     (-77,43,9),(-79,49,10.3),(-74,50,9.5),(-57,54,9),
                     (-24,61.5,5.1),(-7,57,4.2),(3,50,2.8),(24,30,1),
                     (40,9,1.7),(54,-13,1.5),(68.5,-36,1.2),(76,-49,2.0)],
                    bottom=-15,width=1.9)
    a.precinct_wall([(-73,-34,3),(-72,-40,4.2),(-67,-42,2.8),(-54,-61,1.6)],
                    bottom=-12,width=1.5)
    for x,y,z in ((-78,48,10.3),(-73,-39,6.7),(73,-43,3.5),(75,-54,2.7)):
        a.round_stage(x,y,[(-14,2.65),(z-.57,2.55),(z,2.75)],a.wall,8)


if __name__ == "__main__":
    export("rochester-castle",SIZE,build,grade=GRADE)
