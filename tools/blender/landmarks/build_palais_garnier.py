"""Palais Garnier's Second-Empire exterior, in its prewar configuration."""

import math
import sys
from pathlib import Path

sys.path.insert(0,str(Path(__file__).resolve().parent))
from landmark_mesh import export, material
from masonry import column, dome, figure, panel, pediment, roof, section


def build(m,lod):
    wall = material("Warm dressed stone",(.58,.50,.386),.89)
    trim = material("Pale limestone",(.71,.63,.495),.86)
    marble = material("Rose marble infill",(.365,.203,.142),.72)
    shadow = material("Deep tinted glazing",(.055,.069,.073),.44,.15,double_sided=True)
    slate = material("Pale sheet lead",(.18,.205,.211),.68,.22)
    verdigris = material("Weathered green copper",(.122,.244,.204),.57,.35)
    seams = material("Copper standing seams",(.193,.334,.271),.57,.35)
    flashing = material("Lead flashing",(.26,.281,.284),.67,.24)
    gilding = material("Weathered sculptural gilding",(.80,.51,.135),.48,.67)

    def base(x,y,w,d,h):
        m.block(x,y,-6,w,d,h+6,wall)
        m.block(x,y,1.9,w+.35,d+.35,.63,trim)
        m.block(x,y,11.8,w+.45,d+.45,.76,trim)
        m.block(x,y,h-.92,w+.38,d+.38,1.18,trim)

    # Axial stack: foyer, auditorium, flytower and rear administrative ranges.
    for x,w,d,h in ((-59,32.4,68.9,29.3),(-22,43.0,66.8,29.7),
                    (23,47,63.8,36.3),(58.9,30.9,68.7,30.5)):
        base(x,0,w,d,h)
        if x!=23:
            roof(m,x,0,w+.57,d+.95,h-.14,5.45,slate,ridge=.85)
    for sign in (-1,1):
        for x,y,w,d,h in ((-28.0,36.7,24,17,25.0),(18.0,36.5,26,17.4,26.2),
                          (54.2,38.2,22.9,18.75,26.8)):
            base(x,sign*y,w,d,h)
            roof(m,x,sign*y,w+.63,d+.85,h-.4,6.45,slate)
        px,py=-2.2,sign*38.3
        section(m,px,py,((-6,12.23),(11.8,12.23),(12.3,12.6),(13.14,12.6),
                         (26.9,12.2),(27.5,12.53)),wall,(40,24,16)[lod])
        dome(m,px,py,27.2,12.55,9.3,slate,seams,lod,ribs=12)
        for i in range(-2,3):
            a=sign*math.pi/2+i*.27
            dx,dy=math.cos(a),math.sin(a)
            def at(u,z,p):
                return px+(12.33+p)*dx-dy*u,py+(12.33+p)*dy+dx*u,z
            panel(m,at,2.1,14.4,24.45,shadow,trim,lod)
        for x in (-65,-57,-49,-39,-25,-19,10,17,24,31,45,52,59,66,72):
            y = sign*(45.10 if x in (-39,-25,-19,10,17,24) else
                      47.61 if 45 <= x <= 66 else 34.58)
            for z,h in ((4.7,5.2),(14.6,6.9),(23.1,3.8)):
                if z>22 and lod==2:
                    continue
                panel(m,lambda u,zz,p:(x-sign*u,y+sign*(.16+p),zz),
                      2.45,z,z+h,shadow,trim,lod,arched=z<22)

    # Place de l'Opéra front. Glazed revetment deep behind the loggia columns.
    front=-75.32
    for i in range(6):
        m.block(front-3.15+i*.43,0,-1.7,4.52,68.5-i*.36,1.78+i*.43,trim)
    m.block(front-.22,0,2.28,1.34,68.6,.69,trim)
    for y in (-30.3,-20.3,-10.15,0,10.15,20.3,30.3):
        panel(m,lambda u,z,p:(front-.07-p,y-u,z),6.1,2.58,11.29,shadow,trim,lod)
        if lod < 2:
            for off in (-1.75,0,1.75):
                m.block(front-.22,y+off,3.1,.14,.12,5.94,trim)
        panel(m,lambda u,z,p:(front-.13-p,y-u,z),6.33,14.4,24.95,shadow,trim,lod)
        for off in (-3.81,3.81):
            if off<0 or y==30.3:
                column(m,front-1.11,y+off,13.3,12.2,.72,marble,trim,lod)
        if lod < 2:
            figure(m,lambda u,z,p:(front-.85-p,y-u,z),0,25.0,2.4,gilding,lod,1,depth=.03)
    for z,w,h in ((12.3,69.8,.87),(25.5,70.0,.62),(26.12,71.15,3.6),(29.72,71.95,.58)):
        m.block(front-.87,0,z,2.69,w,h,trim if z!=26.12 else wall)
    for y in (-29.1,-19.4,-9.7,0,9.7,19.4,29.1):
        panel(m,lambda u,z,p:(front-2.27-p,y-u,z),3.7,27.08,29.44,marble,trim,lod,arched=False)
    for y in (-34.8,34.8):
        m.block(front+.11,y,0,5.6,6.3,27.0,wall)
        m.block(front-.25,y,29.25,4.7,5.3,1.52,trim)
        def at(u,z,p):
            return front-.29-p,y-u,z
        if lod < 2:
            for i in (-1,0,1):
                figure(m,at,i*1.52,3.0+abs(i)*.45,3.6,trim,lod,i,depth=2.7)
        figure(m,at,-.72,30.4,6.55,gilding,lod,1,depth=.05)
        figure(m,at,1.2,30.4,4.97,gilding,lod,0,depth=.11)

    # Rear administration elevation and the recessed central carriage bay.
    rear=74.44
    for z,add,h in ((1.2,.38,.77),(11.8,.60,.54),(21.2,.44,.67),(29.8,.67,.67)):
        m.block(rear-.39,0,z,1.52,69+add,h,trim)
    for y in (-32.4,-21.6,-10.8,0,10.8,21.6,32.4):
        frame=lambda u,z,p:(rear+p,y+u,z)
        for z,h in ((3.0,6.6),(14.0,6.4),(23.1,4.9)):
            if lod==2 and z>21: continue
            panel(m,frame,5.2 if y==0 else 3.35,z,z+h,shadow,trim,lod)
        if lod < 2:
            for step in (-1.6,1.6):
                column(m,rear+.05,y+step,12.45,8.48,.30,wall,trim,lod,ornate=False)
    pediment(m,lambda u,z,p:(rear+.20+p,u,z),8.35,30.15,3.8,wall,trim)
    for sign in (-1,1):
        y=sign*31.12
        for x in (11,16,20,25,30,35,40,44):
            panel(m,lambda u,z,p:(x-sign*u,y+sign*(.86+p),z),
                  2.71,28.0,34.73,shadow,trim,lod)

    # Green copper auditorium dome and lead-roofed flytower with gabled stone ends.
    cx=-18
    section(m,cx,0,((29.64,18.5),(30.61,18.5),(31.3,18.86),(33.75,18.4)),
            verdigris,(48,32,16)[lod])
    dome(m,cx,0,33.6,18.55,10.1,verdigris,seams,lod,ogive=.92,ribs=24)
    section(m,cx,0,((43.62,3.93),(44.93,3.13),(46.1,1.5)),verdigris,24)
    for i in range(12 if lod==0 else 8):
        a=i*math.tau/(12 if lod==0 else 8)
        x,y=cx+19.7*math.cos(a),19.7*math.sin(a)
        m.beam((x,y,30.6),(x,y,33.4),.48,seams,sides=8)
    for sign in (-1,1):
        x=24.6+sign*24.5
        pediment(m,lambda u,z,p:(x+sign*p,sign*u,z),34.0,36.26,19.72,wall,trim,depth=.62)
        panel(m,lambda u,z,p:(x+sign*(.70+p),sign*u,z),12.65,38.72,48.95,shadow,trim,lod)
        if lod < 2:
            for u in (-20,-15,15,20):
                panel(m,lambda uu,z,p:(x+sign*(.71+p),sign*(u+uu),z),
                      2.66,37.6,42.85,shadow,trim,lod)
    p=[(-.54,-34,36.2),(-.54,34,36.2),(-.54,0,56.0)]
    q=[(49.7,y,z) for _,y,z in p]
    m.prism(p,q,slate)
    if lod<2:
        for x in range(1,49,2 if lod==0 else 5):
            for sign in (-1,1):
                m.beam((x,sign*34,36.38),(x,0,56.18),.10,flashing)
    for sign in (-1,1):
        frame=lambda u,z,p:(.01-p,sign*25.4-u,z)
        figure(m,frame,0,37.05,4.9,gilding,lod,sign,depth=.42)
    figure(m,lambda u,z,p:(-.68-p,-u,z),0,55.58,7.92,verdigris,lod,1,depth=.27)


if __name__ == "__main__":
    export("palais-garnier",(148.89,101.11),build,grade=(-76.3,0))
