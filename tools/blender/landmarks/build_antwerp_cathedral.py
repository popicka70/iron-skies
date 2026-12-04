"""Antwerp Cathedral: asymmetrical Brabantine westwork and baroque lantern."""

import math
import sys
from pathlib import Path

sys.path.insert(0,str(Path(__file__).resolve().parent))
from batch4_masonry import Masonry
from gothic import face, pinnacle
from landmark_mesh import export, material
from masonry import pediment, silhouette_spire


SIZE = (125.62,76.99)


def build(m,lod):
    a = Masonry(m,lod,(.258,.224,.182),(.360,.320,.259),(.094,.108,.098),base=-9)
    chalk = material("Exposed tower limestone",(.351,.309,.251),.92)
    y = -1.05
    a.body(-58.15,44.9,-1.69,54.8,17.6)
    a.body(-51.5,41.9,-17.6,34.8,20.2)
    a.body(-21,45,17.0,22.0,17.9)
    a.body(-56.2,48,y,16.9,32.1)
    a.apse(45,y,17.2,16.8,17.6,22.3)
    a.apse(46.3,y,10.5,8.49,32,41.5,bottom=15)
    a.gable(-56.1,46.5,y,17.18,32,41.5)
    for s in (-1,1):
        for k in (1,2,3):
            edge = y+s*(8.4+7.13*k)
            offset = y+s*(8.4+7.13*(k-.5))
            z = (24.35,19.0,16.75)[k-1]
            a.body(-52.5,43.2,offset,7.4,z)
            a.gable(-52.65,43.37,offset,7.68,z,z+3.19,hips=1.5)
            for x in (-48,-40,-32,-24,-16,-8,28,36,41):
                a.window(face(x,edge+s*.18,0,0,s),0,
                         (12.3,5,3.1)[k-1],(3.17,4.12,3.84)[k-1],
                         (10.4,11.65,10.98)[k-1])
                bx = x+3.4
                m.block(bx,edge+s*.5,a.base,1.23,1.58,z+1.15-a.base,a.wall,top=(.82,.91))
                if k < 3 or lod < 2:
                    pinnacle(m,bx,edge+s*.71,z+1.15,1.05,3.4,a.trim,lod)
        for x in (-49,-41,-33,-25,-17,-9,27,34,41):
            a.window(face(x,y+s*8.47,0,0,s),0,25.7,4.1,5.79,pane=a.blue)
            a.flyers((x+3.2,y+s*8.4),(x+3.2,y+s*18.15),24.8,
                     h1=27.2,h2=31.7,width=1.56)
    a.gable(-51,-20,-31.2,8.3,17.0,21.2,hips=1.1)
    a.gable(-20,17,-32.8,6.2,17.4,20.2,hips=1.3)

    for i in range(-3,4):
        t = i*.38
        nx,ny = math.cos(t),math.sin(t)
        a.window(face(45+17.15*nx,y+16.76*ny,0,nx,ny),0,4.4,2.67,10.9)
        a.window(face(46.3+10.47*nx,y+8.47*ny,0,nx,ny),0,23.3,2.49,7.52)
        a.flyers((46+10.4*nx,y+8.3*ny),(45+16.7*nx,y+16.4*ny),22.2,
                 h1=27.1,h2=31.3,width=1.31)

    a.body(5.2,19.3,.05,73.75,20.2)
    a.body(6.6,17.95,.25,69.1,32)
    a.gable(-34.3,34.82,12.3,11.75,32,41.5,cross=True)
    for s,by in ((-1,-34.42),(1,34.94)):
        f = face(12.3,by,0,0,s)
        a.portal(f,0,6.13,12.7)
        a.window(f,0,14.2,7.44,15.45,pane=a.blue,lights=5)
        pediment(m,f,5.72,31.9,9.44,a.wall,a.trim,.64)
        for x in (6.2,18.4):
            m.block(x,by+s*1.41,a.base,1.94,2.91,34.5-a.base,a.wall,top=(1.03,1.54))
            pinnacle(m,x,by+s*1.41,34.4,1.61,5.1,a.trim,lod)

    x = 12.5
    a.round_stage(x,y,[(37.2,6.2),(43.0,6.1),(43.7,6.5),(48.0,5.4)],a.wall)
    a.round_stage(x,y,[(47.3,5.75),(48.3,5.9),(49.25,5.48),(51.2,4.95),
                       (54.7,3.7),(56.4,2.1),(57.1,1.33)],a.roof,16)
    a.cage(x,y,[(56.8,1.46,.44),(59.2,1.41,.4),(60.7,1.38,.36)],brace=False)
    a.round_stage(x,y,[(60.6,1.59),(61.7,1.31),(63,.27)],a.metal)
    a.cross(x,y,62.8,1.2)
    for i in range(8):
        t = math.tau*i/8
        u,v = math.cos(t),math.sin(t)
        a.arch(face(x+5.33*u,y+5.33*v,0,u,v),0,43.92,1.84,3.61)

    a.body(-59.51,-48.3,-1.15,46.0,20.4)
    a.body(-58.85,-49.0,-1.1,15.6,33.2)
    f = face(-59.52,-1.1,0,-1,0)
    a.portal(f,0,7.68,13.25)
    a.window(face(-58.9,-1.1,0,-1,0),0,15.7,8.1,14.55,lights=5)
    pediment(m,face(-58.9,-1.1,0,-1,0),7.8,32.8,8.5,a.wall,a.trim,.71)
    for s,cy in ((-1,-15.0),(1,10.75)):
        cx = -54.7
        upper = ((36.4,51,12.33,12),(50.9,68.6,10.85,10.6)) if s>0 else (
                 (36.4,49.5,12.21,11.91),(49.4,56.9,11.47,11.18))
        for lo,hi,w,d in ((a.base,20.1,14.0,13.0),(20.0,36.5,13.14,12.55),*upper):
            m.block(cx,cy,lo,w,d,hi-lo,a.wall,top=(w*.99,d*.99))
            m.block(cx,cy,hi-.57,w+.38,d+.45,.62,a.trim)
            for nx,ny in ((-1,0),(0,1),(1,0),(0,-1)):
                f = face(cx+nx*w*.5,cy+ny*d*.5,0,nx,ny)
                for u in (-2.3,2.3):
                    a.window(f,u,max(2.4,lo+2.7),3.12,min(12,hi-max(2.4,lo+2.7)-1.8),
                             pane=a.dark if lo>20 else a.glass)
        if s < 0:
            a.gable(-60.58,-48.83,cy,11.65,56.82,65.3,hips=4.25)
            continue
        for sx in (-1,1):
            for sy in (-1,1):
                px,py = cx+sx*5.45,cy+sy*5.53
                m.block(px,py,a.base,2.61,2.55,68.2-a.base,a.trim,top=(1.32,1.25))
                pinnacle(m,px,py,67.9,1.49,13.3,chalk,lod)
        a.round_stage(cx,cy,[(67.8,6.43),(69.9,6.32),(71.14,5.67)],a.trim)
        if lod == 2:
            silhouette_spire(m, cx, cy, 70.8, 123, 6.7, 4.3, a.wall)
            continue
        a.cage(cx,cy,[(70.8,5.69,.99),(79.5,5.67,.88),(87.4,5.16,.84),
                     (93,4.83,.77),(98.4,3.32,.69),(105.4,2.42,.58),
                     (113.6,1.55,.47),(119.7,.31,.32)],mat=chalk)
        a.round_stage(cx,cy,[(119.46,.51),(120.16,.29),(120.72,.23)],a.metal)
        a.cross(cx,cy,120.7,2.3)


if __name__ == "__main__":
    export("antwerp-cathedral",SIZE,build,grade=(-60.0,-1.1))
