"""Barry and Pugin's Palace of Westminster. The Clock Tower is a separate asset."""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from gothic import face, lancet, pinnacle as carved_pinnacle
from landmark_mesh import export, material
from london_common import hip_roof
from masonry import section


SIZE = (102.447, 273.186)


def build(m, lod):
    stone = material("Soot-weathered Anston stone", (.49, .405, .305), .9)
    trim = material("Worked limestone", (.61, .52, .405), .86)
    shade = material("Sheltered limestone", (.355, .295, .222), .94)
    glass = material("Unlit palace glazing", (.052, .06, .063), .50)
    lead = material("Grey lead roofing", (.21, .22, .219), .79, .18)
    roll = material("Roof standing seams", (.27, .267, .25), .81)
    soot = material("Unroofed Commons masonry", (.244, .207, .173), .95)

    def base(x, y, w, d, z):
        m.block(x, y, -6, w, d, z+6, stone)

    def band(x, y, w, d, z):
        for dz, inset, h in ((0, 0, .35), (.35, .50, .33), (.68, .18, .27)):
            m.block(x, y, z+dz, w+inset, d+inset, h, trim)

    def roof(x, y, w, d, z, h, *, east_west=False):
        def at(u, v, h):
            return (x+v, y-u, h) if east_west else (x+u, y+v, h)

        if east_west:
            w, d = d, w
        west, east = [at(u, -d/2, z) for u in (-w/2, w/2)]
        north_east, north_west = [at(u, d/2, z) for u in (w/2, -w/2)]
        a, b = at(0, -d/2, z+h), at(0, d/2, z+h)
        m.add([west, east, north_east, north_west, a, b],
              [(0, 1, 4), (1, 2, 5, 4), (2, 3, 5), (3, 0, 4, 5)], lead)
        m.beam(a, b, .34, roll)
        if lod < 2:
            n = max(1, int(d/(2.2, 5.5)[lod]))
            for i in range(1, n):
                v = -d/2+i*d/n
                for u in (-w/2, w/2):
                    m.beam(at(u, v, z+.10), at(0, v, z+h+.10), .14, roll)

    def parapet(x1, y1, x2, y2, z, *, tall=False):
        a, b = (x1, y1), (x2, y2)
        h = 2 if tall else 1.15
        m.beam((*a, z+.34), (*b, z+.34), .65, stone, depth=.68)
        m.beam((*a, z+h), (*b, z+h), .53, trim, depth=.35)
        count = max(1, int(math.dist(a, b)/(1.65, 3.3, 7)[lod]))
        for i in range(count):
            t = (i+.5)/count
            x, y = x1+(x2-x1)*t, y1+(y2-y1)*t
            m.block(x, y, z+.47, .65, .65, h-.32, shade)

    def range_(x, y, w, d, z, rise, *, cross=False):
        base(x, y, w, d, z)
        band(x, y, w+.16, d+.16, z-.7)
        roof(x, y, w+.38, d+.38, z+.2, rise, east_west=cross)

    def windows(f, z, w, h, lights=2):
        lancet(m, lambda u, v, p: f(u, v+z, p), w, h, glass, trim, lod, lights=lights)
        m.beam(f(-w*.54, z-.16, .20), f(w*.54, z-.16, .20), .28, trim)

    def pinnacle(x, y, z, w, h):
        carved_pinnacle(m, x, y, z, w, h, trim, lod, ornate=w >= 1.75)

    # Thames frontage, the two end pavilions, and lower riverside terrace.
    range_(31, -2, 18, 213, 25.8, 8)
    range_(19.8, -121.4, 60.8, 28, 27, 8, cross=True)
    range_(15.6, 116.1, 69, 28.5, 27, 7, cross=True)
    for y, sign in ((-135.4, -1), (130.35, 1)):
        parapet(-9, y, 49.5, y, 27)
        for i, x in enumerate(range(-6, 50, 5)):
            f = face(x, y+sign*.045, 0, 0, sign)
            m.block(x+2.35, y+sign*.23, 1.5, .76, .64, 25.5, trim,
                    top=(.52, .48))
            if lod < 2 or i % 2 == 0:
                windows(f, 4.1, 2.4, 4.9)
                windows(f, 10.75, 2.85, 8.6)
            if lod < 2:
                windows(f, 21.3, 2.3, 4.8)
                pinnacle(x+2.35, y+sign*.22, 27.1, 1.12, 3.05)
    for y, d, x, z in ((-121.4, 28, 50.2, 27), (-3.5, 210, 40, 25.8),
                       (116.1, 28.5, 50.1, 27)):
        parapet(x+.2, y-d/2, x+.2, y+d/2, z+.25)
        for low, high in ((2, 2.45), (8.24, 8.67), (18.35, 18.84)):
            m.block(x, y, low, .85, d, high-low, trim)
        n = round(d/5.15)
        for i in range(n):
            v = y-d/2+(i+.5)*d/n
            f = face(x+.06, v, 0, 1, 0)
            for u in (-2.32, 2.32):
                m.block(x+.32, v+u, 2.5, .82, .67, z-2.5, trim,
                        top=(.50, .47))
            if lod < 2 or i % 2 == 0:
                windows(f, 3.45, 2, 4.25)
                windows(f, 10.1, 3.05, 7.6, lights=3)
                if lod < 2:
                    windows(f, 20.25, 2.05, 4.4)
            if i % (1, 2, 3)[lod] == 0:
                pinnacle(x+.22, v+1.9, z+1, 1.15, 3.2)
    m.block(43.6, -2, -3.2, 7.4, 210, 4, stone)
    parapet(47.2, -106, 47.2, 103, 1.0)
    for y in (-132.9, -109, -59, -4.5, 50, 103.4, 129.5):
        xx = 49 if abs(y) >= 103 else 39.5
        m.block(xx, y, -6, 4.4, 4.4, 34, trim, top=(3.5, 3.5))
        pinnacle(xx, y, 28, 2.5, 7)

    # The courts break up the roofscape; the taller Palace spine connects them.
    for x, y, w, d, z, h, cross in (
        (17.5, -2.0, 10.1, 213, 23.8, 6, False),
        (4, -54, 18, 91, 26, 7.4, False),
        (5, 5, 21, 21, 28, 8, True),
        (6, 28, 18, 24, 26, 6, False),
        (-6, -107, 28, 18, 25, 7, True),
        (-24, -77, 41, 12, 24, 6, True),
        (-24, -40, 42, 12.5, 24, 6, True),
        (-14, 53, 12, 55, 24, 6.5, False),
        (-34.8, 74.2, 10.5, 18.1, 19.8, 7.0, False),
        (-27, 24, 14, 12, 21, 6.0, True),
        (3, 58, 18, 10, 23, 5, True),
        (0, 101, 42, 9.5, 25, 5.5, True),
        (-14, 125, 12, 20, 22, 5.5, False),
        (-15, 135, 9, 7, 18, 3.5, False),
        (-38, -57, 14, 109, 24, 7, False),
    ):
        range_(x, y, w, d, z, h, cross=cross)
        for sign in (-1, 1):
            if cross:
                parapet(x-w/2, y+sign*d/2, x+w/2, y+sign*d/2, z)
            else:
                parapet(x+sign*w/2, y-d/2, x+sign*w/2, y+d/2, z)
    for y in range(-107, -4, 5 if lod == 0 else 10):
        f = face(-45.04, y, 0, -1, 0)
        m.block(-45.3, y+2.25, 1, .9, .92, 24, trim, top=(.46, .5))
        windows(f, 5.75, 2.3, 5.2)
        windows(f, 13.9, 2.75, 8.0, lights=3)
        pinnacle(-45.35, y+2.25, 24.7, 1.45, 3.55)

    # Westminster Hall's steep roof/tall end window and the small central spire.
    range_(-18, 49.5, 22, 67, 18.5, 13)
    m.block(-18, 49.5, 18.3, 22, 67, .4, stone)
    for sign in (-1, 1):
        y = 49.5+sign*33.53
        m.prism([(-29, y-sign*.46, 18.5), (-7, y-sign*.46, 18.5), (-18, y-sign*.46, 31.5)][::-sign],
                [(-29, y, 18.5), (-7, y, 18.5), (-18, y, 31.5)][::-sign], stone)
        windows(face(-18, y+sign*.055, 0, 0, sign), 7.0, 9.2, 20.6, lights=5)
        for x in (-29.2, -6.8):
            m.block(x, y, -6, 2.65, 3, 27, trim, top=(1.8, 2.2))
            pinnacle(x, y, 21, 2.15, 5.5)
    for y in range(20, 82, 6):
        m.block(-29.5, y, -6, 1.8, 1.8, 24, trim, top=(.95, 1.25))
        if lod < 2:
            windows(face(-29.04, y-2.0, 0, -1, 0), 9, 2.55, 7.8)
    tx, ty = 9, 4
    section(m, tx, ty, [(27, 9), (34, 8.5), (39, 7.2), (43, 7.2)], stone, 8, math.pi/8)
    section(m, tx, ty, [(42, 7.45), (46, 6.0), (57, 3.8), (69, 1.3),
                         (78, .12)], lead, 8, math.pi/8)
    for i in range(8):
        a = i*math.tau/8
        x, y = math.cos(a), math.sin(a)
        pinnacle(tx+6.6*x, ty+6.6*y, 40.5, 1.62, 9.7)
        if lod < 2:
            windows(face(tx+6.82*x, ty+6.82*y, 0, x, y), 32.3, 2.7, 6.2)
    m.beam((tx, ty, 77), (tx, ty, 81), .22, trim)

    # The 1941 Commons loss is represented only as a roofless single chamber.
    # The surviving ranges remain roofed; no conjectural rubble pattern.
    hx, hy = (4, 81)
    for x in (hx-8.25, hx+8.25):
        m.block(x, hy, -6, 1.5, 24, 24.5, soot)
        m.block(x, hy, 18.5, 1.75, 24, .58, stone)
    for y in (hy-11.25, hy+11.25):
        m.block(hx, y, -6, 16, 1.5, 24.5, soot)
        m.block(hx, y, 18.5, 16, 1.75, .58, stone)
    m.block(hx, hy, -6, 16, 24, 6.5, soot)

    # Victoria Tower: layered square masonry and a flat, crenellated crown.
    vx, vy = -16.0, -121.5
    base(vx, vy, 23, 23, 78.4)
    for z, w in ((27, 23.9), (43.8, 23.9), (61.2, 24.35), (77.6, 25.8)):
        band(vx, vy, w, w, z)
    for nx, ny in ((1,0), (-1,0), (0,1), (0,-1)):
        f = face(vx+11.55*nx, vy+11.55*ny, 0, nx, ny)
        for u in (-8.4, -4.2, 0, 4.2, 8.4):
            for z, ht in ((31, 10.1), (46.6, 11.6), (64, 10.6)):
                if lod < 2 or u == 0:
                    windows(lambda du, v, p: f(u+du, v, p), z, 2.55, ht)
        for u in (-10.9, -6.4, -2.05, 2.05, 6.4, 10.9):
            a, b = f(u, 26, .21), f(u, 75.5, .21)
            m.beam(a, b, .61, trim, depth=.5)
        if nx == -1 or ny == -1:
            windows(f, .7, 9.2, 20.5, lights=3)
    for dx in (-11.55, 11.55):
        for dy in (-11.55, 11.55):
            x, y = vx+dx, vy+dy
            m.block(x, y, 21, 3.9, 3.9, 64.8, trim, top=(3.35, 3.35))
            for z in (44, 62, 74, 84):
                band(x, y, 4, 4, z)
            pinnacle(x, y, 85.65, 3.75, 12.85)
    for i in (-1, 1):
        parapet(vx-11.5, vy+i*12.5, vx+11.5, vy+i*12.5, 79, tall=True)
        parapet(vx+i*12.5, vy-11.5, vx+i*12.5, vy+11.5, 79, tall=True)
        for t in (-7.7, -3.9, 0, 3.9, 7.7):
            pinnacle(vx+t, vy+i*12.5, 80.6, 1.4, 4)
            pinnacle(vx+i*12.5, vy+t, 80.6, 1.4, 4)
    hip_roof(m, vx, vy, 78.5, 21, 21, 2.2, lead)
    m.beam((vx, vy, 80), (vx, vy, 97), .30, shade, sides=8)


if __name__ == "__main__":
    export("palace-of-westminster", SIZE, build, grade=(-38, -83))
