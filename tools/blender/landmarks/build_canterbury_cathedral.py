"""Canterbury Cathedral and Bell Harry; see docs/art/landmark-references.md."""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from gothic import face, lancet, pinnacle
from landmark_mesh import export, material
from masonry import figure, pediment, section


SIZE = (167.182, 54.10)
BASE = -12
GRADE = (-76.2, 7.3)


def build(m, lod):
    wall = material("Weathered Caen limestone", (.551, .500, .406), .94)
    trim = material("Pale limestone dressings", (.669, .609, .499), .93)
    recess = material("Unlit belfry and doorway", (.159, .146, .126), .94, double_sided=True)
    glass = material("Grey-blue stained glass", (.059, .082, .108), .37, .1, double_sided=True)
    slate = material("Weathered lead", (.199, .232, .229), .82, .18)
    seam = material("Lead rolls and flashing", (.281, .298, .286), .87, .14)

    def base(a, b, y, d, z):
        x = (a+b)/2
        m.block(x, y, BASE, b-a, d, z-BASE, wall)
        m.block(x, y, 1.0, b-a+.31, d+.34, .71, trim)
        m.block(x, y, z-.78, b-a+.35, d+.33, .71, trim)

    def gabled(a, b, y, w, low, high, *, cross=False):
        def at(x, u, z):
            return (u, x, z) if cross else (x, u, z)

        def end(x):
            p = [at(x, y-w/2, low), at(x, y+w/2, low), at(x, y, high)]
            return p[::-1] if cross else p

        m.prism(end(a), end(b), slate)
        m.beam(at(a, y, high), at(b, y, high), .27, seam)
        if lod < 2:
            for x in range(math.ceil(a+1), math.floor(b), (2, 5)[lod]):
                for d in (-1, 1):
                    m.beam(at(x, y+d*w/2, low+.11), at(x, y, high+.11), .11, seam)

    def window(f, u, z, w, h, glazing=glass, lights=3):
        frame = lambda a, b, p: f(u+a, z+b, p)
        lancet(m, frame, w, h, glazing, trim, lod, lights=lights)
        if lod < 2 and lights > 2:
            for t in (0.32, .62):
                m.beam(frame(-w*.48, h*t, .23), frame(w*.48, h*t, .23), .21, trim)

    def parapet(x, y, z, w, d, *, height=1.48):
        for nx, ny in ((-1,0), (1,0), (0,-1), (0,1)):
            extent = (d if nx else w)/2
            f = face(x+nx*w/2, y+ny*d/2, z, nx, ny)
            m.beam(f(-extent, .33, 0), f(extent, .33, 0), .60, trim, depth=.66)
            count = max(2, round(2*extent/(2.22, 3.2, 4.25)[lod]))
            for i in range(count):
                px, py, pz = f((2*(i+.48)/count-1)*extent, .58, 0)
                m.block(px, py, pz, .76 if nx else 1.13, .76 if ny else 1.13, height, wall)

    def pier(x, y, z, width=1.75):
        m.block(x, y, BASE, width, width*1.14, z-BASE, wall,
                top=(width*.70, width*.73))
        pinnacle(m, x, y, z, width*.71, 3.09, trim, lod)

    y = -1.65
    base(-73.6, -16.6, y, 25.25, 16.23)
    base(-74.2, 3.8, y, 12.02, 26.4)
    gabled(-75.9, 3.8, y, 12.7, 26.3, 32.25)
    for sign in (-1, 1):
        gabled(-72.7, -15.5, y+sign*9.15, 7.1, 16.05, 19.55)
        for x in (-65, -58.3, -51.6, -44.9, -38.2, -31.5, -24.8):
            oy = y+sign*13
            pier(x, oy, 18)
            path = [(x, oy-sign*6.92*t, 15.9+10.2*t**.65)
                    for t in (i/(9, 5, 3)[lod] for i in range((9, 5, 3)[lod]+1))]
            for a, b in zip(path, path[1:]):
                m.beam(a, b, .85, wall, depth=.78)
            window(face(x+3.1, y+sign*6.025, 0, 0, sign), 0, 18.9, 3.51, 6.26)
            if lod < 2:
                window(face(x+3.1, y+sign*12.67, 0, 0, sign), 0, 4.3, 3.77, 9.47)

    west = face(-77.42, y, 0, -1, 0)
    base(-77.4, -68.0, y, 22.05, 26.4)
    pediment(m, west, 8.15, 26.38, 6.49, wall, trim, .57)
    window(west, 0, 7.9, 9.4, 17.14, glass, 6)
    for dz, scale in ((0, 1), (.37, 1.18), (.74, 1.34)):
        if lod < 2 or not dz:
            window(lambda a, b, p: west(a, b, p+.8-dz), 0, .45, 5.26*scale,
                   6.53*scale, recess, 1)
    for u in (-8.1, -6.31, 6.31, 8.1):
        x, v, _ = west(u, 0, .4)
        pier(x, v, 26.2, 1.07)
        if lod == 0:
            figure(m, west, u, 9.74, 1.8, trim, lod, int(u), depth=.52)
    # South-west and north-west towers and their broad offset porch.
    for x, v in ((-72.8, -15.5), (-74.14, 8.5)):
        base(x-5.0, x+5.0, v, 10.1, 35.6)
        parapet(x, v, 35.3, 10.4, 10.55, height=1.25)
        for nx, ny in ((-1,0), (1,0), (0,-1), (0,1)):
            f = face(x+nx*5.02, v+ny*5.07, 0, nx, ny)
            for u in (-2.09, 2.09):
                window(f, u, 24.9, 2.62, 9.47, recess, 2)
            if lod < 2:
                window(f, 0, 9.1, 4.4, 11.6)
        for dx in (-1, 1):
            for dy in (-1, 1):
                px, py = x+4.53*dx, v+4.64*dy
                m.block(px, py, BASE, 2, 1.85, 37.1-BASE, trim, top=(1.34, 1.31))
                pinnacle(m, px, py, 37, 1.38, 2.62, trim, lod)
    m.block(-78.4, -14.9, BASE, 5.7, 6.5, 10.1-BASE, wall)
    gabled(-81.4, -75.4, -14.9, 6.75, 10.1, 13.95)
    window(face(-81.27, -14.9, 0, -1, 0), 0, .35, 3.42, 7.89, recess, 2)

    # Two distinct transepts, not a single widened French crossing.
    for cross, x1, x2, s, n, roof_top in ((-12.4, -20.8, 3.56, -19.2, 20.25, 31.7),
                                           (23.0, 16.7, 31.0, -21.4, 26.0, 30.1)):
        base(x1, x2, (s+n)/2, n-s, 22.6)
        gabled(s, n, cross, min(x2-cross,cross-x1)*2, 22.5, roof_top, cross=True)
        for sign, p in ((-1, s), (1, n)):
            f = face(cross, p+sign*.024, 0, 0, sign)
            window(f, 0, 7.6, 8.66, 14.15, glass, 5)
            for u in (-6.2, 6.2):
                px, py, _ = f(u, 0, .39)
                pier(px, py, 24.43, 1.75)
    for x1, x2, v, w, z in ((3.1, 37.4, 1.45, 25.9, 18.45),
                             (29.3, 67.7, 4.07, 22.47, 21.63),
                             (32.6, 53.0, 3.95, 14.88, 30.6),
                             (40.4, 52.13, 25.4, 10.08, 16.8),
                             (36.2, 52.5, -12.8, 7.38, 11.1)):
        base(x1, x2, v, w, z)
        gabled(x1-.1, x2+.1, v, w+.57, z, z+w*.425)
        for j in range(max(2, round((x2-x1)/6.7))):
            x = x1+(j+.53)*(x2-x1)/max(2, round((x2-x1)/6.7))
            for sign in (-1, 1):
                p = v+sign*w/2
                window(face(x, p+sign*.024, 0, 0, sign), 0, 5.9 if z < 22 else 21.6,
                       3.1 if z > 14 else 2.2, 7.5 if z > 14 else 4.2)
                pier(x-2.46, p, z+.1, 1.45)

    # Trinity Chapel and the eastward Corona.
    for x, v, r, h in ((64.5, 4.9, 11.06, 21.3), (77.2, 5.35, 6.35, 18.2)):
        section(m, x, v, [(BASE, r), (h, r)], wall, 12, math.pi/12)
        section(m, x, v, [(h, r*1.031), (h+r*.52, .11)], slate, 12, math.pi/12)
        for j in range(-2, 3):
            a = j*math.pi/6
            nx, ny = math.cos(a), math.sin(a)
            p = r*.968
            window(face(x+p*nx, v+p*ny, 0, nx, ny), 0, 5.28, 2.65, 10.3, glass, 2)
            a += math.pi/12
            pier(x+r*math.cos(a), v+r*math.sin(a), h-.7, 1.24)

    # Bell Harry's Perpendicular tower: square silhouette, paired louvres and turrets.
    x, y = -12.25, -.78
    base(x-8.52, x+8.52, y, 16.8, 34.7)
    m.block(x, y, 33.65, 16.45, 16.62, 32.45, wall)
    for z, w in ((34.4, 17.02), (43.8, 17.08), (56.1, 17.04), (65.4, 17.6)):
        m.block(x, y, z, w, w+.15, .81, trim)
    parapet(x, y, 66.0, 17.5, 17.65)
    for nx, ny in ((-1,0), (1,0), (0,-1), (0,1)):
        f = face(x+nx*8.27, y+ny*8.36, 0, nx, ny)
        for u in (-3.81, 3.81):
            window(f, u, 44.65, 5.08, 18.9, recess, 4)
            if lod < 2:
                for z in range(46, 60, 2):
                    m.beam(f(u-2.37, z, .22), f(u+2.37, z, .22), .20, slate)
        for u in (-6.51,-4.32,-2.14,0,2.14,4.32,6.51):
            window(f, u, 35.58, 1.14, 6.49, recess, 1)
    for dx in (-1, 1):
        for dy in (-1, 1):
            px, py = x+dx*8.11, y+dy*8.19
            section(m, px, py, [(BASE, 1.69), (37, 1.64), (57.4, 1.42),
                                 (68.5, 1.39)], trim, 8, math.pi/8)
            pinnacle(m, px, py, 68.35, 1.68, 3.65, trim, lod)

    angle = math.radians(-6.6)
    c, s = math.cos(angle), math.sin(angle)
    for i, (x, y, z) in enumerate(m.verts):
        m.verts[i] = c*x-s*y, s*x+c*y, z


if __name__ == "__main__":
    export("canterbury-cathedral", SIZE, build, grade=GRADE)
