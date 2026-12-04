"""Notre-Dame de Paris with the 1859 spire. See docs/art/landmark-references.md."""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from landmark_mesh import export, material
from masonry import silhouette_spire


AXIS = 12.4  # Main nave north of the OSM envelope centre (the sacristy is south).
FOUNDATION = -16.0


def build(m, lod):
    stone = material("Paris limestone", (.53,.46,.36), .89)
    pale = material("Carved limestone", (.65,.57,.45), .87)
    shade = material("Sheltered limestone", (.37,.32,.25), .94, double_sided=True)
    lead = material("Aged sheet lead", (.144,.154,.158), .70, .3)
    seam = material("Lead standing seams", (.233,.242,.240), .75, .2)
    glazing = material("Dark stained glazing", (.052,.067,.088), .33, .1, double_sided=True)
    violet = material("Violet glass", (.081,.059,.096), .30, .1, double_sided=True)
    indigo = material("Indigo glass", (.047,.068,.134), .30, .1, double_sided=True)
    copper = material("Copper apostles", (.157,.235,.185), .72, .35)

    def roof(x1, x2, y, half, base, ridge, *, across=False):
        def at(x, yy, z):
            return (yy, x, z) if across else (x, yy, z)

        lower = [at(x1,y-half,base), at(x1,y+half,base), at(x1,y,ridge)]
        upper = [at(x2,y-half,base), at(x2,y+half,base), at(x2,y,ridge)]
        if across:
            lower.reverse()
            upper.reverse()
        m.prism(lower,upper,lead)
        if lod < 2:
            for x in range(math.ceil(x1+1), math.floor(x2), 2 if lod == 0 else 5):
                for sign in (-1,1):
                    m.beam(at(x,y+sign*half,base+.14),at(x,y,ridge+.14),.12,seam)
        m.beam(at(x1,y,ridge),at(x2,y,ridge),.41,seam)

    def pointed(frame, w, h, glass=glazing, mould=pale):
        """Lancet surface plus projecting archivolt, in facade-local coordinates."""
        n = (8, 5, 3)[lod]
        shoulder = h*.67
        right = [(w/2*(1-t*t), shoulder+(h-shoulder)*t)
                 for t in (i/n for i in range(n))]
        outline = [(-w/2,0),(w/2,0),*right,(0,h),
                   *((-u,v) for u,v in reversed(right))]
        if glass is not None:
            points = [frame(x,z,0) for x,z in outline]
            face = tuple(range(len(points)))
            m.add(points,[face],glass)
        if mould:
            for a,b in zip(outline,outline[1:]+outline[:1]):
                m.beam(frame(*a,.14), frame(*b,.14), max(.15,w*.065), mould)
        if glass is not None and lod < 2 and w > 1.65:
            m.beam(frame(0,0,.13),frame(0,h*.93,.13),.17,pale)

    def rose(frame, radius):
        n = (48, 24, 16)[lod]
        for i in range(n):
            a,b = math.tau*i/n,math.tau*(i+1)/n
            for r in (radius, radius*.86, radius*.48, radius*.16)[:(4,3,2)[lod]]:
                m.beam(frame(r*math.cos(a),r*math.sin(a),.22),
                       frame(r*math.cos(b),r*math.sin(b),.22),.27,pale)
            p,q = (radius*.98*math.cos(a),radius*.98*math.sin(a)), (
                radius*.98*math.cos(b),radius*.98*math.sin(b))
            m.add([frame(0,0,0),frame(*p,0),frame(*q,0)],[(0,1,2)],
                  (glazing,violet,indigo)[(i*7+i//4)%3])
        for i in range((16,12,8)[lod]):
            a = math.tau*i/(16,12,8)[lod]
            x,z = math.cos(a),math.sin(a)
            m.beam(frame(radius*.16*x,radius*.16*z,.22),
                   frame(radius*.96*x,radius*.96*z,.22),.18,pale)

    def band(x,y,z,w,l,thick=.65):
        m.block(x,y,z,w,l,thick,pale)

    def base(x,y,w,l,top):
        m.block(x,y,FOUNDATION,w,l,top-FOUNDATION,stone)

    # Nave, double aisles, transept, polygonal chevet and south sacristy.
    base(-13, AXIS, 104, 35, 18)
    m.block(-12, AXIS, 16.8, 105, 15, 17.2, stone)
    roof(-59,41,AXIS,7.9,33.9,43)
    for sign in (-1,1):
        roof(-57,41,AXIS+sign*12.7,5.25,17.4,22.4)
    crossing = 11
    base(crossing, AXIS, 14.6, 48, 34)
    roof(AXIS-24,AXIS+24,crossing,7.85,34,43,across=True)
    for radius,z,h in ((22.5,FOUNDATION,18-FOUNDATION),(11.0,17.7,16.3)):
        arc = [(40+radius*math.cos(t),AXIS+radius*.79*math.sin(t))
               for t in (math.pi*(i/10-.5) for i in range(11))]
        m.prism([(x,y,z) for x,y in arc],[(x,y,z+h) for x,y in arc],stone)
    m.add([(x,y,34) for x,y in arc]+[(40,AXIS,43)],
          [(i,i+1,len(arc)) for i in range(len(arc)-1)],lead)
    base(28,AXIS-36.5,21,24,13)
    roof(17.2,38.8,AXIS-36.5,12.4,13,20)
    for dx in (-8,8):
        m.block(28+dx,AXIS-44.5,12,1.25,1.4,5.5,shade)

    # West facade: three deep-looking portals, kings' gallery, rose and openwork crown.
    base(-59.2,AXIS,15.2,43.5,45)
    for dy in (-21,-8,8,21):
        m.block(-65,AXIS+dy,FOUNDATION,4.9,2.1,53-FOUNDATION,pale)
    for dy,w,h in ((-14,6,9.1),(0,9.8,13),(14,6,9.8)):
        for step in (range(4) if lod == 0 else range(2) if lod == 1 else range(1)):
            pointed(lambda u,z,p: (-66.92-step*.29-p,AXIS+dy+u,z+.35),
                    w+step*.60,h+step*.48,None if step else glazing)
        m.block(-67,AXIS+dy,.25,1.45,w+.7,.35,pale)
    for z in (14.6,20.2,43.8,46.6):
        band(-59.15,AXIS,z,16.7,44.0)
    if lod < 2:
        for i in range(28 if lod == 0 else 14):
            x = -67.10
            n = 28 if lod == 0 else 14
            y = AXIS-20.2+(i+.5)*40.4/n
            m.block(x,y,15.21,.50,.53,3.8,shade)
            m.block(x-.66,y,15.55,.65,.56,2.45,pale,top=(.40,.33))
            m.beam((x-.61,y,17.9),(x-.61,y,18.48),.43,pale,sides=8)
    rose(lambda u,z,p: (-67.02-p,AXIS+u,29.3+z),4.85)
    for dy in (-13,13):
        for i in (-1,1):
            pointed(lambda u,z,p: (-66.90-p,AXIS+dy+i*1.6+u,23+z),2.25,10)
    for i in range(16 if lod == 0 else 8):
        n = 16 if lod == 0 else 8
        pointed(lambda u,z,p: (-67-p,AXIS-20+(i+.5)*40/n+u,38.1+z),
                1.6 if lod == 0 else 2.4,5.4)

    # Flat-topped bell towers, blind and glazed twin lancets on all four faces.
    for y in (AXIS-14,AXIS+14):
        m.block(-59.35,y,45,14.45,14.5,22.15,stone)
        band(-59.35,y,48.1,15.0,15.0)
        band(-59.35,y,65.6,15.12,15.12)
        for k in range(4):
            sign = 1 if k % 2 else -1
            if k < 2:
                m.block(-59.35+sign*7.42,y,66.25,.78,15.45,2.75,pale)
            else:
                m.block(-59.35,y+sign*7.42,66.25,15.45,.78,2.75,pale)
            for i in (-1,1):
                def face(u,z,p):
                    t = 2.45*i+u
                    return ((-59.35+sign*(7.27+p), y+t,50.2+z) if k < 2 else
                            (-59.35+t,y+sign*(7.29+p),50.2+z))
                pointed(face,3,13.2)
                if lod == 0:
                    for j in range(1,10):
                        m.beam(face(-1.28,j,.12),face(1.28,j,.12),.12,shade)

    # Transept roses, pointed gables and clerestory bays.
    for sign in (-1,1):
        y = AXIS+sign*24
        frame = lambda u,z,p: (crossing+u,y+sign*p,z)
        points = [frame(-7.3,34,.10),frame(7.3,34,.10),frame(0,43.1,.10)]
        m.add(points,[(2,1,0) if sign > 0 else (0,1,2)],stone)
        rose(lambda u,z,p: frame(u,z+26.8,p+.09),6.1)
        pointed(lambda u,z,p: frame(u,z+.25,p+.09),6,10.8,shade)
        for x in range(-48,39,7 if lod < 2 else 14):
            if abs(x-crossing)<12:
                continue
            pointed(lambda u,z,p: (x+u,AXIS+sign*(7.51+p),22.4+z),3.25,10.65)
            if lod < 2:
                pointed(lambda u,z,p: (x+u,AXIS+sign*(17.52+p),4.5+z),3.2,10.4)

    # The flying arches stay hollow even in the skyline mesh.
    def buttress(x,y,outer_x,outer_y):
        m.block(outer_x,outer_y,FOUNDATION,2.25,3,20.5-FOUNDATION,stone,
                top=(1.68,1.89))
        m.block(outer_x,outer_y,20.5,2.08,2.2,1.06,pale)
        m.block(outer_x,outer_y,21.56,1.68,1.69,3.3,pale,top=(.13,.13))
        for z1,z2 in ((15.7,24.3),(19.9,33.25)):
            n = (11,6,4)[lod]
            curve = [(outer_x+(x-outer_x)*t,outer_y+(y-outer_y)*t,
                      z1+(z2-z1)*t**.55) for t in (i/n for i in range(n+1))]
            for a,b in zip(curve,curve[1:]):
                m.beam(a,b,1.25,stone,depth=.99)
                if lod == 0:
                    m.beam((a[0],a[1],a[2]+.57),(b[0],b[1],b[2]+.57),.47,pale)

    for sign in (-1,1):
        for x in range(-46,44,8):
            if abs(x-crossing)>11:
                buttress(x,AXIS+sign*7.1,x,AXIS+sign*20.8)
        for degrees in (18,44,70):
            a = math.radians(sign*degrees)
            buttress(40+11*math.cos(a),AXIS+8.7*math.sin(a),
                     40+26*math.cos(a),AXIS+20.5*math.sin(a))

    if lod == 2:
        silhouette_spire(m, crossing, AXIS, 40, 96, 7.6, 4.4, lead)
        return
    # Octagonal spire base, open lancets, needle, copper figures and finial.
    for z,r,h,next_radius,mat in ((40,5.1,5,4.85,lead),(45,4.85,1.05,4.4,seam),
                                  (64.3,3.35,1.4,2.95,lead),(65.7,2.95,28.45,.24,lead)):
        m.beam((crossing,AXIS,z),(crossing,AXIS,z+h),r*2,mat,sides=8,
               end_width=2*next_radius)
    for i in range(8):
        a = i*math.tau/8
        dx,dy = math.cos(a),math.sin(a)
        def at(r,z):
            return crossing+dx*r,AXIS+dy*r,z
        m.beam(at(4.5,45.55),at(3.35,64.9),.67,seam)
        m.beam(at(3.1,65.8),at(.23,94.2),.19,seam)
        for z,r,h in ((46,4.31,9.3), (55.0,3.8,11.8)):
            mid = a+math.pi/8
            x,y = math.cos(mid),math.sin(mid)
            frame = lambda u,v,p: (crossing+x*(r+p-.055*v)-y*u,
                                   AXIS+y*(r+p-.055*v)+x*u,z+v)
            pointed(frame,1.48,h,None,mould=seam)
            m.beam(frame(-.61,0,0),frame(-.16,h*.77,0),.26,lead)
            m.beam(frame(.61,0,0),frame(.16,h*.77,0),.26,lead)
        if lod == 0:
            for z in range(68,93,3):
                r = 2.95*(94.15-z)/28.45
                m.beam(at(r,z),at(r+.44,z+.4),.23,seam)
            if i%2:
                for j in range(4):
                    x,y,z = at(5.15+j*.92,47.5-j*1.07)
                    m.beam((x,y,z),(x,y,z+1.6),.61,copper,sides=8,end_width=.30)
                    m.beam((x,y,z+1.6),(x,y,z+1.94),.29,copper,sides=8)
    for z,r in ((54,4.21),(61.5,3.78)):
        for i in range(8):
            a,b = math.tau*i/8,math.tau*(i+1)/8
            m.beam((crossing+r*math.cos(a),AXIS+r*math.sin(a),z),
                   (crossing+r*math.cos(b),AXIS+r*math.sin(b),z),.53,seam)
    m.beam((crossing,AXIS,94),(crossing,AXIS,96),.24,copper,sides=8)
    m.beam((crossing-.51,AXIS,95.3),(crossing+.51,AXIS,95.3),.15,copper)


if __name__ == "__main__":
    export("notre-dame-de-paris", (135.91,79.39), build, grade=(-68,AXIS))
