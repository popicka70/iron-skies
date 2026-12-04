"""Notre-Dame de Rouen, summer 1944; see docs/art/landmark-references.md."""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from gothic import face, lancet, pinnacle
from landmark_mesh import export, material
from masonry import figure, panel, pediment, section


SIZE = (145.721, 62.573)
BASE = -13
AXIS = 2.4
CROSS = -1.65
RIDGE = 43.0


def build(m, lod):
    wall = material("Rouen weathered chalk limestone", (.534, .484, .398), .95)
    trim = material("Chalk limestone dressings", (.670, .607, .503), .91)
    dark = material("Recesses and singed ashlar", (.202, .177, .145), .97,
                    double_sided=True)
    glass = material("Dark stained glazing", (.046, .059, .084), .41, .05,
                     double_sided=True)
    violet = material("Violet glass", (.074, .054, .091), .38, .08, double_sided=True)
    slate = material("Normandy slate and lead", (.144, .166, .176), .82, .13)
    seam = material("Lead roll flashing", (.258, .276, .272), .87, .21)
    iron = material("Alavoine's dark cast iron", (.113, .137, .126), .80, .41)
    copper = material("Marrou's copper clochetons", (.181, .259, .207), .75, .30)

    def base(x1, x2, y, w, top, stone=wall):
        x = (x1+x2)/2
        m.block(x, y, BASE, x2-x1, w, top-BASE, stone)
        m.block(x, y, 1.03, x2-x1+.31, w+.29, .49, trim)
        m.block(x, y, top-.77, x2-x1+.24, w+.27, .61, trim)

    def gabled(a, b, y, w, z, peak, *, cross=False):
        def at(x, u, v):
            return (u, x, v) if cross else (x, u, v)

        def end(x):
            points = [at(x, y-w/2, z), at(x, y+w/2, z), at(x, y, peak)]
            return points[::-1] if cross else points

        m.prism(end(a), end(b), slate)
        m.beam(at(a, y, peak), at(b, y, peak), .34, seam)
        if lod < 2:
            for x in range(math.ceil(a+1), math.floor(b), (2, 6)[lod]):
                for sign in (-1, 1):
                    m.beam(at(x, y+sign*w/2, z+.12), at(x, y, peak+.1), .11, seam)

    def window(f, u, z, w, h, glazing=glass, lights=2):
        lancet(m, lambda a, b, p: f(u+a, z+b, p), w, h, glazing, trim, lod, lights=lights)

    def ornament(f, lo, hi, z, h, n, *, figures=False):
        for i in range(n):
            u = lo+(hi-lo)*(i+.5)/n
            window(f, u, z, (hi-lo)*.76/n, h, dark, 1)
            if figures and lod < 2:
                figure(m, f, u, z+.26, h*.61, trim, lod, i, depth=.09)

    def rose(f, z, r):
        n = (36, 24, 12)[lod]
        for i in range(n):
            a, b = [j*math.tau/n for j in (i, i+1)]
            u, v = (math.cos(a), math.sin(a)), (math.cos(b), math.sin(b))
            m.add([f(0, z, .053), f(r*u[0], z+r*u[1], .053), f(r*v[0], z+r*v[1], .053)],
                  [(0, 1, 2)], (glass, violet)[i%2])
            for q in (r, .78*r, .29*r)[:(3, 3, 2)[lod]]:
                m.beam(f(q*u[0], z+q*u[1], .16), f(q*v[0], z+q*v[1], .16), .19, trim)
            if i%(3 if lod == 0 else 2) == 0:
                m.beam(f(.28*r*u[0], z+.28*r*u[1], .21), f(.94*r*u[0], z+.94*r*u[1], .21),
                       .19, trim)

    def pier(x, y, z, w, d):
        m.block(x, y, BASE, w, d, z-BASE, wall, top=(w*.58, d*.62))
        pinnacle(m, x, y, z, w*.72, 4.2, trim, lod)

    def flyer(x, y, x1, y1):
        pier(x, y, 22.4, 2.01, 2.27)
        n = (10, 6, 4)[lod]
        points = [(x+(x1-x)*t, y+(y1-y)*t, 18.5+15.0*t**.60)
                  for t in (i/n for i in range(n+1))]
        for p, q in zip(points, points[1:]):
            m.beam(p, q, .91, wall, depth=1.27)
            if lod < 2:
                m.beam((p[0], p[1], p[2]+.49), (q[0], q[1], q[2]+.49), .46, trim)

    base(-58.8, 37, AXIS, 32.5, 17.4)
    base(-64.1, 37.5, AXIS, 13.95, 32.65)
    gabled(-66.2, 38.3, AXIS, 14.4, 32.5, RIDGE)
    for sign, y in ((-1, -12.7), (1, 14.45)):
        gabled(-57.6, 35, y, 8.4, 17.05, 21.7)
        for x in (*range(-53, -15, 5), 21, 26, 31):
            if sign > 0 and -33 < x < 15:
                continue
            flyer(x, y+sign*2.35, x, AXIS+sign*6.72)
        for x in (*range(-56, -15, 5), 21, 26, 31):
            window(face(x, AXIS+sign*7.0, 0, 0, sign), 0, 20.25, 2.89, 11.5, glass, 3)
            if lod < 2:
                window(face(x, AXIS+sign*16.28, 0, 0, sign), 0, 4.1, 2.95, 11.55, glass, 3)
    base(-15.1, 13.2, -.55, 55.65, 24.7)
    base(-11.15, 10.1, -.62, 54.45, 32.7)
    gabled(-27.9, 26.65, CROSS, 17.35, 32.5, RIDGE, cross=True)
    for sign, y in ((-1, -28.42), (1, 26.65)):
        f = face(CROSS, y, 0, 0, sign)
        pediment(m, f, 9.55, 32.45, 12.02, wall, trim, 1.11)
        window(f, 0, .35, 7.6, 13.3, dark, 1)
        rose(f, 24.45, 5.73)
        for u in (-8.31, 8.31):
            window(f, u, 15.1, 2.3, 14.62, glass, 2)
        for x in (-13.6, -5.15, 4.47, 12.01):
            pier(x, y+sign*1.12, 31.6, 2.48, 3.43)
    # North courtyard side and south choir chapel.
    for x1, x2, y, w, z in ((-31, -23.8, 21.4, 9.5, 17.4),
                             (-26, 11.45, 23.8, 13.5, 13.2),
                             (10.4, 20.8, 19.2, 7.97, 16.4),
                             (10.9, 23.6, -16.3, 9.5, 16.5)):
        base(x1, x2, y, w, z)
        gabled(x1-.08, x2+.08, y, w+.31, z, z+w*.36)

    def chevet(rx, ry, z, top, peak):
        ring = [(34+rx*math.cos(t), AXIS+ry*math.sin(t))
                for t in (math.pi*(i/12-.5) for i in range(13))]
        outline = [(30, AXIS-ry), *ring, (30, AXIS+ry)]
        m.prism([(x, y, z) for x, y in outline], [(x, y, top) for x, y in outline], wall)
        m.add([(x, y, top) for x, y in ring]+[(34, AXIS, peak)],
              [(i, i+1, 13) for i in range(12)], slate)

    chevet(13.7, 16.12, BASE, 17.6, 22.1)
    chevet(9.7, 7.14, 17.4, 32.55, RIDGE)
    for x, y in ((37.7, -11.85), (36.65, 18.7)):
        section(m, x, y, [(BASE, 5.10), (16.15, 5.10), (20.6, 3.55)], wall, 8)
        section(m, x, y, [(20.6, 3.62), (25.1, .2)], slate, 8)
    base(42.4, 68.7, 3.82, 11.0, 18.8)
    gabled(42.4, 69, 3.82, 11.43, 18.63, 24.35)
    section(m, 67.7, 3.82, [(BASE, 5.37), (18.7, 5.37)], wall, 8, math.pi/8)
    section(m, 67.7, 3.82, [(18.7, 5.46), (24.35, .15)], slate, 8, math.pi/8)
    for sign in (-1, 1):
        for x in (48.5, 55.1, 61.0, 67.5):
            pier(x-1.6, 3.82+sign*5.56, 20.8, 1.26, 1.48)
            window(face(x, 3.82+sign*5.55, 0, 0, sign), 0, 4.5, 2.63, 12.9, glass, 3)
        for a in (.37, .82, 1.35):
            t = a*sign
            u, v = math.cos(t), math.sin(t)
            flyer(34+13.55*u, AXIS+18.0*v, 34+9.32*u, AXIS+6.84*v)

    # The wide Flamboyant screen incorporates open-looking arches and sculpture.
    base(-70.85, -57.0, AXIS, 38.1, 38.75)
    f = face(-70.9, AXIS, 0, -1, 0)
    rose(f, 26.1, 5.61)
    for u, w, h in ((-12.5, 6.87, 11.2), (0, 9.47, 14.65), (12.5, 6.87, 11.2)):
        for i in reversed(range((4, 2, 1)[lod])):
            window(lambda a, b, p: f(a, b, p+i*.25+.1), u, .30, w+.81*i, h+.63*i, dark, 1)
        pediment(m, lambda a, b, p: f(u+a, b, p+.43), w*.65, h*.66, h*.71, wall, trim, .70)
        window(lambda a, b, p: f(a, b, p+.81), u, .35, w, h*.82, dark, 1)
    for z, h, saints in ((15.9, 4.47, True), (33.0, 5.54, True), (39.0, 6.41, False)):
        # A shallow blind arcade where it borders the rose.
        for a, b in ((-19,-7.2), (7.2,19)) if z < 35 else ((-19,19),):
            n = (9, 6, 3)[lod]
            ornament(f, a, b, z, h, n, figures=saints)
    for u in (-18.7, -8.13, 8.13, 19.0):
        px, py, _ = f(u, 0, .68)
        pier(px, py, 41.07, 2.05, 2.41)

    for x, y, top, butter in ((-60.05, -22.83, 75.0, True), (-65.15, 23.15, 72.1, False)):
        base(x-6.46, x+6.46, y, 14.0, 42.8)
        m.block(x, y, 42.4, 12.65, 13.25, 24.7 if butter else 25.9, wall)
        for z in (16.0, 30.4, 42.15, 51.08, 67.11 if butter else 67.94):
            m.block(x, y, z, 13.2, 13.83, .67, trim)
        for nx, ny in ((-1,0), (1,0), (0,-1), (0,1)):
            b = face(x+6.36*nx, y+6.68*ny, 0, nx, ny)
            for u in (-2.62, 2.62):
                window(b, u, 51.69, 3.39, 13.17, dark, 2)
                if butter:
                    window(b, u, 30.93, 3.32, 9.73, glass, 3)
                elif lod < 2:
                    panel(m, lambda a, z, p: b(u+a, 33+z, p), 2.81, 0, 6.91, dark, trim, lod)
            if lod == 0:
                ornament(b, -6.0, 6.0, 46.25, 3.91, 6)
            if not butter:
                m.block(x+6.39*nx, y+6.54*ny, 68.15, .81 if nx else 13.3,
                        .81 if ny else 13.3, top-68.15, wall)
        if butter:
            # Octagonal stone crown rather than a roof or a pointed spire.
            section(m, x, y, [(66.8, 7.02), (69.25, 7.32)], trim, 8)
            for j in range(8):
                a = j*math.tau/8
                px, py = x+6.23*math.cos(a), y+6.23*math.sin(a)
                pinnacle(m, px, py, 68.64, 1.52, top-68.64, trim, lod)
                b = j*math.tau/8+math.pi/8
                f1 = face(x+6.48*math.cos(b), y+6.48*math.sin(b), 69.12, math.cos(b), math.sin(b))
                m.beam(f1(-2.20, 1.38, 0), f1(2.20, 1.38, 0), .51, trim)
        else:
            m.block(x, y, 68.13, 11.65, 12.64, .18, dark)

    # Flamboyant crossing lantern below the open cast-iron spire.
    m.block(CROSS, AXIS, 37.2, 13.75, 14.04, 13.85, wall)
    for nx, ny in ((-1,0), (1,0), (0,-1), (0,1)):
        f2 = face(CROSS+6.89*nx, AXIS+7.035*ny, 0, nx, ny)
        for u in (-2.0, 2.0):
            window(f2, u, 39.05, 2.82, 10.4, dark, 2)
    for x in (CROSS-6.12, CROSS+6.12):
        for y in (AXIS-6.1, AXIS+6.1):
            section(m, x, y, [(49, 1.99), (56.2, 2.21), (58.45, 2.03),
                              (69.4, .94), (79.6, .18)], copper, 8, math.pi/8)
            pinnacle(m, x, y, 56.25, 1.73, 7.6, trim, lod)
    levels = ((50.75, 6.9), (57.6, 6.48), (66.3, 5.88), (77.4, 5.12), (88.5, 4.41),
              (99.5, 3.55), (110.9, 2.72), (121.25, 1.97), (132.3, 1.18), (145.1, .35))
    for i in range(8):
        a = i*math.tau/8+math.pi/8
        b = a+math.tau/8

        def at(r, z, u):
            return (CROSS+r*((1-u)*math.cos(a)+u*math.cos(b)),
                    AXIS+r*((1-u)*math.sin(a)+u*math.sin(b)), z)

        for j, ((z1, r1), (z2, r2)) in enumerate(zip(levels, levels[1:])):
            w = max(.13, .112*r1)
            m.beam(at(r1, z1, 0), at(r2, z2, 0), w, iron, sides=(8, 6, 4)[lod])
            m.beam(at(r1, z1, 0), at(r1, z1, 1), w*.78, iron)
            for sign in (-1, 1):
                p = (1+sign)*.5
                q = .50+.24*sign
                m.beam(at(r1, z1, p), at(r2*.67+r1*.33, z2*.67+z1*.33, q), w*.43, iron)
                m.beam(at(r2*.67+r1*.33, z2*.67+z1*.33, q), at(r2, z2, .5), w*.43, iron)
            if lod < 2 and j < 8:
                m.beam(at(r1, z1, .5), at(r2*.56+r1*.44, z2*.56+z1*.44, .5), w*.46, iron)
                m.beam(at(r1, z1+1.12, .14), at(r1, z1+1.12, .86), w*.49, iron)
            if lod == 0:
                for t in (.27,.57,.81):
                    m.beam(at(r1+(r2-r1)*t, z1+(z2-z1)*t, 0),
                           at(r1+(r2-r1)*t+.27, z1+(z2-z1)*t+.42, 0), .17, iron)
    m.beam((CROSS, AXIS, 144.55), (CROSS, AXIS, 151), .36, iron, sides=8, end_width=.16)
    m.beam((CROSS-1.34, AXIS, 148.89), (CROSS+1.34, AXIS, 148.89), .22, iron)


if __name__ == "__main__":
    export("rouen-cathedral", SIZE, build, grade=(-71.7, AXIS))
