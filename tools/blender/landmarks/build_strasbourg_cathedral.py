"""Strasbourg Cathedral with the open Hültz spire and wartime roof finish."""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from gothic import face, lancet, pinnacle
from landmark_mesh import export, material
from masonry import figure, panel, pediment, section, silhouette_spire


SIZE = (112.353, 80.095)
AXIS = 1.15
GROUND = -12.0
RIDGE = 43.1


def build(m, lod):
    wall = material("Weathered red Vosges sandstone", (.482, .291, .221), .94)
    trim = material("Pink sandstone dressings", (.613, .406, .316), .91)
    ashlar = material("Rose-brown nave ashlar", (.437, .286, .225), .94)
    dark = material("Sheltered sandstone", (.210, .122, .089), .95, double_sided=True)
    glass = material("Unlit stained glass", (.036, .050, .071), .38, .08, double_sided=True)
    violet = material("Violet glass", (.061, .041, .082), .38, .08, double_sided=True)
    lead = material("Matte wartime-painted roofing", (.173, .183, .157), .92, .08)
    seam = material("Roof standing seams", (.233, .244, .211), .89, .11)

    def base(a, b, y, d, z, stone=wall):
        x = (a+b)/2
        m.block(x, y, GROUND, b-a, d, z-GROUND, stone)
        m.block(x, y, 1.16, b-a+.3, d+.25, .6, trim)
        m.block(x, y, z-.91, b-a+.3, d+.34, .68, trim)

    def gabled(a, b, y, w, low, high, *, cross=False):
        def at(x, u, z):
            return (u, x, z) if cross else (x, u, z)

        def end(x):
            points = [at(x, y-w/2, low), at(x, y+w/2, low), at(x, y, high)]
            return points[::-1] if cross else points

        m.prism(end(a), end(b), lead)
        m.beam(at(a, y, high), at(b, y, high), .27, seam)
        if lod < 2:
            for x in range(math.ceil(a+1), math.floor(b), (2, 6)[lod]):
                for d in (-1, 1):
                    m.beam(at(x, y+d*w/2, low+.09), at(x, y, high+.08), .107, seam)

    def window(f, u, z, w, h, glazing=glass, lights=2):
        lancet(m, lambda a, b, p: f(u+a, z+b, p), w, h, glazing, trim, lod, lights=lights)

    def rose(f, u, z, r):
        n = (48, 24, 16)[lod]
        for i in range(n):
            a, b = [j*math.tau/n for j in (i, i+1)]
            c, s, d, t = math.cos(a), math.sin(a), math.cos(b), math.sin(b)
            m.add([f(u, z, .06), f(u+r*c, z+r*s, .06), f(u+r*d, z+r*t, .06)], [(0,1,2)],
                  (glass, glass, violet)[i%3])
            for q in (r, .89*r, .60*r, .20*r)[:(4, 3, 2)[lod]]:
                m.beam(f(u+q*c, z+q*s, .22), f(u+q*d, z+q*t, .22), .18, trim)
            if i%(3 if lod == 0 else 2) == 0:
                m.beam(f(u+.20*r*c, z+.20*r*s, .22), f(u+.95*r*c, z+.95*r*s, .22), .21, trim)

    def pier(x, y, z, w, d):
        m.block(x, y, GROUND, w, d, z-GROUND, ashlar, top=(w*.75,d*.72))
        pinnacle(m, x, y, z, w*.72, 4.12, trim, lod)

    # Nave, lateral chapels, transept, Romanesque apse and adjoining ranges.
    base(-40.3, 24.7, AXIS, 49.4, 17.5, ashlar)
    base(-35.25, 4.6, AXIS, 58.2, 13.6, ashlar)
    base(-45.1, 41.9, AXIS, 16.8, 34.05, ashlar)
    gabled(-43.8, 41.9, AXIS, 17.4, 33.85, RIDGE)
    for sign in (-1,1):
        gabled(-39.6, 8.6, AXIS+sign*16.52, 16.65, 17.35, 22.0)
        gabled(-35.19, 4.5, AXIS+sign*26.7, 5.31, 13.47, 17.26)
        for x in (-34.8,-27.5,-20.4,-13.1,-5.7,1.3):
            y = AXIS+sign*24.3
            pier(x,y,21.5,1.88,2.0)
            n = (9,5,3)[lod]
            pts = [(x,y-sign*16.2*t,19.5+14.2*t**.63) for t in (j/n for j in range(n+1))]
            for a,b in zip(pts,pts[1:]):
                m.beam(a,b,.72,ashlar,depth=.99)
            window(face(x+3.6,AXIS+sign*8.46,0,0,sign),0,21.39,4.14,10.96,glass,3)
            if lod < 2:
                window(face(x+3.6,AXIS+sign*29.12,0,0,sign),0,4.8,3.8,7.63,glass,3)
    base(1.05, 24.85, .39, 73.5, 28.5)
    gabled(-36.36, 37.14, 12.95, 22.9, 28.39, 41.65, cross=True)
    for sign, y in ((-1,-36.39),(1,37.18)):
        f = face(12.95,y,0,0,sign)
        pediment(m,f,11.65,28.28,13.4,wall,trim,.84)
        for u in (-5.85,5.85):
            rose(f,u,24.0,3.48)
            panel(m,lambda a,b,p:f(u+a,b+.38,p),5.08,0,8.2,dark,trim,lod)
        for u in (-9.0,-3.0,3.0,9.0):
            window(f,u,11.2,2.49,8.4)
        for x in (2.96,23.30):
            pier(x,y,34.3,2.35,2.5)
    for a,b,y,d,h in ((23.9,41.7,31.0,17.35,17.65), (41.7,52.4,30.9,11.3,16.3),
                       (41.0,55.16,-33.5,12.25,16.0), (33.0,55.73,15.46,12.57,19.0),
                       (24.3,47.1,-21.0,15.1,19.3)):
        base(a,b,y,d,h,ashlar)
        gabled(a-.13,b+.13,y,d+.39,h,h+d*.39)
    section(m, 43.9, AXIS, [(GROUND,11.52),(21.54,11.52),(24.8,11.4)], wall, 16)
    section(m, 43.9, AXIS, [(24.8,11.69),(32.4,.15)], lead,16)
    for i in range(-2,3):
        a = i*math.pi/6
        nx,ny = math.cos(a),math.sin(a)
        f = face(43.9+11.52*nx,AXIS+11.52*ny,0,nx,ny)
        panel(m,f,2.23,7.45,17.62,glass,trim,lod)

    # The low, broad Klotz crossing is subordinate to the west platform.
    x,y = 12.95,AXIS
    section(m,x,y,[(38,9.4),(43.62,9.2),(51.0,8.12),(54.1,8.28)],wall,8,math.pi/8)
    section(m,x,y,[(54.1,8.5),(56.7,7.41),(61.6,4.51),(65.7,1.13)],lead,8,math.pi/8)
    section(m,x,y,[(65.5,1.02),(68.0,.90),(70.16,.11)],seam,8)
    for i in range(8):
        a = i*math.tau/8
        nx,ny = math.cos(a),math.sin(a)
        f = face(x+7.82*nx,y+7.82*ny,0,nx,ny)
        panel(m,f,2.42,46.17,51.61,glass,trim,lod)

    # The west screen, including the 13.6 m wheel and open gallery.
    base(-52.3,-35.15,AXIS,50.2,48.4)
    m.block(-43.75,AXIS,48.0,17.1,48.9,17.9,wall)
    for z in (14.3,20.3,42.1,47.2,62.6,65.60):
        m.block(-44.05,AXIS,z,17.5,50.85,.64,trim)
    f = face(-52.37,AXIS,0,-1,0)
    rose(f,0,32.51,6.8)
    for u,w,h in ((-15.31,7.52,13.3),(0,9.17,16.8),(15.31,7.52,13.3)):
        for k in reversed(range((4,2,1)[lod])):
            window(lambda a,b,p:f(a,b,p+.24*k+.08),u,.22,w+.74*k,h+.68*k,dark,1)
        pediment(m,lambda a,b,p:f(u+a,b,p+.52),w*.66,h*.72,h*.75,wall,trim,.69)
        window(lambda a,b,p:f(a,b,p+.82),u,.21,w,h*.79,dark,1)
        if lod < 2:
            for i in (-2,-1,1,2):
                figure(m,f,u+math.copysign(w*.41+abs(i)*.54,i),2.6+abs(i)*.52,2.29,
                       trim,lod,i,depth=.64)
    for u in (-22.1,-9.6,9.6,22.1):
        px,py,_ = f(u,0,1.44)
        pier(px,py,61.91,2.7,3.45)
    for u in (-16.5,16.5):
        window(f,u,22.06,5.19,18.3,glass,4)
    for z,h,n in ((43.0,3.63,(24,16,8)[lod]),(49.1,12.85,(16,10,6)[lod])):
        for i in range(n):
            u = 46.7*((i+.5)/n-.5)
            window(f,u,z,46.7*.77/n,h,dark,2 if lod == 0 else 1)
    upper_screen = face(-52.71,AXIS,0,-1,0)
    pediment(m, upper_screen, 6.8, 41.9, 14.2, wall, trim, .78)
    rose(upper_screen, 0, 46.7, 2.26)
    for u in (-22.0,-11.4,11.4,22.0):
        x1,y1,_ = upper_screen(u,0,.24)
        m.beam((x1,y1,42.2),(x1,y1,62.52),.4,trim)
        pinnacle(m,x1,y1,62.52,.79,3.36,trim,lod)
    for u in range(-23,25,2 if lod < 2 else 4):
        m.block(-52.5,AXIS+u,66.1,1.05,.86,1.76,trim)

    # Hültz's northern octagon and continuous open spiral stairs in the spire.
    x,y = -43.0,AXIS+13.15
    if lod == 2:
        section(m,x,y,[(65.7,9.8),(72.35,8.95),(101.37,8.21)],wall,8,math.pi/8)
        silhouette_spire(m, x, y, 100, 142.11, 8.45, 5.1, wall)
        return
    section(m,x,y,[(65.7,9.8),(69.05,9.15),(72.35,8.95)],wall,8,math.pi/8)
    section(m,x,y,[(99.0,8.22),(100.28,8.5),(101.37,8.21)],trim,8,math.pi/8)
    for i in range(8):
        a = i*math.tau/8+math.pi/8
        nx,ny = math.cos(a),math.sin(a)
        m.beam((x+8.94*nx,y+8.94*ny,71.9),(x+8.12*nx,y+8.12*ny,100.28),1.46,wall,sides=8)
        b = a+math.pi/8
        cx,cy = math.cos(b),math.sin(b)
        f1 = face(x+7.88*cx,y+7.88*cy,0,cx,cy)
        window(f1,-1.62,73.0,2.86,23.8,dark,2)
        window(f1,1.62,73.0,2.86,23.8,dark,2)
        if lod < 2:
            for z in (79.8,87.7,94.1):
                m.beam(f1(-2.87,z,.17),f1(2.87,z,.17),.37,trim)
        tx,ty = x+9.7*nx,y+9.7*ny
        pinnacle(m,tx,ty,77.92,1.99,13.71,trim,lod)

    tiers = ((100.0,8.45),(105.4,7.62),(111.1,6.42),(117.0,5.32),
             (122.7,4.07),(128.9,2.96),(134.0,1.77),(138.4,.85))
    for i in range(8):
        a,b = [k*math.tau/8+math.pi/8 for k in (i,i+1)]

        def at(t,z,r):
            return (x+r*((1-t)*math.cos(a)+t*math.cos(b)),
                    y+r*((1-t)*math.sin(a)+t*math.sin(b)),z)

        for j, ((z1,r1),(z2,r2)) in enumerate(zip(tiers,tiers[1:])):
            width = max(.26,.108*r1)
            m.beam(at(0,z1,r1),at(0,z2,r2),width,wall,sides=(8,6,4)[lod])
            m.beam(at(0,z1,r1),at(1,z1,r1),width*.77,trim)
            for d in (-1,1):
                u=.5+d*.42
                v=.5+d*.28
                mid=at(v,z1+.60*(z2-z1),r1+.60*(r2-r1))
                m.beam(at(u,z1,r1),mid,width*.65,trim)
                m.beam(mid,at(.5,z2-.23,r2+.07),width*.66,trim)
            if j < 5:
                phase = (i+j*.25)*math.tau/8+math.pi/8
                rr = (r1+r2)*.51
                tx,ty = x+rr*math.cos(phase),y+rr*math.sin(phase)
                pinnacle(m,tx,ty,z1+.5,width*1.52,min(5.7,z2-z1+.70),trim,lod)
            if lod < 2:
                m.beam(at(.18,z1+.6,r1),at(.78,z1+.57*(z2-z1),r1+.57*(r2-r1)),
                       width*.54,wall)
    section(m,x,y,[(138.2,.88),(139.41,.63),(140.05,.72),(141.0,.29)],trim,8)
    m.beam((x,y,140.77),(x,y,142.11),.26,trim,sides=8)
    m.beam((x-.48,y,141.55),(x+.48,y,141.55),.18,trim)


if __name__ == "__main__":
    export("strasbourg-cathedral", SIZE, build, grade=(-53.85,AXIS))
