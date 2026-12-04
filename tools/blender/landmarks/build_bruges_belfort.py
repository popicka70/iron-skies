"""Bruges belfry and the four medieval Halle ranges around their open court."""

import math
import sys
from pathlib import Path

sys.path.insert(0,str(Path(__file__).resolve().parent))
from batch4_masonry import Masonry
from gothic import face, pinnacle
from landmark_mesh import export, material
from masonry import pediment


SIZE = (14.18,14.37)  # The pinned ring is the belfry, not the Halle.


def build(m,lod):
    a = Masonry(m,lod,(.280,.233,.178),(.380,.317,.246),(.131,.098,.081),
                base=-8,brick=(.271,.158,.110))
    clock = material("Dark dial",(.054,.051,.041),.75)
    gilt = material("Muted gilding",(.533,.374,.145),.57,.45)
    for lo,hi,d,mat in ((a.base,26,13.89,a.brick),(25.9,48,13.55,a.brick),
                        (47.9,58.3,12.76,a.brick)):
        m.block(0,0,lo,d,d,hi-lo,mat,top=(d*.994,d*.994))
        m.block(0,0,hi-.38,d+.56,d+.56,.61,a.trim)
        for nx,ny in ((-1,0),(0,1),(1,0),(0,-1)):
            f = face(nx*d/2,ny*d/2,0,nx,ny)
            for u in (-3.82,0,3.82):
                a.window(f,u,(7 if lo<0 else lo+1.6),2.71,12.2 if hi<49 else 6.05,
                         pane=a.dark,lights=2)
            for u in (-6.22,-2.14,2.14,6.22):
                m.beam(f(u,max(3,lo),.17),f(u,hi-.34,.17),.47,a.trim)
    a.portal(face(-7.12,0,0,-1,0),0,4.77,9.3)
    for sx in (-1,1):
        for sy in (-1,1):
            x,y = sx*5.96,sy*5.96
            a.round_stage(x,y,[(43.5,1.08),(51.2,1.15),(58.9,1.23),
                               (60.13,1.39),(61.03,1.29)],a.trim,8)
            pinnacle(m,x,y,60.9,1.93,4.8,a.trim,lod)
    a.round_stage(0,0,[(57.9,6.66),(59.0,6.51),(60.1,5.6),(77.35,5.27),
                       (78.23,5.52),(79.8,5.47)],a.wall)
    for i in range(8):
        t = i*math.tau/8
        nx,ny = math.cos(t),math.sin(t)
        f = face(5.04*nx,5.04*ny,0,nx,ny)
        a.window(f,0,65.35,3.33,10.36,pane=a.dark)
        if lod < 2:
            for h in range(66,74,(1,2)[lod]):
                m.beam(f(-1.35,h,.14),f(1.35,h,.14),.21,a.brick)
        p = math.pi/8+t
        x,y = 5.52*math.cos(p),5.52*math.sin(p)
        m.beam((x,y,60),(x*.95,y*.95,79.8),.54,a.trim)
        pinnacle(m,x*.96,y*.96,79.6,1.15,3.4,a.trim,lod)
        if i%2 == 0:
            n = (28,16,12)[lod]
            pts = [f(1.72*math.cos(k*math.tau/n),62.78+1.72*math.sin(k*math.tau/n),.29)
                   for k in range(n)]
            m.add(pts,[tuple(range(n))],clock)
            for k in range(n):
                m.beam(pts[k],pts[(k+1)%n],.11,gilt)
                if lod == 0 and k%2 == 0:
                    u,z = math.cos(k*math.tau/n),math.sin(k*math.tau/n)
                    m.beam(f(1.33*u,62.78+1.33*z,.32),f(1.53*u,62.78+1.53*z,.32),.077,gilt)
            m.beam(f(0,62.78,.37),f(.74,63.85,.37),.091,gilt)
            m.beam(f(0,62.78,.37),f(-.51,63.31,.37),.13,gilt)
    a.round_stage(0,0,[(78.7,4.48),(80.5,3.1),(81.2,.3)],a.roof)

    # Markt front and enclosing Halle wings; no slab across the courtyard.
    wings = [
        (((-7.15,21.5),(-7.17,-22),(14.8,-22.77),(14.8,20.05)),11.3,19),
        (((12.9,-22.76),(78.2,-25.3),(74.45,-11.65),(13.9,-9.56)),10.8,17.9),
        (((67.6,16.65),(14.6,20.16),(14.5,6.64),(63,4.0)),10.8,17.7),
        (((78.2,-25.3),(68.32,16.6),(56.4,15.6),(59.7,-24.6)),10.7,17.1),
    ]
    for i,(corners,z,peak) in enumerate(wings):
        a.hip_range(corners,z,peak,mat=a.brick)
        for j,k in ((0,1),(2,3)):
            (x,y),(xx,yy) = corners[j],corners[k]
            d = math.hypot(xx-x,yy-y)
            nx,ny = (yy-y)/d,(x-xx)/d
            n = round(d/(4.1,5.3,6.8)[lod])
            for h in range(n):
                t = (h+.5)/n
                fx,fy = x+(xx-x)*t,y+(yy-y)*t
                if i == 0 and abs(fy)<7.1:
                    continue
                f = face(fx,fy,0,nx,ny)
                a.window(f,0,2.1,1.81,5.96,pane=a.dark)
                if lod == 0:
                    a.arch(f,0,8.79,.88,1.2)
    for y in (-18.8,18.52):
        f = face(-7.02,y,0,-1,0)
        pediment(m,f,3.26,11.1,5.82,a.brick,a.trim,.46)
        for level in range((5,4,3)[lod]):
            w = 5.8-level*1.04
            m.block(-6.91,y,11.2+level*1.19,.84,w,1.25,a.brick)
            m.block(-7.02,y,12.36+level*1.19,1.03,w+.24,.17,a.trim)


if __name__ == "__main__":
    export("bruges-belfort",SIZE,build,grade=(-7.4,0))
