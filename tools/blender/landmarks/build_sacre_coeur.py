"""Sacré-Cœur de Montmartre: Romano-Byzantine domes and 84 m campanile."""

import math
import sys
from pathlib import Path

sys.path.insert(0,str(Path(__file__).resolve().parent))
from landmark_mesh import export, material
from masonry import column, dome, figure, panel, pediment, roof, section


def build(m,lod):
    wall = material("Chateau-Landon travertine",(.75,.713,.63),.88)
    trim = material("Pale carved travertine",(.83,.79,.705),.85)
    shade = material("Sheltered warm limestone",(.56,.533,.46),.92)
    recess = material("Deep window reveals",(.058,.071,.074),.77,double_sided=True)
    lead = material("Grey lead roofing",(.20,.219,.209),.65,.25)
    bronze = material("Patinated bronze",(.105,.205,.16),.66,.35)
    zbase = -14
    axis = 0.6

    def base(x,y,w,d,h):
        m.block(x,y,zbase,w,d,h-zbase,wall)
        m.block(x,y,h-.50,w+.65,d+.65,.50,trim)
        m.block(x,y,3.8,w+.28,d+.28,.62,shade)

    def arcade(x,y,z,r,h,count):
        n = (40,24,12)[lod]
        section(m,x,y,((z,r+.34),(z+.38,r+.34),(z+.65,r),(z+h-.7,r),
                      (z+h-.45,r+.42),(z+h,r+.42)),wall,n)
        for i in range(count):
            a = i*math.tau/count
            dx,dy = math.cos(a),math.sin(a)
            def at(u,zz,p):
                return (x+dx*(r+.10+p)-dy*u,y+dy*(r+.10+p)+dx*u,zz)
            panel(m,at,r*math.pi/count*1.03,z+1,z+h-.87,recess,trim,lod)
            if lod < 2:
                aa = a+math.pi/count
                column(m,x+(r+.05)*math.cos(aa),y+(r+.05)*math.sin(aa),
                       z+.54,h-1.08,min(.49,.12*r),wall,trim,lod,ornate=False)

    def cross(x,y,z,size):
        m.beam((x,y,z),(x,y,z+size),size*.105,bronze)
        m.beam((x,y-size*.29,z+size*.66),(x,y+size*.29,z+size*.66),size*.085,bronze)

    # Parts of the Greek-cross plan, masonry side chapels and roof terraces.
    base(-8,axis,54,30.5,26.8)
    base(0,axis,26,48.9,29.3)
    base(20,axis,23,33.6,26.2)
    section(m,27,axis,((zbase,14.4),(20,14.4),(20.5,14.9),(23,14.9)),wall,(40,24,14)[lod])
    dome(m,27,axis,23,14.5,6.6,lead,shade,lod,ribs=10)
    for sign in (-1,1):
        roof(m,-24,axis+sign*11.4,17.4,11.4,26.1,4.2,lead,ridge=.63)
        roof(m,21,axis+sign*12.7,18.3,9.7,25.9,4.7,lead)
        base(16.5,axis+sign*18.6,18.4,9.8,20.2)
        for x in (-25,-17,9,16,23):
            y = axis+sign*(15.30 if x < 5 else 16.85)
            panel(m,lambda u,z,p:(x-sign*u,y+sign*(p+.03),z),
                  2.98,7.8,16.9,recess,trim,lod)
        y = axis+sign*24.45
        panel(m,lambda u,z,p:(-sign*u,y+sign*(p+.1),z),7.4,13.2,24.8,recess,trim,lod)
        pediment(m,lambda u,z,p:(-sign*u,y+sign*(p-.35),z),
                 13.2,28.88,5.25,wall,trim)

    # South porch: actual openings between four stone piers and three arches.
    porch_x = -42.1
    m.block(-39.6,axis,-1.7,14.25,28.4,2.0,wall)
    for u in (-11.6,-4.15,4.15,11.6):
        m.block(porch_x,axis+u,.30,8.35,1.3,13.6,wall)
        column(m,porch_x-4.1,axis+u,.32,13.6,.65,wall,trim,lod)
    for u,w in ((-7.87,6.1),(0,7.0),(7.87,6.1)):
        r=w/2
        zz=13.85
        n=(18,10,6)[lod]
        for i in range(n):
            t,tt=math.pi*i/n,math.pi*(i+1)/n
            a,b=(axis+u+r*math.cos(t),zz+r*math.sin(t)),(
                axis+u+r*math.cos(tt),zz+r*math.sin(tt))
            face=[(a[0],a[1]),(b[0],b[1]),(b[0],20.2),(a[0],20.2)]
            m.prism([(porch_x-4,yy,z) for yy,z in reversed(face)],
                    [(porch_x+3.9,yy,z) for yy,z in reversed(face)], wall)
            m.beam((porch_x-4.16,*a),(porch_x-4.16,*b),.36,trim)
        panel(m,lambda u2,z,p:(-35.35-p,axis+u-u2,z),w*.72,.52,13.4,recess,trim,lod)
    m.block(porch_x,axis,20.16,9,26.7,.64,trim)
    pediment(m,lambda u,z,p:(porch_x-4.2-p,axis-u,z),13.3,20.65,7.9,wall,trim)
    for u in (-9.8,9.8):
        def stat(u2,z,p):
            return (porch_x-4.3-p,axis+u-u2,z)
        m.block(porch_x-4.0,axis+u,20.5,1.8,2.55,1.9,shade)
        m.beam(stat(-1.32,23.0,.38),stat(1.13,23.24,.39),1.18,bronze,sides=8)
        figure(m,stat,.0,23.16,2.85,bronze,lod,1,depth=.48)
    figure(m,lambda u,z,p:(porch_x-4.55-p,axis-u,z),0,21.5,5.6,trim,lod,1,depth=.06)
    for i in range(6):
        m.block(-47.9+i*.42,axis,-2.16,1.44,25.6,.42+i*.37,wall)

    # Tall ovoid central dome, four smaller masonry cupolas with lanterns.
    arcade(0,axis,28.8,12.95,15.2,12 if lod==0 else 8)
    dome(m,0,axis,44,13.15,29.2,wall,trim,lod,ogive=.68,ribs=12)
    arcade(0,axis,71.9,3.1,5.0,8)
    dome(m,0,axis,76.8,3.25,3.65,wall,trim,lod,ribs=8)
    cross(0,axis,80.45,2.88)
    for x in (-15.55,15.55):
        for sign in (-1,1):
            y=axis+sign*13.7
            arcade(x,y,25.1,5.95,9.15,8)
            dome(m,x,y,34.2,6.15,12.65,wall,trim,lod,ogive=.78,ribs=8)
            arcade(x,y,46.2,1.55,2.6,6)
            dome(m,x,y,48.7,1.65,2.4,wall,trim,lod,ribs=6)
            cross(x,y,51.1,1.7)

    # Rear campanile and its coupled louvred openings.
    x,y=42.4,axis
    base(x,y,11.5,12.2,36.0)
    for z,dim,h in ((35.9,13,1.3),(47.9,12.8,1.1),(61.3,13.45,1.0)):
        m.block(x,y,z,dim,dim,h,trim)
    m.block(x,y,36.55,11.7,11.7,25.2,wall)
    for i in range(4):
        dx,dy=((1,0),(0,1),(-1,0),(0,-1))[i]
        for u in (-2.47,2.47):
            frame=lambda v,z,p:(x+dx*(5.89+p)-dy*(u+v),y+dy*(5.89+p)+dx*(u+v),z)
            panel(m,frame,2.8,49.2,60.9,recess,trim,lod)
            if lod < 2:
                for z in range(51,58):
                    m.beam(frame(-1.24,z,.095),frame(1.24,z,.095),.18,lead)
    arcade(x,y,62,5.61,8.1,8)
    dome(m,x,y,70.0,5.94,9.7,wall,trim,lod,ogive=.78,ribs=8)
    section(m,x,y,((79.7,.98),(81.9,.45)),trim,12)
    cross(x,y,81.9,2.1)


if __name__ == "__main__":
    export("sacre-coeur",(96.09,50.53),build,grade=(-46,0.6))
