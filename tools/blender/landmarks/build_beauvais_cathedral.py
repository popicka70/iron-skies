"""Saint-Pierre de Beauvais and the surviving Basse-Œuvre, not the lost spire."""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from batch4_masonry import Masonry
from gothic import face, pinnacle
from landmark_mesh import export, material
from masonry import pediment


SIZE = (89.63, 67.79)


def build(m,lod):
    a = Masonry(m,lod,(.302,.269,.216),(.386,.341,.282),(.106,.122,.116),
                base=-10,brick=(.288,.199,.134))
    y = .4
    a.body(-30,25,.52,44.8,24.1)
    a.body(-30,26,y,17.8,50.7)
    a.gable(-30.4,26.1,y,18.3,50.6,67.1)
    a.apse(24.4,y,20.2,22.0,23.8,29.0)
    a.apse(25.15,y,11.0,9.1,50.7,67.1,bottom=23)
    for s in (-1,1):
        a.gable(-4,25.3,y+s*15.3,13.1,24.1,32.4)
        for x in (4.8,11.7,20.4,26.8):
            a.flyers((x,y+s*8.95),(x,y+s*24.2),35.2,h1=42.4,h2=49.95,width=2.25)
            a.window(face(x-3.5,y+s*8.9,0,0,s),0,29.5,5.55,19.6,lights=4,pane=a.blue)
            a.window(face(x-3.45,y+s*22.4,0,0,s),0,6.1,5.2,15.7)
    for i in range(-3,4):
        angle = i*.417
        nx,ny = math.cos(angle),math.sin(angle)
        xx,yy = 24.4+19.1*nx,y+21.4*ny
        a.flyers((25.1+10.7*nx,y+9.0*ny),(xx,yy),35,h1=42.2,h2=51,width=2.09)
        a.window(face(24.4+20.1*nx,y+21.91*ny,0,nx,ny),0,6.1,4.12,15.2,pane=a.blue)
        a.window(face(25.15+10.91*nx,y+9.05*ny,0,nx,ny),0,30,3.66,19.1,pane=a.blue)

    # The 16th-century transept alone spans the tall western cross.
    a.body(-29.5,4.4,.1,61.2,24.35)
    a.body(-25.8,-1.72,.15,61.6,50.6)
    a.gable(-30.7,30.95,-13.75,24.08,50.55,67.15,cross=True)
    for s,b in ((-1,-30.75),(1,31.0)):
        f = face(-13.75,b,0,0,s)
        a.portal(f,0,9.35,18.3)
        a.window(f,0,22.2,14.6,23.9,pane=a.blue,lights=6)
        a.rose(f,0,43.25,4.17)
        pediment(m,f,11.95,50.62,16.15,a.wall,a.trim,.76)
        for x,z,w in ((-29,52,2.38),(-20.9,55.0,2.24),(-6.48,54,2.21),(1.85,48,2.46)):
            m.block(x,b+s*1.1,a.base,w,3.25,z-a.base,a.wall,top=(w*.7,2.2))
            pinnacle(m,x,b+s*1.1,z,w*.88,8.8,a.trim,lod)
        for u in (-8.7,8.7):
            a.window(f,u,25.3,2.8,14.9,lights=1)

    for s in (-1,1):
        f = face(-29.57,y+s*18.6,0,-1,0)
        a.window(f,0,13.1,4.8,10.1,pane=a.dark)
        for u in (-4.2,5.1):
            xx,yy,_ = f(u,0,.49)
            m.block(xx,yy,a.base,2.12,1.44,30-a.base,a.wall,top=(1.22,1.02))
            pinnacle(m,xx,yy,29.9,1.21,6.0,a.trim,lod)
    blank = face(-30.08,y,0,-1,0)
    a.arch(blank,0,24.5,9.2,16.2,pane=a.dark)
    if lod < 2:
        for u in (-3.2,0,3.2):
            m.beam(blank(u,23.5,.4),blank(u,49.2,.4),.43,a.trim)

    # The small Carolingian church survives directly against the truncated west end.
    tile = material("Dark aged clay tile",(.228,.148,.108),.97)
    a.body(-62,-31,.4,9.4,11.4,mat=a.brick)
    a.gable(-62.25,-31,.4,9.8,11.4,16.25,mat=tile,rolls=False)
    f = face(-62.03,.4,0,-1,0)
    pediment(m,f,4.7,11.4,4.77,a.brick,a.trim,.19)
    a.arch(f,0,.45,2.43,4.7,pane=a.dark)
    a.arch(f,0,7.4,1.62,2.8)
    for s in (-1,1):
        a.body(-60.5,-32,.4+s*6.4,4.6,5.5,mat=a.brick)
        m.block(-46.2,.4+s*6.46,5.43,28.7,4.89,2.17,tile,top=(28.7,2.1))
        for x in range(-57,-33,4):
            f = face(x,.4+s*4.72,0,0,s)
            a.arch(f,0,7.1,1.04,2.79)
            a.arch(face(x,.4+s*8.72,0,0,s),0,1.6,1.04,2.65)
    a.body(-43.8,-29.3,-8.2,3.28,7.4,mat=a.brick)


if __name__ == "__main__":
    export("beauvais-cathedral",SIZE,build,grade=(-61.9,0.4))
