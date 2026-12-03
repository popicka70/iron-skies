"""St Paul's Cathedral: Wren's surviving exterior, without speculative damage."""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from landmark_mesh import export, material
from london_common import gable_roof
from masonry import column, figure, panel, pediment, section


SIZE = (157.363, 85.342)
ANGLE = math.radians(-11)


def plan(x, y):
    return (x*math.cos(ANGLE)-y*math.sin(ANGLE)-1,
            x*math.sin(ANGLE)+y*math.cos(ANGLE)+3)


def build(m, lod):
    stone = material("Weathered Portland stone", (.55, .51, .44), .89)
    trim = material("Carved Portland stone", (.69, .65, .56), .85)
    shade = material("Sheltered stone", (.37, .33, .28), .92)
    lead = material("Aged sheet lead", (.205, .23, .24), .73, .22)
    seam = material("Lead rolls", (.265, .28, .283), .72, .22)
    glass = material("Dark glazing", (.055, .068, .075), .48, double_sided=True)
    bronze = material("Gilt cross and ball", (.51, .35, .12), .56, .52)

    def base(x, y, w, d, z):
        m.block(x, y, -9, w, d, z+9, stone)

    def bands(x, y, w, d, z):
        for dz, inset, h in ((0, 0, .28), (.28, .5, .47), (.75, 1, .32)):
            m.block(x, y, z+dz, w+inset, d+inset, h, trim)

    def face(x, y, z, nx, ny):
        return lambda u, v, p: (x-ny*u+nx*p, y+nx*u+ny*p, z+v)

    def window(f, w, h):
        panel(m, f, w, 0, h, glass, trim, lod)
        m.beam(f(0, 0, .13), f(0, h-.18, .13), .17, trim)
        if lod == 0:
            for v in (h*.33, h*.63):
                m.beam(f(-w*.49, v, .12), f(w*.49, v, .12), .12, trim)
            for a in (-1, 1):
                m.beam(f(a*w*.48, 0, .29), f(a*w*.48, h-w/2, .29), .20, shade)

    def roof(a, b, y, half, eave, ridge):
        gable_roof(m, a, b, y, half, eave, ridge, lead)
        if lod < 2:
            for i in range(math.ceil(a+1), math.floor(b), (2, 5)[lod]):
                for sign in (-1, 1):
                    m.beam((i, y+sign*half, eave+.09), (i, y, ridge+.09), .12, seam)
        m.beam((a, y, ridge), (b, y, ridge), .32, seam)

    def rail(a, b, z):
        m.beam((*a, z), (*b, z), .42, trim)
        m.beam((*a, z+1.65), (*b, z+1.65), .47, trim)
        n = max(1, int(math.dist(a, b)/(1.1, 2.2, 6)[lod]))
        for i in range(n):
            t = (i+.5)/n
            x, y = (a[k]+(b[k]-a[k])*t for k in range(2))
            if lod == 0:
                section(m, x, y, [(z+.15, .16), (z+.43, .22), (z+.85, .12),
                                  (z+1.48, .18)], trim, 6)
            else:
                m.block(x, y, z+.13, .32, .32, 1.4, trim)

    # Nave and choir ranges, crossing, and the curved east apse.
    base(-3, 0, 135, 40, 17)
    base(-2, 0, 133, 28, 31)
    bands(-3, 0, 136, 41, 16.7)
    bands(-2, 0, 134, 29, 30)
    roof(-69, 64.5, 0, 14.3, 31.1, 39)
    for sign in (-1, 1):
        roof(-69, 65, sign*17.2, 3.9, 17.8, 24)
        rail((-53, sign*20.8), (63, sign*20.8), 17.7)
        for x in (-52, -43, -34, -25, -16, 29, 38, 47, 56, 64):
            for y, z, h in ((20, 4.5, 14.2), (14, 19, 10.7)):
                px = x-3.1
                m.block(px, sign*(y+.17), z-.8, 1.05, .94, h, trim)
                m.block(px, sign*(y+.23), z+h-1.6, 1.42, 1.15, .60, trim)
                if lod < 2 or y == 20:
                    window(face(x, sign*(y+.04), z, 0, sign), 2.75, h-2.2)
    apse = [(63+12.3*math.cos(a), 13.4*math.sin(a))
            for a in (math.pi*(i/(16, 10, 6)[lod]-.5) for i in range((16, 10, 6)[lod]+1))]
    m.prism([(x, y, -9) for x, y in apse], [(x, y, 31) for x, y in apse], stone)
    m.add([(x, y, 31) for x, y in apse]+[(63, 0, 39)],
          [(i, i+1, len(apse)) for i in range(len(apse)-1)], lead)
    for a in (-.88, -.44, 0, .44, .88):
        x, y = 63+12.3*math.cos(a), 13.4*math.sin(a)
        window(face(x, y, 12, math.cos(a), math.sin(a)), 2.25, 9.5)

    # Each transept terminates in a semicircular portico, not a nave-side screen.
    cx = 9
    base(cx, 0, 28, 67, 32)
    bands(cx, 0, 29, 68, 31)
    for sign in (-1, 1):
        for z, ext in ((.1, 1.7), (.63, .85), (1.16, 0)):
            section(m, cx, sign*31, [(z, 10+ext), (z+.53, 10+ext)], stone, (40, 24, 14)[lod])
        for i in range(6):
            a = math.pi*(.10+i*.16)
            column(m, cx+8.7*math.cos(a), sign*(31+8.7*math.sin(a)),
                   1.69, 17.2, .86, stone, trim, lod)
        for z, r in ((18.89, 9.8), (19.15, 10.25), (20.1, 10.25), (20.66, 9.75)):
            section(m, cx, sign*31, [(z, r), (z+.27, r)], trim, (40, 24, 14)[lod])
        section(m, cx, sign*31, [(20.9, 9.7), (22.0, 9.4), (23.0, 7.8),
                                 (24.2, 5.2), (25.1, .15)], lead, (40, 24, 14)[lod])
        window(face(cx, sign*33.53, 23.5, 0, sign), 5, 7.5)
        pediment(m, face(cx, sign*33.65, 0, 0, sign), 14.9, 32, 5.3, stone, trim, .75)

    # Two distinct storeys of paired columns, stepped parvis, and relief tympanum.
    base(-62, 0, 17, 34, 30)
    base(-61, 0, 18, 52, 33)
    for k in range(5):
        m.block(-70.5+k*.46, 0, .25*k, 14-1.0*k, 35-.45*k, .25, trim)
    for z, height, places, radius in ((1.25, 13.5, (-13,-10.65,-5.7,-3.35,3.35,5.7,10.65,13), .84),
                                      (16.15, 13.45, (-10.75,-8.25,-1.25,1.25,8.25,10.75), .76)):
        for y in places:
            column(m, -73.3, y, z, height, radius, stone, trim, lod)
        bands(-71.0, 0, z+height, 7.6, 31 if z < 2 else 26.4)
    for y in (-7.15, 0, 7.15):
        window(face(-70.54, y, 1.3, -1, 0), 3.65, 9.7)
    west = face(-75.07, 0, 0, -1, 0)
    pediment(m, west, 13.9, 30.55, 6.2, shade, trim, .85)
    if lod < 2:
        for i, u in enumerate((-8.5, -6.1, -3.1, 0, 3.1, 6.1, 8.5)):
            figure(m, west, u, 31, 4.3-abs(u)*.31, trim, lod, i, 1.08)
        for i, (y, z) in enumerate(((-13, 31), (0, 37.2), (13, 31))):
            figure(m, face(-74.55, y, 0, -1, 0), 0, z, 2.8, trim, lod, i)

    # Wren's two west bell towers: open-looking arches and ogee crowns.
    for y in (-25, 25):
        base(-61.8, y, 19, 17.7, 37)
        m.block(-61.8, y, 35, 15.4, 15.4, 18.5, stone)
        for z, w in ((15, 19.2), (29, 19.4), (36.2, 19.5), (51.7, 16.4)):
            bands(-61.8, y, w, w-.8, z)
        for nx, ny in ((1,0), (-1,0), (0,1), (0,-1)):
            f = face(-61.8+nx*7.72, y+ny*7.72, 39, nx, ny)
            window(f, 5.7, 12.35)
            if lod < 2:
                depth = 9.5 if nx else 8.85
                lower = face(-61.8+nx*(depth+.06), y+ny*(depth+.06), 0, nx, ny)
                for u in (-5.7, 5.7):
                    xx, yy, _ = lower(u, 1, .32)
                    m.block(xx, yy, 1, .95, .95, 34.9, trim)
                for z, h in ((4.8, 8.5), (17.2, 9.8)):
                    window(lambda u, v, p: lower(u, v+z, p), 3.8, h)
                for u in (-5.85, 5.85):
                    xx, yy, zz = f(u, -1.75, .37)
                    column(m, xx, yy, zz, 14.1, .71, stone, trim, lod)
                for v in range(1, 10):
                    m.beam(f(-2.6, v, .17), f(2.6, v, .17), .19, shade)
        section(m, -61.8, y, [(53, 7.4), (55, 6.6), (57.4, 5.7), (59, 4.3),
                              (60.7, 2.3), (62.3, 1.75), (64, 1.55)], lead, (48, 28, 16)[lod])
        section(m, -61.8, y, [(63.7, 1.78), (64.25, 1.84), (65.65, 1.19),
                              (66.3, .46), (68, .06)], trim, (16, 10, 6)[lod])

    # The peristyle has a proper round cornice and shaded inner wall. Every
    # fourth position is backed by a pier rather than a view into a solid box.
    n = (96, 48, 24)[lod]
    section(m, cx, 0, [(30, 20.25), (35.5, 20.25), (35.5, 21.3),
                        (37.1, 21.3), (37.6, 19.9), (39, 19.9)], stone, n)
    section(m, cx, 0, [(36, 16.4), (55.7, 16.4)], shade, n)
    for i in range(32):
        a = i*math.tau/32
        x, y = math.cos(a), math.sin(a)
        if i % 4 == 0:
            m.beam((cx+15.4*x, 15.4*y, 46.5), (cx+18.6*x, 18.6*y, 46.5),
                   2.45, stone, depth=16.5)
        column(m, cx+19*x, 19*y, 38.3, 16.5, .84, stone, trim, lod)
        if lod < 2:
            window(face(cx+16.45*x, 16.45*y, 42, x, y), 1.3, 7.8)
    section(m, cx, 0, [(54.8, 19.9), (55.4, 20.5), (55.9, 20.5),
                        (56.1, 19.8), (57.5, 19.8), (57.5, 20.75),
                        (58.3, 20.75), (58.65, 20.0), (60, 19.9),
                        (62, 18.5)], trim, n)
    if lod < 2:
        for i in range((96, 32)[lod]):
            a = i*math.tau/(96, 32)[lod]
            m.block(cx+19.7*math.cos(a), 19.7*math.sin(a), 58.55, .38, .38, 1.38, shade)

    profile = [(62, 18.55), (64, 18.8), (68, 18.5), (72, 17.8), (76, 16.5),
               (80, 14.6), (84, 11.8), (87, 8.8), (89.5, 5.6), (90.9, 4.4)]
    section(m, cx, 0, profile if lod < 2 else profile[::2]+profile[-1:], lead, n)
    ribs = (32, 16, 8)[lod]
    for i in range(ribs):
        a = i*math.tau/ribs
        x, y = math.cos(a), math.sin(a)
        path = [(cx+r*x, r*y, z+.14) for z, r in profile]
        for p, q in zip(path, path[1:]):
            m.beam(p, q, .31, seam, depth=.23)
    # Lantern: an inner dark core, paired pilasters, entablature, ball and cross.
    section(m, cx, 0, [(90.1, 5.0), (91.6, 4.5), (92, 3.23),
                        (101.0, 3.15), (102, 3.8)], shade, n//2)
    for i in range(8):
        a = i*math.tau/8
        for da in (-.12, .12):
            x, y = cx+3.56*math.cos(a+da), 3.56*math.sin(a+da)
            column(m, x, y, 92, 9.5, .43, stone, trim, lod)
    section(m, cx, 0, [(101.5, 4.03), (102.5, 4.03), (103, 3.4),
                        (104.5, 2.8), (106, 1.0)], trim, n//2)
    section(m, cx, 0, [(105.8, .68), (106.2, 1.04), (107, 1.12),
                        (107.55, .66)], bronze, (20, 12, 8)[lod])
    m.beam((cx, 0, 107.4), (cx, 0, 111), .31, bronze)
    m.beam((cx-1.35, 0, 109.85), (cx+1.35, 0, 109.85), .28, bronze)

    m.verts[:] = [(*plan(x, y), z) for x, y, z in m.verts]


if __name__ == "__main__":
    export("st-pauls-cathedral", SIZE, build, grade=plan(-76, 0))
