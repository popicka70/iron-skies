"""Kölner Dom after the 1880 completion; see docs/art/landmark-references.md."""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from gothic import face, pinnacle
from landmark_mesh import export, material
from masonry import figure, pediment, section, silhouette_spire


SIZE = (146.252, 86.809)
GRADE = (-70.4, .7)
AXIS = .7
FOUNDATION = -14
CROSSING = 6.3


def build(m, lod):
    wall = material("Soot-darkened Obernkirchen sandstone", (.026, .023, .019), .94)
    choir = material("Soot-darkened Drachenfels trachyte", (.019, .018, .017), .93)
    trim = material("Weathered grey-brown dressings", (.045, .038, .031), .91)
    web = material("Soot-darkened pierced spire webs", (.033, .029, .024), .91, double_sided=True)
    shadow = material("Sheltered stone", (.010, .009, .008), .96, double_sided=True)
    glass = material("Unlit stained glass", (.044, .052, .065), .38, .08, double_sided=True)
    indigo = material("Ultramarine stained glass", (.049, .066, .116), .38, .08, double_sided=True)
    roof = material("Weathered lead roofs", (.060, .067, .071), .79, .15)
    seam = material("Lead rolls and ridge", (.086, .091, .093), .82, .13)
    iron = material("Oxidized crossing ironwork", (.126, .173, .157), .79, .38)

    def base(x1, x2, y, w, top, stone):
        cx = (x1+x2)/2
        m.block(cx, y, FOUNDATION, x2-x1, w, top-FOUNDATION, stone)
        m.block(cx, y, 1.05, x2-x1+.32, w+.32, .56, trim)
        m.block(cx, y, top-.72, x2-x1+.22, w+.22, .58, trim)

    def gabled(x1, x2, y, w, z, peak, *, cross=False):
        def at(x, u, v):
            return (u, x, v) if cross else (x, u, v)

        def end(x):
            p = [at(x, y-w/2, z), at(x, y+w/2, z), at(x, y, peak)]
            return p[::-1] if cross else p

        m.prism(end(x1), end(x2), roof)
        m.beam(at(x1, y, peak), at(x2, y, peak), .34, seam)
        if lod < 2:
            for x in range(math.ceil(x1+1), math.floor(x2), (2, 6)[lod]):
                for d in (-1, 1):
                    m.beam(at(x, y+d*w/2, z+.13), at(x, y, peak+.13), .13, seam)

    def lancet_at(f, u, z, w, h, glazing=glass, lights=2):
        radius = w/2
        n = (7, 4, 2)[lod]
        spring = h-min(radius*.86, h*.29)
        side = [(radius*(1-t*t), spring+(h-spring)*t)
                for t in (i/n for i in range(n))]
        outline = [(-radius, 0), (radius, 0), *side, (0, h),
                   *[(-x, y) for x, y in reversed(side)]]
        border = max(.13, w*.061)
        outer = [f(u+x*(1+border/radius), z+y*(1+2*border/h)-border, .018)
                 for x, y in outline]
        inner = [f(u+x, z+y, .16) for x, y in outline]
        k = len(outline)
        m.add(outer+inner, [(i, (i+1)%k, (i+1)%k+k, i+k) for i in range(k)], trim)
        m.add([f(u+x, z+y, .06) for x, y in outline], [tuple(range(k))], glazing)
        if lod < 2 and lights > 1:
            for i in range(1, lights):
                dx = w*(i/lights-.5)
                m.beam(f(u+dx, z, .13), f(u+dx, z+h-abs(dx)*.8, .13), border*.82, trim)
            for j in (.41, .70) if lod == 0 else (.50,):
                m.beam(f(u-radius, z+j*spring, .14), f(u+radius, z+j*spring, .14),
                       border*.52, trim)

    def gallery(f, start, end, z, h, n, *, saints=False):
        step = (end-start)/n
        for i in range(n):
            u = start+(i+.5)*step
            lancet_at(f, u, z, step*.74, h, shadow, 1)
            if saints and lod < 2:
                figure(m, f, u, z+.25, h*.63, trim, lod, i, depth=.15)

    def courses(f, width, lo, hi):
        if lod != 0:
            return
        for i, z in enumerate(range(lo, hi, 3)):
            m.beam(f(-width/2, z, .023), f(width/2, z, .023), .075, shadow, depth=.065)
            for k in range(math.ceil(width/4)):
                u = -width/2+((k+.22*(i%2)+.32)*width)/math.ceil(width/4)
                m.beam(f(u, z, .028), f(u, z+3, .028), .06, shadow, depth=.05)

    def pier(x, y, h, w, d, stone):
        m.block(x, y, FOUNDATION, w, d, h-FOUNDATION, stone, top=(w*.73, d*.72))
        m.block(x, y, h-.75, w*.85, d*.84, .8, trim)
        pinnacle(m, x, y, h, w*.66, 4.65, trim, lod)

    def flying(inner, outer, *, stone=wall, high=True):
        # A stepped abutment and a curved arch with clear air underneath.
        ox, oy = outer
        pier(ox, oy, 26, 2.45, 3.2, stone)
        for z1, z2, depth in ((20.0, 35, .88), (26.4, 44.8, 1.19)):
            if not high and z1 < 22:
                continue
            n = (12, 7, 4)[lod]
            ix, iy = inner
            path = [(ox+(ix-ox)*t, oy+(iy-oy)*t, z1+(z2-z1)*t**.63)
                    for t in (i/n for i in range(n+1))]
            for a, b in zip(path, path[1:]):
                m.beam(a, b, depth, stone, depth=depth*1.35)
                if lod < 2:
                    m.beam((a[0], a[1], a[2]+.57), (b[0], b[1], b[2]+.57),
                           depth*.62, trim, depth=.36)

    # Nave and choir: the four flanking aisles make two distinct roof shoulders.
    base(-49, 48, AXIS, 46.3, 21.3, wall)
    base(-52, 48, AXIS, 31.7, 29.8, wall)
    base(-55, 49.5, AXIS, 15.1, 45.9, wall)
    gabled(-53, 49.5, AXIS, 15.6, 45.8, 61)
    east_bays = (28.8, 36.5, 44.1)
    west_bays = (-40.1, -32.3, -24.4, -16.7)
    for sign in (-1, 1):
        for y, w, z, peak in ((19.43, 7.8, 21.1, 25.7), (11.62, 8.6, 29.65, 34.0)):
            gabled(-49, 48, AXIS+sign*y, w, z, peak)
        for x in (*west_bays, *east_bays):
            flying((x, AXIS+sign*7.12), (x, AXIS+sign*26.35))
        bays = (-44.5, -36.2, -28.35, -20.55, -12.8, 26, 32.7, 40.3)
        for x in bays:
            for y, z, w, h in ((7.57, 34, 3.8, 10.1), (23.17, 5.2, 4.1, 13.7),
                               (15.87, 22.3, 3.2, 6.25)):
                if lod == 2 and y > 8:
                    continue
                f = face(x, AXIS+sign*y, z, 0, sign)
                lancet_at(f, 0, 0, w, h, indigo if x > 0 else glass, 3)
                if lod < 2:
                    m.beam(f(-w*.63, -.32, .22), f(w*.63, -.32, .22), .32, trim)

    # Polygonal choir and the ring of seven projecting radiating chapels.
    def chevet(rx, ry, z, top, stone, peak=None):
        arc = [(48+rx*math.cos(t), AXIS+ry*math.sin(t))
               for t in (math.pi*(i/14-.5) for i in range(15))]
        outline = [(45, AXIS-ry), *arc, (45, AXIS+ry)]
        m.prism([(x, y, z) for x, y in outline], [(x, y, top) for x, y in outline], stone)
        if peak is not None:
            points = [(x, y, top-.08) for x, y in arc]
            m.add([*points, (48, AXIS, peak)],
                  [(i, i+1, len(points)) for i in range(len(points)-1)], roof)
        return arc

    chevet(22.8, 23.45, FOUNDATION, 20.45, choir)
    chevet(15.7, 15.65, 20.0, 28.9, choir, 34)
    chevet(8.9, 7.57, 28.8, 45.9, choir, 61)
    for i in range(-3, 4):
        t = i*math.pi/8
        nx, ny = math.cos(t), math.sin(t)
        cx, cy = 48+18.55*nx, AXIS+21.05*ny
        angles = [t+k*math.tau/8 for k in range(8)]
        lower = [(cx+4.4*math.cos(a), cy+4.4*math.sin(a), FOUNDATION) for a in angles]
        upper = [(x, y, 20.75) for x, y, _ in lower]
        m.prism(lower, upper, choir)
        m.add([*upper, (cx, cy, 25.25)], [(k, (k+1)%8, 8) for k in range(8)], roof)
        for k in (-1, 0, 1):
            a = t+(k+.5)*math.tau/8
            u, v = math.cos(a), math.sin(a)
            f = face(cx+4.075*u, cy+4.075*v, 5.1, u, v)
            lancet_at(f, 0, 0, 2.05, 12.35, glass, 2)
        f = face(48+8.81*nx, AXIS+7.56*ny, 32.6, nx, ny)
        lancet_at(f, 0, 0, 2.3, 11.6, indigo, 2)
        a = t+math.pi/16 if i < 3 else t-math.pi/22
        flying((48+8.2*math.cos(a), AXIS+7*math.sin(a)),
               (48+23.55*math.cos(a), AXIS+24.35*math.sin(a)), stone=choir)

    # Transept portals, very tall glazed gables and octagonal crossing turret.
    base(-10.8, 23.6, 0, 78.9, 45.85, wall)
    gabled(-39.45, 39.45, CROSSING, 17.4, 45.8, 61, cross=True)
    for sign in (-1, 1):
        f = face(CROSSING, sign*39.46, 0, 0, sign)
        pediment(m, f, 9.0, 45.7, 20.2, wall, trim, 1.3)
        for x in (-9.8, -.2, 12.8, 22.3):
            pier(x, sign*41.4, 43.2 if abs(x-CROSSING)>12 else 27.1, 2.9, 3.55, wall)
        for u in (-11.55, 0, 11.55):
            lancet_at(f, u, .4, 5.1 if u else 7.3, 11.75 if u else 16.25, shadow, 1)
        lancet_at(f, 0, 18.5, 12.0, 26.65, indigo, 5)
        for u in (-11.5, 11.5):
            lancet_at(f, u, 18.9, 5.4, 24.7, glass, 3)
        gallery(f, -15.1, 15.1, 10.5, 4.7, (12, 8, 5)[lod], saints=True)
        lancet_at(f, 0, 47.15, 5.15, 12.1, shadow, 3)
    section(m, CROSSING, AXIS, [(57.5, 6.1), (67.8, 5.65), (70, 5.85)],
            wall, 8, math.pi/8)
    section(m, CROSSING, AXIS, [(78, 4.26), (82, 4.65), (89, 3.0),
                                (105.7, .31)], iron, 8, math.pi/8)
    for i in range(8):
        t = math.pi/8+i*math.tau/8
        at = lambda r, z: (CROSSING+r*math.cos(t), AXIS+r*math.sin(t), z)
        m.beam(at(5.65, 68), at(4.26, 79), .84, trim)
        m.beam(at(4.45, 81.8), at(.31, 105.7), .23, seam)
        if lod < 2:
            pinnacle(m, *at(5.23, 68), .78, 7, trim, lod)
    m.beam((CROSSING, AXIS, 104.5), (CROSSING, AXIS, 109.12), .32, iron, sides=8)
    m.beam((CROSSING-1.11, AXIS, 107.75), (CROSSING+1.11, AXIS, 107.75), .25, iron)

    # West screen: the central window is pointed, not a French rose.
    base(-69.9, -49.1, AXIS, 58.5, 28.0, wall)
    base(-69.9, -51.6, AXIS, 22.0, 50.8, wall)
    f = face(-69.94, AXIS, 0, -1, 0)
    lancet_at(f, 0, 17.9, 15.0, 31.8, indigo, 6)
    for u in (-3.82, 0, 3.82):
        lancet_at(f, u, 18.35, 3.65, 20.4, glass, 2)
    pediment(m, f, 10.7, 50.6, 15.1, wall, trim, 2.1)
    lancet_at(f, 0, 52.3, 4.45, 10.0, shadow, 3)
    for u, w, h in ((-17.8, 7.6, 13.2), (0, 10.5, 17.0), (17.8, 7.6, 13.2)):
        for k in reversed(range((4, 2, 1)[lod])):
            portal = lambda a, b, p: f(u+a, b+.28, p+.26*k+.10)
            lancet_at(portal, 0, 0, w+.88*k, h+.67*k, shadow, 1)
        pediment(m, f, w*.65, h*.68, h*.56, wall, trim, .54)
        lancet_at(lambda a, b, p: f(a, b, p+.66), u, .37, w, h, shadow, 1)
        if lod == 0:
            for i in (-2, -1, 1, 2):
                figure(m, f, u+math.copysign(w*.54+.35*abs(i), i), 1.7+.39*abs(i),
                       2.02, trim, lod, i, depth=.83)

    def spire(x, y, apex):
        if lod == 2:
            silhouette_spire(m, x, y, 97.5, apex, 10.35, 5.4, wall)
            return
        # Close and middle views retain solid ribs and the open stone tracery.
        levels = ((97.5, 10.35), (105.4, 9.13), (114.2, 7.60), (122.8, 6.06),
                  (131.5, 4.58), (140.7, 3.02), (149.6, 1.45), (154.45, .57))
        for i in range(8):
            a, b = math.tau*i/8+math.pi/8, math.tau*(i+1)/8+math.pi/8

            def at(u, z, r):
                return (x+r*((1-u)*math.cos(a)+u*math.cos(b)),
                        y+r*((1-u)*math.sin(a)+u*math.sin(b)), z)

            for j, ((z1, r1), (z2, r2)) in enumerate(zip(levels, levels[1:])):
                def f(u, v):
                    return at(u, z1+(z2-z1)*v, r1+(r2-r1)*v)

                thick = max(.26, .092*r1)
                m.beam(f(0, 0), f(0, 1), thick*1.6, wall, sides=(8, 6, 4)[lod])
                m.beam(f(0, 0), f(1, 0), thick*.77, trim)
                columns = 2 if lod == 0 and j < 5 else 1
                for k in range(columns):
                    l, r = (k+.075)/columns, (k+.925)/columns
                    c = (l+r)/2
                    path = [(l, .03), (l, .51), (l+(c-l)*.29, .72), (c, .94),
                            (r-(r-c)*.29, .72), (r, .51), (r, .03)]
                    for p, q in zip(path, path[1:]):
                        m.beam(f(*p), f(*q), thick*.72, trim)
                    if lod < 2 and j < 6:
                        m.beam(f(c, .07), f(c, .48), thick*.54, wall)
                        n = (16, 8)[lod]
                        outer, inner = [], []
                        for k in range(n):
                            t = k*math.tau/n
                            rr = .81+.19*math.cos(4*t)
                            u, v = (r-l)*.40*rr*math.cos(t), .214*rr*math.sin(t)
                            outer.append(f(c+u, .54+v))
                            inner.append(f(c+.76*u, .54+.76*v))
                        m.add(outer+inner,
                              [(k, (k+1)%n, (k+1)%n+n, k+n) for k in range(n)], web)
                if lod == 0:
                    for v in (.23, .53, .83):
                        px, py, pz = f(0, v)
                        m.beam((px, py, pz),
                               (px+.55*math.cos(a), py+.55*math.sin(a), pz+.69),
                               thick*.59, trim, sides=5, end_width=thick*.23)
        section(m, x, y, [(154.38, .59), (155.6, .35), (156.22, .97),
                          (156.63, .49), (apex, .11)], trim, 8)

    for sign in (-1, 1):
        x, y = -59.55, AXIS+sign*16.95
        base(x-10.3, x+10.3, y, 23.9, 67, wall)
        m.block(x, y, 67, 19.7, 21.55, 12.6, wall, top=(16.6, 17.65))
        m.block(x, y, 66.1, 21.2, 23, 1.48, trim)
        m.block(x, y, 78.25, 17.9, 18.7, 1.18, trim)
        for dx in (-1, 1):
            for dy in (-1, 1):
                px, py = x+9.1*dx, y+10.1*dy
                pier(px, py, 62.5, 3.65, 3.54, wall)
                m.block(px, py, 48.5, 2.83, 2.92, 26.4, wall, top=(1.74, 1.82))
                pinnacle(m, px, py, 74.4, 2.55, 27.1, trim, lod)
                if lod < 2:
                    for s in (-1, 1):
                        pinnacle(m, px+s*1.18, py, 79.1, .77, 7.11, trim, lod)
        section(m, x, y, [(78.5, 8.9), (81, 9.2), (82, 8.92)], wall, 8, math.pi/8)
        section(m, x, y, [(95.85, 10.35), (97.5, 10.35)], trim, 8, math.pi/8)
        for i in range(8):
            a = i*math.tau/8
            nx, ny = math.cos(a), math.sin(a)
            f = face(x+8.25*nx, y+8.25*ny, 0, nx, ny)
            bx, by = x+9.16*math.cos(a+math.pi/8), y+9.16*math.sin(a+math.pi/8)
            m.beam((bx, by, 80.75), (bx, by, 96.6), 1.37, wall, sides=(8, 6, 4)[lod])
            for u in (-1.6, 1.6):
                lancet_at(f, u, 81.25, 2.58, 14.45, shadow if lod == 2 else glass, 2)
            if lod < 2:
                for z in (85, 89.2, 93.4):
                    m.beam(f(-3, z, .12), f(3, z, .12), .31, trim)
        for nx, ny in ((-1, 0), (1, 0), (0, -1), (0, 1)):
            f = face(x+10.32*nx, y+11.97*ny, 0, nx, ny)
            courses(f, 17.3, 4, 66)
            for z, h, w in ((15.2, 15.45, 5.2), (34.15, 25.9, 5.94)):
                for u in (-4.2, 4.2):
                    lancet_at(f, u, z, w, h, glass, 3)
            for u in (-8.1, 0, 8.1):
                m.beam(f(u, 13.3, .2), f(u, 64.8, .2), .63, trim)
                if lod < 2:
                    pos = f(u, 61.5, .47)
                    pinnacle(m, *pos, .93, 7.3, trim, lod)
            gallery(f, -8.45, 8.45, 62.1, 3.9, (9, 6, 3)[lod])
        spire(x, y, 157.18 if sign > 0 else 157.22)


if __name__ == "__main__":
    export("cologne-cathedral", SIZE, build, grade=GRADE)
