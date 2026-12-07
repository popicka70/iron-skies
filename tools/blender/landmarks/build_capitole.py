"""Capitole de Toulouse, the 1750-60 pink-brick Neoclassical facade.

relation/367073 in the pinned France extract (building=public, name
"Capitole", OSM height=25, wikidata Q2351013).  The 135 m pink-brick-and-stone
facade by Guillaume Cammas dates 1750-60, with eight Caunes-Minervois marble
columns for the eight capitouls; the 1873 Viollet-le-Duc belfry is on the
courtyard side and is not modelled.  The 1944 exterior is the standing facade.

The OSM relation's minimum rectangle is 108.37 x 56.51 m, because the mapped
outer ring covers the central block and not the two end pavilions.  The brief
and the sources give the full facade as 135 m, so the landmark uses a measured
manual box 135.0 x 56.5 m on the same centre and heading (43.604473,
1.444252; 347.907 deg); the model includes the central and end pavilions.  The
hidden yard slab fills the manual ring below grade for the plan check.

Frame: model_placement's manual-box frame (origin = box centre, +X bearing
347.91 deg roughly north along the facade, +Y east towards the Place du
Capitole).  The facade is the +Y side; the rear range is -Y.  Footings 3 m.
"""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from landmark_mesh import export, material

SIZE = (135.0, 56.5)
BASE = -3.0
LENGTH = 135.0
DEPTH = 56.5
FRONT = DEPTH / 2       # 28.25 m, the facade plane
CORNICE = 20.0
BALUSTRADE = 21.4
PAV_HALF = 18.0
END_HALF = 11.0
END_X = LENGTH / 2 - END_HALF


def box(m, x0, y0, x1, y1, z0, z1, mat):
    m.add([(x0, y0, z0), (x1, y0, z0), (x1, y1, z0), (x0, y1, z0),
           (x0, y0, z1), (x1, y0, z1), (x1, y1, z1), (x0, y1, z1)],
          [(0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7),
           (4, 5, 6, 7)], mat)


def gable(m, x0, x1, y, z0, z1, mat):
    m.add([(x0, y, z0), (x1, y, z0), ((x0 + x1) / 2, y, z1)],
          [(0, 1, 2)], mat)


def panel(m, cx, cy, ux, uy, nx, ny, z, w, h, mat, depth=0.10):
    plan = [(cx + ux * s * w / 2 + nx * e * depth,
             cy + uy * s * w / 2 + ny * e * depth)
            for s, e in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
    m.add([(x, y, z) for x, y in plan] + [(x, y, z + h) for x, y in plan],
          [(0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)], mat)


def arch_panel(m, cx, cy, ux, uy, nx, ny, z, w, h, mat, depth=0.10, n=5):
    r = w / 2
    spring = max(.1, h - r)
    prof = [(-r, 0), (r, 0), (r, spring)]
    prof += [(r * math.cos(math.pi * i / (2 * n)),
              spring + r * math.sin(math.pi * i / (2 * n)))
             for i in range(1, n + 1)]
    prof += [(-u, v) for u, v in reversed(prof[2:])]
    plan = [(cx + ux * u + nx * depth, cy + uy * u + ny * depth) for u, v in prof]
    m.add([(x, y, z + v) for (x, y), (_, v) in zip(plan, prof)],
          [tuple(range(len(plan)))], mat)


def build(mesh, lod):
    brick = material("Capitole brick", (.20, .095, .065), .92)
    stone = material("Capitole stone", (.68, .63, .53), .90)
    dress = material("Capitole dressings", (.76, .71, .61), .88)
    roof = material("Capitole roof", (.26, .22, .19), .86)
    void = material("Capitole glazing", (.05, .055, .06), .98,
                    double_sided=True)
    yard = material("Capitole yard", (.32, .30, .26), .97)
    m = mesh

    # Hidden yard slab on the manual ring.
    box(m, -LENGTH / 2, -DEPTH / 2, LENGTH / 2, DEPTH / 2, BASE, -0.10, yard)

    # Main range: ground-floor stone band, two brick storeys, cornice.
    box(m, -LENGTH / 2, -DEPTH / 2, LENGTH / 2, FRONT, BASE, CORNICE, brick)
    box(m, -LENGTH / 2, FRONT - .35, LENGTH / 2, FRONT + .05, 0.0, 5.2, stone)
    box(m, -LENGTH / 2, FRONT - .25, LENGTH / 2, FRONT + .15, 5.2, 5.8, dress)
    box(m, -LENGTH / 2, FRONT - .25, LENGTH / 2, FRONT + .15,
        CORNICE - .8, CORNICE, dress)
    for z in (5.2, 11.8):
        box(m, -LENGTH / 2, FRONT - .22, LENGTH / 2, FRONT + .18, z, z + .55,
            dress)
    # Low hipped roof behind the balustrade: eave at the cornice, a ridge
    # along the long axis, and two hipped ends.  The facade-side slope falls
    # behind the balustrade, as in the photographs.
    x0, x1 = -LENGTH / 2 + .6, LENGTH / 2 - .6
    y0, y1 = -DEPTH / 2 + .6, FRONT - .2
    zr = CORNICE + 2.6
    m.add([(x0, y0, CORNICE), (x1, y0, CORNICE), (x1, y1, CORNICE),
           (x0, y1, CORNICE), (x0 + 6.0, 0.0, zr), (x1 - 6.0, 0.0, zr)],
          [(0, 1, 5, 4), (3, 2, 5, 4), (0, 4, 3), (1, 2, 5)], roof)

    # Central pavilion, columns, entablature and pediment.
    box(m, -PAV_HALF, FRONT, PAV_HALF, FRONT + 4.5, BASE, 24.0, brick)
    box(m, -PAV_HALF - .2, FRONT + 4.3, PAV_HALF + .2, FRONT + 4.8,
        0.0, 5.2, stone)
    # eight columns
    for i in range(8):
        x = -14.0 + i * 4.0
        box(m, x - .65, FRONT + 4.8, x + .65, FRONT + 6.2, 5.2, 18.0, stone)
        box(m, x - .95, FRONT + 4.6, x + .95, FRONT + 6.4, 5.2, 5.8, dress)
        box(m, x - .95, FRONT + 4.6, x + .95, FRONT + 6.4, 17.5, 18.0, dress)
    # entablature and pediment (a triangular prism)
    box(m, -PAV_HALF - .5, FRONT + 3.8, PAV_HALF + .5, FRONT + 6.5,
        18.0, 19.6, stone)
    px0, px1, py0, py1 = -PAV_HALF - .5, PAV_HALF + .5, FRONT + 4.4, FRONT + 6.5
    m.add([(px0, py0, 19.6), (px1, py0, 19.6), (0.0, py0, 25.0),
           (px0, py1, 19.6), (px1, py1, 19.6), (0.0, py1, 25.0)],
          [(0, 1, 2), (5, 4, 3), (0, 2, 5, 3), (2, 1, 4, 5)], stone)
    # clock in the pediment
    if lod < 2:
        n = (12, 8, 6)[lod]
        cz, r = 21.8, 1.7
        m.add([(0.0 + r * math.cos(math.tau * i / n), FRONT + 6.55,
                cz + r * math.sin(math.tau * i / n)) for i in range(n)],
              [tuple(range(n))], void)
        for i in range(n):
            a, b = math.tau * i / n, math.tau * (i + 1) / n
            m.beam((r * math.cos(a), FRONT + 6.53, cz + r * math.sin(a)),
                   (r * math.cos(b), FRONT + 6.53, cz + r * math.sin(b)),
                   .18, dress)
    # end pavilions with segmental pediments
    for sx in (-1, 1):
        cx = sx * (LENGTH / 2 - END_HALF)
        box(m, cx - END_HALF, FRONT, cx + END_HALF, FRONT + 2.5,
            BASE, 23.0, brick)
        box(m, cx - END_HALF - .2, FRONT + 2.3, cx + END_HALF + .2,
            FRONT + 3.0, 0.0, 5.2, stone)
        # segmental pediment: three bars approximating the curve
        for i in range(5):
            u0 = -END_HALF + 2 * i
            u1 = u0 + 2
            h = 1.2 + 1.4 * math.sin(math.pi * (i + .5) / 5)
            box(m, cx + u0, FRONT + 1.6, cx + u1, FRONT + 2.4,
                22.8, 22.8 + h, stone)

    # Windows on the two end pavilions (two bays per storey).
    if lod < 2:
        for sx in (-1, 1):
            cx = sx * (LENGTH / 2 - END_HALF)
            for zs, h, w in ((6.4, 5.4, 2.2), (12.6, 5.0, 2.0)):
                for dx in (-5.0, 5.0):
                    x = cx + dx
                    panel(m, x, FRONT + 2.54, 1, 0, 0, 1, zs, w, h, void)
                    if lod == 0:
                        box(m, x - w / 2 - .45, FRONT + 2.4, x + w / 2 + .45,
                            FRONT + 2.62, zs - .45, zs, dress)
                        box(m, x - w / 2 - .45, FRONT + 2.4, x - w / 2,
                            FRONT + 2.62, zs, zs + h, dress)
                        box(m, x + w / 2, FRONT + 2.4, x + w / 2 + .45,
                            FRONT + 2.62, zs, zs + h, dress)

    # Windows: two storeys, stone surrounds, 18 bays between the pavilions.
    if lod < 2:
        for row, (zs, h, w) in enumerate(((6.4, 5.4, 2.4), (12.6, 5.0, 2.2))):
            for i in range(18):
                x = -LENGTH / 2 + 7.0 + i * 7.0
                for sx in (-1, 1):
                    cx = sx * abs(x) if abs(x) > PAV_HALF else x
                if abs(x) < PAV_HALF + 2.0 or abs(x) > LENGTH / 2 - END_HALF:
                    continue
                panel(m, x, FRONT + .04, 1, 0, 0, 1, zs, w, h, void)
                if lod == 0:
                    # stone surround: sill, jambs and lintel
                    box(m, x - w / 2 - .5, FRONT - .02, x + w / 2 + .5,
                        FRONT + .14, zs - .5, zs, dress)
                    box(m, x - w / 2 - .5, FRONT - .02, x - w / 2,
                        FRONT + .14, zs, zs + h, dress)
                    box(m, x + w / 2, FRONT - .02, x + w / 2 + .5,
                        FRONT + .14, zs, zs + h, dress)
                    box(m, x - w / 2 - .5, FRONT - .02, x + w / 2 + .5,
                        FRONT + .14, zs + h, zs + h + .5, dress)
        # ground floor: tall arched openings on the stone band
        for i in range(14):
            x = -LENGTH / 2 + 9.0 + i * 9.0
            if abs(x) < PAV_HALF or abs(x) > LENGTH / 2 - END_HALF:
                continue
            arch_panel(m, x, FRONT + .04, 1, 0, 0, 1, 0.5, 3.6, 4.4, void)
    # Balustrade: posts along the cornice.
    if lod == 0:
        x = -LENGTH / 2 + 1.0
        while x < LENGTH / 2:
            box(m, x - .18, FRONT - .15, x + .18, FRONT + .25, CORNICE,
                BALUSTRADE, dress)
            x += 2.2
        box(m, -LENGTH / 2, FRONT - .2, LENGTH / 2, FRONT + .3,
            BALUSTRADE - .25, BALUSTRADE, dress)
    # Rusticated ground-floor banding: alternating stone courses on the
    # 5.2 m base, the strong horizontal note of the photographs.
    if lod == 0:
        for z in (0.75, 1.75, 2.75, 3.75, 4.65):
            box(m, -LENGTH / 2, FRONT - .10, LENGTH / 2, FRONT + .10,
                z, z + .38, dress)
    # Stone pilaster bays between the window axes: the white vertical rhythm
    # that makes the 135 m front read as one palace (round-2 review).
    if lod < 2:
        for i in range(19):
            x = -LENGTH / 2 + 7.0 + (i - .5) * 7.0
            if abs(x) < PAV_HALF + 1.0 or abs(x) > LENGTH / 2 - END_HALF - 1.0:
                continue
            box(m, x - .35, FRONT - .02, x + .35, FRONT + .18, 5.8, 18.0,
                dress)
    # Rear range: plain brick with a few windows.
    if lod == 0:
        for i in range(10):
            x = -LENGTH / 2 + 7 + i * 12
            panel(m, x, -DEPTH / 2 - .04, 1, 0, 0, -1, 7.0, 1.8, 4.0, void)
    # Stone quoins at the corners.
    if lod < 2:
        for sx in (-1, 1):
            x = sx * (LENGTH / 2 - .4)
            for z in range(0, 20, 2):
                box(m, x - .5, FRONT - .3, x + .5, FRONT + .1, z, z + 1.0,
                    stone)


if __name__ == "__main__":
    export("capitole", SIZE, build)
