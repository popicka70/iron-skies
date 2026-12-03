"""Tower of London: White Tower, inner ward, and the river defences."""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from gothic import face, lancet
from landmark_mesh import export, material
from london_common import hip_roof
from masonry import panel, section


SIZE = (243.812, 209.352)


def build(m, lod):
    wall = material("Weathered Kentish ragstone", (.40, .365, .29), .93)
    white = material("White Tower Caen ashlar", (.57, .515, .405), .91)
    trim = material("Cut quoins and dressings", (.66, .601, .48), .87)
    shade = material("Deep unlit apertures", (.047, .044, .039), .75, double_sided=True)
    roof = material("Weathered lead and slate", (.164, .184, .185), .82, .15)
    timber = material("Dark timber framing", (.151, .099, .061), .91)
    render = material("Lime-plastered panels", (.614, .549, .434), .92)
    greensward = material("Inner ward turf", (.197, .237, .134), 1.0)
    paving = material("Ward paths and causeways", (.31, .284, .229), .96)

    def curtain(a, b, z, width):
        length = math.dist(a, b)
        dx, dy = ((b[i]-a[i])/length for i in range(2))
        m.beam((*a, (z-6)/2), (*b, (z-6)/2), width, wall, depth=z+6)
        m.beam((*a, z-.32), (*b, z-.32), width+.42, trim, depth=.55)
        n = max(1, round(length/(2.10, 4.2, 8.3)[lod]))
        for side in (-1, 1):
            nx, ny = -dy*side, dx*side
            for i in range(n):
                x, y = a[0]+dx*(i+.5)*length/n, a[1]+dy*(i+.5)*length/n
                p = (x+nx*(width*.5-.25), y+ny*(width*.5-.25), z+.63)
                m.beam((p[0]-.59*dx, p[1]-.59*dy, p[2]),
                       (p[0]+.59*dx, p[1]+.59*dy, p[2]), .69, wall, depth=1.48)
                if lod == 0:
                    m.beam((p[0]-.62*dx, p[1]-.62*dy, z+1.38),
                           (p[0]+.62*dx, p[1]+.62*dy, z+1.38), .77, trim, depth=.20)
            if lod == 0:
                for zz in (z-2.2, z-4.1):
                    m.beam((a[0]+nx*width*.49, a[1]+ny*width*.49, zz),
                           (b[0]+nx*width*.49, b[1]+ny*width*.49, zz), .18, white)

    def round_tower(x, y, r, h, *, covered=False):
        n = (28, 16, 10)[lod]
        section(m, x, y, [(-6, r*1.08), (1.3, r*1.08), (3.15,r),
                          (h-1.6,r), (h-1.31,r*1.055), (h,r*1.055)], wall, n)
        section(m, x, y, [(h-.36,r*1.07), (h+.18,r*1.07)], trim, n)
        count = (14, 8, 6)[lod]
        for i in range(count):
            a = i*math.tau/count
            nx, ny = math.cos(a), math.sin(a)
            px, py = x+nx*r*.96, y+ny*r*.96
            m.block(px, py, h, r*.31, r*.31, 1.62, wall)
            if lod == 0:
                m.block(px, py, h+1.55, r*.35, r*.35, .19, trim)
        if lod < 2:
            for i in range(8 if lod == 0 else 4):
                a = i*math.tau/(8 if lod == 0 else 4)
                nx, ny = math.cos(a), math.sin(a)
                for z, w, height in ((h-3.85,.86,1.9), (h*.36,.60,1.65)):
                    f = face(x+(r+.045)*nx, y+(r+.045)*ny, z, nx, ny)
                    panel(m, f, w, 0, height, shade, trim, lod, arched=False)
        if covered:
            section(m, x, y, [(h, r*.75), (h+1.35, r*.73), (h+4.8, .15)], roof, n)

    outer = [(117, 69), (104, 77), (53, 86), (25, 92), (-49, 102),
             (-108, 91), (-89, -29), (-84, -81), (-14, -100),
             (87, -64), (111, 58)]
    inner = [(73, 47), (44, 58), (-29, 66), (-71, 52), (-66, -19),
             (-61, -51), (-12, -76), (62, -49)]
    for outline, z, width in ((outer, 9.0, 3.3), (inner, 13.0, 4.1)):
        for a, b in zip(outline, outline[1:]+outline[:1]):
            curtain(a, b, z, width)
        for i, (x, y) in enumerate(outline):
            round_tower(x, y, 4.95 if width < 4 else 6.2,
                        z+(2.6 if i%2 else 4.1), covered=i in (3, 5))

    # Kept beneath grade: this surface fits the enceinte without paving over
    # the moat. Only the two occupied wards and the access paths rise above it.
    m.prism([(x, y, -2) for x, y in outer], [(x, y, -.12) for x, y in outer], paving)
    m.block(9, -14, -.25, 92, 82, .40, greensward)
    m.beam((-75, 38, .20), (81, 53, .20), 6.5, paving, depth=.20)
    m.beam((40, -44, .20), (39, 57, .20), 5.3, paving, depth=.20)

    # White Tower: three square corner turrets and the round NE stair turret.
    cx, cy = -14, 9
    m.block(cx, cy, -6, 36, 33, 27.1, white)
    for z, w, d, h in ((.8,37,34,.5),(6,36.4,33.4,.51),
                       (19.9,37.25,34.3,.52),(20.55,37.25,34.3,.60)):
        m.block(cx, cy, z, w, d, h, trim)
    hip_roof(m, cx, cy, 21.1, 34, 30, 2.85, roof, inset=.17)
    for x in (cx-17.5, cx+17.5):
        for y in (cy-15.35, cy+15.35):
            if x < cx and y < cy:
                section(m, x, y, [(-6,3.8),(20.1,3.8),(21.2,4.2),(25.2,4.15)],
                        white, (32,20,12)[lod])
                section(m, x, y, [(25.15,4.21),(25.7,3.85),(26.53,2.1),(27,.12)],
                        roof, (32,20,12)[lod])
            else:
                m.block(x, y, -6, 5.5, 5.5, 31.2, white)
                m.block(x, y, 23.4, 6.06, 6.06, .46, trim)
                hip_roof(m, x, y, 25.2, 6.16, 6.16, 1.8, roof, inset=.38)
    for nx, ny in ((1,0), (-1,0), (0,1), (0,-1)):
        extent = 18 if nx else 16.5
        f = face(cx+nx*(extent+.065), cy+ny*(extent+.065), 0, nx, ny)
        for u in (-11.6, -5.8, 0, 5.8, 11.6):
            for z, h in ((2.5,2.25), (7.4,4.12), (13.7,4.65)):
                if lod == 2 and (u or z == 2.5):
                    continue
                fn = lambda du, v, p: f(u+du, v+z, p)
                panel(m, fn, 2.05 if z > 3 else 1.39, 0, h, shade, trim, lod)
                if lod < 2:
                    m.beam(fn(0, .1, .17), fn(0, h-.21, .17), .19, trim)
                    m.beam(fn(-1.07, 0, .26), fn(1.07, 0, .26), .24, trim)
        if lod == 0:
            for z in range(1, 21):
                for a in range(-14+z%2, 15, 4):
                    m.beam(f(a, z, .023), f(a+2.25, z, .023), .10, trim, depth=.075)
        for u in range(-13, 14, (2, 4, 6)[lod]):
            x, y, _ = f(u, 21.0, .03)
            m.block(x, y, 20.9, 1.1, 1.1, 1.19, white)
            if lod == 0:
                m.block(x, y, 22.02, 1.18, 1.18, .21, trim)
    section(m, cx-14, cy+8, [(-6,6.6),(14.6,6.6),(15,6.94),
                            (17,5.9),(18.2,.15)], white, (32,20,12)[lod])

    # Principal timber and stone ranges. Keep the central ward open.
    for x, y, w, d, eave, rise, mat in (
        (34,48,42,13,9,7,render), (31,59,39,12,8,7,render),
        (-43,47,38,12,11,7,wall), (-53,29,12,29,11,7,wall),
        (-38,-32,37,13,12,7,white), (-8,-43,26,10,9,7,wall),
        (37,-38,37,13,11,8,white), (51,3,14,39,11,8,wall),
        (86,61,23,11,8,6,render), (-66,74,38,12,7,6,wall),
    ):
        m.block(x, y, -4.5, w, d, eave+4.5, mat)
        hip_roof(m, x, y, eave-.05, w+.55, d+.55, rise, roof)
        for side in (-1, 1):
            horizontal = w >= d
            f = (face(x, y+side*(d/2+.065), 0, 0, side) if horizontal else
                 face(x+side*(w/2+.065), y, 0, side, 0))
            half = (w if horizontal else d)/2
            n = round(2*half/(2.8,4.2,7)[lod])
            for j in range(n):
                u = (2*(j+.5)/n-1)*half
                for z in (2.1, 5.0, 7.5):
                    if z+1.1 < eave and (lod < 2 or z == 5.0):
                        fn = lambda du, v, p: f(u+du, z+v, p)
                        panel(m, fn, 1.15, 0, 1.35, shade, trim, lod, arched=False)
                if mat == render and lod < 2:
                    rr = half/n
                    m.beam(f(u-rr, .45, .11), f(u-rr, eave, .11), .20, timber)
                    m.beam(f(u-rr, 6.8, .13), f(u+rr, eave, .13), .17, timber)
                    for z in (2, 4.75, 7.0):
                        m.beam(f(u-rr, z, .11), f(u+rr, z, .11), .19, timber)

    # St Thomas's Tower and Traitors' Gate on the river curtain.
    for x in (7.6, 22.4):
        round_tower(x, 96.6, 5.1, 12.1)
    m.block(15, 96.8, 2.1, 16.2, 9.1, 10.1, wall)
    hip_roof(m, 15, 96.8, 12, 17.1, 9.3, 6.1, roof)
    fn = face(15, 101.36, .12, 0, 1)
    lancet(m, fn, 9.5, 8.48, shade, trim, lod, lights=1)
    for x in range(-4, 5):
        if lod < 2:
            m.beam(fn(x, .12, .17), fn(x, 5.66, .17), .19, timber)


if __name__ == "__main__":
    export("tower-of-london", SIZE, build, grade=(80, 53))
