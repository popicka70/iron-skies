"""Dôme des Invalides, Saint-Louis and the main Hôtel ranges."""

import math
import sys
from pathlib import Path

sys.path.insert(0,str(Path(__file__).resolve().parent))
from landmark_mesh import export, material
from masonry import column, dome, figure, panel, pediment, roof, section


def build(m,lod):
    wall = material("Paris limestone",(.56,.48,.369),.88)
    trim = material("Fine dressed limestone",(.69,.60,.475),.88)
    stone_dark = material("Limestone plinth",(.42,.36,.276),.91)
    shadow = material("Arcade and window shadows",(.065,.074,.073),.79,double_sided=True)
    roof_mat = material("Slate and sheet lead",(.15,.168,.177),.73,.19)
    roof_trim = material("Grey ridge flashing",(.227,.241,.240),.71,.19)
    gold = material("Aged leaf gilding",(.70,.40,.083),.51,.65)
    ribs = material("Bright gilded ribs",(.89,.59,.19),.38,.67)
    dark_gold = material("Gold in the hollows",(.49,.259,.041),.6,.53)
    c, cy = -105, 2.8

    def base(x,y,w,d,h):
        m.block(x,y,-10,w,d,h+10,wall)
        m.block(x,y,-1,w+.4,d+.4,2.7,stone_dark)
        m.block(x,y,h-.52,w+.81,d+.81,.63,trim)

    # Greek-cross chapel, corner chapels and double-order temple front.
    base(c,cy,57,51,29.3)
    base(c,cy,52,53,24.5)
    base(c,cy,27,64,28.5)
    for dx in (-20,20):
        for dy in (-20,20):
            dome(m,c+dx,cy+dy,29.3,6.7,5.25,roof_mat,roof_trim,lod,ribs=8)
            section(m,c+dx,cy+dy,((34.0,1.43),(35.2,1.05),(36.45,.46)),trim,12)
    for side in (-1,1):
        for u in (-26,-18,-9,0,9,18,26):
            x = c+u
            edge = 32 if abs(u)<13.4 else 26.5
            frame = lambda v,z,p:(x-side*v,cy+side*(edge+.05+p),z)
            panel(m,frame,2.6,6.15,13,shadow,trim,lod)
            panel(m,frame,3.8,15.2,24.8,shadow,trim,lod)
        pediment(m,lambda u,z,p:(c-side*u,cy+side*(31.9+p),z),13.3,28.48,5.3,wall,trim)

    x=c-29.1
    for z,bay,h,r in ((1.38,12.6,16.3,1.05),(18.7,10.2,10.0,.76)):
        m.block(x-.46,cy,z+h,3.2,2*bay+2.8,1.29,trim)
        for y in (cy-bay,cy-bay*.69,cy+bay*.69,cy+bay):
            column(m,x-1.11,y,z,h,r,wall,trim,lod)
        panel(m,lambda u,zz,p:(x+.45-p,cy-u,zz),4.6,z+.21,z+h-.58,shadow,trim,lod)
        if lod < 2:
            for y in (-6.2,6.2):
                def at(u,zz,p):
                    return x+.20-p,cy+y-u,zz
                panel(m,at,2.64,z+2.2,z+h*.63,stone_dark,trim,lod)
                figure(m,at,0,z+2.5,h*.40,trim,lod,0,depth=.17)
    pediment(m,lambda u,z,p:(x+.18-p,cy-u,z),12.8,30.0,5.9,wall,trim,depth=1.65)

    # Lead and gold Baroque dome; two lower drums, sixteen ribs and open lantern.
    for z,h,r,count in ((28.0,11.0,20.0,12),(39.0,18.3,16.75,16)):
        n=(48,32,16)[lod]
        section(m,c,cy,((z,r+.6),(z+1.1,r+.6),(z+1.44,r),(z+h-1.1,r),
                        (z+h-.73,r+.73),(z+h,r+.9)),wall,n)
        for i in range(count):
            a=i*math.tau/count
            dx,dy=math.cos(a),math.sin(a)
            def at(u,zz,p):
                return c+dx*(r+.09+p)-dy*u,cy+dy*(r+.09+p)+dx*u,zz
            panel(m,at,2.0 if z<35 else 2.85,z+2.5,z+h-2.0,shadow,trim,lod)
            if lod < 2:
                for sign in (-1,1):
                    if z<35 and sign==1: continue
                    px,py,_=at(sign*2.15,0,-.12)
                    column(m,px,py,z+1.03,h-1.94,.53 if z<35 else .64,wall,trim,lod)
    n=(48,32,16)[lod]
    profile=((56.9,17.55),(59,17.1),(62,16.7),(66,16.0),(70,14.95),
             (74,13.55),(78,11.72),(82,9.43),(85,6.6),(87,4.21),(88.5,3.45))
    section(m,c,cy,profile if lod<2 else profile[::2],gold,n)
    for i in range(16 if lod==0 else 8):
        a=i*math.tau/(16 if lod==0 else 8)
        dx,dy=math.cos(a),math.sin(a)
        pts=[(c+(r+.06)*dx,cy+(r+.06)*dy,z) for z,r in profile]
        for a1,b1 in zip(pts,pts[1:]):
            m.beam(a1,b1,.32 if lod<2 else .48,ribs,depth=.24)
        if lod < 2:
            def at(u,z,p):
                return c+(17.05+p)*dx-dy*u,cy+(17.05+p)*dy+dx*u,z
            panel(m,at,1.78,57.22,61.32,dark_gold,ribs,lod)
    section(m,c,cy,((87.1,4.25),(88.3,4.50),(89.1,3.7)),ribs,24)
    for i in range(8):
        a=i*math.tau/8
        x,y=c+2.63*math.cos(a),cy+2.63*math.sin(a)
        column(m,x,y,88.8,7.6,.40,gold,ribs,lod,ornate=False)
    section(m,c,cy,((96,3.48),(96.8,3.70),(97.33,2.8),(99.7,1.77),
                    (101.7,.76),(103.6,.43)),gold,24)
    m.beam((c,cy,103.3),(c,cy,107),.32,ribs,sides=8)
    m.beam((c,cy-1.2,105.5),(c,cy+1.2,105.5),.24,ribs,sides=8)

    # Saint-Louis, Cour d'honneur side ranges and Bruant's north front.
    base(-38,-1.7,74,27,25.9)
    roof(m,-38,-1.7,75,28.4,25.4,9.6,roof_mat,ridge=.85)
    base(-74,0,9,24,24.5)

    def range_building(x, y, w, d, h=20.0):
        base(x,y,w,d,h)
        if w >= d:
            roof(m,x,y,w+.75,d+.86,h-.08,6.65,roof_mat,ridge=.89)
        else:
            p=[(x+w*.52,y-d*.505,h-.08),(x-w*.52,y-d*.505,h-.08),(x,y-d*.505,h+6.6)]
            m.prism(p,[(a,y+d*.505,z) for a,_,z in p],roof_mat)

    for y in (-40.5,36.5,-92.5,88.5):
        range_building(56.5,y,109.0,13.2,21.5)
    for x,w in ((0,13),(58,13)):
        for y in (-66.5,63):
            range_building(x,y,w,53.0)

    # Secondary ranges divide the service courts; leave the courts open.
    for y,d in ((43,10),(91.5,11),(131,11),(-49,11),(-91.5,11),(-132.5,9.5)):
        range_building(-65,y,125,d,18.9)
    wings = ((-122.5,11,89,96),(-67.4,12,88,96),(-7,10,89,95),
             (-123.5,9,-91,92),(-87,9,-91,92),(-51.5,12,-91,92),
             (-7.1,10,-91,91))
    for x,w,y,d in wings:
        range_building(x,y,w,d,18.9)

    nfront = 115.6
    for y,width in ((-74,46),(-25.5,51),(25.5,51),(74,46)):
        base(nfront,y,13.8,width,22.0)
        m.block(nfront,y,21.9,14.5,width+.42,8,roof_mat,top=(.12,width*.85))
    for y in (-89,0,89):
        base(nfront,y,23.1,17.5,23)
        roof(m,nfront,y,23.8,18.25,22.9,9.4,roof_mat,ridge=.44)
    pediment(m,lambda u,z,p:(127.27+p,u,z),9.2,21.8,5.4,wall,trim)

    def windows(frame,bays,span,floors,width=1.74,skip_middle=False,dormers=False):
        for i in range(bays):
            u=(2*(i+.5)/bays-1)*span/2
            if skip_middle and abs(u)<5.0:
                continue
            for z,h in floors:
                panel(m,lambda uu,zz,p:frame(u+uu,zz,p),width,z,z+h,shadow,trim,lod,
                      arched=z<8.5)
            if dormers and lod < 2 and i%2==0:
                p=frame(u,22.8,-1.45)
                m.block(*p,2.15,2.0,2.75,wall,top=(.31,1.88))
    windows(lambda u,z,p:(nfront+(11.62 if abs(u)<8.6 or abs(abs(u)-89)<8.7
                                  else 6.96)+p,u,z),(40,30,17)[lod],190,
            ((3.1,3.8),(10.1,3.25),(16.7,2.72)),skip_middle=True,dormers=True)
    panel(m,lambda u,z,p:(127.42+p,u,z),7.3,0,11.2,shadow,trim,lod)
    for y in (-5.85,5.85):
        column(m,127.20,y,1.15,18,1.23,wall,trim,lod)
    if lod < 2:
        figure(m,lambda u,z,p:(127.44+p,u,z),0,13.1,6.1,trim,lod,1,depth=.34)
    for y,sign in ((-33.9,-1),(29.9,1)):
        windows(lambda u,z,p:(56.5+sign*u,y-sign*(p+.05),z),
                (22,15,9)[lod],103,((1.0,6.6),(10.5,5.5),(17.65,2.55)),width=2.8)
    if lod < 2:
        for y in (-91,89):
            windows(lambda u,z,p:(-128.1-p,y-u,z),(18,10)[lod],87,
                    ((3.7,3.3),(10.0,3.3),(15.3,2.7)))
        for sign,y in ((-1,-137.32),(1,136.54)):
            windows(lambda u,z,p:(-66-sign*u,y+sign*p,z),(22,12)[lod],117,
                    ((3.7,3.3),(10.0,3.3),(15.3,2.7)))


if __name__ == "__main__":
    # Normalize to the suppression box, not the wider surveyed campus envelope.
    export("les-invalides",(256.168,212),build,grade=(-134,2.8))
