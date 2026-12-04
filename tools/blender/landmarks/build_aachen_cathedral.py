"""Aachener Dom: westwork, Carolingian double shell and Gothic choir."""

import math
import sys
from pathlib import Path

sys.path.insert(0,str(Path(__file__).resolve().parent))
from batch4_masonry import Masonry
from gothic import face, pinnacle
from landmark_mesh import export, material
from masonry import pediment


SIZE = (76.39,49.39)


def build(m,lod):
    a = Masonry(m,lod,(.215,.185,.151),(.325,.288,.233),(.092,.116,.107),
                base=-9,brick=(.260,.204,.161))
    west = material("Dark westwork stone",(.178,.159,.133),.92)
    broken = material("Dark wartime window void",(.036,.038,.034),.95,double_sided=True)
    cx,cy = -10.7,-.85
    phase = math.pi/16
    for r,z,top,n,mat,p in ((15.65,a.base,14,16,a.wall,phase),
                           (14.84,14,23.2,16,a.wall,phase),
                           (10.03,20,32.7,8,a.wall,math.pi/8)):
        a.round_stage(cx,cy,[(z,r),(top-.64,r),(top-.56,r+.28),(top,r+.28)],mat,n,p)
        if lod < 2:
            for h in (7.2,13.4,19.1):
                if z < h < top:
                    a.round_stage(cx,cy,[(h,r+.18),(h+.20,r+.18)],a.brick,n,p)
    for r,z,top,n,p in ((15.94,23.13,27.0,16,phase),(10.53,32.65,46.6,8,math.pi/8)):
        levels = [(z,r),(z+.38,r*.998),(z+(top-z)*.34,r*.76),
                  (z+(top-z)*.66,r*.45),(z+(top-z)*.88,r*.24),(top,.37)]
        if n == 16:
            levels = [(z,r),(top,9.79)]
        a.round_stage(cx,cy,levels,a.roof,n,p)
        for i in range(n):
            ang = p+math.tau*i/n
            u,v = math.cos(ang),math.sin(ang)
            for (h,rr),(hh,rrr) in zip(levels,levels[1:]):
                m.beam((cx+u*rr,cy+v*rr,h),(cx+u*rrr,cy+v*rrr,hh),.13,a.seam)
    a.round_stage(cx,cy,[(45.8,1.15),(47.9,.94),(48.65,.32)],a.metal)
    a.cross(cx,cy,48.65,1.6)
    for n,r,z,h in ((16,15.65,7,5.75),(16,14.84,15.7,5.78),(8,10.03,27.1,4.35)):
        for i in range(n):
            t = math.tau*i/n
            u,v = math.cos(t),math.sin(t)
            d = r*math.cos(math.pi/n)
            f = face(cx+d*u,cy+d*v,0,u,v)
            a.arch(f,0,z,2.52 if n == 16 else 1.91,h)
            if lod < 2:
                for shift in (-1.88,1.88):
                    m.beam(f(shift,z-.42,.18),f(shift,z+h+.34,.18),.27,a.trim)

    a.body(5.2,27.8,-1.03,17.1,27.5)
    a.gable(5,27.8,-1.03,17.52,27.3,36.9)
    a.apse(27.5,-1.03,8.85,8.55,27.5,36.9)
    for s in (-1,1):
        for i,x in enumerate((8.3,13.75,19.2,24.65)):
            f = face(x,-1.03+s*8.56,0,0,s)
            a.window(f,0,2.25,4.69,24.7,lights=5,pane=broken if i%2 else a.blue)
            bx,by = x+2.7,-1.03+s*9.39
            m.block(bx,by,a.base,1.26,2.13,28.5-a.base,a.wall,top=(.95,1.10))
            pinnacle(m,bx,by,27.65,1.24,4.6,a.trim,lod)
    for i in range(-2,3):
        t = i*.58
        nx,ny = math.cos(t),math.sin(t)
        f = face(27.5+8.78*nx,-1.03+8.48*ny,0,nx,ny)
        a.window(f,0,2.25,4.31,24.7,pane=a.blue if i%2 else broken,lights=5)
        t += .29
        x,y = 27.5+9.01*math.cos(t),-1.03+9.02*math.sin(t)
        m.block(x,y,a.base,1.35,1.35,28.1-a.base,a.trim,top=(.96,.97))
        pinnacle(m,x,y,27.9,1.12,3.8,a.trim,lod)

    # Distinct chapels project from the sixteen-sided outer shell.
    for x,y,r,n,z,p in ((-21.0,-17.3,7.2,6,17,math.pi/6),
                        (.8,-18.45,6.45,8,19.0,math.pi/8),
                        (.6,18.6,6.3,8,19.6,math.pi/8),
                        (-16.0,17.45,6.65,8,15.5,math.pi/8)):
        a.round_stage(x,y,[(a.base,r),(z,r),(z+.43,r+.25)],a.wall,n,p)
        a.round_stage(x,y,[(z+.42,r+.23),(z+6.6,.38)],a.roof,n,p)
        for i in range(n):
            t = p+math.tau*(i+.5)/n
            nx,ny = math.cos(t),math.sin(t)
            d = r*math.cos(math.pi/n)
            a.window(face(x+d*nx,y+d*ny,0,nx,ny),0,4.9,2.42,z-6.2)
    a.body(-37.8,-21.5,15.35,17.4,11.9)
    a.gable(-38.0,-21.45,15.35,17.62,11.9,17.8,hips=2.1)
    for x in (-34.8,-30.7,-26.6):
        a.arch(face(x,24.08,0,0,1),0,3.05,1.8,5.55)
    a.hip_range(((6,-17.35),(13.7,-19.05),(16,-14.55),(11.3,-9.6)),
                12.8,18.05)
    for x,y,nx,ny in ((9.5,-18.1,-.22,-.975),(14.8,-16.77,.89,-.455)):
        a.window(face(x,y,0,nx,ny),0,3.6,2.52,7.33)

    x,y = -28.35,-1.45
    for z,top,wx,wy in ((a.base,24.5,12,12.9),(24.4,39.3,10.0,10.45),
                       (39.0,48.65,8.95,9.2)):
        m.block(x,y,z,wx,wy,top-z,west,top=(wx*.95,wy*.95))
        m.block(x,y,top-.62,wx+.36,wy+.36,.54,a.trim)
        for nx,ny in ((-1,0),(0,1),(0,-1),(1,0)):
            f = face(x+nx*wx*.49,y+ny*wy*.49,0,nx,ny)
            for u in (-2.03,2.03):
                a.window(f,u,max(4.4,z+1.32),2.68,min(12,top-max(4.4,z+1.32)-1.2),pane=a.dark)
    f = face(x-6.1,y,0,-1,0)
    a.arch(f,0,0,3.6,6.5,pane=a.dark)
    pediment(m,f,4.49,8.5,3.2,west,a.trim,1.0)
    a.round_stage(x,y,[(48.0,4.97),(50.5,4.55),(55.4,3.5),(69.7,.26)],a.roof)
    for sx in (-1,1):
        for sy in (-1,1):
            pinnacle(m,x+sx*4.08,y+sy*4.08,47.9,1.17,7.4,a.trim,lod)
    a.cross(x,y,69.65,2.35)


if __name__ == "__main__":
    export("aachen-cathedral",SIZE,build,grade=(-34.7,-1.45))
