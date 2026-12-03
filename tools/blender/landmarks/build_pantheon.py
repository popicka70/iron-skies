"""Soufflot's Panthéon as it stood in 1944."""

import math
import sys
from pathlib import Path

sys.path.insert(0,str(Path(__file__).resolve().parent))
from landmark_mesh import export, material
from masonry import column, dome, figure, panel, pediment, roof, section


def build(m,lod):
    wall = material("Warm French limestone",(.58,.524,.43),.91)
    trim = material("Pale limestone",(.74,.674,.556),.89)
    shade = material("Masonry in recess",(.36,.329,.279),.93)
    bronze = material("Patinated central doors",(.095,.168,.143),.7,.35,double_sided=True)
    lead = material("Weathered lead cupola",(.22,.241,.242),.72,.26)
    flashing = material("Standing lead seams",(.31,.329,.32),.71,.23)
    dark = material("Deep openings",(.063,.074,.073),.77,double_sided=True)

    def base(x,y,w,d,h):
        m.block(x,y,-8,w,d,h+8,wall)
        m.block(x,y,1.3,w+.46,d+.46,1.08,trim)
        for z,add,hgt in ((h-3.1,.51,1.20),(h-1.6,.74,.3),(h-.83,1.4,.78)):
            m.block(x,y,z,w+add,d+add,hgt,trim)

    # Greek cross with blind bays (the old church's windows were blocked).
    base(8,0,92,37.4,28.5)
    base(7,0,36.3,81.3,28.85)
    roof(m,8,0,92.6,39.2,28.06,5.73,lead,ridge=.92)
    def transverse_roof():
        pairs = ((-42.1,29,18.55),(42.1,29,18.55))
        p,q=[[(7-x,y,z),(7+x,y,z),(7,y,z+6.6)] for y,z,x in pairs]
        m.prism(p[::-1],q[::-1],lead)
    transverse_roof()
    for sign in (-1,1):
        for x in (-30,-24,-17,30,37,44,50):
            y=sign*18.72
            frame=lambda u,z,p:(x-sign*u,y+sign*(p+.08),z)
            panel(m,frame,2.4,7.15,20.8,shade,trim,lod)
            if lod==0:
                m.block(x-2.25,y,4.0,.62,.47,21.5,trim)
        for x in (-10.5,24.5):
            direction = -1 if x<0 else 1
            for y in (sign*25.5,sign*31.7,sign*38):
                panel(m,lambda u,z,p:(x+direction*(p+.77),y+direction*u,z),
                      2.45,7.3,20,shade,trim,lod)
        pediment(m,lambda u,z,p:(7-sign*u,sign*(41.2+p),z),
                 18.3,28.45,5.15,wall,trim)
    for y in (-10.6,0,10.6):
        panel(m,lambda u,z,p:(54.06+p,y+u,z),3.1,8.5,22.75,shade,trim,lod)
    pediment(m,lambda u,z,p:(54.00+p,u,z),18.6,28.29,5.75,wall,trim)

    # Hexastyle west front: broad stone stair, sheltering pronaos and sculpted tympanum.
    for row in range(10):
        m.block(-54+row*.36,0,-1.7,8,37.7-row*.26,1.7+row*.265,trim)
    m.block(-46.2,0,-3.3,17.1,35.9,5.72,wall)
    for y in (-15.55,-9.33,-3.11,3.11,9.33,15.55):
        column(m,-50.35,y,2.4,20.1,1.29,wall,trim,lod)
    for y in (-15.55,15.55):
        for x in (-44.1,-38.9):
            column(m,x,y,2.4,20.1,1.19,wall,trim,lod)
    for z,add,height in ((22.43,0,1.24),(23.67,.42,1.95),(25.62,1.04,.94)):
        m.block(-45.95,0,z,18.24+add,35.15+add,height,trim)
    pediment(m,lambda u,z,p:(-54.22-p,-u,z),17.84,26.50,7.55,wall,trim,depth=1.2)
    panel(m,lambda u,z,p:(-38.13-p,-u,z),7.1,2.43,17.8,bronze,trim,lod)
    frame=lambda u,z,p:(-55.4-p,-u,z)
    for i in range(-5,6):
        if lod==2 and i%2: continue
        h=5.56-abs(i)*.78
        figure(m,frame,i*2.7,27.05,h,trim,lod,i,depth=.03)
    if lod<2:
        for x in range(-54,-37):
            for y in (-17.72,17.72):
                m.block(x,y,25.4,.52,.52,.39,shade)

    # Peristyle: actual gaps between the columns and the inner drum.
    cx=7.0
    n=(56,36,20)[lod]
    section(m,cx,0,((31,18.6),(33,18.6),(33.75,19.35),(36.0,19.35),
                   (36.65,19.7),(38,19.7)),wall,n)
    section(m,cx,0,((37.9,12.7),(53.95,12.7),(54.6,13.13)),shade,n)
    count=(32,24,16)[lod]
    for i in range(count):
        a=i*math.tau/count
        dx,dy=math.cos(a),math.sin(a)
        x,y=cx+17.25*dx,17.25*dy
        column(m,x,y,38.0,15.05,.78 if lod<2 else 1.12,wall,trim,lod,
               ornate=lod==0 and i%2==0)
        if lod<2:
            panel(m,lambda u,z,p:(cx+(12.73+p)*dx-u*dy,(12.73+p)*dy+u*dx,z),
                  1.64,41.1,51.25,dark,trim,lod)
    section(m,cx,0,((52.95,18.68),(54,18.68),(54.66,19.16),(55.5,19.16),
                   (56,18.42),(57.0,17.63),(58.75,17.63)),trim,n)
    dome(m,cx,0,58.4,17.75,17.6,lead,flashing,lod,ogive=.87,ribs=24)
    section(m,cx,0,((75.04,3.55),(76.4,3.45),(76.8,2.73),
                   (80.07,2.52),(80.5,2.78),(81.4,1.15)),trim,24)
    m.beam((cx,0,81.0),(cx,0,83.0),.24,bronze,sides=8)
    m.beam((cx,-.66,82.35),(cx,.66,82.35),.18,bronze,sides=6)


if __name__ == "__main__":
    export("pantheon",(112.58,85.03),build,grade=(-54.5,0))
