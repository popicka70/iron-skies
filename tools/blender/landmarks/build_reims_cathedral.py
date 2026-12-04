"""Reims Cathedral after the 1938 restoration; see docs/art/landmark-references.md."""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from gothic import face, lancet, pinnacle
from landmark_mesh import export, material
from masonry import figure, pediment, section


SIZE = (151.511, 71.358)
AXIS = 4.2
BASE = -11.0
RIDGE = 54.0


def build(m, lod):
    wall = material("Champagne limestone", (.594, .525, .414), .92)
    trim = material("Pale carved limestone", (.685, .612, .487), .91)
    dark = material("Recessed limestone", (.314, .275, .218), .95, double_sided=True)
    lead = material("Patinated lead", (.191, .218, .215), .79, .18)
    seam = material("Lead rolls", (.278, .307, .285), .83, .19)
    glass = material("Dark stained glazing", (.055, .061, .080), .38, .08, double_sided=True)
    blue = material("Ultramarine stained glass", (.034, .065, .108), .35, .08, double_sided=True)
    red = material("Burgundy stained glass", (.092, .035, .043), .37, .08, double_sided=True)
    gold = material("Weathered gilt ridge", (.410, .304, .140), .64, .48)

    def base(x1, x2, y, width, eave):
        x = (x1+x2)/2
        m.block(x, y, BASE, x2-x1, width, eave-BASE, wall)
        m.block(x, y, .94, x2-x1+.31, width+.33, .57, trim)
        m.block(x, y, eave-.98, x2-x1+.36, width+.44, .75, trim)

    def gabled(a, b, y, width, eave, peak, *, cross=False, crest=False):
        orient = (lambda x, u, z: (u, x, z)) if cross else (lambda x, u, z: (x, u, z))

        def end(x):
            points = [orient(x, y-width/2, eave), orient(x, y+width/2, eave), orient(x, y, peak)]
            return points[::-1] if cross else points

        m.prism(end(a), end(b), lead)
        m.beam(orient(a, y, peak), orient(b, y, peak), .27, seam)
        if lod < 2:
            for x in range(math.ceil(a+1), math.floor(b), (2, 6)[lod]):
                for d in (-1, 1):
                    m.beam(orient(x, y+d*width/2, eave+.08),
                           orient(x, y, peak+.08), .104, seam)
                if crest:
                    m.beam(orient(x, y, peak+.07), orient(x, y, peak+.96),
                           .11, gold, sides=6)
                    m.beam(orient(x-.36, y, peak+.43), orient(x+.36, y, peak+.43),
                           .19, gold, end_width=.11)

    def window(f, u, z, width, height, mat=glass, lights=2):
        lancet(m, lambda a, b, p: f(a+u, b+z, p), width, height, mat, trim, lod, lights=lights)

    def rose(f, u, z, r):
        n = (48, 24, 16)[lod]
        for i in range(n):
            a, b = [j*math.tau/n for j in (i, i+1)]
            mat = (glass, blue, glass, red)[(i+i//3)%4]
            m.add([f(u, z, .065), f(u+r*math.cos(a), z+r*math.sin(a), .065),
                   f(u+r*math.cos(b), z+r*math.sin(b), .065)], [(0, 1, 2)], mat)
            for q in (1, .84, .56, .19)[:(4, 3, 2)[lod]]:
                m.beam(f(u+q*r*math.cos(a), z+q*r*math.sin(a), .20),
                       f(u+q*r*math.cos(b), z+q*r*math.sin(b), .20), .046*r, trim)
        for i in range((16, 12, 8)[lod]):
            a = i*math.tau/(16, 12, 8)[lod]
            x, y = math.cos(a), math.sin(a)
            m.beam(f(u+r*.19*x, z+r*.19*y, .21), f(u+r*.94*x, z+r*.94*y, .21),
                   .035*r, trim)
            if lod == 0:
                for sign in (-1, 1):
                    ang = a+sign*.115
                    m.beam(f(u+r*.49*x, z+r*.49*y, .23),
                           f(u+r*.78*math.cos(ang), z+r*.78*math.sin(ang), .23),
                           .036*r, trim)

    def winged_tabernacle(x, y, z, nx, ny):
        m.block(x, y, z, 2.26, 2.26, .68, trim)
        f = face(x, y, z+.69, nx, ny)
        for a in (-1, 1):
            for b in (-1, 1):
                px, py, pz = f(a*.94, 0, b*.91)
                m.beam((px, py, pz), (px, py, pz+3.45), .36, trim, sides=(8, 6, 4)[lod])
        if lod < 2:
            figure(m, f, 0, .1, 2.42, trim, lod)
            for s in (-1, 1):
                m.beam(f(.18*s, 1.1, -.21), f(.86*s, 2.64, -.21), .49, trim,
                       sides=5, end_width=.12)
        pinnacle(m, x, y, z+3.85, 2.15, 3.5, trim, lod)

    def abutment(x, y, w, d, z):
        m.block(x, y, BASE, w, d, 19.65-BASE, wall, top=(w*.92, d*.91))
        m.block(x, y, 19.65, w*.88, d*.85, z-19.65, wall, top=(w*.69, d*.69))
        m.block(x, y, 19.58, w*.97, d*.95, .53, trim)

    def flyer(inner, outer, *, angel=True):
        x, y = outer
        abutment(x, y, 3.3, 3.65, 27.1)
        ux, uy = (x-inner[0]), (y-inner[1])
        r = math.hypot(ux, uy)
        if angel:
            winged_tabernacle(x, y, 27.1, ux/r, uy/r)
        n = (12, 7, 4)[lod]
        for z1, z2, w in ((18.1, 31.7, 1.04), (25.6, 40.1, 1.28)):
            path = [(x-ux*t, y-uy*t, z1+(z2-z1)*t**.63)
                    for t in (i/n for i in range(n+1))]
            for a, b in zip(path, path[1:]):
                m.beam(a, b, w, wall, depth=w*1.35)
                if lod < 2:
                    m.beam((a[0], a[1], a[2]+.57), (b[0], b[1], b[2]+.57), .77, trim)

    base(-62, 49.5, AXIS, 35.1, 19.3)
    base(-63, 53.0, AXIS, 17.1, 40.8)
    gabled(-62.5, 53.0, AXIS, 17.6, 40.6, RIDGE, crest=True)
    for sign in (-1, 1):
        gabled(-60.5, 46, AXIS+sign*13.0, 9.2, 19.1, 24.7)
        for x in (-53.7, -46.6, -39.2, -32.1, -24.8, -16.9, -9.1, 38.6, 45.0):
            outer = AXIS+sign*(19.5 if x < -27 else 23.8 if x < 30 else 26.4)
            if x > -27:
                base(x-3.85, x+3.85, AXIS+sign*18.6, 8.6, 18.6)
                gabled(x-3.87, x+3.87, AXIS+sign*18.6, 8.65, 18.52, 23.0)
            flyer((x, AXIS+sign*8.15), (x, outer), angel=x != -9.1)
        for x in (-58, -50.2, -43, -35.6, -28.3, -20.8, -13.1, -5.3, 37, 43.0):
            f = face(x, AXIS+sign*8.59, 0, 0, sign)
            window(f, 0, 25.3, 4.5, 13.95, blue if x > 0 else glass, 3)
            if lod < 2 and x < -27:
                f = face(x, AXIS+sign*17.59, 0, 0, sign)
                window(f, 0, 4.4, 3.9, 12.35, glass, 3)

    # Broad transept shoulders, gabled ends and a single eastern Angel belfry.
    base(-5.65, 32.5, -.43, 62.7, 20.25)
    base(.2, 24.1, .62, 58.2, 40.85)
    gabled(-28.5, 29.7, 12.15, 24.15, 40.7, RIDGE, cross=True, crest=True)
    for sign, y in ((-1, -28.53), (1, 29.74)):
        f = face(12.15, y, 0, 0, sign)
        pediment(m, f, 12.05, 40.63, 15.6, wall, trim, 1.05)
        rose(f, 0, 32.2, 5.14)
        window(f, 0, 2, 8.15, 16.8, dark, 1)
        for u in (-8.25, 8.25):
            window(f, u, 22.2, 4.05, 15.4, glass, 3)
        for x in (-3.05, 7.3, 19.2, 29.05):
            oy = -33.6 if sign < 0 else 33.25
            abutment(x, oy, 3.4, 4.7, 29.5)
            pinnacle(m, x, oy, 29.4, 2.19, 10.1, trim, lod)

    def chevet(rx, ry, z, eave, peak):
        arc = [(47+rx*math.cos(t), AXIS+ry*math.sin(t))
               for t in (math.pi*(i/16-.5) for i in range(17))]
        outline = [(45, AXIS-ry), *arc, (45, AXIS+ry)]
        m.prism([(x, y, z) for x, y in outline], [(x, y, eave) for x, y in outline], wall)
        m.add([(x, y, eave) for x, y in arc]+[(47, AXIS, peak)],
              [(i, i+1, len(arc)) for i in range(len(arc)-1)], lead)

    chevet(26.5, 24.4, BASE, 19.4, 25.4)
    chevet(12.9, 9.89, 19.0, 40.8, RIDGE)
    for i in range(-2, 3):
        a = i*.57
        nx, ny = math.cos(a), math.sin(a)
        cx, cy = 47+(21.85 if i == 0 else 19.7)*nx, AXIS+20.2*ny
        phase = a+math.pi/8
        section(m, cx, cy, [(BASE, 5.2), (19.64, 5.2)], wall, 8, phase)
        section(m, cx, cy, [(19.65, 5.29), (24.65, .21)], lead, 8, phase)
        f = face(cx+4.82*nx, cy+4.82*ny, 0, nx, ny)
        window(f, 0, 4.45, 3.14, 12.75, glass, 3)
    for i in range(8):
        a = (i-3.5)*.406
        nx, ny = math.cos(a), math.sin(a)
        flyer((47+12.15*nx, AXIS+8.8*ny), (47+25.8*nx, AXIS+25.5*ny))
    for i in range(-2, 3):
        a = i*.59
        nx, ny = math.cos(a), math.sin(a)
        window(face(47+12.92*nx, AXIS+9.91*ny, 0, nx, ny), 0, 26.4, 2.95, 12.9, blue, 2)

    x = 45.3
    section(m, x, AXIS, [(51.6, 3.12), (57.4, 2.52), (61.2, 2.6)], lead, 8)
    for i in range(8):
        a = math.tau*i/8
        px, py = x+2.49*math.cos(a), AXIS+2.49*math.sin(a)
        m.beam((px, py, 60.8), (px, py, 67.7), .59, seam, sides=6)
    section(m, x, AXIS, [(67, 2.7), (69.9, 2.34), (83.8, .26)], lead, 8)
    m.beam((x, AXIS, 83.3), (x, AXIS, 87), .44, gold, sides=8, end_width=.16)

    # The west front is layered: three glazed portals, great rose, kings and twin belfries.
    base(-73.6, -60.1, AXIS, 41.0, 29)
    base(-73.6, -60.1, AXIS, 17.8, 53.9)
    f = face(-73.68, AXIS, 0, -1, 0)
    for u, w, h in ((-13.6, 7.7, 13.0), (0, 10.1, 16.5), (13.6, 7.7, 13.0)):
        for i in reversed(range((4, 2, 1)[lod])):
            window(lambda a, b, p: f(a, b, p+i*.25+.1), u, .54, w+i*.86, h+i*.64, dark, 1)
        pediment(m, lambda a, b, p: f(u+a, b, p+.43), w*.67, h*.64, h*.83, wall, trim, .78)
        rose(lambda a, b, p: f(a, b, p+1.23), u, h*.69, w*.256)
        for j in range((4, 2, 0)[lod]):
            for sign in (-1, 1):
                figure(m, f, u+sign*(w*.42+j*.48), 3.1+j*.33, 2.65, trim, lod, j,
                       depth=.37+j*.08)
    rose(f, 0, 38.25, 6.25)
    for u in (-7.55, 7.55):
        window(f, u, 29.25, 1.9, 13.4, dark, 1)

    for sign in (-1, 1):
        x, y = -66.3, AXIS+sign*13.52
        base(-73.57, -59.7, y, 13.65, 57.3)
        m.block(x, y, 56.9, 14.65, 14.3, 22.25, wall, top=(14.0, 13.8))
        for z, h, w, d in ((56.45, .88, 15.1, 14.86), (77.8, .8, 14.92, 14.66),
                            (79.05, 1.05, 14.99, 14.72)):
            m.block(x, y, z, w, d, h, trim)
        for nx, ny in ((-1, 0), (1, 0), (0, -1), (0, 1)):
            b = face(x+nx*7.36, y+ny*7.20, 0, nx, ny)
            for u in (-3.2, 3.2):
                window(b, u, 59.4, 4.86, 15.85, dark, 2)
                if lod < 2:
                    for z in range(61, 73, 1 if lod == 0 else 2):
                        m.beam(b(u-1.91, z, .21), b(u+1.91, z, .21), .17, lead)
            for u in (-5.85, 0, 5.85):
                m.beam(b(u, 57.45, .17), b(u, 77.95, .17), .58, trim)
            if lod == 0:
                for u in (-4.2, -2.1, 0, 2.1, 4.2):
                    window(b, u, 78.72, .87, .92, dark, 1)
        for dx in (-1, 1):
            for dy in (-1, 1):
                px, py = x+dx*6.5, y+dy*6.33
                abutment(px, py, 2.75, 2.83, 53.9)
                m.block(px, py, 53.6, 1.91, 1.96, 25.87, trim, top=(1.34, 1.4))
                pinnacle(m, px, py, 79.37, 1.29, 1.63, trim, lod)
        wf = face(-73.64, y, 0, -1, 0)
        window(wf, 0, 27.6, 7.1, 16.6, glass, 3)

    for z in (44.27, 45.39, 52.75):
        m.block(-73.1, AXIS, z, 1.59, 43.2, .54, trim)
    count = (21, 13, 7)[lod]
    for i in range(count):
        u = 40.4*((i+.5)/count-.5)
        window(f, u, 45.46, 1.49 if lod == 0 else 2.1, 6.93, dark, 1)
        if lod < 2:
            figure(m, f, u, 46.05, 4.48, trim, lod, i, depth=.15)
        if lod < 2 and i%2 == 0:
            pinnacle(m, *f(u, 53.3, .26), .81, 3.12, trim, lod)


if __name__ == "__main__":
    export("reims-cathedral", SIZE, build, grade=(-74.7, AXIS))
