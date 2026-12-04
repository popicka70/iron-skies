"""Notre-Dame d'Amiens; dimensions and wartime reference in landmark-references.md."""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from batch4_masonry import Masonry
from gothic import face, pinnacle
from landmark_mesh import export
from masonry import figure, pediment, silhouette_spire


SIZE = (147.98, 70.59)


def build(m, lod):
    a = Masonry(m,lod,(.245,.219,.181),(.336,.299,.248),(.098,.115,.111),base=-12)
    y = -.2
    a.body(-70.6,-16.3,1.3,44.1,19.5)
    a.body(-18.5,47.0,-.54,48.5,20.2)
    a.body(-68.7,49,y,16.3,43.7)
    a.gable(-69,49,y,17,43.3,56.2)
    a.apse(44.2,-1.2,29.3,24.5,19.9,27)
    a.apse(46.4,y,13.3,8.35,43.7,56.2,bottom=18)

    for s in (-1,1):
        nave_edge = -22.8 if s < 0 else 24.7
        aisle_y = (nave_edge+s*7.7)/2
        a.gable(-65.5,-17.4,aisle_y,abs(nave_edge)-7.7,19.5,25.9)
        a.gable(17.6,45.1,s*16.1,16.0,20.2,26.5)
        for x in (-57,-49,-41,-33,-25,23.8,31.5,39.2):
            outer = nave_edge if x < 0 else s*26.7
            a.flyers((x,s*7.95),(x,outer),26.2,h1=33.5,h2=41,width=2.18)
            wx = x-3.85
            a.window(face(wx,s*8.15,0,0,s),0,28.6,4.65,13.6,lights=4)
            a.window(face(wx,nave_edge if x < 0 else s*24.4,0,0,s),
                     0,4.3,4.05,12.5)

    for i in range(-3,4):
        t = i*.38
        nx,ny = math.cos(t),math.sin(t)
        cx,cy = 44.1+24.7*nx,-1.1+19.2*ny
        phase = t+math.pi/6
        a.round_stage(cx,cy,[(a.base,4.63),(19.9,4.63)],a.wall,6,phase)
        a.round_stage(cx,cy,[(19.9,4.76),(25.8,.24)],a.roof,6,phase)
        a.window(face(cx+4.0*nx,cy+4.0*ny,0,nx,ny),0,6.1,2.7,10.6)
        a.flyers((45+12.6*nx,y+8*ny),(cx+3.45*nx,cy+3.95*ny),27.2,
                 h1=35.1,h2=42.7,width=1.86)
        a.window(face(46.4+13.23*nx,y+8.29*ny,0,nx,ny),0,29.1,2.9,12.45)

    a.body(-17.1,17.6,.24,63.0,21.6)
    a.body(-11.4,12.7,.29,63.1,43.6)
    a.gable(-31.28,31.84,.65,24.13,43.37,56.2,cross=True)
    for s,b in ((-1,-31.32),(1,31.88)):
        f = face(.66,b,0,0,s)
        a.portal(f,0,8.8,16.9)
        a.rose(f,0,35.65,6.24)
        pediment(m,f,11.9,43.4,14.1,a.wall,a.trim,.9)
        for px in (-15.0,-8.4,7.8,15.9):
            m.block(px,b+s*1.9,a.base,2.45,3.8,45.8-a.base,a.wall,top=(1.61,2.2))
            pinnacle(m,px,b+s*1.9,45.6,1.83,6.3,a.trim,lod)

    a.body(-72.7,-57.7,3.3,43.4,29)
    a.body(-72.7,-60.0,3.3,21.3,48.8)
    west = face(-72.75,3.3,0,-1,0)
    for u,w,h in ((-13.6,7.0,12.6),(0,9.3,16.4),(13.6,7.0,12.6)):
        a.portal(west,u,w,h)
    a.rose(west,0,39.7,6.1)
    gallery = (22,12,8)[lod]
    for i in range(gallery):
        u = 40.1*((i+.5)/gallery-.5)
        a.window(west,u,25.3,1.15 if lod == 0 else 1.65,3.85,lights=1,pane=a.dark)
        if lod < 2:
            figure(m,west,u,25.6,2.77,a.trim,lod,i,depth=.24)
    for z in (24.7,29.3,47.1):
        m.block(-71.78,3.3,z,3.3,43.7,.44,a.trim)
    for u in (-19.7,-8.25,8.25,19.7):
        x,yy,_ = west(u,0,.49)
        m.block(x,yy,a.base,2.02,1.68,44.82-a.base,a.wall,top=(1.03,1.01))
        pinnacle(m,x,yy,44.8,1.18,5.08,a.trim,lod)
    for u in (-8.05,8.05):
        a.window(west,u,30.1,2.45,12.9,lights=1,pane=a.dark)
    for i in range((9,5,3)[lod]):
        u = 16.4*((i+.5)/(9,5,3)[lod]-.5)
        a.window(west,u,45.1,1.18,2.28,lights=1)

    for sy,top in ((-12.5,62.0),(18.2,66.0)):
        cx = -65.2
        m.block(cx,sy,a.base,14.6,13.7,top-1.6-a.base,a.wall,top=(13.3,12.9))
        m.block(cx,sy,top-1.8,13.9,13.7,1.15,a.trim)
        for nx,ny in ((-1,0),(1,0),(0,1),(0,-1)):
            f = face(cx+nx*7.08,sy+ny*6.66,0,nx,ny)
            for u in (-2.91,2.91):
                a.window(f,u,46.6,4.05,top-49.3,lights=2,pane=a.dark)
            for u in (-5.85,0,5.85):
                m.beam(f(u,44.4,.15),f(u,top-1.7,-.15),.62,a.trim)
            if lod < 2:
                for u in range(-5,6,2):
                    m.block(*f(u,top-.69,.39),.72,.72,.69,a.trim)
        for xx in (-6.35,6.35):
            for yy in (-6.2,6.2):
                pinnacle(m,cx+xx,sy+yy,top-3,1.68,3,a.trim,lod)

    x = .6
    if lod == 2:
        silhouette_spire(m, x, y, 53.2, 112.7, 5.9, 4.2, a.roof)
        return
    a.round_stage(x,y,[(53.2,4.65),(58.4,4.55),(62.2,3.61)],a.roof)
    a.cage(x,y,[(61.1,3.51,.79),(68.8,3.50,.65),(75,3.38,.50)],mat=a.seam)
    a.round_stage(x,y,[(73.65,3.86),(78,3.20),(84.6,2.32),(100.4,1.03),(110.3,.24)],a.roof)
    for i in range(8):
        t = math.tau*i/8+math.pi/8
        u,v = math.cos(t),math.sin(t)
        for z,r,zz,rr in ((75,3.73,87,2.18),(87,2.18,101,1.07),(101,1.07,110.3,.25)):
            m.beam((x+u*r,y+v*r,z),(x+u*rr,y+v*rr,zz),.17,a.metal)
    for sx in (-1,1):
        for sy in (-1,1):
            pinnacle(m,x+sx*4.32,y+sy*4.32,54.1,1.93,15.4,a.seam,lod)
    a.cross(x,y,110.3,2.4)


if __name__ == "__main__":
    export("amiens-cathedral",SIZE,build,grade=(-73.5,3.3))
