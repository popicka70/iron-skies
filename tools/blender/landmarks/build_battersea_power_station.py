"""Battersea in 1944: Station A and the incomplete north end of Station B."""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from gothic import face
from landmark_mesh import export, material
from london_common import hip_roof
from masonry import section


SIZE = (169.798, 160.416)


def build(m, lod):
    brick = material("Blockleys red-brown A Station brick", (.30, .150, .089), .94)
    brick_b = material("Blockleys B Station brick", (.264, .135, .089), .94)
    brick_trim = material("Moulded brick courses", (.357, .191, .116), .92)
    mortar = material("Soft straw mortar", (.404, .284, .184), .95)
    glass = material("Industrial glazing, unlit", (.039, .057, .065), .48, .16)
    steel = material("Painted steel glazing bars", (.129, .133, .127), .78, .2)
    slate = material("Weathered dark roofing", (.15, .16, .17), .84)
    concrete = material("Wartime buff concrete stack", (.631, .542, .396), .93)
    cap = material("Buff concrete chimney cap", (.684, .59, .448), .90)
    inside = material("Sooted open stack throat", (.104, .082, .063), .97)

    def base(x, y, w, d, z, mat):
        m.block(x, y, -6.5, w, d, z+6.5, mat)

    def slit(f, w, h, light=True):
        pts = [(-w/2, 0), (w/2, 0), (w/2, h), (-w/2, h)]
        m.add([f(u, z, .065) for u, z in pts], [(0,1,2,3)], glass)
        for a,b in zip(pts, pts[1:]+pts[:1]):
            m.beam(f(*a,.15), f(*b,.15), .22, brick_trim)
        if lod < 2:
            for u in (-w/4, 0, w/4) if lod == 0 else (0,):
                m.beam(f(u, 0, .14), f(u, h, .14), .118, steel)
            for z in range(1, math.ceil(h), (2,4)[lod]):
                m.beam(f(-w*.48, z, .15), f(w*.48, z, .15), .105, steel)
        if light:
            m.beam(f(-w*.52, 0, .33), f(w*.52, 0, .33), .26, mortar)

    plants = (
        (-73, 73, -15.75, 31.7, 45.8, brick, True),
        (-66, 65, -44.9, 26.65, 27.1, brick, False),
        (-61, 50.6, -68.7, 21.3, 21.7, brick, False),
        (-73, 9, 15.9, 31.8, 50.8, brick_b, True),
        (-71.8, 12.5, 44.6, 25.8, 27.8, brick_b, False),
        (-70.9, 14.5, 68.3, 20.25, 23.8, brick_b, False),
    )

    def range_(x0, x1, y, d, z, mat, large):
        x, w = (x0+x1)/2, x1-x0
        base(x, y, w, d, z, mat)
        for h, off, high in ((1.2,.35,.68), (7.5,.20,.43),
                             (z-1.6,.38,.48), (z-.65,.62,.65)):
            m.block(x, y, h, w+off, d+off, high, brick_trim)
        hip_roof(m, x, y, z-.04, w-.36, d-.4, 3.2 if large else 4.1,
                 slate, inset=.09)
        for s in (-1, 1):
            yy = y+s*d/2
            n = max(3, round(w/(7 if large else 6.35)))
            for i in range(n):
                xx = x0+(i+.5)*w/n
                p = x0+i*w/n
                covered = max((hh for a,b,cy,cd,hh,_,_ in plants
                               if a+.6 < xx < b-.6 and s*(cy-y) > 0
                               and abs(cy-s*cd/2-yy) < .8), default=0.0)
                if covered > z-2:
                    continue
                m.block(p+.4, yy, 1.8, .97, .81, z-1.85, brick_trim,
                        top=(.81,.68))
                if lod == 0:
                    for zz in range(max(3, math.ceil(covered)), int(z)-2, 2):
                        m.block(p+.4, yy+s*.34, zz, .97, .18, .13, mortar)
                if covered < 4.5 and ((large and lod < 2) or not large):
                    slit(face(xx, yy+s*.075, 4.5, 0, s), 2.8, 2.26, light=False)
                bottom = max(9.2, covered)
                if bottom < z-5.0 and (lod < 2 or i % 2 == 0):
                    slit(face(xx, yy+s*.09, bottom, 0, s),
                         3.37 if large else 3.93, z-4.0-bottom)
                if large and lod == 0 and covered < z-4.1:
                    slit(face(xx, yy+s*.08, z-4.1, 0, s), 2.95, 1.86, light=False)
        for s in (-1, 1):
            xx = x+s*(w/2+.065)
            n = max(3, round(d/6.1))
            for i in range(n):
                v = y+d*((i+.5)/n-.5)
                m.block(xx, v+d/(2*n), 1.45, .68, .87, z-1.3, brick_trim)
                slit(face(xx,v,8.85,s,0), 3.25, z-12.65)

    # The A plant is complete on the west (-Y). Station B's north (-X) rows
    # are higher at the boiler house and stop behind the south A wash tower.
    for row in plants:
        range_(*row)
    for x, y, w, d, z, mat in (
        (62,-53,18,8,18,brick), (-63,-61,13,12,16,brick),
        (-66,57,14,9,16,brick_b), (-69,-5,18,10,27,brick),
        (5,34,11,15,12,brick_b),
    ):
        base(x,y,w,d,z,mat)
        hip_roof(m,x,y,z,w+.32,d+.32,1.9,slate)
        slit(face(x,y-d/2-.073,2.1,0,-1),3.22,5.75)
    for x0,x1,y,z in ((-61,62,-16,48.6), (-62,-4,16,53.8),
                      (-55,54,-44.9,30.77), (-61,1,44.6,31.46)):
        for x in range(x0, x1, (8,13,25)[lod]):
            m.block(x,y,z,4.2,2.53,.81,steel)
            hip_roof(m,x,y,z+.76,4.35,2.64,.72,glass)

    # The north B stack is the third; the post-war south B stack is absent.
    for x, y, mat in ((-70,-24,brick), (70,-24,brick), (-70,25,brick_b)):
        for z, w, h, tw in ((-6.5,27.2,13.4,26.4), (6.9,25.9,27.8,24.5),
                            (34.7,24.45,7.8,21.9), (42.5,20.1,5.1,17.4),
                            (47.6,16.75,3.8,13.9)):
            m.block(x, y, z, w, w, h, mat, top=(tw,tw))
            m.block(x, y, z+h-.67, tw+.65, tw+.65, .56, brick_trim)
        for nx, ny in ((1,0), (-1,0), (0,1), (0,-1)):
            f = face(x+nx*13.1, y+ny*13.1, 0, nx, ny)
            for u in (-8.4,-5.7,5.7,8.4):
                m.beam(f(u,1.1,.24), f(u,34.8,-1.23), .69, brick_trim)
            if lod < 2:
                for u in (-2.3,2.3):
                    fn = lambda du, v, p: f(u+du, v+8.8, p-.43-v*.027)
                    slit(fn, 2.38, 17.7)
                for j in range(5 if lod == 0 else 3):
                    z = 36.3+j*1.03
                    m.beam(f(-9.8,z,-.75-j*.33), f(9.8,z,-.75-j*.33), .18, mortar)

        # A continuous fluted wall and an open throat, not horizontal hoops
        # along the shaft. Extra bands belong only at the rim.
        n = (112, 56, 20)[lod]
        profile = [(51.1,4.46), (51.65,4.48), (55.0,4.34),
                   (65,4.08), (76,3.79), (87,3.52), (97.5,3.21)]
        if lod == 2:
            profile = profile[::2]
        def ring(z, r, *, fluted=False):
            points = []
            for i in range(n):
                a = math.tau*i/n
                rad = r+(.15*(1+math.cos(28*a))/2 if fluted and lod < 2 else 0)
                points.append((x+rad*math.cos(a), y+rad*math.sin(a), z))
            return points

        def skin(rings, color):
            m.add([p for rr in rings for p in rr],
                  [(k*n+i, k*n+(i+1)%n, (k+1)*n+(i+1)%n, (k+1)*n+i)
                   for k in range(len(rings)-1) for i in range(n)], color)

        skin([ring(z,r,fluted=True) for z,r in profile], concrete)
        skin([ring(z,r) for z,r in ((97.5,3.30),(97.78,3.58),(98.47,3.58),
                                   (98.64,3.42),(99.35,3.42),(99.47,3.61),
                                   (100.55,3.61),(101.0,3.42),(101.0,2.87))], cap)
        skin([ring(101,2.87), ring(98,2.81), ring(94.5,2.75)], inside)
        section(m, x, y, [(94.45,2.76),(94.5,2.76)], inside, n)


if __name__ == "__main__":
    export("battersea-power-station", SIZE, build, grade=(0, -75))
