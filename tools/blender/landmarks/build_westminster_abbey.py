"""Westminster Abbey with its historic towers and a low crossing lantern."""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from gothic import face, lancet, pinnacle
from landmark_mesh import export, material
from london_common import gable_roof, hip_roof
from masonry import figure


SIZE = (160.715, 70.933)


def build(m, lod):
    stone = material("Weathered Westminster stone", (.445, .404, .343), .91)
    trim = material("Worked limestone", (.621, .567, .487), .87)
    lead = material("Lead roof", (.176, .191, .201), .8, .18)
    seam = material("Lead roll seams", (.24, .25, .261), .75, .2)
    glass = material("Unlit abbey glazing", (.038, .057, .072), .41, .12)
    vio = material("Unlit violet glazing", (.062, .045, .078), .41)

    def base(x, y, w, d, z):
        m.block(x, y, -6.5, w, d, z+6.5, stone)

    def band(x, y, z, w, d):
        m.block(x, y, z, w, d, .41, trim)
        m.block(x, y, z+.37, w+.38, d+.38, .32, trim)

    def window(f, w, h, *, lights=2):
        lancet(m, f, w, h, glass, trim, lod, lights=lights)
        m.beam(f(-w*.54, .01, .19), f(w*.54, .01, .19), .26, trim)

    def roof(a, b, y, half, z, ridge, *, across=False):
        def at(x, u, v):
            return (u, x, v) if across else (x, u, v)

        if across:
            p = [(y-half,z), (y+half,z), (y,ridge)]
            m.prism([at(a,u,v) for u,v in reversed(p)],
                    [at(b,u,v) for u,v in reversed(p)], lead)
        else:
            gable_roof(m, a, b, y, half, z, ridge, lead)
        m.beam(at(a,y,ridge), at(b,y,ridge), .30, seam)
        if lod < 2:
            for x in range(math.ceil(a+1), math.floor(b), (2,5)[lod]):
                for s in (-1, 1):
                    m.beam(at(x,y+s*half,z+.10), at(x,y,ridge+.10), .14, seam)

    # Nave, choir, north and south transepts on the measured cruciform plan.
    base(-17, -.5, 116, 28.5, 16.4)
    base(-17, -.5, 116, 15.0, 30)
    roof(-74.9, 41, -.5, 7.62, 30, 39.2)
    for sign in (-1, 1):
        roof(-74.1, 41, -.5+sign*11.1, 3.65, 16.4, 21.3)
        m.block(-16.5, -.5+sign*14.35, 15.65, 115, .65, .71, trim)
    base(4, .0, 24.7, 60.8, 29.8)
    roof(-30.4, 30.4, 4, 12.35, 29.8, 42, across=True)
    for sign in (-1, 1):
        y = sign*30.4
        x = 4
        top = face(x, y, 0, 0, sign)
        verts = [(-12.35,29.8),(12.35,29.8),(0,42)]
        m.prism([top(u,z,-.4) for u,z in verts],
                [top(u,z,.09) for u,z in verts], stone)
        for dx in (-11.6, 11.6):
            base(x+dx, y+sign*.55, 3.1, 4.3, 32.7)
            pinnacle(m, x+dx, y+sign*.62, 32.7, 2.15, 5.85, trim, lod)
        window(face(x, y+sign*.08, 1.0, 0, sign), 5.4, 10.1, lights=1)
        if sign == -1:
            window(face(x, y-.08, 13.45, 0, -1), 8.25, 16.3, lights=5)
        else:
            f = face(x, y+.14, 23.8, 0, 1)
            n = (48, 24, 16)[lod]
            for i in range(n):
                a, b = [t*math.tau/n for t in (i, i+1)]
                u, v = math.cos(a), math.sin(a)
                uu, vv = math.cos(b), math.sin(b)
                m.add([f(0,0,0), f(5.15*u,5.15*v,0), f(5.15*uu,5.15*vv,0)],
                      [(0,1,2)], glass if (i//4)%2 == 0 else vio)
                for r in (5.37, 4.45, 2.3)[:(3,3,2)[lod]]:
                    m.beam(f(r*u,r*v,.18), f(r*uu,r*vv,.18), .24, trim)
                if i % (3, 2, 2)[lod] == 0:
                    m.beam(f(.55*u,.55*v,.17), f(5.21*u,5.21*v,.17), .21, trim)

    # The lantern's short shell survives; no speculative burn or roof opening.
    m.block(4, 0, 37, 11.5, 11.0, 5.45, stone)
    band(4, 0, 41.9, 12, 11.48)
    hip_roof(m, 4, 0, 42.64, 10.6, 10.05, 2.0, lead)

    for x in (-58, -48, -38, -28, -18, 19, 28, 37):
        for side in (-1, 1):
            y = -.5+side*14.55
            base(x, y+side*1.05, 2.6, 4.1, 17.6)
            pinnacle(m, x, y+side*.66, 17.55, 1.6, 4.65, trim, lod)
            pts = [(x,y+side*.4,18.75), (x,y-side*2.7,22.0),
                   (x,y-side*5.45,23.22), (x,y-side*7.7,23.9)]
            for a,b in zip(pts, pts[1:]):
                m.beam(a,b,1.08,trim,depth=1.45)
            window(face(x-4.1, y+side*.04, 5.3, 0, side), 3.62, 9.0, lights=3)
            if lod < 2:
                window(face(x-4.1, -.5+side*7.57, 21.0, 0, side), 3.55, 8.2, lights=3)

    # The long Tudor Lady Chapel has a polygonal apse and tall flying piers.
    x0 = 66
    cap = [(x0+13.5*math.cos(a), 10.9*math.sin(a))
           for a in (math.pi*(i/12-.5) for i in range(13))]
    m.prism([(x,y,-6.5) for x,y in cap], [(x,y,26) for x,y in cap], stone)
    m.add([(x,y,26) for x,y in cap]+[(x0,0,31.7)],
          [(i,i+1,len(cap)) for i in range(len(cap)-1)], lead)
    base(52.5, 0, 27.1, 22.0, 26)
    roof(39, 66, 0, 11.05, 26, 31.7)
    for sign in (-1, 1):
        band(52.5, sign*10.75, 25.9, 27, 1)
        for x in (43.15, 50.8, 58.55, 65.7):
            window(face(x-2.6, sign*11.065, 6.3, 0, sign), 4.65, 16.6, lights=4)
            base(x, sign*12.1, 1.8, 2.6, 23.65)
            pinnacle(m, x, sign*12.2, 23.6, 1.8, 7.4, trim, lod)
    for a in (-1.20, -.62, 0, .62, 1.20):
        u, v = math.cos(a), math.sin(a)
        x, y = x0+13.5*u, 10.9*v
        window(face(x+.02*u, y+.02*v, 6.2, u, v), 3.6, 16.7, lights=3)
        x, y = x0+13.5*math.cos(a+.24), 10.9*math.sin(a+.24)
        base(x, y, 1.55, 1.55, 24)
        pinnacle(m, x, y, 24, 1.6, 6.9, trim, lod)

    # The west elevation has a tall traceried west window, not a rose.
    base(-71.8, -.4, 14.6, 11.6, 36)
    band(-71.8, -.4, 34.6, 15.1, 11.8)
    front = -79.16
    window(face(front, -.4, .82, -1, 0), 6.35, 11.65, lights=1)
    window(face(front, -.4, 14.0, -1, 0), 7.36, 18.3, lights=5)
    for i, y in enumerate((-3.9, -1.93, 0, 1.93, 3.9)):
        if lod < 2:
            figure(m, face(front-.15,y,0,-1,0), 0, 35.6, 1.72, trim, lod, i)
    for y in (-10.55, 9.75):
        base(-70.25, y, 14.7, 10.6, 46.7)
        m.block(-70.25, y, 46.7, 13.5, 10.2, 17.7, stone)
        for z, w, d in ((13.9,15.2,11.1), (34.25,15.2,11.3),
                        (45.7,15.0,11.1), (63.8,14.4,11.15)):
            band(-70.25, y, z, w, d)
        for nx, ny in ((1,0), (-1,0), (0,1), (0,-1)):
            depth = 6.75 if nx else 5.1
            width = 4.72 if nx else 4.9
            f = face(-70.25+nx*(depth+.045), y+ny*(depth+.045), 48.4, nx, ny)
            window(f, width, 13.45, lights=3)
            if lod == 0:
                for zz in range(1, 11):
                    m.beam(f(-width*.45,zz,.20), f(width*.45,zz,.20), .14, stone)
            depth = 7.35 if nx else 5.3
            f = face(-70.25+nx*(depth+.055), y+ny*(depth+.055), 17, nx, ny)
            if lod < 2:
                window(f, width, 12.85, lights=3)
            for u in (-2.9, 0, 2.9):
                x, yy, _ = f(u, 47.4, -.30)
                m.block(x, yy, 63.95, .9, .9, 1.95, trim)
        for dx in (-6.25, 6.25):
            for dy in (-4.65, 4.65):
                m.block(-70.25+dx, y+dy, 46.0, 1.81, 1.81, 17.9, trim)
                pinnacle(m, -70.25+dx, y+dy, 63.95, 1.57, 5.25, trim, lod)


if __name__ == "__main__":
    export("westminster-abbey", SIZE, build, grade=(-79.3, -.4))
