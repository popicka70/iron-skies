"""Elizabeth Tower with its wartime unlit, black-painted clock stages."""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from gothic import face, lancet, pinnacle
from landmark_mesh import export, material
from masonry import section


SIZE = (13.962, 13.889)
GLYPHS = {
    "I": (((0, 0), (0, .39)),),
    "V": (((-.08, .39), (0, 0)), ((0, 0), (.08, .39))),
    "X": (((-.08, 0), (.08, .39)), ((.08, 0), (-.08, .39))),
}


def build(m, lod):
    stone = material("Soot-weathered Anston stone", (.49, .405, .305), .9)
    trim = material("Dressed clock tower tracery", (.64, .54, .41), .86)
    recess = material("Unlit openings", (.042, .049, .052), .45)
    cast = material("Black painted ironwork", (.025, .027, .026), .65, .25)
    opal = material("Unlit opal glass", (.73, .717, .653), .57)
    lead = material("Slate gables and spire", (.123, .135, .139), .74, .19)
    brass = material("Weathered gilding", (.39, .275, .105), .69, .31)

    def band(z, w):
        for dz, d, h in ((0, 0, .22), (.22, .37, .25), (.47, .12, .33)):
            m.block(0, 0, z+dz, w+d, w+d, h, trim)

    def gable(f, half, rise, offset=0):
        p = [(-half, 0), (half, 0), (0, rise)]
        m.prism([f(u, z, offset) for u, z in p],
                [f(u, z, offset+.5) for u, z in p], lead)
        for a,b in zip(p[1:]+p[:1], p):
            m.beam(f(*a, offset+.6), f(*b, offset+.6), .28, trim)

    m.block(0, 0, -6, 13.60, 13.60, 66.1, stone)
    for z, w in ((.8, 13.86), (5.5, 13.75), (17.1, 13.75), (32.9, 13.75),
                 (47.4, 13.75), (56.2, 13.8), (59.3, 14.0), (71.0, 14.05),
                 (74.0, 12.6), (81, 11.6)):
        band(z, w)
    m.block(0, 0, 60.1, 13.23, 13.23, 11.2, stone)
    m.block(0, 0, 71.2, 12.1, 12.1, 3.9, trim)
    m.block(0, 0, 75.05, 10.1, 10.1, 5.95, recess)
    section(m, 0, 0, [(80.85, 7.68), (82, 7.50), (86.2, 4.93),
                      (89.7, 3.5), (93.9, 1.65), (95.1, .61)], lead, 8, math.pi/8)
    section(m, 0, 0, [(94.8, .70), (95.23, .59), (95.64, .48),
                      (95.95, .53), (96.3, .04)], brass, (12, 8, 6)[lod])

    for nx, ny in ((1,0), (-1,0), (0,1), (0,-1)):
        def wall(depth, z):
            return face(nx*depth, ny*depth, z, nx, ny)

        shaft = wall(6.83, 0)
        for u in (-6.22, -4.25, 4.25, 6.22):
            m.beam(shaft(u, 5, .15), shaft(u, 58.8, .15), .58, trim, depth=.44)
        for z, h in ((7, 8.6), (20.2, 10.5), (35.7, 9.5), (49, 5.8)):
            for u in (-2.45, 0, 2.45):
                if lod == 2 and u:
                    continue
                lancet(m, lambda du, v, p: shaft(u+du, v+z, p),
                       1.55 if u else 1.82, h, recess, trim, lod, lights=2 if u else 3)
            if lod == 0:
                for u in (-5.35, 5.35):
                    m.beam(shaft(u, z, .24), shaft(u, z+h*.90, .24), .36, trim)
                    for v in (z+.32, z+h*.32, z+h*.64):
                        m.beam(shaft(u-.4, v, .12), shaft(u+.4, v, .12), .17, stone)
        for z in (18, 33.85, 48.35, 57.1):
            if lod < 2:
                for u in range(-5, 6):
                    m.beam(shaft(u, z, .23), shaft(u, z+.6, .23), .26, trim)

        # A 7 m dial with a black iron frame, opal panes and open radial tracery.
        f = wall(6.68, 65.85)
        n = (64, 40, 24)[lod]
        m.beam(f(0, 0, -.11), f(0, 0, .04), 7.50, cast, sides=n)
        m.beam(f(0, 0, .04), f(0, 0, .105), 6.80, opal, sides=n)
        for radius in (3.57, 2.78, 1.98, 1.14)[:(4,3,2)[lod]]:
            for i in range(n):
                a, b = math.tau*i/n, math.tau*(i+1)/n
                m.beam(f(radius*math.sin(a), radius*math.cos(a), .16),
                       f(radius*math.sin(b), radius*math.cos(b), .16), .075, cast)
        for i in range(12):
            a = i*math.tau/12
            u, v = math.sin(a), math.cos(a)
            m.beam(f(u*1.14, v*1.14, .16), f(u*2.15, v*2.15, .16), .075, cast)
            if lod < 2:
                for j, char in enumerate(("XII", "I", "II", "III", "IV", "V",
                                           "VI", "VII", "VIII", "IX", "X", "XI")[i]):
                    along = (j-.65)*.15
                    for (bx, by), (cx, cy) in GLYPHS[char]:
                        m.beam(f(u*(2.38+by)+v*(along+bx),
                                 v*(2.38+by)-u*(along+bx), .17),
                               f(u*(2.38+cy)+v*(along+cx),
                                 v*(2.38+cy)-u*(along+cx), .17), .068, cast)
        for angle, length, w in ((5*math.pi/6, 2.23, .21), (math.pi/6, 2.90, .15)):
            u, v = math.sin(angle), math.cos(angle)
            m.beam(f(-.39*u, -.39*v, .23), f(length*u, length*v, .23),
                   w, cast, end_width=.05)
        m.beam(f(0, 0, .22), f(0, 0, .33), .31, cast, sides=12)
        for x in (-5.0, 5.0):
            lancet(m, lambda u,v,p: f(u+x, v-3.1, p-.005),
                   1.50, 6.15, cast, trim, lod)
        for u in (-4.65, 0, 4.65):
            xx, yy, _ = wall(5.96, 0)(u, 74, 0)
            pinnacle(m, xx, yy, 74, .86, 2.9, trim, lod)

        belfry = wall(5.12, 75.35)
        for u in (-3.15, -1.05, 1.05, 3.15):
            f = lambda du, v, p: belfry(du+u, v, p)
            lancet(m, f, 1.83, 5.25, recess, trim, lod)
            for i in range((9, 4, 2)[lod]):
                z = .35+i*4/(9, 4, 2)[lod]
                m.beam(f(-.77, z, .28), f(.77, z, .28), .15, cast, depth=.27)
        gable(wall(5.16, 81.15), 3.37, 5.0)
        if lod < 2:
            lancet(m, wall(5.73, 81.75), 1.75, 2.9, cast, trim, lod)
    for x in (-6.1, 6.1):
        for y in (-6.1, 6.1):
            m.block(x, y, -6, 1.48, 1.48, 63.8, stone, top=(1.34, 1.34))
            for z in (56.6, 69.25, 73.1):
                pinnacle(m, x, y, z, 1.5, 4.95, trim, lod)
            pinnacle(m, x*.86, y*.86, 80.4, 2.13, 9.2, trim, lod)
    if lod < 2:
        for i in range(8):
            a = math.tau*i/8+math.pi/8
            x, y = math.cos(a), math.sin(a)
            for z, r, h in ((83, 6.95, 1.5), (86.5, 4.78, 1.15), (90, 3.35, .9)):
                for da in (-.11, .11):
                    xx, yy = r*math.cos(a+da), r*math.sin(a+da)
                    m.beam((xx, yy, z), (xx-.43*x, yy-.43*y, z+h),
                           .17, brass, sides=6, end_width=.04)


if __name__ == "__main__":
    export("elizabeth-tower", SIZE, build, grade=(0, 0))
