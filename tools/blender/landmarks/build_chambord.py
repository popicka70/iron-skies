"""Chambord: 16th-century keep, outer court and canal-side retaining works."""

import math
import sys
from pathlib import Path

sys.path.insert(0,str(Path(__file__).resolve().parent))
from batch4_masonry import Masonry
from gothic import face
from landmark_mesh import export, material
from masonry import column, pediment


SIZE = (112.38,156.79)


def build(m,lod):
    a = Masonry(m,lod,(.391,.349,.271),(.491,.448,.357),(.074,.093,.106),base=-10)
    darkslate = material("Slate inlaid in tuffeau",(.124,.142,.144),.9)
    paving = material("Weathered terrace paving",(.385,.342,.254),.98)
    bank = material("Shadowed limestone revetment",(.318,.298,.228),.94)
    water = material("Canal water",(.102,.157,.133),.32,.19)

    def stage(x,y,z,levels,mat,sides=None):
        a.round_stage(x,y,[(z+h,r) for h,r in levels],mat,sides or (32,20,12)[lod],0)

    def stack(x,y,z,h,w,*,fancy=True):
        m.block(x,y,z,w,w*.86,h*.76,a.wall,top=(w*.91,w*.76))
        for at,side,band in ((.1,1.12,.28),(.67,1.11,.36),(.81,.83,.3)):
            m.block(x,y,z+h*at,w*side,w*.85*side,band,a.trim)
        m.block(x,y,z+h*.77,w*.72,w*.61,h*.23,a.wall,top=(w*.56,w*.49))
        if fancy:
            for dx,dy in ((-1,0),(1,0),(0,-1),(0,1)):
                f = face(x+dx*w*.49,y+dy*w*.418,0,dx,dy)
                for u,v in ((0,.45),) if lod == 2 else ((0,.34),(0,.48),(0,.62)):
                    d = w*.22
                    m.add([f(u+p,z+h*v+q,.035) for p,q in ((-d,0),(0,-d),(d,0),(0,d))],
                          [(0,1,2,3)],darkslate)
    def lantern(x,y,z,r,h):
        stage(x,y,z,[(0,r*1.12),(.45,r*1.12),(.7,r*.82),(h*.25,r*.78)],a.wall,8)
        a.cage(x,y,[(z+h*.21,r*.74,r*.43),(z+h*.67,r*.69,r*.37)],
               phase=0,brace=lod<2)
        stage(x,y,z,[(h*.63,r*.9),(h*.72,r*.91),(h*.88,r*.59),(h,.16)],a.roof,8)

    def tower(x,y,r,z,eave,peak,*,keep):
        stage(x,y,z,[(0,r),(eave-z-.65,r),(eave-z-.4,r+.24),(eave-z+.17,r+.22)],a.wall)
        for h in ((.4,6.1,11.9,17.85,22.4) if keep else (.53,6.4,11.6)):
            if h<eave:
                stage(x,y,h,[(0,r+.18),(.31,r+.18)],a.trim)
        stage(x,y,eave,[(0,r+.32),(.62,r+.35),(3.8,r*.81),(peak-eave,r*.07)],a.roof)
        lantern(x,y,peak-.8,1.32 if keep else .84,4.44 if keep else 2.8)
        n = (12,10,8)[lod]
        for i in range(n):
            t = math.tau*i/n
            u,v = math.cos(t),math.sin(t)
            f = face(x+r*u,y+r*v,0,u,v)
            if i%2 == 0:
                for h in ((2,7.5,13.2,19.05) if keep else (1.1,7.17)):
                    a.arch(f,0,h,1.73 if keep else 1.33,3.8 if keep else 3.13,flat=True)
            if lod < 2:
                m.beam((x+u*(r+.3),y+v*(r+.3),eave+.45),
                       (x+u*r*.82,y+v*r*.82,eave+3.82),.12,a.seam)
            if keep and i%3 == 0:
                cx,cy = x+u*r*.67,y+v*r*.67
                stack(cx,cy,eave+3.8,5.1,1.44)
                ru,rv = x+u*r*.82,y+v*r*.82
                frame = face(ru,rv,0,u,v)
                a.arch(frame,0,eave+.45,1.91,3.8,flat=True)
                pediment(m,frame,1.42,eave+4.41,1.77,a.wall,a.trim,.46)

    # Four corner towers on the 44 m donjon square; the forecourt is left open.
    for x,y in ((-45.5,-20.3),(-46,24.8),(-.86,-20),(-1.1,25.25)):
        tower(x,y,10.06,a.base,24.7,40.5,keep=True)
    a.body(-45.89,-1.0,2.4,45.46,25.165)
    m.block(-23.45,2.39,25.1,45.15,45.7,.35,paving)
    for h in (1.0,6.14,12.15,18.05,23.28,24.65):
        m.block(-23.45,2.4,h,45.36,45.97,.34,a.trim)
    for x,dx in ((-45.9,-1),(-1.0,1)):
        for y in (-10.9,-5.7,.26,6.14,11.94,15.25):
            f = face(x,y,0,dx,0)
            for h in (1.75,7.37,13.46,19.42):
                a.arch(f,0,h,2.15,4.16,flat=True)
            if lod < 2:
                for h in (7.2,13.15,19.15):
                    for u in (-1.36,1.36):
                        column(m,*f(u,h,.15),3.7,.2,a.wall,a.trim,lod)
    for y,dy in ((-20.34,-1),(25.15,1)):
        for x in (-34.8,-28.95,-23.25,-17.35,-11.6):
            f = face(x,y,0,0,dy)
            for h in (1.64,7.35,13.43,19.4):
                a.arch(f,0,h,2.27,4.21,flat=True)

    for i,(x,y) in enumerate(((-23.45,-13.1),(-23.45,18.45),(-38.75,2.4),(-8.15,2.4))):
        if i<2:
            a.body(x-4.1,x+4.1,y,8.52,33.3,bottom=25.2)
            a.gable(x-4.25,x+4.25,y,8.77,33.3,40.25)
        else:
            a.body(x-4.55,x+4.55,y,8.11,33.3,bottom=25.2)
            a.gable(y-4.22,y+4.22,x,9.34,33.3,40.25,cross=True)
        for s in (-1,1):
            stack(x+s*4.06,y+s*3.93,29.3,13.0+(.8 if i%2 else 0),2.09)
            for t in (-1,1):
                lantern(x+s*3.28,y+t*3.34,32.0,1.43,7.0)
            if i<2:
                f = face(x+s*4.13,y,0,s,0)
            else:
                f = face(x,y+s*4.08,0,0,s)
            a.arch(f,0,26.5,1.98,5.08,flat=True)
            pediment(m,f,4.05,33.28,6.75,a.wall,a.trim,.62)
            a.arch(f,0,34.65,1.52,2.68)
    for i,(x,y) in enumerate(((-32,-7),(-14.65,-7),(-32,11.55),(-14.65,11.55),
                              (-35.4,-12.1),(-11.1,-12.2),(-35.55,17.2),(-11.2,17.2))):
        stack(x,y,25.3,12.0+(i%3)*1.25,1.96)
        if lod < 2:
            lantern(x+.95,y+1.95,25.3,.99,8.5)

    # Polygonal lantern above the staircase, with its tall, pierced upper crown.
    x,y = -23.44,2.43
    stage(x,y,25.2,[(0,5.61),(.6,5.72),(5.6,4.68),(7.7,4.66),(8.2,4.87)],a.wall,8)
    a.cage(x,y,[(33,4.7,1.04),(39.1,4.45,.82),(43.55,3.86,.79)],phase=0)
    stage(x,y,42.96,[(0,4.28),(.9,4.45),(2.2,3.98),(4.62,2.41),(5.28,1.79)],a.wall,8)
    a.cage(x,y,[(47.9,1.62,.49),(51.8,1.48,.46)],phase=0,brace=False)
    stage(x,y,51.25,[(0,1.71),(.8,1.8),(2.28,1.06),(3.66,.25)],a.trim,8)
    a.cross(x,y,54.86,1.14)

    for x,y in ((-46.1,-68.3),(-46.1,68.3),(46.1,-68.3),(46.1,68.3)):
        tower(x,y,10.0,a.base,15.2 if x<0 else 8.6,25.31 if x<0 else 12.5,keep=False)
    for y in (-59.3,59.9):
        a.body(-42.45,44,y,12.85,11.71)
        a.gable(-42.55,43.98,y,13.18,11.71,17.54,hips=1.43)
        for x in range(-38,42,(5,7,10)[lod]):
            for s in (-1,1):
                a.arch(face(x,y+s*6.425,0,0,s),0,3.33,1.72,4.47,flat=True)
            if x%3 == 0 and lod<2:
                stack(x,y,16.9,3.52,1.16,fancy=False)
    for y1,y2 in ((-60.2,-28.9),(32.4,63.2)):
        a.body(-46.06,-37.56,(y1+y2)/2,y2-y1,17.32)
        a.gable(y1,y2,-41.81,8.84,17.32,25.88,cross=True,hips=1.6)
        for y in range(round(y1+2),round(y2-2),(4,6,9)[lod]):
            for s in (-1,1):
                f = face(-41.81+s*4.25,y,0,s,0)
                a.arch(f,0,.24,2.77,4.89,pane=a.dark)
                for z in (8.02,13.4):
                    a.arch(f,0,z,1.62,3.44,flat=True)
    for y1,y2 in ((-62.3,-4.75),(4.75,61.7)):
        a.body(30.97,44.1,(y1+y2)/2,y2-y1,7.74)
        a.gable(y1,y2,37.54,13.34,7.74,12.2,cross=True,hips=1.46)
        for y in range(round(y1+2),round(y2-2),(5,7,10)[lod]):
            for s in (-1,1):
                a.arch(face(37.54+s*6.565,y,0,s,0),0,2.34,1.4,3.31,flat=True)
    a.body(30.97,44.1,0,8.05,9.75,bottom=5.1)
    a.gable(-5.09,5.09,37.54,13.34,9.75,14.54,cross=True)

    # The canal side only: keep the south approach and forecourt dry.
    for s in (-1,1):
        m.block(-63.7,s*38,-10,2.8,76,8.63,bank)
        m.block(-63.7,s*38,-1.47,3.05,76,.24,a.trim)
    m.add([(-82,-76,-3.43),(-65,-76,-3.43),(-65,76,-3.43),(-82,76,-3.43)],
          [(0,1,2,3)],water)
    m.block(-56.85,0,-8.8,15.5,6.7,7.58,paving)


if __name__ == "__main__":
    export("chambord",SIZE,build,grade=(46.2,0))
