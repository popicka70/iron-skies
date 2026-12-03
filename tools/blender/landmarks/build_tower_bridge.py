"""Tower Bridge with closed bascules and the wartime battleship-grey steelwork."""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from gothic import face, lancet, pinnacle
from landmark_mesh import export, material
from masonry import section


SIZE = (321.107, 19.675)
TOWERS = 43
PIVOT = 33.25
ANCHOR = 123.6


def build(m, lod):
    stone = material("Portland stone cladding", (.54, .51, .44), .89)
    trim = material("Dressed bridge masonry", (.69, .65, .56), .85)
    shade = material("Cornish granite and sheltered stone", (.33, .31, .285), .93)
    steel = material("Battleship grey", (.222, .247, .255), .76, .23)
    plate = material("Battleship grey raised fasteners", (.281, .298, .30), .72, .24)
    road = material("Dark road paving", (.158, .146, .129), .92)
    lead = material("Lead and slate turret roofs", (.175, .194, .194), .79, .23)
    glass = material("Unlit bridge glazing", (.055, .061, .063), .46)

    def band(x, y, w, d, z):
        for dz, inset, h in ((0, 0, .34), (.34, .58, .36), (.70, .31, .22)):
            m.block(x, y, z+dz, w+inset, d+inset, h, trim)

    def beam(a, b, w, mat=steel, **kw):
        m.beam(a, b, w, mat, **kw)

    def rail(a, b, y, z, *, short=False):
        for off in (.2, .75, 1.26):
            beam((a, y, z+off), (b, y, z+off), .15 if short else .18)
        stride = (1.55, 3.85, 10.5)[lod]
        n = max(1, round((b-a)/stride))
        for i in range(n+1):
            x = a+(b-a)*i/n
            beam((x, y, z), (x, y, z+1.31), .18, plate)

    # Four separate roadway runs leave an actual joint between the bascule tips.
    for a, b, leaf in ((-158.5,-PIVOT,False), (-PIVOT,-.08,True),
                       (.08,PIVOT,True), (PIVOT,158.5,False)):
        x, length = (a+b)/2, b-a
        m.block(x, 0, 4.65 if leaf else 3.55, length, 14.45,
                1.45 if leaf else 2.55, steel)
        m.block(x, 0, 6.1, length, 10.8, .38, road)
        for sign in (-1, 1):
            y = sign*6.28
            m.block(x, y, 6.08, length, 1.9, .55, shade)
            rail(a+.06, b-.06, sign*7.27, 6.61)
            if leaf:
                beam((a, sign*5.15, 4), (b, sign*5.15, 4), .42)
                n = (12, 6, 3)[lod]
                for i in range(n):
                    xx = a+length*i/n
                    beam((xx, sign*5.15, 4), (xx+length/n, sign*5.15, 5.79), .30)
        if leaf:
            for i in range(1, (12, 6, 3)[lod]):
                u = a+i*length/(12, 6, 3)[lod]
                beam((u, -6.7, 4.12), (u, 6.7, 4.12), .31)

    def portal(tx, end):
        # An arch-shaped void rather than a dark decal across the roadway.
        n = (16, 10, 6)[lod]
        rise, span, spring = 5.45, 4.9, 14.7
        arc = [(span*math.cos(a), spring+rise*math.sin(a))
               for a in (i*math.pi/n for i in range(n+1))]
        top = 27.1
        outer = tx+end*9.30
        inner = outer-end*2.35
        for (u,z), (v,w) in zip(arc, arc[1:]):
            p = [(u,z), (v,w), (v,top), (u,top)]
            m.prism([(inner,y,h) for y,h in p][::-end],
                    [(outer,y,h) for y,h in p][::-end], stone)
            if lod < 2:
                p = [(u,z), (v,w), (v*1.14,w+.74), (u*1.14,z+.74)]
                m.prism([(outer-end*.11,y,h) for y,h in p][::-end],
                        [(outer+end*.36,y,h) for y,h in p][::-end], trim)
        m.block(outer, 0, 26.65, 1.1, 11.1, .65, trim)

    # The river piers and masonry towers have two tall legs each and a
    # connecting portal; the roadway and the space between the piers stay open.
    for tx in (-TOWERS, TOWERS):
        m.block(tx, 0, -12, 19.5, 19, 13.6, shade, top=(18.0, 17.5))
        m.block(tx, 0, .7, 19.3, 18.4, 3.18, shade)
        band(tx, 0, 19.25, 18.3, 2.1)
        for sign in (-1, 1):
            y = sign*7.19
            m.block(tx, y, 3.8, 18.0, 4.82, 47.2, stone)
            for z, w, d in ((8.5,18.3,4.90),(23.55,18.65,5.0),
                            (36.65,18.7,5.18),(49,19.05,5.28)):
                band(tx, y, w, d, z)
            for x in (tx-6.1, tx, tx+6.1):
                for z, h, w in ((10.2,10.4,2.1), (25.5,9.7,2.1), (38.2,8.75,2.15)):
                    if lod < 2 or x == tx:
                        lancet(m, face(x, sign*9.62, z, 0, sign),
                               w, h, glass, trim, lod, lights=3 if x == tx else 2)
            if lod == 0:
                for x in (tx-8.8, tx+8.8):
                    for j in range(15):
                        m.block(x, sign*9.63, 8.3+2.7*j, 1.55 if j%2 else .85,
                                .32, .56, trim)
        for end in (-1, 1):
            portal(tx, end)
            for y in (-7.15, 7.15):
                lancet(m, face(tx+9.02*end, y, 25.7, end, 0),
                       2.15, 9.5, glass, trim, lod)
        m.block(tx, 0, 27.05, 17.6, 16.9, 23.8, stone)
        band(tx, 0, 18.3, 17.8, 47.15)
        band(tx, 0, 19.05, 18.55, 50.4)
        m.block(tx, 0, 51.29, 17.4, 16.8, 3.18, stone, top=(15, 14.5))
        for end in (-1, 1):
            for side in (-1, 1):
                x, y = tx+end*6.96, side*6.7
                phase = math.pi/8
                section(m, x, y, [(36.4,2.29),(39,2.40),(49.55,2.40),
                                  (50.1,2.63),(51.0,2.62),(51.65,2.36),
                                  (55.9,2.36),(56.4,2.56),(57.1,2.45)], stone, 8, phase)
                section(m, x, y, [(57.1,2.47),(58.15,2.39),(60.55,1.56),
                                  (63.8,.64),(67.5,.075)], lead, (24,16,8)[lod], phase)
                for nx, ny in ((end,0), (0,side)):
                    lancet(m, face(x+nx*2.19, y+ny*2.19, 51.6, nx, ny),
                           1.55, 3.9, glass, trim, lod)
                if lod < 2:
                    section(m, x, y, [(65.0,.38),(65.5,.40),(66.1,.23)],
                            lead, (12,8)[lod])
        for sign in (-1, 1):
            for x in (tx-4.1, tx, tx+4.1):
                pinnacle(m, x, sign*8.15, 53.1, .95, 4.05, trim, lod)
            for x in (tx-4.2, tx+4.2):
                lancet(m, face(x, sign*9.63, 44.65, 0, sign),
                       2.3, 4.0, glass, trim, lod)

    # Two independent Victorian walkways with open lattice sides. No post-2014
    # glass floor; the floor is solid and the air gap between paths is real.
    for sign in (-1, 1):
        y = sign*5.82
        low, high, a, b = 38.3, 43.8, -34.5, 34.5
        m.block(0, y, low, b-a, 3.6, .59, steel)
        m.block(0, y, high, b-a, 3.67, .42, steel)
        for side in (-1, 1):
            yy = y+side*1.82
            for z in (low, low+.5, high, high+.44):
                beam((a, yy, z), (b, yy, z), .39, plate)
            n = (19, 11, 6)[lod]
            for i in range(n):
                x, next_x = a+(b-a)*i/n, a+(b-a)*(i+1)/n
                beam((x, yy, low), (x, yy, high), .32)
                beam((x, yy, low), (next_x, yy, high), .29)
                if lod < 2:
                    beam((next_x, yy, low), (x, yy, high), .22)
                    beam((x, yy, low+2.1), (next_x, yy, low+2.1), .16, plate)
                if lod == 0:
                    for z in (low+.6, high-.45):
                        m.block(x, yy, z, .43, .23, .42, plate)
            beam((b, yy, low), (b, yy, high), .32)
            rail(a, b, yy, high+.41, short=True)

    # Side-span chains extend all the way to shore abutments. They have depth,
    # link plates and hangers rather than the silhouette of a single wire.
    for end in (-1, 1):
        ax = end*ANCHOR
        m.block(ax, 0, -10, 9.6, 18.2, 14.1, shade)
        m.block(ax, 0, .2, 10.5, 18.8, 3.8, stone)
        for sign in (-1, 1):
            y = sign*7.6
            m.block(ax, y, 3.8, 7.65, 3.7, 13.5, stone, top=(5.4, 3.15))
            band(ax, y, 6.1, 3.23, 15.9)
            pinnacle(m, ax, y, 16.35, 2.25, 4, trim, lod)

            def at(t, dz=0, dy=0):
                return (end*(TOWERS+(ANCHOR-TOWERS)*t), y+dy,
                        42.8-57.8*t+32.8*t*t+dz)

            n = (24, 14, 8)[lod]
            for i in range(n):
                t, nt = i/n, (i+1)/n
                for dz in (-.68, .68):
                    beam(at(t, dz), at(nt, dz), .53, depth=.42)
                beam(at(t, -.68), at(t, .68), .52, plate)
                if lod < 2:
                    beam(at(t, -.65), at(nt, .65), .32)
                if lod == 0:
                    for d in (-.25, .25):
                        for k in (-.56, .56):
                            beam(at(t, k, d-.09), at(t, k, d+.09), .20, plate, sides=8)
                if i > 0 and i % (2 if lod == 0 else 1) == 0:
                    x, _, z = at(t)
                    beam((x, y, 6.17), (x, y, z-.52), .23 if lod < 2 else .35)
                    if lod == 0:
                        beam((x+.45*end, y, 6.17), (x+.45*end, y, z-.52), .15)


if __name__ == "__main__":
    export("tower-bridge", SIZE, build, grade=(0, 0))
